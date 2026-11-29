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
