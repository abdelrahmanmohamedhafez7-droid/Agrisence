"""Dynamic profile grammar: structured identities, no new authority."""
import copy
import json
from pathlib import Path

import pytest
from iot.sensor_math_reference import Quantity
from preprocessing import feature_compatibility as compat
from rules.profile_validator import validate_profiles
from services import preplanting_service
from services.core_component_registry import invoke, selected

BASE=json.loads(Path('config/profiles_dynamic_draft.json').read_text())


def dynamic_profile(crop='custom_review', stage='flowering'):
    p=copy.deepcopy(BASE)
    p['crops'][crop]=copy.deepcopy(p['crops']['tomato'])
    p['crops'][crop]['metadata']['id']=crop
    air=p['crops'][crop]['environments']['greenhouse']['environmental_requirements']['air']
    air[stage]=copy.deepcopy(air['vegetative'])
    assert validate_profiles(p)['valid']
    return p


def cpath(crop='custom_review', field='min', criterion='ph', env='open_field'):
    return ('crops',crop,'environments',env,'measurements',criterion,field)


def spath(crop='custom_review',stage='flowering',period='day'):
    return ('crops',crop,'environments','greenhouse','environmental_requirements','air',stage,period,'t',0)


def set_path(p, parts, value):
    parent=p
    for part in parts[:-1]: parent=parent[part]
    parent[parts[-1]]=value


def resolve(p,parts): return compat._resolve_dynamic_profile(p,parts)


def display(parts):
    path='profile_data'
    for key in parts:
        path = path+'['+str(key)+']' if isinstance(key,int) else compat._path_child(path,key)
    return path


def test_r3_dynamic_crop_and_stage_use_real_context():
    p=dynamic_profile()
    for parts,feature in [(cpath(),'rule2.profile_ph_min'),(spath(),'rule2.profile_air_threshold')]:
        assert resolve(p,parts)=={'status':'mapped','feature':feature}
        assert compat._consumer_feature('rule2', display(parts),profile=p,segments=parts)==feature
    assert resolve(p,cpath('fabricated'))['status']=='missing_context'
    assert resolve(p,spath(stage='fabricated'))['status']=='missing_context'
    assert compat._consumer_feature('rule2','args[0].crops.custom_review.environments.open_field.measurements.ph.min')=='rule2.unmapped_input'


@pytest.mark.parametrize('interpretation,field,value',[
 ('range','min',6),('range','max',7),('maximum_threshold','max',7),
 ('minimum_threshold','min',6),('target','value',6.5),('target','tolerance',0.4)])
def test_valid_interpretations_and_optional_fields(interpretation,field,value):
    p=dynamic_profile(); spec=p['crops']['custom_review']['environments']['open_field']['measurements']['ph']
    spec.update(interpretation=interpretation, **{field:value})
    if interpretation == 'target': spec.setdefault('value',6.5)
    assert validate_profiles(p)['valid']
    result=resolve(p,cpath(field=field))
    assert result['status']=='mapped'
    assert compat._feature_matrix()['contracts'][result['feature']]['compatibility_role']=='non_measurement'
    spec.pop('review_note',None)
    assert resolve(p,cpath(field='review_note'))=={'status':'optional_absent','feature':'rule2.profile_measurement_descriptor'}


def test_profile_structural_context_and_unknown_criterion_fail_closed():
    p=dynamic_profile()
    assert resolve(p,cpath(criterion='unrelated'))['status']=='unmapped'
    assert resolve(p,cpath(field='unrelated'))['status']=='unmapped'
    assert resolve(p,spath(period='fabricated'))['status']=='missing_context'
    assert resolve(p,cpath(env='bogus'))['status']=='invalid_context'
    p['crops']['custom_review']['supported_environments']=['greenhouse']
    assert resolve(p,cpath())['status']=='invalid_context'
    assert resolve(None,cpath())['status']=='invalid_context'
    assert resolve(p,('crops','custom_review','environments','open_field','unrelated','ph','min'))['status']=='unmapped'


