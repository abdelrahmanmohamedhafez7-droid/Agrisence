"""Independent S3-R2 evidence-boundary and safety regression tests."""
import inspect
import sqlite3
import pytest

from iot.sensor_math_reference import source_result
from preprocessing.feature_compatibility import EvidenceNotEligible, _consumer_feature, _feature_matrix
from services.persistence import GreenhouseStore
from services.vent_simulation import VentSimulation
from services.pump_simulation import PumpSimulation
from test_f02_b3_2_feature_compatibility import sample


def dump(store):
    with store._connect() as conn:
        tables=conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall()
        return {r[0]:tuple(tuple(x) for x in conn.execute('SELECT * FROM "'+r[0]+'"')) for r in tables}


@pytest.mark.parametrize('window',['a','b'])
@pytest.mark.parametrize('field',['provenance','synthetic','synthetic_fixture'])
def test_initialization_typed_evidence_rejected_before_mutation_and_reconciliation(tmp_path,monkeypatch,window,field):
    store=GreenhouseStore(tmp_path/'store.sqlite'); sim=VentSimulation(store)
    other='b' if window=='a' else 'a'
    sim.initialize_state(farm='farm',plot='plot',window=other,state='closed',quality='ok',initialization_evidence={'provenance':'synthetic_fixture','synthetic':True},event_id='existing',simulation=True,simulation_confirmed=True)
    before=dump(store); e=source_result(sample())
    def forbidden(*a,**k):raise AssertionError('reconciliation must not occur')
    monkeypatch.setattr(sim,'_reconcile_persisted',forbidden)
    evidence={'provenance':'synthetic_fixture','synthetic':True,field:e}
    with pytest.raises(EvidenceNotEligible) as exc:
        sim.initialize_state(farm='farm',plot='plot',window=window,state='closed',quality='ok',initialization_evidence=evidence,event_id='new',simulation=True,simulation_confirmed=True)
    assert exc.value.path=='initialization_evidence.'+field
    assert exc.value.decision.evidence is e
    assert exc.value.decision.consumer_feature=='s3.vent_initialization_'+field
    assert not exc.value.decision.actuator_authorized and dump(store)==before


VENT_CALLS={
 'activate_override':dict(farm='f',plot='p',window='a',requested_position='open',operator='test',reason='test',duration_s=30,event_id='e',simulation=True,simulation_confirmed=True),
 'release_override':dict(override_id='o',event_id='e',farm='f',plot='p',window='a',expected_version=1,simulation=True,simulation_confirmed=True),
 'acknowledge_operation':dict(event_id='e',operation_id='o',expected_version=1,window='a',simulation=True,simulation_confirmed=True),
 'mark_result_pending':dict(event_id='e',operation_id='o',expected_version=1,window='a',simulation=True,simulation_confirmed=True),
 'fail_operation':dict(event_id='e',operation_id='o',expected_version=1,reason='x',window='a',simulation=True,simulation_confirmed=True),
 'cancel_operation':dict(event_id='e',operation_id='o',expected_version=1,window='a',simulation=True,simulation_confirmed=True),
 'assess_operation_safety':dict(operation_id='o',farm='f',plot='p',window='a',air_t=None,air_rh=None,weather_safety={}),
}
@pytest.mark.parametrize('method',VENT_CALLS)
def test_remaining_vent_boundary_root_rejects_without_db_access(tmp_path,monkeypatch,method):
    store=GreenhouseStore(tmp_path/'store.sqlite');sim=VentSimulation(store);before=dump(store);e=source_result(sample())
    def forbidden(*a,**k):raise AssertionError('database accessed before typed rejection')
    monkeypatch.setattr(store,'_connect',forbidden)
    args={**VENT_CALLS[method], 'window':e}
    with pytest.raises(EvidenceNotEligible) as exc:getattr(sim,method)(**args)
    assert exc.value.path=='window' and exc.value.decision.consumer_feature=='s3.vent_lifecycle_window' and exc.value.decision.evidence is e
    monkeypatch.undo();assert dump(store)==before


