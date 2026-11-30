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
    assert not +historical and len(extras)==96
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
