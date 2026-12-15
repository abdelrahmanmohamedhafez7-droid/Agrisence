"""D51 authoritative coupled read-only recovery review & causal negative controls.

Exercises real Mosquitto 2.0.23 + trusted-publisher forwarding plugin, contained
seccomp whole-process gateway supervision, real F02 + F03 + owner GreenhouseStore
+ DurablePumpReceiver SQLite stores, and an independent ephemeral TEST Ed25519
authority (never production/operator authority, never recovery execution).
"""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
import base64
import hashlib
import json
import os
import sqlite3
import subprocess
import time

import pytest

pytest.importorskip("iot.f04_gateway_supervision", reason="experimental sender overlay required")
pytest.importorskip("f04_d44_connected_support", reason="experimental test fixture overlay required")

from f04_broker_support import BrokerClock
from f04_test_support import NODE, record_f03_authority
import f04_lifecycle_support as L
from iot import f03_outbox
from iot.f02_b1_preflight import SnapshotRejected, sandbox_startup_lock
from iot.f02_b23_executor import SimulationExecutor
from iot.f02_database import RECORD, ProvisioningError, _record_read, _record_write
from iot.f02_managed_database import ManagedSimulation
from iot.f03_contracts import OperationIdentity
from iot.f03_domain import DomainLinkStore
from iot.f03_owned_recovery import (
    CONSISTENT_CONFIRMED,
    CONSISTENT_UNRESOLVED,
    CONTRADICTORY_OR_UNREVIEWABLE,
    RecoveryExclusion,
    RecoveryRefused,
    SupervisedRecoveryBinding,
    _AUTH_DOMAIN,
    _REVIEW_ACTION,
    _REVIEW_POLICY,
    _canonical,
    _review_database,
    verify_coupled_review_signature,
)
from iot.f03_schema import OwnershipRecordError, admit_owned, ownership_lock
from iot.f04_device_mqtt import DeviceMqttReceiver
from iot.f04_device_protection import SimulationProtectionLoop
from iot.f04_domain_reconciliation import domains_for, pump_domain
from iot.f04_gateway_supervision import start_gateway
from iot.f04_main_node import (
    DurablePumpReceiver,
    MainNodeSimulator,
    SyntheticMeasurementSource,
)
from scripts.f04_broker.broker_harness import BrokerHarness
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation
from test_f04_pump_connected import _fresh_tank
from test_f04_pump_lifecycle import _iso, _prepare, _pump_service, _submission
from tests.f04_d42_test_authorization import _openssl


# --------------------------------------------------------------------------- #
# Test-only misbound domain factories (never touching preserved D48 candidate)
# --------------------------------------------------------------------------- #

def wrong_owner_domains(holder, config, clock):
    """Instantiates PumpSimulation against a DIFFERENT owner SQLite than configured."""
    other_path = Path(config['wrong_owner_db'])
    service = PumpSimulation(GreenhouseStore(str(other_path)))
    return domains_for(pump_domain(service=service, farm='farm-1', plot='plot-1',
                                   water_source=_fresh_tank))


class _SpoofedConnectStore(GreenhouseStore):
    """Claims configured owner_db on .db_path while _connect() opens a foreign DB."""
    def __init__(self, claimed_path: Path, real_path: Path):
        self._real_path = real_path
        super().__init__(str(real_path))
        self.db_path = claimed_path

    def _connect(self):
        saved = self.db_path
        try:
            self.db_path = self._real_path
            return super()._connect()
        finally:
            self.db_path = saved


def spoofed_owner_domains(holder, config, clock):
    """Spoofs store.db_path to match config while opening a foreign SQLite file."""
    store = _SpoofedConnectStore(Path(config['owner_db']), Path(config['wrong_owner_db']))
    service = PumpSimulation(store)
    return domains_for(pump_domain(service=service, farm='farm-1', plot='plot-1',
                                   water_source=_fresh_tank))


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #

def _ephemeral_ed25519():
    private_key = subprocess.run(
        ['openssl', 'genpkey', '-algorithm', 'ED25519'],
        check=True, capture_output=True,
    ).stdout
    public_key = subprocess.run(
        ['openssl', 'pkey', '-pubout'],
        input=private_key, check=True, capture_output=True,
    ).stdout
    return private_key, public_key


def _sign_review(packet: bytes, private_key: bytes, public_key: bytes, *,
                 now: int | None = None, action: str = _REVIEW_ACTION,
                 policy: str = _REVIEW_POLICY, auth_id: str = 'a' * 64,
                 issued_offset: int = -1, expires_offset: int = 120) -> dict:
    ts = int(time.time()) if now is None else now
    payload = {
        'domain': _AUTH_DOMAIN,
        'review_sha256': hashlib.sha256(packet).hexdigest(),
        'authority_sha256': hashlib.sha256(public_key).hexdigest(),
        'action': action,
        'policy': policy,
        'authorization_id': auth_id,
        'issued': ts + issued_offset,
        'expires': ts + expires_offset,
    }
    signature = _openssl(key=private_key, message=_canonical(payload))
    return {
        'payload': payload,
        'signature_base64': base64.b64encode(signature).decode('ascii'),
    }


def _snapshot_sqlite(path: Path) -> list:
    conn = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, isolation_level=None)
    try:
        conn.execute('BEGIN')
        conn.execute('PRAGMA query_only=ON')
        return _review_database(conn)
    finally:
        conn.close()


