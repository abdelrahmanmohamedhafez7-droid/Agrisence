"""R9 independent probes; evidence never conveys physical authority."""
import ast
import copy
from pathlib import Path
import pytest


def _literal_guard_calls(root, consumer):
    """Independent source-level call sites, excluding test/audit probes."""
    matches=[]
    for path in root.rglob('*.py'):
        if any(part in ('tests','tests_disease','docs','__pycache__') for part in path.parts):continue
        text=path.read_text(encoding='utf-8')
        if 'guard_consumer_evidence(' not in text:continue
        tree=ast.parse(text,filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node,ast.Call) or not node.args:continue
            if not isinstance(node.func,ast.Name) or node.func.id!='guard_consumer_evidence':continue
            arg=node.args[0]
            if isinstance(arg,ast.Constant) and arg.value==consumer:matches.append((str(path.relative_to(root)),node))
    return matches


def test_simulation_legacy_positional_aliases_are_direct_guard_only(monkeypatch):
    from preprocessing import feature_compatibility as c
    from services.rule4_simulation import simulation_irrigation_decision
    from test_f02_b3_2_s2_r1 import all_wrappers
    from rules.common import Reading
    root=Path(__file__).resolve().parents[1]
    calls=_literal_guard_calls(root,'rule4_simulation')
    assert len(calls)==1 and calls[0][0]=='services/rule4_simulation.py'
    call=calls[0][1];assert len(call.args)==1 and all(k.arg is not None for k in call.keywords)
    assert {'moisture','water_level'} <= {k.arg for k in call.keywords}
    evidence=all_wrappers()['MeasurementResult']
    seen=[]
    class Stop(Exception):pass
    def intercept(consumer,*args,**kwargs):
        seen.append((consumer,args,kwargs));raise Stop
    monkeypatch.setattr(c,'guard_consumer_evidence',intercept)
    with pytest.raises(Stop):
        simulation_irrigation_decision('tomato','vegetative','soil',evidence,None,{}, {},method='m')
    assert seen[0][0]=='rule4_simulation' and seen[0][1]==() and seen[0][2]['moisture'] is evidence
    monkeypatch.undo()
    for index,feature in ((3,'rule4.soil_moisture'),(4,'rule4.water_level')):
        for nested in (False,True):
            args=[None]*5;args[index]=Reading(evidence,'%VWC') if nested else evidence
            with pytest.raises(c.EvidenceNotEligible) as exc:c.guard_consumer_evidence('rule4_simulation',*args)
            assert exc.value.path==f'args[{index}]'+('.value' if nested else '')
            assert exc.value.decision.evidence is evidence and exc.value.decision.consumer_feature==feature
            assert not exc.value.decision.actuator_authorized
    # Public positional invocation is normalized by the real entry point guard.
    with pytest.raises(c.EvidenceNotEligible) as exc:
        simulation_irrigation_decision('tomato','vegetative','soil',evidence,None,{}, {},method='m')
    assert exc.value.path=='moisture' and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature=='rule4.soil_moisture'
    assert c._consumer_feature('rule4_simulation','args[5].value')=='rule4_simulation.unmapped_input'


def test_simulation_legacy_alias_accounting_mutation_detection():
    import re
    from preprocessing.feature_compatibility import _feature_matrix
    def check(matrix):
        aliases=[a for a in matrix['path_aliases'] if a['consumer']=='rule4_simulation']
        rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']=='rule4_simulation']
        historical={(r['path_pattern'],r['feature']) for r in rows}
        extras=[a for a in aliases if (a['pattern'],a['feature']) not in historical]
        assert len(extras)==2
        for index,feature in ((3,'rule4.soil_moisture'),(4,'rule4.water_level')):
            expected={f'args[{index}]',f'args[{index}].value'}
            for path in expected:
                hits=[a for a in extras if re.fullmatch(a['pattern'],path)]
                assert len(hits)==1 and hits[0]['feature']==feature
        return True
    m=copy.deepcopy(_feature_matrix());assert check(m)
    extra=next(a for a in m['path_aliases'] if a['consumer']=='rule4_simulation' and re.fullmatch(a['pattern'],'args[3]'))
    for mutation in ('missing','duplicate','wrong'):
        altered=copy.deepcopy(m);target=next(a for a in altered['path_aliases'] if a==extra)
        if mutation=='missing':altered['path_aliases'].remove(target)
        if mutation=='duplicate':altered['path_aliases'].append(copy.deepcopy(target))
        if mutation=='wrong':target['feature']='rule4.water_level'
        with pytest.raises(AssertionError):check(altered)


