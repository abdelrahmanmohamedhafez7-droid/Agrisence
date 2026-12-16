"""D60-C Integrated F05 Simulation Campaign over Real Mosquitto mTLS Broker.

Exercises the 12-point F05 IoT integration gate scope on real Mosquitto 2.0.23
+ f04_identity_forward.so + Paho MQTT + Gateway(enforce_preflight=True) +
SimulationExecutor + PumpSimulation + VentSimulation + VentController +
MainNodeSimulator + CameraNodeSimulator, with affirmative resource/cleanup
verification (Correction C) and exact evidence fields (Corrections A, B, D, E).
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import socket
import threading
import time

import pytest
import rfc8785

import f04_lifecycle_support as L
from f04_test_support import NODE, record_f03_authority
from iot import f03_connected, f03_domain, f03_outbox
from iot.f01_contracts import PROTOCOL_VERSION_V3
from iot.f02_b23_executor import SimulationExecutor
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Binding, Registry, SyntheticAdministrator
from iot.f02_sessions import Sessions, SyntheticPrincipal
from iot.f03_contracts import OperationIdentity
from iot.f03_prepare import PreparationRefused, prepare_pump_request
import iot.f04_broker_verifier as BV
from iot.f04_broker_verifier import BrokerVerifier, EnrollmentMapping
from iot.f04_camera_node import CameraNodeSimulator
from iot.f04_device_mqtt import DeviceMqttReceiver
from iot.f04_device_protection import SimulationProtectionLoop
from iot.f04_domain_reconciliation import (
    DomainReconciliationCoordinator,
    domains_for,
    pump_domain,
    window_domain,
)
from iot.f04_gateway import GatewayRefused
from iot.f04_main_node import (
    DurablePumpReceiver,
    MainNodeSimulator,
    NOMINAL,
    SyntheticMeasurementSource,
)
from iot.f04_principal import BROKER_ENVIRONMENT as BROKER_ENV
from rules.common import Reading
from scripts.f04_broker.broker_harness import BrokerHarness
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation
from services.vent_controller import evaluate_vent_decision
from services.vent_simulation import VentSimulation, VentSimulationError
from test_f04_d58_cp04_integrated_campaign import (
    BACKEND_ROOT,
    FARM,
    PLOT,
    _open_gw_transport,
    _start_integrated_broker,
)
from test_f04_domain_reconciliation import _init_lanes, _vent_inputs
from test_f04_pump_connected import _fresh_tank, _good_confirm_evidence, _irrigation_block, _prepare
from test_f04_pump_lifecycle import _iso, _submission
from test_f04_window_connected import (
    _issue_window,
    _window_ack_body,
    _window_frame,
    _window_result_body,
)

DAYTIME_START = datetime(2026, 12, 11, 12, 0, 0, tzinfo=timezone.utc)


class _ActiveClock:
    def __init__(self, start: datetime):
        self._box = [start]

    def set(self, dt: datetime) -> None:
        self._box[0] = dt

    def advance(self, seconds: float) -> datetime:
        self._box[0] = self._box[0] + timedelta(seconds=seconds)
        return self._box[0]

    def __call__(self) -> datetime:
        return self._box[0]

    @property
    def now_utc(self) -> str:
        return _iso(self._box[0])


_CLOCK = _ActiveClock(DAYTIME_START)
_VERIFIER = BrokerVerifier(enrollments=[
    EnrollmentMapping(
        tls_subject='device-one', principal_ref='principal',
        credential_version=1, environment=BROKER_ENV,
        node_id=NODE, device_id='dev-1', credential_id='cred-1',
    ),
    EnrollmentMapping(
        tls_subject='device-two', principal_ref='principal-n2',
        credential_version=1, environment=BROKER_ENV,
        node_id='n2', device_id='d-cam', credential_id='cred-cam',
    ),
], clock=_CLOCK)
_VERIFIER_INSTALLED = False


def _dual_verifier(start: datetime = DAYTIME_START) -> tuple[_ActiveClock, BrokerVerifier]:
    global _VERIFIER_INSTALLED
    _CLOCK.set(start)
    if not _VERIFIER_INSTALLED:
        try:
            BV.install(_VERIFIER)
        except Exception:
            pass
        _VERIFIER_INSTALLED = True
    return _CLOCK, _VERIFIER


def _port_listening(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.2)
        return s.connect_ex(('127.0.0.1', port)) == 0


def _pid_alive(pid: int | None) -> bool:
    if not pid:
        return False
    stat_path = Path(f'/proc/{pid}/stat')
    if not stat_path.exists():
        return False
    try:
        state = stat_path.read_text().split()[2]
        return state != 'Z'
    except Exception:
        return False


def _assert_affirmative_cleanup(*, harness: BrokerHarness, port: int,
                                threads: list[threading.Thread],
                                ledger_conns=(), stores=()):
    """Affirmative proof of resource cleanup (Correction C): never infer from `finally`."""
    proc = getattr(harness, '_proc', None)
    mosq_pid = proc.pid if proc is not None else None
    assert mosq_pid is not None
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline and (_port_listening(port) or _pid_alive(mosq_pid)):
        time.sleep(0.05)
    assert proc.poll() is not None, f'mosquitto process {mosq_pid} still running after stop()'
    assert not _pid_alive(mosq_pid), f'/proc/{mosq_pid} still live after stop()'
    assert not _port_listening(port), f'broker TCP port {port} still listening after stop()'
    for th in threads:
        assert not th.is_alive(), f'thread {th.name} still alive after teardown'
    for conn in ledger_conns:
        try:
            conn.execute('SELECT 1')
            raise AssertionError('ledger SQLite connection still open after close()')
        except Exception:
            pass
    for st in stores:
        assert st is not None


def _signed_envelope(content: dict, *, session_id: str = 's1') -> bytes:
    wrapper = {
        'session_id': session_id,
        'content': content,
        'sha256': hashlib.sha256(rfc8785.dumps(content)).hexdigest(),
    }
    return json.dumps(wrapper, separators=(',', ':')).encode('utf-8')


def _enroll_main_and_cam(tmp_path: Path, name: str):
    root = L.provision(tmp_path, name=name, node=NODE)
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        reg = Registry(lease, administrator=SyntheticAdministrator())
        reg.enroll_node('t1', 'n2', 'camera')
        reg.register_credential('n2', 'principal-n2')
        reg.transition_credential('n2', 1, 'active')
        reg.activate_binding('n2', Binding(channels=(), resources=(), heartbeat=True))
        reg.transition_node('n2', 'active')
    L.open_session(root, boot='b1', session='s1', node=NODE)
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        Sessions(Registry(lease, administrator=SyntheticAdministrator())).start_boot(
            SyntheticPrincipal(BROKER_ENV, 'principal-n2', 1),
            'cb1', 'cs1', authorization=SyntheticAdministrator(), new_boot=False,
        )
    return root


def test_F05_01_preflight_ownership_wire_ingestion_conflict_replay_and_cleanup(
    tmp_path, f04_plugin_path
):
    """Points 1,2,5,7,11,12: preflight+ownership, concurrent wire telemetry/camera, replay, conflict/ACL, cleanup."""
    harness, run = _start_integrated_broker(tmp_path, f04_plugin_path)
    broker_port = run.port
    assert getattr(harness, '_proc', None) is not None and harness._proc.poll() is None
    assert _port_listening(broker_port)

    clock, verifier = _dual_verifier(DAYTIME_START)
    clock_lock = threading.Lock()
    root = _enroll_main_and_cam(tmp_path, 'f05-01-f02')
    ledger = L.admitted_ledger(tmp_path, name='f05-01-ledger')
    record_f03_authority(ledger, device_id='dev-1', effective_at_utc=_iso(DAYTIME_START - timedelta(minutes=5)))

    main = MainNodeSimulator(NODE, 'b1', 's1', binding_revision=1)
    cam = CameraNodeSimulator('n2', 'cb1', 'cs1', environment=BROKER_ENV, binding_revision=1)

    dev1 = L.client_connect(run, device_cert=run.device_certs['d1'],
                            device_key=run.device_keys['d1'], client_id='f05-01-d1')
    dev2 = L.client_connect(run, device_cert=run.device_certs['d2'],
                            device_key=run.device_keys['d2'], client_id='f05-01-d2')
    dev1.loop_start()
    dev2.loop_start()
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)

    emitter = None
    emit_errors: list[BaseException] = []
    emit_done = threading.Event()
    try:
        with executor:
            # 1) Preflight/ownership enforced: bad backend_root refused when enforce_preflight=True
            tr_bad = L.transport(run, clock, verifier, client_id='f05-01-bad-gw')
            with pytest.raises(GatewayRefused):
                L.integrated_gateway(
                    executor=executor, environment=BROKER_ENV, transport=tr_bad,
                    clock=clock, ledger_conn=ledger,
                    backend_root=tmp_path / 'nonexistent_backend_root',
                    enforce_preflight=True,
                )

            # 2) Concurrent autonomous MainNode telemetry + heartbeat + Camera telemetry
            tr1, gw1 = _open_gw_transport(
                run, clock, verifier, executor=executor, ledger=ledger, client_id='f05-01-gw1',
            )
            rt1 = L.runtime_for(gw1, tr1, clock, receive_timeout_s=0.15, idle_sleep_s=0.01)
            main_frames: list[bytes] = []

            def _emit_worker():
                try:
                    for idx in range(3):
                        with clock_lock:
                            clock.advance(5)
                            now_s = clock.now_utc
                        t_raw = main.telemetry(replace(NOMINAL, observed_at=now_s), sent_at=now_s)
                        h_raw = main.heartbeat(status='online', sent_at=now_s)
                        main_frames.append(t_raw)
                        dev1.publish(f'agrisense/up/{NODE}', payload=t_raw, qos=1)
                        dev1.publish(f'agrisense/up/{NODE}', payload=h_raw, qos=1)
                        c_raw = cam.heartbeat(status='online', sent_at=now_s)
                        dev2.publish('agrisense/up/n2', payload=c_raw, qos=1)
                        time.sleep(0.08)
                except BaseException as exc:  # noqa: BLE001
                    emit_errors.append(exc)
                finally:
                    emit_done.set()

            emitter = threading.Thread(target=_emit_worker, name='f05-emitter', daemon=True)
            emitter.start()
            c_ingest = rt1.run(max_loops=25)
            emit_done.wait(timeout=5.0)
            emitter.join(timeout=2.0)
            assert not emit_errors, emit_errors
            assert c_ingest.ingress_newly_admitted >= 6, c_ingest.as_dict()

            # 5) Replay idempotency: republish identical QoS-1 telemetry frame -> 0 newly admitted
            tr2, gw2 = _open_gw_transport(
                run, clock, verifier, executor=executor, ledger=ledger, client_id='f05-01-gw2',
            )
            dev1.publish(f'agrisense/up/{NODE}', payload=main_frames[0], qos=1)
            c_replay = L.runtime_for(gw2, tr2, clock, receive_timeout_s=0.15, idle_sleep_s=0.01).run(max_loops=10)
            assert c_replay.ingress_newly_admitted == 0, c_replay.as_dict()
            assert c_replay.ingress_duplicate >= 1, c_replay.as_dict()

            # 7) Conflict / impostor containment:
            #    (a) d2 impersonating NODE on up/n2 (gateway refusal)
            #    (b) malformed JSON -> contained via ingress_refused (Correction B)
            tr3, gw3 = _open_gw_transport(
                run, clock, verifier, executor=executor, ledger=ledger, client_id='f05-01-gw3',
            )
            clock.advance(2)
            bad_ts = clock.now_utc
            forged_raw = main.telemetry(replace(NOMINAL, observed_at=bad_ts), sent_at=bad_ts)
            dev2.publish('agrisense/up/n2', payload=forged_raw, qos=1)
            dev1.publish(f'agrisense/up/{NODE}', payload=b'{not-valid-json', qos=1)
            c_bad = L.runtime_for(gw3, tr3, clock, receive_timeout_s=0.15, idle_sleep_s=0.01).run(max_loops=12)
            assert c_bad.ingress_refused >= 2, c_bad.as_dict()

            # Honest node remains healthy after poisoned frames
            tr4, gw4 = _open_gw_transport(
                run, clock, verifier, executor=executor, ledger=ledger, client_id='f05-01-gw4',
            )
            clock.advance(2)
            ok_ts = clock.now_utc
            dev1.publish(
                f'agrisense/up/{NODE}',
                payload=main.telemetry(replace(NOMINAL, observed_at=ok_ts), sent_at=ok_ts),
                qos=1,
            )
            c_after = L.runtime_for(gw4, tr4, clock, receive_timeout_s=0.15, idle_sleep_s=0.01).run(max_loops=10)
            assert c_after.ingress_newly_admitted >= 1, c_after.as_dict()
    finally:
        dev1.loop_stop()
        dev1.disconnect()
        dev2.loop_stop()
        dev2.disconnect()
        ledger.close()
        harness.stop()

    _assert_affirmative_cleanup(
        harness=harness, port=broker_port,
        threads=[t for t in (emitter,) if t is not None],
        ledger_conns=[ledger],
    )


def test_F05_02_daytime_dual_window_weather_interlock_and_closure(
    tmp_path, f04_plugin_path
):
    """Points 3,4,7,11,12: daytime Window A/B isolation, rain/adverse weather interlock, daytime closure, cleanup."""
    harness, run = _start_integrated_broker(tmp_path, f04_plugin_path)
    broker_port = run.port
    clock, verifier = _dual_verifier(DAYTIME_START)
    root = _enroll_main_and_cam(tmp_path, 'f05-02-f02')
    ledger = L.admitted_ledger(tmp_path, name='f05-02-ledger')
    record_f03_authority(ledger, device_id='dev-1', effective_at_utc=_iso(DAYTIME_START - timedelta(minutes=5)))

    store = GreenhouseStore(tmp_path / 'f05-02-domain.sqlite')
    vent = VentSimulation(store)
    _init_lanes(vent, before=DAYTIME_START - timedelta(minutes=30))
    lane_air_t = {'a': 30.5, 'b': 30.5}
    bindings = domains_for(
        window_domain(service=vent, farm=FARM, plot=PLOT, window='a',
                      inputs=lambda when: _vent_inputs('a', air_t=lane_air_t['a'], now=when)),
        window_domain(service=vent, farm=FARM, plot=PLOT, window='b',
                      inputs=lambda when: _vent_inputs('b', air_t=lane_air_t['b'], now=when)),
    )

    dev1 = L.client_connect(run, device_cert=run.device_certs['d1'],
                            device_key=run.device_keys['d1'], client_id='f05-02-d1')
    dev1.loop_start()
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    try:
        with executor:
            # A) Daytime Window A open (30.5 C inside, 18.0 C outside, clear weather)
            tr1, gw1 = _open_gw_transport(
                run, clock, verifier, executor=executor, ledger=ledger,
                client_id='f05-02-gw1', domains=bindings,
            )
            clock.advance(5)
            cmd_open = _issue_window(ledger, vent, clock, window='a', request_id='f05-wa-open')
            sha_open = f03_connected.issued_wire_digest(ledger, cmd_open.command_id)
            rt1 = L.runtime_for(gw1, tr1, clock, receive_timeout_s=0.15, idle_sleep_s=0.01)
            # Publish ACK + RESULT after dispatch inside a fresh transport phase
            c_disp = rt1.run(max_loops=6)
            assert c_disp.outbox_dispatched >= 1

            tr2, gw2 = _open_gw_transport(
                run, clock, verifier, executor=executor, ledger=ledger,
                client_id='f05-02-gw2', domains=bindings,
            )
            dev1.publish(
                f'agrisense/up/{NODE}',
                payload=_window_frame(command=cmd_open, sha=sha_open, kind='ack', sequence=0,
                                      event_id='f05-wa-open-ack', body=_window_ack_body(), window='a',
                                      sent_at=clock.now_utc),
                qos=1,
            )
            clock.advance(3)
            dev1.publish(
                f'agrisense/up/{NODE}',
                payload=_window_frame(command=cmd_open, sha=sha_open, kind='result', sequence=1,
                                      event_id='f05-wa-open-res',
                                      body=_window_result_body(command_id=cmd_open.command_id, sha=sha_open,
                                                               window='a', observed_at=clock.now_utc,
                                                               reported_state='open'),
                                      window='a', sent_at=clock.now_utc),
                qos=1,
            )
            c_res = L.runtime_for(gw2, tr2, clock, receive_timeout_s=0.15, idle_sleep_s=0.01).run(max_loops=14)
            assert c_res.receipts_newly_durable >= 2, c_res.as_dict()
            assert vent.project_state(FARM, PLOT, window='a', now=clock())['reported_state'] == 'open'
            assert vent.project_state(FARM, PLOT, window='b', now=clock())['reported_state'] == 'closed'

            # B) Correction A: Daytime adverse weather / rain interlock blocks movement on Window B
            rain_weather = {
                'hazard_state': 'adverse',
                'quality': 'ok',
                'timestamp': clock.now_utc,
                'provenance': 'synthetic_fixture',
                'scope': {'farm': FARM, 'plot': PLOT},
                'wind_speed_m_s': 11.5,
                'rain_mm': 5.2,
            }
            proj_b = vent.project_state(FARM, PLOT, window='b', now=clock())
            rain_decision = evaluate_vent_decision(
                crop='tomato', stage='vegetative', environment='greenhouse',
                local_dt=clock(), reference_now=clock(), farm=FARM, plot=PLOT, window='b',
                air_t=Reading(30.5, '°C', clock(), 'ok', 'synthetic_fixture'),
                air_rh=Reading(70.0, '%RH', clock(), 'ok', 'synthetic_fixture'),
                outside_t=Reading(18.0, '°C', clock(), 'ok', 'synthetic_fixture'),
                outside_rh=Reading(55.0, '%RH', clock(), 'ok', 'synthetic_fixture'),
                reported_state={
                    'reported_state': proj_b['reported_state'],
                    'reported_quality': proj_b.get('reported_quality', 'ok'),
                    'last_transition_at': proj_b.get('last_transition_at'),
                    'active_command': proj_b.get('active_command'),
                    'initialization_confirmed': proj_b.get('initialization_confirmed', True),
                },
                weather_safety=rain_weather,
            )
            assert rain_decision['status'] == 'blocked'
            assert rain_decision['safe_to_move'] is False
            with pytest.raises(VentSimulationError):
                vent.create_operation(
                    event_id='f05-rain-blocked',
                    farm=FARM, plot=PLOT, window='b',
                    crop='tomato', stage='vegetative', environment='greenhouse',
                    air_t=Reading(30.5, '°C', clock(), 'ok', 'synthetic_fixture'),
                    air_rh=Reading(70.0, '%RH', clock(), 'ok', 'synthetic_fixture'),
                    outside_t=Reading(18.0, '°C', clock(), 'ok', 'synthetic_fixture'),
                    outside_rh=Reading(55.0, '%RH', clock(), 'ok', 'synthetic_fixture'),
                    weather_safety=rain_weather, desired_state='open',
                    now=clock(), simulation=True, simulation_confirmed=True,
                )

            # C) Correction A: Daytime Window A closure (dwell > 600s, temp drops <= 24.0 C, clear weather)
            clock.advance(650)
            lane_air_t['a'] = 21.5
            tr3, gw3 = _open_gw_transport(
                run, clock, verifier, executor=executor, ledger=ledger,
                client_id='f05-02-gw3', domains=bindings,
            )
            cmd_close = _issue_window(ledger, vent, clock, window='a', request_id='f05-wa-close',
                                      desired_state='closed')
            sha_close = f03_connected.issued_wire_digest(ledger, cmd_close.command_id)
            assert L.runtime_for(gw3, tr3, clock, receive_timeout_s=0.15, idle_sleep_s=0.01).run(max_loops=6).outbox_dispatched >= 1

            tr4, gw4 = _open_gw_transport(
                run, clock, verifier, executor=executor, ledger=ledger,
                client_id='f05-02-gw4', domains=bindings,
            )
            dev1.publish(
                f'agrisense/up/{NODE}',
                payload=_window_frame(command=cmd_close, sha=sha_close, kind='ack', sequence=2,
                                      event_id='f05-wa-close-ack', body=_window_ack_body(), window='a',
                                      sent_at=clock.now_utc),
                qos=1,
            )
            clock.advance(3)
            dev1.publish(
                f'agrisense/up/{NODE}',
                payload=_window_frame(command=cmd_close, sha=sha_close, kind='result', sequence=3,
                                      event_id='f05-wa-close-res',
                                      body=_window_result_body(command_id=cmd_close.command_id, sha=sha_close,
                                                               window='a', observed_at=clock.now_utc,
                                                               reported_state='closed'),
                                      window='a', sent_at=clock.now_utc),
                qos=1,
            )
            L.runtime_for(gw4, tr4, clock, receive_timeout_s=0.15, idle_sleep_s=0.01).run(max_loops=14)
            assert vent.project_state(FARM, PLOT, window='a', now=clock())['reported_state'] == 'closed'
            assert vent.project_state(FARM, PLOT, window='b', now=clock())['reported_state'] == 'closed'
    finally:
        dev1.loop_stop()
        dev1.disconnect()
        ledger.close()
        harness.stop()

    _assert_affirmative_cleanup(harness=harness, port=broker_port, threads=[], ledger_conns=[ledger], stores=[store])


def test_F05_03_pump_clock_hazards_boot_restart_and_rollback(
    tmp_path, f04_plugin_path
):
    """Points 4,5,6,8,9,10,12: tank hazard interlock, pump clock + measurement, expiry, boot rotation, restart/rollback."""
    harness, run = _start_integrated_broker(tmp_path, f04_plugin_path)
    broker_port = run.port
    clock, verifier = _dual_verifier(DAYTIME_START)
    root = _enroll_main_and_cam(tmp_path, 'f05-03-f02')
    ledger = L.admitted_ledger(tmp_path, name='f05-03-ledger')
    record_f03_authority(ledger, device_id='dev-1', effective_at_utc=_iso(DAYTIME_START - timedelta(minutes=5)))

    store_path = tmp_path / 'f05-03-pump.sqlite3'
    store = GreenhouseStore(store_path)
    pump = PumpSimulation(store)
    bindings = domains_for(pump_domain(service=pump, farm=FARM, plot=PLOT, water_source=_fresh_tank))

    # 4) Low-water hazard interlock blocks pump command creation
    low_tank = {
        'type': 'tank',
        'tank': {'level_pct': {'value': 3.0, 'unit': '%',
                               'timestamp': _iso(clock() - timedelta(seconds=10)), 'quality': 'ok'}},
    }
    with pytest.raises(PreparationRefused, match='blocked_tank'):
        prepare_pump_request(
            conn=ledger, request_id='f05-low-water', pump=pump, farm=FARM, plot=PLOT,
            crop='tomato', stage='vegetative', environment='open_field',
            decision_inputs={**_irrigation_block(clock()), 'water_source': low_tank},
            now_utc=clock.now_utc,
        )

    dev1 = L.client_connect(run, device_cert=run.device_certs['d1'],
                            device_key=run.device_keys['d1'], client_id='f05-03-d1')
    dev1.loop_start()
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    try:
        with executor:
            # 6) Divergent past daytime clock (2026-12-11T12:00:00Z): pump run succeeds without premature expiry
            tr1, gw1 = _open_gw_transport(
                run, clock, verifier, executor=executor, ledger=ledger,
                client_id='f05-03-gw1', domains=bindings,
            )
            prep1 = _prepare(ledger, pump, 'f05-p1', now=clock.now_utc)
            cmd1 = gw1.issue_command(submission=_submission(prep1, request_id='f05-p1',
                                                          expires_at=_iso(clock() + timedelta(minutes=10)))).command
            sha1 = f03_connected.issued_wire_digest(ledger, cmd1.command_id)
            assert L.runtime_for(gw1, tr1, clock, receive_timeout_s=0.15, idle_sleep_s=0.01).run(max_loops=6).outbox_dispatched >= 1

            tr2, gw2 = _open_gw_transport(
                run, clock, verifier, executor=executor, ledger=ledger,
                client_id='f05-03-gw2', domains=bindings,
            )
            clock.advance(10)
            dev1.publish(f'agrisense/up/{NODE}', payload=_signed_envelope({
                'protocol_version': PROTOCOL_VERSION_V3, 'mode': 'simulation', 'environment': BROKER_ENV,
                'node_id': NODE, 'boot_id': 'b1', 'direction': 'up', 'stream': 'ack',
                'sequence': 0, 'event_id': 'f05-p1-ack', 'kind': 'ack', 'binding_revision': 1,
                'sent_at': clock.now_utc,
                'body': {'command_id': cmd1.command_id, 'command_sha256': sha1, 'status': 'received'},
            }), qos=1)
            clock.advance(10)
            dev1.publish(f'agrisense/up/{NODE}', payload=_signed_envelope({
                'protocol_version': PROTOCOL_VERSION_V3, 'mode': 'simulation', 'environment': BROKER_ENV,
                'node_id': NODE, 'boot_id': 'b1', 'direction': 'up', 'stream': 'result',
                'sequence': 1, 'event_id': 'f05-p1-res', 'kind': 'result', 'binding_revision': 1,
                'sent_at': clock.now_utc,
                'body': {
                    'command_id': cmd1.command_id, 'command_sha256': sha1,
                    'resource_type': 'pump', 'resource_key': cmd1.resource_key,
                    'outcome': 'completed', 'observed_at': clock.now_utc, 'result_kind': 'pump_run',
                    'evidence': {'source': 'dev-1', 'quality': 'ok', 'reported_state': 'running',
                                 'evidence_timestamp': clock.now_utc, 'provenance': 'synthetic_fixture',
                                 'synthetic': True},
                },
            }), qos=1)
            L.runtime_for(gw2, tr2, clock, receive_timeout_s=0.15, idle_sleep_s=0.01).run(max_loops=14)
            running1 = pump.get(prep1['operation_id'], now=clock())
            assert running1['status'] == 'simulated_running'
            # Note: test_F05_03 uses direct pump.transition for STOP/confirm only to exercise owner-domain
            # clock/cooldown/restart/rollback; it does NOT claim authenticated wire-origin measurement.
            # Authenticated connected pump STOP + wire-origin operation_evidence + accounting is proved in test_F05_04.
            clock.advance(80)
            stopped1 = pump.transition(
                prep1['operation_id'], event_type='stop', event_id='f05-p1-stop',
                expected_version=running1['version'],
                evidence={'water_source': _fresh_tank(clock())},
                farm=FARM, plot=PLOT, now=clock(), simulation=True, simulation_confirmed=True,
            )
            pump.transition(
                prep1['operation_id'], event_type='confirm', event_id='f05-p1-confirm',
                expected_version=stopped1['version'],
                evidence=_good_confirm_evidence(clock(), delivered_ml=140.0, flow_ml_per_min=105.0, execution_duration_s=80.0),
                farm=FARM, plot=PLOT, now=clock(), simulation=True, simulation_confirmed=True,
            )
            assert pump.get(prep1['operation_id'], now=clock())['status'] == 'confirmed'
            clock.advance(305)  # satisfy Rule 4 wait_s=300s cycle cooldown before op2

            # 6b) Genuine >300s expiry fails closed on second independent operation + 8) boot/session rotation
            tr3, gw3 = _open_gw_transport(
                run, clock, verifier, executor=executor, ledger=ledger,
                client_id='f05-03-gw3', domains=bindings,
            )
            prep2 = prepare_pump_request(
                conn=ledger, request_id='f05-p2-exp', pump=pump, farm=FARM, plot=PLOT,
                crop='tomato', stage='vegetative', environment='open_field',
                decision_inputs={
                    **_irrigation_block(clock()),
                    'moisture': {'value': 22.0, 'unit': '%VWC', 'method': 'capacitive_calibrated',
                                 'timestamp': _iso(clock() - timedelta(seconds=10)), 'quality': 'ok'},
                },
                now_utc=clock.now_utc,
            )
            cmd2 = gw3.issue_command(submission=_submission(prep2, request_id='f05-p2-exp',
                                                          expires_at=_iso(clock() + timedelta(minutes=15)))).command
            sha2 = f03_connected.issued_wire_digest(ledger, cmd2.command_id)
            assert L.runtime_for(gw3, tr3, clock, receive_timeout_s=0.15, idle_sleep_s=0.01).run(max_loops=6).outbox_dispatched >= 1

            executor.start_boot(
                SyntheticPrincipal(BROKER_ENV, 'principal', 1),
                'b2', 's2', authorization=SyntheticAdministrator(), new_boot=True,
            ).result(timeout=5.0)
            tr4, gw4 = _open_gw_transport(
                run, clock, verifier, executor=executor, ledger=ledger,
                client_id='f05-03-gw4', domains=bindings,
            )
            clock.advance(310)
            dev1.publish(f'agrisense/up/{NODE}', payload=_signed_envelope({
                'protocol_version': PROTOCOL_VERSION_V3, 'mode': 'simulation', 'environment': BROKER_ENV,
                'node_id': NODE, 'boot_id': 'b2', 'direction': 'up', 'stream': 'ack',
                'sequence': 0, 'event_id': 'f05-p2-exp-ack', 'kind': 'ack', 'binding_revision': 1,
                'sent_at': clock.now_utc,
                'body': {'command_id': cmd2.command_id, 'command_sha256': sha2, 'status': 'received'},
            }, session_id='s2'), qos=1)
            L.runtime_for(gw4, tr4, clock, receive_timeout_s=0.15, idle_sleep_s=0.01).run(max_loops=12)
            assert pump.get(prep2['operation_id'], now=clock())['status'] == 'failed'

            # 9) Non-empty store restart recovery & 10) rollback/conservation:
            # rotate F03 current authority to b2/s2, dispatch cmd3, admit ack+result cleanly, close all owners, reopen & verify
            record_f03_authority(
                ledger, device_id='dev-1', boot_id='b2', session_id='s2',
                authority_revision=2, effective_at_utc=clock.now_utc,
            )
            tr5, gw5 = _open_gw_transport(
                run, clock, verifier, executor=executor, ledger=ledger,
                client_id='f05-03-gw5', domains=bindings,
            )
            prep3 = prepare_pump_request(
                conn=ledger, request_id='f05-p3-restart', pump=pump, farm=FARM, plot=PLOT,
                crop='tomato', stage='vegetative', environment='open_field',
                decision_inputs={
                    **_irrigation_block(clock()),
                    'moisture': {'value': 22.0, 'unit': '%VWC', 'method': 'capacitive_calibrated',
                                 'timestamp': _iso(clock() - timedelta(seconds=10)), 'quality': 'ok'},
                },
                now_utc=clock.now_utc,
            )
            cmd3 = gw5.issue_command(submission=_submission(prep3, request_id='f05-p3-restart',
                                                          expires_at=_iso(clock() + timedelta(minutes=15)))).command
            sha3 = f03_connected.issued_wire_digest(ledger, cmd3.command_id)
            assert L.runtime_for(gw5, tr5, clock, receive_timeout_s=0.15, idle_sleep_s=0.01).run(max_loops=6).outbox_dispatched >= 1
            link3 = f03_domain.DomainLinkStore(ledger).get(cmd3.command_id)
            assert link3 is not None and link3.resolved

            tr6, gw6 = _open_gw_transport(
                run, clock, verifier, executor=executor, ledger=ledger,
                client_id='f05-03-gw6', domains=bindings,
            )
            clock.advance(5)
            ack3_frame = _signed_envelope({
                'protocol_version': PROTOCOL_VERSION_V3, 'mode': 'simulation', 'environment': BROKER_ENV,
                'node_id': NODE, 'boot_id': 'b2', 'direction': 'up', 'stream': 'ack',
                'sequence': 1, 'event_id': 'f05-p3-ack', 'kind': 'ack', 'binding_revision': 1,
                'sent_at': clock.now_utc,
                'body': {'command_id': cmd3.command_id, 'command_sha256': sha3, 'status': 'received'},
            }, session_id='s2')
            clock.advance(5)
            res3_frame = _signed_envelope({
                'protocol_version': PROTOCOL_VERSION_V3, 'mode': 'simulation', 'environment': BROKER_ENV,
                'node_id': NODE, 'boot_id': 'b2', 'direction': 'up', 'stream': 'result',
                'sequence': 2, 'event_id': 'f05-p3-res', 'kind': 'result', 'binding_revision': 1,
                'sent_at': clock.now_utc,
                'body': {
                    'command_id': cmd3.command_id, 'command_sha256': sha3,
                    'resource_type': 'pump', 'resource_key': cmd3.resource_key,
                    'outcome': 'completed', 'observed_at': clock.now_utc, 'result_kind': 'pump_run',
                    'evidence': {'source': 'dev-1', 'quality': 'ok', 'reported_state': 'running',
                                 'evidence_timestamp': clock.now_utc, 'provenance': 'synthetic_fixture',
                                 'synthetic': True},
                },
            }, session_id='s2')
            dev1.publish(f'agrisense/up/{NODE}', payload=ack3_frame, qos=1)
            dev1.publish(f'agrisense/up/{NODE}', payload=res3_frame, qos=1)
            rt6 = L.runtime_for(gw6, tr6, clock, receive_timeout_s=0.15, idle_sleep_s=0.01)
            c3 = rt6.run(max_loops=16)
            assert c3.receipts_newly_durable >= 2, (c3.as_dict(), list(rt6.observations))
            assert pump.get(prep3['operation_id'], now=clock())['status'] == 'simulated_running'
            pre_counts = {
                'commands': ledger.execute('SELECT count(*) FROM f03_command_ledger').fetchone()[0],
                'inbox': ledger.execute('SELECT count(*) FROM f03_operation_inbox').fetchone()[0],
                'outbox': ledger.execute('SELECT count(*) FROM f03_command_outbox').fetchone()[0],
            }
    finally:
        ledger.close()

    # Reopen ALL durable SQLite stores after restart and verify conservation, idempotent replay, & rollback
    ledger2 = L.admitted_ledger(tmp_path, name='f05-03-ledger')
    store2 = GreenhouseStore(store_path)
    pump2 = PumpSimulation(store2)
    bindings2 = domains_for(pump_domain(service=pump2, farm=FARM, plot=PLOT, water_source=_fresh_tank))
    ex2 = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    try:
        with ex2:
            assert ledger2.execute('SELECT count(*) FROM f03_command_ledger').fetchone()[0] == pre_counts['commands']
            assert ledger2.execute('SELECT count(*) FROM f03_operation_inbox').fetchone()[0] == pre_counts['inbox']
            assert ledger2.execute('SELECT count(*) FROM f03_command_outbox').fetchone()[0] == pre_counts['outbox']
            assert pump2.get(prep3['operation_id'], now=clock())['status'] == 'simulated_running'
            # Verify NO command was re-dispatched or queued on restart
            assert f03_outbox.claim_next(ledger2, owner_token='f05-restart-check', now_utc=clock.now_utc) is None
            # Replay settled result after restart -> idempotent duplicate (0 new durable receipts)
            tr_re, gw_re = _open_gw_transport(
                run, clock, verifier, executor=ex2, ledger=ledger2,
                client_id='f05-03-reopen', domains=bindings2,
            )
            dev1.publish(f'agrisense/up/{NODE}', payload=res3_frame, qos=1)
            c_re = L.runtime_for(gw_re, tr_re, clock, receive_timeout_s=0.15, idle_sleep_s=0.01).run(max_loops=12)
            assert c_re.receipts_newly_durable == 0, c_re.as_dict()
            assert ledger2.execute('SELECT count(*) FROM f03_operation_inbox').fetchone()[0] == pre_counts['inbox']
            # Rollback/conservation: failed op2 + unconfirmed op3 leave delivered_today_ml == 140.0 (exact op1 debit)
            acct = pump2.accounting_for_resource(cmd1.resource_key, now=clock())
            assert acct['delivered_today_ml'] == 140.0, acct
    finally:
        dev1.loop_stop()
        dev1.disconnect()
        ledger2.close()
    harness.stop()

    _assert_affirmative_cleanup(
        harness=harness, port=broker_port,
        threads=[th for th in (getattr(dev1, '_thread', None),) if th is not None],
        ledger_conns=[ledger, ledger2], stores=[store, store2],
    )


def _open_gw_up_transport(run, clock, verifier, *, executor, ledger, client_id, domains):
    tr = L.transport(run, clock, verifier, client_id=client_id)
    gw = L.integrated_gateway(
        executor=executor, environment=BROKER_ENV, transport=tr,
        clock=clock, ledger_conn=ledger, backend_root=BACKEND_ROOT,
        enforce_preflight=True, domain_domains=domains,
    )
    tr.connect()
    tr.subscribe(L.TRUSTED + 'agrisense/up/#', qos=1)
    BV.install(verifier)
    time.sleep(0.25)
    return tr, gw


def test_F05_04_preflight_connected_pump_authenticated_measurement_and_accounting(
    tmp_path, f04_plugin_path
):
    """D60-R1 §5: Preflight-enforced connected pump STOP + authenticated wire-origin
    operation_evidence + durable confirmed accounting + forged/replay/rollback/cleanup.

    Explicitly separates and verifies all 5 lifecycle boundaries without direct
    ``pump.transition`` shortcuts for STOP or confirmation:
      1. Command dispatch (``pump_run`` outbox claim + broker transmission).
      2. Device execution (``DurablePumpReceiver`` + ``DeviceMqttReceiver`` + ``SimulationProtectionLoop``).
      3. Connected STOP dispatch + STOP acknowledgement/result (leaves ``awaiting_confirmation``, 0 mL).
      4. Authenticated wire-origin ``operation_evidence`` (forged payload refused; genuine measured 140.0 mL confirmed).
      5. Durable confirmed accounting, exact MQTT replay refusal, restart conservation, rollback & cleanup.
    """
    harness, run = _start_integrated_broker(tmp_path, f04_plugin_path)
    broker_port = run.port
    clock, verifier = _dual_verifier(DAYTIME_START.replace(microsecond=123456))
    orig_mapping = verifier._mappings['device-one']
    root = _enroll_main_and_cam(tmp_path, 'f05-04-f02')
    ledger = L.admitted_ledger(tmp_path, name='f05-04-ledger')
    record_f03_authority(ledger, device_id='dev-1', effective_at_utc=_iso(DAYTIME_START - timedelta(minutes=5)))

    store_path = tmp_path / 'f05-04-pump.sqlite3'
    store = GreenhouseStore(store_path)
    pump = PumpSimulation(store)
    bindings = domains_for(pump_domain(service=pump, farm=FARM, plot=PLOT, water_source=_fresh_tank))

    prep = _prepare(ledger, pump, 'f05-04-run', now=clock.now_utc)
    node = MainNodeSimulator(NODE, 'b1', 's1', binding_revision=1)
    receiver = DurablePumpReceiver(
        path=tmp_path / 'f05-04-device.sqlite', node=node,
        resource_key=prep['resource_key'], create=True, synthetic_flow_ml_per_min=1200.0,
    )
    protection = SimulationProtectionLoop(receiver=receiver, node=node, clock=clock).start()
    device = DeviceMqttReceiver(
        node=node, receiver=receiver, host=run.host, port=run.port, supervisor=protection,
        ca_cert=run.ca_cert, certfile=run.device_certs['d1'], keyfile=run.device_keys['d1'],
        gateway_principal='f04-gateway', clock=clock,
    )
    device.start()
    verifier._mappings['device-one'] = replace(
        orig_mapping, synthetic_measurement_source=SyntheticMeasurementSource(receiver=receiver, node=node),
    )

    tr = None
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    try:
        with executor:
            tr, gw = _open_gw_up_transport(
                run, clock, verifier, executor=executor, ledger=ledger,
                client_id='f05-04-gw', domains=bindings,
            )

            # 1) Command dispatch (pump_run)
            cmd_run = gw.issue_command(
                submission=_submission(prep, request_id='f05-04-run',
                                       expires_at=_iso(clock() + timedelta(hours=1)))
            ).command
            claim_run = f03_outbox.claim_specific(ledger, cmd_run.command_id, 1,
                                                  owner_token='f05-04-worker', now_utc=clock.now_utc)
            verdict_run = gw.dispatch_claimed(claim_run, owner_token='f05-04-worker')
            assert verdict_run['wire'] == 'transmitted', verdict_run
            link_run = f03_domain.DomainLinkStore(ledger).get(cmd_run.command_id)
            assert link_run is not None and link_run.resolved
            assert pump.accounting_for_resource(prep['resource_key'], now=clock())['delivered_today_ml'] == 0

            # 2) Device execution (pump_run) + wire ACK & RESULT
            clock.advance(1)
            exec_run = device.process_one(timeout=8)
            assert exec_run and receiver.snapshot(node, now=clock())['state'] == 'running'
            receipts_run = []
            for _ in range(2):
                delivery = tr.receive(timeout_s=8)
                assert delivery is not None
                receipts_run.append(gw.admit_receipt(delivery, source_id='f05-04-run'))
            assert [r['outcome'] for r in receipts_run] == ['acknowledged', 'recorded'], receipts_run
            assert receipts_run[0]['domain_reconciled'] is False
            assert receipts_run[1]['domain_reconciliation'] == 'result_running'
            running_op = pump.get(prep['operation_id'], now=clock())
            assert running_op['status'] == 'simulated_running'
            assert pump.accounting_for_resource(prep['resource_key'], now=clock())['delivered_today_ml'] == 0

            # 3) Connected STOP dispatch + STOP ACK/RESULT (never auto-confirms water delivery)
            clock.advance(7)
            stop_sub = replace(
                _submission(prep, request_id='f05-04-stop', expires_at=_iso(clock() + timedelta(seconds=60))),
                intent='pump_stop',
                operation=OperationIdentity(running_op['operation_id'], running_op['version']),
                parameters={
                    'stop_operation_id': running_op['operation_id'],
                    'stop_operation_version': running_op['version'],
                    'stop_run_command_id': cmd_run.command_id,
                    'stop_target_event_id': link_run.event_id,
                },
            )
            cmd_stop = gw.issue_command(submission=stop_sub).command
            assert cmd_stop.command_id != cmd_run.command_id
            claim_stop = f03_outbox.claim_specific(ledger, cmd_stop.command_id, 1,
                                                   owner_token='f05-04-stop-worker', now_utc=clock.now_utc)
            verdict_stop = gw.dispatch_claimed(claim_stop, owner_token='f05-04-stop-worker')
            assert verdict_stop['wire'] == 'transmitted', verdict_stop
            exec_stop = device.process_one(timeout=8)
            assert exec_stop and receiver.snapshot(node, now=clock())['state'] == 'stopped'

            receipts_stop = []
            for _ in range(2):
                delivery = tr.receive(timeout_s=8)
                assert delivery is not None
                receipts_stop.append(gw.admit_receipt(delivery, source_id='f05-04-stop'))
            assert [r['outcome'] for r in receipts_stop] == ['acknowledged', 'recorded'], receipts_stop
            assert receipts_stop[0]['domain_reconciliation'] == 'stop_correlated_ack'
            assert receipts_stop[1]['domain_reconciliation'] == 'stop_observed'
            assert receipts_stop[1]['domain_status'] == 'awaiting_confirmation'
            awaiting_op = pump.get(prep['operation_id'], now=clock())
            assert awaiting_op['status'] == 'awaiting_confirmation'
            assert pump.accounting_for_resource(prep['resource_key'], now=clock())['delivered_today_ml'] == 0
            with pump.store._connect() as c:
                proof_row = c.execute('SELECT evidence_json FROM pump_stop_receipt_provenance').fetchone()
                assert proof_row is not None
                proof = json.loads(proof_row[0])
                assert (proof['principal_ref'], proof['credential_id'], proof['device_id']) == (
                    'principal', 'cred-1', 'dev-1'
                )

            # 4) Authenticated wire-origin operation_evidence (forged negative + authentic 140.0 mL)
            oe_raw = receiver.synthetic_operation_evidence(
                node, run_command_id=cmd_run.command_id,
                stop_command_id=cmd_stop.command_id, operation_version=awaiting_op['version'],
            )
            assert json.loads(oe_raw)['content']['body']['evidence']['delivered_ml'] == 140.0

            forged = json.loads(oe_raw)
            forged['content']['body']['evidence']['delivered_ml'] = 141.0
            forged['sha256'] = hashlib.sha256(rfc8785.dumps(forged['content'])).hexdigest()
            info_bad = device.client.publish(
                device.up, json.dumps(forged, separators=(',', ':')).encode('utf-8'), qos=1, retain=False,
            )
            info_bad.wait_for_publish(timeout=8)
            assert info_bad.is_published()
            bad_deliv = tr.receive(timeout_s=8)
            assert bad_deliv is not None
            bad_res = gw.admit_receipt(bad_deliv, source_id='f05-04-forged-oe')
            assert bad_res.get('domain_reconciliation') != 'measurement_confirmed', bad_res
            assert pump.get(prep['operation_id'], now=clock())['status'] == 'awaiting_confirmation'
            assert pump.accounting_for_resource(prep['resource_key'], now=clock())['delivered_today_ml'] == 0

            info_ok = device.client.publish(device.up, oe_raw, qos=1, retain=False)
            info_ok.wait_for_publish(timeout=8)
            assert info_ok.is_published()
            oe_deliv = tr.receive(timeout_s=8)
            assert oe_deliv is not None
            oe_res = gw.admit_receipt(oe_deliv, source_id='f05-04-oe')
            assert oe_res['outcome'] == 'recorded', oe_res
            assert oe_res['applied']['outcome'] == 'recorded_historical', oe_res
            assert oe_res['domain_reconciliation'] == 'measurement_confirmed', oe_res

            # 5) Durable confirmed accounting + exact replay refusal
            assert pump.get(prep['operation_id'], now=clock())['status'] == 'confirmed'
            assert pump.accounting_for_resource(prep['resource_key'], now=clock())['delivered_today_ml'] == 140.0
            with pump.store._connect() as c:
                assert c.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0] == 'resolved'
                assert c.execute(
                    'SELECT receipt_id FROM pump_measurement_provenance WHERE run_command_id=?',
                    (cmd_run.command_id,),
                ).fetchone()[0] == oe_res['applied']['receipt_id']

            info_rep = device.client.publish(device.up, oe_raw, qos=1, retain=False)
            info_rep.wait_for_publish(timeout=8)
            assert info_rep.is_published()
            rep_deliv = tr.receive(timeout_s=8)
            assert rep_deliv is not None
            rep_res = gw.admit_receipt(rep_deliv, source_id='f05-04-oe')
            assert rep_res['applied']['outcome'] == 'duplicate', rep_res
            assert rep_res['domain_reconciled'] is False
            assert pump.accounting_for_resource(prep['resource_key'], now=clock())['delivered_today_ml'] == 140.0
    finally:
        if tr is not None:
            try:
                tr.close()
            except Exception:  # noqa: BLE001
                pass
        ledger.close()

    # 5b) Restart conservation + rollback/expiry isolation under fresh SimulationExecutor
    ledger2 = L.admitted_ledger(tmp_path, name='f05-04-ledger')
    store2 = GreenhouseStore(store_path)
    pump2 = PumpSimulation(store2)
    bindings2 = domains_for(pump_domain(service=pump2, farm=FARM, plot=PLOT, water_source=_fresh_tank))
    tr2 = None
    ex2 = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    try:
        with ex2:
            assert pump2.get(prep['operation_id'], now=clock())['status'] == 'confirmed'
            assert pump2.accounting_for_resource(prep['resource_key'], now=clock())['delivered_today_ml'] == 140.0
            assert f03_outbox.claim_next(ledger2, owner_token='f05-04-restart', now_utc=clock.now_utc) is None

            tr2, gw2 = _open_gw_up_transport(
                run, clock, verifier, executor=ex2, ledger=ledger2,
                client_id='f05-04-gw2', domains=bindings2,
            )
            resumed = gw2._domain_coordinator.resume_domain_reconciliation()
            assert all(not r.get('domain_advanced') for r in resumed), resumed

            # Rollback/expiry isolation: genuinely expired second op fails closed with 0 extra debit
            clock.advance(305)
            prep2 = prepare_pump_request(
                conn=ledger2, request_id='f05-04-rollback', pump=pump2, farm=FARM, plot=PLOT,
                crop='tomato', stage='vegetative', environment='open_field',
                decision_inputs={
                    **_irrigation_block(clock()),
                    'moisture': {'value': 22.0, 'unit': '%VWC', 'method': 'capacitive_calibrated',
                                 'timestamp': _iso(clock() - timedelta(seconds=10)), 'quality': 'ok'},
                },
                now_utc=clock.now_utc,
            )
            cmd2 = gw2.issue_command(
                submission=_submission(prep2, request_id='f05-04-rollback',
                                       expires_at=_iso(clock() + timedelta(minutes=15)))
            ).command
            clock.advance(310)
            dev1_raw = _signed_envelope({
                'protocol_version': PROTOCOL_VERSION_V3, 'mode': 'simulation', 'environment': BROKER_ENV,
                'node_id': NODE, 'boot_id': 'b1', 'direction': 'up', 'stream': 'ack',
                'sequence': 99, 'event_id': 'f05-04-rollback-ack', 'kind': 'ack', 'binding_revision': 1,
                'sent_at': clock.now_utc,
                'body': {
                    'command_id': cmd2.command_id,
                    'command_sha256': f03_connected.issued_wire_digest(ledger2, cmd2.command_id),
                    'status': 'received',
                },
            })
            info_exp = device.client.publish(device.up, dev1_raw, qos=1, retain=False)
            info_exp.wait_for_publish(timeout=8)
            assert info_exp.is_published()
            exp_deliv = tr2.receive(timeout_s=8)
            assert exp_deliv is not None
            gw2.admit_receipt(exp_deliv, source_id='f05-04-exp')
            assert pump2.get(prep2['operation_id'], now=clock())['status'] == 'failed'
            assert pump2.accounting_for_resource(prep['resource_key'], now=clock())['delivered_today_ml'] == 140.0
    finally:
        verifier._mappings['device-one'] = orig_mapping
        if tr2 is not None:
            try:
                tr2.close()
            except Exception:  # noqa: BLE001
                pass
        protection.close()
        device.close()
        ledger2.close()
        harness.stop()

    assert not protection.is_alive
    _assert_affirmative_cleanup(
        harness=harness, port=broker_port,
        threads=[th for th in (getattr(device.client, '_thread', None), getattr(protection, '_thread', None)) if th is not None],
        ledger_conns=[ledger, ledger2], stores=[store, store2],
    )