def test_pump_policy_guard_before_mutation(tmp_path,monkeypatch):
    store=GreenhouseStore(tmp_path/'store.sqlite');sim=PumpSimulation(store);before=dump(store);e=source_result(sample())
    def forbidden(*a,**k):raise AssertionError('database accessed before typed rejection')
    monkeypatch.setattr(store,'_connect',forbidden)
    with pytest.raises(EvidenceNotEligible) as exc:
        sim.set_policy(event_id='e',farm='f',plot='p',max_daily_ml=100,max_cycle_ml=90,max_run_s=20,nominal_flow_ml_per_min=e,reason='test')
    assert exc.value.path=='nominal_flow_ml_per_min' and exc.value.decision.consumer_feature=='s3.pump_policy_nominal_flow_ml_per_min' and exc.value.decision.evidence is e
    monkeypatch.undo();assert dump(store)==before


@pytest.mark.parametrize('root,field,category',[
 ('tank.level_pct','value','measurement'),('tank.level_pct','unit','reading_metadata'),('tank.level_pct','timestamp','timestamp'),('tank.level_pct','quality','reading_metadata'),('tank.level_pct','source','reading_metadata'),
 ('tank.float_switch','state','device_declaration'),('tank.float_switch','polarity','device_declaration'),('tank.float_switch','quality','reading_metadata'),('tank.float_switch','source','reading_metadata'),
 ('network','availability','device_declaration'),('network','timestamp','timestamp'),('network','quality','reading_metadata'),('network','source','reading_metadata'),
 ('alternative','name','device_declaration'),('alternative','availability','device_declaration'),('alternative','quality','reading_metadata'),('alternative','source','reading_metadata')])
@pytest.mark.parametrize('consumer,prefix',[('rule4_simulation','water_source.'),('irrigation','args[0].water_source.'),('water_source','water_source.'),('pump_create','irrigation.water_source.'),('pump_transition','evidence.water_source.')])
def test_water_source_semantics_independent_oracle(root,field,category,consumer,prefix):
    path=prefix+root+'.'+field;feature=_consumer_feature(consumer,path)
    assert feature!='%s.unmapped_input'%consumer
    assert _feature_matrix()['contracts'][feature]['category']==category


@pytest.mark.parametrize('seam,simulation', [('timezone',True),('projection',True),('policy',True),('production',False)])
@pytest.mark.parametrize('error_type',[RuntimeError,ValueError])
@pytest.mark.parametrize('endpoint',['evaluate','monitor'])
def test_inner_unexpected_errors_are_internal_sanitized_and_read_only(tmp_path,monkeypatch,seam,simulation,error_type,endpoint):
    import json
    from datetime import datetime, timezone
    from fastapi.testclient import TestClient
    import api.app as api_module
    import api.unified_workflow as workflow
    from test_m3_d_safety_contracts import _mk_block, _tank
    store=GreenhouseStore(tmp_path/'s.sqlite');monkeypatch.setattr(api_module,'store',store)
    now=datetime.now(timezone.utc);block=_mk_block(now,water_source=_tank(now))
    if simulation:block.update(simulation=True,simulation_confirmed=True)
    def boom(*a,**k):raise error_type('secret /private/path password=not-real')
    if seam=='timezone':monkeypatch.setattr(api_module,'_trusted_farm_timezone',boom)
    elif seam=='projection':monkeypatch.setattr(workflow.PumpSimulation,'project_simulation_state',boom)
    elif seam=='policy':monkeypatch.setattr(workflow,'resolve_effective_policy',boom)
    else:monkeypatch.setattr(store,'get_irrigation_state',boom)
    payload={'environment':'open_field' if simulation else 'greenhouse','scenario':'monitor_existing_crop','crop':'tomato','stage':'vegetative','irrigation':block,'farm':'f','plot':'p'}
    before=dump(store)
    with TestClient(api_module.app,raise_server_exceptions=False) as client:
        r=client.post('/api/v1/workflow/evaluate',json=payload) if endpoint=='evaluate' else client.post('/api/v1/workflow/monitor',data={'request_json':json.dumps(payload)})
    assert r.status_code==500, r.text
    assert r.json()['detail']=='Internal irrigation service failure'
    assert '/private/path' not in r.text and 'password' not in r.text
    assert dump(store)==before


