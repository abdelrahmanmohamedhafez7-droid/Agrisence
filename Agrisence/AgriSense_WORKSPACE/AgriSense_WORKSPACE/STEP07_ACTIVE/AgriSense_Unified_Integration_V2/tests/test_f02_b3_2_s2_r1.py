"""Independent finite S2 path oracle and actual boundary tests; no authority."""
import copy
import inspect
import re
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from preprocessing import feature_compatibility as compat
from rules.backend_adapter import assess_greenhouse, evaluate_request
from rules.common import Reading, Result
from services import core_component_registry as core
from iot.sensor_math_reference import Quantity, DailyIntegral, source_result, ProfileIdentity
from test_f02_b3_2_feature_compatibility import sample, window, NOW, PROFILE
from test_f02_b3_2_continuation import wrapped

# Transcribed independently from the real registered signature and its reads,
# not from the generated aliases. Unknown objects/fields are not an input API.
PARAMETERS = ('crop','stage','local_dt','air_t','air_rh','ppfd_series','co2',
    'soil_result','outside_t','forecast','devices','now','outside_rh','ppfd_log',
    'profile_file','light_conversion_info')
MEASUREMENTS = {'air_t':'rule3.air_temperature','air_rh':'rule3.air_humidity',
                'co2':'rule3.co2','outside_t':'rule3.outside_temperature',
                'outside_rh':'rule3.outside_humidity'}
NONMEAS = {'crop':('rule3.context_crop','applicability_context'),
 'stage':('rule3.context_stage','applicability_context'),
 'local_dt':('rule3.context_local_dt','timestamp'), 'now':('rule3.context_now','timestamp'),
 'ppfd_log':('rule3.context_ppfd_log','scientific_configuration'),
 'profile_file':('rule3.context_profile_file','scientific_configuration'),
 'soil_result.status':('rule3.context_soil_status','advisory_context')}


def expected_paths():
    for root,(feature,cat) in NONMEAS.items(): yield 'rule3',root,feature,cat
    for root,feature in MEASUREMENTS.items():
        for suffix in ('','.value'): yield 'rule3',root+suffix,feature,'measurement'
        for field in ('unit','method','quality','source','timestamp'):
            yield 'rule3',root+'.'+field,'rule3.reading_'+field,'timestamp' if field=='timestamp' else 'reading_metadata'
    for index in (0,3):
        yield 'rule3',f'ppfd_series[{index}][0]','rule3.ppfd_sample_time','timestamp'
        for suffix in ('','.value'):
            yield 'rule3',f'ppfd_series[{index}][1]'+suffix,'rule3.ppfd','measurement'
        for field in ('unit','method','quality','source','timestamp'):
            yield 'rule3',f'ppfd_series[{index}][1].{field}','rule3.reading_'+field,'timestamp' if field=='timestamp' else 'reading_metadata'
    for field in ('temp_10m','rh_10m'):
        for c,root in (('rule3','forecast.'),('greenhouse_request','args[0].config.forecast.')):
            yield c,root+field,'rule3.forecast_'+field,'derived_prediction'
    for device in ('vent','fan'):
        for field in ('readable','healthy','state','last_changed_at'):
            for c,root in (('rule3','devices.'),('greenhouse_request','args[0].config.devices.')):
                yield c,root+device+'.'+field,'rule3.device_'+field,'timestamp' if field=='last_changed_at' else 'device_declaration'
    for field in ('input_unit','output_unit','conversion','lux_to_ppfd_factor','spectrum_profile','status','calibration_reference','warning','samples_converted'):
        yield 'rule3','light_conversion_info.'+field,'rule3.light_info_'+field,'scientific_configuration'
    for field,key in [('crop','crop'),('stage','stage'),('local_datetime','local_dt')]:
        yield 'greenhouse_request','args[0].context.'+field,'rule3.context_'+key, 'timestamp' if key=='local_dt' else 'applicability_context'
    for path,key,category in [('now','now','timestamp'),('config.ppfd_log','ppfd_log','scientific_configuration'),('profile_file','profile_file','scientific_configuration')]:
        yield 'greenhouse_request','args[0].'+path,'rule3.context_'+key,category
    for name,feature in [('air_temperature','rule3.air_temperature'),('air_humidity','rule3.air_humidity'),('co2','rule3.co2'),('outside_temperature','rule3.outside_temperature'),('outside_humidity','rule3.outside_humidity'),('lux_series[0]','rule3.lux'),('ppfd_series[0]','rule3.ppfd')]:
        for suffix in ('','.value'): yield 'greenhouse_request','args[0].readings.'+name+suffix,feature,'measurement'
        for field in ('unit','method','quality','source','timestamp'):
            yield 'greenhouse_request','args[0].readings.'+name+'.'+field,'rule3.reading_'+field,'timestamp' if field=='timestamp' else 'reading_metadata'


