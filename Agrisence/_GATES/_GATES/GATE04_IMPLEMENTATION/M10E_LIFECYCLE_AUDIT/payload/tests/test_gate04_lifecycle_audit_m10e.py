"""M10E audit never invents agricultural approvals or stores sensitive inputs."""
from datetime import datetime,timedelta,timezone
from pathlib import Path
import sqlite3
from contextlib import closing
import pytest
from fastapi import FastAPI,HTTPException
from fastapi.testclient import TestClient
from starlette.requests import Request

from api.scoped_lifecycle_audit_m10e import router,_guard
from api.scoped_v2 import scoped_store
from api.scoped_simulation_ack_m10b import ack_registry
from services.scoped_readings import ScopeKey
from config.settings import SELECTED_FEATURES
from services.scoped_history_m10a import save_checkpoint
from services.lifecycle_projection_m10d import project_lifecycle
from services.virtual_fixture_m10c import execute_local_noop
from services.lifecycle_audit_m10e import (AuditRejected,safe_audit_path,
    record_trace,query_traces,validate_record)

SCOPE=dict(farm_id='auditfarm',plot_id='plot1',crop_id='cucumber',
           device_id='device1',session_id='session1')
BASE='/api/v2/history/scoped/lifecycle'

@pytest.fixture(autouse=True)
def setup(monkeypatch,tmp_path):
    scoped_store.clear_for_tests();ack_registry.clear_for_tests()
    root=tmp_path/'STEP07_ACTIVE'/'_GATES'/'GATE04_IMPLEMENTATION'
    old=root/'M10A_SCOPED_HISTORY';new=root/'M10E_LIFECYCLE_AUDIT'
    old.mkdir(parents=True);new.mkdir()
    old_db=old/'scoped_history_m10a.sqlite3';new_db=new/'lifecycle_audit_m10e.sqlite3'
    for name in ('AGRISENSE_ENABLE_DEV_SCOPED_V2','AGRISENSE_ENABLE_M10A_SCOPED_HISTORY',
                 'AGRISENSE_ENABLE_M10B_SIM_ACK','AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE',
                 'AGRISENSE_ENABLE_M10D_LIFECYCLE_PREVIEW','AGRISENSE_ENABLE_M10E_LIFECYCLE_AUDIT'):
        monkeypatch.setenv(name,'1')
    monkeypatch.setenv('AGRISENSE_M10A_HISTORY_DB',str(old_db))
    monkeypatch.setenv('AGRISENSE_M10E_AUDIT_DB',str(new_db))
    yield {'old':old_db,'new':new_db,'root':root}
    scoped_store.clear_for_tests();ack_registry.clear_for_tests()

@pytest.fixture
def c():
    a=FastAPI();a.include_router(router)
    with TestClient(a) as client:yield client

def fill(scope=SCOPE,offset=25):
    start=datetime.now(timezone.utc)-timedelta(minutes=offset)
    for i in range(6):
        scoped_store.ingest(scope=ScopeKey(**scope),event_id='audit'+str(i),sequence=i,
            timestamp=start+timedelta(minutes=5*i),
            features={k:float(22+i) for k in SELECTED_FEATURES})

def checkpoint(setup,scope=SCOPE):
    rows,seq=scoped_store.snapshot_for_inference(ScopeKey(**scope))
    return save_checkpoint(setup['old'],scope,rows,seq)

def ack(scope=SCOPE,event='n1'):
    rows,seq=scoped_store.snapshot_for_inference(ScopeKey(**scope))
    return execute_local_noop(registry=ack_registry,scope=scope,event_id=event,
        readings=rows,sequence=seq,
        live_snapshot=lambda:scoped_store.snapshot_for_inference(ScopeKey(**scope)))

def req(c,endpoint='/checkpoint',scope=SCOPE,**extra):
    body={'scope':scope}
    if endpoint=='/checkpoint':body['event_id']='n1'
    body.update(extra)
    return c.post(BASE+endpoint,json=body)

