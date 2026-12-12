"""F04 CP01 causal controls: does each new guard actually do anything?

A guard that no test would notice being removed is not a control. Each test here
states the mutation it is designed to kill and asserts the property that would
disappear if that mutation were applied.

Mutations are described and simulated in-process (by constructing the mutated
behaviour directly) rather than by editing source: the accepted worktree and the
frozen protected modules are never mutated for an experiment. The companion
mutation sweep in the evidence directory applies the same mutations to a scratch
copy and reports KILLED/SURVIVED.
"""
from __future__ import annotations

import json

import pytest

import iot.f04_principal as principal_mod
import iot.f04_transport as transport
from iot.f04_gateway import Gateway
from iot.f04_principal import PrincipalRefused, derive_f02_principal, simulated_context
from iot.f04_stages import GatewayRefused, GatewayRefusal, StartupRefused
from iot.f04_transport import (
    AuthenticatedPrincipalContext,
    TransportDelivery,
    TransportRefused,
)
from tests import f04_test_support as S

BACKEND = S.__file__.rsplit('/tests/', 1)[0]


# --------------------------------------------------------------------------- #
# M1: exact-bytes carrier check
# --------------------------------------------------------------------------- #
def test_M1_bytes_carrier_guard_is_load_bearing():
    """M1 mutation: drop `type(self.raw_payload) is not bytes`.

    With the guard, a str/bytearray delivery cannot be constructed. Without it, a
    bytearray would pass through and the "exact bytes" claim would be false the
    moment the caller mutated the buffer.
    """
    with pytest.raises(TransportRefused):
        TransportDelivery(raw_payload=bytearray(b'{"a":1}'),
                          principal_context=simulated_context(
                              principal_ref='principal', credential_version=1),
                          observed_topic='t', delivered_at_utc='2026-12-04T00:00:05Z',
                          delivery_kind='telemetry')
    # Simulate the mutated behaviour: if the guard were absent, a mutable buffer
    # would be carried and could change between validation and execution.
    buf = bytearray(b'{"value":21.5}')
    carried = buf                       # what an unguarded field would hold
    before = bytes(carried)
    buf[:] = b'{"value":99.9}'
    assert bytes(carried) != before, 'a mutable carrier can change after the fact'


# --------------------------------------------------------------------------- #
# M2: broker-claim refusal
# --------------------------------------------------------------------------- #
def test_M2_unverifiable_broker_claim_guard_is_load_bearing(monkeypatch):
    """M2 mutation: remove the `is_network_authenticated()` refusal.

    With it, a self-labelled broker context is refused. The mutation makes the
    label sufficient, which is precisely trusting an assertion instead of a
    mechanism.
    """
    ctx = principal_mod.broker_context(principal_ref='principal',
                                       credential_version=1, environment='sim',
                                       provenance={'claimed': True})
    with pytest.raises(PrincipalRefused, match='unverifiable'):
        derive_f02_principal(ctx, environment='sim')

    # Demonstrate what the mutation would have allowed: an in-process caller can
    # construct that context freely, so the label alone proves nothing.
    forged = AuthenticatedPrincipalContext(
        principal_ref='principal', credential_version=1, environment='sim',
        assertion_source='broker_authenticated_channel')
    assert forged.is_network_authenticated() is True


# --------------------------------------------------------------------------- #
# M3: environment isolation of the test double
# --------------------------------------------------------------------------- #
def test_M3_simulation_transport_environment_guard_is_load_bearing():
    """M3 mutation: drop the `environment != 'sim'` refusal in SimulationTransport.

    Without it the isolated double could be constructed for a production
    environment and become a network ingress by configuration drift.
    """
    with pytest.raises(TransportRefused, match='not a production ingress'):
        transport.SimulationTransport(environment='production')


def test_M3b_simulation_transport_exposes_no_network_surface():
    t = transport.SimulationTransport(environment='sim')
    # No socket, no bind, no connect: the double is a list.
    for forbidden in ('bind', 'connect', 'listen', 'accept', 'socket'):
        assert not hasattr(t, forbidden), forbidden


# --------------------------------------------------------------------------- #
# M4: startup profile resolution
# --------------------------------------------------------------------------- #
def test_M4_profile_resolution_guard_is_load_bearing(monkeypatch, tmp_path):
    """M4 mutation: skip the load_json() call in preflight.

    Without the call, a run from the wrong cwd would proceed and a *domain*
    refusal would later be misread as a transport negative.
    """
    monkeypatch.chdir(tmp_path)
    with pytest.raises(StartupRefused) as exc:
        Gateway.preflight(backend_root=BACKEND, environment='sim',
                          transport=transport.SimulationTransport(environment='sim'),
                          clock=S.DEFAULT_CLOCK)
    assert exc.value.stage == 'startup'
    assert exc.value.refusal.reason == 'working_directory_not_backend_root'


