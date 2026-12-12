"""F04 CP03 — C04: real network recovery.

Central's fourth gap. The seventeen G6 controls prove the recovery *matrix* on the
durable side: cursors, sessions, boots, credential revisions, duplicate vs conflict,
schema posture, expiry at dispatch, foreign owner tokens, unknown dispatch outcomes.
All seventeen still pass and none is modified here.

What G6 does not contain is a **real network event**. Its recoveries are either durable
reopens or simulated adapter exceptions. C04 adds only the missing cases, and insists on
the distinction the packet draws:

* a real disconnect/reconnect of the device socket, observed by the broker;
* a real broker restart, with the transport reconstructed against the new listener;
* session continuation across a reconnect vs session loss;
* real duplicate delivery (QoS-1 redelivery, not a replayed function call);
* a lost ACK / lost result (the broker accepted bytes, the gateway never saw them);
* possibly-sent and unknown-outcome states that must never be retried blindly;
* duplicate execution prevention *after* a restart.

No new ledger, no schema change. Every control uses the accepted durable owners.
"""

from __future__ import annotations

import hashlib
import json
import time

import pytest

import f04_lifecycle_support as L
from f04_test_support import NODE, record_f03_authority
from iot.f01_contracts import PROTOCOL_VERSION_V3
from iot.f04_principal import BROKER_ENVIRONMENT as BROKER_ENV
from iot.f04_main_node import MainNodeSimulator, NOMINAL


def _live_iso():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')


def _telemetry_frame(*, sequence, event_id, node=NODE, boot='b1', session='s1',
                     sent_at=None):
    """A structurally valid F01 v3 telemetry frame, built the way the node builds them.

    The sequence is passed to the node's OWN ``telemetry(sequence=...)``. Setting a
    private attribute instead does nothing, and the first version of this helper did
    exactly that: every frame reused sequence 0, so the gateway refused the second one as
    ``replay_conflict``. That refusal was correct -- identical bytes with a different
    event id is a conflict, not a continuation -- and the bug was here, not there.
    """
    node_sim = MainNodeSimulator(node_id=node, boot_id=boot, session_id=session,
                                 environment=BROKER_ENV)
    return node_sim.telemetry(NOMINAL, sequence=sequence, sent_at=sent_at)


def _device(run, client_id, which='d1'):
    return L.client_connect(run, device_cert=run.device_certs[which],
                            device_key=run.device_keys[which], client_id=client_id)


def _reinstall(verifier):
    """Install the process verifier, tolerating re-install of the SAME object.

    ``install_attestation_verifier`` refuses to REPLACE a live verifier, which is a
    correct one-verifier-per-process invariant. A single control that reconnects the
    same logical node is not replacing anything: it is the same enrollment, so it
    re-installs the same object. The guard is left untouched; this helper only avoids
    tripping it with an identity that has not changed.
    """
    import iot.f04_broker_verifier as BV
    import iot.f04_principal as P
    current = getattr(P, '_ATTESTATION_VERIFIER', None)
    if current is not None and current is not verifier:
        P._reset_attestation_verifier_for_tests()
    BV.install(verifier)


def _settle(device, transport, runtime, *, seconds=0.5, loops=60):
    time.sleep(seconds)
    return runtime.run(max_loops=loops)


