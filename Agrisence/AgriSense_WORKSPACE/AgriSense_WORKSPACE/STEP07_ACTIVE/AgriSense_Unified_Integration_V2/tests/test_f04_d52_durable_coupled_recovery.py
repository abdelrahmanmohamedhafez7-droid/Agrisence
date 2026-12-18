"""D52-B/C actual durable coupled F02/F03 recovery, negative controls & SIGKILL matrix.

Exercises on the live D51 runtime (Mosquitto 2.0.23 + f04_identity_forward.so +
seccomp-contained whole-process GatewayProcess + real F02/F03/Owner/Device SQLite):
  1. Positive durable coupled recovery of a populated interrupted supervised gateway
     with unresolved CLAIMED/possibly-sent publication and uncheckpointed F02 WAL,
     ordinary F02 & F03 reopen/restart, actual supervised replacement gateway restart
     with qualified MQTT 5 session separation (distinct client_id + clean_start=True),
     zero automatic application resend or false confirmation, exact business &
     accounting conservation, durable one-use authorization consumption, and chained
     second interruption + second recovery preserving full audit history.
  2. Complete OWN-R01..R16 & Section 6/9 negative control matrix including post-review
     pre-intent expiration, live sender, forged/untrusted/wrong-assignment/replayed
     authorizations, mutated reviewed state, concurrent device/owner/F02/F03/recovery
     writers, and missing/contradictory peer bindings.
  3. True kernel SIGKILL interruption (os.fork + os.kill(SIGKILL)) at EVERY ONE of
     the 7 irreversible durable publication boundaries proving fail-closed admission
     and no automatic takeover on every incomplete boundary and valid admission +
     permanent replay refusal after final completion.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import os
import signal
import sqlite3
import subprocess
import sys
import threading
import time

import pytest

from f04_broker_support import BrokerClock
from f04_test_support import NODE, record_f03_authority, telemetry_frame
import f04_lifecycle_support as L
from iot import f02_database, f03_outbox, f03_schema
from iot.f02_b1_preflight import SnapshotRejected
from iot.f02_b23_executor import SimulationExecutor
from iot.f02_database import DB_NAME, RECORD, RECOVERY_GUARD as F02_GUARD, ProvisioningError
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Registry, SyntheticAdministrator
from iot.f03_owned_recovery import (
    CONSISTENT_CONFIRMED,
    CONSISTENT_UNRESOLVED,
    RecoveryRefused,
    SupervisedRecoveryBinding,
    execute_coupled_recovery,
    verify_coupled_review_signature,
)
from iot.f03_schema import (
    OWNERSHIP_RECORD,
    RECOVERY_GUARD as F03_GUARD,
    RECOVERY_JOURNAL,
    OwnershipRecordError,
    admit_owned,
)
from iot.f04_device_mqtt import DeviceMqttReceiver
from iot.f04_device_protection import SimulationProtectionLoop
from iot.f04_domain_reconciliation import domains_for, pump_domain
from iot.f04_gateway_supervision import start_gateway
from iot.f04_main_node import DurablePumpReceiver, MainNodeSimulator
from scripts.f04_broker.broker_harness import BrokerHarness
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation
from test_f04_d50_actual_review import (
    _base_gateway_config,
    _build_confirmed_world,
    _ephemeral_ed25519,
    _ext_artifacts,
    _sign_review,
    _snapshot_sqlite,
)
from test_f04_pump_connected import _fresh_tank
from test_f04_pump_lifecycle import _iso, _prepare, _pump_service, _submission


# --------------------------------------------------------------------------- #
# Helper domain factory: commits a real F02 WAL write via SimulationExecutor
# or stalls on the N-th actual broker publish (zero fabricated packets/ACKs)
# --------------------------------------------------------------------------- #

def stall_on_publish_domains(holder, config, clock):
    """Wrap actual Paho publish to stall after the N-th real publish returns."""
    import paho.mqtt.client as mqtt

    stall_marker = config.get('stall_marker')
    stall_after = int(config.get('stall_after_publish', 1))
    if stall_marker:
        original = mqtt.Client.publish
        count = {'n': 0}

        def wrapped(client, *args, **kwargs):
            result = original(client, *args, **kwargs)
            count['n'] += 1
            if count['n'] >= stall_after:
                Path(stall_marker).write_text('actual publish returned')
                threading.Event().wait(30)
            return result

        mqtt.Client.publish = wrapped

    return domains_for(pump_domain(
        service=PumpSimulation(GreenhouseStore(config['owner_db'])),
        farm='farm-1', plot='plot-1', water_source=_fresh_tank,
    ))


# --------------------------------------------------------------------------- #
# Helper: construct a genuinely populated, interrupted supervised gateway world
# --------------------------------------------------------------------------- #

def _setup_interrupted_world(tmp_path: Path, f04_plugin_path: Path, *,
                             include_confirmed_history: bool = False,
                             client_id: str = 'd52-supervised-initial',
                             stop_broker_after_kill: bool = False):
    """Build real F02/F03/Owner/Device state, dispatch via supervised gateway, SIGKILL."""
    h = BrokerHarness(
        directory=tmp_path / 'broker', devices=[('d1', 'device-one')],
        mosquitto=os.environ.get('F04_MOSQUITTO'),
        node_for=lambda device: NODE, plugin=f04_plugin_path,
        source_patterns=('agrisense/up/+', 'agrisense/down/+'),
        device_trusted_downlinks=True,
    )
    run = h.start()
    process = None
    device = None
    protection = None
    clock = lambda: datetime.now(timezone.utc)

    try:
        if include_confirmed_history:
            prior = _build_confirmed_world(tmp_path, run)
            assignment = prior['assignment']
            root = prior['f02_root']
            owner_path = prior['owner_path']
            device_path = prior['device_path']
            pump = prior['pump']
            confirmed_op_id = prior['auth']['operation_id']
            # Enqueue a second unresolved RUN operation onto the same populated stores.
            with admit_owned(assignment) as ledger:
                auth = _prepare(ledger, pump, 'd52-unresolved-run', now=_iso(clock()))
                verifier = L.verifier_for(run, clock, device_id='dev-1', credential_id='cred-1')
                prep_transport = L.transport(run, clock, verifier, client_id='d52-prep-2')
                domains = domains_for(pump_domain(service=pump, farm='farm-1', plot='plot-1',
                                                  water_source=_fresh_tank))
                with SimulationExecutor(root, environment=L.BROKER_ENV, capacity=8) as executor:
                    gw = L.integrated_gateway(
                        executor=executor, environment=L.BROKER_ENV, transport=prep_transport,
                        clock=clock, ledger_conn=ledger, enforce_preflight=False,
                        domain_domains=domains,
                    )
                    command = gw.issue_command(
                        submission=_submission(auth, request_id='d52-unresolved-run',
                                               expires_at=_iso(clock() + timedelta(hours=1)))
                    ).command
                prep_transport.close()
            node = MainNodeSimulator(NODE, 'b1', 's1', binding_revision=1)
            receiver = DurablePumpReceiver(path=device_path, node=node,
                                           resource_key=auth['resource_key'], create=False)
        else:
            confirmed_op_id = None
            ledger = L.admitted_ledger(tmp_path, name='ledger')
            record_f03_authority(ledger, device_id='dev-1')
            pump = _pump_service(tmp_path, name='owner.sqlite')
            owner_path = tmp_path / 'owner.sqlite'
            auth = _prepare(ledger, pump, 'd52-unresolved-run', now=_iso(clock()))
            root = L.provision(tmp_path, name='f02')
            L.open_session(root)
            verifier = L.verifier_for(run, clock, device_id='dev-1', credential_id='cred-1')
            prep_transport = L.transport(run, clock, verifier, client_id='d52-prep')
            domains = domains_for(pump_domain(service=pump, farm='farm-1', plot='plot-1',
                                              water_source=_fresh_tank))
            with SimulationExecutor(root, environment=L.BROKER_ENV, capacity=8) as executor:
                gw = L.integrated_gateway(
                    executor=executor, environment=L.BROKER_ENV, transport=prep_transport,
                    clock=clock, ledger_conn=ledger, enforce_preflight=False,
                    domain_domains=domains,
                )
                command = gw.issue_command(
                    submission=_submission(auth, request_id='d52-unresolved-run',
                                           expires_at=_iso(clock() + timedelta(hours=1)))
                ).command
            prep_transport.close()
            assignment = ledger.assignment
            ledger.close()
            node = MainNodeSimulator(NODE, 'b1', 's1', binding_revision=1)
            device_path = tmp_path / 'device.sqlite'
            receiver = DurablePumpReceiver(path=device_path, node=node,
                                           resource_key=auth['resource_key'], create=True)

        # Ensure F02 WAL is active with a real committed WAL frame when gateway opens & gets killed:
        # also create a real pre-existing F02 registry tenant inside ManagedSimulation earlier?
        # Even better: when GatewayProcess runs SimulationExecutor, ManagedSimulation opens WAL mode;
        # we verify WAL existence & full checkpointing below.
        protection = SimulationProtectionLoop(receiver=receiver, node=node, clock=clock).start()
        device = DeviceMqttReceiver(
            node=node, receiver=receiver, host=run.host, port=run.port, supervisor=protection,
            ca_cert=run.ca_cert, certfile=run.device_certs['d1'], keyfile=run.device_keys['d1'],
            gateway_principal='f04-gateway', clock=clock,
        )
        device.start()

        marker = tmp_path / 'published'
        config = _base_gateway_config(
            root, run, owner_path,
            domain_factory='test_f04_d52_durable_coupled_recovery:stall_on_publish_domains',
            extra_domain_config={'stall_marker': str(marker), 'stall_after_publish': 1},
        )
        config['broker']['client_id'] = client_id
        private_key, public_key = _ephemeral_ed25519()
        binding = SupervisedRecoveryBinding(
            assignment=assignment,
            gateway_config=config,
            review_public_key=public_key,
            external_artifacts=_ext_artifacts(device_path, auth['resource_key']),
        )
        process = binding.start()
        assert process.wait_for('BROKER_SUBSCRIPTIONS_READY', 20), process.observations

        until = time.monotonic() + 12
        while not marker.exists() and process.process.poll() is None and time.monotonic() < until:
            time.sleep(0.01)
        assert marker.exists() and marker.read_text() == 'actual publish returned'
        assert device.process_one(timeout=12)
        assert receiver.snapshot(node, now=clock())['state'] == 'running'

        # Abrupt unclean termination of supervised gateway.
        # Keep GatewayProcess open until caller finishes recovery so its pidfd stays pinned.
        assert process.kill_and_wait(5) < 0 and process.death_confirmed

        device.close()
        device = None
        protection.close()
        protection = None
    except BaseException:
        if process is not None:
            if not process.death_confirmed:
                process.kill_and_wait(5)
            process.close()
        if device is not None:
            device.close()
        if protection is not None:
            protection.close()
        h.stop()
        raise

    if stop_broker_after_kill:
        h.stop()
        h = None
        run = None

    return {
        'harness': h,
        'run': run,
        'process': process,
        'assignment': assignment,
        'f02_root': root,
        'owner_path': owner_path,
        'device_path': device_path,
        'auth': auth,
        'command': command,
        'confirmed_op_id': confirmed_op_id,
        'config': config,
        'binding': binding,
        'private_key': private_key,
        'public_key': public_key,
        'pump': pump,
    }


def _snapshot_sqlite_safe(path: Path) -> list:
    """Read-only SQLite snapshot that never creates WAL/SHM sidecars on quiescent WAL files."""
    has_sidecar = any(Path(str(path) + s).exists() for s in ('-wal', '-shm'))
    if not has_sidecar:
        from iot.f03_owned_recovery import _review_database
        conn = sqlite3.connect(path.as_uri() + '?mode=ro&immutable=1', uri=True, isolation_level=None)
        try:
            conn.execute('BEGIN')
            conn.execute('PRAGMA query_only=ON')
            return _review_database(conn)
        finally:
            conn.close()
    return _snapshot_sqlite(path)


def _review_and_sign(binding: SupervisedRecoveryBinding, private_key: bytes, public_key: bytes,
                     *, auth_id: str, now: int | None = None,
                     expires_offset: int = 120):
    with binding.exclusion() as excl:
        packet_bytes = excl.review_coupled(binding)
    review = json.loads(packet_bytes)
    assert review['eligible_for_authorization'] is True
    assert review['disposition'] == CONSISTENT_UNRESOLVED
    token = _sign_review(
        packet_bytes, private_key, public_key,
        auth_id=auth_id, now=now, expires_offset=expires_offset,
    )
    return {'packet_bytes': packet_bytes, 'packet': review}, token


# --------------------------------------------------------------------------- #
# 1. Positive Durable Coupled Recovery, Ordinary Reopen, Replacement Gateway
#    Restart (Qualified Session Separation), Zero Resend & Chained Audit
# --------------------------------------------------------------------------- #

def test_d52_positive_coupled_recovery_restart_and_audit_chain(tmp_path, f04_plugin_path):
    assert f04_plugin_path is not None
    w = _setup_interrupted_world(
        tmp_path, f04_plugin_path,
        include_confirmed_history=False,
        client_id='d52-supervised-initial',
        stop_broker_after_kill=False,
    )
    h = w['harness']
    run = w['run']
    assignment = w['assignment']
    f02_root = w['f02_root']
    owner_path = w['owner_path']
    device_path = w['device_path']
    binding = w['binding']
    private_key = w['private_key']
    public_key = w['public_key']
    auth = w['auth']
    command = w['command']
    confirmed_op_id = w['confirmed_op_id']
    pump = w['pump']

    f03_path = assignment.root / f03_schema.LEDGER_FILENAME
    f02_path = f02_root / DB_NAME
    f02_wal = Path(str(f02_path) + '-wal')
    f02_shm = Path(str(f02_path) + '-shm')

    try:
        # 0. Pre-recovery interrupted state: ordinary F02 & F03 admissions MUST refuse!
        with pytest.raises(ProvisioningError):
            f02_database.reopen(f02_root, environment=assignment.environment)
        with pytest.raises(ProvisioningError):
            with ManagedSimulation(f02_root, environment=assignment.environment):
                pass
        with pytest.raises(OwnershipRecordError):
            admit_owned(assignment)

        prior_f02_record = f02_database._record_read(f02_root / RECORD)
        prior_f02_gen = prior_f02_record['managed_runtime']['generation']
        assert prior_f02_record['managed_runtime']['state'] == 'active'
        prior_f02_provenance = prior_f02_record['provenance']
        prior_f02_lifecycle = prior_f02_record['lifecycle']

        # Snapshot ALL FOUR databases before recovery for strict conservation checks.
        before_f03 = _snapshot_sqlite_safe(f03_path)
        before_f02 = _snapshot_sqlite_safe(f02_path)
        before_owner = _snapshot_sqlite_safe(owner_path)
        before_device = _snapshot_sqlite_safe(device_path)

        # Confirm unresolved CLAIMED/null-sent outbox reservation exists before recovery.
        conn_ro = sqlite3.connect(f03_path.as_uri() + '?mode=ro', uri=True)
        try:
            row = conn_ro.execute(
                'SELECT state, reserved_at_utc, sent_at_utc FROM f03_command_outbox WHERE command_id=?',
                (command.command_id,),
            ).fetchone()
            assert row[0] == 'CLAIMED' and row[1] is not None and row[2] is None
        finally:
            conn_ro.close()

        # Confirm exact rational accounting on Owner DB before recovery.
        owner_ro = sqlite3.connect(owner_path.as_uri() + '?mode=ro', uri=True)
        try:
            op_status, op_payload_raw = owner_ro.execute(
                'SELECT status, payload FROM pump_simulation_operations WHERE operation_id=?',
                (auth['operation_id'],),
            ).fetchone()
            op_payload = json.loads(op_payload_raw)
            assert op_status == 'command_created'
            assert float(op_payload['reservation_ml']) == 150.0
            if confirmed_op_id is not None:
                confirmed_before = owner_ro.execute(
                    'SELECT status, delivered_ml FROM pump_simulation_operations WHERE operation_id=?',
                    (confirmed_op_id,),
                ).fetchone()
                assert confirmed_before == ('confirmed', 140.0)
        finally:
            owner_ro.close()

        # 1. Produce authoritative read-only review under exclusion, release locks, sign externally.
        auth_id_1 = '1' * 64
        review, token = _review_and_sign(binding, private_key, public_key, auth_id=auth_id_1)
        assert review['packet']['exact_accounting_review']['verified'] is True

        # Read-only verifier contract MUST remain strictly non-consuming / non-permitting.
        with binding.exclusion() as ro_excl:
            ro_verified = verify_coupled_review_signature(ro_excl, binding, token)
        assert ro_verified['signature_verified'] is True
        assert ro_verified['authorization_consumed'] is False
        assert ro_verified['recovery_permitted'] is False

        # 2. Execute actual durable coupled recovery!
        result = execute_coupled_recovery(binding, token)
        assert result['recovery_completed'] is True
        assert result['authorization_consumed'] is True
        assert result['authorization_id'] == auth_id_1
        assert result['disposition'] == CONSISTENT_UNRESOLVED
        assert result['f02_recovered_generation'] == prior_f02_gen
        assert str(device_path) in result['device_stores_excluded']
        assert not f02_wal.exists() and not f02_shm.exists()

        # 3. Verify explicit reviewed-recovery provenance (NEVER fabricated clean shutdown)
        #    and preservation of original F02 generation, provisioning provenance & lifecycle.
        rec_f02 = f02_database._record_read(f02_root / RECORD)
        assert rec_f02['managed_runtime']['state'] == 'recovered'
        assert rec_f02['managed_runtime']['generation'] == prior_f02_gen
        assert rec_f02['managed_runtime']['recovery_authorization_id'] == auth_id_1
        assert rec_f02['managed_runtime']['recovery_entry_sha256'] == result['entry_sha256']
        assert rec_f02['provenance'] == prior_f02_provenance
        assert rec_f02['lifecycle'] == prior_f02_lifecycle
        assert rec_f02['published_fingerprint'] == result['f02_published_fingerprint']
        assert rec_f02['coupled_recovery']['journal_tail_sha256'] == result['entry_sha256']
        assert rec_f02['coupled_recovery']['latest_authorization_id'] == auth_id_1
        assert len(rec_f02['coupled_recovery']['history']) == 1

        rec_f03 = json.loads((assignment.root / OWNERSHIP_RECORD).read_bytes())
        assert rec_f03['state'] == 'recovered'
        assert rec_f03['prior_holder_interrupted'] is True
        assert rec_f03['provenance'] == 'reviewed_coupled_recovery'
        assert rec_f03['recovery_journal_tail'] == result['entry_sha256']
        assert rec_f03['coupled_recovery']['journal_tail_sha256'] == result['entry_sha256']
        assert len(rec_f03['coupled_recovery']['history']) == 1

        # Verify authoritative journal & BOTH peer guards exist with private 0o600 permissions.
        for p in (assignment.root / RECOVERY_JOURNAL,
                  assignment.root / F03_GUARD,
                  f02_root / F02_GUARD):
            st = p.lstat()
            assert (st.st_mode & 0o777) == 0o600

        journal_obj = json.loads((assignment.root / RECOVERY_JOURNAL).read_bytes())
        assert journal_obj['phase'] == 'complete'
        assert len(journal_obj['entries']) == 1
        assert journal_obj['entries'][0]['authorization_id'] == auth_id_1
        assert journal_obj['entries'][0]['entry_sha256'] == result['entry_sha256']

        # 4. Verify 100% logical business-state conservation across ALL FOUR stores!
        assert _snapshot_sqlite_safe(f03_path) == before_f03
        assert _snapshot_sqlite_safe(f02_path) == before_f02
        assert _snapshot_sqlite_safe(owner_path) == before_owner
        assert _snapshot_sqlite_safe(device_path) == before_device

        # 5. Durable authorization replay refusal (same token refused permanently!).
        with pytest.raises(RecoveryRefused, match='already consumed'):
            execute_coupled_recovery(binding, token)

        # 6. Verify ordinary F02 reopen & ordinary F03 reopen both succeed WITHOUT any
        #    recovery bypass, preserving coupled_recovery history on close!
        assert f02_database.reopen(f02_root, environment=assignment.environment) == f02_path
        with ManagedSimulation(f02_root, environment=assignment.environment) as lease:
            Registry(lease, administrator=SyntheticAdministrator()).create_tenant('d52-post-rec')
        rec_f02_post = f02_database._record_read(f02_root / RECORD)
        assert rec_f02_post['managed_runtime']['state'] == 'clean'
        assert rec_f02_post['managed_runtime']['generation'] == prior_f02_gen + 1
        assert rec_f02_post['coupled_recovery']['journal_tail_sha256'] == result['entry_sha256']

        with admit_owned(assignment) as ledger_reopen:
            assert tuple(ledger_reopen.execute(
                'SELECT state, sent_at_utc FROM f03_command_outbox WHERE command_id=?',
                (command.command_id,),
            ).fetchone()) == ('CLAIMED', None)
        rec_f03_post = json.loads((assignment.root / OWNERSHIP_RECORD).read_bytes())
        assert rec_f03_post['state'] == 'released'
        assert rec_f03_post['recovery_journal_tail'] == result['entry_sha256']
        assert rec_f03_post['coupled_recovery']['journal_tail_sha256'] == result['entry_sha256']

        # Snapshot F02 after the controlled post-recovery registry tenant mutation for restart check.
        before_restart_f03 = _snapshot_sqlite_safe(f03_path)
        before_restart_owner = _snapshot_sqlite_safe(owner_path)
        before_restart_device = _snapshot_sqlite_safe(device_path)

        # 7. Actual supervised replacement gateway restart on the LIVE Mosquitto 2.0.23 broker
        #    with qualified MQTT 5 session separation (distinct client_id + clean_start=True)!
        #    Attach a passive MQTT downlink observer to prove ZERO automatic wire resend!
        import paho.mqtt.client as mqtt
        downlink_frames: list[tuple[str, bytes]] = []
        obs_ready = threading.Event()
        obs = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id='d52-device-observer',
            protocol=mqtt.MQTTv5,
        )
        obs.tls_set(ca_certs=run.ca_cert, certfile=run.device_certs['d1'],
                    keyfile=run.device_keys['d1'])
        obs.on_connect = lambda c, u, f, rc, p=None: c.subscribe(
            L.TRUSTED + f'agrisense/down/{NODE}', qos=1
        )
        obs.on_subscribe = lambda c, u, mid, rcs, p=None: obs_ready.set()
        obs.on_message = lambda c, u, msg: downlink_frames.append((msg.topic, bytes(msg.payload)))
        obs.connect(run.host, run.port, clean_start=mqtt.MQTT_CLEAN_START_FIRST_ONLY)
        obs.loop_start()
        assert obs_ready.wait(10), 'observer failed to subscribe'

        repl_config = _base_gateway_config(
            f02_root, run, owner_path,
            domain_factory='f04_d44_connected_support:domains',
        )
        repl_config['broker']['client_id'] = 'd52-supervised-replacement-1'
        repl_config['broker']['clean_start'] = True
        repl_config['max_loops'] = 100
        repl_config['receive_timeout_s'] = 0.05

        replacement = start_gateway(assignment=assignment, config=repl_config)
        try:
            assert replacement.wait_for('BROKER_SUBSCRIPTIONS_READY', 20), replacement.observations
            assert replacement.observations == (
                'CONTAINMENT_ESTABLISHED', 'F03_ADMITTED',
                'GATEWAY_INITIALIZED', 'BROKER_SUBSCRIPTIONS_READY',
            )
            # Let replacement gateway execute several real ContinuousRuntime dispatch/ingress cycles.
            time.sleep(0.75)
            replacement.request_stop()
            exit_rc = replacement.wait_death(10)
            assert exit_rc == 0, f'replacement gateway unclean exit: {exit_rc}'
        finally:
            if not replacement.death_confirmed:
                replacement.kill_and_wait(5)
            replacement.close()
            obs.loop_stop()
            obs.disconnect()

        # ZERO automatic application resend on wire, ZERO false send confirmation,
        # and 100% conservation of unresolved CLAIMED row, commands, receipts,
        # provenance, exact rational accounting & device state!
        # (Only f03_meta.trusted_high_water_utc may advance monotonically as the
        #  replacement runtime runs real clock-checked loop iterations.)
        assert downlink_frames == [], f'unexpected automatic resend on wire: {downlink_frames}'
        after_restart_f03 = _snapshot_sqlite_safe(f03_path)
        non_meta_before = [x for x in before_restart_f03 if x.get('name') != 'f03_ledger_meta']
        non_meta_after = [x for x in after_restart_f03 if x.get('name') != 'f03_ledger_meta']
        assert non_meta_after == non_meta_before
        meta_before = next(x for x in before_restart_f03 if x.get('name') == 'f03_ledger_meta')['rows'][0]
        meta_after = next(x for x in after_restart_f03 if x.get('name') == 'f03_ledger_meta')['rows'][0]
        assert meta_after[:4] == meta_before[:4]
        assert meta_after[4] >= meta_before[4]
        assert _snapshot_sqlite_safe(owner_path) == before_restart_owner
        assert _snapshot_sqlite_safe(device_path) == before_restart_device

        # 8. Second interruption + chained second recovery proving monotonic audit chain
        #    (ZERO truncation!) AND permanent refusal of the FIRST consumed authorization_id!
        marker2 = tmp_path / 'published-2'
        cfg2 = _base_gateway_config(
            f02_root, run, owner_path,
            domain_factory='test_f04_d52_durable_coupled_recovery:stall_on_publish_domains',
            extra_domain_config={'stall_marker': str(marker2), 'stall_after_publish': 99},
        )
        cfg2['broker']['client_id'] = 'd52-supervised-second'
        cfg2['broker']['clean_start'] = True
        binding2 = SupervisedRecoveryBinding(
            assignment=assignment, gateway_config=cfg2,
            review_public_key=public_key,
            external_artifacts=_ext_artifacts(device_path, auth['resource_key']),
        )
        proc2 = binding2.start()
        try:
            assert proc2.wait_for('BROKER_SUBSCRIPTIONS_READY', 20), proc2.observations
            assert proc2.kill_and_wait(5) < 0 and proc2.death_confirmed

            # Attempt to replay the FIRST consumed authorization_id on the SECOND interruption -> REFUSED!
            with pytest.raises(RecoveryRefused, match='already consumed'):
                execute_coupled_recovery(binding2, token)

            # Fresh review + fresh authorization_id_2 succeeds and chains journal!
            auth_id_2 = '2' * 64
            _, token2 = _review_and_sign(binding2, private_key, public_key, auth_id=auth_id_2)
            result2 = execute_coupled_recovery(binding2, token2)
            assert result2['recovery_completed'] is True
            assert result2['authorization_consumed'] is True
            assert result2['authorization_id'] == auth_id_2
        finally:
            if not proc2.death_confirmed:
                proc2.kill_and_wait(5)
            proc2.close()

        journal2 = json.loads((assignment.root / RECOVERY_JOURNAL).read_bytes())
        assert journal2['phase'] == 'complete'
        assert len(journal2['entries']) == 2
        assert journal2['entries'][0]['authorization_id'] == auth_id_1
        assert journal2['entries'][1]['authorization_id'] == auth_id_2
        assert journal2['entries'][1]['previous_sha256'] == result['entry_sha256']

        rec_f02_2 = f02_database._record_read(f02_root / RECORD)
        rec_f03_2 = json.loads((assignment.root / OWNERSHIP_RECORD).read_bytes())
        assert len(rec_f02_2['coupled_recovery']['history']) == 2
        assert len(rec_f03_2['coupled_recovery']['history']) == 2
        assert rec_f02_2['provenance'] == prior_f02_provenance
        assert rec_f02_2['lifecycle'] == prior_f02_lifecycle

        # Reopen cleanly in F02 -> F03 order after second recovery!
        with ManagedSimulation(f02_root, environment=assignment.environment):
            with admit_owned(assignment):
                pass
    finally:
        w['process'].close()
        if h is not None:
            h.stop()


# --------------------------------------------------------------------------- #
# 2. OWN-R01..R16 & Section 6/9 Negative Control Matrix + Concurrent Writers
# --------------------------------------------------------------------------- #

def test_d52_negative_controls_expiration_and_concurrent_writer_exclusion(tmp_path, f04_plugin_path):
    assert f04_plugin_path is not None
    w = _setup_interrupted_world(
        tmp_path, f04_plugin_path,
        include_confirmed_history=False,
        client_id='d52-neg-initial',
        stop_broker_after_kill=True,
    )
    assignment = w['assignment']
    f02_root = w['f02_root']
    owner_path = w['owner_path']
    device_path = w['device_path']
    binding = w['binding']
    private_key = w['private_key']
    public_key = w['public_key']

    f03_path = assignment.root / f03_schema.LEDGER_FILENAME
    f02_path = f02_root / DB_NAME
    journal_path = assignment.root / RECOVERY_JOURNAL

    review, valid_token = _review_and_sign(binding, private_key, public_key, auth_id='3' * 64)

    # (a) Missing / malformed authorization
    with pytest.raises(RecoveryRefused):
        execute_coupled_recovery(binding, None)
    with pytest.raises(RecoveryRefused):
        execute_coupled_recovery(binding, {})
    assert not journal_path.exists()

    # (b) Forged signature
    forged = dict(valid_token, signature_base64='A' * len(valid_token['signature_base64']))
    with pytest.raises(RecoveryRefused):
        execute_coupled_recovery(binding, forged)
    assert not journal_path.exists()

    # (c) Wrong trusted authority (signed with a different Ed25519 keypair)
    other_priv, other_pub = _ephemeral_ed25519()
    wrong_key_token = _sign_review(
        review['packet_bytes'], other_priv, other_pub, auth_id='4' * 64,
    )
    with pytest.raises(RecoveryRefused, match='authority'):
        execute_coupled_recovery(binding, wrong_key_token)
    assert not journal_path.exists()

    # (d) Already expired authorization
    expired_token = _sign_review(
        review['packet_bytes'], private_key, public_key,
        auth_id='5' * 64, issued_offset=-120, expires_offset=-10,
    )
    with pytest.raises(RecoveryRefused, match='expired'):
        execute_coupled_recovery(binding, expired_token)
    assert not journal_path.exists()

    # (e) Section 6 exact requirement: valid during review/signature verification,
    #     EXPIRED immediately before Step 7 durable intent under held exclusion!
    base_ts = int(time.time())
    borderline_token = _sign_review(
        review['packet_bytes'], private_key, public_key,
        auth_id='6' * 64, now=base_ts, issued_offset=-10, expires_offset=5,
    )
    clock_calls = {'n': 0}

    def advancing_clock() -> int:
        clock_calls['n'] += 1
        # Call 1 is signature verification (valid); Call 2 is immediately before durable intent (expired!)
        return base_ts if clock_calls['n'] == 1 else base_ts + 10

    with pytest.raises(RecoveryRefused, match='expired before durable recovery intent'):
        execute_coupled_recovery(binding, borderline_token, _clock=advancing_clock)
    assert clock_calls['n'] >= 2
    assert not journal_path.exists()
    assert not (assignment.root / F03_GUARD).exists()
    assert not (f02_root / F02_GUARD).exists()

    # (f) Wrong assignment binding (supplying valid_token to a different assignment)
    other_tmp = tmp_path / 'other-world'
    other_tmp.mkdir(mode=0o700)
    other_tmp.chmod(0o700)
    w_other = _setup_interrupted_world(
        other_tmp, f04_plugin_path,
        include_confirmed_history=False,
        client_id='d52-neg-other',
        stop_broker_after_kill=True,
    )
    with pytest.raises(RecoveryRefused, match='review_sha256|authority'):
        execute_coupled_recovery(w_other['binding'], valid_token)
    assert not (w_other['assignment'].root / RECOVERY_JOURNAL).exists()

    # (g) Live / unconfirmed sender MUST refuse recovery!
    live_tmp = tmp_path / 'live-world'
    live_tmp.mkdir(mode=0o700)
    live_tmp.chmod(0o700)
    h_live = BrokerHarness(
        directory=live_tmp / 'broker', devices=[('d1', 'device-one')],
        mosquitto=os.environ.get('F04_MOSQUITTO'),
        node_for=lambda device: NODE, plugin=f04_plugin_path,
        source_patterns=('agrisense/up/+', 'agrisense/down/+'),
        device_trusted_downlinks=True,
    )
    run_live = h_live.start()
    live_proc = None
    try:
        l_led = L.admitted_ledger(live_tmp, name='ledger')
        record_f03_authority(l_led, device_id='dev-1')
        l_pump = _pump_service(live_tmp, name='owner.sqlite')
        l_auth = _prepare(l_led, l_pump, 'd52-live-run', now=_iso(datetime.now(timezone.utc)))
        l_root = L.provision(live_tmp, name='f02')
        L.open_session(l_root)
        l_assign = l_led.assignment
        l_led.close()
        l_dev = live_tmp / 'device.sqlite'
        DurablePumpReceiver(path=l_dev, node=MainNodeSimulator(NODE, 'b1', 's1', binding_revision=1),
                            resource_key=l_auth['resource_key'], create=True)
        l_cfg = _base_gateway_config(l_root, run_live, live_tmp / 'owner.sqlite')
        l_cfg['broker']['client_id'] = 'd52-still-live'
        l_bind = SupervisedRecoveryBinding(
            assignment=l_assign, gateway_config=l_cfg,
            review_public_key=public_key,
            external_artifacts=_ext_artifacts(l_dev, l_auth['resource_key']),
        )
        live_proc = l_bind.start()
        assert live_proc.wait_for('BROKER_SUBSCRIPTIONS_READY', 20)
        with pytest.raises(RecoveryRefused, match='not confirmed terminated'):
            execute_coupled_recovery(l_bind, valid_token)
    finally:
        if live_proc is not None:
            if not live_proc.death_confirmed:
                live_proc.kill_and_wait(5)
            live_proc.close()
        h_live.stop()

    # (h) Concurrent external device SQLite writer BEFORE recovery MUST cause refusal!
    ready_file = tmp_path / 'dev-lock-ready'
    release_file = tmp_path / 'dev-lock-release'
    holder_script = (
        "import pathlib, sqlite3, sys, time\n"
        "c = sqlite3.connect(sys.argv[1], isolation_level=None, timeout=5)\n"
        "c.execute('BEGIN IMMEDIATE')\n"
        "pathlib.Path(sys.argv[2]).write_text('held')\n"
        "while not pathlib.Path(sys.argv[3]).exists():\n"
        "    time.sleep(0.02)\n"
        "c.execute('ROLLBACK')\n"
        "c.close()\n"
    )
    holder_proc = subprocess.Popen(
        [sys.executable, '-c', holder_script, str(device_path), str(ready_file), str(release_file)],
    )
    try:
        until = time.monotonic() + 5
        while not ready_file.exists() and time.monotonic() < until:
            time.sleep(0.02)
        assert ready_file.exists()
        with pytest.raises(RecoveryRefused, match='device store exclusion|locked'):
            execute_coupled_recovery(binding, valid_token, timeout_s=0.15)
        assert not journal_path.exists()
    finally:
        release_file.write_text('go')
        holder_proc.wait(timeout=5)

    # (i) Concurrent writers DURING execute_coupled_recovery (inside held exclusion)
    #     MUST ALL BE REFUSED while recovery completes cleanly!
    concurrent_probe_results: dict[str, int] = {}

    def probe_concurrent_writers(stage: str):
        if stage != 'after_both_guards':
            return
        env = dict(os.environ, PYTHONPATH='.:tests')
        # 1. Rival device SQLite writer
        r_dev = subprocess.run(
            [sys.executable, '-c',
             "import sqlite3, sys\n"
             "c = sqlite3.connect(sys.argv[1], isolation_level=None, timeout=0.1)\n"
             "c.execute('PRAGMA busy_timeout=100')\n"
             "c.execute('BEGIN IMMEDIATE')\n",
             str(device_path)],
            capture_output=True, text=True, env=env, timeout=5,
        )
        concurrent_probe_results['device_writer_rc'] = r_dev.returncode
        # 2. Rival owner SQLite writer
        r_own = subprocess.run(
            [sys.executable, '-c',
             "import sqlite3, sys\n"
             "c = sqlite3.connect(sys.argv[1], isolation_level=None, timeout=0.1)\n"
             "c.execute('PRAGMA busy_timeout=100')\n"
             "c.execute('BEGIN IMMEDIATE')\n",
             str(owner_path)],
            capture_output=True, text=True, env=env, timeout=5,
        )
        concurrent_probe_results['owner_writer_rc'] = r_own.returncode
        # 3. Direct F02 GreenhouseStore writer (D48 protected boundary)
        r_f02 = subprocess.run(
            [sys.executable, '-c',
             "import sys\n"
             "from services.persistence import GreenhouseStore\n"
             "GreenhouseStore(sys.argv[1])\n",
             str(f02_path)],
            capture_output=True, text=True, env=env, timeout=5,
        )
        concurrent_probe_results['f02_direct_writer_rc'] = r_f02.returncode
        # 4. Rival F03 ordinary admission + rival F03 ownership flock (concurrent recovery process)
        r_f03 = subprocess.run(
            [sys.executable, '-c',
             "import pathlib, sys\n"
             "from iot.f03_schema import ownership_lock\n"
             "with ownership_lock(pathlib.Path(sys.argv[1]), blocking=False): pass\n",
             str(assignment.root)],
            capture_output=True, text=True, env=env, timeout=5,
        )
        concurrent_probe_results['rival_recovery_lock_rc'] = r_f03.returncode
        # 5. Rival F02 managed open (non-blocking sandbox_startup_lock)
        r_f02_reopen = subprocess.run(
            [sys.executable, '-c',
             "import pathlib, sys\n"
             "from iot.f02_managed_database import ManagedSimulation\n"
             "with ManagedSimulation(pathlib.Path(sys.argv[1]), environment='broker'): pass\n",
             str(f02_root)],
            capture_output=True, text=True, env=env, timeout=5,
        )
        concurrent_probe_results['rival_f02_reopen_rc'] = r_f02_reopen.returncode

    # First check (j): Changed reviewed state on w_other between review and execution -> REFUSED!
    _, other_tok = _review_and_sign(w_other['binding'], w_other['private_key'],
                                    w_other['public_key'], auth_id='7' * 64)
    c_mut = sqlite3.connect(str(w_other['owner_path']))
    try:
        c_mut.execute(
            "UPDATE pump_simulation_operations SET updated_at = '2026-12-15T12:00:00+00:00'"
        )
        c_mut.commit()
    finally:
        c_mut.close()
    with pytest.raises(RecoveryRefused, match='fresh review or authority'):
        execute_coupled_recovery(w_other['binding'], other_tok)
    assert not (w_other['assignment'].root / RECOVERY_JOURNAL).exists()

    # Now execute valid recovery on `binding` while probing all 5 concurrent writers mid-commit!
    try:
        res = execute_coupled_recovery(binding, valid_token, _stage_hook=probe_concurrent_writers)
        assert res['recovery_completed'] is True
        assert concurrent_probe_results == {
            'device_writer_rc': 1,
            'owner_writer_rc': 1,
            'f02_direct_writer_rc': 1,
            'rival_recovery_lock_rc': 1,
            'rival_f02_reopen_rc': 1,
        }
    finally:
        w['process'].close()
        w_other['process'].close()


# --------------------------------------------------------------------------- #
# 3. Actual Kernel SIGKILL Process Interruption Across ALL 7 Irreversible
#    Durable Publication Boundaries (Section 9 exact requirement!)
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize('boundary,expect_admitted', [
    ('after_intent', False),
    ('after_f03_guard', False),
    ('after_both_guards', False),
    ('after_f02_baseline', False),
    ('after_f03_baseline', False),
    ('before_final_completion', False),
    ('after_completion', True),
])
def test_d52_sigkill_interruption_at_durable_boundary(tmp_path, f04_plugin_path,
                                                      boundary, expect_admitted):
    assert f04_plugin_path is not None
    # Stop broker/device/protection cleanly BEFORE os.fork() so parent is strictly single-threaded.
    w = _setup_interrupted_world(
        tmp_path, f04_plugin_path,
        include_confirmed_history=False,
        client_id=f'd52-kill-{boundary}',
        stop_broker_after_kill=True,
    )
    assignment = w['assignment']
    f02_root = w['f02_root']
    owner_path = w['owner_path']
    device_path = w['device_path']
    binding = w['binding']
    private_key = w['private_key']
    public_key = w['public_key']

    f03_path = assignment.root / f03_schema.LEDGER_FILENAME
    f02_path = f02_root / DB_NAME
    before_f03 = _snapshot_sqlite_safe(f03_path)
    before_f02 = _snapshot_sqlite_safe(f02_path)
    before_owner = _snapshot_sqlite_safe(owner_path)
    before_device = _snapshot_sqlite_safe(device_path)

    auth_id = (boundary.encode('ascii').hex() + '0' * 64)[:64]
    _, token = _review_and_sign(binding, private_key, public_key, auth_id=auth_id)

    def kill_self_at_boundary(stage: str):
        if stage == boundary:
            os.kill(os.getpid(), signal.SIGKILL)

    pid = os.fork()
    if pid == 0:
        try:
            execute_coupled_recovery(binding, token, _stage_hook=kill_self_at_boundary)
        except BaseException:
            os._exit(2)
        os._exit(0)

    _, status = os.waitpid(pid, 0)
    assert os.WIFSIGNALED(status) and os.WTERMSIG(status) == signal.SIGKILL, (
        f'child did not die by SIGKILL at {boundary}: status={status:#x}'
    )

    if expect_admitted:
        assert not Path(str(f02_path) + '-wal').exists()
        assert not Path(str(f02_path) + '-shm').exists()

    # Logical business state across ALL FOUR stores MUST be 100% conserved regardless of crash point!
    assert _snapshot_sqlite_safe(f03_path) == before_f03
    assert _snapshot_sqlite_safe(f02_path) == before_f02
    assert _snapshot_sqlite_safe(owner_path) == before_owner
    assert _snapshot_sqlite_safe(device_path) == before_device

    try:
        if not expect_admitted:
            # Incomplete durable boundary: BOTH F02 & F03 ordinary admission MUST REFUSE!
            with pytest.raises(ProvisioningError):
                f02_database.reopen(f02_root, environment=assignment.environment)
            with pytest.raises(ProvisioningError):
                with ManagedSimulation(f02_root, environment=assignment.environment):
                    pass
            with pytest.raises(OwnershipRecordError):
                admit_owned(assignment)
            # Blind re-execution MUST ALSO REFUSE (safe fail-closed disposition, NO automatic takeover)!
            with pytest.raises(RecoveryRefused):
                execute_coupled_recovery(binding, token)
        else:
            # Completed durable boundary: BOTH F02 & F03 ordinary admission MUST SUCCEED!
            assert f02_database.reopen(f02_root, environment=assignment.environment) == f02_path
            with ManagedSimulation(f02_root, environment=assignment.environment):
                with admit_owned(assignment):
                    pass
            # Replay of consumed authorization MUST STILL REFUSE!
            with pytest.raises(RecoveryRefused, match='already consumed'):
                execute_coupled_recovery(binding, token)
    finally:
        w['process'].close()


# --------------------------------------------------------------------------- #
# 4. CONSISTENT_CONFIRMED_STATE + Real Non-Empty Uncheckpointed F02 WAL
#    Checkpointed Through D48 Protected Writer Boundary
# --------------------------------------------------------------------------- #

def test_d52_confirmed_history_and_nonzero_f02_wal_checkpoint(tmp_path, f04_plugin_path,
                                                             monkeypatch):
    """Prove actual D48 WAL checkpointing on non-empty F02 WAL + confirmed lifecycle.

    GC-S15 §3: this control drives the OPERATIONAL supervised gateway with a real device
    telemetry frame, and that gateway now refuses telemetry until G01 has authorized the
    identity the broker established. The world is therefore provisioned with a real G01
    ownership grant over the same node (no test seam disables the gate). The subject of
    this control -- non-empty F02 WAL checkpointing -- is unchanged.
    """
    assert f04_plugin_path is not None
    import paho.mqtt.client as mqtt
    import g01_operational_support as OPS

    h = BrokerHarness(
        directory=tmp_path / 'broker', devices=[('d1', 'device-one')],
        mosquitto=os.environ.get('F04_MOSQUITTO'),
        node_for=lambda device: NODE, plugin=f04_plugin_path,
        source_patterns=('agrisense/up/+', 'agrisense/down/+'),
        device_trusted_downlinks=True,
    )
    run = h.start()
    proc = None
    pub = None
    try:
        prior = _build_confirmed_world(tmp_path, run)
        assignment = prior['assignment']
        f02_root = prior['f02_root']
        owner_path = prior['owner_path']
        device_path = prior['device_path']
        auth = prior['auth']

        f03_path = assignment.root / f03_schema.LEDGER_FILENAME
        f02_path = f02_root / DB_NAME
        f02_wal = Path(str(f02_path) + '-wal')
        f02_shm = Path(str(f02_path) + '-shm')

        # the G01 identity the operational gate will require: the F03 live authority must
        # name the transport principal, and an ownership grant must exist over the node
        with admit_owned(assignment) as connection:
            OPS.record_live_authority(connection, node_id=NODE, device_id='principal',
                                      credential_id='cred-1', binding_revision=1,
                                      authority_revision=2)
        g01_owner = OPS.provision_owner(tmp_path)
        OPS.point_authority_resolution(
            monkeypatch, authority_db=g01_owner['root'] / 'authority.sqlite3',
            ledger_db=f03_path)
        OPS.grant_node(g01_owner['actor'], node_id=NODE, farm='farm-1', plot='plot-1')

        cfg = _base_gateway_config(
            f02_root, run, owner_path,
            domain_factory='f04_d44_connected_support:domains',
        )
        cfg['broker']['client_id'] = 'd52-confirmed-wal-gw'
        cfg['broker']['clean_start'] = True
        private_key, public_key = _ephemeral_ed25519()
        binding = SupervisedRecoveryBinding(
            assignment=assignment, gateway_config=cfg,
            review_public_key=public_key,
            external_artifacts=_ext_artifacts(device_path, auth['resource_key']),
        )
        proc = binding.start()
        assert proc.wait_for('BROKER_SUBSCRIPTIONS_READY', 20), proc.observations

        # Publish a genuine F01 v3 telemetry frame as device-one so GatewayProcess admits it
        # via SimulationExecutor.submit_ingest -> real committed WAL frames in agrisense.sqlite-wal!
        pub_connected = threading.Event()
        pub = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id='d52-wal-device-pub',
            protocol=mqtt.MQTTv5,
        )
        pub.tls_set(ca_certs=run.ca_cert, certfile=run.device_certs['d1'],
                    keyfile=run.device_keys['d1'])
        pub.on_connect = lambda c, u, f, rc, p=None: pub_connected.set()
        pub.connect(run.host, run.port, clean_start=mqtt.MQTT_CLEAN_START_FIRST_ONLY)
        pub.loop_start()
        assert pub_connected.wait(10)

        frame = telemetry_frame(
            sequence=0, event_id='d52-wal-tel-1',
            channel='temperature', unit='°C',
            environment=L.BROKER_ENV,
            sent_at=_iso(datetime.now(timezone.utc)),
        )
        info = pub.publish(f'agrisense/up/{NODE}', frame, qos=1, retain=False)
        info.wait_for_publish(timeout=8)
        assert info.is_published()

        # Wait until SimulationExecutor actually wrote committed frames into F02 WAL!
        until = time.monotonic() + 10
        while (not f02_wal.exists() or f02_wal.stat().st_size == 0) and time.monotonic() < until:
            time.sleep(0.05)
        assert f02_wal.exists() and f02_wal.stat().st_size > 0, (
            'expected real non-empty F02 WAL frames from SimulationExecutor.submit_ingest'
        )
        wal_size_before = f02_wal.stat().st_size

        # Abrupt SIGKILL leaves F02 with active ownership AND real uncheckpointed WAL frames!
        assert proc.kill_and_wait(5) < 0 and proc.death_confirmed
        pub.loop_stop()
        pub.disconnect()
        pub = None

        assert f02_wal.exists() and f02_wal.stat().st_size >= wal_size_before

        before_f03 = _snapshot_sqlite_safe(f03_path)
        before_f02 = _snapshot_sqlite_safe(f02_path)
        before_owner = _snapshot_sqlite_safe(owner_path)
        before_device = _snapshot_sqlite_safe(device_path)

        # Verify the ingested telemetry event is logically visible in F02 before recovery.
        conn_check = sqlite3.connect(f02_path.as_uri() + '?mode=ro', uri=True)
        try:
            tel_count = conn_check.execute(
                "SELECT COUNT(*) FROM iot_event WHERE event_id='d52-wal-tel-1'"
            ).fetchone()[0]
            assert tel_count == 1
        finally:
            conn_check.close()

        # Authoritative review -> CONSISTENT_CONFIRMED_STATE -> independent signature -> execute!
        with binding.exclusion() as excl:
            pkt = excl.review_coupled(binding)
        review_obj = json.loads(pkt)
        assert review_obj['eligible_for_authorization'] is True
        assert review_obj['disposition'] == CONSISTENT_CONFIRMED

        auth_id = '9' * 64
        token = _sign_review(pkt, private_key, public_key, auth_id=auth_id)
        result = execute_coupled_recovery(binding, token)
        assert result['recovery_completed'] is True
        assert result['authorization_consumed'] is True
        assert result['disposition'] == CONSISTENT_CONFIRMED

        # Actual WAL checkpoint via D48 protected writer boundary removed both sidecars!
        assert not f02_wal.exists() and not f02_shm.exists()

        # 100% logical conservation across ALL FOUR stores (including the WAL-ingested telemetry row!).
        assert _snapshot_sqlite_safe(f03_path) == before_f03
        assert _snapshot_sqlite_safe(f02_path) == before_f02
        assert _snapshot_sqlite_safe(owner_path) == before_owner
        assert _snapshot_sqlite_safe(device_path) == before_device

        # Ordinary F02 & F03 reopen succeed cleanly after WAL checkpoint recovery!
        assert f02_database.reopen(f02_root, environment=assignment.environment) == f02_path
        with ManagedSimulation(f02_root, environment=assignment.environment):
            with admit_owned(assignment):
                pass
    finally:
        if pub is not None:
            pub.loop_stop()
            pub.disconnect()
        if proc is not None:
            if not proc.death_confirmed:
                proc.kill_and_wait(5)
            proc.close()
        h.stop()