def verify_paths():
    matrix=compat._feature_matrix()
    for consumer,path,feature,category in expected_paths():
        got=compat._consumer_feature(consumer,path)
        assert got==feature,(consumer,path,got,feature)
        assert matrix['contracts'][got]['category']==category,(consumer,path,got,category)
        if consumer=='rule3':
            name=path.split('.')[0].split('[')[0]
            if name in PARAMETERS:
                index=PARAMETERS.index(name)
                positional='args['+str(index)+']'+path[len(name):]
                assert compat._consumer_feature(consumer,positional)==feature,(positional,feature)
    for path in ('forecast.other','devices.vent.other','devices.pump.healthy','air_t.other',
                 'ppfd_series[0][2].value','light_conversion_info.other','not_air_t.value'):
        assert compat._consumer_feature('rule3',path)=='rule3.unmapped_input',path
    for path in ('args[0].other.air_temperature.value','args[0].config.forecast.other',
                 'args[0].config.devices.vent.other','args[0].readings.other.air_temperature.value'):
        assert compat._consumer_feature('greenhouse_request',path)=='greenhouse_request.unmapped_input',path


def test_independent_paths_categories_signature_and_supported_representations():
    key,entry=core.selected('rule3'); fn=core._load_callable('rule3',key,entry)
    assert tuple(inspect.signature(fn).parameters)==PARAMETERS
    expected_categories = ('applicability_context','applicability_context','timestamp',
        'measurement','measurement','measurement','measurement','advisory_context',
        'measurement','derived_prediction','device_declaration','timestamp','measurement',
        'scientific_configuration','scientific_configuration','scientific_configuration')
    catalog=compat._feature_matrix()['s2_rule3_parameters']
    assert [(r['parameter'],r['semantic_category']) for r in catalog] == list(zip(PARAMETERS,expected_categories))
    assert all(r['disposition']=='EXPLICIT_UNAVAILABLE_HANDLING_VERIFIED' for r in catalog)
    assert len(list(expected_paths())) > 100
    verify_paths()


@pytest.mark.parametrize('mutation',['missing','category','ambiguous'])
def test_path_oracle_detects_real_mapping_mutations(monkeypatch,mutation):
    matrix=copy.deepcopy(compat._feature_matrix())
    path='forecast.temp_10m'
    if mutation=='missing':
        matrix['path_aliases']=[a for a in matrix['path_aliases'] if not (a['consumer']=='rule3' and re.search(a['pattern'],path))]
    elif mutation=='category': matrix['contracts']['rule3.forecast_temp_10m']['category']='measurement'
    else: matrix['path_aliases'].append({'consumer':'rule3','pattern':r'^forecast\.temp_10m$','feature':'rule3.co2'})
    monkeypatch.setattr(compat,'_feature_matrix',lambda:matrix)
    with pytest.raises((AssertionError,ValueError)): verify_paths()


def typed():
    return source_result(sample())


def payload_for(index,q):
    now=datetime.now(timezone.utc)
    cases=[(q,'','rule3.context_crop'),(q,'','rule3.context_stage'),(q,'','rule3.context_local_dt'),
     (Reading(q,'°C'),'.value','rule3.air_temperature'),(Reading(q,'%RH'),'.value','rule3.air_humidity'),
     ([(now,Reading(q,'µmol/m²/s'))],'[0][1].value','rule3.ppfd'),
     (Reading(q,'ppm'),'.value','rule3.co2'),(Result('rule1',q),'.status','rule3.context_soil_status'),
     (Reading(q,'°C'),'.value','rule3.outside_temperature'),({'temp_10m':q},'.temp_10m','rule3.forecast_temp_10m'),
     ({'vent':{'healthy':q}},'.vent.healthy','rule3.device_healthy'),(q,'','rule3.context_now'),
     (Reading(q,'%RH'),'.value','rule3.outside_humidity'),(q,'','rule3.context_ppfd_log'),
     (q,'','rule3.context_profile_file'),({'lux_to_ppfd_factor':q},'.lux_to_ppfd_factor','rule3.light_info_lux_to_ppfd_factor')]
    val,suffix,feature=cases[index];return val,suffix.strip(),feature


