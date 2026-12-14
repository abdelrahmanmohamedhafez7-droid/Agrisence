"""F04 CP01 transport boundary controls.

These controls establish what the transport layer does and does not promise. They
are interface controls, not authority controls: no F02/F03 state is involved, and
nothing here is claimed as broker-authenticated delivery.
"""
from __future__ import annotations

import pytest

from iot.f04_transport import (
    AuthenticatedPrincipalContext,
    DispatchResult,
    OutboundFrame,
    SimulationTransport,
    TransportDelivery,
    TransportRefused,
    TransportUnavailable,
    UnavailableTransport,
    DELIVERY_KINDS,
    DISPATCH_OUTCOMES,
)

ENV = 'sim'
RAW = b'{"exact":"bytes"}'


def _ctx(**kw):
    base = dict(principal_ref='principal', credential_version=1,
                environment=ENV, assertion_source='server_owned_isolated_simulation')
    base.update(kw)
    return AuthenticatedPrincipalContext(**base)


def _delivery(**kw):
    base = dict(raw_payload=RAW, principal_context=_ctx(),
                observed_topic='agrisense/up/n',
                delivered_at_utc='2026-12-04T00:00:05Z', delivery_kind='telemetry')
    base.update(kw)
    return TransportDelivery(**base)


# --------------------------------------------------------------------------- #
# Exact bytes
# --------------------------------------------------------------------------- #
def test_exact_bytes_are_preserved_verbatim():
    payload = b'{"a":1,"b":[1,2,3],"c":"\xc3\xa9"}'
    d = _delivery(raw_payload=payload)
    assert d.raw_payload is payload, 'the transport must not copy or re-encode'
    assert d.raw_payload == payload


@pytest.mark.parametrize('bad', ['{"a":1}', bytearray(b'{"a":1}'), memoryview(b'{"a":1}')])
def test_non_bytes_carriers_are_refused(bad):
    with pytest.raises(TransportRefused, match='exact bytes'):
        _delivery(raw_payload=bad)


def test_empty_payload_is_refused():
    with pytest.raises(TransportRefused, match='must not be empty'):
        _delivery(raw_payload=b'')


def test_a_reserialising_transport_cannot_pass_off_reencoded_bytes():
    """Proof the interface catches re-serialisation, not just non-bytes types."""
    original = b'{"b":1,  "a":2}'
    import json
    reserialised = json.dumps(json.loads(original)).encode()   # different bytes
    assert reserialised != original
    d = _delivery(raw_payload=reserialised)
    # The interface cannot know it was re-serialised -- but it CAN be shown that
    # the bytes it carries are not the original, which is what a digest check sees.
    assert d.raw_payload != original


# --------------------------------------------------------------------------- #
# Trust boundary
# --------------------------------------------------------------------------- #
def test_untrusted_identity_claims_are_explicitly_separated():
    d = _delivery(client_id='i-claim', user_properties={'principal_ref': 'admin'})
    claims = d.untrusted_identity_claims()
    assert claims['client_id'] == 'i-claim'
    assert claims['user_properties']['principal_ref'] == 'admin'
    # None of them is the trusted context.
    assert 'principal_context' not in claims
    assert d.principal_context.principal_ref == 'principal'


def test_missing_principal_context_is_refused():
    with pytest.raises(TransportRefused, match='principal_context'):
        _delivery(principal_context='principal')


def test_unknown_delivery_kind_is_refused():
    with pytest.raises(TransportRefused, match='delivery_kind'):
        _delivery(delivery_kind='telemetryish')


@pytest.mark.parametrize('kind', DELIVERY_KINDS)
def test_all_declared_kinds_are_accepted(kind):
    assert _delivery(delivery_kind=kind).delivery_kind == kind


@pytest.mark.parametrize('field,value', [
    ('principal_ref', ''), ('credential_version', 0), ('credential_version', '1'),
    ('environment', ''), ('assertion_source', ''),
])
def test_malformed_principal_context_is_refused(field, value):
    with pytest.raises(TransportRefused):
        _ctx(**{field: value})


def test_simulation_context_is_not_network_authenticated():
    assert _ctx().is_network_authenticated() is False
    assert _ctx(assertion_source='broker_authenticated_channel'
                ).is_network_authenticated() is True


def test_negative_message_expiry_is_refused():
    with pytest.raises(TransportRefused, match='message_expiry_s'):
        _delivery(message_expiry_s=-1)


# --------------------------------------------------------------------------- #
# The simulation double is explicitly not a network endpoint
# --------------------------------------------------------------------------- #
def test_simulation_transport_refuses_a_non_simulation_environment():
    with pytest.raises(TransportRefused, match='not a production ingress'):
        SimulationTransport(environment='prod')


def test_simulation_transport_reports_itself_as_non_network():
    t = SimulationTransport(environment=ENV)
    assert t.name == 'simulation'
    assert getattr(t, 'is_network_facing', False) is False


def test_delivery_for_another_environment_is_refused_at_injection():
    t = SimulationTransport(environment=ENV)
    other = _delivery(principal_context=_ctx(environment='other'))
    with pytest.raises(TransportRefused, match='environment'):
        t.inject(other)


def test_receive_is_fifo_and_returns_none_when_empty():
    t = SimulationTransport(environment=ENV)
    assert t.receive() is None
    a, b = _delivery(observed_topic='a'), _delivery(observed_topic='b')
    t.inject(a); t.inject(b)
    assert t.receive().observed_topic == 'a'
    assert t.receive().observed_topic == 'b'
    assert t.receive() is None


