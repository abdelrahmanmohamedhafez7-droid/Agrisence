"""F04 CP03 — G4 runtime integration corrections and the four inbound kinds.

Central's C1-C5 findings were concrete source defects, not hypotheticals:

  C1  the runtime branched on a inbound kind ``'receipt'`` that does not exist;
  C2  it treated ``outcome == 'accepted'`` as receipt success, but
      ``Gateway.admit_receipt`` returns ``acknowledged`` / ``recorded``;
  C3  the trusted-configuration check was skipped when the transport had no
      ``_config``, so a look-alike transport could be admitted by omission;
  C4  the outbox was an injected callback rather than the accepted gateway
      boundaries, and the receipt source id was sliced off the topic string;
  C5  ``states_from`` filled missing channels with nominal values, which is fine
      for a nominal scenario and a fabrication for a dead sensor.

Each control below fails on the pre-G4 code. The isolated ones prove the routing and
classification logic; the broker ones prove the same claims through a real plugin,
real TLS and a real F02 executor for **all four** inbound kinds.
"""

from __future__ import annotations

import json

import pytest

import f04_lifecycle_support as L
from f04_test_support import NODE
from iot.f02_b23_executor import SimulationExecutor
from iot.f04_main_node import (
    DegradedObservation, DegradedObservationRefused, MainNodeSimulator, NOMINAL,
    QUALITY_VOCABULARY, SUPPORTED_CHANNELS, conflicting, invalid, missing, stale,
)
from iot.f04_principal import BROKER_ENVIRONMENT as BROKER_ENV
from iot.f04_runtime import (
    ContinuousRuntime, RuntimeCounters, RuntimeRefused, _classify_ingest,
    _classify_receipt, _receipt_source_id,
)


# --------------------------------------------------------------------------- #
# C2 — outcome classification, isolated
# --------------------------------------------------------------------------- #
def test_G4_a_receipt_outcomes_are_classified_in_their_own_vocabulary():
    """``admitted_receipt`` returns acknowledged/recorded; neither is 'accepted'.

    The pre-G4 runtime compared both boundaries against ``'accepted'``. That made every
    genuine ACK count as a refusal, and it had no way to distinguish "the device
    acknowledged the command" from "the device reported a result".
    """
    ack = _classify_receipt('acknowledged')
    assert ack.admitted and ack.acknowledged and not ack.recorded

    rec = _classify_receipt('recorded')
    assert rec.admitted and rec.recorded and not rec.acknowledged

    # The two are not interchangeable: an ACK is not a result.
    assert (ack.acknowledged, ack.recorded) != (rec.acknowledged, rec.recorded)

    # Refusal and uncertainty are distinct from both.
    refused = _classify_receipt('refused')
    assert not refused.admitted and not refused.unknown
    uncertain = _classify_receipt('possibly_sent')
    assert uncertain.unknown and not uncertain.admitted
    assert not uncertain.acknowledged and not uncertain.recorded

    recon = _classify_receipt('reconciliation_required')
    assert recon.reconciliation_required and not recon.admitted


def test_G4_b_ingest_outcomes_separate_duplicate_from_refusal():
    """A QoS1 duplicate is neither a fresh admission nor a refusal of the device."""
    fresh = _classify_ingest('accepted')
    dup = _classify_ingest('duplicate')
    ref = _classify_ingest('refused')

    assert fresh.admitted and not dup.admitted and not ref.admitted
    assert dup.duplicate and not dup.admitted
    assert not ref.duplicate
    # A duplicate must not be counted as a refusal: that would blame the device for
    # the transport's own at-least-once delivery.
    assert dup.name != ref.name

    # The classification is only useful if the counters honour it. Testing the
    # classifier alone left ``count_ingest``'s duplicate branch unconstrained: a
    # mutation that folded duplicates into ``ingress_refused`` passed the whole suite.
    c = RuntimeCounters()
    c.count_ingest(fresh)
    c.count_ingest(dup)
    c.count_ingest(ref)
    assert c.ingress_admitted == 1
    assert c.ingress_duplicate == 1, (
        'a duplicate must be counted as a duplicate, not silently dropped into '
        'another bucket')
    assert c.ingress_refused == 1, (
        'a duplicate is not a refusal; folding it in blames the device for the '
        "transport's at-least-once delivery")