@pytest.mark.parametrize('index',range(16))
@pytest.mark.parametrize('form',['positional','keyword','mixed'])
def test_all_rule3_parameters_reject_typed_evidence_before_invoke(index,form):
    q=typed(); val,suffix,feature=payload_for(index,q)
    now=datetime.now(timezone.utc)
    base=['tomato','vegetative',now,None,None,[],None,None,None,None,None,now,None,'24h',
          'profiles_dynamic_draft.json',None]
    base[index]=val
    if form=='positional': args=base[:index+1]; kwargs={}; root=f'args[{index}]'
    elif form=='keyword': args=[]; kwargs={PARAMETERS[i]:v for i,v in enumerate(base[:max(5,index+1)])}; root=PARAMETERS[index]
    else:
        split=min(index,5);args=base[:split];kwargs={PARAMETERS[i]:v for i,v in enumerate(base[split:max(5,index+1)],start=split)};root=PARAMETERS[index]
    with pytest.raises(compat.EvidenceNotEligible) as exc: assess_greenhouse(*args,**kwargs)
    assert exc.value.path==root+suffix
    assert exc.value.decision.consumer_feature==feature and exc.value.decision.evidence is q
    assert not exc.value.decision.physical_model_eligible and not exc.value.decision.actuator_authorized
    if feature.startswith(('rule3.context_','rule3.forecast_','rule3.device_','rule3.light_info_')):
        assert exc.value.decision.dimensional_status=='non_measurement'


def test_adapter_rejects_duplicate_unknown_and_verifies_active_integrity(tmp_path,monkeypatch):
    with pytest.raises(TypeError): assess_greenhouse('tomato',crop='tomato')
    with pytest.raises(TypeError): assess_greenhouse(unexpected='x')
    reg=core.read_registry();reg['components']['rule3'][reg['active']['rule3']]['artifact_sha256']='0'*64
    p=tmp_path/'reg.json'; import json;p.write_text(json.dumps(reg))
    monkeypatch.setattr(core,'REGISTRY_PATH',p)
    with pytest.raises(core.CoreComponentError,match='missing or changed'):
        assess_greenhouse('tomato','vegetative',datetime.now(timezone.utc),Reading(typed(),'°C'),None)


@pytest.mark.parametrize('field',['unit','timestamp','method','quality','source'])
def test_real_reading_metadata_rejected_without_value_substitution(field):
    q=typed(); reading=Reading(23,'°C',datetime.now(timezone.utc));setattr(reading,field,q)
    with pytest.raises(compat.EvidenceNotEligible) as exc:
        assess_greenhouse('tomato','vegetative',datetime.now(timezone.utc),reading,None)
    assert exc.value.path=='args[3].'+field
    assert exc.value.decision.consumer_feature=='rule3.reading_'+field
    assert exc.value.decision.evidence is q and exc.value.decision.dimensional_status=='non_measurement'


def test_direct_greenhouse_forecast_and_device_context_real_guard():
    for path,feature in [('forecast','rule3.forecast_rh_10m'),('device','rule3.device_healthy')]:
        q=typed(); config={'forecast':{'rh_10m':q}} if path=='forecast' else {'devices':{'vent':{'healthy':q}}}
        with pytest.raises(compat.EvidenceNotEligible) as exc:
            evaluate_request({'api_version':'1.0','mode':'greenhouse_monitoring','context':{},'config':config})
        assert exc.value.decision.consumer_feature==feature and exc.value.decision.evidence is q
        assert exc.value.decision.dimensional_status=='non_measurement'