def test_real_keys_with_delimiters_are_unambiguous_and_escaped():
    crop='custom.review[0]'; stage='flowering.day[0]'
    p=dynamic_profile(crop,stage)
    assert resolve(p,cpath(crop))['status']=='mapped'
    assert resolve(p,spath(crop,stage))['status']=='mapped'
    assert resolve(p,cpath('custom'))['status']=='missing_context'
    q=Quantity('soil_ph',6,'pH','decoded','synthetic');set_path(p,spath(crop,stage),q)
    with pytest.raises(compat.EvidenceNotEligible) as err:
        compat.guard_consumer_evidence('rule2',p)
    assert '["custom.review[0]"]' in err.value.path and '["flowering.day[0]"]' in err.value.path
    assert err.value.decision.consumer_feature=='rule2.profile_air_threshold'
    assert err.value.decision.evidence is q and err.value.decision.dimensional_status=='non_measurement'
    assert 'profile_context_invalid_profile' in err.value.decision.reasons
    assert not err.value.decision.physical_model_eligible


def test_missing_grammar_and_ambiguous_grammar_fail_mutation(monkeypatch):
    p=dynamic_profile(); path=cpath()
    original=compat._feature_matrix()
    matching=[entry for entry in original['dynamic_profile_grammar'] if entry['segments']==['crops','$crop','environments','$environment','measurements','ph','min']]
    assert len(matching)==1
    altered=copy.deepcopy(original)
    altered['dynamic_profile_grammar']=[entry for entry in altered['dynamic_profile_grammar'] if entry not in matching]
    monkeypatch.setattr(compat,'_feature_matrix',lambda:altered)
    assert resolve(p,path)['status']=='unmapped'
    altered=copy.deepcopy(original); extra=copy.deepcopy(matching[0]);extra['feature']='rule2.ph'; altered['dynamic_profile_grammar'].append(extra)
    monkeypatch.setattr(compat,'_feature_matrix',lambda:altered)
    assert resolve(p,path)['status']=='ambiguous'
    with pytest.raises(ValueError,match='ambiguous compatibility mapping'):
        compat._consumer_feature('rule2',display(path),profile=p,segments=path)


@pytest.mark.parametrize('keyword',[False,True])
@pytest.mark.parametrize('parts',[cpath(),spath()])
def test_actual_v3_wrapper_rejects_typed_configuration_before_invoke(keyword,parts,monkeypatch):
    p=dynamic_profile(); q=Quantity('soil_ph',6,'pH','decoded','synthetic');set_path(p,parts,q)
    calls=[]; original=preplanting_service.invoke
    def spy(*args,**kwargs): calls.append((args,kwargs)); return original(*args,**kwargs)
    monkeypatch.setattr(preplanting_service,'invoke',spy)
    with pytest.raises(compat.EvidenceNotEligible) as error:
        if keyword: preplanting_service.evaluate_crops(profile_data=p,environment='greenhouse',soil_result={})
        else: preplanting_service.evaluate_crops(p,environment='greenhouse',soil_result={})
    assert not calls and error.value.decision.evidence is q
    assert error.value.decision.dimensional_status=='non_measurement'
    assert 'profile_context_invalid_profile' in error.value.decision.reasons
    assert not error.value.decision.actuator_authorized


@pytest.mark.parametrize('keyword',[False,True])
def test_real_registered_v3_preserves_scalar_dynamic_profile_behavior(keyword):
    p=dynamic_profile();assert selected('rule2')[0]=='rule2_comprehensive_v3'
    soil={'readings':{'ph':{'value':6.3,'unit':'pH','quality':'ok'}},'soil_context':{'growing_medium':'mineral_soil'}}
    args={'environment':'greenhouse','soil_result':soil,'target_crop':'custom_review',
          'stage':'flowering','period':'day','environmental_observations':{'air_temperature':25,'air_humidity':60}}
    expected=invoke('rule2',p,**args)
    actual=(preplanting_service.evaluate_crops(profile_data=p,**args) if keyword else preplanting_service.evaluate_crops(p,**args))
    assert actual==expected and actual['rule']=='rule2_crop_suitability'
    assert actual['ranked_crops'][0]['crop_id']=='custom_review'
    assert not actual.get('device_actions_executed',False)


def test_positional_and_keyword_profile_conflict_is_invalid():
    p=dynamic_profile()
    with pytest.raises(ValueError,match='ambiguous Rule2 profile_data'):
        compat.guard_consumer_evidence('rule2',p,profile_data=p)