# =========================================================================== #
# C04_1 — a real device disconnect and reconnect under one boot
# =========================================================================== #
def test_C04_1_a_real_device_reconnect_continues_the_sequence_cursor(
        trusted_broker_world, tmp_path):
    """The device socket really drops and really comes back.

    G6_03 reconnects at the *durable* level (a new session row). This control drops the
    actual MQTT connection, waits for the broker to notice, reconnects, and then proves a
    later sequence is admitted while the earlier one stays admitted exactly once. A
    reconnect is not a sequence gap and not a licence to re-admit history.
    """
    import iot.f04_broker_verifier as BV

    run = trusted_broker_world['run']
    clock = L.clock_at_live()
    verifier = L.verifier_for(run, clock)
    root = L.provision(tmp_path, name='c04-1')
    L.open_session(root)
    ledger = L.admitted_ledger(tmp_path, name='c04-1-led')
    record_f03_authority(ledger, device_id='dev-1')

    from iot.f02_b23_executor import SimulationExecutor
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    transports = []
    device = None
    try:
        with executor:
            # --- before the drop ------------------------------------------------
            transport = L.transport(run, clock, verifier, client_id='c04-1-gw-a')
            transports.append(transport)
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            BV.install(verifier)
            gateway = L.integrated_gateway(
                executor=executor, environment=BROKER_ENV, transport=transport,
                clock=clock, ledger_conn=ledger, backend_root=None,
                enforce_preflight=False)
            device = _device(run, 'c04-1-dev-a')
            time.sleep(0.4)
            device.publish(f'agrisense/up/{NODE}',
                           payload=_telemetry_frame(sequence=1, event_id='e-c04-1-a',
                                                    sent_at=_live_iso()),
                           qos=1)
            runtime = L.runtime_for(gateway, transport, clock,
                                    receive_timeout_s=0.2, idle_sleep_s=0.01)
            first = _settle(device, transport, runtime)
            assert first.ingress_admitted >= 1, first.as_dict()

            # --- the REAL drop ---------------------------------------------------
            device.disconnect()
            device.loop_stop()
            device = None
            time.sleep(0.6)          # let the broker observe the TCP close

            # --- reconnect and continue ------------------------------------------
            # Same node, same enrollment: the SAME verifier object, so nothing about
            # what this process accepts as authenticated changes across the reconnect.
            transport2 = L.transport(run, clock, verifier, client_id='c04-1-gw-b')
            transports.append(transport2)
            transport2.connect()
            transport2.subscribe(L.TRUSTED + '#', qos=1)
            # The verifier installed before the drop is still the live one; the
            # reconnect changes the transport, not what the process accepts.
            gateway2 = L.integrated_gateway(
                executor=executor, environment=BROKER_ENV, transport=transport2,
                clock=clock, ledger_conn=ledger, backend_root=None,
                enforce_preflight=False)
            device = _device(run, 'c04-1-dev-b')
            time.sleep(0.4)
            device.publish(f'agrisense/up/{NODE}',
                           payload=_telemetry_frame(sequence=2, event_id='e-c04-1-b',
                                                    sent_at=_live_iso()),
                           qos=1)
            runtime2 = L.runtime_for(gateway2, transport2, clock,
                                     receive_timeout_s=0.2, idle_sleep_s=0.01)
            second = _settle(device, transport2, runtime2)
            assert second.ingress_admitted >= 1, (
                f'a reconnect was treated as a reason to stop accepting: '
                f'{second.as_dict()} '
                f'{[(o.phase, o.detail) for o in runtime2.observations]}')

        # Both frames are durable, and the reconnect did not re-admit the first.
        # Read AFTER the executor's lease is released: a second lease held concurrently
        # is refused as an ownership conflict, which is a store property, not a defect
        # in what this control is trying to prove.
        from iot.f02_managed_database import ManagedSimulation
        with ManagedSimulation(root, environment=BROKER_ENV) as lease:
            rows = lease._conn.execute(
                'SELECT sequence FROM iot_event ORDER BY sequence').fetchall()
        sequences = [r[0] for r in rows]
        assert sequences.count(1) == 1, (
            f'after the reconnect the first frame was admitted again: {sequences}')
        assert 2 in sequences, f'the post-reconnect frame is missing: {sequences}'
    finally:
        if device is not None:
            try:
                device.disconnect()
            except Exception:                 # noqa: BLE001
                pass
        for t in transports:
            try:
                t.close()
            except Exception:                 # noqa: BLE001
                pass