def all_wrappers():
    source=sample()
    result=source_result(source)
    q=Quantity('air_temperature',23,'°C','decoded','fixture',observed_at=NOW)
    dli=source_result(sample(kind='dli',unit='mol/m²',value=4))
    daily=DailyIntegral(dli,NOW,NOW+timedelta(days=1),300,86400,300/86400,1,False,False)
    return {'SourceEvidence':source,'Quantity':q,'MeasurementResult':result,
            'SimulationEvidence':wrapped(result),'DailyIntegral':daily}


@pytest.mark.parametrize('wrapper_name',['SourceEvidence','Quantity','MeasurementResult','SimulationEvidence','DailyIntegral'])
def test_all_supported_wrappers_reject_at_actual_climate_boundaries(wrapper_name):
    from data_collection.sensors_manager import SensorsManager
    from data_collection.data_merger import DataMerger
    from data_collection.data_buffer import DataBuffer
    from preprocessing.data_validator import DataValidator
    from models.prediction_pipeline import PredictionPipeline
    from models.cucumber_prediction_pipeline import CucumberPredictionPipeline
    evidence=all_wrappers()[wrapper_name]; readings=window();readings[0]['Tair']=evidence
    raw={k:v for k,v in readings[0].items() if k!='timestamp'}
    tomato=PredictionPipeline();tomato.is_loaded=True
    cucumber=CucumberPredictionPipeline();cucumber.is_loaded=True
    calls=[lambda:DataValidator().validate(readings),lambda:DataBuffer().add_reading(readings[0]),
        lambda: SensorsManager().process_reading({'features':raw,'timestamp':readings[0]['timestamp']}),
        lambda: DataMerger().merge(readings[0],{}),lambda:tomato.predict(readings),lambda:cucumber.predict(readings)]
    for call in calls:
        with pytest.raises(compat.EvidenceNotEligible) as exc: call()
        assert exc.value.decision.evidence is evidence and exc.value.decision.consumer_feature=='Tair'
        assert not exc.value.decision.physical_model_eligible and not exc.value.decision.actuator_authorized
    d=compat.assess_climate_window(readings,farm='f',plot='p',now=NOW)
    assert d.evidence is readings and d.feature_decisions[0][0].evidence is evidence
    assert d.outcome=='unavailable' and not d.physical_model_eligible


def test_window_source_and_profile_discontinuities_and_diagnostics():
    rows=window()
    for i,row in enumerate(rows):
        src=sample(at=row['timestamp'], profile=PROFILE if i<3 else ProfileIdentity('new','1','c'*64))
        if i>=4: src=replace(src,node='other-node')
        row['Tair']=wrapped(source_result(src))
    out=compat.assess_climate_window(rows,farm='f',plot='p',now=NOW)
    assert {'profile_discontinuity','source_discontinuity'} <= set(out.reasons)
    assert out.evidence is rows and out.outcome=='unavailable'
    for row,decisions in zip(rows,out.feature_decisions):
        assert decisions[0].evidence is row['Tair'] and not decisions[0].physical_model_eligible
    wrong=source_result(sample(at=rows[0]['timestamp']-timedelta(seconds=121),quality='fault',farm='other'))
    rows[0]['Tair']=wrong;rows[0]['Tout']=wrong;del rows[0]['Rain']
    out=compat.assess_climate_window(rows,farm='f',plot='p',now=NOW)
    assert {'same_bme_indoor_outdoor','evidence_time_not_aligned','missing_feature'} <= set(out.reasons)
    assert {'scope_mismatch','invalid_quality'} <= set(out.feature_decisions[0][0].reasons)
    assert out.feature_decisions[0][0].evidence is wrong