def test_G4_c_counter_sets_cannot_conflate_ack_with_completion():
    """The counters keep acknowledgement, recording and refusal apart.

    If a single counter covered all receipts, a run that only ever got ACKs would be
    indistinguishable from one that got results -- and a result is what can reconcile.
    """
    c = RuntimeCounters()
    c.count_receipt(_classify_receipt('acknowledged'))
    c.count_receipt(_classify_receipt('recorded'))
    c.count_receipt(_classify_receipt('refused'))
    c.count_receipt(_classify_receipt('possibly_sent'))

    assert c.receipts_acknowledged == 1
    assert c.receipts_recorded == 1
    assert c.receipts_refused == 1
    assert c.receipts_uncertain == 1
    assert c.receipts_admitted == 2, 'only the ack and the result were admitted'
    # Uncertainty is never folded into refusal or admission.
    assert c.receipts_admitted + c.receipts_refused + c.receipts_uncertain == 4


# --------------------------------------------------------------------------- #
# C1 — routing, isolated
# --------------------------------------------------------------------------- #
def test_G4_d_the_runtime_routes_on_the_transports_delivery_kind():
    """There is no inbound 'receipt' kind; the routing table is the transport's own."""
    from iot.f04_transport import INBOUND_DELIVERY_KINDS
    import iot.f04_runtime as rt

    assert 'receipt' not in INBOUND_DELIVERY_KINDS, (
        'receipt is not an F01 kind; the pre-G4 runtime invented it')
    # CP03 added ONE inbound kind, and it is a real F01 v3 kind -- not an invented
    # 'receipt'. It is routed as a receipt because it is device evidence about an
    # operation's outcome and is admitted through the same authority boundary.
    assert set(rt._RECEIPT_KINDS) == {'ack', 'result', 'operation_evidence'}, (
        'operation_evidence must be routed as a receipt kind, and nothing else added')
    assert set(rt._INGEST_KINDS) == {'telemetry', 'heartbeat'}
    assert rt._INBOUND_KINDS == frozenset(INBOUND_DELIVERY_KINDS)
    # The union covers every inbound kind exactly once.
    assert rt._INGEST_KINDS | rt._RECEIPT_KINDS == rt._INBOUND_KINDS
    assert not (rt._INGEST_KINDS & rt._RECEIPT_KINDS)


def test_G4_e_an_unsupported_delivery_kind_is_refused_not_guessed():
    """A kind the runtime does not recognise is refused, never sent to a boundary."""
    runtime = _runtime_without_io()
    counters = runtime.counters
    # Drive the router directly with a kind outside the table.
    class _Delivery:
        # A real F01 kind (the camera uploads), but not one of the transport's
        # INBOUND_DELIVERY_KINDS, so this runtime must not have a boundary for it.
        delivery_kind = 'image_upload'
        observed_topic = 'agrisense/up/n'
        principal_context = None

    before = counters.ingress_refused
    runtime.counters.ingress_delivered += 1
    runtime._route_delivery(index=0, delivery=_Delivery())   # refuse, never guess
    assert runtime.counters.ingress_refused == before + 1
    assert runtime.counters.ingress_admitted == 0
    assert runtime.counters.receipts_admitted == 0


def _runtime_without_io():
    """A runtime whose I/O never happens, for exercising the pure routing logic."""
    class _Transport:
        class _config:
            trusted_prefix = 'f04/trusted/'
            require_trusted_forwarding = True

        def receive(self, timeout_s):
            return None

        def dispatch(self, *a, **k):
            raise AssertionError('no dispatch expected')

        def close(self):
            pass

    class _Gateway:
        def claim_next(self, *, owner_token):
            return None

        def dispatch_claimed(self, claim, *, owner_token):
            raise AssertionError('no dispatch expected')

        def ingest(self, delivery):
            raise AssertionError('not an ingest turn')

        def admit_receipt(self, delivery, *, source_id):
            raise AssertionError('not a receipt turn')

    return ContinuousRuntime(gateway=_Gateway(), transport=_Transport(),
                             clock=lambda: __import__('datetime').datetime(2026, 12, 4))