def _base_gateway_config(root: Path, run, owner_db: Path, *,
                         domain_factory: str = 'f04_d44_connected_support:domains',
                         extra_domain_config: dict | None = None) -> dict:
    dcfg = {'owner_db': str(owner_db)}
    if extra_domain_config:
        dcfg.update(extra_domain_config)
    return {
        'f02_root': str(root),
        'backend_root': str(Path.cwd()),
        'broker': {
            'host': run.host,
            'port': run.port,
            'ca_cert': run.ca_cert,
            'certfile': run.gateway_cert,
            'keyfile': run.gateway_key,
            'client_id': 'd51-supervised',
            'trusted_prefix': L.TRUSTED,
            'require_trusted_forwarding': True,
        },
        'subscriptions': [L.TRUSTED + 'agrisense/up/#'],
        'enrollments': [{
            'tls_subject': 'device-one',
            'principal_ref': 'principal',
            'credential_version': 1,
            'environment': 'broker',
            'node_id': NODE,
            'device_id': 'dev-1',
            'credential_id': 'cred-1',
        }],
        'node_topics': {'up': 'agrisense/up/{node_id}', 'down': 'agrisense/down/{node_id}'},
        'domain_factory': domain_factory,
        'domain_config': dcfg,
        'max_loops': 1000,
        'receive_timeout_s': 0.1,
    }


def _ext_artifacts(device_path: Path, resource_key: str) -> dict:
    return {
        'broker_persistence': 'ephemeral_unconfirmed',
        'device_stores': [{
            'node_id': NODE,
            'path': str(device_path),
            'resource_key': resource_key,
            'required': True,
        }],
    }


def _build_confirmed_world(tmp_path: Path, run):
    """Execute a genuine connected RUN -> STOP -> 140.0 mL measurement -> confirmed lifecycle."""
    clock = BrokerClock(
        start=(datetime.now(timezone.utc) - timedelta(seconds=30)).replace(microsecond=123456)
    )
    ledger = L.admitted_ledger(tmp_path, name='ledger')
    record_f03_authority(ledger, device_id='dev-1')
    pump = _pump_service(tmp_path, name='owner.sqlite')
    auth = _prepare(ledger, pump, 'd51-confirmed-run', now=_iso(clock()))
    node = MainNodeSimulator(NODE, 'b1', 's1', binding_revision=1)
    device_path = tmp_path / 'device.sqlite'
    receiver = DurablePumpReceiver(
        path=device_path, node=node, resource_key=auth['resource_key'],
        create=True, synthetic_flow_ml_per_min=1200.0,
    )
    protection = SimulationProtectionLoop(receiver=receiver, node=node, clock=clock).start()
    device = DeviceMqttReceiver(
        node=node, receiver=receiver, host=run.host, port=run.port, supervisor=protection,
        ca_cert=run.ca_cert, certfile=run.device_certs['d1'], keyfile=run.device_keys['d1'],
        gateway_principal='f04-gateway', clock=clock,
    )
    device.start()
    transport = None
    root = L.provision(tmp_path, name='f02')
    L.open_session(root)
    try:
        verifier = L.verifier_for(run, clock, device_id='dev-1', credential_id='cred-1')
        verifier._mappings['device-one'] = replace(
            verifier._mappings['device-one'],
            synthetic_measurement_source=SyntheticMeasurementSource(receiver=receiver, node=node),
        )
        import iot.f04_broker_verifier as BV
        BV.install(verifier)
        transport = L.transport(run, clock, verifier, client_id='d51-confirmed-prep')
        transport.connect()
        transport.subscribe(L.TRUSTED + 'agrisense/up/#', qos=1)
        domains = domains_for(pump_domain(service=pump, farm='farm-1', plot='plot-1',
                                          water_source=_fresh_tank))
        with SimulationExecutor(root, environment=L.BROKER_ENV, capacity=8) as executor:
            gw = L.integrated_gateway(
                executor=executor, environment=L.BROKER_ENV, transport=transport,
                clock=clock, ledger_conn=ledger, enforce_preflight=False, domain_domains=domains,
            )
            run_cmd = gw.issue_command(
                submission=_submission(auth, request_id='d51-confirmed-run',
                                       expires_at=_iso(clock() + timedelta(hours=1)))
            ).command
            run_claim = f03_outbox.claim_specific(
                ledger, run_cmd.command_id, 1, owner_token='w1', now_utc=_iso(clock())
            )
            assert gw.dispatch_claimed(run_claim, owner_token='w1')['wire'] == 'transmitted'
            clock.advance(1)
            assert device.process_one(timeout=8)
            assert receiver.snapshot(node, now=clock())['state'] == 'running'
            for _ in range(2):
                d = transport.receive(timeout_s=8)
                assert d is not None
                gw.admit_receipt(d, source_id='d51-run')
            running_op = pump.get(auth['operation_id'], now=clock())
            assert running_op['status'] == 'simulated_running'
            link = DomainLinkStore(ledger).get(run_cmd.command_id)
            assert link is not None and link.resolved

            clock.advance(7)
            stop_sub = replace(
                _submission(auth, request_id='d51-confirmed-stop',
                            expires_at=_iso(clock() + timedelta(seconds=60))),
                intent='pump_stop',
                operation=OperationIdentity(running_op['operation_id'], running_op['version']),
                parameters={
                    'stop_operation_id': running_op['operation_id'],
                    'stop_operation_version': running_op['version'],
                    'stop_run_command_id': run_cmd.command_id,
                    'stop_target_event_id': link.event_id,
                },
            )
            gw_stop = L.integrated_gateway(
                executor=executor, environment=L.BROKER_ENV, transport=transport,
                clock=clock, ledger_conn=ledger, enforce_preflight=False, domain_domains=domains,
            )
            stop_cmd = gw_stop.issue_command(submission=stop_sub).command
            stop_claim = f03_outbox.claim_specific(
                ledger, stop_cmd.command_id, 1, owner_token='w2', now_utc=_iso(clock())
            )
            assert gw_stop.dispatch_claimed(stop_claim, owner_token='w2')['wire'] == 'transmitted'
            assert device.process_one(timeout=8)
            assert receiver.snapshot(node, now=clock())['state'] == 'stopped'
            for _ in range(2):
                d = transport.receive(timeout_s=8)
                assert d is not None
                gw_stop.admit_receipt(d, source_id='d51-stop')
            awaiting_op = pump.get(auth['operation_id'], now=clock())
            assert awaiting_op['status'] == 'awaiting_confirmation'

            raw_meas = receiver.synthetic_operation_evidence(
                node, run_command_id=run_cmd.command_id,
                stop_command_id=stop_cmd.command_id,
                operation_version=awaiting_op['version'],
            )
            info = device.client.publish(device.up, raw_meas, qos=1, retain=False)
            info.wait_for_publish(timeout=8)
            assert info.is_published()
            meas_del = transport.receive(timeout_s=8)
            assert meas_del is not None
            meas_res = gw_stop.admit_receipt(meas_del, source_id='d51-meas')
            assert meas_res['domain_reconciliation'] == 'measurement_confirmed', meas_res
            final_op = pump.get(auth['operation_id'], now=clock())
            assert final_op['status'] == 'confirmed' and final_op['delivered_ml'] == 140.0
    finally:
        if transport is not None:
            transport.close()
        device.close()
        protection.close()
        assignment = ledger.assignment
        ledger.close()

    return {
        'assignment': assignment,
        'f02_root': root,
        'owner_path': tmp_path / 'owner.sqlite',
        'device_path': device_path,
        'pump': pump,
        'auth': auth,
        'run_cmd': run_cmd,
        'stop_cmd': stop_cmd,
        'clock': clock,
    }


