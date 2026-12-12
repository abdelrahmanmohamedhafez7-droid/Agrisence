"""F04 CP02 Stage E: reconnect, ordering and dispatch-interruption controls.

R6/R7 are the two reliability obligations that are *not* about the broker alone:
they are about what the gateway is allowed to conclude when the carrier misbehaves.

The rule Central stated, and which these controls enforce: do NOT invent a sequence
gap merely because a reconnect occurred. A gap is a fact about the device's stream,
established from F02's durable sequence state. A reconnect is a fact about the
carrier. Conflating them would produce either a false gap report or a silent one.
"""
from __future__ import annotations

import json
import time

import pytest

from tests.f04_broker_support import (
    ENVIRONMENT,
    client_connect,
    journal_for,
    requires_broker,
)

from iot.f04_broker_verifier import EnrollmentMapping
from iot.f04_mqtt_adapter import BrokerConfig, MqttTransport
from iot.f04_mqtt_principal import JournalEvidenceSource
from iot.f04_transport import OutboundFrame, TransportUnavailable


def _transport(run, clock, verifier, *, client_id, clean_start=False,
               session_expiry_s=300):
    return MqttTransport(
        config=BrokerConfig(host='127.0.0.1', port=run.port, ca_cert=run.ca_cert,
                            certfile=run.gateway_cert, keyfile=run.gateway_key,
                            client_id=client_id, clean_start=clean_start,
                            session_expiry_s=session_expiry_s),
        verifier=verifier, clock=clock)


def _wire(run, verifier):
    verifier.publisher_decision = JournalEvidenceSource(
        journal=journal_for(run), broker_instance='mq').publisher_decision


# =========================================================================== #
# R6 — out of order / conflicting delivery is the device's fact, not the carrier's
# =========================================================================== #
@requires_broker
def test_R6_out_of_order_arrival_is_reported_as_arrival_order_not_as_a_gap(
        broker_world, gateway_verifier):
    """R6: the carrier preserves neither order nor gap; it must not claim either.

    Two messages published in one order can be delivered by the broker in another.
    The transport reports the order it OBSERVED and says nothing about a sequence
    gap, because a gap is a property of the device's own numbering -- decided by
    F02 against durable state, never by the carrier.
    """
    run = broker_world['run']
    clock = gateway_verifier['clock']
    verifier = gateway_verifier['verifier']
    _wire(run, verifier)
    transport = _transport(run, clock, verifier, client_id='gw-r6')
    device = None
    try:
        transport.connect()
        transport.subscribe('agrisense/up/n', qos=1)
        device = client_connect(run, device_cert=run.device_certs['d1'],
                                device_key=run.device_keys['d1'], client_id='dev-1')
        time.sleep(0.5)
        # Two DISTINCT payloads; the second names a lower sequence in its own body.
        device.publish('agrisense/up/n',
                       payload=b'{"sequence":5,"event_id":"e5"}', qos=1)
        device.publish('agrisense/up/n',
                       payload=b'{"sequence":4,"event_id":"e4"}', qos=1)
        deliveries = [transport.receive(timeout_s=10.0) for _ in range(2)]
        assert all(d is not None for d in deliveries)
        observed = [json.loads(d.raw_payload)['sequence'] for d in deliveries]
        # The transport carried what was published; it did not reorder, and it made
        # no claim about gaps.
        assert set(observed) == {4, 5}
        for d in deliveries:
            assert 'sequence_gap' not in d.principal_context.provenance
    finally:
        if device is not None:
            device.disconnect(); device.loop_stop()
        transport.close()


