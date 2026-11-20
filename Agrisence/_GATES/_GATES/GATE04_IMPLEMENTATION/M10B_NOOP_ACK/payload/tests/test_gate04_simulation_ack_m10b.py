"""M10B contract regressions: synthetic no-op ACK is not simulator execution."""
from __future__ import annotations
from datetime import datetime, timedelta, timezone
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.requests import Request
from fastapi import HTTPException

from api.scoped_simulation_ack_m10b import router, ack_registry, _guard
from api.scoped_v2 import scoped_store
from services.scoped_readings import ScopeKey
from services.simulation_ack_m10b import NoopAckRegistry, AckRejected
from config.settings import SELECTED_FEATURES

SCOPE = dict(farm_id='m10b-farm', plot_id='m10b-plot', crop_id='cucumber',
             device_id='m10b-device', session_id='m10b-session')
BASE = '/api/v2/simulation/scoped'

@pytest.fixture(autouse=True)
def clear(monkeypatch):
    scoped_store.clear_for_tests()
    ack_registry.clear_for_tests()
    monkeypatch.setenv('AGRISENSE_ENABLE_DEV_SCOPED_V2','1')
    monkeypatch.setenv('AGRISENSE_ENABLE_M10B_SIM_ACK','1')
    yield
    scoped_store.clear_for_tests()
    ack_registry.clear_for_tests()

@pytest.fixture
def cli():
    app=FastAPI();app.include_router(router)
    with TestClient(app) as client:
        yield client

def fill(scope=None, start=None, offset=0):
    s=scope or SCOPE
    start=start or datetime.now(timezone.utc)-timedelta(minutes=25)
    for i in range(6):
        k=offset+i
        scoped_store.ingest(scope=ScopeKey(**s),event_id='m10b-'+str(k), sequence=k,
            timestamp=start+timedelta(minutes=5*i),
            features={name:float(k+1) for name in SELECTED_FEATURES})

def prep(cli,scope=None,event='ack-event'):
    return cli.post(BASE+'/prepare',json={'scope':scope or SCOPE,
        'source':'local_simulator_fixture','intent':'noop_observation_only','event_id':event})

def ack(cli,rec,scope=None,**kwargs):
    data=dict(scope=scope or SCOPE,event_id=rec['event_id'],
        source='local_simulator_fixture',outcome='noop_acknowledged',
        snapshot_sequence=rec['snapshot_sequence'],snapshot_sha256=rec['snapshot_sha256'],
        receipt_token=rec['receipt_token'])
    data.update(kwargs)
    return cli.post(BASE+'/ack',json=data)

def test_off_by_default(cli,monkeypatch):
    monkeypatch.delenv('AGRISENSE_ENABLE_M10B_SIM_ACK')
    assert prep(cli).status_code==503
    assert ack_registry._records=={}

def test_dev_v2_guard_required(cli,monkeypatch):
    monkeypatch.delenv('AGRISENSE_ENABLE_DEV_SCOPED_V2')
    assert prep(cli).status_code==503

def test_loopback_only():
    request=Request({'type':'http','method':'POST','path':'/', 'headers':[], 'client':('203.0.113.14',4321)})
    with pytest.raises(HTTPException) as exc: _guard(request)
    assert exc.value.status_code==403

def test_six_readings_required(cli):
    assert prep(cli).status_code==409
    assert len(ack_registry._records)==0

def test_noop_end_to_end_and_query(cli):
    fill()
    prepared=prep(cli)
    assert prepared.status_code==200,prepared.text
    r=prepared.json()
    assert r['state']=='prepared' and r['readings_used']==6
    assert len(r['receipt_token'])==48 and len(r['snapshot_sha256'])==64
    final=ack(cli,r)
    assert final.status_code==200,final.text
    out=final.json()
    assert out['state']=='noop_acknowledged' and out['ack_source']=='local_simulator_fixture'
    assert 'receipt_token' not in out
    assert all(out[k] is False for k in ('simulator_executed','physical_command_sent',
        'simulation_command_sent','irrigation_authorized','lifecycle_state_persisted',
        'raw_readings_persisted','model_inference_performed','external_simulator_ack_verified'))
    query=cli.post(BASE+'/query',json={'scope':SCOPE,'event_id':r['event_id']})
    assert query.status_code==200 and query.json()==out

def test_prepared_ack_idempotent(cli):
    fill();r=prep(cli).json()
    assert prep(cli).json()==r
    assert ack(cli,r).json()==ack(cli,r).json()
    assert len(ack_registry._records)==1

def test_rejected_outcome(cli):
    fill();r=prep(cli).json()
    res=ack(cli,r,outcome='noop_rejected')
    assert res.status_code==200 and res.json()['state']=='noop_rejected'
    assert ack(cli,r,outcome='noop_rejected').status_code==200
    assert ack(cli,r).status_code==409

def test_no_ack_before_prepare(cli):
    fill(); r=prep(cli,event='known').json()
    assert ack(cli,r,event_id='unknown').status_code==409