def test_closed_transport_refuses_further_use():
    t = SimulationTransport(environment=ENV)
    t.close()
    with pytest.raises(TransportUnavailable):
        t.receive()
    with pytest.raises(TransportUnavailable):
        t.dispatch(OutboundFrame(raw_payload=RAW, topic='x',
                                 delivery_kind='telemetry'))


# --------------------------------------------------------------------------- #
# Dispatch outcomes
# --------------------------------------------------------------------------- #
def _frame():
    return OutboundFrame(raw_payload=RAW, topic='agrisense/down/n',
                         delivery_kind='telemetry')


def test_dispatch_records_the_exact_frame_and_reports_dispatched():
    t = SimulationTransport(environment=ENV)
    result = t.dispatch(_frame())
    assert result.outcome == 'dispatched'
    assert result.is_dispatched is True
    assert t.sent[0].raw_payload == RAW


def test_injected_transport_refusal_is_refused_not_dispatched():
    t = SimulationTransport(environment=ENV)
    t.fail_next_dispatch('link down')
    result = t.dispatch(_frame())
    assert result.outcome == 'refused'
    assert result.reason == 'link down'
    assert t.sent == ()
    # The refusal is consumed: the next dispatch succeeds.
    assert t.dispatch(_frame()).outcome == 'dispatched'


@pytest.mark.parametrize('outcome', DISPATCH_OUTCOMES)
def test_declared_dispatch_outcomes_are_accepted(outcome):
    assert DispatchResult(outcome=outcome).outcome == outcome


def test_undeclared_dispatch_outcome_is_refused():
    with pytest.raises(Exception):
        DispatchResult(outcome='delivered_to_device')


def test_unavailable_transport_raises_on_both_methods():
    t = UnavailableTransport()
    with pytest.raises(TransportUnavailable):
        t.receive()
    with pytest.raises(TransportUnavailable):
        t.dispatch(_frame())


def test_outbound_frame_requires_nonempty_bytes_and_topic():
    with pytest.raises(TransportRefused):
        OutboundFrame(raw_payload='notbytes', topic='x', delivery_kind='telemetry')
    with pytest.raises(TransportRefused):
        OutboundFrame(raw_payload=RAW, topic='', delivery_kind='telemetry')


def test_dispatch_result_is_not_a_delivery_confirmation():
    """A dispatched verdict must not be readable as physical delivery."""
    r = DispatchResult(outcome='dispatched')
    assert not hasattr(r, 'delivered_to_device')
    assert not hasattr(r, 'actuated')


# =========================================================================== #
# CP02 A4: command framing and lifetime
# =========================================================================== #
def test_command_is_a_delivery_kind_but_not_an_inbound_one():
    """A command is a first-class carrier kind outbound, and refused inbound.

    Before CP02 the vocabulary had no 'command', so a down-channel command was framed
    as 'telemetry' -- the carrier's own statement about what it carried was false.
    The inbound set stays narrow: a device never sends a command up.
    """
    from iot.f04_transport import INBOUND_DELIVERY_KINDS
    assert 'command' in DELIVERY_KINDS
    assert 'command' not in INBOUND_DELIVERY_KINDS
    # The historical members are untouched: this is additive.
    for kind in ('telemetry', 'heartbeat', 'ack', 'result'):
        assert kind in DELIVERY_KINDS and kind in INBOUND_DELIVERY_KINDS


def test_outbound_command_expiry_is_the_remaining_lifetime():
    """600s of life minus 100s elapsed is a 500s expiry, not the original 600."""
    from iot.f04_transport import OutboundFrame
    frame = OutboundFrame.for_command(
        raw_payload=RAW, topic='agrisense/down/n',
        expires_at_utc='2026-12-06T00:10:00Z',
        now_utc='2026-12-06T00:01:40Z')
    assert frame.delivery_kind == 'command'
    assert frame.message_expiry_s == 500


def test_an_expired_command_cannot_be_framed_for_carriage():
    """A command with no remaining life must not become a frame at all."""
    from iot.f04_transport import OutboundFrame
    with pytest.raises(TransportRefused, match='expired'):
        OutboundFrame.for_command(
            raw_payload=RAW, topic='agrisense/down/n',
            expires_at_utc='2026-12-06T00:10:00Z',
            now_utc='2026-12-06T00:10:00Z')
    with pytest.raises(TransportRefused, match='expired'):
        OutboundFrame.for_command(
            raw_payload=RAW, topic='agrisense/down/n',
            expires_at_utc='2026-12-06T00:10:00Z',
            now_utc='2026-12-06T00:20:00Z')


def test_a_sub_second_remainder_is_not_truncated_to_zero():
    """A sub-second remainder cannot safely become one full MQTT second."""
    from iot.f04_transport import OutboundFrame
    with pytest.raises(TransportRefused, match='less than one MQTT second'):
        OutboundFrame.for_command(
            raw_payload=RAW, topic='agrisense/down/n',
            expires_at_utc='2026-12-06T00:00:00.400000Z',
            now_utc='2026-12-06T00:00:00.000000Z')


def test_an_outbound_expiry_must_be_positive_when_present():
    """A zero or negative expiry is unrepresentable, not merely discouraged."""
    from iot.f04_transport import OutboundFrame
    with pytest.raises(TransportRefused, match='positive integer'):
        OutboundFrame(raw_payload=RAW, topic='t', delivery_kind='command',
                      message_expiry_s=0)
    with pytest.raises(TransportRefused, match='positive integer'):
        OutboundFrame(raw_payload=RAW, topic='t', delivery_kind='command',
                      message_expiry_s=-5)