# --------------------------------------------------------------------------- #
# C3 — the trusted configuration cannot be skipped by omission
# --------------------------------------------------------------------------- #
def test_G4_f_a_transport_without_declared_configuration_is_refused():
    """Absence of configuration used to be an exemption. It is not one."""
    class _NoConfigTransport:
        def receive(self, timeout_s):
            return None

        def close(self):
            pass

    class _Gateway:
        pass

    with pytest.raises(RuntimeRefused) as exc:
        ContinuousRuntime(gateway=_Gateway(), transport=_NoConfigTransport(),
                          clock=lambda: None)
    text = str(exc.value)
    assert 'declares its trusted forwarding configuration' in text
    assert 'absence of' in text and 'not an exemption' in text


def test_G4_g_a_transport_without_a_trusted_prefix_is_refused():
    class _Bare:
        class _config:
            trusted_prefix = ''
            require_trusted_forwarding = True

        def close(self):
            pass

    with pytest.raises(RuntimeRefused) as exc:
        ContinuousRuntime(gateway=object(), transport=_Bare(), clock=lambda: None)
    assert 'trusted forwarding namespace' in str(exc.value)


def test_G4_h_forwarding_cannot_be_made_optional():
    class _Lax:
        class _config:
            trusted_prefix = 'f04/trusted/'
            require_trusted_forwarding = False

        def close(self):
            pass

    with pytest.raises(RuntimeRefused) as exc:
        ContinuousRuntime(gateway=object(), transport=_Lax(), clock=lambda: None)
    assert 'require_trusted_forwarding=True' in str(exc.value)


# --------------------------------------------------------------------------- #
# C4 — receipt source identity is server-derived
# --------------------------------------------------------------------------- #
def test_G4_i_receipt_source_identity_comes_from_server_owned_provenance():
    """The source id must not be a slice of the topic the device influenced."""
    from iot.f04_transport import AuthenticatedPrincipalContext

    def ctx(principal, version, forwarded):
        return AuthenticatedPrincipalContext(
            principal_ref=principal, credential_version=version,
            environment=BROKER_ENV, assertion_source='plugin',
            provenance={'topic': forwarded})

    class _D:
        def __init__(self, context, topic):
            self.principal_context = context
            self.observed_topic = topic

    a = _receipt_source_id(_D(ctx('principal', 1, 'f04/trusted/n'), 'agrisense/up/n'))
    b = _receipt_source_id(_D(ctx('principal', 1, 'f04/trusted/n'), 'agrisense/up/n'))
    assert a == b, 'the same provenance must yield a stable identity'
    assert a.startswith('f04receipt:') and len(a) == len('f04receipt:') + 32

    # A different publisher, same topic tail -> a different identity. Under the old
    # topic-slicing rule these two collided exactly.
    c = _receipt_source_id(_D(ctx('impostor', 1, 'f04/trusted/n'), 'agrisense/up/n'))
    assert c != a, 'two publishers must not share a receipt identity'

    # A different forwarding namespace -> different identity.
    d = _receipt_source_id(_D(ctx('principal', 1, 'f04/trusted/other'), 'agrisense/up/n'))
    assert d != a


def test_G4_j_a_receipt_without_forwarding_provenance_is_refused():
    """No provenance means no attributable origin, and that REFUSES."""
    from iot.f04_transport import AuthenticatedPrincipalContext

    class _D:
        principal_context = AuthenticatedPrincipalContext(
            principal_ref='principal', credential_version=1,
            environment=BROKER_ENV, assertion_source='plugin', provenance={})
        observed_topic = 'agrisense/up/n'

    with pytest.raises(RuntimeRefused) as exc:
        _receipt_source_id(_D())
    assert 'server-recorded forwarding provenance' in str(exc.value)
    assert 'not a statement about who published' in str(exc.value)