@pytest.mark.parametrize('feature,evidence,reason',[
 ('Tair',Quantity('air_temperature',72,'°F','decoded','fixture'),'incompatible_unit'),
 ('CO2air',Quantity('experimental_gas_concentration',30,'ppm','estimated','fixture',profile_id='test',profile_version='1'),'incompatible_quantity'),
 ('Iglob',Quantity('illuminance',100,'lux','decoded','fixture'),'incompatible_quantity'),
 ('VentLee',Quantity('air_temperature',23,'°C','decoded','fixture'),'unknown_training_semantics'),
 ('Ventwind',Quantity('air_temperature',23,'°C','decoded','fixture'),'unknown_training_semantics'),
 ('Windsp',Quantity('air_temperature',23,'°C','decoded','fixture'),'unknown_training_semantics'),
 ('Rain',Quantity('air_temperature',23,'°C','decoded','fixture'),'unknown_training_semantics'),
])
def test_window_dimension_and_training_diagnostics(feature,evidence,reason):
    rows=window();rows[0][feature]=evidence;d=compat.assess_climate_window(rows,farm='f',plot='p',now=NOW)
    from config.settings import SELECTED_FEATURES
    item=d.feature_decisions[0][SELECTED_FEATURES.index(feature)]
    assert reason in item.reasons and item.evidence is evidence
    if feature=='CO2air': assert 'experimental_estimate' in item.reasons
    assert not item.physical_model_eligible and d.evidence is rows


@pytest.mark.parametrize('environment,scenario',[
 ('open_field','recommend_crop'),('open_field','plant_selected_crop'),
 ('greenhouse','recommend_crop'),('greenhouse','plant_selected_crop'),
 ('open_field','monitor_existing_crop')])
def test_non_climate_journeys_never_invoke_cycle(environment,scenario,tmp_path,monkeypatch):
    import api.app as app
    from api.unified_workflow import WorkflowRequest, _result
    from services.persistence import GreenhouseStore
    from test_six_journey_contracts import _req
    monkeypatch.setattr(app,'store',GreenhouseStore(tmp_path/'separate.sqlite'))
    def prohibited(*args,**kwargs): raise AssertionError('climate cycle is not applicable')
    monkeypatch.setattr(app,'run_cycle',prohibited)
    req=_req(environment,scenario,None if scenario=='recommend_crop' else 'tomato')
    out=_result(WorkflowRequest.model_validate(req))
    assert out['safety']['actuator_execution_performed'] is False
    assert 'team_climate_model' not in out['executed_components']
    assert 'rule3_team_greenhouse' not in out['executed_components']


def test_unexpected_cycle_runtime_error_propagates(tmp_path,monkeypatch):
    import api.app as app
    from api.unified_workflow import WorkflowRequest, _result
    from services.persistence import GreenhouseStore
    monkeypatch.setattr(app,'store',GreenhouseStore(tmp_path/'separate.sqlite'))
    monkeypatch.setattr(app,'_buffer_for',lambda *a: type('Ready',(),{'is_ready':lambda self:True})())
    def broken(_): raise RuntimeError('unexpected internal climate fault')
    monkeypatch.setattr(app,'run_cycle',broken)
    request=WorkflowRequest.model_validate({'environment':'greenhouse','scenario':'monitor_existing_crop',
        'crop':'tomato','farm':'f','plot':'p','run_climate_cycle':True})
    with pytest.raises(RuntimeError,match='unexpected internal climate fault'): _result(request)


RAW_EXPECTED = {
 'Tair':('air_temperature','°C'), 'Rhair':('relative_humidity','%RH'),
 'CO2air':('co2_concentration','ppm'), 'VentLee':(None,None), 'Ventwind':(None,None),
 'Tout':('air_temperature','°C'), 'Rhout':('relative_humidity','%RH'),
 'Windsp':(None,None), 'Rain':(None,None), 'Iglob':('irradiance','W/m²')}


def test_independent_raw_contract_against_generator_and_real_source_mapping():
    import json
    from config.settings import SELECTED_FEATURES, REQUIRED_READINGS, READING_INTERVAL_MINUTES, READING_INTERVAL_TOLERANCE_SECONDS
    root=Path(__file__).resolve().parents[1]
    mapping=json.loads((root/'config/feature_mapping.json').read_text())
    config=json.loads((root/'config/model_config.json').read_text())
    meta=json.loads((root/'artifacts/metadata.json').read_text())
    matrix=compat._feature_matrix(); rows={r['family']:r for r in matrix['s2_contract_coverage']}
    assert list(RAW_EXPECTED)==SELECTED_FEATURES==mapping['model_contract']['features']==meta['selected_features']
    assert (REQUIRED_READINGS,READING_INTERVAL_MINUTES,READING_INTERVAL_TOLERANCE_SECONDS)==(6,5,6)
    assert config['input']['forecast_horizon_minutes']==mapping['model_contract']['forecast_horizon_minutes']==10
    for name,(kind,unit) in RAW_EXPECTED.items():
        contract=matrix['contracts'][name]; spec=mapping['features'][name]
        assert (contract['quantity'],contract['unit'])==(kind,unit)
        assert spec['required_for_model'] is True
        assert all(src['key']==name and src['unit']==unit for src in spec['sources'])
        row=rows['raw_'+name]
        assert row['category']==('raw_climate_measurement' if kind else 'unknown_training_semantics')
        assert row['path']=='readings[0..5].'+name
        assert row['final_disposition']=='EXPLICIT_UNAVAILABLE_HANDLING_VERIFIED'
        assert 'required' in row['required_optional_conditional'] and row['inventory_availability']