# Transcribed independently from backend_adapter.evaluate_request: exact
# source-read request paths, not a vocabulary generated from the matrix.
GREENHOUSE_SOURCE_METADATA = {
    'api_version': ('s3.backend_api_version', 'protocol_metadata'),
    'mode': ('s3.backend_mode', 'applicability_context'),
    'request_id': ('s3.backend_request_id', 'correlation_metadata'),
    'context.environment': ('s3.backend_environment', 'applicability_context'),
    'context.farm': ('s3.backend_farm', 'scope_metadata'),
    'context.plot': ('s3.backend_plot', 'scope_metadata'),
    'context': ('s3.backend_context', 'structural_context'),
    'readings': ('s3.backend_readings', 'structural_context'),
    'config': ('s3.backend_config', 'structural_context'),
    'context.soil_analysis': ('s3.backend_soil_analysis', 'structural_context'),
}


def greenhouse_shared_expected():
    """Concrete representatives from accepted S1/S2 source oracles, not aliases."""
    from test_f02_b3_2_s1_r5 import FIELDS,NPK,META
    from test_f02_b3_2_s2_r1 import expected_paths
    root='args[0].context.soil_analysis.'
    expected={}
    for index,name in enumerate(FIELDS):
        feature='rule1.reported_'+name if name in NPK else 'rule1.'+name
        for suffix in ('','.value'):expected[root+'measurements.'+name+suffix]=(feature,'measurement')
        expected[root+f'raw_registers.0x{index:04x}']=('rule1.raw_'+name,'legacy_raw_register')
    for name in NPK:
        for suffix in ('','.value'):expected[root+'nutrients.'+name+suffix]=('nutrition.structured_'+name,'structured_nutrient_evidence')
        for field in META:expected[root+'nutrients.'+name+'.'+field]=('nutrition.metadata_'+name+'_'+field,'nutrient_metadata')
    for name in ('timestamp','max_age_seconds','source','sensor_model','npk_mode','soil_type','growing_medium','environment','modbus'):
        expected[root+name]=('rule1.context_'+name,'source_metadata_or_context')
    for name in ('protocol','baud','parity','data_bits','stop_bits','slave_id'):
        expected[root+'modbus.'+name]=('rule1.modbus_'+name,'legacy_protocol_metadata')
    for consumer,path,feature,category in expected_paths():
        if consumer=='greenhouse_request':expected[path]=(feature,category)
    for name,feature,category in [('forecast','rule3.context_forecast','derived_prediction'),('devices','rule3.context_devices','device_declaration'),('devices.vent','rule3.device_context','device_declaration'),('devices.fan','rule3.device_context','device_declaration')]:
        expected['args[0].config.'+name]=(feature,category)
    expected.update({'args[0].'+path: value for path,value in GREENHOUSE_SOURCE_METADATA.items()})
    return expected


def check_greenhouse_extra_alias_accounting(matrix):
    import re
    from collections import Counter
    from preprocessing import feature_compatibility as c
    expected=greenhouse_shared_expected()
    aliases=[a for a in matrix['path_aliases'] if a['consumer']=='greenhouse_request']
    rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']=='greenhouse_request']
    historical=Counter((r['path_pattern'],r['feature']) for r in rows)
    extras=[]
    for a in aliases:
        key=(a['pattern'],a['feature'])
        if historical[key]:historical[key]-=1
        else:extras.append(a)
    # The original 96 S1/S2 aliases are retained; the ten exact metadata and
    # structural aliases are a separately sourced addition, not old S3 rows.
    assert not +historical and len(extras)==96+len(GREENHOUSE_SOURCE_METADATA)
    seen=set()
    for path,(feature,category) in expected.items():
        hits=[(i,a) for i,a in enumerate(aliases) if re.fullmatch(a['pattern'],path)]
        assert len(hits)==1 and hits[0][1]['feature']==feature,(path,hits,feature)
        assert matrix['contracts'][feature]['category']==category,(path,category)
        extra_hits=[i for i,a in enumerate(extras) if re.fullmatch(a['pattern'],path)]
        assert len(extra_hits)==1,path
        seen.add(extra_hits[0])
    assert seen==set(range(len(extras))),set(range(len(extras)))-seen
    return True