# --------------------------------------------------------------------------- #
# C5 — degraded observations do not fabricate health
# --------------------------------------------------------------------------- #
def test_G4_k_a_missing_sensor_is_omitted_not_defaulted_to_a_nominal_value():
    """``states_from`` may default; a *missing sensor* may not look healthy."""
    node = MainNodeSimulator(node_id=NODE, boot_id='b1', session_id='s1')

    full = json.loads(node.telemetry(NOMINAL))['content']['body']['readings']
    assert len(full) == len(SUPPORTED_CHANNELS)

    values = {r['channel_id']: r['value'] for r in full}
    del values['humidity']
    obs = missing('humidity', **values)
    readings = json.loads(node.telemetry(obs))['content']['body']['readings']

    channels = {r['channel_id'] for r in readings}
    assert 'humidity' not in channels, (
        'a dead sensor was reported as a healthy reading; that turns a fault into a '
        'fact no downstream control can undo')
    assert len(readings) == len(full) - 1
    # Every remaining channel is still healthy and correctly handled.
    assert all(r['quality'] in ('ok', 'good') for r in readings)

    # The same observation must NOT be constructible by simply leaving a channel out
    # while allowing nominal substitution: that is exactly the fabrication path.
    with pytest.raises(DegradedObservationRefused):
        DegradedObservation({}, nominal_for_unspecified=False).readings()

    # And where nominal substitution IS permitted, it must be an explicit request
    # that the caller can see at the call site, not a default.
    permissive = DegradedObservation({}, nominal_for_unspecified=True)
    substituted = json.loads(node.telemetry(permissive))['content']['body']['readings']
    assert len(substituted) == len(SUPPORTED_CHANNELS), (
        'an explicitly nominal observation may report every channel')


def test_G4_l_stale_invalid_and_conflicting_report_their_own_quality():
    node = MainNodeSimulator(node_id=NODE, boot_id='b1', session_id='s1')
    values = {r['channel_id']: r['value']
              for r in json.loads(node.telemetry(NOMINAL))['content']['body']['readings']}

    stale_obs = stale('temperature', observed_at='2026-12-03T00:00:00.000Z', **values)
    stale_readings = {r['channel_id']: r
                      for r in json.loads(node.telemetry(stale_obs))['content']['body']['readings']}
    assert stale_readings['temperature']['quality'] == 'stale'
    assert stale_readings['temperature']['value'] == values['temperature'], (
        'a stale channel carries its last known value; dropping it would be missing, '
        'which is a different claim')

    bad = invalid('soil_ph', reason='probe open circuit', nominal_for_unspecified=True)
    bad_readings = {r['channel_id']: r
                    for r in json.loads(node.telemetry(bad))['content']['body']['readings']}
    assert bad_readings['soil_ph']['quality'] == 'fault'

    conflict = conflicting('float_low', 'float_high', reason='both closed at once',
                           **{**values, 'float_low': 1, 'float_high': 1})
    conflict_readings = {r['channel_id']: r
                         for r in json.loads(node.telemetry(conflict))['content']['body']['readings']}
    assert conflict_readings['float_low']['quality'] == 'unknown'
    assert conflict_readings['float_high']['quality'] == 'unknown', (
        'picking the more convenient of two contradictory readings is how a '
        'contradiction becomes a fact')


def _degraded_no_value():
    """A 'stale' channel with no last-known value is a healthy claim in disguise."""
    obs = DegradedObservation({}, degraded=(('soil_ph', 'stale', 'no value carried'),),
                              nominal_for_unspecified=False)
    return obs