# --------------------------------------------------------------------------- #
# 1. Positive CONSISTENT_UNRESOLVED_STATE + external TEST Ed25519 signature
# --------------------------------------------------------------------------- #

def test_d51_actual_populated_unresolved_review_and_external_signature(tmp_path, f04_plugin_path):
    assert f04_plugin_path is not None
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
        ledger = L.admitted_ledger(tmp_path, name='ledger')
        record_f03_authority(ledger, device_id='dev-1')
        pump = _pump_service(tmp_path, name='owner.sqlite')
        auth = _prepare(ledger, pump, 'd51-unresolved-run', now=_iso(clock()))
        root = L.provision(tmp_path, name='f02')
        L.open_session(root)
        verifier = L.verifier_for(run, clock, device_id='dev-1', credential_id='cred-1')
        prep_transport = L.transport(run, clock, verifier, client_id='d51-prep')
        domains = domains_for(pump_domain(service=pump, farm='farm-1', plot='plot-1',
                                          water_source=_fresh_tank))
        with SimulationExecutor(root, environment=L.BROKER_ENV, capacity=8) as executor:
            gateway = L.integrated_gateway(
                executor=executor, environment=L.BROKER_ENV, transport=prep_transport,
                clock=clock, ledger_conn=ledger, enforce_preflight=False, domain_domains=domains,
            )
            command = gateway.issue_command(
                submission=_submission(auth, request_id='d51-unresolved-run',
                                       expires_at=_iso(clock() + timedelta(hours=1)))
            ).command
        prep_transport.close()
        assignment = ledger.assignment
        ledger.close()

        node = MainNodeSimulator(NODE, 'b1', 's1', binding_revision=1)
        device_path = tmp_path / 'device.sqlite'
        receiver = DurablePumpReceiver(path=device_path, node=node,
                                       resource_key=auth['resource_key'], create=True)
        protection = SimulationProtectionLoop(receiver=receiver, node=node, clock=clock).start()
        device = DeviceMqttReceiver(
            node=node, receiver=receiver, host=run.host, port=run.port, supervisor=protection,
            ca_cert=run.ca_cert, certfile=run.device_certs['d1'], keyfile=run.device_keys['d1'],
            gateway_principal='f04-gateway', clock=clock,
        )
        device.start()

        config = _base_gateway_config(
            root, run, tmp_path / 'owner.sqlite',
            extra_domain_config={'stall_marker': str(tmp_path / 'published')},
        )
        private_key, public_key = _ephemeral_ed25519()
        binding = SupervisedRecoveryBinding(
            assignment=assignment, gateway_config=config,
            review_public_key=public_key,
            external_artifacts=_ext_artifacts(device_path, auth['resource_key']),
        )
        process = binding.start()
        assert process.wait_for('BROKER_SUBSCRIPTIONS_READY', 20), process.observations

        # Live sender MUST be refused before confirmed death
        with pytest.raises(RecoveryRefused, match='not confirmed terminated'):
            binding.exclusion()
        assert process.observations == (
            'CONTAINMENT_ESTABLISHED', 'F03_ADMITTED',
            'GATEWAY_INITIALIZED', 'BROKER_SUBSCRIPTIONS_READY',
        )
        with pytest.raises(SnapshotRejected, match='ownership already held'):
            admit_owned(assignment)

        # Verify seccomp containment on all gateway threads
        tasks = list((Path('/proc') / str(process.process.pid) / 'task').iterdir())
        assert len(tasks) >= 3
        for task in tasks:
            assert 'Seccomp:\t2' in (task / 'status').read_text()

        # Wait for stall after actual broker publish, execute on real device, test rival refusal, SIGKILL
        marker = tmp_path / 'published'
        until = time.monotonic() + 12
        while not marker.exists() and process.process.poll() is None and time.monotonic() < until:
            time.sleep(0.01)
        assert marker.read_text() == 'actual publish returned'
        assert device.process_one(timeout=12)
        assert receiver.snapshot(node, now=clock())['state'] == 'running'

        process.request_stop()
        assert process.wait_death(0.25) is None and not process.death_confirmed
        rival = start_gateway(assignment=assignment, config=config)
        try:
            assert not rival.wait_admitted(10)
            assert rival.wait_death(10) != 0
        finally:
            if not rival.death_confirmed:
                rival.kill_and_wait(5)
            rival.close()

        assert process.kill_and_wait(5) < 0 and process.death_confirmed

        # Quiesce device & protection loop before offline external artifact review
        device.close()
        device = None
        protection.close()
        protection = None

        # Interrupted ordinary admission must fail closed for both F03 and F02
        with pytest.raises(OwnershipRecordError, match='ACTIVE|active|previous holder'):
            admit_owned(assignment)
        with pytest.raises(ProvisioningError, match='runtime ownership interrupted or malformed'):
            with ManagedSimulation(root, environment=L.BROKER_ENV):
                pass

        # Verify outbox is genuinely CLAIMED with sent_at_utc IS NULL
        conn = sqlite3.connect((assignment.root / 'f03_ledger.sqlite3').as_uri() + '?mode=ro', uri=True)
        try:
            row = conn.execute(
                'SELECT state, reserved_at_utc, sent_at_utc FROM f03_command_outbox WHERE command_id=?',
                (command.command_id,),
            ).fetchone()
        finally:
            conn.close()
        assert row[0] == 'CLAIMED' and row[1] and row[2] is None

        # Wrong store identity refused under RecoveryExclusion
        with pytest.raises(RecoveryRefused, match='identity mismatch'):
            with RecoveryExclusion(replace(binding._stores, f02_identity='0:0')):
                pass
        with pytest.raises(RecoveryRefused, match='identity mismatch'):
            with RecoveryExclusion(replace(binding._stores,
                                           assignment=replace(binding._stores.assignment, identity='0:0'))):
                pass

        device_before = _snapshot_sqlite(device_path)
        with binding.exclusion() as excluded:
            assert excluded.f02.in_transaction and excluded.f03.in_transaction and excluded.owner.in_transaction
            before = [_review_database(c) for c in (excluded.f02, excluded.f03, excluded.owner)]
            packet = excluded.review_coupled(binding)
            assert before == [_review_database(c) for c in (excluded.f02, excluded.f03, excluded.owner)]
            assert device_before == _snapshot_sqlite(device_path)

        data = json.loads(packet)
        assert data['findings'] == [], data['findings']
        assert data['disposition'] == CONSISTENT_UNRESOLVED
        assert data['eligible_for_authorization'] is True
        assert data['factory_store_binding']['verified'] is True
        assert data['provenance_review']['verified'] is True
        assert data['exact_accounting_review']['verified'] is True
        assert data['external_artifacts_review']['verified'] is True
        assert data['external_artifacts_review']['broker']['temporary_broker_logs_authoritative'] is False
        # Private key bytes must NEVER appear in the review packet
        gw_key_bytes = Path(run.gateway_key).read_bytes().strip()
        assert gw_key_bytes not in packet
        assert b'PRIVATE KEY' not in packet
        # Exact Fraction accounting conserved active reservation
        res_acc = data['exact_accounting_review']['resources'][auth['resource_key']]
        assert res_acc['lifetime_exact']['reserved_ml'] == '150/1'
        assert res_acc['lifetime_exact']['delivered_ml'] == '0/1'
        assert res_acc['lifetime_exact']['uncertain_ml'] == '0/1'
        # External device store confirms device executed the unresolved publication
        dev_rep = data['external_artifacts_review']['device_stores'][0]
        assert dev_rep['device_pump']['state'] == 'running'
        assert dev_rep['device_commands_count'] == 1
        assert data['unresolved_possible_publications'] == [[command.command_id, 1, 'CLAIMED', row[1], None]]

        # Locks must be completely free BEFORE calling independent TEST signer
        with ownership_lock(assignment.root):
            with sandbox_startup_lock(root, blocking=False):
                pass

        now = int(time.time())
        token = _sign_review(packet, private_key, public_key, now=now)
        with binding.exclusion() as excluded:
            assert excluded.review_coupled(binding) == packet
            result = verify_coupled_review_signature(excluded, binding, token)
            assert result['signature_verified'] is True
            assert result['disposition'] == CONSISTENT_UNRESOLVED
            assert result['eligible_for_authorization'] is True
            assert result['authorization_consumed'] is False
            assert result['recovery_permitted'] is False

            # Authority negative controls
            with pytest.raises(RecoveryRefused, match='missing or malformed'):
                verify_coupled_review_signature(excluded, binding, None)
            with pytest.raises(RecoveryRefused, match='expired'):
                verify_coupled_review_signature(
                    excluded, binding,
                    _sign_review(packet, private_key, public_key, now=now, issued_offset=-60, expires_offset=-1),
                )
            with pytest.raises(RecoveryRefused, match='not yet valid|expired'):
                verify_coupled_review_signature(
                    excluded, binding,
                    _sign_review(packet, private_key, public_key, now=now, issued_offset=60, expires_offset=180),
                )
            forged = dict(token, signature_base64=base64.b64encode(b'x' * 64).decode('ascii'))
            with pytest.raises(RecoveryRefused, match='signature verification failed'):
                verify_coupled_review_signature(excluded, binding, forged)
            wrong_auth = dict(token, payload=dict(token['payload'], authority_sha256='0' * 64))
            with pytest.raises(RecoveryRefused, match='fresh review or authority'):
                verify_coupled_review_signature(excluded, binding, wrong_auth)
            other_priv, _ = _ephemeral_ed25519()
            wrong_signer = dict(
                token,
                signature_base64=base64.b64encode(
                    _openssl(key=other_priv, message=_canonical(token['payload']))
                ).decode('ascii'),
            )
            with pytest.raises(RecoveryRefused, match='signature verification failed'):
                verify_coupled_review_signature(excluded, binding, wrong_signer)
            with pytest.raises(RecoveryRefused, match='fresh review or authority'):
                verify_coupled_review_signature(
                    excluded, binding,
                    _sign_review(packet, private_key, public_key, now=now, action='erase_uncertainty'),
                )

        # Post-review drift in external device.sqlite invalidates signed token
        dconn = sqlite3.connect(device_path)
        try:
            old_hw = dconn.execute('SELECT highwater FROM device_meta WHERE singleton=1').fetchone()[0]
            dconn.execute("UPDATE device_meta SET highwater='2099-01-01T00:00:00Z' WHERE singleton=1")
            dconn.commit()
        finally:
            dconn.close()
        try:
            with binding.exclusion() as excluded:
                assert excluded.review_coupled(binding) != packet
                with pytest.raises(RecoveryRefused, match='fresh review or authority'):
                    verify_coupled_review_signature(excluded, binding, token)
        finally:
            dconn = sqlite3.connect(device_path)
            try:
                dconn.execute('UPDATE device_meta SET highwater=? WHERE singleton=1', (old_hw,))
                dconn.commit()
            finally:
                dconn.close()

        # Post-review drift in owner DB also invalidates signed token
        assert pump.store.add_light_samples(
            'lux', [{'timestamp': clock().isoformat(), 'value': 123, 'unit': 'lux'}]
        ) == 1
        with binding.exclusion() as excluded:
            assert excluded.review_coupled(binding) != packet
            with pytest.raises(RecoveryRefused, match='fresh review or authority'):
                verify_coupled_review_signature(excluded, binding, token)

        # Ordinary interrupted admission still refused for both F03 and F02
        with pytest.raises(OwnershipRecordError, match='ACTIVE|active|previous holder'):
            admit_owned(assignment)
        with pytest.raises(ProvisioningError, match='runtime ownership interrupted or malformed'):
            with ManagedSimulation(root, environment=L.BROKER_ENV):
                pass
    finally:
        if process is not None:
            if not process.death_confirmed:
                process.kill_and_wait(10)
            process.close()
        if device is not None:
            device.close()
        if protection is not None:
            protection.close()
        h.stop()