def test_greenhouse_extra_aliases_independent_s1_s2_bidirectional():
    from preprocessing.feature_compatibility import _feature_matrix,_consumer_feature
    from test_f02_b3_2_s1_r5 import test_rule1_and_rule2_finite_mappings,test_nutrition_texture_and_preplanting_family_inventory
    from test_f02_b3_2_s2_r1 import verify_paths
    assert check_greenhouse_extra_alias_accounting(_feature_matrix())
    test_rule1_and_rule2_finite_mappings();test_nutrition_texture_and_preplanting_family_inventory();verify_paths()
    for path,(feature,_) in greenhouse_shared_expected().items():
        assert _consumer_feature('greenhouse_request',path)==feature,path
    assert _consumer_feature('greenhouse_request','args[0].readings.soil_moisture')=='rule4.soil_moisture'
    assert _consumer_feature('greenhouse_request','args[0].context.soil_analysis.measurements.soil_moisture')=='rule1.soil_moisture'
    for path in ('args[0].readings.ph','args[0].context.soil_analysis.measurements.other','args[0].config.devices.pump.state','args[0].config.forecast.other'):
        assert _consumer_feature('greenhouse_request',path)=='greenhouse_request.unmapped_input',path


@pytest.mark.parametrize('mutation',['missing','duplicate','extra','wrong_feature','category','competing'])
def test_greenhouse_shared_alias_accounting_rejects_mutation(mutation):
    from preprocessing.feature_compatibility import _feature_matrix
    m=copy.deepcopy(_feature_matrix());alias=next(a for a in m['path_aliases'] if a['consumer']=='greenhouse_request' and a['feature']=='rule1.ph')
    if mutation=='missing':m['path_aliases'].remove(alias)
    if mutation=='duplicate':m['path_aliases'].append(copy.deepcopy(alias))
    if mutation=='extra':m['path_aliases'].append({**alias,'pattern':'^unrelated$'})
    if mutation=='wrong_feature':alias['feature']='rule1.ec'
    if mutation=='category':m['contracts']['rule1.ph']['category']='scientific_configuration'
    if mutation=='competing':m['path_aliases'].append({**alias,'feature':'rule4.soil_moisture'})
    with pytest.raises(AssertionError):check_greenhouse_extra_alias_accounting(m)


def test_greenhouse_actual_guard_forwards_request_and_climate_index_is_not_scalar_support(monkeypatch):
    from preprocessing import feature_compatibility as c
    from rules import backend_adapter as a
    from test_f02_b3_2_s1_r2 import valid_request
    from test_f02_b3_2_s2_r1 import all_wrappers
    e=all_wrappers()['MeasurementResult'];request=valid_request();seen=[]
    class Stop(Exception):pass
    def intercept(consumer,*args,**kwargs):seen.append((consumer,args,kwargs));raise Stop
    monkeypatch.setattr(a,'guard_consumer_evidence',intercept)
    with pytest.raises(Stop):a.evaluate_request(request)
    assert seen[0][0]=='greenhouse_request' and seen[0][1]==(request,)
    monkeypatch.undo()
    # Alias accepts indexed diagnostics; real scalar air_temperature does not
    # support a list as a reading, so it must not be called a valid scalar path.
    request=valid_request();request['readings']['air_temperature']=[{'value':e}]
    with pytest.raises(c.EvidenceNotEligible) as exc:a.evaluate_request(request)
    assert exc.value.path=='args[0].readings.air_temperature[0].value'
    assert exc.value.decision.evidence is e and exc.value.decision.consumer_feature=='rule3.air_temperature'
    request['readings']['air_temperature']=[{'value':27,'unit':'°C'}]
    with pytest.raises(ValueError):a.evaluate_request(request)


