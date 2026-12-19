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
    from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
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
        # GC-G06-S02 CP00: /api/v1/workflow/evaluate now requires a verified session,
    # a held workflow:evaluate permission and an authorized farm/plot scope. These
    # callers were anonymous only because the route was unclassified; the session is
    # the boundary, not a test convenience.
    from tests.g01_test_support import authenticated_client as TestClient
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
        # GC-G06-S02 CP00: /api/v1/workflow/evaluate now requires a verified session,
    # a held workflow:evaluate permission and an authorized farm/plot scope. These
    # callers were anonymous only because the route was unclassified; the session is
    # the boundary, not a test convenience.
    from tests.g01_test_support import authenticated_client as TestClient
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
        # GC-G06-S02 CP00: /api/v1/workflow/evaluate now requires a verified session,
    # a held workflow:evaluate permission and an authorized farm/plot scope. These
    # callers were anonymous only because the route was unclassified; the session is
    # the boundary, not a test convenience.
    from tests.g01_test_support import authenticated_client as TestClient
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


def test_real_calibrated_counter_to_s3_consumers_never_becomes_delivery(tmp_path):
    from dataclasses import replace
    from datetime import timedelta
    import iot.sensor_math_reference as m
    import api.unified_workflow as workflow
    from services.rule4_simulation import simulation_irrigation_decision
    from test_f02_b3_1_r1_math import source,T,P
    start=source('flow_pulses',98,'count',sensor='YF-unverified',method='counter',time=T)
    end=replace(start,value=2,observed_at=T+timedelta(seconds=60))
    a,b=m.CounterObservation(start,'synthetic-boot'),m.CounterObservation(end,'synthetic-boot')
    pulses=m.counter_delta(a,b,modulus=100,classification='confirmed_single_wrap',classification_evidence='synthetic observation')
    cal=m.FlowCalibration(P,200,0,1000,'synthetic only','synthetic')
    volume,rate=m.flow_measurement(pulses,interval_start=T,interval_end=end.observed_at,boot_id='synthetic-boot',calibration=cal)
    assert pulses.value==4 and volume.value==pytest.approx(20) and rate.value==pytest.approx(20)
    assert (volume.kind,volume.unit,rate.kind,rate.unit)==('water_volume','mL','water_flow','mL/min')
    store=GreenhouseStore(tmp_path/'s.sqlite');sim=PumpSimulation(store);before=dump(store)
    for e in (pulses,volume,rate):
        calls=[(lambda: simulation_irrigation_decision('tomato','vegetative','soil',None,None,{}, {},method='capacitive_calibrated',actual_flow_ml=e),'actual_flow_ml','rule4.actual_flow_ml'),
          (lambda: sim.transition('missing',event_type='confirm',event_id='evt',expected_version=1,evidence={'delivered_ml':e},simulation=True,simulation_confirmed=True),'evidence.delivered_ml','rule4.actual_flow_ml'),
          (lambda: sim.create_operation(event_id='evt',farm='f',plot='p',crop='tomato',stage='vegetative',environment='greenhouse',irrigation={'dose':{'flow_ml_per_min':e}},simulation=True,simulation_confirmed=True),'irrigation.dose.flow_ml_per_min','rule4.dose_flow_ml_per_min')]
        for call,path,feature in calls:
            with pytest.raises(EvidenceNotEligible) as exc:call()
            assert exc.value.path==path and exc.value.decision.consumer_feature==feature and exc.value.decision.evidence is e
            assert not exc.value.decision.actuator_authorized and not exc.value.decision.physical_model_eligible
    assert dump(store)==before and sim.list_operations()==[]
    for bad in (dict(classification='reset',classification_evidence='synthetic'),dict(classification='no_wrap',classification_evidence='synthetic')):
        with pytest.raises(m.MeasurementRejected):m.counter_delta(a,b,modulus=100,**bad)
    with pytest.raises(m.MeasurementRejected):m.counter_delta(a,replace(b,boot_id='other'),modulus=100,classification='confirmed_single_wrap',classification_evidence='synthetic')
    with pytest.raises(m.MeasurementRejected):m.flow_measurement(pulses,interval_start=T,interval_end=T,boot_id='synthetic-boot',calibration=cal)
    with pytest.raises(m.MeasurementRejected):m.FlowCalibration(P,0,0,1000,'synthetic','synthetic')
    bad_source=replace(end,quality='fault')
    bad_pulses=m.counter_delta(a,m.CounterObservation(bad_source,'synthetic-boot'),modulus=100,classification='confirmed_single_wrap',classification_evidence='synthetic')
    bad_volume,_=m.flow_measurement(bad_pulses,interval_start=T,interval_end=end.observed_at,boot_id='synthetic-boot',calibration=cal)
    with pytest.raises(EvidenceNotEligible) as exc:simulation_irrigation_decision('tomato','vegetative','soil',None,None,{}, {},method='capacitive_calibrated',actual_flow_ml=bad_volume)
    assert exc.value.decision.evidence is bad_volume and 'invalid_quality' in exc.value.decision.reasons