def test_wrong_token_rejected(cli):
    fill();r=prep(cli).json()
    assert ack(cli,r,receipt_token='a'*48).status_code==409
    assert cli.post(BASE+'/query',json={'scope':SCOPE,'event_id':r['event_id']}).json()['state']=='prepared'

def test_wrong_snapshot_sha_rejected(cli):
    fill();r=prep(cli).json()
    assert ack(cli,r,snapshot_sha256='a'*64).status_code==409

def test_wrong_sequence_rejected(cli):
    fill();r=prep(cli).json()
    assert ack(cli,r,snapshot_sequence=7).status_code==409

@pytest.mark.parametrize('field',['farm_id','plot_id','crop_id','device_id','session_id'])
def test_scope_isolation(cli,field):
    fill();r=prep(cli).json();other={**SCOPE, field:'another'}
    assert ack(cli,r,scope=other).status_code==409
    assert cli.post(BASE+'/query',json={'scope':other,'event_id':r['event_id']}).status_code==404
    assert prep(cli,scope=other).status_code==409

def test_changed_snapshot_blocks_stale_ack(cli):
    fill();r=prep(cli).json()
    from services.scoped_readings import ScopeKey
    scoped_store.ingest(scope=ScopeKey(**SCOPE),event_id='m10b-after',sequence=6,
        timestamp=datetime.now(timezone.utc)+timedelta(seconds=1),
        features={name:float(7) for name in SELECTED_FEATURES})
    assert ack(cli,r).status_code==409

def test_conflicting_event_snapshot_rejected(cli):
    fill();r=prep(cli).json()
    from services.scoped_readings import ScopeKey
    scoped_store.ingest(scope=ScopeKey(**SCOPE),event_id='m10b-after',sequence=6,
        timestamp=datetime.now(timezone.utc)+timedelta(seconds=1),
        features={name:float(7) for name in SELECTED_FEATURES})
    assert prep(cli).status_code==409

def test_expired_intent_rejected(cli,monkeypatch):
    import services.simulation_ack_m10b as mod
    fill();r=prep(cli).json()
    current=mod.time.monotonic()
    monkeypatch.setattr(mod.time,'monotonic',lambda:current+301)
    assert ack(cli,r).status_code==409

def test_missing_record_404(cli):
    assert cli.post(BASE+'/query',json={'scope':SCOPE,'event_id':'none'}).status_code==404

@pytest.mark.parametrize('bad',[
    {'source':'hardware'}, {'intent':'irrigate'}, {'commands':[{'pump_on':True}]},
    {'actuator':'pump'}, {'dose_ml':100}, {'event_id':'bad id'}])
def test_prepare_executable_or_invalid_payload_rejected(cli,bad):
    fill();payload={'scope':SCOPE,'source':'local_simulator_fixture','intent':'noop_observation_only','event_id':'e1'}
    payload.update(bad)
    assert cli.post(BASE+'/prepare',json=payload).status_code==422
    assert not ack_registry._records

@pytest.mark.parametrize('bad',[
    {'source':'real_pump'}, {'outcome':'pump_on'}, {'delivered_ml':50},
    {'commands':['run']}, {'snapshot_sequence':True}, {'receipt_token':'short'}])
def test_ack_executable_payload_rejected(cli,bad):
    fill();r=prep(cli).json()
    payload=dict(scope=SCOPE,event_id=r['event_id'],source='local_simulator_fixture',
        outcome='noop_acknowledged',snapshot_sequence=r['snapshot_sequence'],
        snapshot_sha256=r['snapshot_sha256'],receipt_token=r['receipt_token'])
    payload.update(bad)
    assert cli.post(BASE+'/ack',json=payload).status_code==422

def test_stale_snapshot_not_preparable(cli):
    fill(start=datetime.now(timezone.utc)-timedelta(hours=2))
    assert prep(cli).status_code==409

def test_registry_bounded():
    r=NoopAckRegistry()
    from services import simulation_ack_m10b as mod
    dt=datetime.now(timezone.utc)-timedelta(minutes=25)
    rows=[{'timestamp':dt+timedelta(minutes=i*5),'Tair':25.0} for i in range(6)]
    old=mod._MAX_ENTRIES;old_scope=mod._MAX_PER_SCOPE
    mod._MAX_ENTRIES=1;mod._MAX_PER_SCOPE=1
    try:
        r.prepare(SCOPE,'event1',rows,5)
        with pytest.raises(AckRejected,match='capacity_reached'):
            r.prepare(SCOPE,'event2',rows,5)
    finally:mod._MAX_ENTRIES=old;mod._MAX_PER_SCOPE=old_scope

def test_no_persistence_or_device_calls_in_modules():
    from pathlib import Path
    import services.simulation_ack_m10b as svc
    import api.scoped_simulation_ack_m10b as api
    assert not hasattr(svc,'sqlite3')
    assert not hasattr(api,'irrigation_controller')
    assert not hasattr(api,'iot_adapter')
    assert not hasattr(api,'coordinate_scoped_preview')
    assert not hasattr(api,'infer_scoped_climate')