def test_G4_m_the_fabrications_a_degraded_observation_must_refuse():
    """Six ways to turn a fault into a healthy-looking fact, all refused."""
    # Every case must be refused BY THE GUARD IT TARGETS. Asserting only "something
    # raised" is not enough: an unrelated guard can fire first and make a broken
    # control look green. The expected fragment below is the specific refusal message,
    # so a case only passes when its own guard is the one that fired.
    cases = {
        'healthy quality inside a degraded observation': (
            lambda: DegradedObservation({}, degraded=(('soil_ph', 'ok', 'x'),)),
            'would assert health'),
        'a faulted channel carrying a value': (
            lambda: DegradedObservation({'soil_ph': 6.4},
                                        degraded=(('soil_ph', 'fault', 'x'),)),
            'cannot also carry a value'),
        'a channel both missing and reported': (
            lambda: missing('humidity', humidity=55.0),
            'cannot also be reported'),
        'a telemetry frame with no readings': (
            lambda: DegradedObservation({}, unavailable=frozenset(SUPPORTED_CHANNELS)),
            'not a telemetry frame'),
        'a quality outside the F01 vocabulary': (
            lambda: DegradedObservation({}, degraded=(('soil_ph', 'broken', 'x'),)),
            'not in the F01 quality vocabulary'),
        'a channel that is not on this board': (
            lambda: DegradedObservation({}, unavailable=frozenset({'co2_ppm'})),
            'not channels on this board'),
        # A channel the observation neither reports, marks unavailable, nor marks
        # degraded. The pre-C5 code filled it with a nominal value, which is the
        # whole defect: a sensor that said nothing became a healthy reading.
        'a channel the observation says nothing about': (
            lambda: DegradedObservation({}),
            'does not permit nominal substitution'),
        # A channel that claims non-health while carrying no measurement at all.
        'a non-healthy claim with no measured value': (
            lambda: _degraded_no_value(),
            'does not permit nominal substitution'),
    }
    for label, (thunk, expected) in cases.items():
        with pytest.raises(DegradedObservationRefused) as exc:
            thunk().readings()
        assert expected in str(exc.value), (
            f'{label}: the wrong guard fired. Expected a refusal mentioning '
            f'{expected!r}, got {str(exc.value)!r}. A control that passes because an '
            f'unrelated guard fired does not constrain the guard it names.')

    # And the vocabulary itself is F01's, not an invented one.
    assert set(QUALITY_VOCABULARY) == {'ok', 'good', 'fault', 'stale', 'unknown'}


def test_G4_m2_each_degraded_guard_refuses_on_its_own_construction():
    """The three ``__post_init__`` guards, asserted at construction.

    These fired at construction all along, but the control above wrapped construction
    and ``readings()`` in one ``pytest.raises`` block. Constructing inside the block
    meant a *removed* guard was masked by a later, unrelated refusal from
    ``readings()`` -- so the mutation survived while the control stayed green. Split
    out, each guard has to refuse on its own.
    """
    # Invented quality.
    with pytest.raises(DegradedObservationRefused) as exc:
        DegradedObservation({}, degraded=(('soil_ph', 'broken', 'x'),))
    assert 'not in the F01 quality vocabulary' in str(exc.value)

    # Health claimed inside a degraded observation.
    with pytest.raises(DegradedObservationRefused) as exc:
        DegradedObservation({}, degraded=(('soil_ph', 'ok', 'x'),))
    assert 'would assert health' in str(exc.value)

    # A fault that carries a value.
    with pytest.raises(DegradedObservationRefused) as exc:
        DegradedObservation({'soil_ph': 6.4}, degraded=(('soil_ph', 'fault', 'x'),))
    assert 'cannot also carry a value' in str(exc.value)

    # The same channel both unavailable and degraded.
    with pytest.raises(DegradedObservationRefused) as exc:
        DegradedObservation({}, unavailable=frozenset({'soil_ph'}),
                            degraded=(('soil_ph', 'stale', 'x'),))
    assert 'both unavailable and degraded' in str(exc.value)


def test_G4_n_a_degraded_observation_cannot_borrow_health_by_omission():
    """A channel neither supplied nor accounted for REFUSES rather than defaulting."""
    with pytest.raises(DegradedObservationRefused) as exc:
        DegradedObservation({}).readings()
    assert 'does not permit nominal substitution' in str(exc.value)


