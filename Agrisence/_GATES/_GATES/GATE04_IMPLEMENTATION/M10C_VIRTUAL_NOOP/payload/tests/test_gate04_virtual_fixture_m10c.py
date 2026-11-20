"""M10C: end-to-end local virtual fixture, NOT actual simulator integration."""
from __future__ import annotations
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from starlette.requests import Request

from api.scoped_virtual_fixture_m10c import router, _guard
from api.scoped_simulation_ack_m10b import ack_registry
from api.scoped_v2 import scoped_store
from config.settings import SELECTED_FEATURES
from services.scoped_readings import ScopeKey
from services.simulation_ack_m10b import AckRejected, NoopAckRegistry
from services.virtual_fixture_m10c import execute_local_noop

SCOPE = dict(farm_id='m10c-farm',plot_id='m10c-plot',crop_id='cucumber',
             device_id='m10c-device',session_id='m10c-session')
BASE='/api/v2/simulation/scoped/virtual-fixture/execute-noop'

@pytest.fixture(autouse=True)
def reset(monkeypatch):
    scoped_store.clear_for_tests();ack_registry.clear_for_tests()
    monkeypatch.setenv('AGRISENSE_ENABLE_DEV_SCOPED_V2','1')
    monkeypatch.setenv('AGRISENSE_ENABLE_M10B_SIM_ACK','1')
    monkeypatch.setenv('AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE','1')
    yield
    scoped_store.clear_for_tests();ack_registry.clear_for_tests()

@pytest.fixture
def client():
    app=FastAPI();app.include_router(router)
    with TestClient(app) as c:yield c

def fill(scope=None,start=None):
    scope=scope or SCOPE
    start=start or datetime.now(timezone.utc)-timedelta(minutes=25)
    for i in range(6):
        scoped_store.ingest(scope=ScopeKey(**scope),event_id='m10c-'+str(i),sequence=i,
            timestamp=start+timedelta(minutes=5*i),
            features={k:float(22+i) for k in SELECTED_FEATURES})

def send(client,scope=None,event='fixture1',**extra):
    payload={'scope':scope or SCOPE,'event_id':event,'mode':'deterministic_metadata_noop',
             'intent':'verify_scoped_ack_protocol_only'}
    payload.update(extra)
    return client.post(BASE,json=payload)

def test_endpoint_off_by_default(client,monkeypatch):
    monkeypatch.delenv('AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE')
    fill();r=send(client)
    assert r.status_code==503 and not ack_registry._records

def test_m10b_required(client,monkeypatch):
    monkeypatch.delenv('AGRISENSE_ENABLE_M10B_SIM_ACK')
    fill();assert send(client).status_code==503 and not ack_registry._records

def test_dev_flag_required(client,monkeypatch):
    monkeypatch.delenv('AGRISENSE_ENABLE_DEV_SCOPED_V2')
    fill();assert send(client).status_code==503

def test_loopback_guard():
    req=Request({'type':'http','method':'POST','path':'/','headers':[],
                 'client':('203.0.113.9',9000)})
    with pytest.raises(HTTPException) as e:_guard(req)
    assert e.value.status_code==403

def test_no_six_readings(client):
    r=send(client)
    assert r.status_code==409 and not ack_registry._records

def test_end_to_end_fixture_local_noop(client):
    fill();r=send(client)
    assert r.status_code==200,r.text
    d=r.json();ack=d['ack']
    assert d['fixture_executed_in_process'] is True
    assert d['external_simulator_executed'] is False
    assert d['fixture_mode']=='deterministic_metadata_noop'
    assert ack['state']=='noop_acknowledged'
    assert ack['ack_source']=='local_simulator_fixture'
    assert ack['simulator_executed'] is False
    assert ack['scope']==SCOPE and d['scope']==SCOPE
    assert d['snapshot_sequence']==5 and d['readings_used']==6
    assert len(d['execution_trace_sha256'])==64
    assert 'receipt_token' not in str(d)
    for name in ('physical_command_sent','simulation_command_sent','irrigation_authorized',
                 'agronomic_outcome_computed','raw_readings_persisted','state_persisted',
                 'model_inference_performed'):
        assert d[name] is False

def test_idempotent_same_event(client):
    fill();x=send(client).json();y=send(client).json()
    assert x==y
    assert len(ack_registry._records)==1

def test_query_existing_m10b_registry(client):
    fill();d=send(client).json()
    q=ack_registry.query(SCOPE,d['event_id'])
    assert q==d['ack']