def test_mismatched_text_and_structured_identity_is_rejected():
    p=dynamic_profile(crop='tomato.evil')
    parts=cpath('tomato.evil')
    with pytest.raises(ValueError,match='ambiguous structured profile path'):
        compat._consumer_feature('rule2','profile_data.crops.tomato.evil.environments.open_field.measurements.ph.min',profile=p,segments=parts)
    assert compat._consumer_feature('rule2',display(parts),profile=p,segments=parts)=='rule2.profile_ph_min'


def test_static_and_dynamic_mapping_collision_is_rejected(monkeypatch):
    p=dynamic_profile(); parts=cpath(); path=display(parts)
    matrix=copy.deepcopy(compat._feature_matrix())
    import re
    matrix['path_aliases'].append({'consumer':'rule2','pattern':'^'+re.escape(path)+'$', 'feature':'rule2.ph'})
    monkeypatch.setattr(compat,'_feature_matrix',lambda:matrix)
    with pytest.raises(ValueError,match='ambiguous compatibility mapping'):
        compat._consumer_feature('rule2',path,profile=p,segments=parts)


def test_unknown_criterion_and_invalid_profile_are_rejected_without_invoking(monkeypatch):
    p=dynamic_profile(); spec=p['crops']['custom_review']['environments']['open_field']['measurements']
    spec['unrelated']=copy.deepcopy(spec['ph']); spec['unrelated']['min']=Quantity('soil_ph',6,'pH','decoded','synthetic')
    assert resolve(p,cpath(criterion='unrelated'))['status']=='unmapped'
    called=[];monkeypatch.setattr(preplanting_service,'invoke',lambda *a,**kw: called.append(True))
    with pytest.raises(compat.EvidenceNotEligible) as err:
        preplanting_service.evaluate_crops(p,environment='open_field',soil_result={})
    assert not called and err.value.decision.consumer_feature=='rule2.unmapped_input'
    assert 'profile_context_unmapped' in err.value.decision.reasons
    assert not err.value.decision.physical_model_eligible


def test_checked_in_leaf_corpus_agrees_with_structured_resolution():
    from test_f02_b3_2_s1_r3 import profile_leaves
    # Enumerate actual objects as tuples: delimiter-bearing keys cannot be
    # mistaken for multiple nested keys. Static corpus test remains in R3.
    leaves=[]
    def walk(value,parts,path):
        if isinstance(value,dict):
            for key,child in value.items(): walk(child,parts+(key,),compat._path_child(path,key))
        elif isinstance(value,list):
            for index,child in enumerate(value): walk(child,parts+(index,),path+f'[{index}]')
        else: leaves.append((parts,path))
    for crop,item in BASE['crops'].items():
        walk(item,('crops',crop),compat._path_child('args[0].crops',crop))
    assert len(leaves)==len(list(profile_leaves(BASE['crops'],'args[0].crops')))==1736
    for parts,path in leaves:
        dynamic=resolve(BASE,parts)
        assert dynamic['status']=='mapped',path
        assert dynamic['feature']==compat._consumer_feature('rule2',path),path


def test_finite_grammar_semantics_against_independent_contract():
    # Independent family vocabulary derived from validator/Rule2 reads, not
    # dynamically copied from generator's profile vocabulary or the matrix.
    # Each boundary may describe the same structured path differently;
    # keep the complete and duplicate-free Rule2 schema independently tested.
    grammar=[item for item in compat._feature_matrix()['dynamic_profile_grammar'] if item['boundary']=='rule2']
    lookup={tuple(item['segments']):item['feature'] for item in grammar}
    assert len(lookup)==len(grammar)
    crop=('crops','$crop'); env=crop+('environments','$environment')
    assert lookup[crop+('supported_environments','$index')]=='rule2.profile_applicability'
    assert lookup[env+('allowed_media','$index')]=='rule2.profile_applicability'
    groups={
        'measurement_method':('methods','methods_matric_potential'),
        'measurement_applicability':('media',),
        'measurement_provenance':('reference_ids','review_status','status'),
        'measurement_descriptor':('unit','interpretation','review_note','note','honesty','calibration_requirement',
            'methods_capacitance_calibration_required','methods_gravimetric_evidence_required','anchor_provenance'),
        'measurement_threshold':('value','tolerance','critical_min','critical_max','stress_min','stress_max','good_min','good_max')}
    for criterion in ('ph','ec','soil_moisture','soil_temperature'):
        root=env+('measurements',criterion)
        for bound in ('min','max'):
            assert lookup[root+(bound,)]==f'rule2.profile_{criterion}_{bound}'
        for category,fields in groups.items():
            for field in fields:
                assert lookup[root+(field,)]=='rule2.profile_'+category
                if field in ('methods','methods_matric_potential','media','reference_ids'):
                    assert lookup[root+(field,'$index')]=='rule2.profile_'+category
    for metric in ('t','rh'):
        assert lookup[env+('environmental_requirements','air','$stage','$period',metric,'$index')]=='rule2.profile_air_threshold'
    for criterion in ('co2_ppm','dli_mol'):
        for field in ('min','max','good_min','good_max','high_quality_min'):
            assert lookup[env+('environmental_requirements',criterion,field)]=='rule2.profile_environmental_threshold'
    assert all(compat._feature_matrix()['contracts'][entry['feature']]['compatibility_role']=='non_measurement' for entry in grammar)