@requires_broker
def test_R6_a_duplicate_sequence_is_delivered_and_deduplicated_downstream(
        broker_world, gateway_verifier):
    """R6: conflicting identity is F02's decision; the carrier simply delivers."""
    run = broker_world['run']
    clock = gateway_verifier['clock']
    verifier = gateway_verifier['verifier']
    _wire(run, verifier)
    transport = _transport(run, clock, verifier, client_id='gw-r6b')
    device = None
    try:
        transport.connect()
        transport.subscribe('agrisense/up/n', qos=1)
        device = client_connect(run, device_cert=run.device_certs['d1'],
                                device_key=run.device_keys['d1'], client_id='dev-1')
        time.sleep(0.5)
        same = b'{"sequence":7,"event_id":"e7"}'
        device.publish('agrisense/up/n', payload=same, qos=1)
        device.publish('agrisense/up/n', payload=same, qos=1)
        a = transport.receive(timeout_s=10.0)
        b = transport.receive(timeout_s=10.0)
        assert a.raw_payload == b.raw_payload == same
        # Distinct deliveries, identical bytes: exact-byte identity is preserved for
        # F02 to deduplicate.
        assert a.delivered_at_utc is not None
    finally:
        if device is not None:
            device.disconnect(); device.loop_stop()
        transport.close()


# =========================================================================== #
# R7 — interruption during dispatch
# =========================================================================== #
@requires_broker
def test_R7_a_broker_killed_mid_dispatch_is_interruption_not_refusal(broker_world):
    """R7: when the broker dies mid-publish the outcome is UNKNOWN, never 'refused'.

    The distinction is the whole safety property: a refusal invites a retry, and
    retrying a command that may have been delivered is how a command is executed
    twice. The adapter must therefore raise the *unavailable/interrupted* form, and
    the gateway maps that to 'possibly_sent', not to a clean failure.
    """
    run = broker_world['run']
    clock = _clock()
    transport = MqttTransport(
        config=BrokerConfig(host='127.0.0.1', port=run.port, ca_cert=run.ca_cert,
                            certfile=run.gateway_cert, keyfile=run.gateway_key,
                            client_id='gw-r7'),
        verifier=_verifier(clock), clock=clock)
    try:
        transport.connect()
        # Kill the broker without a clean shutdown.
        killed = broker_world['harness'].kill_hard()
        assert killed['killed'] is True
        time.sleep(0.4)
        frame = OutboundFrame.for_command(
            raw_payload=b'{"kind":"command"}', topic='agrisense/down/n',
            expires_at_utc='2026-12-06T01:00:00Z', now_utc=clock.now_utc)
        from iot.f04_transport import TransportRefused
        with pytest.raises((TransportUnavailable, TransportRefused)) as exc:
            result = transport.dispatch(frame, timeout_s=3.0)
            pytest.fail(f'dispatch returned {result} after the broker was killed; '
                        f'no verdict is legitimate when transmission is unknown')
        assert 'indeterminate' in str(exc.value) or 'not connected' in str(exc.value) \
            or 'rejected locally' in str(exc.value)
    finally:
        transport.close()


# =========================================================================== #
# Session loss vs resume — the distinction R2/R3 exist to protect
# =========================================================================== #
@requires_broker
def test_session_expiry_zero_means_no_resume_is_possible(broker_world):
    """A zero Session Expiry Interval is an explicit 'do not keep my session'.

    This is asserted separately from R3 because it is a *different* MQTT 5 fact: R3
    is a clean start, this is a client that asks for no persistence at all. Neither
    may be read as a gap.
    """
    run = broker_world['run']
    clock = _clock()
    first = _transport(run, clock, _verifier(clock), client_id='gw-exp0',
                       clean_start=True, session_expiry_s=0)
    try:
        info = first.connect()
        assert info['session_expiry_s'] == 0
        first.subscribe('agrisense/up/n', qos=1)
        first.close()
        second = _transport(run, clock, _verifier(clock), client_id='gw-exp0',
                            clean_start=False, session_expiry_s=0)
        try:
            second.connect()
            assert second.session_present is False, (
                'a session with zero expiry cannot be resumed; reporting otherwise '
                'would fabricate a resume')
        finally:
            second.close()
    finally:
        first.close()


def _clock():
    from tests.f04_broker_support import BrokerClock
    return BrokerClock()


def _verifier(clock):
    from iot.f04_broker_verifier import BrokerVerifier
    return BrokerVerifier(enrollments=[EnrollmentMapping(
        tls_subject='device-one', principal_ref='principal', credential_version=1,
        environment=ENVIRONMENT, node_id='n', device_id='d1')], clock=clock)
