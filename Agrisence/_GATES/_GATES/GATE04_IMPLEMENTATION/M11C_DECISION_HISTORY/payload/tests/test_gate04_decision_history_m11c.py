"""M11C: actual append-only advisory DecisionBundle metadata, not agronomic clearance."""
from __future__ import annotations

import io
import json
import sqlite3
from copy import deepcopy
from pathlib import Path

import pytest

from services.decision_history_m11c import (
    DecisionHistoryRejected,project_metadata,record_advisory,query_advisories,safe_db_path,
)

RUNTIME=(Path(__file__).resolve().parents[1]/'config'/'model_config.json').exists()


def scope(crop='tomato',farm='farm1',session='session1'):
    return {'farm_id':farm,'plot_id':'plot1','crop_id':crop,
            'device_id':'device1','session_id':session}


def bundle(crop='tomato',scenario='monitor_existing_crop',image=False,**kw):
    if scenario=='recommend_crop': crop=None
    s=scope(crop or 'discovery')
    d={'interface': ('gate04_m11b_scoped_image_journey_bundle_v1' if image else
                     'gate04_m11a_scoped_six_journey_bundle_v1'),
       'schema_version':'m11b.1' if image else 'm11a.1',
       'scope':s,'environment':'greenhouse','scenario':scenario,'crop':crop,
       'source_workflow':'unified_v1','status':'completed_with_limits',
       'weather_status':'completed','scoped_climate_status':'not_requested',
       'scoped_snapshot_sequence':None,
       'rules':{'rule1':{'status':'suitable'}, 'rule2':None,
                'rule3':None,'rule4':None,'rule5':{'status':'insufficient_data'} if image else None},
       'missing':['soil_optional_not_supplied'],
       'issues':[{'code':'independent_environment_review_required','reason':'Do not store this text'}],
       'conflicts':[],
       'safety':{'planting_authorized':False,'irrigation_authorized':False,
                 'physical_command_sent':False,'simulation_command_sent':False,
                 'hardware_used':False,'decision_persisted':False,
                 'real_simulator_executed':False,'disease_treatment_authorized':False},
       'disease_monitoring':{'prediction':{'predicted_class':'SECRET_DISEASE_LABEL'},
                             'rule_5':{'details':{'management_plan':{'pesticide':'NO'}}}},
       'weather_context':{'provider':'secret','longitude':31.12345678,
                          'weather':{'temperature':31.1111}},
       'soil_monitoring':{'features':{'ph':6.11,'ec':1000}},
       'receipt_token':'TEST_SECRET_TOKEN', 'image_bytes':'DO_NOT_STORE',
       'commands':{'pump_on':True},
    }
    d.update(kw)
    return d


def db(tmp_path):
    d=tmp_path/'STEP07_ACTIVE'/'_GATES'/'GATE04_IMPLEMENTATION'/'M11C_DECISION_HISTORY'
    d.mkdir(parents=True)
    return d/'decision_history_m11c.sqlite3'


def test_defaults_to_no_db_before_explicit_record(tmp_path):
    path=db(tmp_path)
    assert not path.exists()
    assert query_advisories(path,scope())['records']==[]
    assert not path.exists()


def test_whitelist_never_stores_sensitive_data_or_claims(tmp_path):
    path=db(tmp_path)
    b=bundle(image=True)
    result=record_advisory(path,'event1',b)
    assert result['status']=='recorded' and result['database_checkpoint_written']
    r=query_advisories(path,scope())
    assert r['returned']==1
    assert r['records'][0]['summary']['rule_statuses']['rule5']=='insufficient_data'
    assert r['records'][0]['summary']['decision_kind']=='software_advisory_only'
    assert not r['records'][0]['summary']['agronomic_field_approved']
    raw=path.read_bytes()
    for secret in (b'TEST_SECRET_TOKEN',b'DO_NOT_STORE',b'SECRET_DISEASE_LABEL',
                   b'pump_on',b'pesticide',b'31.12345678',b'31.1111',b'6.11',b'Do not store this text'):
        assert secret not in raw


def test_deduplicates_and_refuses_conflicting_event(tmp_path):
    path=db(tmp_path)
    first=record_advisory(path,'event1',bundle())
    again=record_advisory(path,'event1',bundle())
    assert again['status']=='already_recorded' and first['decision_hash']==again['decision_hash']
    changed=bundle();changed['weather_status']='unavailable'
    with pytest.raises(DecisionHistoryRejected,match='m11c_conflicting_event_id'):
        record_advisory(path,'event1',changed)
    assert query_advisories(path,scope())['returned']==1