# --------------------------------------------------------------------------- #
# 2. Positive CONSISTENT_CONFIRMED_STATE (real 140.0 mL RUN->STOP->measure)
# --------------------------------------------------------------------------- #

def test_d51_actual_confirmed_lifecycle_review_and_external_signature(tmp_path, f04_plugin_path):
    assert f04_plugin_path is not None
    h = BrokerHarness(
        directory=tmp_path / 'broker', devices=[('d1', 'device-one')],
        mosquitto=os.environ.get('F04_MOSQUITTO'),
        node_for=lambda device: NODE, plugin=f04_plugin_path,
        source_patterns=('agrisense/up/+', 'agrisense/down/+'),
        device_trusted_downlinks=True,
    )
    run = h.start()
    process = None
    try:
        world = _build_confirmed_world(tmp_path, run)
        config = _base_gateway_config(world['f02_root'], run, world['owner_path'])
        private_key, public_key = _ephemeral_ed25519()
        binding = SupervisedRecoveryBinding(
            assignment=world['assignment'], gateway_config=config,
            review_public_key=public_key,
            external_artifacts=_ext_artifacts(world['device_path'], world['auth']['resource_key']),
        )
        process = binding.start()
        assert process.wait_for('BROKER_SUBSCRIPTIONS_READY', 20), process.observations
        assert process.kill_and_wait(5) < 0 and process.death_confirmed

        dev_before = _snapshot_sqlite(world['device_path'])
        with binding.exclusion() as excluded:
            before = [_review_database(c) for c in (excluded.f02, excluded.f03, excluded.owner)]
            packet = excluded.review_coupled(binding)
            assert before == [_review_database(c) for c in (excluded.f02, excluded.f03, excluded.owner)]
            assert dev_before == _snapshot_sqlite(world['device_path'])

        data = json.loads(packet)
        assert data['findings'] == [], data['findings']
        assert data['unresolved_reasons'] == [], data['unresolved_reasons']
        assert data['disposition'] == CONSISTENT_CONFIRMED
        assert data['eligible_for_authorization'] is True
        assert data['factory_store_binding']['verified'] is True
        assert data['provenance_review']['verified'] is True
        assert data['provenance_review']['validated_stop_receipt_proofs'] == [world['stop_cmd'].command_id]
        assert data['provenance_review']['validated_measurement_proofs'] == [world['auth']['operation_id']]
        res_acc = data['exact_accounting_review']['resources'][world['auth']['resource_key']]
        assert res_acc['lifetime_exact']['delivered_ml'] == '140/1'
        assert res_acc['lifetime_exact']['reserved_ml'] == '0/1'
        assert res_acc['lifetime_exact']['uncertain_ml'] == '0/1'
        dev_rep = data['external_artifacts_review']['device_stores'][0]
        assert dev_rep['device_pump']['state'] == 'stopped'
        assert dev_rep['synthetic_flow_frames_count'] == 1

        token = _sign_review(packet, private_key, public_key)
        with binding.exclusion() as excluded:
            assert excluded.review_coupled(binding) == packet
            result = verify_coupled_review_signature(excluded, binding, token)
            assert result['signature_verified'] is True
            assert result['disposition'] == CONSISTENT_CONFIRMED
            assert result['eligible_for_authorization'] is True
            assert result['authorization_consumed'] is False
            assert result['recovery_permitted'] is False

        with pytest.raises(OwnershipRecordError, match='ACTIVE|active|previous holder'):
            admit_owned(world['assignment'])
        with pytest.raises(ProvisioningError, match='runtime ownership interrupted or malformed'):
            with ManagedSimulation(world['f02_root'], environment=L.BROKER_ENV):
                pass
    finally:
        if process is not None:
            if not process.death_confirmed:
                process.kill_and_wait(10)
            process.close()
        h.stop()


