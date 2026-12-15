"""D58-C & D58-D Integrated CP04 Transport Qualification Campaign.

Executes the integrated CP04 simulation strictly on the real connected path:
- Mosquitto 2.0.23 + ``f04_identity_forward.so`` + Paho MQTT 2.1.0;
- ``Gateway(..., enforce_preflight=True, backend_root=BACKEND_ROOT, domain_domains=...)``;
- ``ContinuousRuntime`` + ``SimulationExecutor`` + ``admit_owned`` F03 ledger;
- Real ``MainNodeSimulator`` (15 channels), ``CameraNodeSimulator`` (separate
  identity), ``DeviceMqttReceiver`` + ``SimulationProtectionLoop``,
  ``PumpSimulation``, and ``VentSimulation`` (windows A and B).

No ``enforce_preflight=False`` bypass, no fake brokers, no DB-fabricated receipts.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import time

import pytest

import f04_lifecycle_support as L
from f04_broker_support import BrokerClock
from f04_test_support import NODE, record_f03_authority
from iot import f03_connected, f03_outbox, f03_schema
from iot.f02_b23_executor import SimulationExecutor
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Binding, Registry, SyntheticAdministrator
from iot.f02_sessions import Sessions, SyntheticPrincipal
from iot.f03_contracts import OperationIdentity
from iot.f03_domain import DomainLinkStore
from iot.f04_broker_verifier import BrokerVerifier, EnrollmentMapping
import iot.f04_broker_verifier as BV
from iot.f04_camera_node import CameraNodeSimulator
from iot.f04_device_mqtt import DeviceMqttReceiver
from iot.f04_device_protection import SimulationProtectionLoop
from iot.f04_domain_reconciliation import domains_for, pump_domain, window_domain
from iot.f04_main_node import (
    DegradedObservation,
    DurablePumpReceiver,
    MainNodeSimulator,
    NOMINAL,
)
from iot.f04_principal import BROKER_ENVIRONMENT as BROKER_ENV
from scripts.f04_broker.broker_harness import BrokerHarness
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation, PumpSimulationError
from services.vent_simulation import VentSimulation
from test_f04_domain_reconciliation import _init_lanes, _vent_inputs
from test_f04_pump_connected import _fresh_tank, _good_confirm_evidence
from test_f04_pump_lifecycle import _iso, _prepare, _submission
from test_f04_window_connected import (
    _issue_window,
    _window_ack_body,
    _window_frame,
    _window_result_body,
)

BACKEND_ROOT = Path(__file__).resolve().parent.parent
FARM = 'farm-1'
PLOT = 'plot-1'


def _daytime_clock() -> BrokerClock:
    now = datetime.now(timezone.utc)
    anchor = now.replace(hour=12, minute=0, second=0, microsecond=0)
    if anchor > now:
        anchor = anchor - timedelta(days=1)
    return BrokerClock(start=anchor)


def _start_integrated_broker(tmp_path: Path, f04_plugin_path: Path):
    harness = BrokerHarness(
        directory=tmp_path / 'broker',
        devices=[('d1', 'device-one'), ('d2', 'device-two')],
        node_for=lambda dev: NODE if dev == 'd1' else 'n2',
        mosquitto=os.environ.get('F04_MOSQUITTO'),
        plugin=f04_plugin_path,
        source_patterns=('agrisense/up/+', 'agrisense/down/+'),
        device_trusted_downlinks=True,
    )
    return harness, harness.start()


def _open_gw_transport(run, clock, verifier, *, executor, ledger, client_id,
                       domains=None):
    tr = L.transport(run, clock, verifier, client_id=client_id)
    gw = L.integrated_gateway(
        executor=executor, environment=BROKER_ENV, transport=tr,
        clock=clock, ledger_conn=ledger, backend_root=BACKEND_ROOT,
        enforce_preflight=True, domain_domains=domains,
    )
    tr.connect()
    tr.subscribe(L.TRUSTED + '#', qos=1)
    BV.install(verifier)
    time.sleep(0.25)
    return tr, gw


# =========================================================================== #
# Campaign 1: Continuous headless telemetry, camera heartbeat, faults & lifecycle
# =========================================================================== #
def test_D58_cp04_continuous_telemetry_heartbeat_and_faults(
    tmp_path, f04_plugin_path
):
    """Continuous multi-cycle telemetry/heartbeat across main & camera nodes,
    missing/degraded sensor honesty, QoS1 duplicate replay, reconnect vs boot
    replacement, and wrong-identity refusal with Gateway preflight ENFORCED.
    """
    harness, run = _start_integrated_broker(tmp_path, f04_plugin_path)
    clock = _daytime_clock()
    root = L.provision(tmp_path, name='cp04-c1-main', node=NODE)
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

    verifier = BrokerVerifier(enrollments=[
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
    ], clock=clock)

    main = MainNodeSimulator(NODE, 'b1', 's1', binding_revision=1)
    cam = CameraNodeSimulator('n2', 'cb1', 'cs1', environment=BROKER_ENV,
                              binding_revision=1)

    ledger = L.admitted_ledger(tmp_path, name='cp04-c1-ledger')
    record_f03_authority(ledger, device_id='dev-1')

    dev1 = L.client_connect(run, device_cert=run.device_certs['d1'],
                            device_key=run.device_keys['d1'],
                            client_id='cp04-c1-d1')
    dev2 = L.client_connect(run, device_cert=run.device_certs['d2'],
                            device_key=run.device_keys['d2'],
                            client_id='cp04-c1-d2')
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    try:
        with executor:
            # Phase A: Continuous telemetry + heartbeats + QoS1 duplicate + degraded + spoof
            tr1, gw1 = _open_gw_transport(
                run, clock, verifier, executor=executor, ledger=ledger,
                client_id='cp04-c1-gw1',
            )
            assert gw1.counts['preflight_enforced'] is True
            assert gw1.counts['preflight']['profile_resolved'] is True

            for _ in range(3):
                clock.advance(1)
                state = replace(NOMINAL, observed_at=clock.now_utc)
                dev1.publish(f'agrisense/up/{NODE}',
                             payload=main.telemetry(state, sent_at=clock.now_utc),
                             qos=1)
            clock.advance(1)
            dev1.publish(f'agrisense/up/{NODE}',
                         payload=main.heartbeat(status='online', sent_at=clock.now_utc),
                         qos=1)
            dev2.publish('agrisense/up/n2',
                         payload=cam.heartbeat(status='online', sent_at=clock.now_utc),
                         qos=1)

            replay_frame = main.telemetry(
                replace(NOMINAL, observed_at=clock.now_utc),
                sent_at=clock.now_utc,
            )
            dev1.publish(f'agrisense/up/{NODE}', payload=replay_frame, qos=1)
            dev1.publish(f'agrisense/up/{NODE}', payload=replay_frame, qos=1)

            degraded = DegradedObservation(
                readings_by_channel={},
                unavailable=frozenset({'soil_ph'}),
                degraded=(('temperature', 'stale', 'sensor_timeout'),),
                observed_at=clock.now_utc,
                nominal_for_unspecified=True,
            )
            dev1.publish(f'agrisense/up/{NODE}',
                         payload=main.telemetry(degraded, sent_at=clock.now_utc),
                         qos=1)

            # Spoofed identity: device-two attempts to speak as main node NODE
            spoof_frame = main.telemetry(
                replace(NOMINAL, observed_at=clock.now_utc),
                sent_at=clock.now_utc,
            )
            dev2.publish('agrisense/up/n2', payload=spoof_frame, qos=1)

            time.sleep(0.55)
            rt1 = L.runtime_for(gw1, tr1, clock,
                                receive_timeout_s=0.15, idle_sleep_s=0.01)
            c1 = rt1.run(max_loops=70)
            assert c1.ingress_newly_admitted == 7, c1.as_dict()
            assert c1.ingress_duplicate == 1, c1.as_dict()
            assert c1.ingress_processed == 8, c1.as_dict()
            assert c1.ingress_refused == 1, c1.as_dict()

            # Phase B: Reconnect new session (same boot) -> continues sequence cleanly
            executor.reconnect(
                SyntheticPrincipal(BROKER_ENV, 'principal', 1),
                'b1', 's2',
            ).result(timeout=30)
            main.new_session(session_id='s2')
            tr2, gw2 = _open_gw_transport(
                run, clock, verifier, executor=executor, ledger=ledger,
                client_id='cp04-c1-gw2',
            )
            clock.advance(1)
            dev1.publish(
                f'agrisense/up/{NODE}',
                payload=main.telemetry(
                    replace(NOMINAL, observed_at=clock.now_utc),
                    sent_at=clock.now_utc,
                ),
                qos=1,
            )
            time.sleep(0.3)
            rt2 = L.runtime_for(gw2, tr2, clock,
                                receive_timeout_s=0.15, idle_sleep_s=0.01)
            c2 = rt2.run(max_loops=40)
            assert c2.ingress_newly_admitted == 1, c2.as_dict()

            # Phase C: Boot replacement -> resets sequence counter cleanly
            executor.start_boot(
                SyntheticPrincipal(BROKER_ENV, 'principal', 1),
                'b2', 's3', authorization=SyntheticAdministrator(), new_boot=True,
            ).result(timeout=30)
            main.replace_boot(boot_id='b2', session_id='s3')
            tr3, gw3 = _open_gw_transport(
                run, clock, verifier, executor=executor, ledger=ledger,
                client_id='cp04-c1-gw3',
            )
            clock.advance(1)
            dev1.publish(
                f'agrisense/up/{NODE}',
                payload=main.telemetry(
                    replace(NOMINAL, observed_at=clock.now_utc),
                    sent_at=clock.now_utc,
                ),
                qos=1,
            )
            time.sleep(0.3)
            rt3 = L.runtime_for(gw3, tr3, clock,
                                receive_timeout_s=0.15, idle_sleep_s=0.01)
            c3 = rt3.run(max_loops=40)
            assert c3.ingress_newly_admitted == 1, c3.as_dict()
    finally:
        for obj in (dev1, dev2):
            try:
                obj.disconnect()
            except Exception:
                pass
        try:
            ledger.close()
        except Exception:
            pass
        harness.stop()

    counts = L.durable_counts(root)
    assert counts['iot_event'] == 9, counts
    # 4 full 15-ch + 1 replay-first 15-ch + 1 degraded/partial 14-ch + 2 reconnect/boot 15-ch = 104
    assert counts['iot_observation'] == 104, counts
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        nodes = {
            r[0] for r in lease._conn.execute(
                'SELECT DISTINCT node_id FROM iot_event'
            ).fetchall()
        }
        assert nodes == {NODE, 'n2'}, nodes
        stale_rows = lease._conn.execute(
            "SELECT count(*) FROM iot_observation WHERE channel_id='temperature' AND quality='stale'"
        ).fetchone()[0]
        assert stale_rows == 1, stale_rows
        ph_rows = lease._conn.execute(
            "SELECT count(*) FROM iot_observation WHERE channel_id='soil_ph'"
        ).fetchone()[0]
        assert ph_rows == 6, ph_rows


# =========================================================================== #
# Campaign 2: Concurrent Pump + Window A + Window B + Faults + Conservation
# =========================================================================== #
def _live_vent_inputs(window, *, now=None):
    """Build valid vent readings on the live scenario clock (daytime >29 C -> open,
    nighttime >22 C -> open, since 34.0 C > both ceilings and outside 18.0 C is cooler).
    """
    base = _vent_inputs(window, air_t=34.0, now=now)
    from rules.common import Reading
    when = now
    base['outside_t'] = Reading(18.0, '°C', timestamp=when - timedelta(seconds=5),
                                quality='ok', source='synthetic_fixture')
    return base


def test_D58_cp04_integrated_pump_and_dual_window_concurrent(
    tmp_path, f04_plugin_path
):
    """Unified supervised Gateway with preflight ON driving concurrent Pump
    run/stop (via DeviceMqttReceiver + SimulationProtectionLoop) and independent
    Window A & Window B lifecycles over one shared GreenhouseStore + F02 + F03.
    Includes low-water refusal, flow-fault uncertain_water, and Window B isolation.
    """
    harness, run = _start_integrated_broker(tmp_path, f04_plugin_path)
    clock = BrokerClock(start=datetime.now(timezone.utc).replace(microsecond=123456))
    root = L.provision(tmp_path, name='cp04-c2-f02', node=NODE)
    L.open_session(root, boot='b1', session='s1', node=NODE)
    ledger = L.admitted_ledger(tmp_path, name='cp04-c2-ledger')
    record_f03_authority(ledger, device_id='dev-1')

    shared_store = GreenhouseStore(tmp_path / 'cp04-c2-domain.sqlite')
    pump = PumpSimulation(shared_store)
    vent = VentSimulation(shared_store)
    for lane in ('a', 'b'):
        vent.initialize_state(
            farm=FARM, plot=PLOT, window=lane, state='closed', quality='ok',
            initialization_evidence={'provenance': 'synthetic_fixture', 'synthetic': True},
            event_id=f'init-{lane}', simulation=True, simulation_confirmed=True,
            now=clock() - timedelta(minutes=15),
        )

    auth_pump = _prepare(ledger, pump, 'cp04-pump-1', now=_iso(clock()))
    op_row = pump.get(auth_pump['operation_id'], now=clock())
    reserved_ml = op_row['reservation_ml']

    main_node = MainNodeSimulator(NODE, 'b1', 's1', binding_revision=1)
    receiver = DurablePumpReceiver(
        path=tmp_path / 'cp04-c2-device.sqlite',
        node=main_node,
        resource_key=auth_pump['resource_key'],
        create=True,
        synthetic_flow_ml_per_min=1200.0,
    )
    protection = SimulationProtectionLoop(
        receiver=receiver, node=main_node, clock=clock,
    ).start()
    dev_pump = DeviceMqttReceiver(
        node=main_node, receiver=receiver, host=run.host, port=run.port,
        supervisor=protection, ca_cert=run.ca_cert,
        certfile=run.device_certs['d1'], keyfile=run.device_keys['d1'],
        gateway_principal='f04-gateway', clock=clock,
    )
    dev_pump.start()

    verifier = L.verifier_for(
        run, clock, node=NODE, device_id='dev-1', credential_id='cred-1',
    )
    domains = domains_for(
        pump_domain(service=pump, farm=FARM, plot=PLOT, water_source=_fresh_tank),
        window_domain(service=vent, farm=FARM, plot=PLOT, window='a',
                      inputs=lambda when: _live_vent_inputs('a', now=when)),
        window_domain(service=vent, farm=FARM, plot=PLOT, window='b',
                      inputs=lambda when: _live_vent_inputs('b', now=when)),
    )
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    try:
        with executor:
            # --- 1) Issue pump_run, window A open, window B open concurrently ---
            tr1, gw1 = _open_gw_transport(
                run, clock, verifier, executor=executor, ledger=ledger,
                client_id='cp04-c2-gw1', domains=domains,
            )
            clock.advance(2)
            pump_cmd = gw1.issue_command(
                submission=_submission(
                    auth_pump, request_id='cp04-pump-1',
                    expires_at=_iso(clock() + timedelta(hours=1)),
                )
            ).command
            from tests.test_f03_cp03_entry import submission as f03_submission, scope as f03_scope
            from test_f03_cp03_connected import domain_resource
            win_a_cmd = gw1.issue_command(
                submission=f03_submission(
                    request_id='cp04-win-a',
                    intent='window_state',
                    sc=f03_scope(environment=BROKER_ENV, farm=FARM, plot=PLOT),
                    resource=domain_resource('window', farm=FARM, plot=PLOT, window='a'),
                    operation=OperationIdentity('op-cp04-win-a', 1),
                    parameters={'desired_state': 'open'},
                    expires=_iso(clock() + timedelta(hours=1)),
                )
            ).command
            win_b_cmd = gw1.issue_command(
                submission=f03_submission(
                    request_id='cp04-win-b',
                    intent='window_state',
                    sc=f03_scope(environment=BROKER_ENV, farm=FARM, plot=PLOT),
                    resource=domain_resource('window', farm=FARM, plot=PLOT, window='b'),
                    operation=OperationIdentity('op-cp04-win-b', 1),
                    parameters={'desired_state': 'open'},
                    expires=_iso(clock() + timedelta(hours=1)),
                )
            ).command

            pump_claim = f03_outbox.claim_specific(
                ledger, pump_cmd.command_id, 1,
                owner_token='cp04-pump-worker', now_utc=_iso(clock()),
            )
            verdict = gw1.dispatch_claimed(pump_claim, owner_token='cp04-pump-worker')
            assert verdict['wire'] == 'transmitted', verdict

            clock.advance(1)
            assert dev_pump.process_one(timeout=8)
            assert receiver.snapshot(main_node, now=clock())['state'] == 'running'

            rt_a = L.runtime_for(gw1, tr1, clock,
                                 receive_timeout_s=0.15, idle_sleep_s=0.01)
            c_a = rt_a.run(max_loops=60)
            assert c_a.receipts_acknowledged >= 1, (
                c_a.as_dict(), [o.detail for o in rt_a.observations]
            )
            assert c_a.receipts_recorded >= 1, c_a.as_dict()
            assert c_a.outbox_dispatched >= 2, (
                c_a.as_dict(), [o.detail for o in rt_a.observations]
            )

            pump_status = pump.get(auth_pump['operation_id'], now=clock())
            assert pump_status['status'] == 'simulated_running', pump_status
            acct_mid = pump.accounting_for_resource(
                auth_pump['resource_key'], now=clock()
            )
            assert acct_mid['delivered_today_ml'] == 0
            assert acct_mid['reserved_today_ml'] == reserved_ml

            # --- 2) Window A ACK+result & Window B crossed-identity fault ---
            sha_a = f03_connected.issued_wire_digest(ledger, win_a_cmd.command_id)
            sha_b = f03_connected.issued_wire_digest(ledger, win_b_cmd.command_id)
            link_a = DomainLinkStore(ledger).get(win_a_cmd.command_id)
            link_b = DomainLinkStore(ledger).get(win_b_cmd.command_id)
            assert link_a is not None and link_b is not None

            dev_win = L.client_connect(run, device_cert=run.device_certs['d1'],
                                       device_key=run.device_keys['d1'],
                                       client_id='cp04-c2-win')
            try:
                tr2, gw2 = _open_gw_transport(
                    run, clock, verifier, executor=executor, ledger=ledger,
                    client_id='cp04-c2-gw2', domains=domains,
                )
                clock.advance(2)
                obs_t = clock.now_utc
                dev_win.publish(
                    f'agrisense/up/{NODE}',
                    payload=_window_frame(
                        command=win_a_cmd, sha=sha_a, kind='ack', sequence=10,
                        event_id='cp04-ack-a', body=_window_ack_body(), window='a',
                        sent_at=obs_t,
                    ), qos=1,
                )
                bad_b_body = _window_result_body(
                    command_id=win_b_cmd.command_id, sha=sha_b,
                    window='a', observed_at=obs_t, reported_state='open',
                )
                dev_win.publish(
                    f'agrisense/up/{NODE}',
                    payload=_window_frame(
                        command=win_b_cmd, sha=sha_b, kind='result', sequence=11,
                        event_id='cp04-bad-b', body=bad_b_body, window='b',
                        sent_at=obs_t,
                    ), qos=1,
                )
                dev_win.publish(
                    f'agrisense/up/{NODE}',
                    payload=_window_frame(
                        command=win_a_cmd, sha=sha_a, kind='result', sequence=12,
                        event_id='cp04-res-a',
                        body=_window_result_body(
                            command_id=win_a_cmd.command_id, sha=sha_a,
                            window='a', observed_at=obs_t, reported_state='open',
                        ),
                        window='a', sent_at=obs_t,
                    ), qos=1,
                )
                time.sleep(0.45)
                rt_b = L.runtime_for(gw2, tr2, clock,
                                     receive_timeout_s=0.15, idle_sleep_s=0.01)
                c_b = rt_b.run(max_loops=60)
                assert c_b.receipts_refused >= 1, c_b.as_dict()
                assert c_b.receipts_recorded >= 1, c_b.as_dict()

                proj_op_a = vent.project_operation(
                    link_a.operation_id, farm=FARM, plot=PLOT, window='a', now=clock()
                )
                proj_op_b = vent.project_operation(
                    link_b.operation_id, farm=FARM, plot=PLOT, window='b', now=clock()
                )
                assert proj_op_a['status'] == 'confirmed', proj_op_a
                assert proj_op_b['status'] != 'confirmed', proj_op_b
                state_a = vent.project_state(FARM, PLOT, window='a', now=clock())
                state_b = vent.project_state(FARM, PLOT, window='b', now=clock())
                assert state_a['reported_state'] == 'open'
                assert state_a['initialization_evidence']['synthetic'] is True
                assert state_b['reported_state'] == 'closed'

                # Window B clean ACK + result succeeds independently
                tr3, gw3 = _open_gw_transport(
                    run, clock, verifier, executor=executor, ledger=ledger,
                    client_id='cp04-c2-gw3', domains=domains,
                )
                clock.advance(2)
                obs_b = clock.now_utc
                dev_win.publish(
                    f'agrisense/up/{NODE}',
                    payload=_window_frame(
                        command=win_b_cmd, sha=sha_b, kind='ack', sequence=13,
                        event_id='cp04-ack-b', body=_window_ack_body(), window='b',
                        sent_at=obs_b,
                    ), qos=1,
                )
                dev_win.publish(
                    f'agrisense/up/{NODE}',
                    payload=_window_frame(
                        command=win_b_cmd, sha=sha_b, kind='result', sequence=14,
                        event_id='cp04-res-b',
                        body=_window_result_body(
                            command_id=win_b_cmd.command_id, sha=sha_b,
                            window='b', observed_at=obs_b, reported_state='open',
                        ),
                        window='b', sent_at=obs_b,
                    ), qos=1,
                )
                time.sleep(0.4)
                rt_c = L.runtime_for(gw3, tr3, clock,
                                     receive_timeout_s=0.15, idle_sleep_s=0.01)
                c_c = rt_c.run(max_loops=60)
                assert c_c.receipts_recorded >= 1, c_c.as_dict()
                assert vent.project_operation(
                    link_b.operation_id, farm=FARM, plot=PLOT, window='b', now=clock()
                )['status'] == 'confirmed'
            finally:
                dev_win.disconnect()

            # --- 3) Authorized pump_stop over real broker -> confirmed + conservation ---
            tr4, gw4 = _open_gw_transport(
                run, clock, verifier, executor=executor, ledger=ledger,
                client_id='cp04-c2-gw4', domains=domains,
            )
            link_pump = DomainLinkStore(ledger).get(pump_cmd.command_id)
            clock.advance(75)
            stop_sub = replace(
                _submission(
                    auth_pump, request_id='cp04-pump-stop',
                    expires_at=_iso(clock() + timedelta(seconds=60)),
                ),
                intent='pump_stop',
                operation=OperationIdentity(
                    pump_status['operation_id'], pump_status['version']
                ),
                parameters={
                    'stop_operation_id': pump_status['operation_id'],
                    'stop_operation_version': pump_status['version'],
                    'stop_run_command_id': pump_cmd.command_id,
                    'stop_target_event_id': link_pump.event_id,
                },
            )
            stop_cmd = gw4.issue_command(submission=stop_sub).command
            stop_claim = f03_outbox.claim_specific(
                ledger, stop_cmd.command_id, 1,
                owner_token='cp04-stop-worker', now_utc=_iso(clock()),
            )
            stop_verdict = gw4.dispatch_claimed(
                stop_claim, owner_token='cp04-stop-worker',
            )
            assert stop_verdict['wire'] == 'transmitted', stop_verdict
            clock.advance(1)
            from iot.f04_main_node import PumpReceiverRefused
            non_pump_skipped = 0
            stop_processed = False
            for _ in range(4):
                try:
                    if dev_pump.process_one(timeout=8):
                        stop_processed = True
                        break
                except PumpReceiverRefused:
                    non_pump_skipped += 1
            assert non_pump_skipped == 2, non_pump_skipped
            assert stop_processed is True
            assert receiver.snapshot(main_node, now=clock())['state'] == 'stopped'

            rt_d = L.runtime_for(gw4, tr4, clock,
                                 receive_timeout_s=0.15, idle_sleep_s=0.01)
            c_d = rt_d.run(max_loops=60)
            assert c_d.receipts_acknowledged >= 1, c_d.as_dict()
            assert c_d.receipts_recorded >= 1, c_d.as_dict()

            stopped_op = pump.get(auth_pump['operation_id'], now=clock())
            assert stopped_op['status'] == 'awaiting_confirmation', stopped_op
            started_dt = datetime.fromisoformat(stopped_op['simulated_started_at'])
            stopped_dt = datetime.fromisoformat(stopped_op['updated_at'])
            dur_s = round((stopped_dt - started_dt).total_seconds(), 2)
            clock.advance(1)
            pump.transition(
                stopped_op['operation_id'],
                event_type='confirm',
                event_id='cp04-pump-confirm',
                expected_version=stopped_op['version'],
                farm=FARM, plot=PLOT, now=clock(),
                simulation=True, simulation_confirmed=True,
                evidence=_good_confirm_evidence(
                    clock(),
                    delivered_ml=float(reserved_ml),
                    flow_ml_per_min=round(float(reserved_ml) * 60.0 / dur_s, 2),
                    execution_duration_s=dur_s,
                ),
            )
            final_pump = pump.get(auth_pump['operation_id'], now=clock())
            assert final_pump['status'] == 'confirmed', final_pump
            acct_after = pump.accounting_for_resource(
                auth_pump['resource_key'], now=clock()
            )
            assert acct_after['delivered_today_ml'] > 0
            assert acct_after['reserved_today_ml'] == 0
            assert acct_after['uncertain_today_ml'] == 0

            # --- 4) Flow-fault uncertain_water + low-water budget refusal ---
            from iot.f03_prepare import prepare_pump_request
            from test_f04_pump_connected import _irrigation_block

            # Advance past wait_s (300s) and supply post-dose moisture > 20.0% VWC
            clock.advance(320)
            post_dose_inputs = dict(_irrigation_block(clock()))
            post_dose_inputs['moisture'] = {
                'value': 22.0,
                'unit': '%VWC',
                'method': 'capacitive_calibrated',
                'timestamp': _iso(clock() - timedelta(seconds=10)),
                'quality': 'ok',
            }
            auth_fault = prepare_pump_request(
                conn=ledger, request_id='cp04-flow-fault', pump=pump,
                farm=FARM, plot=PLOT, crop='tomato', stage='vegetative',
                environment='open_field', decision_inputs=post_dose_inputs,
                now_utc=_iso(clock()),
            )
            fault_id = auth_fault['operation_id']
            f_ack = pump.transition(
                fault_id, event_type='acknowledge', event_id='cp04-fault-ack',
                expected_version=1, farm=FARM, plot=PLOT, now=clock(),
                simulation=True, simulation_confirmed=True,
            )
            f_start = pump.transition(
                fault_id, event_type='start', event_id='cp04-fault-start',
                expected_version=f_ack['version'], farm=FARM, plot=PLOT,
                now=clock(), simulation=True, simulation_confirmed=True,
                evidence={'water_source': _fresh_tank(clock())},
            )
            clock.advance(84)
            f_stop = pump.transition(
                fault_id, event_type='stop', event_id='cp04-fault-stop',
                expected_version=f_start['version'], farm=FARM, plot=PLOT,
                now=clock(), simulation=True, simulation_confirmed=True,
                evidence={'water_source': _fresh_tank(clock())},
            )
            clock.advance(1)
            fault_state = pump.transition(
                fault_id, event_type='confirm', event_id='cp04-fault-confirm',
                expected_version=f_stop['version'], farm=FARM, plot=PLOT,
                now=clock(), simulation=True, simulation_confirmed=True,
                evidence=_good_confirm_evidence(
                    clock(),
                    delivered_ml=1.0,
                    flow_ml_per_min=round(60.0 / 84.0, 2),
                    execution_duration_s=84.0,
                ),
            )
            assert fault_state['status'] == 'failed', fault_state
            assert fault_state['uncertain_ml'] > 0, fault_state
            acct_fault = pump.accounting_for_resource(
                auth_pump['resource_key'], now=clock()
            )
            assert acct_fault['delivered_today_ml'] == acct_after['delivered_today_ml']
            assert acct_fault['uncertain_today_ml'] > 0

            # Tighten daily/cycle budget below one dose -> refused with water reason & 0 new reserve
            pump.set_policy(
                event_id='cp04-low-budget', farm=FARM, plot=PLOT,
                max_daily_ml=1, max_cycle_ml=1, max_run_s=150,
                nominal_flow_ml_per_min=105.0, reason='low-water control',
            )
            clock.advance(320)
            low_inputs = dict(_irrigation_block(clock()))
            low_inputs['moisture'] = {
                'value': 22.0,
                'unit': '%VWC',
                'method': 'capacitive_calibrated',
                'timestamp': _iso(clock() - timedelta(seconds=10)),
                'quality': 'ok',
            }
            with pytest.raises(Exception) as low_exc:
                prepare_pump_request(
                    conn=ledger, request_id='cp04-low-water', pump=pump,
                    farm=FARM, plot=PLOT, crop='tomato', stage='vegetative',
                    environment='open_field', decision_inputs=low_inputs,
                    now_utc=_iso(clock()),
                )
            assert any(
                w in str(low_exc.value).lower()
                for w in ('water', 'budget', 'limit', 'ml', 'dose')
            ), low_exc.value
            acct_low = pump.accounting_for_resource(
                auth_pump['resource_key'], now=clock()
            )
            assert acct_low['reserved_today_ml'] == 0
            assert acct_low['delivered_today_ml'] == acct_after['delivered_today_ml']
            assert acct_low['uncertain_today_ml'] == acct_fault['uncertain_today_ml']
    finally:
        for fn in (
            lambda: dev_pump.close(),
            lambda: protection.stop(),
            lambda: ledger.close(),
            lambda: harness.stop(),
        ):
            try:
                fn()
            except Exception:
                pass


# =========================================================================== #
# Campaign 3: Nonempty Store Stop, Reopen & Cross-Boundary Conservation
# =========================================================================== #
def test_D58_cp04_nonempty_store_stop_reopen_and_conservation(
    tmp_path, f04_plugin_path
):
    """Stop runtime/gateway/F02/F03/domain cleanly while NONEMPTY, reopen all
    stores in fresh owners, verify exact state/cursor/accounting conservation,
    verify idempotent replay refusal on already-settled receipts, and prove
    new post-reopen traffic advances sequences cleanly.
    """
    harness, run = _start_integrated_broker(tmp_path, f04_plugin_path)
    clock = _daytime_clock()
    root = L.provision(tmp_path, name='cp04-c3-f02', node=NODE)
    L.open_session(root, boot='b1', session='s1', node=NODE)
    ledger_dir = tmp_path / 'cp04-c3-ledger'
    ledger_dir.mkdir(mode=0o700)
    assign = L.f03_assignment(ledger_dir, environment=BROKER_ENV)
    domain_db = tmp_path / 'cp04-c3-domain.sqlite'

    verifier = L.verifier_for(
        run, clock, node=NODE, device_id='dev-1', credential_id='cred-1',
    )
    main = MainNodeSimulator(NODE, 'b1', 's1', binding_revision=1)

    # --- Phase 1: Populate F02 + F03 + Pump + Window A, then cleanly stop ---
    ledger1 = f03_schema.admit_owned(assign)
    record_f03_authority(ledger1, device_id='dev-1')
    store1 = GreenhouseStore(domain_db)
    pump1 = PumpSimulation(store1)
    vent1 = VentSimulation(store1)
    _init_lanes(vent1, before=clock())

    auth_p = _prepare(ledger1, pump1, 'cp04-r1-pump', now=_iso(clock()))
    domains1 = domains_for(
        pump_domain(service=pump1, farm=FARM, plot=PLOT, water_source=_fresh_tank),
        window_domain(service=vent1, farm=FARM, plot=PLOT, window='a',
                      inputs=lambda when: _vent_inputs('a', now=when)),
    )
    ex1 = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    settled_ack_frame = None
    try:
        with ex1:
            tr1, gw1 = _open_gw_transport(
                run, clock, verifier, executor=ex1, ledger=ledger1,
                client_id='cp04-c3-gw1', domains=domains1,
            )
            dev_tel = L.client_connect(run, device_cert=run.device_certs['d1'],
                                       device_key=run.device_keys['d1'],
                                       client_id='cp04-c3-tel')
            try:
                clock.advance(1)
                dev_tel.publish(
                    f'agrisense/up/{NODE}',
                    payload=main.telemetry(
                        replace(NOMINAL, observed_at=clock.now_utc),
                        sent_at=clock.now_utc,
                    ),
                    qos=1,
                )
                clock.advance(1)
                dev_tel.publish(
                    f'agrisense/up/{NODE}',
                    payload=main.heartbeat(sent_at=clock.now_utc),
                    qos=1,
                )
                win_a = _issue_window(ledger1, vent1, clock, window='a',
                                      request_id='cp04-r1-wina', desired_state='open')
                sha_a = f03_connected.issued_wire_digest(ledger1, win_a.command_id)
                settled_ack_frame = _window_frame(
                    command=win_a, sha=sha_a, kind='ack', sequence=0,
                    event_id='cp04-r1-ack-a', body=_window_ack_body(),
                    window='a', sent_at=clock.now_utc,
                )
                rt1 = L.runtime_for(gw1, tr1, clock,
                                    receive_timeout_s=0.15, idle_sleep_s=0.01)
                c1 = rt1.run(max_loops=40)
                assert c1.ingress_newly_admitted == 2, c1.as_dict()
                assert c1.outbox_dispatched == 1, (
                    c1.as_dict(), [o.detail for o in rt1.observations]
                )

                tr1b, gw1b = _open_gw_transport(
                    run, clock, verifier, executor=ex1, ledger=ledger1,
                    client_id='cp04-c3-gw1b', domains=domains1,
                )
                obs_t = clock.now_utc
                dev_tel.publish(f'agrisense/up/{NODE}', payload=settled_ack_frame, qos=1)
                dev_tel.publish(
                    f'agrisense/up/{NODE}',
                    payload=_window_frame(
                        command=win_a, sha=sha_a, kind='result', sequence=1,
                        event_id='cp04-r1-res-a',
                        body=_window_result_body(
                            command_id=win_a.command_id, sha=sha_a,
                            window='a', observed_at=obs_t, reported_state='open',
                        ),
                        window='a', sent_at=obs_t,
                    ), qos=1,
                )
                time.sleep(0.35)
                rt2 = L.runtime_for(gw1b, tr1b, clock,
                                    receive_timeout_s=0.15, idle_sleep_s=0.01)
                c2 = rt2.run(max_loops=40)
                assert c2.receipts_acknowledged == 1, c2.as_dict()
                assert c2.receipts_recorded == 1, c2.as_dict()
            finally:
                dev_tel.disconnect()

            pre_ledger = {
                'commands': ledger1.execute('SELECT count(*) FROM f03_command_ledger').fetchone()[0],
                'inbox': ledger1.execute('SELECT count(*) FROM f03_operation_inbox').fetchone()[0],
                'outbox': ledger1.execute('SELECT count(*) FROM f03_command_outbox').fetchone()[0],
            }
            pre_win_a = vent1.project_state(FARM, PLOT, window='a', now=clock())
            pre_pump_acct = pump1.accounting_for_resource(
                auth_p['resource_key'], now=clock()
            )
    finally:
        ledger1.close()

    pre_f02 = L.durable_counts(root)

    assert pre_f02['iot_event'] == 2
    assert pre_ledger['commands'] >= 1 and pre_ledger['inbox'] >= 2
    assert pre_win_a['reported_state'] == 'open'

    # --- Phase 2: Reopen ALL stores on fresh owners and prove conservation ---
    ledger2 = f03_schema.admit_owned(assign)
    store2 = GreenhouseStore(domain_db)
    pump2 = PumpSimulation(store2)
    vent2 = VentSimulation(store2)
    domains2 = domains_for(
        pump_domain(service=pump2, farm=FARM, plot=PLOT, water_source=_fresh_tank),
        window_domain(service=vent2, farm=FARM, plot=PLOT, window='a',
                      inputs=lambda when: _vent_inputs('a', now=when)),
    )
    ex2 = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    dev2 = L.client_connect(run, device_cert=run.device_certs['d1'],
                            device_key=run.device_keys['d1'],
                            client_id='cp04-c3-dev2')
    assert L.durable_counts(root) == pre_f02
    try:
        with ex2:
            tr2, gw2 = _open_gw_transport(
                run, clock, verifier, executor=ex2, ledger=ledger2,
                client_id='cp04-c3-gw2', domains=domains2,
            )

            assert ledger2.execute('SELECT count(*) FROM f03_command_ledger').fetchone()[0] == pre_ledger['commands']
            assert ledger2.execute('SELECT count(*) FROM f03_operation_inbox').fetchone()[0] == pre_ledger['inbox']
            assert ledger2.execute('SELECT count(*) FROM f03_command_outbox').fetchone()[0] == pre_ledger['outbox']
            post_win_a = vent2.project_state(FARM, PLOT, window='a', now=clock())
            assert post_win_a['state_version'] == pre_win_a['state_version']
            assert post_win_a['reported_state'] == 'open'
            post_pump_acct = pump2.accounting_for_resource(
                auth_p['resource_key'], now=clock()
            )
            assert post_pump_acct['reserved_today_ml'] == pre_pump_acct['reserved_today_ml']
            assert post_pump_acct['delivered_today_ml'] == pre_pump_acct['delivered_today_ml']

            # Replay settled ACK after reopen -> idempotent duplicate, zero new durable rows
            dev2.publish(f'agrisense/up/{NODE}', payload=settled_ack_frame, qos=1)
            clock.advance(1)
            dev2.publish(
                f'agrisense/up/{NODE}',
                payload=main.telemetry(
                    replace(NOMINAL, observed_at=clock.now_utc),
                    sent_at=clock.now_utc,
                ),
                qos=1,
            )
            time.sleep(0.35)
            rt_reopen = L.runtime_for(gw2, tr2, clock,
                                      receive_timeout_s=0.15, idle_sleep_s=0.01)
            c_reopen = rt_reopen.run(max_loops=50)
            assert c_reopen.receipts_newly_durable == 0, c_reopen.as_dict()
            assert c_reopen.ingress_newly_admitted == 1, c_reopen.as_dict()
            assert ledger2.execute('SELECT count(*) FROM f03_operation_inbox').fetchone()[0] == pre_ledger['inbox']
    finally:
        for fn in (
            lambda: dev2.disconnect(),
            lambda: ledger2.close(),
            lambda: harness.stop(),
        ):
            try:
                fn()
            except Exception:
                pass
    assert L.durable_counts(root)['iot_event'] == pre_f02['iot_event'] + 1