def test_exact_five_part_scope_and_event_isolation(tmp_path):
    path=db(tmp_path)
    cases=[bundle(),bundle(scope=scope(farm='otherFarm')),
           bundle(scope=scope(session='otherSession')),
           bundle(scope=scope(crop='cucumber'),crop='cucumber')]
    for row in cases:record_advisory(path,'sameEvent',row)
    assert query_advisories(path,scope())['returned']==1
    assert query_advisories(path,scope(farm='otherFarm'))['returned']==1
    assert query_advisories(path,scope(session='otherSession'))['returned']==1
    assert query_advisories(path,scope(crop='cucumber'))['returned']==1


@pytest.mark.parametrize('bad',[
    'not-object','wrong-interface','wrong-schema','unsafe','unauthorized-irrigation',
    'wrong-scope','bad-scope','bad-weather','bad-rule','bad-rule-status',
    'bad-issue-code','too-many-issues','bad-conflict','bad-missing','bad-snapshot',
    'wrong-climate-sequence','disease-preplant','wrong-discovery','bad-source',
    'bad-status','unsafe-missing-key'
])
def test_rejects_invalid_or_untrusted_bundle(bad):
    d=bundle()
    if bad=='not-object':d='invalid'
    elif bad=='wrong-interface':d['interface']='fake'
    elif bad=='wrong-schema':d['schema_version']='v9'
    elif bad=='unsafe':d['safety']['physical_command_sent']=True
    elif bad=='unauthorized-irrigation':d['safety']['irrigation_authorized']=True
    elif bad=='wrong-scope':d['crop']='cucumber'
    elif bad=='bad-scope':d['scope']['session_id']='../unsafe'
    elif bad=='bad-weather':d['weather_status']='contains spaces and sensitive stuff'
    elif bad=='bad-rule':d['rules']['rule6']={}
    elif bad=='bad-rule-status':d['rules']['rule1']['status']='INVALID WITH SPACES'
    elif bad=='bad-issue-code':d['issues']=[{'code':'username@example.com'}]
    elif bad=='too-many-issues':d['issues']=[{'code':f'issue{i}'} for i in range(42)]
    elif bad=='bad-conflict':d['conflicts']=[{'code':None}]
    elif bad=='bad-missing':d['missing']=[{'bad':'object'}]
    elif bad=='bad-snapshot':d['scoped_snapshot_sequence']=-1
    elif bad=='wrong-climate-sequence':d['scoped_snapshot_sequence']=6;d['environment']='open_field'
    elif bad=='disease-preplant':d['schema_version']='m11b.1';d['interface']='gate04_m11b_scoped_image_journey_bundle_v1';d['scenario']='plant_selected_crop'
    elif bad=='wrong-discovery':d['scenario']='recommend_crop';d['crop']=None
    elif bad=='bad-source':d['source_workflow']='../../secret'
    elif bad=='bad-status':d['status']='approved'
    elif bad=='unsafe-missing-key':d['safety'].pop('hardware_used')
    with pytest.raises((DecisionHistoryRejected,ValueError)):
        project_metadata(d)


@pytest.mark.parametrize('event',('', '../bad', 'bad with whitespace', '\\unsafe','x'*65, None))
def test_rejects_unsafe_event_id(tmp_path,event):
    path=db(tmp_path)
    with pytest.raises(DecisionHistoryRejected):record_advisory(path,event,bundle())
    assert not path.exists()


def test_path_must_be_explicit_and_within_new_gate_folder(tmp_path):
    path=db(tmp_path)
    assert safe_db_path(str(path))==path
    for raw in (None,'',str(tmp_path/'database.sqlite3'),str(tmp_path/'decision_history_m11c.sqlite3'),
                str(path.parent.parent/'decision_history_m11c.sqlite3')):
        with pytest.raises(DecisionHistoryRejected):safe_db_path(raw)


def test_sqlite_handles_closed_on_success_and_error(tmp_path):
    path=db(tmp_path)
    record_advisory(path,'event1',bundle())
    changed=bundle();changed['status']='blocked'
    with pytest.raises(DecisionHistoryRejected):record_advisory(path,'event1',changed)
    assert query_advisories(path,scope())['returned']==1
    path.unlink()  # Windows raises WinError32 here if connections leak
    assert not path.exists()