def test_successful_noop_audit_is_metadata_only(c,setup):
    fill();checkpoint(setup);ack()
    r=req(c);assert r.status_code==200,r.text
    v=r.json();assert v['status']=='recorded' and v['lifecycle_phase']=='noop_observed'
    assert v['m10a_checkpoint_matched'] is True
    assert v['agronomic_decision_persisted'] is False
    q=req(c,'/query').json();assert q['returned']==1
    assert q['traces'][0]['ack_state']=='noop_acknowledged'
    assert q['traces'][0]['snapshot_sequence']==5
    with closing(sqlite3.connect(setup['new'])) as con:
        columns=[r[1] for r in con.execute('PRAGMA table_info(noop_lifecycle_audit)').fetchall()]
        assert not set(columns).intersection({'receipt_token','raw_readings','features','pump_on','dose_ml','agronomic_score'})
    assert all(key not in str(q['traces']) for key in ('receipt_token','dose_ml','pump_on','Tair'))

def test_duplicate_audit_idempotent(c,setup):
    fill();checkpoint(setup);ack()
    assert req(c).json()['status']=='recorded'
    assert req(c).json()['status']=='already_recorded'
    assert req(c,'/query').json()['returned']==1

def test_missing_m10a_checkpoint_no_audit_db_created(c,setup):
    fill();ack()
    r=req(c);assert r.status_code==409
    assert not setup['new'].exists()

def test_m10a_database_absent(c,setup):
    fill();ack()
    r=req(c);assert r.status_code==409
    assert r.json()['detail']['code']=='m10e_m10a_checkpoint_db_absent'

@pytest.mark.parametrize('flag',['AGRISENSE_ENABLE_DEV_SCOPED_V2','AGRISENSE_ENABLE_M10A_SCOPED_HISTORY',
    'AGRISENSE_ENABLE_M10B_SIM_ACK','AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE',
    'AGRISENSE_ENABLE_M10D_LIFECYCLE_PREVIEW','AGRISENSE_ENABLE_M10E_LIFECYCLE_AUDIT'])
def test_dependency_flag_blocked(c,setup,monkeypatch,flag):
    fill();checkpoint(setup);ack();monkeypatch.delenv(flag)
    assert req(c).status_code==503
    assert not setup['new'].exists()

def test_remote_denied():
    request=Request({'type':'http','method':'POST','path':'/','headers':[],
                     'client':('198.51.100.42',2344)})
    with pytest.raises(HTTPException) as e:_guard(request)
    assert e.value.status_code==403

def test_requires_six_readings(c,setup):
    assert req(c).status_code==409

def test_no_event_not_recorded(c,setup):
    fill();checkpoint(setup)
    r=req(c);assert r.status_code==409
    assert not setup['new'].exists()

@pytest.mark.parametrize('field',['farm_id','plot_id','crop_id','device_id','session_id'])
def test_scope_isolation(c,setup,field):
    fill();checkpoint(setup);ack()
    assert req(c).status_code==200
    other={**SCOPE,field:'another'}
    assert req(c,'/query',scope=other).json()['returned']==0
    assert req(c,'/checkpoint',scope=other).status_code==409

def test_prepared_then_observed_is_append_only(c,setup):
    fill();checkpoint(setup)
    rows,seq=scoped_store.snapshot_for_inference(ScopeKey(**SCOPE))
    prepared=ack_registry.prepare(SCOPE,'n1',rows,seq)
    first=req(c);assert first.status_code==200
    assert first.json()['lifecycle_phase']=='awaiting_noop_ack'
    rec=ack_registry.query(SCOPE,'n1')
    ack_registry.acknowledge(SCOPE,'n1',sequence=seq,sha256=rec['snapshot_sha256'],
        receipt_token=prepared['receipt_token'],outcome='noop_acknowledged',
        source='local_simulator_fixture',readings=rows,current_sequence=seq)
    assert req(c).json()['lifecycle_phase']=='noop_observed'
    phases=[r['lifecycle_phase'] for r in req(c,'/query').json()['traces']]
    assert phases==['noop_observed','awaiting_noop_ack']

def test_out_of_cadence_six_required_after_reset(c,setup):
    fill();checkpoint(setup);ack();assert req(c).status_code==200
    scoped_store.ingest(scope=ScopeKey(**SCOPE),event_id='later',sequence=6,
        timestamp=datetime.now(timezone.utc)+timedelta(seconds=1),
        features={k:25.0 for k in SELECTED_FEATURES})
    assert req(c).status_code==409
    assert req(c,'/query').json()['returned']==1