@pytest.mark.parametrize('feature',list(RAW_EXPECTED))
def test_each_raw_feature_through_sensor_mapping_and_merger(feature):
    from data_collection.sensors_manager import SensorsManager
    from data_collection.data_merger import DataMerger
    evidence=typed();r=window()[0]; r[feature]=evidence
    features={k:v for k,v in r.items() if k!='timestamp'}
    for call in (lambda:SensorsManager().process_reading({'timestamp':r['timestamp'],'features':features}),
                 lambda:DataMerger().merge(r,{})):
        with pytest.raises(compat.EvidenceNotEligible) as exc: call()
        assert exc.value.decision.evidence is evidence
        assert exc.value.decision.consumer_feature==feature
        assert not exc.value.decision.physical_model_eligible


def test_real_registered_rule3_valid_positional_keyword_and_mixed_calls():
    now=datetime.now(timezone.utc)
    values=['tomato','vegetative',now,Reading(24,'°C',now),Reading(60,'%RH',now)]
    a=assess_greenhouse(*values,now=now)
    b=assess_greenhouse(crop=values[0],stage=values[1],local_dt=values[2],air_t=values[3],air_rh=values[4],now=now)
    c=assess_greenhouse(*values[:3],air_t=values[3],air_rh=values[4],now=now)
    assert a.to_dict()==b.to_dict()==c.to_dict()
    assert a.rule in ('3_greenhouse','rule3_greenhouse')


def test_rule3_typed_guard_precedes_callable_execution(monkeypatch):
    import functools
    original=core._load_callable; calls=[]
    def loader(name,key,entry):
        fn=original(name,key,entry)
        @functools.wraps(fn)
        def spy(*args,**kwargs):
            calls.append(True)
            return fn(*args,**kwargs)
        return spy
    monkeypatch.setattr(core,'_load_callable',loader)
    q=typed()
    with pytest.raises(compat.EvidenceNotEligible) as exc:
        assess_greenhouse('tomato','vegetative',NOW,Reading(q,'°C'),None)
    assert not calls and exc.value.decision.evidence is q
    assess_greenhouse('tomato','vegetative',NOW,None,None,now=NOW)
    assert calls==[True]


def test_normalization_uses_verified_signature_parameter_names_not_indices():
    sig=inspect.signature(lambda air_rh,air_t: None)
    assert compat._consumer_feature('rule3','args[0].value',rule3_signature=sig)=='rule3.air_humidity'
    assert compat._consumer_feature('rule3','args[1].value',rule3_signature=sig)=='rule3.air_temperature'
    assert compat._consumer_feature('rule3','args[2]',rule3_signature=sig)=='rule3.unmapped_input'


@pytest.mark.parametrize('field,expected', [('timestamp','rule3.ppfd_sample_time'),
 ('unit','rule3.reading_unit'),('method','rule3.reading_method'),
 ('quality','rule3.reading_quality'),('source','rule3.reading_source')])
def test_real_rule3_ppfd_timestamp_and_metadata(field,expected):
    q=typed(); now=datetime.now(timezone.utc);reading=Reading(200,'µmol/m²/s',now)
    if field=='timestamp': series=[(q,reading)]; expected_path='args[5][0][0]'
    else:
        setattr(reading,field,q);series=[(now,reading)];expected_path='args[5][0][1].'+field
    with pytest.raises(compat.EvidenceNotEligible) as exc:
        assess_greenhouse('tomato','vegetative',now,None,None,series)
    assert exc.value.path==expected_path and exc.value.decision.consumer_feature==expected
    assert exc.value.decision.evidence is q and exc.value.decision.dimensional_status=='non_measurement'