def test_source_identity_and_transformation_history_are_unverified_not_authority():
    from iot.sensor_math_reference import source_result, convert_measurement
    from test_f02_b3_2_feature_compatibility import sample, NOW
    src=sample(kind='soil_ec',unit='µS/cm',value=1000,sensor='ZTS-3002',method='saturated_paste')
    source=source_result(src); converted=convert_measurement(source,'dS/m')
    plain=compat.assess_candidate('rule2.ec',source,farm='f',plot='p',now=NOW)
    result=compat.assess_candidate('rule2.ec',converted,farm='f',plot='p',now=NOW)
    assert result.evidence is converted and result.provenance_status=='identity_claimed_unverified'
    assert 'transformation_history_claimed_unverified' in result.reasons
    assert result.scope_status=='reported_match_unverified' and result.time_status=='freshness_not_established'
    assert result.method_status=='reported_comparable_unverified'
    assert not result.physical_model_eligible and not result.actuator_authorized
    assert plain.outcome==result.outcome=='unavailable'
    missing=Quantity('soil_ph',6,'pH','decoded','synthetic')
    d=compat.assess_candidate('rule1.ph',missing)
    assert 'missing_profile_identity' in d.reasons and 'transformation_history_not_established' in d.reasons
    assert d.provenance_status=='missing_profile'