def test_incompatible_snapshot_sha_rejected_even_if_sequence_matches(setup):
    now=datetime.now(timezone.utc)-timedelta(minutes=25)
    rows=[{'timestamp':now+timedelta(minutes=i*5),'Tair':23.0} for i in range(6)]
    lifecycle=project_lifecycle(scope=SCOPE,event_id='n1',readings=rows,sequence=5,ack_record=None)
    lifecycle['lifecycle_phase']='awaiting_noop_ack';lifecycle['ack_state']='prepared'
    lifecycle['ack_matches_current_snapshot']=True
    with pytest.raises(AuditRejected,match='matching_m10a_checkpoint_required'):
        record_trace(setup['new'],scope=SCOPE,event_id='n1',lifecycle=lifecycle,
                     checkpoint={'snapshot_sequence':5,'snapshot_sha256':'0'*64})

@pytest.mark.parametrize('field,value',[('irrigation_authorized',True),('physical_command_sent',True),
    ('simulation_command_sent',True),('real_simulator_executed',True),
    ('raw_readings_persisted',True),('agronomic_decision','irrigate'),
    ('decision_history_status','recorded'),('lifecycle_state_persisted',True),
    ('model_inference_performed',True)])
def test_unsafe_projection_rejected(setup,field,value):
    now=datetime.now(timezone.utc)-timedelta(minutes=25)
    rows=[{'timestamp':now+timedelta(minutes=i*5),'Tair':23.0} for i in range(6)]
    p=project_lifecycle(scope=SCOPE,event_id='n1',readings=rows,sequence=5,ack_record=None)
    p.update({'lifecycle_phase':'awaiting_noop_ack','ack_state':'prepared','ack_matches_current_snapshot':True})
    cp={'snapshot_sequence':5,'snapshot_sha256':p['snapshot_sha256']}
    p[field]=value
    with pytest.raises(AuditRejected,match='unsafe_lifecycle'):
        record_trace(setup['new'],scope=SCOPE,event_id='n1',lifecycle=p,checkpoint=cp)
    assert not setup['new'].exists()

@pytest.mark.parametrize('field,value',[('lifecycle_phase','irrigation_approved'),
    ('ack_state','pump_enabled'),('ack_matches_current_snapshot',False)])
def test_invalid_phase_or_correlated_state_rejected(setup,field,value):
    now=datetime.now(timezone.utc)-timedelta(minutes=25)
    rows=[{'timestamp':now+timedelta(minutes=i*5),'Tair':23.0} for i in range(6)]
    p=project_lifecycle(scope=SCOPE,event_id='n1',readings=rows,sequence=5,ack_record=None)
    p.update({'lifecycle_phase':'awaiting_noop_ack','ack_state':'prepared','ack_matches_current_snapshot':True})
    cp={'snapshot_sequence':5,'snapshot_sha256':p['snapshot_sha256']}
    p[field]=value
    with pytest.raises(AuditRejected): record_trace(setup['new'],scope=SCOPE,event_id='n1',lifecycle=p,checkpoint=cp)

def test_safe_path_requires_exact_stage_folder(setup,tmp_path):
    assert safe_audit_path(str(setup['new']))==setup['new']
    for path in (tmp_path/'unsafe.sqlite3', setup['root']/'M10A_SCOPED_HISTORY'/'lifecycle_audit_m10e.sqlite3'):
        with pytest.raises(AuditRejected):safe_audit_path(str(path))

def test_query_limit_validation(setup):
    for limit in (0,101,True,1.5,'20'):
        with pytest.raises(AuditRejected): query_traces(setup['new'],scope=SCOPE,limit=limit)

def test_no_secrets_or_hardware_access_imported():
    import services.lifecycle_audit_m10e as mod
    import api.scoped_lifecycle_audit_m10e as api
    for name in ('requests','subprocess','iot_adapter','model_registry','weather_service'):
        assert not hasattr(mod,name) and not hasattr(api,name)