@pytest.mark.parametrize('low,high,quality,commissioned,expected',[(False,False,'ok',True,'below_low'),(True,False,'ok',True,'between_levels'),(True,True,'ok',True,'above_high'),(False,True,'ok',True,'contradiction'),(None,False,'ok',True,'missing'),(True,True,'fault',True,'fault_or_unknown'),(True,True,'ok',False,'uncommissioned')])
def test_actual_two_float_result_is_never_continuous_tank_or_authority(low,high,quality,commissioned,expected):
    import iot.sensor_math_reference as m
    from test_f02_b3_1_r1_math import source
    from services.rule4_simulation import simulation_irrigation_decision
    from rules.rule4_dynamic import _tank_state
    from test_f02_b3_1_r1_math import T
    l=source('float_switch',low,'boolean',channel='low',sensor='float',method='switch',location='tank',quality=quality)
    h=source('float_switch',high,'boolean',channel='high',sensor='float',method='switch',location='tank')
    result=m.interpret_tank(l,h,m.SwitchConfiguration(True,True,commissioned,'tank',1,'synthetic fixture'))
    assert result.value==expected and result.unit=='discrete_state' and _tank_state(result,T,600,'%')[0]=='unknown'
    with pytest.raises(EvidenceNotEligible) as exc:simulation_irrigation_decision('tomato','vegetative','soil',None,result,{}, {},method='capacitive_calibrated')
    assert exc.value.decision.evidence is result and exc.value.decision.consumer_feature=='rule4.water_level' and not exc.value.decision.actuator_authorized


# The actual greenhouse journey shares the existing cycle fixture and predictor.
from test_m3_e_climate_cycle_vent import cycle_env


@pytest.mark.parametrize('level',[80.0,5.0])
def test_open_field_monitoring_independent_irrigation_unsafe_water_and_no_mutation(tmp_path,monkeypatch,level):
    from datetime import datetime,timezone
        # GC-G06-S02 CP00: /api/v1/workflow/evaluate now requires a verified session,
    # a held workflow:evaluate permission and an authorized farm/plot scope. These
    # callers were anonymous only because the route was unclassified; the session is
    # the boundary, not a test convenience.
    from tests.g01_test_support import authenticated_client as TestClient
    import api.app as api_module
    from test_m3_d_safety_contracts import _mk_block,_tank
    store=GreenhouseStore(tmp_path/'journey.sqlite');monkeypatch.setattr(api_module,'store',store)
    now=datetime.now(timezone.utc);block=_mk_block(now,water_source=_tank(now,value=level));block.update(simulation=True,simulation_confirmed=True)
    payload={'environment':'open_field','scenario':'monitor_existing_crop','crop':'tomato','farm':'f','plot':'p','irrigation':block}
    before=dump(store)
    with TestClient(api_module.app) as client:r=client.post('/api/v1/workflow/evaluate',json=payload)
    assert r.status_code==200,r.text
    b=r.json();irrigation=b['rule4_independent'];assert irrigation['independent_of_climate_model'] is True and not irrigation['pump_command_sent']
    assert b['ventilation']['status']=='not_applicable' and b['disease_monitoring']['status']=='awaiting_leaf_image'
    assert not b['safety']['actuator_execution_performed'] and not b['safety']['pump_command_sent'] and dump(store)==before
    if level<20: assert (irrigation.get('details') or {}).get('decision')!='irrigate_recommended'