def test_dynamic_grammar_equals_finite_independent_rule2_schema():
    expected={}
    def add(parts,feature):
        assert parts not in expected
        expected[parts]=feature
    crop=('crops','$crop'); env=crop+('environments','$environment')
    # Transcribed from validator and delegated evaluator object reads, not the
    # generated vocabulary. Dynamic identities remain real-key constrained.
    containers=((('crops',),'crops'),(crop,'crop'),(crop+('metadata',),'metadata'),
        (crop+('environments',),'environments'),(env,'environment'),
        (env+('measurements',),'measurements'),
        *((env+('measurements',name),'measurement_spec') for name in ('ph','ec','soil_moisture','soil_temperature')),
        (env+('weather',),'weather'),(env+('weather','temperature_c'),'temperature_profile'),
        (env+('environmental_requirements',),'requirements'),
        (env+('environmental_requirements','air'),'air'),
        (env+('environmental_requirements','air','$stage'),'air_stage'),
        (env+('environmental_requirements','air','$stage','$period'),'air_period'),
        *((env+('environmental_requirements',name),'environmental_spec') for name in ('co2_ppm','dli_mol')),
        (('reference_registry',),'reference_registry'),(('reference_registry','$reference'),'reference'))
    assert len(containers)==20
    for parts,name in containers: add(parts,'rule2.profile_container_'+name)
    for field in ('id','display_name','scientific_name','category','lifecycle','planting_season','enabled','data_status','frost_sensitive','archived_legacy'):
        add(crop+('metadata',field),'rule2.profile_metadata')
    for field in ('aliases','preferred_months','supported_regions'):
        add(crop+('metadata',field),'rule2.profile_metadata')
        add(crop+('metadata',field,'$index'),'rule2.profile_metadata')
    for parts in (crop+('supported_environments',),env+('allowed_media',)):
        add(parts,'rule2.profile_applicability');add(parts+('$index',),'rule2.profile_applicability')
    fields={
     'measurement_method':('methods','methods_matric_potential'),
     'measurement_applicability':('media',),
     'measurement_provenance':('reference_ids','review_status','status'),
     'measurement_descriptor':('unit','interpretation','review_note','note','honesty','calibration_requirement','methods_capacitance_calibration_required','methods_gravimetric_evidence_required','anchor_provenance'),
     'measurement_threshold':('value','tolerance','critical_min','critical_max','stress_min','stress_max','good_min','good_max')}
    for criterion in ('ph','ec','soil_moisture','soil_temperature'):
        root=env+('measurements',criterion)
        for field in ('min','max'): add(root+(field,),f'rule2.profile_{criterion}_{field}')
        for family,names in fields.items():
            for name in names:
                add(root+(name,),f'rule2.profile_{family}')
                if name in ('methods','methods_matric_potential','media','reference_ids'):
                    add(root+(name,'$index'),f'rule2.profile_{family}')
    weather=env+('weather','temperature_c')
    for field in ('optimal',):
        add(weather+(field,),'rule2.profile_weather_threshold');add(weather+(field,'$index'),'rule2.profile_weather_threshold')
    for field in ('stress_min','stress_max'):add(weather+(field,),'rule2.profile_weather_threshold')
    for field in ('unit','note','review_note'):add(weather+(field,),'rule2.profile_weather_metadata')
    add(weather+('source_ids',),'rule2.profile_weather_metadata');add(weather+('source_ids','$index'),'rule2.profile_weather_metadata')
    for metric in ('t','rh'):
        root=env+('environmental_requirements','air','$stage','$period',metric)
        add(root,'rule2.profile_air_threshold');add(root+('$index',),'rule2.profile_air_threshold')
    for criterion in ('co2_ppm','dli_mol'):
        for field in ('min','max','good_min','good_max','high_quality_min'):
            add(env+('environmental_requirements',criterion,field),'rule2.profile_environmental_threshold')
    add(('schema_version',),'rule2.reference_metadata')
    from rules.profile_validator import EVIDENCE_FIELDS
    for field in set(EVIDENCE_FIELDS) | {'verified','description','source_type','review_note'}:
        add(('reference_registry','$reference',field),'rule2.reference_metadata')
    # Preserve the exact Rule2 oracle while allowing independently checked
    # consumer-specific grammar entries for other boundaries.
    rows=[row for row in compat._feature_matrix()['dynamic_profile_grammar'] if row['boundary']=='rule2']
    actual={tuple(row['segments']):row['feature'] for row in rows}
    assert len(actual)==len(rows)
    assert actual==expected