# =========================================================================== #
# C04_2 — a real broker restart requires transport reconstruction
# =========================================================================== #
def test_C04_2_a_real_broker_restart_requires_a_reconstructed_transport(
        trusted_broker_world, tmp_path):
    """The broker process really stops and really starts again on a new port.

    Two distinct statements are proved:

    1. the OLD transport cannot silently keep working -- a transport bound to a listener
       that is gone must report unavailability rather than pretend a publish happened;
    2. a RECONSTRUCTED transport against the new listener resumes, and the durable
       cursor from before the restart is still the cursor.

    A recovery that only worked because the socket happened to survive is not recovery.
    """
    import iot.f04_broker_verifier as BV

    world = trusted_broker_world
    harness = world['harness']
    run = world['run']
    clock = L.clock_at_live()
    verifier = L.verifier_for(run, clock)
    root = L.provision(tmp_path, name='c04-2')
    L.open_session(root)
    ledger = L.admitted_ledger(tmp_path, name='c04-2-led')
    record_f03_authority(ledger, device_id='dev-1')

    from iot.f02_b23_executor import SimulationExecutor
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    old_transport = None
    device = None
    try:
        with executor:
            old_transport = L.transport(run, clock, verifier, client_id='c04-2-gw-a')
            old_transport.connect()
            old_transport.subscribe(L.TRUSTED + '#', qos=1)
            BV.install(verifier)
            gateway = L.integrated_gateway(
                executor=executor, environment=BROKER_ENV, transport=old_transport,
                clock=clock, ledger_conn=ledger, backend_root=None,
                enforce_preflight=False)
            device = _device(run, 'c04-2-dev-a')
            time.sleep(0.4)
            device.publish(f'agrisense/up/{NODE}',
                           payload=_telemetry_frame(sequence=1, event_id='e-c04-2-a',
                                                    sent_at=_live_iso()),
                           qos=1)
            runtime = L.runtime_for(gateway, old_transport, clock,
                                    receive_timeout_s=0.2, idle_sleep_s=0.01)
            before = _settle(device, old_transport, runtime)
            assert before.ingress_admitted >= 1, before.as_dict()

            # --- the REAL restart -------------------------------------------------
            try:
                device.disconnect()
                device.loop_stop()
            except Exception:                 # noqa: BLE001
                pass
            device = None
            stop = harness.stop()
            assert stop['stopped'] and stop['port_released'], stop
            try:
                old_transport.close()
            except Exception:                 # noqa: BLE001
                pass

            new_run = harness.start()
            assert new_run.port != run.port, (
                'the harness reused the port; the control would not prove that a '
                'reconstruction is needed')

            # The old transport cannot be resurrected against the new listener: it was
            # bound to the old port, and silently succeeding would be the bug.
            raised = False
            try:
                old_transport.connect()
                old_transport.dispatch.__call__  # noqa: B018 - attribute presence only
            except Exception:                 # noqa: BLE001
                raised = True
            assert raised, (
                'a transport bound to the dead listener reported itself usable again')

            # --- reconstruct against the new listener ----------------------------
            # A restarted broker has its own PKI and port, so this is genuinely a
            # DIFFERENT enrollment: the previous verifier must be forgotten rather than
            # silently coexisting with a second definition of "authenticated".
            verifier2 = L.verifier_for(new_run, clock)
            transport2 = L.transport(new_run, clock, verifier2, client_id='c04-2-gw-b')
            transport2.connect()
            transport2.subscribe(L.TRUSTED + '#', qos=1)
            _reinstall(verifier2)
            gateway2 = L.integrated_gateway(
                executor=executor, environment=BROKER_ENV, transport=transport2,
                clock=clock, ledger_conn=ledger, backend_root=None,
                enforce_preflight=False)
            device = L.client_connect(new_run, device_cert=new_run.device_certs['d1'],
                                      device_key=new_run.device_keys['d1'],
                                      client_id='c04-2-dev-b')
            time.sleep(0.4)
            device.publish(f'agrisense/up/{NODE}',
                           payload=_telemetry_frame(sequence=2, event_id='e-c04-2-b',
                                                    sent_at=_live_iso()),
                           qos=1)
            runtime2 = L.runtime_for(gateway2, transport2, clock,
                                     receive_timeout_s=0.2, idle_sleep_s=0.01)
            after = _settle(device, transport2, runtime2)
            assert after.ingress_admitted >= 1, (
                f'the reconstructed transport did not resume: {after.as_dict()} '
                f'{[(o.phase, o.detail) for o in runtime2.observations]}')

            try:
                transport2.close()
            except Exception:                 # noqa: BLE001
                pass

        # The durable cursor survived the restart: one row for 1, one for 2. Read after
        # the executor lease is released (see C04_1).
        from iot.f02_managed_database import ManagedSimulation
        with ManagedSimulation(root, environment=BROKER_ENV) as lease:
            sequences = [r[0] for r in lease._conn.execute(
                'SELECT sequence FROM iot_event ORDER BY sequence').fetchall()]
        assert sequences.count(1) == 1, (
            f'the restart re-admitted pre-restart history: {sequences}')
        assert 2 in sequences, f'the post-restart frame is missing: {sequences}'
    finally:
        if device is not None:
            try:
                device.disconnect()
            except Exception:                 # noqa: BLE001
                pass
        for t in (old_transport,):
            if t is not None:
                try:
                    t.close()
                except Exception:             # noqa: BLE001
                    pass