@pytest.mark.parametrize('condition',['missing_weather','foreign_weather','missing_position'])
def test_greenhouse_monitoring_unsafe_vent_is_independent_and_read_only(cycle_env,condition):
    from test_m3_e_climate_cycle_vent import _buffer,_initialize,_evidence,FARM,PLOT
    from test_m3_d_safety_contracts import _mk_block,_legacy
    env=cycle_env;_buffer(env)
    if condition!='missing_position':_initialize(env,'a')
    ev=_evidence(env)
    if condition=='missing_weather':ev.pop('weather_safety')
    if condition=='foreign_weather':ev['weather_safety']['scope']['plot']='other'
    # Missing weather is represented by omitted whole safety context; schemas
    # reject an incomplete supplied object before the climate cycle.
    context={} if condition=='missing_weather' else {'ventilation_safety':ev}
    block=_mk_block(env.now,water_level=_legacy(env.now));block.update(simulation=True,simulation_confirmed=True)
    payload={'environment':'greenhouse','scenario':'monitor_existing_crop','crop':'tomato','stage':'vegetative','farm':FARM,'plot':PLOT,'run_climate_cycle':True,'climate_context':context,'irrigation':block}
    before=dump(env.store);r=env.client.post('/api/v1/workflow/evaluate',json=payload)
    assert r.status_code==200,r.text
    b=r.json();assert b['rule4_independent']['evaluated'] is True and not b['rule4_independent']['pump_command_sent']
    vent=b['ventilation'];assert vent['decision']['authorized_movement'] is None and vent['command'] is None and not vent['executed']
    assert b['disease_monitoring']['status']=='awaiting_leaf_image' and not b['safety']['actuator_execution_performed'] and dump(env.store)==before


# Independently transcribed actual keyword roots; guards precede all conversion,
# fingerprints, reads, reconciliation and mutation for each listed boundary.
VENT_SIGNATURES={
 'initialize_state':('farm','plot','state','quality','initialization_evidence','event_id','simulation','simulation_confirmed','window','now'),
 'create_operation':('event_id','farm','plot','crop','stage','environment','air_t','air_rh','outside_t','outside_rh','weather_safety','desired_state','window','manual_override_id','now','simulation','simulation_confirmed'),
 'activate_override':('farm','plot','window','requested_position','operator','reason','duration_s','event_id','now','simulation','simulation_confirmed'),
 'release_override':('override_id','event_id','farm','plot','window','expected_version','now','operator','simulation','simulation_confirmed'),
 'acknowledge_operation':('event_id','operation_id','farm','plot','expected_version','simulation','simulation_confirmed','window','now'),
 'start_operation':('event_id','operation_id','farm','plot','expected_version','air_t','air_rh','outside_t','outside_rh','weather_safety','simulation','simulation_confirmed','window','now'),
 'mark_result_pending':('event_id','operation_id','farm','plot','expected_version','simulation','simulation_confirmed','window','now'),
 'confirm_result':('event_id','operation_id','farm','plot','expected_version','reported_state','reported_quality','evidence_timestamp','provenance','simulation','simulation_confirmed','window','now'),
 'fail_operation':('event_id','operation_id','farm','plot','expected_version','reason','evidence','simulation','simulation_confirmed','window','now'),
 'cancel_operation':('event_id','operation_id','farm','plot','expected_version','reason','simulation','simulation_confirmed','window','now'),
 'assess_operation_safety':('operation_id','farm','plot','window','air_t','air_rh','outside_t','outside_rh','weather_safety','now'),
}


def test_independent_vent_lifecycle_signatures_and_ledger_entry_points():
    matrix=_feature_matrix()
    for method,expected in VENT_SIGNATURES.items():
        assert tuple(inspect.signature(getattr(VentSimulation,method)).parameters)[1:]==expected
        for name in expected:
            feature=_consumer_feature('vent_lifecycle',name)
            assert feature!='vent_lifecycle.unmapped_input',(method,name)
            rows=[row for row in matrix['s3_contract_coverage'] if row['consumer']=='vent_lifecycle' and __import__('re').fullmatch(row['path_pattern'],name)]
            assert len(rows)==1 and 'services.vent_simulation.VentSimulation.'+method in rows[0]['actual_entry_points']