@pytest.mark.parametrize('field,expected', [('air_temperature','rule3.air_temperature'),
 ('air_humidity','rule3.air_humidity'),('outside_temperature','rule3.outside_temperature'),
 ('outside_humidity','rule3.outside_humidity'),('co2','rule3.co2'),
 ('ppfd_series','rule3.ppfd'),('lux_series','rule3.lux')])
def test_real_greenhouse_request_readings_classified_and_identity_preserved(field,expected):
    q=typed(); item={'value':q,'unit':'°C','timestamp':NOW.isoformat()}
    reading=[item] if field.endswith('_series') else item
    with pytest.raises(compat.EvidenceNotEligible) as exc:
        evaluate_request({'api_version':'1.0','mode':'greenhouse_monitoring',
                          'context':{},'config':{},'readings':{field:reading}})
    assert exc.value.decision.consumer_feature==expected and exc.value.decision.evidence is q
    assert not exc.value.decision.physical_model_eligible


# Consumer and path inventory transcribed separately from implementation reads.
S2_FAMILIES = {
 'history':('history_quality','six chronological rows + per-source timestamps/profile'),
 'tomato_engineering':('derived_model_features','scaled 6x10 -> 60 raw + 60 statistics'),
 'tomato_output':('model_output','Predicted_Tair / Predicted_Tair_CatBoost / Predicted_Rhair'),
 'cucumber_engineering':('derived_model_features','60 flat + two cyclical + d1/d3/d5/mean/std/slope'),
 'cucumber_output':('model_output','Tair / RHair mean of three deltas'),
 'routing':('applicability_context','crop-selected model'),
 'rule3_air':('physical_measurement','air_t / air_rh'),
 'rule3_outside':('physical_measurement','outside_t / outside_rh'),
 'rule3_co2':('physical_measurement','co2'),
 'lux_ppfd':('light_measurement','lux_series / ppfd_series'),
 'dli':('derived_light','ppfd_series / ppfd_log'),
 'vpd':('derived_air_vpd','air_t + air_rh'),
 'rule3_forecast':('derived_forecast','config.forecast.temp_10m / rh_10m'),
 'rule3_context':('applicability_context','crop / stage / local_dt / ppfd_log / profile_file'),
 'rule3_device':('device_context','config.devices.{vent,fan}.{readable,healthy,state,last_changed_at}'),
 'rule3_soil':('advisory_context','soil_result.status'),
 'workflow':('workflow_applicability','greenhouse monitor / independent Rule4')}


def _callable_from_path(path):
    import importlib
    parts=path.split('.')
    for i in range(len(parts)-1,0,-1):
        try: obj=importlib.import_module('.'.join(parts[:i]))
        except ModuleNotFoundError: continue
        for component in parts[i:]: obj=getattr(obj,component)
        return callable(obj)
    return False


def audit_s2_families(matrix):
    rows=matrix['s2_contract_coverage'];names=[r['family'] for r in rows]
    assert len(names)==len(set(names)) and set(names)==set(S2_FAMILIES)|{'raw_'+x for x in RAW_EXPECTED}
    for row in rows:
        if row['family'] in S2_FAMILIES:
            assert (row['category'],row['path'])==S2_FAMILIES[row['family']]
        assert row['final_disposition'] in ('IMPLEMENTED_AND_VERIFIED','EXPLICIT_UNAVAILABLE_HANDLING_VERIFIED','NOT_APPLICABLE_WITH_REASON')
        assert _callable_from_path(row['consumer'])
        for entry in row['entry_point'].split(' / '): assert _callable_from_path(entry),entry
        for key in ('type_unit_shape','source_method','time_location','training_semantics','inventory_availability','missing_incompatible','compatibility_decision','executable_test'):
            assert row[key],(row['family'],key)


def test_finite_s2_consumer_family_audit_and_category_mutation():
    matrix=compat._feature_matrix();audit_s2_families(matrix)
    mutated=copy.deepcopy(matrix)
    next(r for r in mutated['s2_contract_coverage'] if r['family']=='rule3_forecast')['category']='physical_measurement'
    with pytest.raises(AssertionError): audit_s2_families(mutated)