@pytest.mark.parametrize('kind',['SourceEvidence','Quantity','MeasurementResult','SimulationEvidence','DailyIntegral'])
@pytest.mark.parametrize('carrier',['direct','dict','list','tuple','reading'])
def test_shared_guard_evidence_types_and_recursive_carriers(kind,carrier):
    from preprocessing import feature_compatibility as c
    from test_f02_b3_2_s2_r1 import all_wrappers
    from rules.common import Reading
    evidence=all_wrappers()[kind]
    values={'direct':evidence,'dict':{'x':evidence},'list':[evidence], 'tuple':(evidence,), 'reading':Reading(evidence,'°C')}
    expected={'direct':'air_t','dict':'air_t.x','list':'air_t[0]','tuple':'air_t[0]','reading':'air_t.value'}
    with pytest.raises(c.EvidenceNotEligible) as exc:c.guard_consumer_evidence('ventilation',air_t=values[carrier])
    assert exc.value.path==expected[carrier] and exc.value.decision.evidence is evidence
    assert exc.value.decision.outcome=='unavailable' and not exc.value.decision.actuator_authorized


@pytest.mark.parametrize('field',['unit','timestamp','method','quality','source','value'])
def test_shared_guard_reading_metadata_and_value(field):
    from preprocessing import feature_compatibility as c
    from test_f02_b3_2_s2_r1 import all_wrappers
    from rules.common import Reading
    e=all_wrappers()['MeasurementResult'];r=Reading(25,'°C');setattr(r,field,e)
    with pytest.raises(c.EvidenceNotEligible) as exc:c.guard_consumer_evidence('ventilation',air_t=r)
    assert exc.value.path=='air_t.'+field and exc.value.decision.evidence is e
    assert exc.value.decision.consumer_feature==('rule3.air_temperature' if field=='value' else 'rule3.reading_'+field)
    assert not exc.value.decision.actuator_authorized


@pytest.mark.parametrize('field',['rule','status','reasons','missing','references','details','data_sources'])
def test_ventilation_result_traversal_metadata(field):
    from preprocessing import feature_compatibility as c
    from test_f02_b3_2_s2_r1 import all_wrappers
    from rules.common import Result
    e=all_wrappers()['MeasurementResult'];r=Result('rule','ok');setattr(r,field,e)
    with pytest.raises(c.EvidenceNotEligible) as exc:c.guard_consumer_evidence('ventilation',rule3_result=r)
    assert exc.value.path=='rule3_result.'+field and exc.value.decision.evidence is e
    assert exc.value.decision.consumer_feature=='s3.vent_rule3_'+field and not exc.value.decision.actuator_authorized


def test_result_traversal_is_consumer_specific_not_universal():
    from preprocessing import feature_compatibility as c
    from test_f02_b3_2_s2_r1 import all_wrappers
    from rules.common import Result
    e=all_wrappers()['MeasurementResult'];result=Result('rule',e)
    # S3 simulation guard traverses Result.details, not Result.status. This
    # unsupported carrier does not become a scalar: its scalar validator is
    # separate and it must never be described as recursively supported status.
    c.guard_consumer_evidence('rule4_simulation',moisture=result)
    result.details={'x':e}
    with pytest.raises(c.EvidenceNotEligible) as exc:c.guard_consumer_evidence('rule4_simulation',moisture=result)
    assert exc.value.path=='moisture.details.x' and exc.value.decision.evidence is e
    assert exc.value.decision.consumer_feature=='rule4_simulation.unmapped_input'
    with pytest.raises(c.EvidenceNotEligible) as exc:c.guard_consumer_evidence('rule3',soil_result=Result('rule',e))
    assert exc.value.path=='soil_result.status' and exc.value.decision.evidence is e


