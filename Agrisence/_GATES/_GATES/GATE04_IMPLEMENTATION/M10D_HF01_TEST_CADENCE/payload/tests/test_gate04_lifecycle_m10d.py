"""M10D: read-only, fail-closed lifecycle projection of local no-op ACK."""
from __future__ import annotations
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from starlette.requests import Request

from api.scoped_lifecycle_m10d import router, _guard
from api.scoped_simulation_ack_m10b import ack_registry
from api.scoped_v2 import scoped_store
from config.settings import SELECTED_FEATURES
from services.scoped_readings import ScopeKey
from services.lifecycle_projection_m10d import LifecycleRejected, project_lifecycle
from services.simulation_ack_m10b import NoopAckRegistry
from services.virtual_fixture_m10c import execute_local_noop

SCOPE = dict(farm_id='m10d-farm', plot_id='m10d-plot', crop_id='cucumber',
             device_id='m10d-device', session_id='m10d-session')
BASE = '/api/v2/lifecycle/scoped/preview'

@pytest.fixture(autouse=True)
def reset(monkeypatch):
    scoped_store.clear_for_tests();ack_registry.clear_for_tests()
    monkeypatch.setenv('AGRISENSE_ENABLE_DEV_SCOPED_V2','1')
    monkeypatch.setenv('AGRISENSE_ENABLE_M10B_SIM_ACK','1')
    monkeypatch.setenv('AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE','1')
    monkeypatch.setenv('AGRISENSE_ENABLE_M10D_LIFECYCLE_PREVIEW','1')
    yield
    scoped_store.clear_for_tests();ack_registry.clear_for_tests()

@pytest.fixture
def client():
    app=FastAPI();app.include_router(router)
    with TestClient(app) as c:yield c

def fill(scope=None, *, offset=25):
    scope=scope or SCOPE
    start=datetime.now(timezone.utc)-timedelta(minutes=offset)
    for i in range(6):
        scoped_store.ingest(scope=ScopeKey(**scope),event_id='m10d-'+str(i),sequence=i,
            timestamp=start+timedelta(minutes=5*i),
            features={k:float(22+i) for k in SELECTED_FEATURES})

def req(client, scope=None, event='e1', **extra):
    body={'scope':scope or SCOPE,'event_id':event};body.update(extra)
    return client.post(BASE,json=body)

def local_ack(scope=None, event='e1'):
    scope=scope or SCOPE
    snapshot=scoped_store.snapshot_for_inference(ScopeKey(**scope))
    assert snapshot
    rows,seq=snapshot
    return execute_local_noop(registry=ack_registry,scope=scope,event_id=event,
        readings=rows,sequence=seq,
        live_snapshot=lambda:scoped_store.snapshot_for_inference(ScopeKey(**scope)))

@pytest.mark.parametrize('flag',[ 'AGRISENSE_ENABLE_DEV_SCOPED_V2',
    'AGRISENSE_ENABLE_M10B_SIM_ACK','AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE',
    'AGRISENSE_ENABLE_M10D_LIFECYCLE_PREVIEW'])
def test_default_off_dependencies(client,monkeypatch,flag):
    fill();monkeypatch.delenv(flag)
    assert req(client).status_code==503

def test_remote_blocked():
    request=Request({'type':'http','method':'POST','path':'/','headers':[],
                     'client':('203.0.113.12',3333)})
    with pytest.raises(HTTPException) as exc:_guard(request)
    assert exc.value.status_code==403

def test_requires_six_frame_snapshot(client):
    assert req(client).status_code==409

def test_no_event_is_not_acknowledged(client):
    fill();r=req(client)
    assert r.status_code==200,r.text
    d=r.json()
    assert d['lifecycle_phase']=='no_event_or_expired'
    assert d['ack_state']=='not_available'
    assert d['ack_matches_current_snapshot'] is False
    assert not ack_registry._records

def test_prepared_event_waits(client):
    fill();rows,seq=scoped_store.snapshot_for_inference(ScopeKey(**SCOPE))
    ack_registry.prepare(SCOPE,'e1',rows,seq)
    r=req(client);assert r.status_code==200
    assert r.json()['lifecycle_phase']=='awaiting_noop_ack'
    assert r.json()['ack_state']=='prepared'

def test_local_fixture_ack_is_only_noop_observed(client):
    fill();local_ack();r=req(client)
    assert r.status_code==200,r.text
    d=r.json()
    assert d['lifecycle_phase']=='noop_observed'
    assert d['ack_state']=='noop_acknowledged'
    assert d['ack_matches_current_snapshot'] is True
    assert d['snapshot_sequence']==5
    assert d['readings_used']==6
    assert d['agronomic_decision']=='not_evaluated'
    assert d['historical_checkpoint_status']=='not_queried'
    assert d['decision_history_status']=='not_recorded'
    assert 'receipt_token' not in str(d)
    for name in ('real_simulator_executed','external_simulator_feedback_verified',
                 'physical_command_sent','simulation_command_sent','irrigation_authorized',
                 'lifecycle_state_persisted','raw_readings_persisted','model_inference_performed'):
        assert d[name] is False