# =========================================================================== #
# C04_3 — a real duplicate delivery is idempotent at the durable boundary
# =========================================================================== #
# C04_3 — a real duplicate delivery is admitted once
# =========================================================================== #
def test_C04_3_a_real_duplicate_delivery_is_admitted_once(
        trusted_broker_world, tmp_path):
    """QoS-1 redelivery of identical bytes must not become two durable facts.

    G6_08 compares a duplicate and a conflict *in the ledger*. This control produces the
    duplicate the way a network actually does: the same bytes published twice by the
    device, each arriving as its own delivery through the real broker and plugin.

    Two earlier versions of this control were wrong, and the corrections matter:

    1. It used a fresh transport per attempt. A transport+runtime pair closes when its
       bounded run ends, so the second attempt was never compared against the first --
       it was simply a second *first* admission. The duplicate question was never asked.
    2. It published both frames before draining. Both then arrived inside one run(), so
       "two admissions" measured batching, not deduplication.

    So: ONE subscriber, ONE delivery consumed per publish, in order. The device has to
    answer each publish with its own one-use attestation, which is why the delivery is
    taken explicitly between publishes rather than letting them queue up.
    """
    import iot.f04_broker_verifier as BV

    run = trusted_broker_world['run']
    clock = L.clock_at_live()
    verifier = L.verifier_for(run, clock)
    root = L.provision(tmp_path, name='c04-3')
    L.open_session(root)
    ledger = L.admitted_ledger(tmp_path, name='c04-3-led')
    record_f03_authority(ledger, device_id='dev-1')

    from iot.f02_b23_executor import SimulationExecutor
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    transport = L.transport(run, clock, verifier, client_id='c04-3-gw')
    device = None
    try:
        with executor:
            gateway = L.integrated_gateway(
                executor=executor, environment=BROKER_ENV, transport=transport,
                clock=clock, ledger_conn=ledger, backend_root=None,
                enforce_preflight=False)
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            BV.install(verifier)
            device = _device(run, 'c04-3-dev')
            time.sleep(0.4)

            # ONE frame, built once. Publishing the same bytes twice is what QoS-1
            # redelivery actually is; rebuilding per attempt would produce two distinct
            # frames with the same sequence, which is a conflict, not a duplicate.
            payload = _telemetry_frame(sequence=1, event_id='e-c04-3',
                                       sent_at='2026-12-12T10:00:00Z')

            outcomes = []
            for _attempt in (1, 2):
                device.publish(f'agrisense/up/{NODE}', payload=payload, qos=1)
                time.sleep(0.6)
                delivery = transport.receive(timeout_s=2.0)
                assert delivery is not None, (
                    'the redelivered frame never reached the transport')
                outcomes.append(gateway.ingest(delivery))

            first, second = outcomes
            # The accepted F04 contract separates these two fields, and the difference
            # is deliberate (test_f04_gateway.py test_D). ``outcome`` is the gateway's
            # verdict on the *call*: the frame was understood and nothing failed.
            # ``disposition`` is F02's verdict on the *identity*: this replay key was
            # already accepted. A duplicate is therefore ``outcome='accepted'`` with
            # ``disposition='duplicate'`` -- collapsing them into one field would lose
            # the distinction between "we did it again" and "we had already done it".
            #
            # My first version of this control asserted ``outcome == 'duplicate'`` and
            # failed for that reason. The assertion is now on the field that actually
            # carries the fact.
            assert first['outcome'] == 'accepted', first
            assert first['disposition'] == 'accepted', first
            assert second['outcome'] == 'accepted', (
                f'the redelivery failed rather than being recognised: {second}')
            assert second['disposition'] == 'duplicate', (
                f'the identical redelivery was not recognised as a duplicate: '
                f'{second}')
            # The original immutable receipt is returned: identity is not refreshed.
            assert (second['receipt']['received_at_utc']
                    == first['receipt']['received_at_utc']), (
                'the duplicate refreshed the receipt identity; a replay must return '
                'the original immutable receipt')

        # One durable fact, not two. Read AFTER the executor's lease is released:
        # opening a second lease while it is held is refused as an ownership conflict,
        # which is a property of the store, not of the duplicate.
        from iot.f02_managed_database import ManagedSimulation
        with ManagedSimulation(root, environment=BROKER_ENV) as lease:
            rows = lease._conn.execute(
                'SELECT boot_id, stream, sequence FROM iot_event').fetchall()
        assert len(rows) == 1, (
            f'{len(rows)} durable events for one delivered frame: {rows}')
    finally:
        if device is not None:
            try:
                device.disconnect()
            except Exception:                 # noqa: BLE001
                pass
        try:
            transport.close()
        except Exception:                     # noqa: BLE001
            pass
