"""P4A: acceptance of existing simulation-only software endpoints.

The external test driver explicitly converts its own synthetic telemetry samples
into model-ready payloads. No production telemetry mapping or simulator link is
created by these tests. ACK is strictly no-op, no agronomic feedback loop.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request
from fastapi import HTTPException

from api.app import app
from api.scoped_v2 import scoped_store
from api.scoped_simulation_ack_m10b import ack_registry
from config.settings import SELECTED_FEATURES, REQUIRED_READINGS, READING_INTERVAL_MINUTES
from iot.adapters import SimulatedESP32Adapter, DisabledESP32Adapter, HardwareNotCommissioned
from iot.contracts import TelemetryRejected, validate_telemetry
from services.weather_context import weather_service
from services.scoped_readings import ScopeKey

VALUES = {'Tair': 24.0, 'Rhair': 64.0, 'CO2air': 510.0,
          'VentLee': 2.0, 'Ventwind': 2.0, 'Tout': 25.0,
          'Rhout': 62.0, 'Windsp': 2.0, 'Rain': 0.0, 'Iglob': 200.0}
UNITS = {'Tair': '°C', 'Rhair': '%RH', 'CO2air': 'ppm',
         'VentLee': 'unverified_training_unit', 'Ventwind': 'unverified_training_unit',
         'Tout': '°C', 'Rhout': '%RH', 'Windsp': 'unverified_training_unit',
         'Rain': 'unverified_training_unit', 'Iglob': 'unverified_training_unit'}
BASE = '/api/v2'


def scope(*, crop='tomato', farm='p4a-farm', plot='p4a-plot', device='p4a-sim', session='p4a-session'):
    return {'farm_id': farm, 'plot_id': plot, 'crop_id': crop,
            'device_id': device, 'session_id': session}


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    for name in ('AGRISENSE_ENABLE_DEV_SCOPED_V2',
                 'AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE',
                 'AGRISENSE_ENABLE_M10B_SIM_ACK',
                 'AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE'):
        monkeypatch.setenv(name, '1')
    monkeypatch.delenv('AGRISENSE_ENABLE_P2B_SENSOR_SCREEN', raising=False)
    monkeypatch.setattr(weather_service, 'resolve',
                        lambda lat, lon, provided: {
                          'status': 'completed', 'source': 'open_meteo',
                          'weather': {'air_temperature_c': 25.0}, 'weather_scored': False})
    scoped_store.clear_for_tests()
    ack_registry.clear_for_tests()
    yield
    scoped_store.clear_for_tests()
    ack_registry.clear_for_tests()


def synthetic_frame(s, index, moment):
    return {
        'schema_version': '1.0', 'device_id': s['device_id'],
        'sequence': index, 'timestamp': moment.isoformat(),
        'readings': {feature: {'value': VALUES[feature], 'unit': UNITS[feature],
                               'quality': 'ok'} for feature in SELECTED_FEATURES},
    }


def seed_synthetic_telemetry(client, s):
    """External *test harness* translates frames; no production mapping claimed."""
    assert len(SELECTED_FEATURES) == 10 and REQUIRED_READINGS == 6
    assert READING_INTERVAL_MINUTES == 5
    device = SimulatedESP32Adapter()
    start = datetime.now(timezone.utc) - timedelta(minutes=25)
    received=[]
    for index in range(REQUIRED_READINGS):
        ts = start + timedelta(minutes=READING_INTERVAL_MINUTES * index)
        raw = synthetic_frame(s, index, ts)
        # Explicit controlled clock = synthetic replay, never a real-time device link.
        adapter = device.ingest(raw, now=ts)
        assert adapter['simulated'] and not adapter['actuator_execution_performed']
        normalized = validate_telemetry(raw, now=ts)
        # This is ONLY synthetic pass-through of exact feature names, not a
        # production SensorsManager conversion or sensor calibration.
        features={k: normalized.readings[k].value for k in SELECTED_FEATURES}
        res=client.post(BASE+'/readings/scoped', json={
            'scope':s, 'event_id':'p4a-'+str(index), 'sequence':index,
            'timestamp':ts.isoformat(), 'source':'simulation', 'features':features})
        assert res.status_code==200,res.text
        received.append(res.json())
    assert received[-1]['status']=='ready'
    assert received[-1]['readings_collected']==6
    assert received[-1]['accepted_sequence']==5
    assert received[-1]['physical_command_sent'] is False
    assert device.status()['connected'] is False
    assert device.status()['actuation_enabled'] is False
    return device,received


def decision(client, s, env):
    response=client.post(BASE+'/workflow/scoped/decision-bundle',json={
        'scope':s,'workflow':{
            'environment':env, 'scenario':'monitor_existing_crop',
            'crop':s['crop_id'], 'latitude':30.0444, 'longitude':31.2357,
        }})
    assert response.status_code==200,response.text
    data=response.json()
    assert data['scope']==s
    assert data['weather_status']=='completed'
    assert data['rules']['rule2'] is None
    assert data['rules']['rule5'] is None
    assert data['safety']['irrigation_authorized'] is False
    assert all(x is False for x in data['safety'].values())
    return data


def fixture_ack(client,s,event_id='p4a-noop'):
    response=client.post(BASE+'/simulation/scoped/virtual-fixture/execute-noop',json={
        'scope':s,'event_id':event_id,
        'mode':'deterministic_metadata_noop',
        'intent':'verify_scoped_ack_protocol_only'})
    assert response.status_code==200,response.text
    value=response.json()
    assert value['ack']['state']=='noop_acknowledged'
    assert value['ack']['scope']==s
    assert value['ack']['simulator_executed'] is False
    assert value['external_simulator_executed'] is False
    assert value['model_inference_performed'] is False
    assert value['simulation_command_sent'] is False
    assert value['physical_command_sent'] is False
    assert value['irrigation_authorized'] is False
    assert value['agronomic_outcome_computed'] is False
    assert value['raw_readings_persisted'] is False
    q=client.post(BASE+'/simulation/scoped/query',json={'scope':s,'event_id':event_id})
    assert q.status_code==200,q.text
    assert q.json()==value['ack']
    assert 'receipt_token' not in str(value)
    return value


@pytest.mark.parametrize('env',('open_field','greenhouse'))
@pytest.mark.parametrize('crop',('cucumber','tomato'))
def test_synthetic_telemetry_ingest_decision_virtual_noop_feedback(env,crop):
    """HTTP software loop using existing endpoints, NOT external simulator run."""
    with TestClient(app) as client:
        s=scope(crop=crop)
        device, received=seed_synthetic_telemetry(client,s)
        review=decision(client,s,env)
        ack=fixture_ack(client,s)
        assert ack['snapshot_sequence']==received[-1]['accepted_sequence']
        assert review['scope']==ack['scope']
        assert device.simulate_ack('local')=={'command_id':'local','ack':'simulated_only','simulated':True,'executed':False}


def test_default_off_no_simulation_execution(monkeypatch):
    monkeypatch.delenv('AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE')
    with TestClient(app) as client:
        reply=client.post(BASE+'/simulation/scoped/virtual-fixture/execute-noop',json={
            'scope':scope(), 'event_id':'off',
            'mode':'deterministic_metadata_noop',
            'intent':'verify_scoped_ack_protocol_only'})
        assert reply.status_code==503
        assert not ack_registry._records


def test_wrong_scope_cannot_ack_another_farm():
    with TestClient(app) as client:
        s=scope()
        seed_synthetic_telemetry(client,s)
        ack=fixture_ack(client,s)
        other=scope(farm='other-farm')
        query=client.post(BASE+'/simulation/scoped/query',json={'scope':other,'event_id':ack['event_id']})
        assert query.status_code in (404,409,422)
        assert ack_registry.query(s,ack['event_id'])['state']=='noop_acknowledged'


@pytest.mark.parametrize('part',('farm_id','plot_id','crop_id','device_id','session_id'))
def test_other_scope_has_no_readings(part):
    with TestClient(app) as client:
        s=scope()
        seed_synthetic_telemetry(client,s)
        alt={**s,part:'another'}
        resp=client.post(BASE+'/readings/scoped/status',json=alt)
        assert resp.status_code==200 and resp.json()['readings_collected']==0
        assert scoped_store.snapshot_for_inference(ScopeKey(**alt)) is None


def test_repeated_event_id_rejected():
    with TestClient(app) as client:
        s=scope();seed_synthetic_telemetry(client,s)
        now=datetime.now(timezone.utc)
        request={'scope':s,'event_id':'p4a-5','sequence':6,'source':'simulation',
                 'timestamp':now.isoformat(),'features':VALUES}
        response=client.post(BASE+'/readings/scoped',json=request)
        assert response.status_code==409
        assert scoped_store.status(ScopeKey(**s))['last_sequence']==5


@pytest.mark.parametrize('payload',[
    {'readings':{}},
    {'sequence':True},
    {'schema_version':'2.0'},
    {'device_id':''},
    {'timestamp':'2000-01-01T00:00:00+00:00'},
    {'readings':{'Tair':{'value':float('nan'),'unit':'°C'}}},
])
def test_bad_telemetry_rejected_without_acceptance(payload):
    s=scope()
    frame=synthetic_frame(s,0,datetime.now(timezone.utc))
    frame.update(payload)
    with pytest.raises((TelemetryRejected, ValueError)):
        SimulatedESP32Adapter().ingest(frame)
    assert scoped_store.status(ScopeKey(**s))['readings_collected']==0


@pytest.mark.parametrize('command',({'pump_on':True},{'valve':'open'},{'dose_ml':50},{}))
def test_simulated_adapter_refuses_all_commands(command):
    with pytest.raises(HardwareNotCommissioned):
        SimulatedESP32Adapter().send_command(command)
    with pytest.raises(HardwareNotCommissioned):
        DisabledESP32Adapter().send_command(command)


def test_noop_endpoint_rejects_actuator_field():
    with TestClient(app) as client:
        s=scope();seed_synthetic_telemetry(client,s)
        reply=client.post(BASE+'/simulation/scoped/virtual-fixture/execute-noop',json={
            'scope':s,'event_id':'cmd','mode':'deterministic_metadata_noop',
            'intent':'verify_scoped_ack_protocol_only','pump_on':True})
        assert reply.status_code==422
        assert not ack_registry._records


def test_ack_is_not_actuation_and_readings_are_unmodified():
    with TestClient(app) as client:
        s=scope();seed_synthetic_telemetry(client,s)
        before=scoped_store.snapshot_for_inference(ScopeKey(**s))
        d=fixture_ack(client,s)
        after=scoped_store.snapshot_for_inference(ScopeKey(**s))
        assert before==after
        assert d['ack']['no_op_only'] is True
        assert d['ack']['external_simulator_ack_verified'] is False
        assert d['ack']['physical_command_sent'] is False
        assert d['ack']['simulation_command_sent'] is False


def test_adapter_replay_sequence_rejected():
    s=scope()
    t=datetime.now(timezone.utc)
    adapter=SimulatedESP32Adapter()
    frame=synthetic_frame(s,3,t)
    adapter.ingest(frame,now=t)
    with pytest.raises(TelemetryRejected, match='Replay/duplicate'):
        adapter.ingest(frame,now=t)


def test_adapter_device_binding_rejected():
    s=scope()
    t=datetime.now(timezone.utc)
    adapter=SimulatedESP32Adapter()
    adapter.ingest(synthetic_frame(s,0,t),now=t)
    other=scope(device='p4a-other-device')
    with pytest.raises(TelemetryRejected,match='different device_id'):
        adapter.ingest(synthetic_frame(other,1,t+timedelta(seconds=1)),now=t+timedelta(seconds=1))