@pytest.mark.parametrize('consumer',['rule4_simulation','greenhouse_request','irrigation','water_source','pump_create','pump_transition','pump_policy','ventilation','vent_lifecycle'])
@pytest.mark.parametrize('kind',['SourceEvidence','Quantity','MeasurementResult','SimulationEvidence','DailyIntegral'])
@pytest.mark.parametrize('carrier',['direct','dict','list','tuple','reading_value','reading_unit','result_details'])
def test_nine_actual_boundaries_forward_original_evidence_before_persistence(consumer,kind,carrier,tmp_path,monkeypatch):
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_s2_r1 import all_wrappers
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation
    from services.vent_simulation import VentSimulation
    from services.rule4_simulation import simulation_irrigation_decision
    from services.vent_controller import evaluate_vent_decision
    from services.water_source import resolve_water_source
    from rules.backend_adapter import evaluate_request
    from api.unified_workflow import WorkflowRequest,_independent_rule4
    from datetime import datetime,timezone
    from rules.common import Reading,Result
    e=all_wrappers()[kind]
    suffixes={'direct':'','dict':'.probe','list':'[0]','tuple':'[0]',
              'reading_value':'.value','reading_unit':'.unit',
              'result_details':'.details.probe'}
    value=e
    if carrier=='dict':value={'probe':e}
    elif carrier=='list':value=[e]
    elif carrier=='tuple':value=(e,)
    elif carrier=='reading_value':value=Reading(e,'mL')
    elif carrier=='reading_unit':value=Reading(1,'mL');value.unit=e
    elif carrier=='result_details':value=Result('probe','ok',details={'probe':e})
    store=GreenhouseStore(tmp_path/'boundary.sqlite')
    pump=PumpSimulation(store);vent=VentSimulation(store)
    def forbidden(*args,**kwargs):raise AssertionError('guard did not precede persistence')
    monkeypatch.setattr(store,'_connect',forbidden)
    request=WorkflowRequest(environment='open_field',scenario='monitor_existing_crop',crop='tomato');request.irrigation={'actual_flow_ml':value}
    calls={
      'rule4_simulation':(lambda:simulation_irrigation_decision('tomato','vegetative','soil',None,None,{}, {},method='m',actual_flow_ml=value),'actual_flow_ml','rule4.actual_flow_ml'),
      'greenhouse_request':(lambda:evaluate_request({'context':{'crop':value}}),'args[0].context.crop','rule3.context_crop'),
      'irrigation':(lambda:_independent_rule4(request),'args[0].actual_flow_ml','rule4.actual_flow_ml'),
      'water_source':(lambda:resolve_water_source({'type':'tank','tank':{'level_pct':{'value':value}}}),'water_source.tank.level_pct.value','rule4.water_level'),
      'pump_create':(lambda:pump.create_operation(event_id=value,farm='f',plot='p',crop='tomato',stage='vegetative',environment='greenhouse',irrigation={},simulation=True,simulation_confirmed=True),'event_id','s3.pump_create_event_id'),
      'pump_transition':(lambda:pump.transition(value,event_type='confirm',event_id='event',expected_version=1),'operation_id','s3.pump_transition_operation_id'),
      'pump_policy':(lambda:pump.set_policy(event_id='event',max_daily_ml=value,max_cycle_ml=1,max_run_s=1,nominal_flow_ml_per_min=1,reason='fixture'),'max_daily_ml','s3.pump_policy_max_daily_ml'),
      'ventilation':(lambda:evaluate_vent_decision(crop=value,stage='vegetative',local_dt=datetime.now(timezone.utc),air_t=None,air_rh=None),'crop','s3.vent_crop'),
      'vent_lifecycle':(lambda:vent.initialize_state(state='closed',initialization_evidence={},event_id=value),'event_id','s3.vent_lifecycle_event_id'),
    }
    call,path,feature=calls[consumer]
    expected_path=path+suffixes[carrier]
    with pytest.raises(EvidenceNotEligible) as exc:call()
    assert exc.value.path==expected_path and exc.value.decision.evidence is e
    if carrier=='direct':
        assert exc.value.decision.consumer_feature==feature
    else:
        assert exc.value.decision.consumer_feature==consumer+'.unmapped_input'
    assert not exc.value.decision.actuator_authorized


@pytest.mark.parametrize('mutation',['evidence_class','tuple_carrier','reading_unit','vent_result_status'])
def test_shared_carrier_probes_detect_real_guard_mutations(mutation,monkeypatch):
    import inspect
    from preprocessing import feature_compatibility as c
    if mutation=='evidence_class':
        from iot.sensor_math_reference import MeasurementResult
        original=c._evidence_classes()
        monkeypatch.setattr(c,'_evidence_classes',lambda:tuple(x for x in original if x is not MeasurementResult))
        probe=lambda:test_shared_guard_evidence_types_and_recursive_carriers('MeasurementResult','direct')
    else:
        source=inspect.getsource(c.guard_consumer_evidence)
        if mutation=='tuple_carrier':
            old='(dict, list, tuple, Reading, Result)';new='(dict, list, Reading, Result)'
            probe=lambda:test_shared_guard_evidence_types_and_recursive_carriers('MeasurementResult','tuple')
        elif mutation=='reading_unit':
            old="('unit', 'timestamp', 'method', 'quality', 'source')";new="('timestamp', 'method', 'quality', 'source')"
            probe=lambda:test_shared_guard_reading_metadata_and_value('unit')
        else:
            old="if consumer in ('rule3', 'ventilation'):\n";new="if consumer in ('rule3',):\n"
            probe=lambda:test_ventilation_result_traversal_metadata('status')
        assert old in source
        source=source.replace(old,new,1);namespace=dict(c.__dict__)
        exec(compile(source,'<deliberate-guard-mutation>','exec'),namespace)
        monkeypatch.setattr(c,'guard_consumer_evidence',namespace['guard_consumer_evidence'])
    with pytest.raises(pytest.fail.Exception):probe()