@pytest.mark.parametrize('method,field',[(m,f) for m,fields in VENT_SIGNATURES.items() for f in fields])
def test_each_lifecycle_parameter_rejects_typed_without_db_access(tmp_path,monkeypatch,method,field):
    store=GreenhouseStore(tmp_path/'params.sqlite');sim=VentSimulation(store);e=source_result(sample())
    def forbidden(*a,**k):raise AssertionError('database touched before typed evidence rejection')
    monkeypatch.setattr(store,'_connect',forbidden)
    signature=inspect.signature(getattr(sim,method));kwargs={name:None for name,p in signature.parameters.items() if p.default is inspect.Parameter.empty}
    kwargs[field]=e
    with pytest.raises(EvidenceNotEligible) as ex:getattr(sim,method)(**kwargs)
    assert ex.value.path==field and ex.value.decision.evidence is e and ex.value.decision.consumer_feature!='vent_lifecycle.unmapped_input'


def test_metadata_omission_mutation_is_caught_at_real_consumer(monkeypatch):
    import textwrap
    import preprocessing.feature_compatibility as compat
    from rules.common import Reading
    from services.rule4_simulation import simulation_irrigation_decision
    e=source_result(sample()); reading=Reading(20,'%VWC',quality=e)
    def call():return simulation_irrigation_decision('tomato','vegetative','soil',reading,None,{}, {},method='capacitive_calibrated')
    def oracle():
        with pytest.raises(EvidenceNotEligible) as exc:call()
        assert exc.value.path=='moisture.quality' and exc.value.decision.evidence is e
    oracle()
    source=textwrap.dedent(inspect.getsource(compat.guard_consumer_evidence))
    needle="for field in ('unit', 'timestamp', 'method', 'quality', 'source'):"
    assert source.count(needle)==1
    namespace=dict(vars(compat));exec(compile(source.replace(needle,"for field in ('unit', 'timestamp', 'method', 'source'):",1),'<mutation>','exec'),namespace)
    mutated=namespace['guard_consumer_evidence']
    class EscapedGuard(Exception):pass
    def wrapped(*a,**k):mutated(*a,**k);raise EscapedGuard('typed quality escaped')
    monkeypatch.setattr(compat,'guard_consumer_evidence',wrapped)
    with pytest.raises(EscapedGuard):oracle()


@pytest.mark.parametrize('exception',[RuntimeError,ValueError])
def test_unexpected_nested_farm_location_failure_is_not_timezone_fallback(tmp_path,monkeypatch,exception):
    from datetime import datetime,timezone
        # GC-G06-S02 CP00: /api/v1/workflow/evaluate now requires a verified session,
    # a held workflow:evaluate permission and an authorized farm/plot scope. These
    # callers were anonymous only because the route was unclassified; the session is
    # the boundary, not a test convenience.
    from tests.g01_test_support import authenticated_client as TestClient
    import services.weather_provider as weather
    import api.app as api_module
    from test_m3_d_safety_contracts import _mk_block,_tank
    store=GreenhouseStore(tmp_path/'tz.sqlite');monkeypatch.setattr(api_module,'store',store)
    now=datetime.now(timezone.utc);block=_mk_block(now,water_source=_tank(now));block.update(simulation=True,simulation_confirmed=True)
    def fail(*a,**k):raise exception('secret nested lookup')
    monkeypatch.setattr(weather,'load_farm_locations',fail)
    payload={'environment':'open_field','scenario':'monitor_existing_crop','crop':'tomato','farm':'f','plot':'p','irrigation':block}
    before=dump(store)
    with TestClient(api_module.app,raise_server_exceptions=False) as client:r=client.post('/api/v1/workflow/evaluate',json=payload)
    assert r.status_code==500 and 'secret' not in r.text and dump(store)==before