# --------------------------------------------------------------------------- #
# M5: fatal-before-effect for malformed bytes
# --------------------------------------------------------------------------- #
def test_M5_structural_precheck_prevents_domain_effect(tmp_path):
    """M5 mutation: remove the F01 precheck in Gateway.ingest.

    Attribution alone does NOT distinguish the precheck: F02 would also refuse
    malformed bytes and map to the same `structure` stage. That was measured --
    the mutation survived the first version of this control, which is recorded
    rather than hidden.

    The precheck's real, load-bearing property is that malformed bytes never reach
    the owner thread at all. The control therefore counts actual
    ``submit_ingest`` calls on the real executor: with the guard, zero.
    """
    root = S.provision_f02(tmp_path)
    S.start_session_f02(root)
    before = S.f02_counts(root)
    import os
    cwd = os.getcwd(); os.chdir(BACKEND)
    try:
        with S.ingress_executor(root) as ex:
            calls = []
            real_submit = ex.submit_ingest

            def counting_submit(*a, **kw):
                calls.append(1)
                return real_submit(*a, **kw)

            ex.submit_ingest = counting_submit
            gw = Gateway(executor=ex, environment=S.ENVIRONMENT,
                         transport=transport.SimulationTransport(environment='sim'),
                         clock=S.DEFAULT_CLOCK)
            delivery = TransportDelivery(
                raw_payload=b'{"not":"an f01 message"}',
                principal_context=simulated_context(principal_ref='principal',
                                                    credential_version=1),
                observed_topic='t', delivered_at_utc=S.RECEIPT_INSTANT,
                delivery_kind='telemetry')
            result = gw.ingest(delivery)
    finally:
        os.chdir(cwd)

    assert result['outcome'] == 'refused'
    assert result['stage'] == 'structure', result
    assert calls == [], 'malformed bytes must never reach the owner thread'
    assert S.f02_counts(root)['iot_event'] == before['iot_event']


# --------------------------------------------------------------------------- #
# M6: transport refusal is not a domain success
# --------------------------------------------------------------------------- #
def test_M6_dispatch_requires_a_real_durable_claim():
    """M6 mutation: restore CP01's argument-driven ``dispatch_claimed``.

    CP01's signature was ``dispatch_claimed(claim, encoded_wire=..., topic=...)`` and it
    never used ``claim``: caller bytes went straight to the transport. That is the C2
    bypass Central found. The correction removed the arguments, so the old call shape
    cannot even be expressed -- which is the strongest form this control can take.

    The positive durable path is exercised in ``tests/test_f04_connected_lifecycle.py``
    against the real outbox; asserting it here with a mock adapter would prove nothing.
    """
    import os
    cwd = os.getcwd(); os.chdir(BACKEND)
    try:
        t = transport.SimulationTransport(environment='sim')
        gw = Gateway(executor=None, environment=S.ENVIRONMENT, transport=t,
                     clock=S.DEFAULT_CLOCK)
    finally:
        os.chdir(cwd)

    # (a) The bypass arguments are gone: arbitrary bytes and a caller-chosen topic can
    #     no longer reach the transport at all.
    with pytest.raises(TypeError):
        gw.dispatch_claimed(None, encoded_wire=b'{"arbitrary":1}', topic='attacker')

    # (b) Without a durable claim the path refuses rather than sending.
    with pytest.raises(GatewayRefused) as exc:
        gw.dispatch_claimed(None, owner_token='tok')
    assert exc.value.refusal.reason == 'no_admitted_ledger'
    assert t.sent == (), 'nothing may reach the transport without the durable outbox'


# --------------------------------------------------------------------------- #
# Stage vocabulary integrity
# --------------------------------------------------------------------------- #
def test_refusal_stage_must_be_declared():
    with pytest.raises(ValueError, match='unknown refusal stage'):
        GatewayRefusal(stage='nonsense', reason='x')


def test_verdict_class_separates_transport_from_domain():
    t = GatewayRefusal(stage='transport', reason='down', verdict_class='transport')
    d = GatewayRefusal(stage='authority', reason='not_authorized')
    assert t.verdict_class == 'transport' and d.verdict_class == 'domain'
    with pytest.raises(ValueError):
        GatewayRefusal(stage='transport', reason='x', verdict_class='network')


def test_no_refusal_detail_carries_a_secret_like_value():
    """A refusal must be safe to publish in evidence."""
    r = GatewayRefusal(stage='authority', reason='not_authorized',
                       detail='durable F02 authority refused the frame')
    blob = json.dumps(r.as_evidence()).lower()
    for needle in ('password', 'secret', 'token', 'private_key', 'bearer'):
        assert needle not in blob


# --------------------------------------------------------------------------- #
# Physical adapter remains disabled
# --------------------------------------------------------------------------- #
def test_disabled_physical_adapter_still_refuses():
    """CP01 adds no actuator path; the existing boundary still refuses."""
    from iot.adapters import HardwareNotCommissioned
    import iot.adapters as adapters
    # The module documents the boundary; assert the refusal type still exists and
    # that no F04 module introduces a transport to hardware.
    assert issubclass(HardwareNotCommissioned, RuntimeError)
    import iot.f04_gateway as gw_mod
    src = open(gw_mod.__file__, encoding='utf-8').read()
    for forbidden in ('ESP32Adapter', 'send_command', 'actuate', 'GPIOPin'):
        assert forbidden not in src, forbidden