def test_rejected_ack_blocks_virtual_success(client):
    fill();snapshot=scoped_store.snapshot_for_inference(ScopeKey(**SCOPE))
    r=ack_registry.prepare(SCOPE,'fixture1',*snapshot)
    ack_registry.acknowledge(SCOPE,'fixture1',sequence=r['snapshot_sequence'],
       sha256=r['snapshot_sha256'],receipt_token=r['receipt_token'],
       outcome='noop_rejected',source='local_simulator_fixture',
       readings=snapshot[0],current_sequence=snapshot[1])
    z=send(client)
    assert z.status_code==409
    assert ack_registry.query(SCOPE,'fixture1')['state']=='noop_rejected'

@pytest.mark.parametrize('field',['farm_id','plot_id','crop_id','device_id','session_id'])
def test_scope_isolation(client,field):
    fill();a=send(client).json()
    alt={**SCOPE,field:'another'}
    assert send(client,scope=alt).status_code==409
    assert ack_registry.query(SCOPE,a['event_id'])['state']=='noop_acknowledged'
    with pytest.raises(AckRejected):ack_registry.query(alt,a['event_id'])

def test_snapshot_changed_betw_prepare_and_ack(monkeypatch,client):
    fill()
    original=scoped_store.snapshot_for_inference
    counter={'n':0}
    def stale(key):
        counter['n']+=1
        if counter['n']==1:return original(key)
        rows,seq=original(key)
        return rows,seq+1
    monkeypatch.setattr(scoped_store,'snapshot_for_inference',stale)
    assert send(client).status_code==409
    assert ack_registry.query(SCOPE,'fixture1')['state']=='prepared'

def test_missing_live_snapshot_blocks_ack():
    reg=NoopAckRegistry();now=datetime.now(timezone.utc)-timedelta(minutes=25)
    rows=[{'timestamp':now+timedelta(minutes=5*i),'Tair':24} for i in range(6)]
    with pytest.raises(AckRejected,match='live_snapshot_unavailable'):
        execute_local_noop(registry=reg,scope=SCOPE,event_id='e1',readings=rows,
                           sequence=5,live_snapshot=lambda:None)
    assert reg.query(SCOPE,'e1')['state']=='prepared'

def test_freshness_guard(client):
    fill(start=datetime.now(timezone.utc)-timedelta(hours=2))
    assert send(client).status_code==409

def test_replay_changed_snapshot_rejected(client):
    fill();assert send(client).status_code==200
    scoped_store.ingest(scope=ScopeKey(**SCOPE),event_id='after',sequence=6,
        timestamp=datetime.now(timezone.utc)+timedelta(seconds=1),
        features={k:27.0 for k in SELECTED_FEATURES})
    assert send(client).status_code==409

@pytest.mark.parametrize('bad',[
    {'mode':'irrigate'}, {'intent':'run_simulator'},
    {'commands':[{'pump_on':True}]}, {'dose_ml':50},
    {'actuator':'pump'}, {'duration_seconds':200}, {'event_id':'bad event'}])
def test_extra_unsafe_or_invalid_fields_rejected(client,bad):
    fill();assert send(client,**bad).status_code==422
    assert ack_registry._records=={}

def test_no_external_side_effect_imports():
    import api.scoped_virtual_fixture_m10c as a
    import services.virtual_fixture_m10c as svc
    assert not hasattr(a,'iot_adapter')
    assert not hasattr(svc,'sqlite3')
    assert not hasattr(svc,'subprocess')
    assert not hasattr(svc,'requests')
    assert not hasattr(svc,'infer_scoped_climate')

def test_five_scope_parts_in_digest_and_trace():
    reg=NoopAckRegistry()
    now=datetime.now(timezone.utc)-timedelta(minutes=25)
    rows=[{'timestamp':now+timedelta(minutes=i*5),'Tair':21} for i in range(6)]
    first=execute_local_noop(registry=reg,scope=SCOPE,event_id='one',readings=rows,
                             sequence=5,live_snapshot=lambda:(rows,5))
    alt={**SCOPE,'session_id':'other'}
    other=execute_local_noop(registry=reg,scope=alt,event_id='one',readings=rows,
                             sequence=5,live_snapshot=lambda:(rows,5))
    assert first['execution_trace_sha256']!=other['execution_trace_sha256']
    assert first['snapshot_sha256']==other['snapshot_sha256']