def test_database_detects_tampering(tmp_path):
    path=db(tmp_path);record_advisory(path,'event1',bundle())
    with sqlite3.connect(path) as conn:
        conn.execute("UPDATE decision_records SET summary_json='{}'")
    with pytest.raises(DecisionHistoryRejected,match='m11c_integrity_error'):
        query_advisories(path,scope())


def test_limits_cannot_be_bypassed_with_bool(tmp_path):
    path=db(tmp_path)
    for limit in (0,51,True,False,-1,3.2):
        with pytest.raises(DecisionHistoryRejected):query_advisories(path,scope(),limit)


def test_sequence_is_metadata_not_proof_of_source_checkpoint():
    d=bundle(scoped_snapshot_sequence=6,scoped_climate_status='completed_with_limits')
    summary=project_metadata(d)
    assert summary['scoped_sequence_reported']==6 and summary['snapshot_checkpoint_verified'] is False


@pytest.mark.skipif(not RUNTIME,reason='Full app model registry exists only on user Windows runtime')
def test_http_guard_default_off_and_record_json_is_server_generated(monkeypatch,tmp_path):
    from fastapi.testclient import TestClient
    from api.app import app
    import api.scoped_decision_history_m11c as api_m11c
    path=db(tmp_path)
    monkeypatch.setenv('AGRISENSE_M11C_DB_PATH',str(path))
    monkeypatch.setenv('AGRISENSE_ENABLE_DEV_SCOPED_V2','1')
    monkeypatch.setenv('AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE','1')
    monkeypatch.delenv('AGRISENSE_ENABLE_M11C_DECISION_HISTORY',raising=False)
    payload={'event_id':'one','journey':{'scope':scope(),'workflow':{
        'environment':'greenhouse','scenario':'monitor_existing_crop','crop':'tomato'}}}
    client=TestClient(app)
    r=client.post('/api/v2/history/scoped/decisions/record',json=payload)
    assert r.status_code==503 and not path.exists()
    monkeypatch.setenv('AGRISENSE_ENABLE_M11C_DECISION_HISTORY','1')
    called=[]
    def local_journey(p,request):
        called.append('journey');return bundle()
    monkeypatch.setattr(api_m11c,'scoped_journey_bundle',local_journey)
    invalid=dict(payload);invalid['bundle']=bundle()
    assert client.post('/api/v2/history/scoped/decisions/record',json=invalid).status_code==422
    r=client.post('/api/v2/history/scoped/decisions/record',json=payload)
    assert r.status_code==200,r.text
    assert called==['journey'] and r.json()['status']=='recorded'
    r=client.post('/api/v2/history/scoped/decisions/query',json={'scope':scope()})
    assert r.status_code==200 and r.json()['returned']==1
    path.unlink()


@pytest.mark.skipif(not RUNTIME,reason='Full app model registry exists only on user Windows runtime')
def test_http_image_path_reuses_existing_m11b_once(monkeypatch,tmp_path):
    from fastapi.testclient import TestClient
    from api.app import app
    import api.scoped_decision_history_m11c as api_m11c
    path=db(tmp_path)
    for key in ('AGRISENSE_ENABLE_DEV_SCOPED_V2','AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE',
                'AGRISENSE_ENABLE_M11B_DISEASE_BUNDLE','AGRISENSE_ENABLE_M11C_DECISION_HISTORY'):
        monkeypatch.setenv(key,'1')
    monkeypatch.setenv('AGRISENSE_M11C_DB_PATH',str(path))
    called=[]
    async def local_disease(req,req_json,file):
        called.append(file.filename)
        return bundle(crop='cucumber',image=True)
    monkeypatch.setattr(api_m11c,'scoped_image_decision_bundle',local_disease)
    payload={'event_id':'imageone','journey':{'scope':scope('cucumber'),'workflow':{
        'environment':'open_field','scenario':'monitor_existing_crop','crop':'cucumber'}}}
    r=TestClient(app).post('/api/v2/history/scoped/decisions/record-with-image',
       data={'request_json':json.dumps(payload)},files={'file':('leaf.png',b'fake-bytes','image/png')})
    assert r.status_code==200,r.text
    assert called==['leaf.png']
    assert r.json()['summary']['bundle_version']=='m11b.1'
    assert query_advisories(path,scope('cucumber'))['returned']==1
    path.unlink()