def test_r9_audit_required_group_node_and_status_fail_closed(tmp_path):
    import runpy
    from pathlib import Path
    audit=runpy.run_path(str(Path(__file__).resolve().parents[1]/'docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py'))
    group=audit['proof_group_issues'];xml=tmp_path/'group.xml'
    groups={'required':('test_probe',)}
    def write(body):xml.write_text('<testsuite>'+body+'</testsuite>')
    case=lambda inner='':f'<testcase classname="test_f02_b3_2_s3_r9" name="test_probe[one]">{inner}</testcase>'
    write(case());assert not group(xml,groups)
    assert group(xml,{}) and group(xml,{'required':()})
    assert group(xml,groups,('required','removed_group'))
    write('');assert group(xml,groups)
    for state in ('failure','error','skipped'):
        write(case('<'+state+'/>'));assert group(xml,groups)
    assert not audit['completion_status'](group(xml,groups),0,())
    # Incomplete semantics and ambiguity proofs remain independently blocking.
    assert not audit['completion_status']([],0,('independent_all_nine_consumers_bidirectional_semantics_and_carriers',))
    assert not audit['completion_status']([],0,('independent_all_supported_paths_and_ambiguities',))


@pytest.mark.parametrize('path,expected', list(GREENHOUSE_SOURCE_METADATA.items()), ids=list(GREENHOUSE_SOURCE_METADATA))
def test_greenhouse_source_metadata_actual_boundary(path, expected):
    from iot.sensor_math_reference import Quantity
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from rules.backend_adapter import evaluate_request
    from test_f02_b3_2_s1_r2 import valid_request
    request=valid_request()
    marker=Quantity('soil_ph',6,'pH','decoded','synthetic')
    node=request
    parts=path.split('.')
    for part in parts[:-1]: node=node[part]
    node[parts[-1]]=marker
    with pytest.raises(EvidenceNotEligible) as caught:
        evaluate_request(request)
    assert caught.value.path=='args[0].'+path
    assert caught.value.decision.consumer_feature==expected[0]
    assert caught.value.decision.evidence is marker
    assert caught.value.decision.dimensional_status=='non_measurement'
    assert caught.value.decision.scientific_compatibility=='non_measurement'
    assert not caught.value.decision.physical_model_eligible
    assert not caught.value.decision.actuator_authorized


def test_greenhouse_unknown_descendants_and_scalar_request_preserved():
    from iot.sensor_math_reference import Quantity
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from rules.backend_adapter import evaluate_request
    from test_f02_b3_2_s1_r2 import valid_request
    request=valid_request()
    request['request_id']='correlation-123'
    request['context'].update(farm='declared-farm',plot='declared-plot')
    out=evaluate_request(request)
    assert out['request_id']=='correlation-123'
    assert not out['safety']['actuator_execution_performed']
    assert not out['safety']['irrigation_state_persisted']
    for section in ('context','readings','config'):
        request=valid_request(); marker=Quantity('soil_ph',6,'pH','decoded','synthetic')
        request[section]['unsupported_diagnostic_child']=marker
        with pytest.raises(EvidenceNotEligible) as caught: evaluate_request(request)
        assert caught.value.path=='args[0].'+section+'.unsupported_diagnostic_child'
        assert caught.value.decision.consumer_feature=='greenhouse_request.unmapped_input'
        assert caught.value.decision.evidence is marker
        assert not caught.value.decision.actuator_authorized