# --------------------------------------------------------------------------- #
# 3. Causal negative controls: wrong & spoofed actual factory owner store
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize('factory_symbol', [
    'test_f04_d50_actual_review:wrong_owner_domains',
    'test_f04_d50_actual_review:spoofed_owner_domains',
])
def test_d51_causal_negative_wrong_and_spoofed_factory_store(tmp_path, f04_plugin_path, factory_symbol):
    assert f04_plugin_path is not None
    h = BrokerHarness(
        directory=tmp_path / 'broker', devices=[('d1', 'device-one')],
        mosquitto=os.environ.get('F04_MOSQUITTO'),
        node_for=lambda device: NODE, plugin=f04_plugin_path,
        source_patterns=('agrisense/up/+', 'agrisense/down/+'),
        device_trusted_downlinks=True,
    )
    run = h.start()
    process = None
    try:
        ledger = L.admitted_ledger(tmp_path, name='ledger')
        record_f03_authority(ledger, device_id='dev-1')
        _pump_service(tmp_path, name='owner.sqlite')
        _pump_service(tmp_path, name='foreign.sqlite')
        root = L.provision(tmp_path, name='f02')
        L.open_session(root)
        assignment = ledger.assignment
        ledger.close()

        config = _base_gateway_config(
            root, run, tmp_path / 'owner.sqlite',
            domain_factory=factory_symbol,
            extra_domain_config={'wrong_owner_db': str(tmp_path / 'foreign.sqlite')},
        )
        _, public_key = _ephemeral_ed25519()
        binding = SupervisedRecoveryBinding(
            assignment=assignment, gateway_config=config, review_public_key=public_key,
        )
        process = binding.start()
        assert not process.wait_for('BROKER_SUBSCRIPTIONS_READY', 8)
        rc = process.wait_death(8)
        assert rc is not None and rc != 0 and process.death_confirmed
        assert 'GATEWAY_INITIALIZED' not in process.observations
        assert 'BROKER_SUBSCRIPTIONS_READY' not in process.observations
        assert not binding._attestation_path.exists()
    finally:
        if process is not None:
            if not process.death_confirmed:
                process.kill_and_wait(10)
            process.close()
        h.stop()