def test_dynamic_reference_id_with_delimiter_is_a_single_structured_key():
    p=dynamic_profile(); old=next(iter(p['reference_registry']))
    name='reference.with[delimiters]';p['reference_registry'][name]=copy.deepcopy(p['reference_registry'][old])
    parts=('reference_registry',name,'publisher')
    assert validate_profiles(p)['valid'] and resolve(p,parts)['status']=='mapped'
    q=Quantity('soil_ph',6,'pH','decoded','synthetic');set_path(p,parts,q)
    with pytest.raises(compat.EvidenceNotEligible) as err: compat.guard_consumer_evidence('rule2',profile_data=p)
    assert '["reference.with[delimiters]"]' in err.value.path
    assert err.value.decision.consumer_feature=='rule2.reference_metadata' and err.value.decision.evidence is q
    assert not err.value.decision.physical_model_eligible

    # The profile validator admits extra string dayparts and arbitrary
    # nonempty JSON object keys. Structured segments—not dot-splitting—must
    # keep the selected stage, period, and reference key distinct.
    profile=dynamic_profile(crop='custom.review[0]',stage='flowering.day[2]')
    air=profile['crops']['custom.review[0]']['environments']['greenhouse']['environmental_requirements']['air']
    period='photoperiod.with[delimiter]'
    air['flowering.day[2]'][period]=copy.deepcopy(air['flowering.day[2]']['day'])
    assert validate_profiles(profile)['valid']
    stage_parts=('crops','custom.review[0]','environments','greenhouse',
                 'environmental_requirements','air','flowering.day[2]',period,'t',0)
    assert resolve(profile,stage_parts)=={'status':'mapped','feature':'rule2.profile_air_threshold'}
    shown='profile_data'
    for part in stage_parts:
        shown=shown+f'[{part}]' if isinstance(part,int) else compat._path_child(shown,part)
    assert compat._consumer_feature('rule2',shown,profile=profile,segments=stage_parts)=='rule2.profile_air_threshold'

    # Python-only non-string keys are accepted by validate_profiles(), but do
    # not belong to the JSON Rule2 key grammar. A bytes key used to render the
    # same path as its repr string; type-tagging keeps both actual paths unique.
    python_profile=dynamic_profile()
    byte_key=b'faostat.reference'
    same_repr_string=repr(byte_key)
    registry=python_profile['reference_registry']
    template=copy.deepcopy(registry[next(iter(registry))])
    registry[byte_key]=copy.deepcopy(template)
    registry[same_repr_string]=copy.deepcopy(template)
    assert validate_profiles(python_profile)['valid']
    byte_path=compat._path_child('profile_data.reference_registry',byte_key)
    string_path=compat._path_child('profile_data.reference_registry',same_repr_string)
    assert byte_path!=string_path
    for key,expected_path in ((byte_key,byte_path),(same_repr_string,string_path)):
        candidate=copy.deepcopy(python_profile)
        marker=Quantity('soil_ph',6,'pH','decoded','synthetic')
        candidate['reference_registry'][key]['publisher']=marker
        with pytest.raises(compat.EvidenceNotEligible) as caught:
            compat.guard_consumer_evidence('rule2',profile_data=candidate)
        assert caught.value.decision.evidence is marker
        assert caught.value.path==expected_path+'.publisher'
        expected_feature=('rule2.unmapped_input' if key==byte_key else 'rule2.reference_metadata')
        assert caught.value.decision.consumer_feature==expected_feature

    integer_stage_profile=dynamic_profile()
    stage_air=(integer_stage_profile['crops']['custom_review']['environments']['greenhouse']
               ['environmental_requirements']['air'])
    stage_air[7]=copy.deepcopy(stage_air['flowering'])
    stage_air[7]['day']['diagnostic']=None
    integer_parts=('crops','custom_review','environments','greenhouse',
                   'environmental_requirements','air',7,'day','t',0)
    assert validate_profiles(integer_stage_profile)['valid']
    assert resolve(integer_stage_profile,integer_parts)=={'status':'unmapped','feature':None}
    marker=Quantity('soil_ph',6,'pH','decoded','synthetic')
    stage_air[7]['day']['diagnostic']=marker
    with pytest.raises(compat.EvidenceNotEligible) as caught:
        compat.guard_consumer_evidence('rule2',profile_data=integer_stage_profile)
    assert caught.value.decision.evidence is marker
    assert caught.value.decision.consumer_feature=='rule2.unmapped_input'
    assert '.air[7].day' in caught.value.path


def test_preplanting_capability_schema_has_exact_non_measurement_contracts():
    from services.greenhouse_structural_context import CAPABILITY_FIELDS
    for field, spec in CAPABILITY_FIELDS.items():
        path='args[0].greenhouse_capability.'+field
        feature=compat._consumer_feature('preplanting',path)
        assert feature=='preplanting.capability_'+field
        contract=compat._feature_matrix()['contracts'][feature]
        assert contract['input_type']==spec['kind'] and contract['compatibility_role']=='non_measurement'
    assert compat._consumer_feature('preplanting','args[0].greenhouse_capability.unrelated')=='preplanting.unmapped_input'
    from test_six_journey_contracts import _req
    payload=_req('greenhouse','plant_selected_crop','tomato')
    payload['target_crop']='tomato'
    q=Quantity('soil_ph',6,'pH','decoded','synthetic')
    payload['greenhouse_capability']={'ventilation_type':q}
    with pytest.raises(compat.EvidenceNotEligible) as err:
        preplanting_service.evaluate_preplanting(payload)
    assert err.value.decision.consumer_feature=='preplanting.capability_ventilation_type'
    assert err.value.decision.evidence is q and err.value.decision.dimensional_status=='non_measurement'
    assert not err.value.decision.physical_model_eligible


def test_preplanting_method_context_is_not_a_sensor_measurement():
    for field in ('ph','ec','soil_moisture','soil_temperature'):
        feature=compat._consumer_feature('preplanting','args[0].measurement_methods.'+field)
        assert feature=='rule2.method_'+field
        assert compat._feature_matrix()['contracts'][feature]['compatibility_role']=='non_measurement'