@pytest.mark.parametrize('root,field,category',[
 ('tank.level_pct','value','measurement'),('tank.level_pct','unit','reading_metadata'),('tank.level_pct','timestamp','timestamp'),('tank.level_pct','quality','reading_metadata'),('tank.level_pct','source','reading_metadata'),
 ('tank.float_switch','state','device_declaration'),('tank.float_switch','polarity','device_declaration'),('tank.float_switch','timestamp','timestamp'),('tank.float_switch','quality','reading_metadata'),('tank.float_switch','source','reading_metadata'),
 ('network','availability','device_declaration'),('network','timestamp','timestamp'),('network','quality','reading_metadata'),('network','source','reading_metadata'),
 ('alternative','name','device_declaration'),('alternative','availability','device_declaration'),('alternative','timestamp','timestamp'),('alternative','quality','reading_metadata'),('alternative','source','reading_metadata')])
@pytest.mark.parametrize('boundary',['simulation','workflow','resolver','create','transition'])
def test_actual_water_source_boundaries_preserve_typed_identity(tmp_path,boundary,root,field,category):
    from services.water_source import resolve_water_source
    from services.rule4_simulation import simulation_irrigation_decision
    import api.unified_workflow as wf
    e=source_result(sample());inner={field:e};group,_,sub=root.partition('.')
    ws={'type':'tank' if group=='tank' else group,group:{sub:inner} if sub else inner}
    store=GreenhouseStore(tmp_path/'water.sqlite');sim=PumpSimulation(store);before=dump(store)
    calls={'simulation':(lambda:simulation_irrigation_decision('tomato','vegetative','soil',None,None,{}, {},method='capacitive_calibrated',water_source=ws),'water_source.'),
           'workflow':(lambda:wf._independent_rule4(wf.WorkflowRequest(environment='greenhouse',scenario='monitor_existing_crop',crop='tomato',irrigation={'water_source':ws})),'args[0].water_source.'),
           'resolver':(lambda:resolve_water_source(ws),'water_source.'),
           'create':(lambda:sim.create_operation(event_id='e',farm='f',plot='p',crop='tomato',stage='vegetative',environment='greenhouse',irrigation={'water_source':ws},simulation=True,simulation_confirmed=True),'irrigation.water_source.'),
           'transition':(lambda:sim.transition('missing',event_type='start',event_id='e',expected_version=1,evidence={'water_source':ws},simulation=True,simulation_confirmed=True),'evidence.water_source.')}
    call,prefix=calls[boundary]
    with pytest.raises(EvidenceNotEligible) as exc:call()
    assert exc.value.path==prefix+root+'.'+field and exc.value.decision.evidence is e
    assert _feature_matrix()['contracts'][exc.value.decision.consumer_feature]['category']==category
    assert not exc.value.decision.actuator_authorized and dump(store)==before


@pytest.mark.parametrize('kind',[RuntimeError,ValueError])
def test_unexpected_workflow_irrigation_defect_is_500_not_client_422(tmp_path,monkeypatch,kind):
        # GC-G06-S02 CP00: /api/v1/workflow/evaluate now requires a verified session,
    # a held workflow:evaluate permission and an authorized farm/plot scope. These
    # callers were anonymous only because the route was unclassified; the session is
    # the boundary, not a test convenience.
    from tests.g01_test_support import authenticated_client as TestClient
    import api.app as app
    import api.unified_workflow as workflow
    store=GreenhouseStore(tmp_path/'bug.sqlite');monkeypatch.setattr(app,'store',store)
    def fail(*a,**k):raise kind('secret internal /database/path')
    monkeypatch.setattr(workflow,'_independent_rule4',fail)
    before=dump(store)
    with TestClient(app.app,raise_server_exceptions=False) as client:
        r=client.post('/api/v1/workflow/evaluate',json={'environment':'open_field','scenario':'monitor_existing_crop','crop':'tomato','irrigation':{}})
    assert r.status_code==500 and r.json()['detail']=='Internal irrigation service failure'
    assert 'secret' not in r.text and dump(store)==before