# --------------------------------------------------------------------------- #
# 4. Causal negative controls: provenance, accounting, external, unsupported
# --------------------------------------------------------------------------- #

def test_d51_causal_negative_provenance_accounting_external_and_unsupported_domain(tmp_path, f04_plugin_path):
    assert f04_plugin_path is not None
    h = BrokerHarness(
        directory=tmp_path / 'broker', devices=[('d1', 'device-one')],
        mosquitto=os.environ.get('F04_MOSQUITTO'),
        node_for=lambda device: NODE, plugin=f04_plugin_path,
        source_patterns=('agrisense/up/+', 'agrisense/down/+'),
        device_trusted_downlinks=True,
    )
    run = h.start()
    process = None
    try:
        world = _build_confirmed_world(tmp_path, run)
        config = _base_gateway_config(world['f02_root'], run, world['owner_path'])
        private_key, public_key = _ephemeral_ed25519()
        binding = SupervisedRecoveryBinding(
            assignment=world['assignment'], gateway_config=config,
            review_public_key=public_key,
            external_artifacts=_ext_artifacts(world['device_path'], world['auth']['resource_key']),
        )
        process = binding.start()
        assert process.wait_for('BROKER_SUBSCRIPTIONS_READY', 20), process.observations
        assert process.kill_and_wait(5) < 0 and process.death_confirmed

        def _assert_contradictory(expected_code: str):
            with binding.exclusion() as excluded:
                pkt = excluded.review_coupled(binding)
                body = json.loads(pkt)
                codes = {f['code'] for f in body['findings']}
                assert body['disposition'] == CONTRADICTORY_OR_UNREVIEWABLE, body
                assert body['eligible_for_authorization'] is False
                assert expected_code in codes, f'expected {expected_code} in {codes}'
                # Even a validly signed token for a contradictory review MUST be refused!
                tok = _sign_review(pkt, private_key, public_key)
                with pytest.raises(RecoveryRefused, match='not eligible for authorization'):
                    verify_coupled_review_signature(excluded, binding, tok)

        # (a) Missing authoritative external_artifacts declaration
        saved_ext = binding._external_artifacts
        binding._external_artifacts = None
        try:
            _assert_contradictory('unconfigured_external_artifacts')
        finally:
            binding._external_artifacts = saved_ext

        # (b) Missing external device.sqlite artifact
        moved = tmp_path / 'device.sqlite.moved'
        world['device_path'].rename(moved)
        try:
            _assert_contradictory('missing_required_device_artifact')
        finally:
            moved.rename(world['device_path'])

        # (c) Concurrent live writer lock on device.sqlite caught by exclusive review
        blocker = sqlite3.connect(world['device_path'], isolation_level=None)
        try:
            blocker.execute('BEGIN IMMEDIATE')
            _assert_contradictory('device_artifact_writer_active')
        finally:
            blocker.execute('ROLLBACK')
            blocker.close()

        # (d) Tampered external device_commands.digest AND dropped immutability trigger
        dconn = sqlite3.connect(world['device_path'])
        try:
            dev_trig = dconn.execute(
                "SELECT sql FROM sqlite_schema WHERE type='trigger' AND name='synthetic_flow_frames_no_update'"
            ).fetchone()
            assert dev_trig and dev_trig[0]
            old_dig = dconn.execute(
                'SELECT digest FROM device_commands WHERE command_id=?', (world['run_cmd'].command_id,)
            ).fetchone()[0]
            dconn.execute(
                "UPDATE device_commands SET digest=? WHERE command_id=?",
                ('0' * 64, world['run_cmd'].command_id),
            )
            dconn.commit()
        finally:
            dconn.close()
        try:
            _assert_contradictory('device_command_digest_or_identity_mismatch')
            # Restoring digest while dropping an immutability trigger must be caught as device_schema_mismatch
            dconn = sqlite3.connect(world['device_path'])
            try:
                dconn.execute(
                    'UPDATE device_commands SET digest=? WHERE command_id=?',
                    (old_dig, world['run_cmd'].command_id),
                )
                dconn.execute('DROP TRIGGER synthetic_flow_frames_no_update')
                dconn.commit()
            finally:
                dconn.close()
            _assert_contradictory('device_artifact_schema_invalid')
        finally:
            dconn = sqlite3.connect(world['device_path'])
            try:
                dconn.execute(
                    'UPDATE device_commands SET digest=? WHERE command_id=?',
                    (old_dig, world['run_cmd'].command_id),
                )
                dconn.execute(dev_trig[0])
                dconn.commit()
            finally:
                dconn.close()

        # (e) Incorrect accounting attribution (tampered delivered_ml in owner row & JSON)
        oconn = sqlite3.connect(world['owner_path'])
        try:
            orig_del, orig_payload = oconn.execute(
                'SELECT delivered_ml, payload FROM pump_simulation_operations WHERE operation_id=?',
                (world['auth']['operation_id'],),
            ).fetchone()
            tampered_obj = json.loads(orig_payload)
            tampered_obj['delivered_ml'] = 141.0
            oconn.execute(
                'UPDATE pump_simulation_operations SET delivered_ml=?, payload=? WHERE operation_id=?',
                (141.0, json.dumps(tampered_obj), world['auth']['operation_id']),
            )
            oconn.commit()
        finally:
            oconn.close()
        try:
            _assert_contradictory('confirm_event_delivered_mismatch')
        finally:
            oconn = sqlite3.connect(world['owner_path'])
            try:
                oconn.execute(
                    'UPDATE pump_simulation_operations SET delivered_ml=?, payload=? WHERE operation_id=?',
                    (orig_del, orig_payload, world['auth']['operation_id']),
                )
                oconn.commit()
            finally:
                oconn.close()

        # (f) Mismatched receipt identity / command_sha256 in f03_operation_inbox
        f3path = world['assignment'].root / 'f03_ledger.sqlite3'
        f3c = sqlite3.connect(f3path)
        try:
            f3_trig = f3c.execute(
                "SELECT sql FROM sqlite_schema WHERE type='trigger' AND name='f03_operation_inbox_immutable'"
            ).fetchone()
            r_id, r_sha = f3c.execute(
                'SELECT receipt_id, command_sha256 FROM f03_operation_inbox LIMIT 1'
            ).fetchone()
            f3c.execute('DROP TRIGGER IF EXISTS f03_operation_inbox_immutable')
            f3c.execute('UPDATE f03_operation_inbox SET command_sha256=? WHERE receipt_id=?',
                        ('f' * 64, r_id))
            if f3_trig and f3_trig[0]:
                f3c.execute(f3_trig[0])
            f3c.commit()
        finally:
            f3c.close()
        try:
            _assert_contradictory('receipt_command_field_mismatch')
        finally:
            f3c = sqlite3.connect(f3path)
            try:
                f3c.execute('DROP TRIGGER IF EXISTS f03_operation_inbox_immutable')
                f3c.execute('UPDATE f03_operation_inbox SET command_sha256=? WHERE receipt_id=?',
                            (r_sha, r_id))
                if f3_trig and f3_trig[0]:
                    f3c.execute(f3_trig[0])
                f3c.commit()
            finally:
                f3c.close()

        # (f2) Mismatched receipt_id itself in f03_operation_inbox
        f3c = sqlite3.connect(f3path)
        try:
            f3c.execute('DROP TRIGGER IF EXISTS f03_operation_inbox_immutable')
            f3c.execute("UPDATE f03_operation_inbox SET receipt_id='ack:" + ('0' * 64) + "' WHERE receipt_id=?",
                        (r_id,))
            if f3_trig and f3_trig[0]:
                f3c.execute(f3_trig[0])
            f3c.commit()
        finally:
            f3c.close()
        try:
            _assert_contradictory('receipt_id_mismatch')
        finally:
            f3c = sqlite3.connect(f3path)
            try:
                f3c.execute('DROP TRIGGER IF EXISTS f03_operation_inbox_immutable')
                f3c.execute("UPDATE f03_operation_inbox SET receipt_id=? WHERE receipt_id='ack:" + ('0' * 64) + "'",
                            (r_id,))
                if f3_trig and f3_trig[0]:
                    f3c.execute(f3_trig[0])
                f3c.commit()
            finally:
                f3c.close()

        # (g) Contradictory owner measurement provenance digest
        oconn = sqlite3.connect(world['owner_path'])
        try:
            trig_sql = oconn.execute(
                "SELECT sql FROM sqlite_schema WHERE type='trigger' AND name='pump_measurement_provenance_no_update'"
            ).fetchone()
            old_ev_sha = oconn.execute(
                'SELECT evidence_sha256 FROM pump_measurement_provenance WHERE run_command_id=?',
                (world['run_cmd'].command_id,),
            ).fetchone()[0]
            oconn.execute('DROP TRIGGER IF EXISTS pump_measurement_provenance_no_update')
            oconn.execute(
                'UPDATE pump_measurement_provenance SET evidence_sha256=? WHERE run_command_id=?',
                ('e' * 64, world['run_cmd'].command_id),
            )
            if trig_sql and trig_sql[0]:
                oconn.execute(trig_sql[0])
            oconn.commit()
        finally:
            oconn.close()
        try:
            _assert_contradictory('measurement_provenance_digest_mismatch')
        finally:
            oconn = sqlite3.connect(world['owner_path'])
            try:
                oconn.execute('DROP TRIGGER IF EXISTS pump_measurement_provenance_no_update')
                oconn.execute(
                    'UPDATE pump_measurement_provenance SET evidence_sha256=? WHERE run_command_id=?',
                    (old_ev_sha, world['run_cmd'].command_id),
                )
                if trig_sql and trig_sql[0]:
                    oconn.execute(trig_sql[0])
                oconn.commit()
            finally:
                oconn.close()

        # (h) Unsupported domain state (populated vent_simulation_operations row)
        oconn = sqlite3.connect(world['owner_path'])
        try:
            oconn.execute(
                "INSERT INTO vent_simulation_operations "
                "(operation_id, resource_key, farm, plot, status, version, desired_state, "
                " previous_reported_state, created_by_event_id, created_at, payload) "
                "VALUES ('vent-op-1','vent_v1:[\"farm-1\",\"plot-1\",\"a\"]','farm-1','plot-1',"
                "'command_created',1,'open','closed','ev-v1','2026-12-15T00:00:00Z','{}')"
            )
            oconn.commit()
        finally:
            oconn.close()
        try:
            _assert_contradictory('unsupported_domain_state')
        finally:
            oconn = sqlite3.connect(world['owner_path'])
            try:
                oconn.execute("DELETE FROM vent_simulation_operations WHERE operation_id='vent-op-1'")
                oconn.commit()
            finally:
                oconn.close()

        # (i) Malformed interrupted F02 lease refused outright before review packet
        with sandbox_startup_lock(world['f02_root'], blocking=False):
            saved = _record_read(world['f02_root'] / RECORD)
            damaged = dict(saved, managed_runtime=dict(saved['managed_runtime'], generation=0))
            _record_write(world['f02_root'], RECORD, damaged)
        try:
            with binding.exclusion() as excluded:
                with pytest.raises(RecoveryRefused, match='F02 interrupted managed ownership'):
                    excluded.review_coupled(binding)
        finally:
            with sandbox_startup_lock(world['f02_root'], blocking=False):
                _record_write(world['f02_root'], RECORD, saved)

        # (j) After restoring every mutation, clean CONSISTENT_CONFIRMED_STATE returns!
        with binding.exclusion() as excluded:
            body = json.loads(excluded.review_coupled(binding))
            assert body['findings'] == [], body['findings']
            assert body['disposition'] == CONSISTENT_CONFIRMED
            assert body['eligible_for_authorization'] is True
    finally:
        if process is not None:
            if not process.death_confirmed:
                process.kill_and_wait(10)
            process.close()
        h.stop()