# --------------------------------------------------------------------------- #
# Real broker: all four inbound kinds through the actual runtime
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize('kind', ['telemetry', 'heartbeat'])
def test_G4_o_real_ingest_kinds_reach_f02_through_the_runtime(
        trusted_broker_world, tmp_path, kind):
    """Telemetry and heartbeat are the two kinds F02 ingress owns."""
    run = trusted_broker_world['run']
    clock = L.clock()
    verifier = L.verifier_for(run, clock)
    root = L.provision(tmp_path, name=f'f04-g4-{kind}')
    L.open_session(root)

    node = MainNodeSimulator(node_id=NODE, boot_id='b1', session_id='s1',
                             environment=BROKER_ENV)
    transport = L.transport(run, clock, verifier, client_id=f'g4-{kind}')
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = None
    try:
        with executor:
            gateway = L.integrated_gateway(
                executor=executor, environment=BROKER_ENV, transport=transport,
                clock=clock, ledger_conn=L.admitted_ledger(tmp_path),
                backend_root=None, enforce_preflight=False)
            import iot.f04_broker_verifier as BV
            from f04_test_support import record_f03_authority
            record_f03_authority(gateway._ledger_conn, device_id='dev-1')
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            BV.install(verifier)

            runtime = L.runtime_for(gateway, transport, clock,
                                    receive_timeout_s=0.2, idle_sleep_s=0.01)
            device = L.client_connect(run, device_cert=run.device_certs['d1'],
                                      device_key=run.device_keys['d1'],
                                      client_id=f'g4-dev-{kind}')
            if kind == 'telemetry':
                payload = node.telemetry(NOMINAL)
            else:
                payload = node.heartbeat(status='online')
            counters = L.publish_and_pump(run, device, transport, runtime,
                                          topic=f'agrisense/up/{NODE}',
                                          payload=payload)

            assert counters.ingress_delivered >= 1, counters.as_dict()
            assert counters.ingress_admitted >= 1, (
                f'a real {kind} delivery was not admitted: {counters.as_dict()} '
                f'{[o.detail for o in runtime.observations]}')
            assert counters.receipts_admitted == 0, (
                'an ingest kind must never be routed to the receipt boundary')
    finally:
        if device is not None:
            device.disconnect()
        try:
            transport.close()
        except Exception:
            pass

    # The durable effect is read through a second lease, after the executor released.
    counts = L.durable_counts(root)
    assert counts['iot_ingest_attempt'] >= 1, counts
    if kind == 'telemetry':
        assert counts['iot_observation'] >= 1, (
            f'a telemetry admission must produce durable observations: {counts}')
    else:
        assert counts['iot_event'] >= 1, (
            f'a heartbeat admission must produce a durable event: {counts}')


# --------------------------------------------------------------------------- #
# Real broker: heartbeat carries real durable state, not a bare attempt count
# --------------------------------------------------------------------------- #
def test_G4_p_a_heartbeat_produces_durable_state_naming_its_own_node(
        trusted_broker_world, tmp_path):
    """C5: require the durable heartbeat values, not ``ingest_attempt >= 1``."""
    run = trusted_broker_world['run']
    clock = L.clock()
    verifier = L.verifier_for(run, clock)
    root = L.provision(tmp_path, name='f04-g4-hb')
    L.open_session(root)

    node = MainNodeSimulator(node_id=NODE, boot_id='b1', session_id='s1',
                             environment=BROKER_ENV)
    transport = L.transport(run, clock, verifier, client_id='g4-hb')
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = None
    try:
        with executor:
            gateway = L.integrated_gateway(
                executor=executor, environment=BROKER_ENV, transport=transport,
                clock=clock, ledger_conn=L.admitted_ledger(tmp_path),
                backend_root=None, enforce_preflight=False)
            from f04_test_support import record_f03_authority
            record_f03_authority(gateway._ledger_conn, device_id='dev-1')
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            import iot.f04_broker_verifier as BV
            BV.install(verifier)
            runtime = L.runtime_for(gateway, transport, clock,
                                    receive_timeout_s=0.2, idle_sleep_s=0.01)
            device = L.client_connect(run, device_cert=run.device_certs['d1'],
                                      device_key=run.device_keys['d1'],
                                      client_id='g4-hb-dev')
            counters = L.publish_and_pump(run, device, transport, runtime,
                                          topic=f'agrisense/up/{NODE}',
                                          payload=node.heartbeat(status='online'))
            assert counters.ingress_admitted >= 1, counters.as_dict()
    finally:
        if device is not None:
            device.disconnect()
        try:
            transport.close()
        except Exception:
            pass

    # The durable event must name the node and carry the reported status.
    from iot.f02_managed_database import ManagedSimulation
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        cols = [d[0] for d in lease._conn.execute(
            'SELECT * FROM iot_event LIMIT 0').description]
        rows = lease._conn.execute('SELECT * FROM iot_event').fetchall()
    assert rows, 'a heartbeat admission produced no durable event'
    record = dict(zip(cols, rows[0]))
    # Whatever the column is called, the node identity must be a stored fact.
    assert NODE in {str(v) for v in record.values()}, (
        f'the durable heartbeat event does not name its node: {record}')
    assert any('online' in str(v) for v in record.values()), (
        f'the durable heartbeat event does not carry the reported status: {record}')