def test_nutrient_and_texture_metadata_are_distinct_from_values():
    metadata=('unit','method','verification_status','timestamp','sample_reference',
              'sample_depth','lab_extraction_method','source','reported_as',
              'measurement_basis','medium_context')
    q=Quantity('soil_ph',6,'pH','decoded','synthetic')
    for nutrient in ('nitrogen','phosphorus','potassium'):
        for field in metadata:
            expected='nutrition.metadata_'+nutrient+'_'+field
            assert compat._consumer_feature('nutrition',f'structured_nutrients.{nutrient}.{field}')==expected
            assert compat._consumer_feature('rule1',f'soil.nutrients.{nutrient}.{field}')==expected
            assert compat._consumer_feature('greenhouse_request',f'args[0].context.soil_analysis.nutrients.{nutrient}.{field}')==expected
            assert compat._feature_matrix()['contracts'][expected]['compatibility_role']=='non_measurement'
            soil={'nutrients':{nutrient:{'value':12,field:q}},'measurements':{nutrient:20}}
            clean,excluded,_=compat.separate_optional_s1_evidence(soil)
            assert excluded[0][1].evidence is q and excluded[0][1].consumer_feature==expected
            assert excluded[0][1].dimensional_status=='non_measurement'
            assert clean['nutrients'][nutrient]=={'value':None} and soil['nutrients'][nutrient][field] is q
        assert compat._consumer_feature('nutrition',f'structured_nutrients.{nutrient}.value')=='nutrition.structured_'+nutrient
    soil={'particle_size':{'sand_pct':40,'silt_pct':40,'clay_pct':20,'provenance':q}}
    clean,_,excluded=compat.separate_optional_s1_evidence(soil)
    assert clean['particle_size'] is None and soil['particle_size']['provenance'] is q
    assert excluded[0][1].consumer_feature=='texture.provenance'
    assert excluded[0][1].dimensional_status=='non_measurement' and excluded[0][1].evidence is q
    assert compat._consumer_feature('texture','args[0].particle_size.sand_pct')=='texture.particle_size'


# Finite source-derived container families: one real existing key per dynamic
# identity, with delimiters so display text cannot be mistaken for identity.
RULE2_STRUCTURAL_CASES = (
    (('crops',),'crops'),
    (('crops','custom.review[0]'),'crop'),
    (('crops','custom.review[0]','metadata'),'metadata'),
    (('crops','custom.review[0]','environments'),'environments'),
    (('crops','custom.review[0]','environments','greenhouse'),'environment'),
    (('crops','custom.review[0]','environments','greenhouse','measurements'),'measurements'),
    *((('crops','custom.review[0]','environments','greenhouse','measurements',name),'measurement_spec') for name in ('ph','ec','soil_moisture','soil_temperature')),
    (('crops','custom.review[0]','environments','open_field','weather'),'weather'),
    (('crops','custom.review[0]','environments','open_field','weather','temperature_c'),'temperature_profile'),
    (('crops','custom.review[0]','environments','greenhouse','environmental_requirements'),'requirements'),
    (('crops','custom.review[0]','environments','greenhouse','environmental_requirements','air'),'air'),
    (('crops','custom.review[0]','environments','greenhouse','environmental_requirements','air','flowering.day[2]'),'air_stage'),
    (('crops','custom.review[0]','environments','greenhouse','environmental_requirements','air','flowering.day[2]','day'),'air_period'),
    *((('crops','custom.review[0]','environments','greenhouse','environmental_requirements',name),'environmental_spec') for name in ('co2_ppm','dli_mol')),
    (('reference_registry',),'reference_registry'),
    (('reference_registry','reference.with[delimiters]'),'reference'),
)


def _structural_profile():
    profile=dynamic_profile('custom.review[0]','flowering.day[2]')
    crop=profile['crops']['custom.review[0]']
    crop['environments']['open_field']['weather']={'temperature_c':{'optimal':[15,25],'stress_min':5,'stress_max':35}}
    requirements=crop['environments']['greenhouse']['environmental_requirements']
    for name in ('co2_ppm','dli_mol'): requirements[name]={'min':1,'max':2}
    registry=profile['reference_registry']
    registry['reference.with[delimiters]']=copy.deepcopy(registry[next(iter(registry))])
    assert validate_profiles(profile)['valid']
    return profile