def test_out_of_cadence_reading_requires_six_fresh_frames(client):
    # The seventh reading arrives ~1s after the sixth, not at the required
    # five-minute cadence. ScopedReadingStore safely restarts the window.
    # A lifecycle preview cannot claim that this is a complete NEW snapshot.
    fill();local_ack()
    accepted = scoped_store.ingest(scope=ScopeKey(**SCOPE),event_id='later',sequence=6,
        timestamp=datetime.now(timezone.utc)+timedelta(seconds=1),
        features={k:25.0 for k in SELECTED_FEATURES})
    assert accepted['status']=='buffer_restarted'
    assert accepted['readings_collected']==1
    r=req(client)
    assert r.status_code==409,r.text
    assert r.json()['detail']['code']=='m10d_six_readings_required'
    assert ack_registry.query(SCOPE,'e1')['state']=='noop_acknowledged'


def test_local_ack_cannot_authorize_new_snapshot(client,monkeypatch):
    # Inject a coherent, six-frame replacement snapshot at the read boundary.
    # This separately exercises the superseded-ACK projection; it does NOT
    # bypass the real cadence/6-frame guard tested immediately above.
    fill();local_ack()
    original_snapshot=scoped_store.snapshot_for_inference

    def replacement_snapshot(scope):
        snapshot=original_snapshot(scope)
        assert snapshot is not None
        rows,sequence=snapshot
        new_rows=[dict(row) for row in rows]
        key=SELECTED_FEATURES[0]
        new_rows[-1][key]=float(new_rows[-1][key])+1.0
        return new_rows,sequence+1

    monkeypatch.setattr(scoped_store,'snapshot_for_inference',replacement_snapshot)
    r=req(client);assert r.status_code==200,r.text
    d=r.json();assert d['lifecycle_phase']=='snapshot_superseded'
    assert d['ack_state']=='noop_acknowledged' and d['ack_matches_current_snapshot'] is False
    assert d['irrigation_authorized'] is False
    assert d['readings_used']==6
    assert d['physical_command_sent'] is False and d['simulation_command_sent'] is False

def test_rejected_noop_is_rejected_not_observed(client):
    fill();rows,seq=scoped_store.snapshot_for_inference(ScopeKey(**SCOPE))
    first=ack_registry.prepare(SCOPE,'e1',rows,seq)
    ack_registry.acknowledge(SCOPE,'e1',sequence=seq,sha256=first['snapshot_sha256'],
        receipt_token=first['receipt_token'],outcome='noop_rejected',
        source='local_simulator_fixture',readings=rows,current_sequence=seq)
    d=req(client).json()
    assert d['lifecycle_phase']=='noop_rejected'
    assert d['ack_state']=='noop_rejected'

def test_no_cross_scope_leak(client):
    fill();local_ack();alt={**SCOPE,'session_id':'not-the-same'}
    fill(alt)
    d=req(client,scope=alt).json()
    assert d['lifecycle_phase']=='no_event_or_expired'

@pytest.mark.parametrize('field',[ 'farm_id','plot_id','crop_id','device_id','session_id'])
def test_wrong_scope_rejected_by_pure_projection(field):
    now=datetime.now(timezone.utc)-timedelta(minutes=25)
    rows=[{'timestamp':now+timedelta(minutes=i*5),'Tair':23.0} for i in range(6)]
    reg=NoopAckRegistry();original=reg.prepare(SCOPE,'e1',rows,5)
    ack=reg.query(SCOPE,'e1');modified={**SCOPE,field:'another'}
    with pytest.raises(LifecycleRejected,match='identity'):
        project_lifecycle(scope=modified,event_id='e1',readings=rows,sequence=5,ack_record=ack)

@pytest.mark.parametrize('field,value',[
    ('simulator_executed',True),('physical_command_sent',True),
    ('simulation_command_sent',True),('irrigation_authorized',True),
    ('lifecycle_state_persisted',True),('raw_readings_persisted',True),
    ('external_simulator_ack_verified',True),('no_op_only',False),
    ('snapshot_sequence',True),('state','pump_on'),('readings_used',7)])
def test_fake_unsafe_ack_rejected(field,value):
    now=datetime.now(timezone.utc)-timedelta(minutes=25)
    rows=[{'timestamp':now+timedelta(minutes=i*5),'Tair':23.0} for i in range(6)]
    reg=NoopAckRegistry();reg.prepare(SCOPE,'e1',rows,5)
    ack={**reg.query(SCOPE,'e1'),field:value}
    with pytest.raises(LifecycleRejected):
        project_lifecycle(scope=SCOPE,event_id='e1',readings=rows,sequence=5,ack_record=ack)

@pytest.mark.parametrize('bad',[ {'commands':[{'pump_on':True}]}, {'actuator':'pump'},
                                   {'event_id':'invalid event'}, {'dose_ml':1}])
def test_invalid_input(client,bad):
    fill();assert req(client,**bad).status_code==422

def test_no_io_or_model_imports():
    import services.lifecycle_projection_m10d as mod
    import api.scoped_lifecycle_m10d as api
    for name in ('sqlite3','subprocess','requests','iot','model_registry','weather_service'):
        assert not hasattr(mod,name) and not hasattr(api,name)
