"""D58-B bounded controls for Camera Stub admission boundary and Day/Night Vent scope.

Authorizations:
- ``F04_D58_CAMERA_STUB_SCOPE_01``: verify original F04 camera stub boundary and
  prove that unsupported connected ``capture_status`` admission over the real
  authenticated broker path is cleanly refused (``unsupported_delivery_kind``)
  without creating durable capture, upload, or inference rows.
- ``F04_D58_VENTILATION_EVIDENCE_SCOPE_01``: narrow coverage control for actual
  day/night target selection and demand evaluation using the existing shipped
  scientific profiles, without altering production rules, thresholds, dwell, or
  interlocks.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import f04_lifecycle_support as L
from f04_test_support import record_f03_authority
from iot.f02_b23_executor import SimulationExecutor
from iot.f04_broker_verifier import BrokerVerifier, EnrollmentMapping
from iot.f04_camera_node import CAPTURE_ADMISSION_BLOCKER, CameraNodeSimulator
from iot.f04_principal import BROKER_ENVIRONMENT as BROKER_ENV
from iot.f04_transport import INBOUND_DELIVERY_KINDS
from rules.common import Reading
from services.persistence import GreenhouseStore
from services.vent_controller import evaluate_vent_decision
from services.vent_simulation import VentSimulation

BACKEND_ROOT = Path(__file__).resolve().parent.parent


def test_D58_camera_connected_capture_status_is_refused_without_admission(
    trusted_broker_world, tmp_path
):
    """Real authenticated broker publishes ``capture_status`` from the camera stub;
    transport classifies it honestly and ContinuousRuntime refuses it at the boundary
    because ``capture_status`` has no durable connected admission owner (G03).
    """
    assert 'capture_status' not in INBOUND_DELIVERY_KINDS
    assert CAPTURE_ADMISSION_BLOCKER['disposition'] == 'BLOCKED_RECORDED_NOT_BYPASSED'

    camera_node = 'n2'
    root = L.provision(tmp_path, name='d58-cam-refusal', node=camera_node,
                       channels=())
    L.open_session(root, boot='cam-b1', session='cam-s1', node=camera_node)

    run = trusted_broker_world['run']
    clock = L.clock()
    verifier = BrokerVerifier(enrollments=[
        EnrollmentMapping(
            tls_subject='device-two', principal_ref='principal',
            credential_version=1, environment=BROKER_ENV,
            node_id=camera_node, device_id='d-cam',
        ),
    ], clock=clock)

    cam = CameraNodeSimulator(
        node_id=camera_node, environment=BROKER_ENV,
        boot_id='cam-b1', session_id='cam-s1',
    )
    status_frame = cam.capture_status(capture_id='d58-cap-01', status='captured')

    transport = L.transport(run, clock, verifier, client_id='d58-cam-gw')
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = None
    try:
        with executor:
            gateway = L.integrated_gateway(
                executor=executor, environment=BROKER_ENV,
                transport=transport, clock=clock,
                ledger_conn=L.admitted_ledger(tmp_path, name='d58-cam-ledger'),
                backend_root=BACKEND_ROOT, enforce_preflight=True,
            )
            record_f03_authority(gateway._ledger_conn, device_id='d-cam')
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            import iot.f04_broker_verifier as BV
            BV.install(verifier)
            runtime = L.runtime_for(
                gateway, transport, clock,
                receive_timeout_s=0.2, idle_sleep_s=0.01,
            )
            device = L.client_connect(
                run,
                device_cert=run.device_certs['d2'],
                device_key=run.device_keys['d2'],
                client_id='d58-cam-dev',
            )
            counters = L.publish_and_pump(
                run, device, transport, runtime,
                topic=f'agrisense/up/{camera_node}',
                payload=status_frame,
            )
            assert counters.ingress_refused == 1, counters.as_dict()
            assert counters.ingress_admitted == 0, counters.as_dict()
            assert counters.ingress_processed == 0, counters.as_dict()
            refusals = [
                o.detail for o in runtime.observations
                if (o.detail.get('admitted') is False
                    and o.detail.get('stage') == 'transport'
                    and 'capture_status' in (o.detail.get('detail') or ''))
            ]
            assert refusals, runtime.observations
            assert refusals[0]['reason'] == 'malformed_message_contained'
    finally:
        if device is not None:
            device.disconnect()
        try:
            transport.close()
        except Exception:
            pass

    counts = L.durable_counts(root)
    assert counts['iot_event'] == 0, counts
    assert counts['iot_observation'] == 0, counts
    assert counts['iot_ingest_attempt'] == 0, counts


def test_D58_vent_day_night_target_selection_and_demand_evaluation(tmp_path):
    """Verify exact day/night target band selection and demand evaluation using
    the shipped tomato/vegetative profile (day 24-29 C, night 16-22 C) without
    modifying any scientific rule, threshold, weather gate, or dwell protection.
    """
    farm = 'farm-1'
    plot = 'plot-1'
    store = GreenhouseStore(tmp_path / 'd58-vent.sqlite3')
    sim = VentSimulation(store)

    day_now = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
    night_now = datetime(2026, 12, 11, 22, 0, tzinfo=timezone.utc)

    sim.initialize_state(
        farm, plot, state='closed', quality='ok',
        initialization_evidence={'provenance': 'synthetic_fixture', 'synthetic': True},
        event_id='d58-init-a', simulation=True, simulation_confirmed=True,
        window='a', now=day_now - timedelta(hours=12),
    )
    proj_day = sim.project_state(farm, plot, window='a', now=day_now)
    proj_night = sim.project_state(farm, plot, window='a', now=night_now)

    def _r(val, unit, when):
        return Reading(value=val, unit=unit, timestamp=when - timedelta(seconds=5),
                       quality='ok', source='synthetic_fixture')

    def _w(when):
        return {
            'provenance': 'synthetic_fixture',
            'hazard_state': 'clear',
            'quality': 'ok',
            'timestamp': (when - timedelta(seconds=5)).isoformat(),
            'scope': {'farm': farm, 'plot': plot},
            'wind_speed_m_s': 2.0,
            'rain_mm': 0.0,
        }

    # Identical 24.0 C indoor / 18.0 C outdoor conditions:
    # - Day (12:00 UTC, target band 24-29 C): inside band -> hold, no open demand.
    day_in_band = evaluate_vent_decision(
        crop='tomato', stage='vegetative', local_dt=day_now,
        air_t=_r(24.0, '°C', day_now), air_rh=_r(65.0, '%RH', day_now),
        outside_t=_r(18.0, '°C', day_now), outside_rh=_r(55.0, '%RH', day_now),
        weather_safety=_w(day_now), reported_state=proj_day,
        reference_now=day_now, farm=farm, plot=plot, window='a',
    )
    assert list(day_in_band['rule3_targets']['t']) == [24.0, 29.0]
    assert day_in_band['status'] == 'hold'
    assert day_in_band['desired_state'] is None

    # - Night (22:00 UTC, target band 16-22 C): 24.0 C > 22 C ceiling -> recommend_open.
    night_above_band = evaluate_vent_decision(
        crop='tomato', stage='vegetative', local_dt=night_now,
        air_t=_r(24.0, '°C', night_now), air_rh=_r(65.0, '%RH', night_now),
        outside_t=_r(18.0, '°C', night_now), outside_rh=_r(55.0, '%RH', night_now),
        weather_safety=_w(night_now), reported_state=proj_night,
        reference_now=night_now, farm=farm, plot=plot, window='a',
    )
    assert list(night_above_band['rule3_targets']['t']) == [16.0, 22.0]
    assert night_above_band['status'] == 'recommend_open'
    assert night_above_band['desired_state'] == 'open'
    assert 'temperature_high_with_cooler_outdoor' in ' '.join(
        night_above_band.get('reasons') or []
    )

    # - Day above day ceiling (31.0 C > 29 C, outside 24.0 C): recommend_open.
    day_above_band = evaluate_vent_decision(
        crop='tomato', stage='vegetative', local_dt=day_now,
        air_t=_r(31.0, '°C', day_now), air_rh=_r(65.0, '%RH', day_now),
        outside_t=_r(24.0, '°C', day_now), outside_rh=_r(55.0, '%RH', day_now),
        weather_safety=_w(day_now), reported_state=proj_day,
        reference_now=day_now, farm=farm, plot=plot, window='a',
    )
    assert list(day_above_band['rule3_targets']['t']) == [24.0, 29.0]
    assert day_above_band['status'] == 'recommend_open'
    assert day_above_band['desired_state'] == 'open'

    # - Night within night band (19.0 C in 16-22 C): hold, no open demand.
    night_in_band = evaluate_vent_decision(
        crop='tomato', stage='vegetative', local_dt=night_now,
        air_t=_r(19.0, '°C', night_now), air_rh=_r(65.0, '%RH', night_now),
        outside_t=_r(15.0, '°C', night_now), outside_rh=_r(55.0, '%RH', night_now),
        weather_safety=_w(night_now), reported_state=proj_night,
        reference_now=night_now, farm=farm, plot=plot, window='a',
    )
    assert list(night_in_band['rule3_targets']['t']) == [16.0, 22.0]
    assert night_in_band['status'] == 'hold'
    assert night_in_band['desired_state'] is None