@pytest.mark.parametrize('keyword',[False,True],ids=['positional','keyword'])
@pytest.mark.parametrize('parts,family',RULE2_STRUCTURAL_CASES,ids=[f'{i:02d}-{family}' for i,(_parts,family) in enumerate(RULE2_STRUCTURAL_CASES)])
def test_rule2_actual_terminal_structural_container_diagnostic(keyword,parts,family,monkeypatch):
    profile=_structural_profile()
    feature='rule2.profile_container_'+family
    assert compat._resolve_dynamic_profile(profile,parts)=={'status':'mapped','feature':feature}
    marker=Quantity('soil_ph',6,'pH','decoded','synthetic')
    set_path(profile,parts,marker)
    assert compat._resolve_dynamic_profile(profile,parts)=={'status':'invalid_profile','feature':feature}
    invoked=[]
    monkeypatch.setattr(preplanting_service,'invoke',lambda *a,**kw:invoked.append((a,kw)))
    with pytest.raises(compat.EvidenceNotEligible) as caught:
        if keyword: preplanting_service.evaluate_crops(profile_data=profile,environment='greenhouse',soil_result={})
        else: preplanting_service.evaluate_crops(profile,environment='greenhouse',soil_result={})
    expected='profile_data' if keyword else 'args[0]'
    for key in parts: expected=compat._path_child(expected,key)
    assert caught.value.path==expected and caught.value.decision.evidence is marker
    assert caught.value.decision.consumer_feature==feature
    assert caught.value.decision.dimensional_status=='non_measurement'
    assert 'profile_context_invalid_profile' in caught.value.decision.reasons
    assert not caught.value.decision.physical_model_eligible and not caught.value.decision.actuator_authorized
    assert not invoked


def test_rule2_structural_container_fail_closed_controls(monkeypatch):
    profile=_structural_profile()
    parts=('crops','custom.review[0]','environments','greenhouse','measurements','ph')
    assert resolve(profile,('crops','not-real'))['status']=='missing_context'
    assert resolve(profile,('crops','custom.review[0]','missing'))['status']=='unmapped'
    assert resolve(profile,('crops','custom.review[0]','environments','absent'))['status']=='invalid_context'
    assert resolve(profile,('reference_registry','not-real'))['status']=='missing_context'
    bad=copy.deepcopy(profile);bad['crops']['custom.review[0]']['environments']='not a dict'
    assert resolve(bad,parts)['status']=='invalid_context'
    missing=copy.deepcopy(profile);del missing['crops']['custom.review[0]']['metadata']
    assert resolve(missing,('crops','custom.review[0]','metadata'))['status']=='missing_context'
    with pytest.raises(ValueError,match='ambiguous structured profile path'):
        compat._consumer_feature('rule2','profile_data.crops.fake',profile=profile,segments=parts)
    original=compat._feature_matrix(); altered=copy.deepcopy(original)
    match=next(row for row in altered['dynamic_profile_grammar'] if row['boundary']=='rule2' and row['segments']==['crops','$crop'])
    altered['dynamic_profile_grammar'].append({**match,'feature':'rule2.profile_metadata'})
    monkeypatch.setattr(compat,'_feature_matrix',lambda:altered)
    with pytest.raises(ValueError,match='ambiguous compatibility mapping'):
        compat._consumer_feature('rule2',display(('crops','custom.review[0]')),profile=profile,segments=('crops','custom.review[0]'))


def test_rule2_internal_anchor_note_remains_unmapped_and_rejected():
    profile=_structural_profile();parts=('crops','custom.review[0]','environments','greenhouse','measurements','ph','_derived_anchor_note')
    marker=Quantity('soil_ph',6,'pH','decoded','synthetic');set_path(profile,parts,marker)
    assert validate_profiles(profile)['valid']  # permissiveness is not support
    assert resolve(profile,parts)=={'status':'unmapped','feature':None}
    with pytest.raises(compat.EvidenceNotEligible) as caught:
        preplanting_service.evaluate_crops(profile_data=profile,environment='greenhouse',soil_result={})
    assert caught.value.path==display(parts) and caught.value.decision.evidence is marker
    assert caught.value.decision.consumer_feature=='rule2.unmapped_input'
    assert not caught.value.decision.physical_model_eligible and not caught.value.decision.actuator_authorized
