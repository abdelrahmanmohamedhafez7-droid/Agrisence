"""D59 finite CP04 integration gap-closure controls (Section 10/11/12).

Covers ONLY the missing combined predicates identified by General Central review
of D58 while reusing accepted D52-D58 helpers and zero production mutations:
1. Autonomous threaded device telemetry/heartbeat emission while ContinuousRuntime
   consumes concurrently, plus distinct broker ACL denial vs gateway
   principal-correspondence refusal.
2. Daytime-only (12:00 UTC) simulated Window A/B isolation & crossed-identity
   interlock qualification (24-29 C day target band: 26.5 C hold vs 30.5 C open).
3. Nonempty pending (Window B) + confirmed (Window A) + F02 + Pump stop/reopen
   conservation, actual settled RESULT frame replay post-reopen, and pending
   Window B settlement post-reopen, with strict non-suppressing cleanup.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
import threading
import time

import f04_lifecycle_support as L
from f04_broker_support import BrokerClock, journal_for
from f04_test_support import NODE, record_f03_authority
from iot import f03_connected, f03_schema
from iot.f02_b23_executor import SimulationExecutor
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Binding, Registry, SyntheticAdministrator
from iot.f02_sessions import Sessions, SyntheticPrincipal
from iot.f03_contracts import OperationIdentity
from iot.f04_broker_verifier import BrokerVerifier, EnrollmentMapping
from iot.f04_camera_node import CameraNodeSimulator
from iot.f04_domain_reconciliation import domains_for, pump_domain, window_domain
from iot.f04_main_node import MainNodeSimulator, NOMINAL
from iot.f04_principal import BROKER_ENVIRONMENT as BROKER_ENV
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation
from services.vent_simulation import VentSimulation

from test_f04_d58_cp04_integrated_campaign import (
    FARM,
    PLOT,
    _open_gw_transport,
    _start_integrated_broker,
)
from test_f04_domain_reconciliation import _init_lanes, _vent_inputs
from test_f04_pump_connected import _fresh_tank
from test_f04_pump_lifecycle import _iso, _prepare
from test_f04_window_connected import (
    _issue_window,
    _window_ack_body,
    _window_frame,
    _window_result_body,
)

FIXED_DAYTIME_START = datetime(2026, 12, 11, 12, 0, 0, 123456, tzinfo=timezone.utc)


def test_D59_autonomous_concurrent_emission_and_acl_vs_identity_refusal(
    tmp_path, f04_plugin_path
):
    """Autonomous device emitter thread publishes repeated telemetry & heartbeats
    concurrently while ContinuousRuntime consumes them on real Mosquitto mTLS,
    and proves both broker ACL denial (up/n by device-two) and gateway
    principal-correspondence refusal (NODE payload on up/n2 by device-two).
    """
    harness, run = _start_integrated_broker(tmp_path, f04_plugin_path)
    clock = BrokerClock(start=FIXED_DAYTIME_START)
    clock_lock = threading.Lock()
    journal = journal_for(run)

    root = L.provision(tmp_path, name='d59-c1-f02', node=NODE)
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

    ledger = L.admitted_ledger(tmp_path, name='d59-c1-ledger')
    record_f03_authority(ledger, device_id='dev-1')

    main = MainNodeSimulator(NODE, 'b1', 's1', binding_revision=1)
    cam = CameraNodeSimulator('n2', 'cb1', 'cs1', environment=BROKER_ENV,
                              binding_revision=1)

    dev1 = L.client_connect(run, device_cert=run.device_certs['d1'],
                            device_key=run.device_keys['d1'],
                            client_id='cp04-d59-d1')
    dev2 = L.client_connect(run, device_cert=run.device_certs['d2'],
                            device_key=run.device_keys['d2'],
                            client_id='cp04-d59-acl-probe')
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)

    emit_errors: list[BaseException] = []
    emit_done = threading.Event()
    emitter: threading.Thread | None = None
    try:
        with executor:
            tr, gw = _open_gw_transport(
                run, clock, verifier, executor=executor, ledger=ledger,
                client_id='cp04-d59-gw',
            )
            assert gw.counts['preflight_enforced'] is True

            def _emit_loop() -> None:
                try:
                    for idx in range(3):
                        time.sleep(0.08)
                        with clock_lock:
                            clock.advance(1)
                            ts = clock.now_utc
                        dev1.publish(
                            f'agrisense/up/{NODE}',
                            payload=main.telemetry(
                                replace(NOMINAL, observed_at=ts), sent_at=ts,
                            ),
                            qos=1,
                        )
                        if idx == 1:
                            with clock_lock:
                                clock.advance(1)
                                hb_ts = clock.now_utc
                            dev1.publish(
                                f'agrisense/up/{NODE}',
                                payload=main.heartbeat(status='online', sent_at=hb_ts),
                                qos=1,
                            )
                            dev2.publish(
                                'agrisense/up/n2',
                                payload=cam.heartbeat(status='online', sent_at=hb_ts),
                                qos=1,
                            )
                    # Layer 1: Broker ACL denial — device-two attempts agrisense/up/n
                    with clock_lock:
                        clock.advance(1)
                        acl_ts = clock.now_utc
                    dev2.publish(
                        f'agrisense/up/{NODE}',
                        payload=main.telemetry(
                            replace(NOMINAL, observed_at=acl_ts), sent_at=acl_ts,
                        ),
                        qos=1,
                    )
                    # Layer 2: Gateway principal-correspondence refusal — device-two
                    # speaks on allowed topic agrisense/up/n2 with foreign NODE payload
                    spoof_payload = main.telemetry(
                        replace(NOMINAL, observed_at=acl_ts), sent_at=acl_ts,
                    )
                    dev2.publish('agrisense/up/n2', payload=spoof_payload, qos=1)
                except BaseException as exc:
                    emit_errors.append(exc)
                finally:
                    emit_done.set()

            emitter = threading.Thread(target=_emit_loop, name='d59-autonomous-emitter')
            emitter.start()

            rt = L.runtime_for(gw, tr, clock, receive_timeout_s=0.15, idle_sleep_s=0.01)
            cycle = rt.run(max_loops=40)

            emitter.join(timeout=10.0)
            assert not emitter.is_alive()
            assert not emit_errors, emit_errors
            assert cycle.ingress_newly_admitted == 5, (
                cycle.as_dict(), [o.detail for o in rt.observations]
            )
            assert cycle.ingress_refused == 1, (
                cycle.as_dict(), [o.detail for o in rt.observations]
            )

            time.sleep(0.25)
            journal.refresh()
            assert any(
                client == 'cp04-d59-acl-probe' and topic == f'agrisense/up/{NODE}'
                for client, topic, _seq in journal.denied
            ), journal.denied
    finally:
        if emitter is not None and emitter.is_alive():
            emitter.join(timeout=5.0)
            assert not emitter.is_alive()
        dev1.disconnect()
        dev1.loop_stop()
        dev2.disconnect()
        dev2.loop_stop()
        ledger.close()
        harness.stop()

    counts = L.durable_counts(root)
    assert counts['iot_event'] == 5, counts
    assert counts['iot_observation'] == 45, counts


def test_D59_daytime_window_ab_isolation_and_interlock_qualification(
    tmp_path, f04_plugin_path
):
    """Requalifies daytime simulated Window A/B lifecycle & isolation strictly
    on the authorized fixed daytime scenario clock (2026-12-11T12:00:00Z,
    24-29 C day band: 26.5 C hold vs 30.5 C recommend_open) with Gateway
    enforce_preflight=True, crossed-identity refusal, and strict cleanup.
    """
    harness, run = _start_integrated_broker(tmp_path, f04_plugin_path)
    clock = BrokerClock(start=FIXED_DAYTIME_START)
    root = L.provision(tmp_path, name='d59-daywin-f02', node=NODE)
    L.open_session(root, boot='b1', session='s1', node=NODE)
    ledger = L.admitted_ledger(tmp_path, name='d59-daywin-ledger')
    record_f03_authority(ledger, device_id='dev-1')

    store = GreenhouseStore(tmp_path / 'd59-daywin-domain.sqlite')
    vent = VentSimulation(store)
    _init_lanes(vent, before=clock())

    def _day_open_inputs(window, *, now):
        from rules.common import Reading
        base = _vent_inputs(window, air_t=30.5, now=now)
        base['outside_t'] = Reading(18.0, '°C', timestamp=now - timedelta(seconds=5),
                                    quality='ok', source='synthetic_fixture')
        return base

    # Prove 26.5 C holds on the daytime 24-29 C band whereas 30.5 C recommends open
    from rules.common import Reading
    from services.vent_controller import evaluate_vent_decision
    day_now = clock()
    hold_eval = evaluate_vent_decision(
        crop='tomato', stage='vegetative', local_dt=day_now,
        air_t=Reading(26.5, '°C', timestamp=day_now - timedelta(seconds=5),
                      quality='ok', source='synthetic_fixture'),
        air_rh=Reading(60.0, '%RH', timestamp=day_now - timedelta(seconds=5),
                       quality='ok', source='synthetic_fixture'),
        outside_t=Reading(18.0, '°C', timestamp=day_now - timedelta(seconds=5),
                          quality='ok', source='synthetic_fixture'),
        outside_rh=Reading(55.0, '%RH', timestamp=day_now - timedelta(seconds=5),
                           quality='ok', source='synthetic_fixture'),
        weather_safety={'provenance': 'synthetic_fixture', 'hazard_state': 'clear',
                        'quality': 'ok',
                        'timestamp': (day_now - timedelta(seconds=5)).isoformat(),
                        'scope': {'farm': FARM, 'plot': PLOT},
                        'wind_speed_m_s': 2.0, 'rain_mm': 0.0},
        reported_state=vent.project_state(FARM, PLOT, window='a', now=day_now),
        reference_now=day_now, farm=FARM, plot=PLOT, window='a',
    )
    assert hold_eval['status'] == 'hold', hold_eval

    verifier = L.verifier_for(
        run, clock, node=NODE, device_id='dev-1', credential_id='cred-1',
    )
    domains = domains_for(
        window_domain(service=vent, farm=FARM, plot=PLOT, window='a',
                      inputs=lambda when: _day_open_inputs('a', now=when)),
        window_domain(service=vent, farm=FARM, plot=PLOT, window='b',
                      inputs=lambda when: _day_open_inputs('b', now=when)),
    )
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    dev_win = L.client_connect(run, device_cert=run.device_certs['d1'],
                               device_key=run.device_keys['d1'],
                               client_id='cp04-d59-daywin-dev')
    try:
        with executor:
            tr1, gw1 = _open_gw_transport(
                run, clock, verifier, executor=executor, ledger=ledger,
                client_id='cp04-d59-daywin-gw1', domains=domains,
            )
            win_a = _issue_window(ledger, vent, clock, window='a',
                                  request_id='d59-daywin-a', desired_state='open')
            win_b = _issue_window(ledger, vent, clock, window='b',
                                  request_id='d59-daywin-b', desired_state='open')
            sha_a = f03_connected.issued_wire_digest(ledger, win_a.command_id)
            sha_b = f03_connected.issued_wire_digest(ledger, win_b.command_id)

            rt1 = L.runtime_for(gw1, tr1, clock, receive_timeout_s=0.15, idle_sleep_s=0.01)
            c1 = rt1.run(max_loops=40)
            assert c1.outbox_dispatched == 2, c1.as_dict()

            # Crossed identity on B (window='a' inside win_b result body) refused;
            # clean ACK + RESULT on A confirms A while B stays closed.
            tr2, gw2 = _open_gw_transport(
                run, clock, verifier, executor=executor, ledger=ledger,
                client_id='cp04-d59-daywin-gw2', domains=domains,
            )
            clock.advance(2)
            obs_a = clock.now_utc
            bad_b_body = _window_result_body(
                command_id=win_b.command_id, sha=sha_b,
                window='a', observed_at=obs_a, reported_state='open',
            )
            dev_win.publish(
                f'agrisense/up/{NODE}',
                payload=_window_frame(
                    command=win_b, sha=sha_b, kind='result', sequence=10,
                    event_id='d59-daywin-bad-b', body=bad_b_body,
                    window='b', sent_at=obs_a,
                ),
                qos=1,
            )
            dev_win.publish(
                f'agrisense/up/{NODE}',
                payload=_window_frame(
                    command=win_a, sha=sha_a, kind='ack', sequence=11,
                    event_id='d59-daywin-ack-a', body=_window_ack_body(),
                    window='a', sent_at=obs_a,
                ),
                qos=1,
            )
            dev_win.publish(
                f'agrisense/up/{NODE}',
                payload=_window_frame(
                    command=win_a, sha=sha_a, kind='result', sequence=12,
                    event_id='d59-daywin-res-a',
                    body=_window_result_body(
                        command_id=win_a.command_id, sha=sha_a,
                        window='a', observed_at=obs_a, reported_state='open',
                    ),
                    window='a', sent_at=obs_a,
                ),
                qos=1,
            )
            time.sleep(0.35)
            rt2 = L.runtime_for(gw2, tr2, clock, receive_timeout_s=0.15, idle_sleep_s=0.01)
            c2 = rt2.run(max_loops=50)
            assert c2.receipts_refused >= 1, c2.as_dict()
            assert c2.receipts_acknowledged == 1 and c2.receipts_recorded == 1, c2.as_dict()
            assert vent.project_state(FARM, PLOT, window='a', now=clock())['reported_state'] == 'open'
            assert vent.project_state(FARM, PLOT, window='b', now=clock())['reported_state'] == 'closed'

            # Clean ACK + RESULT on Window B settles B independently
            tr3, gw3 = _open_gw_transport(
                run, clock, verifier, executor=executor, ledger=ledger,
                client_id='cp04-d59-daywin-gw3', domains=domains,
            )
            clock.advance(2)
            obs_b = clock.now_utc
            dev_win.publish(
                f'agrisense/up/{NODE}',
                payload=_window_frame(
                    command=win_b, sha=sha_b, kind='ack', sequence=13,
                    event_id='d59-daywin-ack-b', body=_window_ack_body(),
                    window='b', sent_at=obs_b,
                ),
                qos=1,
            )
            dev_win.publish(
                f'agrisense/up/{NODE}',
                payload=_window_frame(
                    command=win_b, sha=sha_b, kind='result', sequence=14,
                    event_id='d59-daywin-res-b',
                    body=_window_result_body(
                        command_id=win_b.command_id, sha=sha_b,
                        window='b', observed_at=obs_b, reported_state='open',
                    ),
                    window='b', sent_at=obs_b,
                ),
                qos=1,
            )
            time.sleep(0.35)
            rt3 = L.runtime_for(gw3, tr3, clock, receive_timeout_s=0.15, idle_sleep_s=0.01)
            c3 = rt3.run(max_loops=50)
            assert c3.receipts_acknowledged == 1 and c3.receipts_recorded == 1, c3.as_dict()
            assert vent.project_state(FARM, PLOT, window='b', now=clock())['reported_state'] == 'open'
    finally:
        dev_win.disconnect()
        dev_win.loop_stop()
        ledger.close()
        harness.stop()


def test_D59_nonempty_pending_confirmed_reopen_result_replay_and_window_b_advance(
    tmp_path, f04_plugin_path
):
    """Stop cleanly with NONEMPTY confirmed (Window A) + pending (Window B) +
    reserved pump + F02 telemetry/heartbeat; reopen all stores in fresh owners;
    verify exact state conservation; replay the actual settled RESULT frame for
    Window A (refused idempotently); complete pending Window B post-reopen +
    advance F02 telemetry; verify strict non-suppressing cleanup.
    """
    harness, run = _start_integrated_broker(tmp_path, f04_plugin_path)
    clock = BrokerClock(start=FIXED_DAYTIME_START)
    root = L.provision(tmp_path, name='d59-c3-f02', node=NODE)
    L.open_session(root, boot='b1', session='s1', node=NODE)
    ledger_dir = tmp_path / 'd59-c3-ledger'
    ledger_dir.mkdir(mode=0o700)
    assign = L.f03_assignment(ledger_dir, environment=BROKER_ENV)
    domain_db = tmp_path / 'd59-c3-domain.sqlite'

    verifier = L.verifier_for(
        run, clock, node=NODE, device_id='dev-1', credential_id='cred-1',
    )
    main = MainNodeSimulator(NODE, 'b1', 's1', binding_revision=1)

    ledger1 = f03_schema.admit_owned(assign)
    record_f03_authority(ledger1, device_id='dev-1')
    store1 = GreenhouseStore(domain_db)
    pump1 = PumpSimulation(store1)
    vent1 = VentSimulation(store1)
    _init_lanes(vent1, before=clock())

    auth_p = _prepare(ledger1, pump1, 'd59-r1-pump', now=_iso(clock()))
    domains1 = domains_for(
        pump_domain(service=pump1, farm=FARM, plot=PLOT, water_source=_fresh_tank),
        window_domain(service=vent1, farm=FARM, plot=PLOT, window='a',
                      inputs=lambda when: _vent_inputs('a', now=when)),
        window_domain(service=vent1, farm=FARM, plot=PLOT, window='b',
                      inputs=lambda when: _vent_inputs('b', now=when)),
    )
    ex1 = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    settled_result_frame = None
    dev1 = L.client_connect(run, device_cert=run.device_certs['d1'],
                            device_key=run.device_keys['d1'],
                            client_id='cp04-d59-c3-dev1')
    try:
        with ex1:
            tr1, gw1 = _open_gw_transport(
                run, clock, verifier, executor=ex1, ledger=ledger1,
                client_id='cp04-d59-c3-gw1', domains=domains1,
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
            clock.advance(1)
            dev1.publish(
                f'agrisense/up/{NODE}',
                payload=main.heartbeat(sent_at=clock.now_utc),
                qos=1,
            )
            win_a = _issue_window(ledger1, vent1, clock, window='a',
                                  request_id='d59-r1-wina', desired_state='open')
            sha_a = f03_connected.issued_wire_digest(ledger1, win_a.command_id)
            win_b = _issue_window(ledger1, vent1, clock, window='b',
                                  request_id='d59-r1-winb', desired_state='open')
            sha_b = f03_connected.issued_wire_digest(ledger1, win_b.command_id)

            rt1 = L.runtime_for(gw1, tr1, clock, receive_timeout_s=0.15, idle_sleep_s=0.01)
            c1 = rt1.run(max_loops=40)
            assert c1.ingress_newly_admitted == 2, c1.as_dict()
            assert c1.outbox_dispatched == 2, c1.as_dict()

            # Settle Window A completely (ACK + RESULT); leave Window B PENDING across reopen
            tr1b, gw1b = _open_gw_transport(
                run, clock, verifier, executor=ex1, ledger=ledger1,
                client_id='cp04-d59-c3-gw1b', domains=domains1,
            )
            obs_a = clock.now_utc
            dev1.publish(
                f'agrisense/up/{NODE}',
                payload=_window_frame(
                    command=win_a, sha=sha_a, kind='ack', sequence=10,
                    event_id='d59-r1-ack-a', body=_window_ack_body(),
                    window='a', sent_at=obs_a,
                ),
                qos=1,
            )
            settled_result_frame = _window_frame(
                command=win_a, sha=sha_a, kind='result', sequence=11,
                event_id='d59-r1-res-a',
                body=_window_result_body(
                    command_id=win_a.command_id, sha=sha_a,
                    window='a', observed_at=obs_a, reported_state='open',
                ),
                window='a', sent_at=obs_a,
            )
            dev1.publish(f'agrisense/up/{NODE}', payload=settled_result_frame, qos=1)
            time.sleep(0.35)
            rt2 = L.runtime_for(gw1b, tr1b, clock, receive_timeout_s=0.15, idle_sleep_s=0.01)
            c2 = rt2.run(max_loops=40)
            assert c2.receipts_acknowledged == 1 and c2.receipts_recorded == 1, c2.as_dict()

            pre_ledger = {
                'commands': ledger1.execute('SELECT count(*) FROM f03_command_ledger').fetchone()[0],
                'inbox': ledger1.execute('SELECT count(*) FROM f03_operation_inbox').fetchone()[0],
                'outbox': ledger1.execute('SELECT count(*) FROM f03_command_outbox').fetchone()[0],
            }
            pre_win_a = vent1.project_state(FARM, PLOT, window='a', now=clock())
            pre_win_b = vent1.project_state(FARM, PLOT, window='b', now=clock())
            pre_pump_acct = pump1.accounting_for_resource(auth_p['resource_key'], now=clock())
    finally:
        dev1.disconnect()
        dev1.loop_stop()
        ledger1.close()

    pre_f02 = L.durable_counts(root)
    assert pre_f02['iot_event'] == 2
    assert pre_win_a['reported_state'] == 'open'
    assert pre_win_b['reported_state'] == 'closed'

    # --- Phase 2: Reopen ALL stores on fresh owners ---
    ledger2 = f03_schema.admit_owned(assign)
    store2 = GreenhouseStore(domain_db)
    pump2 = PumpSimulation(store2)
    vent2 = VentSimulation(store2)
    domains2 = domains_for(
        pump_domain(service=pump2, farm=FARM, plot=PLOT, water_source=_fresh_tank),
        window_domain(service=vent2, farm=FARM, plot=PLOT, window='a',
                      inputs=lambda when: _vent_inputs('a', now=when)),
        window_domain(service=vent2, farm=FARM, plot=PLOT, window='b',
                      inputs=lambda when: _vent_inputs('b', now=when)),
    )
    ex2 = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    dev2 = L.client_connect(run, device_cert=run.device_certs['d1'],
                            device_key=run.device_keys['d1'],
                            client_id='cp04-d59-c3-dev2')
    try:
        assert L.durable_counts(root) == pre_f02
        with ex2:
            tr2, gw2 = _open_gw_transport(
                run, clock, verifier, executor=ex2, ledger=ledger2,
                client_id='cp04-d59-c3-gw2', domains=domains2,
            )
            assert ledger2.execute('SELECT count(*) FROM f03_command_ledger').fetchone()[0] == pre_ledger['commands']
            assert ledger2.execute('SELECT count(*) FROM f03_operation_inbox').fetchone()[0] == pre_ledger['inbox']
            assert ledger2.execute('SELECT count(*) FROM f03_command_outbox').fetchone()[0] == pre_ledger['outbox']
            assert vent2.project_state(FARM, PLOT, window='a', now=clock())['state_version'] == pre_win_a['state_version']
            assert vent2.project_state(FARM, PLOT, window='a', now=clock())['reported_state'] == 'open'
            assert vent2.project_state(FARM, PLOT, window='b', now=clock())['reported_state'] == 'closed'
            post_pump_acct = pump2.accounting_for_resource(auth_p['resource_key'], now=clock())
            assert post_pump_acct['reserved_today_ml'] == pre_pump_acct['reserved_today_ml']

            # 1) Replay ACTUAL settled Window A RESULT frame -> idempotent duplicate, 0 new rows
            dev2.publish(f'agrisense/up/{NODE}', payload=settled_result_frame, qos=1)
            time.sleep(0.25)
            rt_replay = L.runtime_for(gw2, tr2, clock, receive_timeout_s=0.15, idle_sleep_s=0.01)
            c_replay = rt_replay.run(max_loops=25)
            assert c_replay.receipts_newly_durable == 0, c_replay.as_dict()
            assert vent2.project_state(FARM, PLOT, window='a', now=clock())['state_version'] == pre_win_a['state_version']

            # 2) Complete pending Window B (ACK + RESULT) + new telemetry post-reopen
            tr2b, gw2b = _open_gw_transport(
                run, clock, verifier, executor=ex2, ledger=ledger2,
                client_id='cp04-d59-c3-gw2b', domains=domains2,
            )
            clock.advance(1)
            dev2.publish(
                f'agrisense/up/{NODE}',
                payload=main.telemetry(
                    replace(NOMINAL, observed_at=clock.now_utc),
                    sent_at=clock.now_utc,
                ),
                qos=1,
            )
            clock.advance(2)
            obs_b = clock.now_utc
            dev2.publish(
                f'agrisense/up/{NODE}',
                payload=_window_frame(
                    command=win_b, sha=sha_b, kind='ack', sequence=12,
                    event_id='d59-r2-ack-b', body=_window_ack_body(),
                    window='b', sent_at=obs_b,
                ),
                qos=1,
            )
            dev2.publish(
                f'agrisense/up/{NODE}',
                payload=_window_frame(
                    command=win_b, sha=sha_b, kind='result', sequence=13,
                    event_id='d59-r2-res-b',
                    body=_window_result_body(
                        command_id=win_b.command_id, sha=sha_b,
                        window='b', observed_at=obs_b, reported_state='open',
                    ),
                    window='b', sent_at=obs_b,
                ),
                qos=1,
            )
            time.sleep(0.35)
            rt_b = L.runtime_for(gw2b, tr2b, clock, receive_timeout_s=0.15, idle_sleep_s=0.01)
            c_b = rt_b.run(max_loops=50)
            assert c_b.receipts_acknowledged == 1 and c_b.receipts_recorded == 1, (
                c_b.as_dict(), [o.detail for o in rt_b.observations]
            )
            assert c_b.ingress_newly_admitted == 1, c_b.as_dict()
            from iot.f03_domain import DomainLinkStore as _DLS
            _link_b = _DLS(ledger2).get(win_b.command_id)
            _op_b = vent2.project_operation(_link_b.operation_id, farm=FARM, plot=PLOT, window='b', now=clock())
            assert vent2.project_state(FARM, PLOT, window='b', now=clock())['reported_state'] == 'open', (
                _op_b,
                vent2.project_state(FARM, PLOT, window='b', now=clock()),
                [o.detail for o in rt_b.observations],
            )
    finally:
        dev2.disconnect()
        dev2.loop_stop()
        ledger2.close()
        harness.stop()

    assert L.durable_counts(root)['iot_event'] == pre_f02['iot_event'] + 1
    assert L.durable_counts(root)['iot_observation'] == pre_f02['iot_observation'] + 15
