"""D54-B real-broker MQTT session-loss and replacement-session qualification.

All tests drive an actual Mosquitto 2.0.23 broker over mutual TLS with zero
synthetic `_on_connect` callbacks. They verify:
  1. Genuine broker session eviction (`CONNACK(session_present=False)`) conserves
     unresolved commands, never falsely confirms an earlier command, refuses
     unsafe continuation on the degraded transport, and emits zero automatic
     application resend.
  2. Genuine broker restart (fresh empty broker state on the same port) produces
     real `CONNACK(session_present=False)` on reconnect, fails pending/new
     operations closed, and conserves unresolved outbox state.
  3. Broker restart + interrupted supervised `GatewayProcess` + D52
     `execute_coupled_recovery` + replacement `GatewayProcess` enforces old vs
     replacement session ownership separation, zero automatic application resend,
     and full D52 4-store conservation.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import os
import socket
import sqlite3
import subprocess
import threading
import time

import pytest

from f04_broker_support import BrokerClock, client_connect
from f04_test_support import NODE, record_f03_authority
import f04_lifecycle_support as L
from iot import f02_database, f03_outbox, f03_schema
from iot.f02_b23_executor import SimulationExecutor
from iot.f02_database import DB_NAME, ProvisioningError
from iot.f03_owned_recovery import (
    CONSISTENT_UNRESOLVED,
    execute_coupled_recovery,
)
from iot.f03_schema import OwnershipRecordError, admit_owned
from iot.f04_domain_reconciliation import domains_for, pump_domain
from iot.f04_gateway import (
    DELIVERY_STATE_ACKNOWLEDGED,
    DELIVERY_STATE_DEFINITELY_REFUSED_BEFORE_SEND,
    DELIVERY_STATE_POSSIBLY_SENT,
    classify_durable_delivery_state,
)
from iot.f04_gateway_supervision import start_gateway
from iot.f04_mqtt_adapter import (
    BrokerConfig,
    MqttTransport,
    MqttTransportUnavailable,
)
from iot.f04_principal import BROKER_ENVIRONMENT as BROKER_ENV
from scripts.f04_broker.broker_harness import BrokerHarness
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation
from test_f04_d50_actual_review import _base_gateway_config
from test_f04_d52_durable_coupled_recovery import (
    _review_and_sign,
    _setup_interrupted_world,
    _snapshot_sqlite_safe,
)
from test_f04_pump_connected import _fresh_tank
from test_f04_pump_lifecycle import _iso, _prepare, _submission


def _pump_service(tmp_path: Path, name: str) -> PumpSimulation:
    return PumpSimulation(GreenhouseStore(tmp_path / name))


def _make_harness(directory: Path, plugin: Path | None) -> BrokerHarness:
    return BrokerHarness(
        directory=directory,
        devices=[('d1', 'device-one')],
        mosquitto=os.environ.get('F04_MOSQUITTO'),
        node_for=lambda _d: NODE,
        plugin=plugin,
        source_patterns=('agrisense/up/+', 'agrisense/down/+'),
        device_trusted_downlinks=True,
    )


def _make_gw(tmp_path: Path, case_name: str, *, executor, transport, clock, ledger):
    pump = _pump_service(tmp_path, f'{case_name}-owner.sqlite')
    domains = domains_for(pump_domain(
        service=pump, farm='farm-1', plot='plot-1', water_source=_fresh_tank))
    gw = L.integrated_gateway(
        executor=executor, environment=BROKER_ENV, transport=transport,
        clock=clock, ledger_conn=ledger, enforce_preflight=False,
        domain_domains=domains,
    )
    return gw, pump


def _drop_puback_and_sever_socket(transport: MqttTransport):
    """Consume the broker PUBACK header on the wire and shut down the socket."""
    orig_read = transport._client._sock_recv
    dropped = threading.Event()

    def _intercept(bufsize):
        data = orig_read(bufsize)
        if not dropped.is_set() and data and (data[0] & 0xF0) == 0x40:
            dropped.set()
            try:
                sock = transport._client.socket()
                if sock is not None:
                    sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            raise OSError('simulated wire drop of PUBACK')
        return data

    transport._client._sock_recv = _intercept
    return dropped, orig_read


def _wait_until(pred, *, timeout_s: float = 12.0, step_s: float = 0.05) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if pred():
            return True
        time.sleep(step_s)
    return pred()


def _port_open(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.2):
            return True
    except OSError:
        return False


def test_d54_real_broker_session_eviction_loss_fails_closed_and_conserves_command(
        tmp_path, f04_plugin_path):
    """Real Mosquitto clean-start eviction produces genuine CONNACK(session_present=False)."""
    harness = _make_harness(tmp_path / 'broker-evict', f04_plugin_path)
    run = harness.start()
    clock = BrokerClock(datetime(2026, 12, 15, 15, 0, 0, tzinfo=timezone.utc))
    verifier = L.verifier_for(run, clock, device_id='dev-1', credential_id='cred-1')

    observer_msgs = []
    observer = client_connect(
        run, device_cert=run.device_certs['d1'], device_key=run.device_keys['d1'],
        client_id='d54-evict-obs', clean_start=True, session_expiry_s=0)
    observer.on_message = lambda _c, _u, m: observer_msgs.append(
        (m.topic, bytes(m.payload), bool(m.dup)))
    observer.subscribe(L.TRUSTED + f'agrisense/down/{NODE}', qos=1)
    time.sleep(0.3)

    ledger = L.admitted_ledger(tmp_path, name='f03-evict')
    transport = None
    try:
        record_f03_authority(ledger, device_id='dev-1')
        root = L.provision(tmp_path, name='f02-evict')
        L.open_session(root)

        transport = MqttTransport(
            config=BrokerConfig(
                host='127.0.0.1', port=run.port, ca_cert=run.ca_cert,
                certfile=run.gateway_cert, keyfile=run.gateway_key,
                client_id='d54-evict-gw', clean_start=False, session_expiry_s=300),
            verifier=verifier, clock=clock)
        conn_info = transport.connect()
        assert conn_info['session_present'] is False
        assert transport.connect_count == 1
        assert transport.session_continuity_lost is False

        with SimulationExecutor(root, environment=BROKER_ENV, capacity=4) as executor:
            gw1, pump1 = _make_gw(
                tmp_path, 'evict-c1', executor=executor, transport=transport,
                clock=clock, ledger=ledger)
            gw2, pump2 = _make_gw(
                tmp_path, 'evict-c2', executor=executor, transport=transport,
                clock=clock, ledger=ledger)

            exp = _iso(clock() + timedelta(minutes=10))
            auth1 = _prepare(ledger, pump1, 'evict-run-1', now=_iso(clock()))
            cmd1 = gw1.issue_command(submission=_submission(
                auth1, request_id='evict-run-1', expires_at=exp)).command.command_id
            claim1 = f03_outbox.claim_specific(
                ledger, cmd1, 1, owner_token='w-evict-1', now_utc=_iso(clock()))

            auth2 = _prepare(ledger, pump2, 'evict-run-2', now=_iso(clock()))
            cmd2 = gw2.issue_command(submission=_submission(
                auth2, request_id='evict-run-2', expires_at=exp)).command.command_id
            claim2 = f03_outbox.claim_specific(
                ledger, cmd2, 1, owner_token='w-evict-2', now_utc=_iso(clock()))

            # Drop PUBACK for cmd1 on the real wire; run genuine Mosquitto eviction +
            # reconnect on a background thread while main thread blocks in dispatch_claimed.
            transport._network_owner.pause_reconnect()
            dropped, orig_read = _drop_puback_and_sever_socket(transport)
            bg_error = []
            pre_loss_box = []

            def _evict_and_reconnect():
                try:
                    assert dropped.wait(8.0), 'PUBACK wire drop did not fire'
                    transport._client._sock_recv = orig_read
                    assert _wait_until(lambda: not transport._connected, timeout_s=5.0)
                    assert _wait_until(lambda: len(observer_msgs) == 1, timeout_s=5.0)
                    pre_loss_box.append(len(observer_msgs))

                    # Genuine broker-side session eviction: same client_id + clean_start=True.
                    evictor = client_connect(
                        run, device_cert=run.gateway_cert, device_key=run.gateway_key,
                        client_id='d54-evict-gw', clean_start=True, session_expiry_s=0)
                    time.sleep(0.2)
                    evictor.disconnect()
                    evictor.loop_stop()
                    time.sleep(0.2)

                    # Resume reconnect on T1: Mosquitto returns REAL CONNACK(session_present=False).
                    transport._network_owner.resume_reconnect()
                except BaseException as exc:
                    bg_error.append(exc)
                    transport._network_owner.resume_reconnect()

            bg = threading.Thread(target=_evict_and_reconnect)
            bg.start()
            v1 = gw1.dispatch_claimed(claim1, owner_token='w-evict-1')
            bg.join(timeout=12.0)
            assert not bg_error, f'background eviction failed: {bg_error!r}'
            assert _wait_until(lambda: transport.connect_count >= 2, timeout_s=8.0), (
                f'expected real broker reconnect; connect_count={transport.connect_count}')

            # 1. Real broker session loss detected (NOT synthetic callback).
            assert transport.session_present is False
            assert transport.session_continuity_lost is True

            # 2. Unresolved cmd1 conserved and never falsely confirmed.
            assert v1['outcome'] == 'possibly_sent', v1
            assert v1['delivery_state'] == DELIVERY_STATE_POSSIBLY_SENT, v1
            assert v1['retry_eligible'] is False
            assert classify_durable_delivery_state(ledger, cmd1, 1) == DELIVERY_STATE_POSSIBLY_SENT
            rows1 = f03_outbox.outbox_rows(ledger, cmd1)
            assert len(rows1) == 1
            assert rows1[0].state == 'CLAIMED'
            assert rows1[0].sent_at_utc is None

            # 3. Unsafe continuation on the degraded transport MUST BE REFUSED.
            v2 = gw2.dispatch_claimed(claim2, owner_token='w-evict-2')
            assert v2['outcome'] == 'failed', v2
            assert v2['delivery_state'] == DELIVERY_STATE_DEFINITELY_REFUSED_BEFORE_SEND, v2
            assert v2['reason'] == 'TRANSPORT_REFUSED'

            with pytest.raises(MqttTransportUnavailable, match='session continuity lost'):
                transport.subscribe('agrisense/up/after-evict', qos=1, timeout_s=2.0)

            # 4. Zero automatic application resend and zero cmd2 leak on the broker wire.
            time.sleep(0.5)
            cmd2_leaks = [m for m in observer_msgs if cmd2.encode() in m[1]]
            assert cmd2_leaks == [], f'cmd2 leaked after session loss: {cmd2_leaks}'
            assert len(observer_msgs) == pre_loss_box[0], (
                f'unexpected extra downlink after real broker session loss: '
                f'{len(observer_msgs)} vs {pre_loss_box[0]} (msgs={observer_msgs!r})')
    finally:
        if transport is not None:
            transport.close()
        ledger.close()
        observer.disconnect()
        observer.loop_stop()
        harness.stop()


def test_d54_real_broker_restart_session_loss_refuses_unsafe_continuation(
        tmp_path, f04_plugin_path):
    """Genuine Mosquitto restart (empty session store on same port) fails closed."""
    broker_dir = tmp_path / 'broker-restart'
    harness1 = _make_harness(broker_dir / 'run1', f04_plugin_path)
    run1 = harness1.start()
    port = run1.port
    clock = BrokerClock(datetime(2026, 12, 15, 15, 10, 0, tzinfo=timezone.utc))
    verifier = L.verifier_for(run1, clock, device_id='dev-1', credential_id='cred-1')

    ledger = L.admitted_ledger(tmp_path, name='f03-restart')
    transport = None
    proc2_box = []
    try:
        record_f03_authority(ledger, device_id='dev-1')
        root = L.provision(tmp_path, name='f02-restart')
        L.open_session(root)

        transport = MqttTransport(
            config=BrokerConfig(
                host='127.0.0.1', port=port, ca_cert=run1.ca_cert,
                certfile=run1.gateway_cert, keyfile=run1.gateway_key,
                client_id='d54-restart-gw', clean_start=False, session_expiry_s=300),
            verifier=verifier, clock=clock)
        transport.connect()

        with SimulationExecutor(root, environment=BROKER_ENV, capacity=4) as executor:
            gw0, pump0 = _make_gw(
                tmp_path, 'rst-c0', executor=executor, transport=transport,
                clock=clock, ledger=ledger)
            gw1, pump1 = _make_gw(
                tmp_path, 'rst-c1', executor=executor, transport=transport,
                clock=clock, ledger=ledger)
            gw2, pump2 = _make_gw(
                tmp_path, 'rst-c2', executor=executor, transport=transport,
                clock=clock, ledger=ledger)

            exp = _iso(clock() + timedelta(minutes=10))
            auth0 = _prepare(ledger, pump0, 'rst-run-0', now=_iso(clock()))
            cmd0 = gw0.issue_command(submission=_submission(
                auth0, request_id='rst-run-0', expires_at=exp)).command.command_id
            c0 = f03_outbox.claim_specific(
                ledger, cmd0, 1, owner_token='w-rst-0', now_utc=_iso(clock()))
            v0 = gw0.dispatch_claimed(c0, owner_token='w-rst-0')
            assert v0['delivery_state'] == DELIVERY_STATE_ACKNOWLEDGED, v0

            auth1 = _prepare(ledger, pump1, 'rst-run-1', now=_iso(clock()))
            cmd1 = gw1.issue_command(submission=_submission(
                auth1, request_id='rst-run-1', expires_at=exp)).command.command_id
            c1 = f03_outbox.claim_specific(
                ledger, cmd1, 1, owner_token='w-rst-1', now_utc=_iso(clock()))

            auth2 = _prepare(ledger, pump2, 'rst-run-2', now=_iso(clock()))
            cmd2 = gw2.issue_command(submission=_submission(
                auth2, request_id='rst-run-2', expires_at=exp)).command.command_id
            c2 = f03_outbox.claim_specific(
                ledger, cmd2, 1, owner_token='w-rst-2', now_utc=_iso(clock()))

            transport._network_owner.pause_reconnect()
            dropped, orig_read = _drop_puback_and_sever_socket(transport)
            bg_error = []

            def _restart_broker():
                try:
                    assert dropped.wait(8.0), 'PUBACK wire drop did not fire'
                    transport._client._sock_recv = orig_read
                    assert _wait_until(lambda: not transport._connected, timeout_s=5.0)
                    old_conf = Path(run1.config_path).read_text()
                    harness1.stop()
                    time.sleep(0.3)
                    run2_dir = broker_dir / 'run2'
                    run2_dir.mkdir(parents=True, exist_ok=True)
                    log2 = run2_dir / 'mosquitto.log'
                    conf2 = run2_dir / 'mosquitto.conf'
                    conf2.write_text(old_conf.replace(str(run1.log_path), str(log2)))
                    mosq_bin = os.environ.get('F04_MOSQUITTO', 'mosquitto')
                    proc2 = subprocess.Popen([mosq_bin, '-c', str(conf2)])
                    proc2_box.append(proc2)
                    assert _wait_until(lambda: _port_open('127.0.0.1', port), timeout_s=8.0)
                    transport._network_owner.resume_reconnect()
                except BaseException as exc:
                    bg_error.append(exc)
                    transport._network_owner.resume_reconnect()

            bg = threading.Thread(target=_restart_broker)
            bg.start()
            v1 = gw1.dispatch_claimed(c1, owner_token='w-rst-1')
            bg.join(timeout=15.0)
            assert not bg_error, f'background broker restart failed: {bg_error!r}'
            assert _wait_until(lambda: transport.connect_count >= 2, timeout_s=8.0)

            assert transport.session_present is False
            assert transport.session_continuity_lost is True

            assert v1['outcome'] == 'possibly_sent', v1
            assert v1['delivery_state'] == DELIVERY_STATE_POSSIBLY_SENT, v1
            assert v1['retry_eligible'] is False
            assert classify_durable_delivery_state(ledger, cmd1, 1) == DELIVERY_STATE_POSSIBLY_SENT
            rows1 = f03_outbox.outbox_rows(ledger, cmd1)
            assert len(rows1) == 1 and rows1[0].state == 'CLAIMED' and rows1[0].sent_at_utc is None

            v2 = gw2.dispatch_claimed(c2, owner_token='w-rst-2')
            assert v2['outcome'] == 'failed', v2
            assert v2['delivery_state'] == DELIVERY_STATE_DEFINITELY_REFUSED_BEFORE_SEND, v2
            assert v2['reason'] == 'TRANSPORT_REFUSED'
    finally:
        if transport is not None:
            transport.close()
        ledger.close()
        for proc2 in proc2_box:
            proc2.terminate()
            try:
                proc2.wait(timeout=5.0)
            except Exception:
                proc2.kill()
        try:
            harness1.stop()
        except Exception:
            pass


def test_d54_real_broker_restart_replacement_session_ownership_separation_and_d52_conservation(
        tmp_path, f04_plugin_path):
    """Real broker restart + killed GatewayProcess + D52 recovery + separated replacement session."""
    w = _setup_interrupted_world(
        tmp_path, f04_plugin_path,
        include_confirmed_history=False,
        client_id='d54-old-supervised-gw',
        stop_broker_after_kill=False)
    harness = w['harness']
    run = w['run']
    port = run.port
    assignment = w['assignment']
    f02_root = w['f02_root']
    owner_path = w['owner_path']
    device_path = w['device_path']
    binding = w['binding']
    private_key = w['private_key']
    public_key = w['public_key']
    command = w['command']
    f03_path = assignment.root / f03_schema.LEDGER_FILENAME
    f02_path = f02_root / DB_NAME
    proc2 = None
    observer = None
    repl_proc = None
    try:
        # Ordinary admissions refused before D52 recovery.
        with pytest.raises(OwnershipRecordError):
            admit_owned(assignment)
        with pytest.raises(ProvisioningError):
            f02_database.reopen(f02_root, environment=assignment.environment)

        before_f03 = _snapshot_sqlite_safe(f03_path)
        before_f02 = _snapshot_sqlite_safe(f02_path)
        before_owner = _snapshot_sqlite_safe(owner_path)
        before_device = _snapshot_sqlite_safe(device_path)
        with sqlite3.connect(f03_path.as_uri() + '?mode=ro', uri=True) as c:
            row = c.execute(
                'SELECT state, sent_at_utc FROM f03_command_outbox WHERE command_id=?',
                (command.command_id,),
            ).fetchone()
        assert row == ('CLAIMED', None)

        # Genuine broker restart on the same port (wipes old broker session state!).
        old_conf = Path(run.config_path).read_text()
        harness.stop()
        time.sleep(0.3)
        run2_dir = tmp_path / 'broker-repl-run2'
        run2_dir.mkdir(parents=True, exist_ok=True)
        conf2 = run2_dir / 'mosquitto.conf'
        log2 = run2_dir / 'mosquitto.log'
        conf2.write_text(old_conf.replace(str(run.log_path), str(log2)))
        mosq_bin = os.environ.get('F04_MOSQUITTO', 'mosquitto')
        proc2 = subprocess.Popen([mosq_bin, '-c', str(conf2)])
        assert _wait_until(lambda: _port_open('127.0.0.1', port), timeout_s=8.0)

        # Authoritative D52 coupled recovery.
        review, token = _review_and_sign(
            binding, private_key, public_key, auth_id='d' * 64)
        assert review['packet']['disposition'] == CONSISTENT_UNRESOLVED, review
        rec = execute_coupled_recovery(binding, token)
        assert rec['recovery_completed'] is True
        assert rec['authorization_consumed'] is True

        # Conservation immediately after D52 recovery.
        assert _snapshot_sqlite_safe(f03_path) == before_f03
        assert _snapshot_sqlite_safe(f02_path) == before_f02
        assert _snapshot_sqlite_safe(owner_path) == before_owner
        assert _snapshot_sqlite_safe(device_path) == before_device

        # Attach passive downlink observer on restarted broker BEFORE starting replacement gateway.
        downlink_frames = []
        observer = client_connect(
            run, device_cert=run.device_certs['d1'], device_key=run.device_keys['d1'],
            client_id='d54-repl-obs', clean_start=True, session_expiry_s=0)
        observer.on_message = lambda _c, _u, m: downlink_frames.append(
            (m.topic, bytes(m.payload)))
        observer.subscribe(L.TRUSTED + f'agrisense/down/{NODE}', qos=1)
        time.sleep(0.3)

        # Replacement supervised GatewayProcess with separated session identity
        # (distinct client_id + clean_start=True + session_expiry_s=0).
        repl_config = _base_gateway_config(
            f02_root, run, owner_path,
            domain_factory='f04_d44_connected_support:domains')
        repl_config['broker']['client_id'] = 'd54-replacement-supervised-gw'
        repl_config['broker']['clean_start'] = True
        repl_config['broker']['session_expiry_s'] = 0
        repl_config['max_loops'] = 100
        repl_config['receive_timeout_s'] = 0.05

        repl_proc = start_gateway(assignment=assignment, config=repl_config)
        assert repl_proc.wait_for('BROKER_SUBSCRIPTIONS_READY', 20), repl_proc.observations
        assert repl_proc.observations == (
            'CONTAINMENT_ESTABLISHED', 'F03_ADMITTED',
            'GATEWAY_INITIALIZED', 'BROKER_SUBSCRIPTIONS_READY',
        )
        time.sleep(0.75)
        repl_proc.request_stop()
        rc = repl_proc.wait_death(10)
        assert rc == 0, repl_proc.observations
        repl_proc.close()
        repl_proc = None

        # 1. Zero automatic application resend across broker restart + replacement session.
        time.sleep(0.3)
        assert downlink_frames == [], f'unexpected resend on replacement session: {downlink_frames}'

        # 2. Full conservation across F03 non-meta tables/outbox, Owner, and Device stores.
        post_f03 = _snapshot_sqlite_safe(f03_path)
        assert [t for t in post_f03 if t['name'] != 'f03_ledger_meta'] == [
            t for t in before_f03 if t['name'] != 'f03_ledger_meta'
        ]
        assert _snapshot_sqlite_safe(owner_path) == before_owner
        assert _snapshot_sqlite_safe(device_path) == before_device

        rec_f03 = json.loads((assignment.root / f03_schema.OWNERSHIP_RECORD).read_bytes())
        assert rec_f03['state'] == 'released'
        assert rec_f03['coupled_recovery']['journal_tail_sha256'] == rec['entry_sha256']
    finally:
        if repl_proc is not None:
            repl_proc.kill_and_wait(5)
            repl_proc.close()
        if w['process'] is not None:
            w['process'].close()
        if observer is not None:
            observer.disconnect()
            observer.loop_stop()
        if proc2 is not None:
            proc2.terminate()
            try:
                proc2.wait(timeout=5.0)
            except Exception:
                proc2.kill()
        try:
            harness.stop()
        except Exception:
            pass