def test_invalid_caller_timestamp_is_input_unavailable_not_internal_error(tmp_path,monkeypatch):
    from datetime import datetime,timezone
        # GC-G06-S02 CP00: /api/v1/workflow/evaluate now requires a verified session,
    # a held workflow:evaluate permission and an authorized farm/plot scope. These
    # callers were anonymous only because the route was unclassified; the session is
    # the boundary, not a test convenience.
    from tests.g01_test_support import authenticated_client as TestClient
    import api.app as app
    from test_m3_d_safety_contracts import _mk_block,_tank
    store=GreenhouseStore(tmp_path/'input.sqlite');monkeypatch.setattr(app,'store',store)
    now=datetime.now(timezone.utc);block=_mk_block(now,water_source=_tank(now));block['moisture']['timestamp']=123
    before=dump(store)
    with TestClient(app.app) as client:
        r=client.post('/api/v1/workflow/evaluate',json={'environment':'greenhouse','scenario':'monitor_existing_crop','crop':'tomato','irrigation':block})
    assert r.status_code==200 and r.json()['rule4_independent']['status']=='insufficient_data'
    assert 'timestamp' in r.json()['rule4_independent']['reason'] and dump(store)==before


@pytest.mark.parametrize('seam',['load','decision'])
def test_simulation_configuration_failure_does_not_leak_private_detail(tmp_path,monkeypatch,seam):
    from datetime import datetime,timezone
        # GC-G06-S02 CP00: /api/v1/workflow/evaluate now requires a verified session,
    # a held workflow:evaluate permission and an authorized farm/plot scope. These
    # callers were anonymous only because the route was unclassified; the session is
    # the boundary, not a test convenience.
    from tests.g01_test_support import authenticated_client as TestClient
    import api.app as app
    import api.unified_workflow as workflow
    from test_m3_d_safety_contracts import _mk_block,_tank
    store=GreenhouseStore(tmp_path/'config.sqlite');monkeypatch.setattr(app,'store',store)
    now=datetime.now(timezone.utc);block=_mk_block(now,water_source=_tank(now));block.update(simulation=True,simulation_confirmed=True)
    def fail(*a,**k):raise workflow.Rule4SimulationError('synthetic secret /private/database/path')
    monkeypatch.setattr(workflow,'load_simulation_thresholds' if seam=='load' else 'simulation_irrigation_decision',fail)
    before=dump(store)
    with TestClient(app.app) as client:r=client.post('/api/v1/workflow/evaluate',json={'environment':'open_field','scenario':'monitor_existing_crop','crop':'tomato','irrigation':block})
    assert r.status_code==200,r.text
    outcome=r.json()['rule4_independent'];assert outcome['status']=='insufficient_data' and not outcome['pump_command_sent']
    assert 'secret' not in r.text and '/private/database/path' not in r.text and dump(store)==before


@pytest.mark.parametrize('exception',[RuntimeError,ValueError])
@pytest.mark.parametrize('endpoint',['cycle','workflow/evaluate'])
def test_unexpected_climate_prediction_defect_is_not_client_error_or_leaked(cycle_env,monkeypatch,exception,endpoint):
    from test_m3_e_climate_cycle_vent import _buffer,FARM,PLOT
    env=cycle_env;_buffer(env)
    def fail(*a,**k):raise exception('synthetic secret /private/path')
    monkeypatch.setattr(env.predictor,'predict',fail)
    before=dump(env.store)
    payload={'crop':'tomato','stage':'vegetative','farm':FARM,'plot':PLOT}
    if endpoint!='cycle':payload.update(environment='greenhouse',scenario='monitor_existing_crop',run_climate_cycle=True)
    r=env.client.post('/api/v1/'+endpoint,json=payload)
    assert r.status_code==500,r.text
    assert 'synthetic secret' not in r.text and '/private/path' not in r.text and dump(env.store)==before


@pytest.mark.parametrize('field,kind,unit',[('wind_speed_m_s','wind_speed','m/s'),('rain_mm','rainfall','mm')])
@pytest.mark.parametrize('consumer',['ventilation','vent_lifecycle'])
def test_weather_numeric_diagnostics_are_measurements_not_advisory_claims(field,kind,unit,consumer):
    feature=_consumer_feature(consumer,'weather_safety.'+field)
    row=_feature_matrix()['contracts'][feature]
    assert feature=='s3.weather_'+field and row['category']=='measurement' and row['quantity']==kind and row['unit']==unit