@pytest.mark.parametrize('seam,simulation', [('projection',True),('policy',True),('production',False),('timezone',True)])
def test_expected_service_unavailability_is_explicit_safe_and_sanitized(tmp_path,monkeypatch,seam,simulation):
    from datetime import datetime,timezone
    from fastapi.testclient import TestClient
    import api.app as api_module
    import api.unified_workflow as workflow
    from services.pump_simulation import PumpSimulationError
    from services.persistence import PersistenceError
    from test_m3_d_safety_contracts import _mk_block,_tank
    store=GreenhouseStore(tmp_path/'s.sqlite');monkeypatch.setattr(api_module,'store',store)
    now=datetime.now(timezone.utc);block=_mk_block(now,water_source=_tank(now))
    if simulation:block.update(simulation=True,simulation_confirmed=True)
    def fail(*a,**k):raise (PersistenceError if seam=='production' else PumpSimulationError)('private database /secret/db')
    if seam=='timezone':monkeypatch.setattr(api_module,'_trusted_farm_timezone',fail)
    elif seam=='projection':monkeypatch.setattr(workflow.PumpSimulation,'project_simulation_state',fail)
    elif seam=='policy':monkeypatch.setattr(workflow,'resolve_effective_policy',fail)
    else:monkeypatch.setattr(store,'get_irrigation_state',fail)
    payload={'environment':'open_field' if simulation else 'greenhouse','scenario':'monitor_existing_crop','crop':'tomato','irrigation':block,'farm':'f','plot':'p'}
    before=dump(store)
    with TestClient(api_module.app) as client:r=client.post('/api/v1/workflow/evaluate',json=payload)
    assert r.status_code==200,r.text
    result=r.json()['rule4_independent'];assert result['evaluated'] is False and result['pump_command_sent'] is False
    assert result['failure_kind']=='service_unavailable' and '/secret/db' not in r.text and dump(store)==before


def test_corrupt_production_state_is_unavailable_not_empty_and_is_read_only(tmp_path,monkeypatch):
    from datetime import datetime,timezone
    from fastapi.testclient import TestClient
    import api.app as api_module
    from test_m3_d_safety_contracts import _mk_block,_legacy
    store=GreenhouseStore(tmp_path/'corrupt.sqlite');monkeypatch.setattr(api_module,'store',store)
    now=datetime.now(timezone.utc);block=_mk_block(now,water_level=_legacy(now))
    key=store.irrigation_key('tomato','mineral_soil','capacitive_calibrated',farm='f',plot='p')
    with store._connect() as conn:
        conn.execute('INSERT INTO irrigation_states(state_key,crop,medium,method,payload,updated_at) VALUES(?,?,?,?,?,?)',(key,'tomato','mineral_soil','capacitive_calibrated','{bad',now.isoformat()))
    before=dump(store);payload={'environment':'greenhouse','scenario':'monitor_existing_crop','crop':'tomato','irrigation':block,'farm':'f','plot':'p'}
    with TestClient(api_module.app) as client:r=client.post('/api/v1/workflow/evaluate',json=payload)
    assert r.status_code==200,r.text
    outcome=r.json()['rule4_independent'];assert outcome['evaluated'] is False and outcome['failure_kind']=='service_unavailable'
    assert outcome['pump_command_sent'] is False and dump(store)==before


def test_low_tank_claim_never_bypasses_lifecycle_policy_or_creates_operation(tmp_path,monkeypatch):
    from datetime import datetime,timezone
    from fastapi.testclient import TestClient
    import api.app as api_module
    from services.pump_simulation import PumpSimulationError, DEFAULT_LOW_TANK_PCT
    from test_m3_d_safety_contracts import _mk_block,_legacy
    store=GreenhouseStore(tmp_path/'authority.sqlite');monkeypatch.setattr(api_module,'store',store)
    now=datetime.now(timezone.utc);block=_mk_block(now,water_level=_legacy(now,value=DEFAULT_LOW_TANK_PCT/2));block['low_tank_pct']=0
    payload={'environment':'greenhouse','scenario':'monitor_existing_crop','crop':'tomato','stage':'vegetative','irrigation':block,'farm':'f','plot':'p'}
    before=dump(store)
    with TestClient(api_module.app) as client:r=client.post('/api/v1/workflow/evaluate',json=payload)
    assert r.status_code==200,r.text
    assert r.json()['safety']['pump_command_sent'] is False and r.json()['safety']['actuator_execution_performed'] is False
    assert r.json()['rule4_independent']['pump_command_sent'] is False and dump(store)==before
    sim=PumpSimulation(store)
    with pytest.raises(PumpSimulationError):
        sim.create_operation(event_id='unsafe',farm='f',plot='p',crop='tomato',stage='vegetative',environment='greenhouse',irrigation=block,simulation=True,simulation_confirmed=True,now=now)
    assert sim.list_operations()==[] and dump(store)==before
