"""S3-R6: independently transcribed finite workflow contract and boundaries.

The transcription is based on WorkflowRequest, _independent_rule4, and the
resolver, not generator definitions. This is not yet a whole-S3 oracle.
"""
import copy
import inspect
import re

import pytest


def workflow_expected():
    expected = {}
    def add(path, feature, category, family, unit=None, quantity=None):
        expected['args[0].'+path] = (feature, category, family, unit, quantity)
    for root,feature,family,unit,quantity in (
        ('moisture','rule4.soil_moisture','workflow_soil_moisture_reading','%VWC','soil_vwc'),
        ('water_level','rule4.water_level','workflow_water_level_reading','%','continuous_water_level')):
        add(root,feature,'measurement',family,unit,quantity)
        add(root+'.value',feature,'measurement',family,unit,quantity)
        for field in ('unit','timestamp','method','quality','source'):
            add(root+'.'+field,'rule4.reading_'+field,'timestamp' if field=='timestamp' else 'reading_metadata','workflow_reading_'+field)
    add('actual_flow_ml','rule4.actual_flow_ml','measurement','workflow_delivered_volume_claim','mL','water_volume')
    add('dose','rule4.context_dose','dose_configuration','workflow_dose_object')
    for name,unit in {'dose_ml':'mL','wait_s':'s','max_cycle_ml':'mL','max_daily_ml':'mL','max_run_s':'s','flow_ml_per_min':'mL/min','min_response_pct':'%VWC'}.items():
        add('dose.'+name,'rule4.dose_'+name,'dose_configuration','workflow_dose_'+name,unit)
    add('state','rule4.context_state','irrigation_state','workflow_state_claim')
    for name,unit in {'daily_used_ml':'mL','cycle_used_ml':'mL','irrigating':None,'last_dose_time':None,'last_dose_ml':'mL','prev_moisture_vwc_pct':'%VWC','cycle_active':None}.items():
        add('state.'+name,'rule4.state_'+name,'timestamp' if name=='last_dose_time' else 'irrigation_state','workflow_state_claim_'+name,unit)
    misc={'medium':('applicability_context','medium',None),'moisture_method':('applicability_context','moisture_method',None),
          'farm':('scope_metadata','scope_farm',None),'plot':('scope_metadata','scope_plot',None),
          'tank_unit':('safety_configuration','tank_unit',None),'low_tank_pct':('safety_configuration','low_tank_claim','%'),
          'tank_max_age_s':('safety_configuration','tank_freshness_claim','s'),'require_flow_feedback':('safety_configuration','feedback_requirement',None),
          'simulation':('advisory_context','simulation_opt_in',None),'simulation_confirmed':('advisory_context','simulation_confirmation',None)}
    for name,(cat,family,unit) in misc.items():add(name,'s3.irrigation_'+name,cat,'workflow_'+family,unit)
    for suffix in ('','type','tank','tank.level_pct','tank.float_switch','network','alternative'):
        p='water_source'+('.'+suffix if suffix else '')
        add(p,'s3.water_'+p.replace('.','_'),'advisory_context','water_source_container')
    groups={'tank.level_pct':('value','unit','timestamp','quality','source'),'tank.float_switch':('state','polarity','timestamp','quality','source'),
            'network':('availability','timestamp','quality','source'),'alternative':('name','availability','timestamp','quality','source')}
    for group,fields in groups.items():
        for field in fields:
            cat='measurement' if (group,field)==('tank.level_pct','value') else 'timestamp' if field=='timestamp' else 'reading_metadata' if field in ('unit','quality','source') else 'device_declaration'
            feature='rule4.water_level' if cat=='measurement' else 's3.water_'+group.replace('.','_')+'_'+field
            add('water_source.'+group+'.'+field,feature,cat,'water_source_'+group.replace('.','_')+'_'+field,'%' if cat=='measurement' else None,'continuous_water_level' if cat=='measurement' else None)
    return expected


def check_workflow_family_oracle(matrix, *, actual_resolver=False):
    from api.unified_workflow import _independent_rule4
    from preprocessing.feature_compatibility import _consumer_feature
    assert tuple(inspect.signature(_independent_rule4).parameters)==('item',)
    expected=workflow_expected()
    rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']=='irrigation']
    # Two exact pairs have the same shared root/value regex.
    assert len(expected)==67 and len(rows)==65
    matched_ids=set()
    for path,fields in expected.items():
        hits=[row for row in rows if re.fullmatch(row['path_pattern'],path)]
        assert len(hits)==1,path
        row=hits[0];matched_ids.add(id(row))
        assert (row['feature'],row['category'],row.get('contract_family'),row.get('unit'),row.get('quantity'))==fields,path
        assert all(row.get(k) for k in ('representation','applicability','validation','missing_behavior','source_method_profile_time_quality_scope','authority_restriction','test'))
        assert not row['validation'].startswith('legacy input follows ') and not row['missing_behavior'].startswith('existing ')
        aliases=[a for a in matrix['path_aliases'] if a['consumer']=='irrigation' and re.fullmatch(a['pattern'],path)]
        assert len(aliases)==1 and aliases[0]['feature']==fields[0],path
        if actual_resolver:assert _consumer_feature('irrigation',path)==fields[0],path
    assert len(matched_ids)==len(rows)
    dose=next(r for r in rows if re.fullmatch(r['path_pattern'],'args[0].dose.wait_s'))
    assert dose['validation']=='simulation uses server-governed default or policy, treating caller value as numeric conflict claim; production Rule4 receives and validates caller dose field'
    assert dose['missing_behavior']=='simulation permits omitted claim but nonnumeric claim raises input error; production Rule4 handles missing or invalid dose field'
    state=next(r for r in rows if re.fullmatch(r['path_pattern'],'args[0].state.last_dose_time'))
    assert state['validation']=='if present parse ISO timestamp or datetime with non-None timezone offset; compare with persisted state'
    assert state['missing_behavior']=='absent allowed; malformed or naive time returns insufficient_data'
    return True


def test_workflow_family_oracle():
    from preprocessing.feature_compatibility import _consumer_feature,_feature_matrix
    assert check_workflow_family_oracle(_feature_matrix(),actual_resolver=True)
    assert _consumer_feature('irrigation','args[0].dose.unknown')=='irrigation.unmapped_input'


@pytest.mark.parametrize('mutation',['row','category','unit','quantity','family_missing','family_wrong','validation','missing','alias','binding','consumer','competing'])
def test_workflow_family_oracle_rejects_mutation(mutation):
    from preprocessing.feature_compatibility import _feature_matrix
    m=copy.deepcopy(_feature_matrix())
    row=next(r for r in m['s3_contract_coverage'] if r['consumer']=='irrigation' and re.fullmatch(r['path_pattern'],'args[0].dose.wait_s'))
    if mutation=='row':m['s3_contract_coverage'].remove(row)
    elif mutation=='family_missing':del row['contract_family']
    elif mutation=='family_wrong':row['contract_family']='wrong'
    elif mutation in ('category','unit','quantity','validation','missing','consumer'):
        row[{'missing':'missing_behavior'}.get(mutation,mutation)]='wrong'
    else:
        alias=next(a for a in m['path_aliases'] if a['consumer']=='irrigation' and re.fullmatch(a['pattern'],'args[0].dose.wait_s'))
        if mutation=='alias':m['path_aliases'].remove(alias)
        elif mutation=='binding':alias['feature']='rule4.dose_dose_ml'
        else:m['path_aliases'].append({**alias,'feature':'rule4.dose_dose_ml'})
    with pytest.raises(AssertionError):check_workflow_family_oracle(m)


@pytest.mark.parametrize('path,feature',[(p, spec[0]) for p,spec in workflow_expected().items()])
def test_workflow_real_boundary_traversal_rejects_typed_evidence(path,feature):
    from api.unified_workflow import WorkflowRequest, _independent_rule4
    from iot.sensor_math_reference import source_result
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_feature_compatibility import sample
    evidence=source_result(sample())
    names=path[len('args[0].'):].split('.')
    root={}; node=root
    for part in names[:-1]:node=node.setdefault(part,{})
    node[names[-1]]=evidence
    request=WorkflowRequest(environment='open_field',scenario='monitor_existing_crop',crop='tomato')
    # The compatibility guard is reached with the original dict, before any
    # scope lookup, state access, policy resolution or reading extraction.
    request.irrigation=root
    with pytest.raises(EvidenceNotEligible) as exc:_independent_rule4(request)
    assert exc.value.path==path and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature==feature
    assert not exc.value.decision.actuator_authorized


def pump_create_expected():
    # Reuse the independently transcribed shared water vocabulary, while
    # spelling out create-specific families and the actual function signature.
    workflow=workflow_expected();expected={}
    allowed={'moisture','water_level','actual_flow_ml','dose','state','medium','moisture_method','tank_unit','require_flow_feedback','water_source'}
    for path,(feature,cat,family,unit,quantity) in workflow.items():
        tail=path[len('args[0].'):]
        if tail.split('.')[0] not in allowed:continue
        if tail.startswith('water_source'):newfamily=family
        elif tail in ('moisture','moisture.value'):newfamily='pump_create_moisture_reading'
        elif tail in ('water_level','water_level.value'):newfamily='pump_create_water_level_reading'
        elif tail.startswith(('moisture.','water_level.')):newfamily='pump_create_reading_'+tail.split('.')[1]
        elif tail=='dose':newfamily='pump_create_dose_object'
        elif tail.startswith('dose.'):newfamily='pump_create_dose_'+tail.split('.')[1]
        elif tail=='state':newfamily='pump_create_state_claim'
        elif tail.startswith('state.'):newfamily='pump_create_state_claim_'+tail.split('.')[1]
        elif tail=='actual_flow_ml':newfamily='pump_create_delivered_volume_claim'
        else:newfamily='pump_create_'+tail
        if tail in ('medium','moisture_method','tank_unit','require_flow_feedback'):feature='s3.pump_create_irrigation_'+tail
        expected['irrigation.'+tail]=(feature,cat,newfamily,unit,quantity)
    roots={'event_id':('device_declaration','event_id'),'farm':('scope_metadata','farm_scope'),'plot':('scope_metadata','plot_scope'),
           'crop':('applicability_context','crop'),'stage':('applicability_context','stage'),'environment':('applicability_context','environment'),
           'simulation':('safety_configuration','simulation'),'simulation_confirmed':('safety_configuration','simulation_confirmed'),
           'now':('timestamp','time'),'payload':('advisory_context','payload')}
    for name,(cat,family) in roots.items():expected[name]=('s3.pump_create_'+name,cat,'pump_create_'+family,None,None)
    expected['irrigation']=('s3.pump_irrigation','advisory_context','pump_create_irrigation',None,None)
    return expected


def check_pump_create_family_oracle(matrix, *, actual_resolver=False):
    from services.pump_simulation import PumpSimulation
    from preprocessing.feature_compatibility import _consumer_feature
    assert tuple(inspect.signature(PumpSimulation.create_operation).parameters)==('self','event_id','farm','plot','crop','stage','environment','irrigation','simulation','simulation_confirmed','now','payload')
    expected=pump_create_expected();rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']=='pump_create']
    assert len(expected)==72 and len(rows)==70
    seen=set()
    for path,fields in expected.items():
        hits=[row for row in rows if re.fullmatch(row['path_pattern'],path)]
        assert len(hits)==1,path
        row=hits[0];seen.add(id(row))
        assert (row['feature'],row['category'],row.get('contract_family'),row.get('unit'),row.get('quantity'))==fields,path
        assert all(row.get(k) for k in ('representation','applicability','validation','missing_behavior','source_method_profile_time_quality_scope','authority_restriction','test'))
        assert not row['validation'].startswith('legacy input follows ') and not row['missing_behavior'].startswith('existing ')
        aliases=[a for a in matrix['path_aliases'] if a['consumer']=='pump_create' and re.fullmatch(a['pattern'],path)]
        assert len(aliases)==1 and aliases[0]['feature']==fields[0],path
        if actual_resolver:assert _consumer_feature('pump_create',path)==fields[0]
    assert len(seen)==len(rows)
    row=next(r for r in rows if re.fullmatch(r['path_pattern'],'irrigation.dose.wait_s'))
    assert row['validation']=='caller value is overwritten with effective server policy or documented first-operation safety default before Rule4'
    assert row['missing_behavior']=='absent caller value allowed; malformed persisted policy fails closed'
    row=next(r for r in rows if re.fullmatch(r['path_pattern'],'irrigation.state.last_dose_time'))
    assert row['validation']=='client state is ignored for decision; simulated-ledger projection is authoritative and caller fields are not independently validated'
    return True


def test_pump_create_family_oracle():
    from preprocessing.feature_compatibility import _consumer_feature,_feature_matrix
    assert check_pump_create_family_oracle(_feature_matrix(),actual_resolver=True)
    assert _consumer_feature('pump_create','irrigation.dose.unknown')=='pump_create.unmapped_input'


@pytest.mark.parametrize('mutation',['row','category','unit','quantity','family_missing','family_wrong','validation','missing','alias','binding','consumer','competing'])
def test_pump_create_family_oracle_rejects_mutation(mutation):
    from preprocessing.feature_compatibility import _feature_matrix
    m=copy.deepcopy(_feature_matrix())
    row=next(r for r in m['s3_contract_coverage'] if r['consumer']=='pump_create' and re.fullmatch(r['path_pattern'],'irrigation.dose.wait_s'))
    if mutation=='row':m['s3_contract_coverage'].remove(row)
    elif mutation=='family_missing':del row['contract_family']
    elif mutation=='family_wrong':row['contract_family']='wrong'
    elif mutation in ('category','unit','quantity','validation','missing','consumer'):row[{'missing':'missing_behavior'}.get(mutation,mutation)]='wrong'
    else:
        alias=next(a for a in m['path_aliases'] if a['consumer']=='pump_create' and re.fullmatch(a['pattern'],'irrigation.dose.wait_s'))
        if mutation=='alias':m['path_aliases'].remove(alias)
        elif mutation=='binding':alias['feature']='rule4.dose_dose_ml'
        else:m['path_aliases'].append({**alias,'feature':'rule4.dose_dose_ml'})
    with pytest.raises(AssertionError):check_pump_create_family_oracle(m)


@pytest.mark.parametrize('path,feature',[(p,spec[0]) for p,spec in pump_create_expected().items()])
def test_pump_create_real_boundary_traversal_rejects_typed_evidence(tmp_path,path,feature):
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation
    from iot.sensor_math_reference import source_result
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_feature_compatibility import sample
    evidence=source_result(sample());names=path.split('.')
    kwargs=dict(event_id='e',farm='f',plot='p',crop='tomato',stage='vegetative',environment='greenhouse',irrigation={},simulation=True,simulation_confirmed=True)
    if len(names)==1:kwargs[names[0]]=evidence
    else:
        node=kwargs.setdefault(names[0],{})
        for part in names[1:-1]:node=node.setdefault(part,{})
        node[names[-1]]=evidence
    sim=PumpSimulation(GreenhouseStore(tmp_path/'test.sqlite'))
    with pytest.raises(EvidenceNotEligible) as exc:sim.create_operation(**kwargs)
    assert exc.value.path==path and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature==feature and not exc.value.decision.actuator_authorized


def pump_transition_expected():
    expected={}
    for path,values in workflow_expected().items():
        tail=path[len('args[0].'):]
        if tail.startswith('water_source'):expected['evidence.'+tail]=values
    roots={'operation_id':('device_declaration','operation_id'),'event_type':('device_declaration','event_type'),
           'event_id':('device_declaration','event_id'),'expected_version':('device_declaration','expected_version'),
           'now':('timestamp','time'),'farm':('scope_metadata','farm_scope'),'plot':('scope_metadata','plot_scope'),
           'simulation':('safety_configuration','simulation'),'simulation_confirmed':('safety_configuration','simulation_confirmed'),
           'evidence':('advisory_context','evidence')}
    for name,(category,family) in roots.items():expected[name]=('s3.pump_transition_'+name,category,'pump_transition_'+family,None,None)
    evidence={
        'delivered_ml':('rule4.actual_flow_ml','measurement','delivered_volume','mL','water_volume'),
        'flow_ml_per_min':('rule4.flow','measurement','flow_rate','mL/min','water_flow_rate'),
        'quality':('s3.pump_evidence_quality','reading_metadata','confirm_quality',None,None),
        'timestamp':('s3.pump_evidence_timestamp','timestamp','confirm_timestamp',None,None),
        'calibration_provenance':('s3.pump_evidence_calibration_provenance','reading_metadata','confirm_provenance',None,None),
        'synthetic':('s3.pump_evidence_synthetic','advisory_context','confirm_synthetic',None,None),
        'execution_duration_s':('s3.pump_evidence_execution_duration_s','advisory_context','confirm_duration','s',None),
        'reason':('s3.pump_evidence_reason','advisory_context','event_reason',None,None),
        'water_level':('s3.pump_evidence_water_level','advisory_context','legacy_level',None,None),
        'water_level.value':('rule4.water_level','measurement','legacy_level_value','%','continuous_water_level'),
        'water_level.unit':('rule4.reading_unit','reading_metadata','legacy_level_unit',None,None),
        'water_level.quality':('rule4.reading_quality','reading_metadata','legacy_level_quality',None,None),
        'water_level.timestamp':('rule4.reading_timestamp','timestamp','legacy_level_timestamp',None,None),
        'water_level.source':('rule4.reading_source','reading_metadata','legacy_level_source',None,None),
    }
    for path,(feature,category,family,unit,quantity) in evidence.items():
        expected['evidence.'+path]=(feature,category,'pump_transition_'+family,unit,quantity)
    return expected


def check_pump_transition_family_oracle(matrix, *, actual_resolver=False):
    from services.pump_simulation import PumpSimulation
    from preprocessing.feature_compatibility import _consumer_feature
    assert tuple(inspect.signature(PumpSimulation.transition).parameters)==('self','operation_id','event_type','event_id','expected_version','now','evidence','farm','plot','simulation','simulation_confirmed')
    expected=pump_transition_expected();rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']=='pump_transition']
    assert len(expected)==len(rows)==50
    seen=set()
    for path,fields in expected.items():
        hits=[row for row in rows if re.fullmatch(row['path_pattern'],path)]
        assert len(hits)==1,path
        row=hits[0];seen.add(id(row))
        assert (row['feature'],row['category'],row.get('contract_family'),row.get('unit'),row.get('quantity'))==fields,path
        assert all(row.get(k) for k in ('representation','applicability','validation','missing_behavior','source_method_profile_time_quality_scope','authority_restriction','test'))
        assert not row['validation'].startswith('legacy input follows ') and not row['missing_behavior'].startswith('existing ')
        aliases=[a for a in matrix['path_aliases'] if a['consumer']=='pump_transition' and re.fullmatch(a['pattern'],path)]
        assert len(aliases)==1 and aliases[0]['feature']==fields[0],path
        if actual_resolver:assert _consumer_feature('pump_transition',path)==fields[0]
    assert len(seen)==len(rows)
    row=next(r for r in rows if re.fullmatch(r['path_pattern'],'evidence.calibration_provenance'))
    assert row['validation']=='synthetic_fixture or unverified; synthetic_fixture requires synthetic literal true'
    assert row['missing_behavior']=='missing, blank or other provenance rejects; no physical calibration established'
    return True


def test_pump_transition_family_oracle():
    from preprocessing.feature_compatibility import _consumer_feature,_feature_matrix
    assert check_pump_transition_family_oracle(_feature_matrix(),actual_resolver=True)
    assert _consumer_feature('pump_transition','evidence.other')=='pump_transition.unmapped_input'


@pytest.mark.parametrize('mutation',['row','category','unit','quantity','family_missing','family_wrong','validation','missing','alias','binding','consumer','competing'])
def test_pump_transition_family_oracle_rejects_mutation(mutation):
    from preprocessing.feature_compatibility import _feature_matrix
    m=copy.deepcopy(_feature_matrix())
    row=next(r for r in m['s3_contract_coverage'] if r['consumer']=='pump_transition' and re.fullmatch(r['path_pattern'],'evidence.calibration_provenance'))
    if mutation=='row':m['s3_contract_coverage'].remove(row)
    elif mutation=='family_missing':del row['contract_family']
    elif mutation=='family_wrong':row['contract_family']='wrong'
    elif mutation in ('category','unit','quantity','validation','missing','consumer'):row[{'missing':'missing_behavior'}.get(mutation,mutation)]='wrong'
    else:
        alias=next(a for a in m['path_aliases'] if a['consumer']=='pump_transition' and re.fullmatch(a['pattern'],'evidence.calibration_provenance'))
        if mutation=='alias':m['path_aliases'].remove(alias)
        elif mutation=='binding':alias['feature']='rule4.dose_dose_ml'
        else:m['path_aliases'].append({**alias,'feature':'rule4.dose_dose_ml'})
    with pytest.raises(AssertionError):check_pump_transition_family_oracle(m)


@pytest.mark.parametrize('path,feature',[(p,spec[0]) for p,spec in pump_transition_expected().items()])
def test_pump_transition_real_boundary_traversal_rejects_typed_evidence(tmp_path,path,feature):
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation
    from iot.sensor_math_reference import source_result
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_feature_compatibility import sample
    evidence=source_result(sample());names=path.split('.')
    kwargs=dict(operation_id='op',event_id='e',event_type='confirm',expected_version=1,farm='f',plot='p',evidence={},simulation=True,simulation_confirmed=True)
    if len(names)==1:kwargs[names[0]]=evidence
    else:
        node=kwargs[names[0]]
        for part in names[1:-1]:node=node.setdefault(part,{})
        node[names[-1]]=evidence
    sim=PumpSimulation(GreenhouseStore(tmp_path/'test.sqlite'))
    with pytest.raises(EvidenceNotEligible) as exc:sim.transition(**kwargs)
    assert exc.value.path==path and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature==feature and not exc.value.decision.actuator_authorized


def vent_climate_expected():
    expected={}
    roots={'air_t':('rule3.air_temperature','indoor_temperature','temperature','°C'),
           'air_rh':('rule3.air_humidity','indoor_humidity','relative_humidity','%RH'),
           'outside_t':('rule3.outside_temperature','outdoor_temperature','temperature','°C'),
           'outside_rh':('rule3.outside_humidity','outdoor_humidity','relative_humidity','%RH')}
    for root,(feature,family,quantity,unit) in roots.items():
        for suffix in ('','.value'):expected[root+suffix]=(feature,'measurement','vent_'+family+'_reading',unit,quantity)
        for field in ('unit','timestamp','method','quality','source'):
            expected[root+'.'+field]=('rule3.reading_'+field,'timestamp' if field=='timestamp' else 'reading_metadata','vent_climate_reading_'+field,None,None)
    expected.update({'forecast':('s3.vent_forecast','derived_prediction','vent_forecast',None,None),
                     'forecast.temp_10m':('rule3.forecast_temp_10m','derived_prediction','vent_forecast_temperature','°C','temperature'),
                     'forecast.rh_10m':('rule3.forecast_rh_10m','derived_prediction','vent_forecast_humidity','%RH','relative_humidity')})
    return expected


def check_vent_climate_family_oracle(matrix, *, actual_resolver=False):
    from preprocessing.feature_compatibility import _consumer_feature
    from services.vent_controller import evaluate_vent_decision
    assert tuple(inspect.signature(evaluate_vent_decision).parameters)==('crop','stage','local_dt','air_t','air_rh','environment','outside_t','outside_rh','forecast','weather_safety','reported_state','policy','farm','plot','window','reference_now','rule3_result','co2','ppfd_series','soil_result','light_conversion_info','ppfd_log','profile_data','profile_file')
    expected=vent_climate_expected();rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']=='ventilation']
    assert len(expected)==31
    seen=set()
    for path,fields in expected.items():
        hits=[row for row in rows if re.fullmatch(row['path_pattern'],path)]
        assert len(hits)==1,path
        row=hits[0];seen.add(id(row))
        assert (row['feature'],row['category'],row.get('contract_family'),row.get('unit'),row.get('quantity'))==fields,path
        assert all(row.get(k) for k in ('representation','applicability','validation','missing_behavior','source_method_profile_time_quality_scope','authority_restriction','test'))
        assert not row['validation'].startswith('legacy input follows ') and not row['missing_behavior'].startswith('existing ')
        aliases=[a for a in matrix['path_aliases'] if a['consumer']=='ventilation' and re.fullmatch(a['pattern'],path)]
        assert len(aliases)==1 and aliases[0]['feature']==fields[0],path
        if actual_resolver:assert _consumer_feature('ventilation',path)==fields[0]
    assert len(seen)==27
    row=next(r for r in rows if re.fullmatch(r['path_pattern'],'outside_t.quality'))
    assert row['validation']=='explicit ok or good for controller eligibility; unlike shared check_reading None is not eligible'
    assert row['missing_behavior']=='missing or other quality makes reading unavailable'
    return True


def test_vent_climate_family_oracle():
    from preprocessing.feature_compatibility import _consumer_feature,_feature_matrix
    assert check_vent_climate_family_oracle(_feature_matrix(),actual_resolver=True)
    assert _consumer_feature('ventilation','forecast.unknown')=='ventilation.unmapped_input'


@pytest.mark.parametrize('mutation',['row','category','unit','quantity','family_missing','family_wrong','validation','missing','alias','binding','consumer','competing'])
def test_vent_climate_family_oracle_rejects_mutation(mutation):
    from preprocessing.feature_compatibility import _feature_matrix
    m=copy.deepcopy(_feature_matrix())
    row=next(r for r in m['s3_contract_coverage'] if r['consumer']=='ventilation' and re.fullmatch(r['path_pattern'],'outside_t.quality'))
    if mutation=='row':m['s3_contract_coverage'].remove(row)
    elif mutation=='family_missing':del row['contract_family']
    elif mutation=='family_wrong':row['contract_family']='wrong'
    elif mutation in ('category','unit','quantity','validation','missing','consumer'):row[{'missing':'missing_behavior'}.get(mutation,mutation)]='wrong'
    else:
        alias=next(a for a in m['path_aliases'] if a['consumer']=='ventilation' and re.fullmatch(a['pattern'],'outside_t.quality'))
        if mutation=='alias':m['path_aliases'].remove(alias)
        elif mutation=='binding':alias['feature']='rule3.air_temperature'
        else:m['path_aliases'].append({**alias,'feature':'rule3.air_temperature'})
    with pytest.raises(AssertionError):check_vent_climate_family_oracle(m)


@pytest.mark.parametrize('path,feature',[(p,spec[0]) for p,spec in vent_climate_expected().items()])
def test_vent_climate_real_boundary_traversal_rejects_typed_evidence(path,feature):
    from datetime import datetime, timezone
    from rules.common import Reading
    from services.vent_controller import evaluate_vent_decision
    from iot.sensor_math_reference import source_result
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_feature_compatibility import sample
    evidence=source_result(sample());root,*tail=path.split('.')
    kwargs=dict(crop='tomato',stage='vegetative',local_dt=datetime.now(timezone.utc),air_t=None,air_rh=None)
    if not tail:kwargs[root]=evidence
    elif root=='forecast':kwargs[root]={tail[0]:evidence}
    else:
        reading=Reading(value=20,unit='°C',timestamp=datetime.now(timezone.utc),quality='ok',source='synthetic_fixture')
        setattr(reading,tail[0],evidence);kwargs[root]=reading
    with pytest.raises(EvidenceNotEligible) as exc:evaluate_vent_decision(**kwargs)
    assert exc.value.path==path and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature==feature and not exc.value.decision.actuator_authorized


def test_controller_reading_and_forecast_semantics():
    from datetime import datetime,timedelta,timezone
    from rules.common import Reading
    from services.vent_controller import _validate_indoor_reading,_validate_outdoor_reading,_validate_forecast
    now=datetime(2026,1,1,tzinfo=timezone.utc)
    def reading(value=20,unit='°C',age=0,quality='ok',source='synthetic_fixture'):
        return Reading(value=value,unit=unit,timestamp=now-timedelta(seconds=age),quality=quality,source=source)
    assert _validate_indoor_reading(reading(-10),now,'air_temperature')[0]
    assert not _validate_indoor_reading(reading(-10.1),now,'air_temperature')[0]
    assert _validate_outdoor_reading(reading(-20,age=1800),now,'outside_temperature')[0]
    assert not _validate_outdoor_reading(reading(-20.1),now,'outside_temperature')[0]
    assert not _validate_indoor_reading(reading(age=601),now,'air_temperature')[0]
    assert not _validate_indoor_reading(reading(quality=None),now,'air_temperature')[0]
    assert not _validate_indoor_reading(reading(source='unknown'),now,'air_temperature')[0]
    assert _validate_forecast({'temp_10m':-10})['available']
    assert not _validate_forecast({'temp_10m':float('inf')})['available']
    assert not _validate_forecast({'rh_10m':101})['available']


def vent_policy_expected():
    expected={'policy':('s3.vent_policy','safety_configuration','vent_policy_override',None,None)}
    fields={
        'version':('version',None,None),
        'acknowledgment_deadline_s':('deadline','s',None),'movement_deadline_s':('deadline','s',None),'result_deadline_s':('deadline','s',None),
        'min_open_dwell_s':('timing','s',None),'min_closed_dwell_s':('timing','s',None),'min_transition_interval_s':('timing','s',None),'anti_chatter_interval_s':('timing','s',None),
        'hysteresis_band_c':('hysteresis','°C',None),'open_temperature_c':('profile_threshold_override','°C','temperature'),'close_temperature_c':('profile_threshold_override','°C','temperature'),
        'states_supported':('states',None,None),'control_enabled':('control_disabled',None,None),
        'simulation':('simulation_flag',None,None),'simulation_confirmed':('simulation_flag',None,None),'status_allowed':('status_allowed',None,None)}
    for name,(family,unit,quantity) in fields.items():expected['policy.'+name]=('s3.vent_policy_'+name,'safety_configuration','vent_policy_'+family,unit,quantity)
    expected['policy.states_supported[0]']=('s3.vent_policy_states_supported','safety_configuration','vent_policy_state_item',None,None)
    expected['policy.states_supported[1]']=expected['policy.states_supported[0]']
    return expected


def check_vent_policy_family_oracle(matrix, *, actual_resolver=False):
    from preprocessing.feature_compatibility import _consumer_feature
    expected=vent_policy_expected();rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']=='ventilation']
    assert len(expected)==19
    seen=set()
    for path,fields in expected.items():
        hits=[r for r in rows if re.fullmatch(r['path_pattern'],path)]
        assert len(hits)==1,path
        row=hits[0];seen.add(id(row))
        assert (row['feature'],row['category'],row.get('contract_family'),row.get('unit'),row.get('quantity'))==fields,path
        assert all(row.get(k) for k in ('representation','applicability','validation','missing_behavior','source_method_profile_time_quality_scope','authority_restriction','test'))
        aliases=[a for a in matrix['path_aliases'] if a['consumer']=='ventilation' and re.fullmatch(a['pattern'],path)]
        assert len(aliases)==1 and aliases[0]['feature']==fields[0],path
        if actual_resolver:assert _consumer_feature('ventilation',path)==fields[0]
    assert len(seen)==18
    row=next(r for r in rows if re.fullmatch(r['path_pattern'],'policy.open_temperature_c'))
    assert row['validation']=='supplied value overwritten by actual Rule3 profile target before policy validation'
    assert row['missing_behavior']=='omitted or supplied value does not alter profile threshold'
    return True


def test_vent_policy_family_oracle():
    from preprocessing.feature_compatibility import _consumer_feature,_feature_matrix
    assert check_vent_policy_family_oracle(_feature_matrix(),actual_resolver=True)
    assert _consumer_feature('ventilation','policy.unknown')=='ventilation.unmapped_input'


@pytest.mark.parametrize('mutation',['row','category','unit','quantity','family_missing','family_wrong','validation','missing','alias','binding','consumer','competing'])
def test_vent_policy_family_oracle_rejects_mutation(mutation):
    from preprocessing.feature_compatibility import _feature_matrix
    m=copy.deepcopy(_feature_matrix())
    row=next(r for r in m['s3_contract_coverage'] if r['consumer']=='ventilation' and re.fullmatch(r['path_pattern'],'policy.open_temperature_c'))
    if mutation=='row':m['s3_contract_coverage'].remove(row)
    elif mutation=='family_missing':del row['contract_family']
    elif mutation=='family_wrong':row['contract_family']='wrong'
    elif mutation in ('category','unit','quantity','validation','missing','consumer'):row[{'missing':'missing_behavior'}.get(mutation,mutation)]='wrong'
    else:
        alias=next(a for a in m['path_aliases'] if a['consumer']=='ventilation' and re.fullmatch(a['pattern'],'policy.open_temperature_c'))
        if mutation=='alias':m['path_aliases'].remove(alias)
        elif mutation=='binding':alias['feature']='rule3.air_temperature'
        else:m['path_aliases'].append({**alias,'feature':'rule3.air_temperature'})
    with pytest.raises(AssertionError):check_vent_policy_family_oracle(m)


@pytest.mark.parametrize('path,feature',[(p,spec[0]) for p,spec in vent_policy_expected().items()])
def test_vent_policy_real_boundary_rejects_typed_evidence(path,feature):
    from datetime import datetime,timezone
    from services.vent_controller import evaluate_vent_decision
    from iot.sensor_math_reference import source_result
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_feature_compatibility import sample
    evidence=source_result(sample())
    kwargs=dict(crop='tomato',stage='vegetative',local_dt=datetime.now(timezone.utc),air_t=None,air_rh=None)
    if path=='policy':kwargs['policy']=evidence
    elif path.startswith('policy.states_supported['):
        index=int(path[-2]);states=['open','closed'];states[index]=evidence;kwargs['policy']={'states_supported':states}
    else:kwargs['policy']={path.split('.')[1]:evidence}
    with pytest.raises(EvidenceNotEligible) as exc:evaluate_vent_decision(**kwargs)
    assert exc.value.path==path and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature==feature and not exc.value.decision.actuator_authorized


def test_vent_effective_policy_actual_override_validation():
    from services.vent_controller import build_effective_policy
    from services.vent_contracts import VentContractError
    targets={'t':[20,30],'rh':[40,80]}
    baseline=build_effective_policy(targets,{'open_temperature_c':-500,'close_temperature_c':500})
    assert baseline['open_temperature_c']==30 and baseline['close_temperature_c']==20
    for invalid in ({'acknowledgment_deadline_s':0},{'min_open_dwell_s':-1},{'hysteresis_band_c':11},
                    {'states_supported':['closed','open']},{'control_enabled':True},{'simulation':1},
                    {'simulation_confirmed':False},{'status_allowed':False},{'version':'wrong'}):
        with pytest.raises(VentContractError):build_effective_policy(targets,invalid)


def vent_weather_expected():
    fields={'':('s3.vent_weather_safety','advisory_context','object',None,None),
            'provenance':('s3.weather_provenance','reading_metadata','provenance',None,None),
            'hazard_state':('s3.weather_hazard_state','device_declaration','hazard_state',None,None),
            'quality':('s3.weather_quality','reading_metadata','quality',None,None),
            'timestamp':('s3.weather_timestamp','timestamp','timestamp',None,None),
            'scope':('s3.weather_scope','scope_metadata','scope',None,None),
            'scope.farm':('s3.weather_scope_farm','scope_metadata','farm',None,None),
            'scope.plot':('s3.weather_scope_plot','scope_metadata','plot',None,None),
            'wind_speed_m_s':('s3.weather_wind_speed_m_s','measurement','wind','m/s','wind_speed'),
            'rain_mm':('s3.weather_rain_mm','measurement','rain','mm','rainfall')}
    return {'weather_safety'+('.'+p if p else ''):(feature,cat,'vent_weather_'+family,unit,quantity) for p,(feature,cat,family,unit,quantity) in fields.items()}


def check_vent_weather_family_oracle(matrix, *, actual_resolver=False):
    from preprocessing.feature_compatibility import _consumer_feature
    expected=vent_weather_expected();rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']=='ventilation']
    assert len(expected)==10
    for path,fields in expected.items():
        hits=[r for r in rows if re.fullmatch(r['path_pattern'],path)]
        assert len(hits)==1,path
        row=hits[0]
        assert (row['feature'],row['category'],row.get('contract_family'),row.get('unit'),row.get('quantity'))==fields,path
        assert all(row.get(k) for k in ('representation','applicability','validation','missing_behavior','source_method_profile_time_quality_scope','authority_restriction','test'))
        aliases=[a for a in matrix['path_aliases'] if a['consumer']=='ventilation' and re.fullmatch(a['pattern'],path)]
        assert len(aliases)==1 and aliases[0]['feature']==fields[0],path
        if actual_resolver:assert _consumer_feature('ventilation',path)==fields[0]
    row=next(r for r in rows if re.fullmatch(r['path_pattern'],'weather_safety.scope.farm'))
    assert row['validation']=='normalized farm scope must match normalized request farm'
    assert row['missing_behavior']=='omitted or None is allowed only when request farm is unscoped; invalid or mismatched farm blocks weather eligibility'
    return True


def test_vent_weather_family_oracle():
    from preprocessing.feature_compatibility import _consumer_feature,_feature_matrix
    assert check_vent_weather_family_oracle(_feature_matrix(),actual_resolver=True)
    assert _consumer_feature('ventilation','weather_safety.scope.other')=='ventilation.unmapped_input'


@pytest.mark.parametrize('mutation',['row','category','unit','quantity','family_missing','family_wrong','validation','missing','alias','binding','consumer','competing'])
def test_vent_weather_family_oracle_rejects_mutation(mutation):
    from preprocessing.feature_compatibility import _feature_matrix
    m=copy.deepcopy(_feature_matrix())
    row=next(r for r in m['s3_contract_coverage'] if r['consumer']=='ventilation' and re.fullmatch(r['path_pattern'],'weather_safety.scope.farm'))
    if mutation=='row':m['s3_contract_coverage'].remove(row)
    elif mutation=='family_missing':del row['contract_family']
    elif mutation=='family_wrong':row['contract_family']='wrong'
    elif mutation in ('category','unit','quantity','validation','missing','consumer'):row[{'missing':'missing_behavior'}.get(mutation,mutation)]='wrong'
    else:
        alias=next(a for a in m['path_aliases'] if a['consumer']=='ventilation' and re.fullmatch(a['pattern'],'weather_safety.scope.farm'))
        if mutation=='alias':m['path_aliases'].remove(alias)
        elif mutation=='binding':alias['feature']='rule3.air_temperature'
        else:m['path_aliases'].append({**alias,'feature':'rule3.air_temperature'})
    with pytest.raises(AssertionError):check_vent_weather_family_oracle(m)


@pytest.mark.parametrize('path,feature',[(p,spec[0]) for p,spec in vent_weather_expected().items()])
def test_vent_weather_real_boundary_rejects_typed_evidence(path,feature):
    from datetime import datetime,timezone
    from services.vent_controller import evaluate_vent_decision
    from iot.sensor_math_reference import source_result
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_feature_compatibility import sample
    evidence=source_result(sample());parts=path.split('.')
    kwargs=dict(crop='tomato',stage='vegetative',local_dt=datetime.now(timezone.utc),air_t=None,air_rh=None)
    if len(parts)==1:kwargs[parts[0]]=evidence
    else:
        node=kwargs.setdefault(parts[0],{})
        for part in parts[1:-1]:node=node.setdefault(part,{})
        node[parts[-1]]=evidence
    with pytest.raises(EvidenceNotEligible) as exc:evaluate_vent_decision(**kwargs)
    assert exc.value.path==path and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature==feature and not exc.value.decision.actuator_authorized


def test_weather_scope_allows_matching_absent_components_not_fabricated_scope():
    from datetime import datetime,timezone
    from services.vent_controller import _validate_weather_safety
    now=datetime(2026,1,1,tzinfo=timezone.utc)
    weather={'provenance':'synthetic_fixture','hazard_state':'clear','quality':'ok','timestamp':now.isoformat(),'scope':{}}
    assert _validate_weather_safety(weather,now,{'farm':None,'plot':None})['eligible_for_movement']
    assert not _validate_weather_safety(weather,now,{'farm':'f','plot':None})['eligible_for_movement']
    assert not _validate_weather_safety({**weather,'scope':None},now,{'farm':None,'plot':None})['eligible_for_movement']


def vent_projection_expected():
    expected={'reported_state':('s3.vent_reported_state','device_declaration','vent_projection_object',None,None)}
    fields={'reported_state':('state','device_declaration'),'reported_quality':('quality','reading_metadata'),
            'last_transition_at':('transition_time','timestamp'),'last_command_attempt_at':('attempt_time','timestamp'),
            'initialization_confirmed':('initialized','device_declaration'),'awaiting_reconciliation':('reconciliation_flag','device_declaration'),
            'active_command_stale':('stale_flag','device_declaration'),'active_ventilation_reasons':('reasons','device_declaration'),
            'active_command':('command','device_declaration'),'active_operations':('operations','device_declaration'),
            'position_trusted':('trusted','device_declaration'),'last_confirmed_reported_state':('historical','device_declaration'),
            'legacy_reconciliation_pending':('legacy_pending','device_declaration')}
    for name,(family,category) in fields.items():expected['reported_state.'+name]=('s3.position_'+name,category,'vent_projection_'+family,None,None)
    for group in ('active_command','active_operations[0]','active_operations[1]'):
        for name in ('command_id','event_id','version','status'):
            family='command_id' if group=='active_command' and name=='command_id' else 'operation_status' if name=='status' else 'operation_'+name
            expected['reported_state.'+group+'.'+name]=('s3.position_operation_'+name,'device_declaration','vent_projection_'+family,None,None)
    expected['reported_state.active_ventilation_reasons[0]']=('s3.position_reason','device_declaration','vent_projection_reason_item',None,None)
    expected['reported_state.active_ventilation_reasons[1]']=expected['reported_state.active_ventilation_reasons[0]']
    return expected


def check_vent_projection_family_oracle(matrix, *, actual_resolver=False):
    from preprocessing.feature_compatibility import _consumer_feature
    expected=vent_projection_expected();rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']=='ventilation']
    assert len(expected)==28
    seen=set()
    for path,fields in expected.items():
        hits=[r for r in rows if re.fullmatch(r['path_pattern'],path)]
        assert len(hits)==1,path
        row=hits[0];seen.add(id(row))
        assert (row['feature'],row['category'],row.get('contract_family'),row.get('unit'),row.get('quantity'))==fields,path
        assert all(row.get(k) for k in ('representation','applicability','validation','missing_behavior','source_method_profile_time_quality_scope','authority_restriction','test'))
        aliases=[a for a in matrix['path_aliases'] if a['consumer']=='ventilation' and re.fullmatch(a['pattern'],path)]
        assert len(aliases)==1 and aliases[0]['feature']==fields[0],path
        if actual_resolver:assert _consumer_feature('ventilation',path)==fields[0]
    assert len(seen)==23
    row=next(r for r in rows if re.fullmatch(r['path_pattern'],'reported_state.active_command.command_id'))
    assert row['validation']=='active_command command_id must be a nonblank string'
    assert row['missing_behavior']=='missing or blank command id blocks projection'
    return True


def test_vent_projection_family_oracle():
    from preprocessing.feature_compatibility import _consumer_feature,_feature_matrix
    assert check_vent_projection_family_oracle(_feature_matrix(),actual_resolver=True)
    assert _consumer_feature('ventilation','reported_state.unknown')=='ventilation.unmapped_input'


@pytest.mark.parametrize('mutation',['row','category','unit','quantity','family_missing','family_wrong','validation','missing','alias','binding','consumer','competing'])
def test_vent_projection_family_oracle_rejects_mutation(mutation):
    from preprocessing.feature_compatibility import _feature_matrix
    m=copy.deepcopy(_feature_matrix())
    row=next(r for r in m['s3_contract_coverage'] if r['consumer']=='ventilation' and re.fullmatch(r['path_pattern'],'reported_state.active_command.command_id'))
    if mutation=='row':m['s3_contract_coverage'].remove(row)
    elif mutation=='family_missing':del row['contract_family']
    elif mutation=='family_wrong':row['contract_family']='wrong'
    elif mutation in ('category','unit','quantity','validation','missing','consumer'):row[{'missing':'missing_behavior'}.get(mutation,mutation)]='wrong'
    else:
        alias=next(a for a in m['path_aliases'] if a['consumer']=='ventilation' and re.fullmatch(a['pattern'],'reported_state.active_command.command_id'))
        if mutation=='alias':m['path_aliases'].remove(alias)
        elif mutation=='binding':alias['feature']='rule3.air_temperature'
        else:m['path_aliases'].append({**alias,'feature':'rule3.air_temperature'})
    with pytest.raises(AssertionError):check_vent_projection_family_oracle(m)


@pytest.mark.parametrize('path,feature',[(p,spec[0]) for p,spec in vent_projection_expected().items()])
def test_vent_projection_real_boundary_rejects_typed_evidence(path,feature):
    from datetime import datetime,timezone
    from services.vent_controller import evaluate_vent_decision
    from iot.sensor_math_reference import source_result
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_feature_compatibility import sample
    evidence=source_result(sample());kwargs=dict(crop='tomato',stage='vegetative',local_dt=datetime.now(timezone.utc),air_t=None,air_rh=None)
    tail=path[len('reported_state'):].lstrip('.')
    if not tail:kwargs['reported_state']=evidence
    elif tail.startswith('active_operations['):
        index=int(tail[len('active_operations[')]);name=tail.split('.')[1];ops=[{},{}];ops[index][name]=evidence;kwargs['reported_state']={'active_operations':ops}
    elif tail.startswith('active_ventilation_reasons['):
        index=int(tail[-2]);reasons=['a','b'];reasons[index]=evidence;kwargs['reported_state']={'active_ventilation_reasons':reasons}
    elif tail.startswith('active_command.'):kwargs['reported_state']={'active_command':{tail.split('.')[1]:evidence}}
    else:kwargs['reported_state']={tail:evidence}
    with pytest.raises(EvidenceNotEligible) as exc:evaluate_vent_decision(**kwargs)
    assert exc.value.path==path and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature==feature and not exc.value.decision.actuator_authorized


def test_vent_projection_real_validator_history_and_operation_interlocks():
    from datetime import datetime,timezone
    from services.vent_controller import _validate_reported_projection
    now=datetime(2026,1,1,tzinfo=timezone.utc)
    missing,diagnostic=_validate_reported_projection({'reported_state':'closed','reported_quality':'ok'},now)
    assert missing is not None and diagnostic['missing_history']
    complete={'reported_state':'closed','reported_quality':'ok','initialization_confirmed':True}
    assert not _validate_reported_projection(complete,now)[1]['blocked']
    assert _validate_reported_projection({**complete,'active_command':{}},now)[1]['blocked']
    assert _validate_reported_projection({**complete,'active_operations':[{'status':'moving'}]},now)[1]['blocked']
    assert _validate_reported_projection({**complete,'position_trusted':True,'active_operations':[{'status':'moving'}]},now)[1]['blocked']
    assert _validate_reported_projection({**complete,'awaiting_reconciliation':'true'},now)[1]['blocked']


def vent_rule3_expected():
    expected={'rule3_result':('s3.vent_rule3_result','advisory_context','vent_rule3_result',None,None)}
    fields={'rule':'rule_identity','status':'status','missing':'missing','reasons':'reasons','references':'references','data_sources':'data_sources',
            'details':'details','details.targets':'targets','details.factors':'factors','details.forecast':'forecast',
            'details.factors.temp':'factor_temp','details.factors.rh':'factor_rh'}
    for name,family in fields.items():
        feature=('s3.vent_rule3_factor_'+name.rsplit('.',1)[-1]) if name.startswith('details.factors.') else 's3.vent_rule3_'+name.replace('.','_')
        expected['rule3_result.'+name]=(feature,'advisory_context','vent_rule3_'+family,None,None)
    for name in ('missing','reasons','references','data_sources'):
        for index in (0,1):expected[f'rule3_result.{name}[{index}]']=('s3.vent_rule3_'+name,'advisory_context','vent_rule3_'+name+'_item',None,None)
    for name,unit,quantity in (('t','°C','temperature'),('rh','%RH','relative_humidity')):
        for suffix in ('','[0]','[1]'):
            expected['rule3_result.details.targets.'+name+suffix]=('s3.vent_rule3_target_'+name,'advisory_context','vent_rule3_target_'+name,unit,quantity)
    for name,family,unit,quantity in (('temp_10m','forecast_temperature','°C','temperature'),('rh_10m','forecast_humidity','%RH','relative_humidity')):
        expected['rule3_result.details.forecast.'+name]=('rule3.forecast_'+name,'derived_prediction','vent_rule3_'+family,unit,quantity)
    return expected


def check_vent_rule3_family_oracle(matrix, *, actual_resolver=False):
    from preprocessing.feature_compatibility import _consumer_feature
    expected=vent_rule3_expected();rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']=='ventilation']
    assert len(expected)==29
    seen=set()
    for path,fields in expected.items():
        hits=[r for r in rows if re.fullmatch(r['path_pattern'],path)]
        assert len(hits)==1,path
        row=hits[0];seen.add(id(row))
        assert (row['feature'],row['category'],row.get('contract_family'),row.get('unit'),row.get('quantity'))==fields,path
        assert all(row.get(k) for k in ('representation','applicability','validation','missing_behavior','source_method_profile_time_quality_scope','authority_restriction','test'))
        aliases=[a for a in matrix['path_aliases'] if a['consumer']=='ventilation' and re.fullmatch(a['pattern'],path)]
        assert len(aliases)==1 and aliases[0]['feature']==fields[0],path
        if actual_resolver:assert _consumer_feature('ventilation',path)==fields[0]
    assert len(seen)==21
    row=next(r for r in rows if re.fullmatch(r['path_pattern'],'rule3_result.details'))
    assert row['validation']=='must be mapping with targets and factors mappings'
    assert row['missing_behavior']=='missing or malformed details blocks Rule3 assessment'
    return True


def test_vent_rule3_family_oracle():
    from preprocessing.feature_compatibility import _consumer_feature,_feature_matrix
    assert check_vent_rule3_family_oracle(_feature_matrix(),actual_resolver=True)
    assert _consumer_feature('ventilation','rule3_result.details.unknown')=='ventilation.unmapped_input'


@pytest.mark.parametrize('mutation',['row','category','unit','quantity','family_missing','family_wrong','validation','missing','alias','binding','consumer','competing'])
def test_vent_rule3_family_oracle_rejects_mutation(mutation):
    from preprocessing.feature_compatibility import _feature_matrix
    m=copy.deepcopy(_feature_matrix())
    row=next(r for r in m['s3_contract_coverage'] if r['consumer']=='ventilation' and re.fullmatch(r['path_pattern'],'rule3_result.details'))
    if mutation=='row':m['s3_contract_coverage'].remove(row)
    elif mutation=='family_missing':del row['contract_family']
    elif mutation=='family_wrong':row['contract_family']='wrong'
    elif mutation in ('category','unit','quantity','validation','missing','consumer'):row[{'missing':'missing_behavior'}.get(mutation,mutation)]='wrong'
    else:
        alias=next(a for a in m['path_aliases'] if a['consumer']=='ventilation' and re.fullmatch(a['pattern'],'rule3_result.details'))
        if mutation=='alias':m['path_aliases'].remove(alias)
        elif mutation=='binding':alias['feature']='rule3.air_temperature'
        else:m['path_aliases'].append({**alias,'feature':'rule3.air_temperature'})
    with pytest.raises(AssertionError):check_vent_rule3_family_oracle(m)


@pytest.mark.parametrize('path,feature',[(p,spec[0]) for p,spec in vent_rule3_expected().items()])
def test_vent_rule3_result_boundary_preserves_metadata_identity(path,feature):
    from datetime import datetime,timezone
    from rules.common import Result
    from services.vent_controller import evaluate_vent_decision
    from iot.sensor_math_reference import source_result
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_feature_compatibility import sample
    evidence=source_result(sample());kwargs=dict(crop='tomato',stage='vegetative',local_dt=datetime.now(timezone.utc),air_t=None,air_rh=None)
    tail=path[len('rule3_result'):].lstrip('.')
    if not tail:kwargs['rule3_result']=evidence
    else:
        result=Result(rule='rule3',status='ok')
        if tail in ('rule','status','missing','reasons','references','data_sources','details'):setattr(result,tail,evidence)
        elif '[' in tail and not tail.startswith('details.'):
            name,index=tail[:-1].split('[');items=['a','b'];items[int(index)]=evidence;setattr(result,name,items)
        else:
            assert tail.startswith('details.');parts=tail[len('details.'):].split('.');node=result.details
            for part in parts[:-1]:node=node.setdefault(part,{})
            last=parts[-1]
            if '[' in last:
                name,index=last[:-1].split('[');items=[1,2];items[int(index)]=evidence;node[name]=items
            else:node[last]=evidence
        kwargs['rule3_result']=result
    with pytest.raises(EvidenceNotEligible) as exc:evaluate_vent_decision(**kwargs)
    assert exc.value.path==path and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature==feature and not exc.value.decision.actuator_authorized


def test_real_rule3_payload_minimal_shape_does_not_authenticate_metadata():
    from services.vent_controller import _validate_rule3_payload,VentControllerError
    baseline={'status':'ok','details':{'targets':{'t':[20,30],'rh':[40,80]},'factors':{}}}
    assert _validate_rule3_payload(baseline) is baseline
    for invalid in ({}, {'status':'ok','details':{}}, {'status':'ok','details':{'targets':{'t':[1], 'rh':[1,2]},'factors':{}}},
                    {'status':'ok','details':{'targets':{'t':[1,2],'rh':[1,2]},'factors':None}}):
        with pytest.raises(VentControllerError):_validate_rule3_payload(invalid)


def vent_context_expected():
    fields={'crop':('applicability_context','crop'),'stage':('applicability_context','stage'),'environment':('applicability_context','environment'),
            'local_dt':('timestamp','local_time'),'reference_now':('timestamp','reference_time'),'farm':('scope_metadata','farm_scope'),
            'plot':('scope_metadata','plot_scope'),'window':('scope_metadata','window'),'soil_result':('advisory_context','soil_result'),
            'ppfd_log':('scientific_configuration','ppfd_log'),'profile_data':('scientific_configuration','profile_data'),'profile_file':('scientific_configuration','profile_file')}
    return {name:('s3.vent_'+name,category,'vent_context_'+family,None,None) for name,(category,family) in fields.items()}


def check_vent_context_family_oracle(matrix, *, actual_resolver=False):
    from preprocessing.feature_compatibility import _consumer_feature
    expected=vent_context_expected();rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']=='ventilation']
    assert len(expected)==12
    for path,fields in expected.items():
        hits=[r for r in rows if re.fullmatch(r['path_pattern'],path)]
        assert len(hits)==1,path
        row=hits[0]
        assert (row['feature'],row['category'],row.get('contract_family'),row.get('unit'),row.get('quantity'))==fields,path
        assert all(row.get(k) for k in ('representation','applicability','validation','missing_behavior','source_method_profile_time_quality_scope','authority_restriction','test'))
        aliases=[a for a in matrix['path_aliases'] if a['consumer']=='ventilation' and re.fullmatch(a['pattern'],path)]
        assert len(aliases)==1 and aliases[0]['feature']==fields[0],path
        if actual_resolver:assert _consumer_feature('ventilation',path)==fields[0]
    row=next(r for r in rows if re.fullmatch(r['path_pattern'],'ppfd_log'))
    assert row['validation']=='accepted by controller signature but not forwarded in its _rule3_result invocation'
    assert row['missing_behavior']=='omitted defaults 24h; controller does not use supplied mode in its Rule3 call'
    return True


def test_vent_context_family_oracle():
    from preprocessing.feature_compatibility import _feature_matrix
    assert check_vent_context_family_oracle(_feature_matrix(),actual_resolver=True)


@pytest.mark.parametrize('mutation',['row','category','unit','quantity','family_missing','family_wrong','validation','missing','alias','binding','consumer','competing'])
def test_vent_context_family_oracle_rejects_mutation(mutation):
    from preprocessing.feature_compatibility import _feature_matrix
    m=copy.deepcopy(_feature_matrix())
    row=next(r for r in m['s3_contract_coverage'] if r['consumer']=='ventilation' and re.fullmatch(r['path_pattern'],'ppfd_log'))
    if mutation=='row':m['s3_contract_coverage'].remove(row)
    elif mutation=='family_missing':del row['contract_family']
    elif mutation=='family_wrong':row['contract_family']='wrong'
    elif mutation in ('category','unit','quantity','validation','missing','consumer'):row[{'missing':'missing_behavior'}.get(mutation,mutation)]='wrong'
    else:
        alias=next(a for a in m['path_aliases'] if a['consumer']=='ventilation' and re.fullmatch(a['pattern'],'ppfd_log'))
        if mutation=='alias':m['path_aliases'].remove(alias)
        elif mutation=='binding':alias['feature']='rule3.air_temperature'
        else:m['path_aliases'].append({**alias,'feature':'rule3.air_temperature'})
    with pytest.raises(AssertionError):check_vent_context_family_oracle(m)


@pytest.mark.parametrize('path,feature',[(p,spec[0]) for p,spec in vent_context_expected().items()])
def test_vent_context_actual_boundary_rejects_typed_evidence(path,feature):
    from datetime import datetime,timezone
    from services.vent_controller import evaluate_vent_decision
    from iot.sensor_math_reference import source_result
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_feature_compatibility import sample
    evidence=source_result(sample());kwargs=dict(crop='tomato',stage='vegetative',local_dt=datetime.now(timezone.utc),air_t=None,air_rh=None)
    kwargs[path]=evidence
    with pytest.raises(EvidenceNotEligible) as exc:evaluate_vent_decision(**kwargs)
    assert exc.value.path==path and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature==feature and not exc.value.decision.actuator_authorized


def test_vent_context_real_scope_and_log_forwarding():
    import ast
    from pathlib import Path
    from services.vent_contracts import validate_scope,VentContractError
    assert validate_scope(' F ',' P ','A')=={'farm':'f','plot':'p','window':'a'}
    with pytest.raises(VentContractError):validate_scope(' ',None,None)
    with pytest.raises(VentContractError):validate_scope('f','p','other')
    tree=ast.parse(Path('services/vent_controller.py').read_text())
    func=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='evaluate_vent_decision')
    calls=[n for n in ast.walk(func) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='_rule3_result']
    assert len(calls)==1 and 'ppfd_log' not in {kw.arg for kw in calls[0].keywords}


def vent_optional_light_expected():
    expected={'co2':('rule3.co2','measurement','vent_co2_reading','ppm','co2_concentration'),
              'co2.value':('rule3.co2','measurement','vent_co2_reading','ppm','co2_concentration')}
    for field in ('unit','timestamp','method','quality','source'):
        expected['co2.'+field]=('rule3.reading_'+field,'timestamp' if field=='timestamp' else 'reading_metadata','vent_co2_'+field,None,None)
    ppfd=('rule3.ppfd','measurement','vent_ppfd_series_reading','µmol/m²/s','ppfd')
    for path in ('ppfd_series','ppfd_series[0][1]','ppfd_series[0][1].value','ppfd_series[1][1]','ppfd_series[1][1].value'):expected[path]=ppfd
    for index in (0,1):
        expected[f'ppfd_series[{index}][0]']=('rule3.ppfd_sample_time','timestamp','vent_ppfd_sample_time',None,None)
        for field in ('unit','timestamp','method','quality','source'):
            expected[f'ppfd_series[{index}][1].{field}']=('rule3.reading_'+field,'timestamp' if field=='timestamp' else 'reading_metadata','vent_ppfd_'+field,None,None)
    expected['light_conversion_info']=('s3.vent_light_conversion_info','scientific_configuration','vent_light_info_object',None,None)
    names={'input_unit':'input_unit','output_unit':'output_unit','conversion':'conversion','lux_to_ppfd_factor':'factor','spectrum_profile':'spectrum','status':'status','calibration_reference':'calibration_reference','warning':'warning','samples_converted':'samples'}
    for field,family in names.items():expected['light_conversion_info.'+field]=('rule3.light_info_'+field,'scientific_configuration','vent_light_info_'+family,None,None)
    return expected


def check_vent_optional_light_family_oracle(matrix, *, actual_resolver=False):
    from preprocessing.feature_compatibility import _consumer_feature
    expected=vent_optional_light_expected();rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']=='ventilation']
    assert len(expected)==34
    seen=set()
    for path,fields in expected.items():
        hits=[r for r in rows if re.fullmatch(r['path_pattern'],path)]
        assert len(hits)==1,path
        row=hits[0];seen.add(id(row))
        assert (row['feature'],row['category'],row.get('contract_family'),row.get('unit'),row.get('quantity'))==fields,path
        assert all(row.get(k) for k in ('representation','applicability','validation','missing_behavior','source_method_profile_time_quality_scope','authority_restriction','test'))
        aliases=[a for a in matrix['path_aliases'] if a['consumer']=='ventilation' and re.fullmatch(a['pattern'],path)]
        assert len(aliases)==1 and aliases[0]['feature']==fields[0],path
        if actual_resolver:assert _consumer_feature('ventilation',path)==fields[0]
    assert len(seen)==23
    row=next(r for r in rows if re.fullmatch(r['path_pattern'],'light_conversion_info.lux_to_ppfd_factor'))
    assert row['validation']=='forwarded to Rule3 result.details.light_conversion without independent controller or Rule3 validation of this metadata field'
    assert row['missing_behavior']=='absent metadata allowed; declaration does not establish a valid conversion coefficient, physical calibration or independent evidence'
    return True


def test_vent_optional_light_family_oracle():
    from preprocessing.feature_compatibility import _consumer_feature,_feature_matrix
    assert check_vent_optional_light_family_oracle(_feature_matrix(),actual_resolver=True)
    assert _consumer_feature('ventilation','light_conversion_info.other')=='ventilation.unmapped_input'


@pytest.mark.parametrize('mutation',['row','category','unit','quantity','family_missing','family_wrong','validation','missing','alias','binding','consumer','competing'])
def test_vent_optional_light_family_oracle_rejects_mutation(mutation):
    from preprocessing.feature_compatibility import _feature_matrix
    m=copy.deepcopy(_feature_matrix())
    row=next(r for r in m['s3_contract_coverage'] if r['consumer']=='ventilation' and re.fullmatch(r['path_pattern'],'light_conversion_info.lux_to_ppfd_factor'))
    if mutation=='row':m['s3_contract_coverage'].remove(row)
    elif mutation=='family_missing':del row['contract_family']
    elif mutation=='family_wrong':row['contract_family']='wrong'
    elif mutation in ('category','unit','quantity','validation','missing','consumer'):row[{'missing':'missing_behavior'}.get(mutation,mutation)]='wrong'
    else:
        alias=next(a for a in m['path_aliases'] if a['consumer']=='ventilation' and re.fullmatch(a['pattern'],'light_conversion_info.lux_to_ppfd_factor'))
        if mutation=='alias':m['path_aliases'].remove(alias)
        elif mutation=='binding':alias['feature']='rule3.air_temperature'
        else:m['path_aliases'].append({**alias,'feature':'rule3.air_temperature'})
    with pytest.raises(AssertionError):check_vent_optional_light_family_oracle(m)


@pytest.mark.parametrize('path,feature',[(p,spec[0]) for p,spec in vent_optional_light_expected().items()])
def test_vent_optional_light_actual_boundary_rejects_typed_evidence(path,feature):
    from datetime import datetime,timezone
    from rules.common import Reading
    from services.vent_controller import evaluate_vent_decision
    from iot.sensor_math_reference import source_result
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_feature_compatibility import sample
    evidence=source_result(sample());now=datetime.now(timezone.utc)
    kwargs=dict(crop='tomato',stage='vegetative',local_dt=now,air_t=None,air_rh=None)
    if path in ('co2','ppfd_series','light_conversion_info'):kwargs[path]=evidence
    elif path.startswith('co2.'):
        reading=Reading(value=400,unit='ppm');setattr(reading,path.split('.')[1],evidence);kwargs['co2']=reading
    elif path.startswith('light_conversion_info.'):kwargs['light_conversion_info']={path.split('.')[1]:evidence}
    else:
        match=re.fullmatch(r'ppfd_series\[(\d+)\]\[(\d+)\](?:\.(\w+))?',path);assert match
        index,component,field=match.groups();series=[[now,Reading(value=100,unit='µmol/m²/s')],[now,Reading(value=100,unit='µmol/m²/s')]]
        index=int(index);component=int(component)
        if field:setattr(series[index][component],field,evidence)
        else:series[index][component]=evidence
        kwargs['ppfd_series']=series
    with pytest.raises(EvidenceNotEligible) as exc:evaluate_vent_decision(**kwargs)
    assert exc.value.path==path and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature==feature and not exc.value.decision.actuator_authorized


def test_real_dli_interval_validation_does_not_treat_lux_as_ppfd():
    from datetime import datetime,timedelta,timezone
    from rules.common import Reading
    from rules.rule3_dynamic import compute_dli
    now=datetime(2026,1,1,tzinfo=timezone.utc)
    series=[(now,Reading(value=100,unit='µmol/m²/s')),(now+timedelta(seconds=60),Reading(value=100,unit='µmol/m²/s'))]
    result=compute_dli(series,expected_s=60)
    assert result['complete'] and result['covered_seconds']==60
    with pytest.raises(ValueError):compute_dli([(now,Reading(value=100,unit='lux')),series[1]],expected_s=60)
    with pytest.raises(ValueError):compute_dli([(now.replace(tzinfo=None),series[0][1]),series[1]],expected_s=60)
    rejected=compute_dli([(now,Reading(value=100,unit='µmol/m²/s',quality='fault')),series[1]],expected_s=60)
    assert not rejected['complete'] and rejected['rejected_intervals']==1


def vent_lifecycle_climate_expected():
    expected={}
    for path,fields in {**vent_climate_expected(),**vent_weather_expected()}.items():
        if path.startswith('forecast'):continue
        feature,category,family,unit,quantity=fields
        expected[path]=(feature,category,'vent_lifecycle_'+family[len('vent_'):],unit,quantity)
    return expected


def check_vent_lifecycle_climate_oracle(matrix, *, actual_resolver=False):
    from preprocessing.feature_compatibility import _consumer_feature
    from services.vent_simulation import VentSimulation
    methods=('assess_operation_safety','create_operation','start_operation')
    for method in methods:
        params=inspect.signature(getattr(VentSimulation,method)).parameters
        assert all(k in params for k in ('air_t','air_rh','outside_t','outside_rh','weather_safety'))
    expected=vent_lifecycle_climate_expected();rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']=='vent_lifecycle']
    assert len(expected)==38
    seen=set()
    for path,fields in expected.items():
        hits=[r for r in rows if re.fullmatch(r['path_pattern'],path)]
        assert len(hits)==1,path
        row=hits[0];seen.add(id(row))
        assert (row['feature'],row['category'],row.get('contract_family'),row.get('unit'),row.get('quantity'))==fields,path
        assert row['actual_entry_points']==['services.vent_simulation.VentSimulation.'+name for name in methods]
        assert all(row.get(k) for k in ('representation','applicability','validation','missing_behavior','source_method_profile_time_quality_scope','authority_restriction','test'))
        aliases=[a for a in matrix['path_aliases'] if a['consumer']=='vent_lifecycle' and re.fullmatch(a['pattern'],path)]
        assert len(aliases)==1 and aliases[0]['feature']==fields[0],path
        if actual_resolver:assert _consumer_feature('vent_lifecycle',path)==fields[0]
    assert len(seen)==34
    row=next(r for r in rows if re.fullmatch(r['path_pattern'],'air_t.method'))
    assert row['validation']=='controller does not impose method restriction; canonical replay for Reading omits method while mapping serialization retains present keys'
    assert row['missing_behavior']=='missing method alone does not reject controller reading; method is not physical provenance'
    return True


def test_vent_lifecycle_climate_oracle():
    from preprocessing.feature_compatibility import _feature_matrix
    assert check_vent_lifecycle_climate_oracle(_feature_matrix(),actual_resolver=True)


@pytest.mark.parametrize('mutation',['row','category','unit','quantity','family_missing','family_wrong','validation','missing','alias','binding','consumer','competing','method_applicability'])
def test_vent_lifecycle_climate_oracle_rejects_mutation(mutation):
    from preprocessing.feature_compatibility import _feature_matrix
    m=copy.deepcopy(_feature_matrix())
    row=next(r for r in m['s3_contract_coverage'] if r['consumer']=='vent_lifecycle' and re.fullmatch(r['path_pattern'],'air_t.method'))
    if mutation=='row':m['s3_contract_coverage'].remove(row)
    elif mutation=='family_missing':del row['contract_family']
    elif mutation=='family_wrong':row['contract_family']='wrong'
    elif mutation=='method_applicability':row['actual_entry_points'].append('wrong')
    elif mutation in ('category','unit','quantity','validation','missing','consumer'):row[{'missing':'missing_behavior'}.get(mutation,mutation)]='wrong'
    else:
        alias=next(a for a in m['path_aliases'] if a['consumer']=='vent_lifecycle' and re.fullmatch(a['pattern'],'air_t.method'))
        if mutation=='alias':m['path_aliases'].remove(alias)
        elif mutation=='binding':alias['feature']='rule3.air_temperature'
        else:m['path_aliases'].append({**alias,'feature':'rule3.air_temperature'})
    with pytest.raises(AssertionError):check_vent_lifecycle_climate_oracle(m)


@pytest.mark.parametrize('path,feature',[(p,spec[0]) for p,spec in vent_lifecycle_climate_expected().items()])
def test_vent_lifecycle_create_climate_guard(tmp_path,path,feature):
    from datetime import datetime,timezone
    from rules.common import Reading
    from services.vent_simulation import VentSimulation
    from services.persistence import GreenhouseStore
    from iot.sensor_math_reference import source_result
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_feature_compatibility import sample
    evidence=source_result(sample());root,*tail=path.split('.')
    kwargs=dict(event_id='e',farm='f',plot='p',crop='tomato',stage='vegetative',environment='greenhouse',air_t=None,air_rh=None,weather_safety={},simulation=True,simulation_confirmed=True)
    if not tail:kwargs[root]=evidence
    elif root=='weather_safety':
        node=kwargs[root]
        for part in tail[:-1]:node=node.setdefault(part,{})
        node[tail[-1]]=evidence
    else:
        reading=Reading(value=20,unit='°C',timestamp=datetime.now(timezone.utc),quality='ok',source='synthetic_fixture')
        setattr(reading,tail[0],evidence);kwargs[root]=reading
    sim=VentSimulation(GreenhouseStore(tmp_path/'test.sqlite'))
    with pytest.raises(EvidenceNotEligible) as exc:sim.create_operation(**kwargs)
    assert exc.value.path==path and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature==feature and not exc.value.decision.actuator_authorized


@pytest.mark.parametrize('method',['start_operation','assess_operation_safety'])
def test_vent_lifecycle_other_climate_boundaries_guard_before_store(tmp_path,monkeypatch,method):
    from services.vent_simulation import VentSimulation
    from services.persistence import GreenhouseStore
    from iot.sensor_math_reference import source_result
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_feature_compatibility import sample
    store=GreenhouseStore(tmp_path/'test.sqlite');sim=VentSimulation(store);evidence=source_result(sample())
    def forbidden(*args,**kwargs):raise AssertionError('typed input must fail before store access')
    monkeypatch.setattr(store,'_connect',forbidden)
    kwargs=dict(operation_id='op',farm='f',plot='p',window='a',air_t=None,air_rh=None,weather_safety={'scope':{'farm':evidence}})
    if method=='start_operation':kwargs.update(event_id='e',expected_version=1,simulation=True,simulation_confirmed=True)
    with pytest.raises(EvidenceNotEligible) as exc:getattr(sim,method)(**kwargs)
    assert exc.value.path=='weather_safety.scope.farm' and exc.value.decision.evidence is evidence


def test_lifecycle_reading_replay_fingerprint_method_is_representation_specific():
    from rules.common import Reading
    from services.vent_simulation import _reading_to_dict
    assert 'method' not in _reading_to_dict(Reading(value=20,unit='°C',method='declared'))
    assert _reading_to_dict({'value':20,'unit':'°C','method':'declared'})['method']=='declared'


def vent_initialization_expected():
    return {'state':('s3.vent_lifecycle_state','device_declaration','vent_lifecycle_initial_state'),
            'quality':('s3.vent_lifecycle_quality','reading_metadata','vent_lifecycle_initial_quality'),
            'initialization_evidence':('s3.vent_lifecycle_initialization_evidence','advisory_context','vent_lifecycle_initial_evidence'),
            'initialization_evidence.provenance':('s3.vent_initialization_provenance','reading_metadata','vent_lifecycle_initial_provenance'),
            'initialization_evidence.synthetic':('s3.vent_initialization_synthetic','advisory_context','vent_lifecycle_initial_synthetic'),
            'initialization_evidence.synthetic_fixture':('s3.vent_initialization_synthetic_fixture','advisory_context','vent_lifecycle_initial_synthetic_fixture')}


def check_vent_initialization_family_oracle(matrix, *, actual_resolver=False):
    from preprocessing.feature_compatibility import _consumer_feature
    from services.vent_simulation import VentSimulation
    params=inspect.signature(VentSimulation.initialize_state).parameters
    assert all(n in params for n in ('state','quality','initialization_evidence','event_id','simulation','simulation_confirmed'))
    rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']=='vent_lifecycle']
    for path,(feature,category,family) in vent_initialization_expected().items():
        hits=[r for r in rows if re.fullmatch(r['path_pattern'],path)]
        assert len(hits)==1,path
        row=hits[0]
        assert (row['feature'],row['category'],row.get('contract_family'),row.get('unit'),row.get('quantity'))==(feature,category,family,None,None),path
        assert row['actual_entry_points']==['services.vent_simulation.VentSimulation.initialize_state']
        assert all(row.get(k) for k in ('representation','applicability','validation','missing_behavior','source_method_profile_time_quality_scope','authority_restriction','test'))
        aliases=[a for a in matrix['path_aliases'] if a['consumer']=='vent_lifecycle' and re.fullmatch(a['pattern'],path)]
        assert len(aliases)==1 and aliases[0]['feature']==feature,path
        if actual_resolver:assert _consumer_feature('vent_lifecycle',path)==feature
    row=next(r for r in rows if re.fullmatch(r['path_pattern'],'initialization_evidence.provenance'))
    assert row['validation']=='nonblank declared provenance; it is not an authenticated calibration'
    assert row['missing_behavior']=='missing/blank provenance rejects synthetic initialization'
    return True


def test_vent_initialization_family_oracle():
    from preprocessing.feature_compatibility import _feature_matrix
    assert check_vent_initialization_family_oracle(_feature_matrix(),actual_resolver=True)


@pytest.mark.parametrize('mutation',['row','category','unit','quantity','family_missing','family_wrong','validation','missing','alias','binding','consumer','competing','method_applicability'])
def test_vent_initialization_family_oracle_rejects_mutation(mutation):
    from preprocessing.feature_compatibility import _feature_matrix
    m=copy.deepcopy(_feature_matrix())
    row=next(r for r in m['s3_contract_coverage'] if r['consumer']=='vent_lifecycle' and re.fullmatch(r['path_pattern'],'initialization_evidence.provenance'))
    if mutation=='row':m['s3_contract_coverage'].remove(row)
    elif mutation=='family_missing':del row['contract_family']
    elif mutation=='family_wrong':row['contract_family']='wrong'
    elif mutation=='method_applicability':row['actual_entry_points'].append('wrong')
    elif mutation in ('category','unit','quantity','validation','missing','consumer'):row[{'missing':'missing_behavior'}.get(mutation,mutation)]='wrong'
    else:
        alias=next(a for a in m['path_aliases'] if a['consumer']=='vent_lifecycle' and re.fullmatch(a['pattern'],'initialization_evidence.provenance'))
        if mutation=='alias':m['path_aliases'].remove(alias)
        elif mutation=='binding':alias['feature']='rule3.air_temperature'
        else:m['path_aliases'].append({**alias,'feature':'rule3.air_temperature'})
    with pytest.raises(AssertionError):check_vent_initialization_family_oracle(m)


@pytest.mark.parametrize('path,feature',[(p,spec[0]) for p,spec in vent_initialization_expected().items()])
def test_vent_initialization_actual_boundary_preserves_typed_identity(tmp_path,monkeypatch,path,feature):
    from services.vent_simulation import VentSimulation
    from services.persistence import GreenhouseStore
    from iot.sensor_math_reference import source_result
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_feature_compatibility import sample
    store=GreenhouseStore(tmp_path/'test.sqlite');sim=VentSimulation(store);evidence=source_result(sample())
    def forbidden(*args,**kwargs):raise AssertionError('typed input must fail before reconciliation or store access')
    monkeypatch.setattr(sim,'_reconcile_persisted',forbidden);monkeypatch.setattr(store,'_connect',forbidden)
    kwargs=dict(farm='f',plot='p',window='a',state='closed',quality='ok',initialization_evidence={'provenance':'fixture','synthetic':True},event_id='e',simulation=True,simulation_confirmed=True)
    if '.' in path:
        root,field=path.split('.');kwargs[root][field]=evidence
    else:kwargs[path]=evidence
    with pytest.raises(EvidenceNotEligible) as exc:sim.initialize_state(**kwargs)
    assert exc.value.path==path and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature==feature and not exc.value.decision.actuator_authorized


# Independent transcription from the eleven public lifecycle signatures and
# their method bodies; read-only safety assessment is intentionally distinct.
_LIFECYCLE_MUTATIONS = ('acknowledge_operation', 'activate_override', 'cancel_operation',
    'confirm_result', 'create_operation', 'fail_operation', 'initialize_state',
    'mark_result_pending', 'release_override', 'start_operation')
_LIFECYCLE_ALL = tuple(sorted(_LIFECYCLE_MUTATIONS + ('assess_operation_safety',)))
_LIFECYCLE_TRANSITIONS = ('acknowledge_operation', 'cancel_operation', 'confirm_result',
    'fail_operation', 'mark_result_pending', 'start_operation')


def vent_lifecycle_identity_expected():
    return {
      'event_id':('device_declaration','event_identity',_LIFECYCLE_MUTATIONS),
      'operation_id':('device_declaration','operation_identity',tuple(sorted(_LIFECYCLE_TRANSITIONS+('assess_operation_safety',)))),
      'expected_version':('device_declaration','expected_version',tuple(sorted(_LIFECYCLE_TRANSITIONS+('release_override',)))),
      'farm':('scope_metadata','farm_scope',_LIFECYCLE_ALL),
      'plot':('scope_metadata','plot_scope',_LIFECYCLE_ALL),
      'window':('scope_metadata','window_scope',_LIFECYCLE_ALL),
      'simulation':('safety_configuration','simulation_opt_in',_LIFECYCLE_MUTATIONS),
      'simulation_confirmed':('safety_configuration','simulation_confirmed_opt_in',_LIFECYCLE_MUTATIONS),
      'now':('timestamp','reference_time',_LIFECYCLE_ALL),
    }


def check_vent_lifecycle_identity_oracle(matrix, *, actual_resolver=False):
    from preprocessing.feature_compatibility import _consumer_feature
    from services.vent_simulation import VentSimulation
    expected=vent_lifecycle_identity_expected()
    rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']=='vent_lifecycle']
    for path,(category,family,methods) in expected.items():
        # Check both presence and absence in all eleven actual signatures.
        assert tuple(name for name in _LIFECYCLE_ALL if path in inspect.signature(getattr(VentSimulation,name)).parameters)==methods
        hits=[r for r in rows if re.fullmatch(r['path_pattern'],path)]
        assert len(hits)==1,path
        row=hits[0];feature='s3.vent_lifecycle_'+path
        assert (row['feature'],row['category'],row.get('contract_family'),row.get('unit'),row.get('quantity'))==(feature,category,'vent_lifecycle_'+family,None,None)
        assert row['actual_entry_points']==['services.vent_simulation.VentSimulation.'+name for name in methods]
        assert all(row.get(k) for k in ('representation','applicability','validation','missing_behavior','source_method_profile_time_quality_scope','authority_restriction','test'))
        aliases=[a for a in matrix['path_aliases'] if a['consumer']=='vent_lifecycle' and re.fullmatch(a['pattern'],path)]
        assert len(aliases)==1 and aliases[0]['feature']==feature,path
        if actual_resolver:assert _consumer_feature('vent_lifecycle',path)==feature
    event=next(r for r in rows if re.fullmatch(r['path_pattern'],'event_id'))
    assert event['validation']=='initialize/create/transitions reject reserved timeout: prefix; override activation/release use a separate nonblank event validator; event identity participates in method-specific replay fingerprints'
    assert event['missing_behavior']=='missing or blank rejects; conflicting reuse rejects, identical supported replay is idempotent'
    return True


def test_vent_lifecycle_identity_oracle():
    from preprocessing.feature_compatibility import _feature_matrix
    assert check_vent_lifecycle_identity_oracle(_feature_matrix(),actual_resolver=True)


@pytest.mark.parametrize('mutation',['row','category','unit','quantity','family_missing','family_wrong','validation','missing','alias','binding','consumer','competing','method_applicability'])
def test_vent_lifecycle_identity_oracle_rejects_mutation(mutation):
    from preprocessing.feature_compatibility import _feature_matrix
    m=copy.deepcopy(_feature_matrix())
    row=next(r for r in m['s3_contract_coverage'] if r['consumer']=='vent_lifecycle' and re.fullmatch(r['path_pattern'],'event_id'))
    if mutation=='row':m['s3_contract_coverage'].remove(row)
    elif mutation=='family_missing':del row['contract_family']
    elif mutation=='family_wrong':row['contract_family']='wrong'
    elif mutation=='method_applicability':row['actual_entry_points'].append('wrong')
    elif mutation in ('category','unit','quantity','validation','missing','consumer'):row[{'missing':'missing_behavior'}.get(mutation,mutation)]='wrong'
    else:
        alias=next(a for a in m['path_aliases'] if a['consumer']=='vent_lifecycle' and re.fullmatch(a['pattern'],'event_id'))
        if mutation=='alias':m['path_aliases'].remove(alias)
        elif mutation=='binding':alias['feature']='rule3.air_temperature'
        else:m['path_aliases'].append({**alias,'feature':'rule3.air_temperature'})
    with pytest.raises(AssertionError):check_vent_lifecycle_identity_oracle(m)


@pytest.mark.parametrize('method,path',[(method,path) for path,(_,_,methods) in vent_lifecycle_identity_expected().items() for method in methods])
def test_vent_lifecycle_identity_guard_each_applicable_method(tmp_path,monkeypatch,method,path):
    from services.vent_simulation import VentSimulation
    from services.persistence import GreenhouseStore
    from iot.sensor_math_reference import source_result
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_feature_compatibility import sample
    store=GreenhouseStore(tmp_path/'test.sqlite');sim=VentSimulation(store);evidence=source_result(sample())
    def forbidden(*args,**kwargs):raise AssertionError('guard must run before persistence or reconciliation')
    monkeypatch.setattr(store,'_connect',forbidden);monkeypatch.setattr(sim,'_reconcile_persisted',forbidden)
    values=dict(event_id='e',operation_id='op',override_id='ov',farm='f',plot='p',window='a',expected_version=1,
        crop='tomato',stage='vegetative',environment='greenhouse',air_t=None,air_rh=None,weather_safety={},
        state='closed',initialization_evidence={'provenance':'fixture','synthetic':True},
        simulation=True,simulation_confirmed=True,reported_state='closed',reported_quality='ok',
        evidence_timestamp='2026-01-01T00:00:00+00:00',provenance='fixture',requested_position='open',
        operator='operator',reason='reason',duration_s=1)
    params=inspect.signature(getattr(sim,method)).parameters
    kwargs={key:value for key,value in values.items() if key in params};kwargs[path]=evidence
    with pytest.raises(EvidenceNotEligible) as exc:getattr(sim,method)(**kwargs)
    assert exc.value.path==path and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature=='s3.vent_lifecycle_'+path and not exc.value.decision.actuator_authorized


def test_lifecycle_identity_validators_and_lane_isolation():
    from services.vent_simulation import VentSimulation, VentSimulationError, _require_client_event_id, _strict_version, _norm_scope, _require_opt_in
    from services.vent_contracts import vent_resource_key,normalize_override_scope,VentContractError
    assert _norm_scope(' Farm ',None)==('farm',None)
    for item in ('', '  ', 1, False):
        with pytest.raises(VentSimulationError):_norm_scope(item,'p')
    assert vent_resource_key('a,b','c','a')!=vent_resource_key('a','b,c','a')
    assert vent_resource_key('f','p','a')!=vent_resource_key('f','p','b')
    assert vent_resource_key('f','p',None)==vent_resource_key('f','p','legacy')
    assert normalize_override_scope(' GROUP ')=='group'
    with pytest.raises(VentContractError):normalize_override_scope(None)
    with pytest.raises(VentSimulationError):_require_client_event_id('timeout:op:1')
    assert VentSimulation._override_event_id('timeout:op:1')=='timeout:op:1'
    for version in (True,False,'1',0,-1,None):
        with pytest.raises(VentSimulationError):_strict_version(version)
    for first,second in ((1,True),(True,1),(None,True),(True,False)):
        with pytest.raises(VentSimulationError):_require_opt_in(first,second)
    _require_opt_in(True,True)


def vent_create_context_expected():
    return {'crop':('applicability_context','create_crop'),
            'stage':('applicability_context','create_stage'),
            'environment':('applicability_context','create_environment'),
            'desired_state':('device_declaration','create_desired_state'),
            'manual_override_id':('device_declaration','create_override_id')}


def check_vent_create_context_oracle(matrix, *, actual_resolver=False):
    from preprocessing.feature_compatibility import _consumer_feature
    from services.vent_simulation import VentSimulation
    rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']=='vent_lifecycle']
    for path,(category,family) in vent_create_context_expected().items():
        assert path in inspect.signature(VentSimulation.create_operation).parameters
        hits=[r for r in rows if re.fullmatch(r['path_pattern'],path)]
        assert len(hits)==1,path
        row=hits[0];feature='s3.vent_lifecycle_'+path
        assert (row['feature'],row['category'],row.get('contract_family'),row.get('unit'),row.get('quantity'))==(feature,category,'vent_lifecycle_'+family,None,None)
        assert row['actual_entry_points']==['services.vent_simulation.VentSimulation.create_operation']
        assert all(row.get(k) for k in ('representation','applicability','validation','missing_behavior','source_method_profile_time_quality_scope','authority_restriction','test'))
        aliases=[a for a in matrix['path_aliases'] if a['consumer']=='vent_lifecycle' and re.fullmatch(a['pattern'],path)]
        assert len(aliases)==1 and aliases[0]['feature']==feature,path
        if actual_resolver:assert _consumer_feature('vent_lifecycle',path)==feature
    row=next(r for r in rows if re.fullmatch(r['path_pattern'],'manual_override_id'))
    assert row['validation']=='when supplied resolves persisted active, unexpired and scope-covering override inside create transaction; lookup strips identifier'
    assert row['missing_behavior']=='None selects automatic path; invalid or foreign override rejects when reached; earlier reconciliation may already have occurred'
    return True


def test_vent_lifecycle_create_context_oracle():
    from preprocessing.feature_compatibility import _feature_matrix
    assert check_vent_create_context_oracle(_feature_matrix(),actual_resolver=True)


@pytest.mark.parametrize('mutation',['row','category','unit','quantity','family_missing','family_wrong','validation','missing','alias','binding','consumer','competing','method_applicability'])
def test_vent_lifecycle_create_context_oracle_rejects_mutation(mutation):
    from preprocessing.feature_compatibility import _feature_matrix
    m=copy.deepcopy(_feature_matrix())
    row=next(r for r in m['s3_contract_coverage'] if r['consumer']=='vent_lifecycle' and re.fullmatch(r['path_pattern'],'manual_override_id'))
    if mutation=='row':m['s3_contract_coverage'].remove(row)
    elif mutation=='family_missing':del row['contract_family']
    elif mutation=='family_wrong':row['contract_family']='wrong'
    elif mutation=='method_applicability':row['actual_entry_points'].append('wrong')
    elif mutation in ('category','unit','quantity','validation','missing','consumer'):row[{'missing':'missing_behavior'}.get(mutation,mutation)]='wrong'
    else:
        alias=next(a for a in m['path_aliases'] if a['consumer']=='vent_lifecycle' and re.fullmatch(a['pattern'],'manual_override_id'))
        if mutation=='alias':m['path_aliases'].remove(alias)
        elif mutation=='binding':alias['feature']='rule3.air_temperature'
        else:m['path_aliases'].append({**alias,'feature':'rule3.air_temperature'})
    with pytest.raises(AssertionError):check_vent_create_context_oracle(m)


@pytest.mark.parametrize('path',vent_create_context_expected())
def test_vent_lifecycle_create_context_guard_before_store(tmp_path,monkeypatch,path):
    from services.vent_simulation import VentSimulation
    from services.persistence import GreenhouseStore
    from iot.sensor_math_reference import source_result
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_feature_compatibility import sample
    store=GreenhouseStore(tmp_path/'test.sqlite');sim=VentSimulation(store);evidence=source_result(sample())
    def forbidden(*args,**kwargs):raise AssertionError('guard must run before persistence or reconciliation')
    monkeypatch.setattr(store,'_connect',forbidden);monkeypatch.setattr(sim,'_reconcile_persisted',forbidden)
    kwargs=dict(event_id='e',farm='f',plot='p',window='a',crop='tomato',stage='vegetative',environment='greenhouse',air_t=None,air_rh=None,weather_safety={},simulation=True,simulation_confirmed=True);kwargs[path]=evidence
    with pytest.raises(EvidenceNotEligible) as exc:sim.create_operation(**kwargs)
    assert exc.value.path==path and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature=='s3.vent_lifecycle_'+path and not exc.value.decision.actuator_authorized


@pytest.mark.parametrize('path,value',[('crop',' '),('stage',None),('environment','Greenhouse'),('desired_state','unknown')])
def test_lifecycle_create_context_validation_before_reconciliation(tmp_path,monkeypatch,path,value):
    from services.vent_simulation import VentSimulation, VentSimulationError
    from services.persistence import GreenhouseStore
    sim=VentSimulation(GreenhouseStore(tmp_path/'test.sqlite'))
    def forbidden(*args,**kwargs):raise AssertionError('invalid context should not reach reconciliation')
    monkeypatch.setattr(sim,'_reconcile_persisted',forbidden)
    kwargs=dict(event_id='e',farm='f',plot='p',window='a',crop='tomato',stage='vegetative',environment='greenhouse',air_t=None,air_rh=None,weather_safety={'hazard_state':'clear'},simulation=True,simulation_confirmed=True);kwargs[path]=value
    with pytest.raises(VentSimulationError):sim.create_operation(**kwargs)


def vent_confirmation_expected():
    return {'reported_state':('device_declaration','confirm_state'),
            'reported_quality':('reading_metadata','confirm_quality'),
            'evidence_timestamp':('timestamp','confirm_time'),
            'provenance':('reading_metadata','confirm_provenance')}


def check_vent_confirmation_oracle(matrix, *, actual_resolver=False):
    from preprocessing.feature_compatibility import _consumer_feature
    from services.vent_simulation import VentSimulation
    rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']=='vent_lifecycle']
    for path,(category,family) in vent_confirmation_expected().items():
        assert path in inspect.signature(VentSimulation.confirm_result).parameters
        hits=[r for r in rows if re.fullmatch(r['path_pattern'],path)];assert len(hits)==1,path
        row=hits[0];feature='s3.vent_lifecycle_'+path
        assert (row['feature'],row['category'],row.get('contract_family'),row.get('unit'),row.get('quantity'))==(feature,category,'vent_lifecycle_'+family,None,None)
        assert row['actual_entry_points']==['services.vent_simulation.VentSimulation.confirm_result']
        assert all(row.get(k) for k in ('representation','applicability','validation','missing_behavior','source_method_profile_time_quality_scope','authority_restriction','test'))
        aliases=[a for a in matrix['path_aliases'] if a['consumer']=='vent_lifecycle' and re.fullmatch(a['pattern'],path)]
        assert len(aliases)==1 and aliases[0]['feature']==feature,path
        if actual_resolver:assert _consumer_feature('vent_lifecycle',path)==feature
    row=next(r for r in rows if re.fullmatch(r['path_pattern'],'evidence_timestamp'))
    assert row['validation']=='parse aware time before ownership; confirmation checks not future and not before valid movement-start or result-pending timestamps'
    assert row['missing_behavior']=='missing, malformed or naive time rejects; future or incompatible lifecycle timestamps persist failed operation and uncertain/unknown position'
    return True


def test_vent_lifecycle_confirmation_oracle():
    from preprocessing.feature_compatibility import _feature_matrix
    assert check_vent_confirmation_oracle(_feature_matrix(),actual_resolver=True)


@pytest.mark.parametrize('mutation',['row','category','unit','quantity','family_missing','family_wrong','validation','missing','alias','binding','consumer','competing','method_applicability'])
def test_vent_lifecycle_confirmation_oracle_rejects_mutation(mutation):
    from preprocessing.feature_compatibility import _feature_matrix
    m=copy.deepcopy(_feature_matrix())
    row=next(r for r in m['s3_contract_coverage'] if r['consumer']=='vent_lifecycle' and re.fullmatch(r['path_pattern'],'evidence_timestamp'))
    if mutation=='row':m['s3_contract_coverage'].remove(row)
    elif mutation=='family_missing':del row['contract_family']
    elif mutation=='family_wrong':row['contract_family']='wrong'
    elif mutation=='method_applicability':row['actual_entry_points'].append('wrong')
    elif mutation in ('category','unit','quantity','validation','missing','consumer'):row[{'missing':'missing_behavior'}.get(mutation,mutation)]='wrong'
    else:
        alias=next(a for a in m['path_aliases'] if a['consumer']=='vent_lifecycle' and re.fullmatch(a['pattern'],'evidence_timestamp'))
        if mutation=='alias':m['path_aliases'].remove(alias)
        elif mutation=='binding':alias['feature']='rule3.air_temperature'
        else:m['path_aliases'].append({**alias,'feature':'rule3.air_temperature'})
    with pytest.raises(AssertionError):check_vent_confirmation_oracle(m)


@pytest.mark.parametrize('path',vent_confirmation_expected())
def test_vent_confirmation_guard_before_store(tmp_path,monkeypatch,path):
    from services.vent_simulation import VentSimulation
    from services.persistence import GreenhouseStore
    from iot.sensor_math_reference import source_result
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_feature_compatibility import sample
    store=GreenhouseStore(tmp_path/'test.sqlite');sim=VentSimulation(store);evidence=source_result(sample())
    def forbidden(*args,**kwargs):raise AssertionError('guard must run before persistence or reconciliation')
    monkeypatch.setattr(store,'_connect',forbidden);monkeypatch.setattr(sim,'_reconcile_persisted',forbidden)
    kwargs=dict(event_id='e',operation_id='op',farm='f',plot='p',window='a',expected_version=1,reported_state='open',reported_quality='ok',evidence_timestamp='2026-01-01T00:00:00+00:00',provenance='synthetic_fixture',simulation=True,simulation_confirmed=True);kwargs[path]=evidence
    with pytest.raises(EvidenceNotEligible) as exc:sim.confirm_result(**kwargs)
    assert exc.value.path==path and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature=='s3.vent_lifecycle_'+path and not exc.value.decision.actuator_authorized


@pytest.mark.parametrize('path,value',[('reported_state','unknown'),('reported_quality','bad'),('evidence_timestamp','2026-01-01T00:00:00'),('provenance',' ')])
def test_vent_confirmation_rejects_invalid_form_before_ownership(tmp_path,monkeypatch,path,value):
    from services.vent_simulation import VentSimulation,VentSimulationError
    from services.persistence import GreenhouseStore
    sim=VentSimulation(GreenhouseStore(tmp_path/'test.sqlite'))
    def forbidden(*args,**kwargs):raise AssertionError('form validation must precede ownership access')
    monkeypatch.setattr(sim,'_require_owned_operation',forbidden)
    kwargs=dict(event_id='e',operation_id='op',farm='f',plot='p',window='a',expected_version=1,reported_state='open',reported_quality='ok',evidence_timestamp='2026-01-01T00:00:00+00:00',provenance='synthetic_fixture',simulation=True,simulation_confirmed=True);kwargs[path]=value
    with pytest.raises(VentSimulationError):sim.confirm_result(**kwargs)


def vent_action_expected():
    return {'requested_position':('device_declaration','override_position',None,None,('activate_override',)),
      'operator':('device_declaration','override_operator',None,None,('activate_override','release_override')),
      'reason':('advisory_context','action_reason',None,None,('activate_override','cancel_operation','fail_operation')),
      'duration_s':('safety_configuration','override_duration','s','duration',('activate_override',)),
      'override_id':('device_declaration','release_override_id',None,None,('release_override',)),
      'evidence':('advisory_context','failure_evidence',None,None,('fail_operation',))}


def check_vent_action_oracle(matrix, *, actual_resolver=False):
    from preprocessing.feature_compatibility import _consumer_feature
    from services.vent_simulation import VentSimulation
    rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']=='vent_lifecycle']
    for path,(category,family,unit,quantity,methods) in vent_action_expected().items():
        assert tuple(name for name in _LIFECYCLE_ALL if path in inspect.signature(getattr(VentSimulation,name)).parameters)==methods
        hits=[r for r in rows if re.fullmatch(r['path_pattern'],path)];assert len(hits)==1,path
        row=hits[0];feature='s3.vent_lifecycle_'+path
        assert (row['feature'],row['category'],row.get('contract_family'),row.get('unit'),row.get('quantity'))==(feature,category,'vent_lifecycle_'+family,unit,quantity)
        assert row['actual_entry_points']==['services.vent_simulation.VentSimulation.'+name for name in methods]
        assert all(row.get(k) for k in ('representation','applicability','validation','missing_behavior','source_method_profile_time_quality_scope','authority_restriction','test'))
        aliases=[a for a in matrix['path_aliases'] if a['consumer']=='vent_lifecycle' and re.fullmatch(a['pattern'],path)]
        assert len(aliases)==1 and aliases[0]['feature']==feature,path
        if actual_resolver:assert _consumer_feature('vent_lifecycle',path)==feature
    duration=matrix['contracts']['s3.vent_lifecycle_duration_s']
    assert (duration['category'],duration['unit'],duration['quantity'])==('safety_configuration','s','duration')
    row=next(r for r in rows if re.fullmatch(r['path_pattern'],'reason'))
    assert row['validation']=='activation requires trimmed nonblank bounded text; failure requires trimmed nonblank text; cancellation accepts any string or None'
    assert row['missing_behavior']=='missing/blank activation or failure reason rejects; cancellation may omit reason or provide blank string'
    return True


def test_vent_lifecycle_action_oracle():
    from preprocessing.feature_compatibility import _feature_matrix
    assert check_vent_action_oracle(_feature_matrix(),actual_resolver=True)


@pytest.mark.parametrize('mutation',['row','category','unit','quantity','family_missing','family_wrong','validation','missing','alias','binding','consumer','competing','method_applicability'])
def test_vent_lifecycle_action_oracle_rejects_mutation(mutation):
    from preprocessing.feature_compatibility import _feature_matrix
    m=copy.deepcopy(_feature_matrix())
    row=next(r for r in m['s3_contract_coverage'] if r['consumer']=='vent_lifecycle' and re.fullmatch(r['path_pattern'],'reason'))
    if mutation=='row':m['s3_contract_coverage'].remove(row)
    elif mutation=='family_missing':del row['contract_family']
    elif mutation=='family_wrong':row['contract_family']='wrong'
    elif mutation=='method_applicability':row['actual_entry_points'].append('wrong')
    elif mutation in ('category','unit','quantity','validation','missing','consumer'):row[{'missing':'missing_behavior'}.get(mutation,mutation)]='wrong'
    else:
        alias=next(a for a in m['path_aliases'] if a['consumer']=='vent_lifecycle' and re.fullmatch(a['pattern'],'reason'))
        if mutation=='alias':m['path_aliases'].remove(alias)
        elif mutation=='binding':alias['feature']='rule3.air_temperature'
        else:m['path_aliases'].append({**alias,'feature':'rule3.air_temperature'})
    with pytest.raises(AssertionError):check_vent_action_oracle(m)


@pytest.mark.parametrize('method,path',[(method,path) for path,(_,_,_,_,methods) in vent_action_expected().items() for method in methods])
def test_vent_action_guard_each_applicable_method(tmp_path,monkeypatch,method,path):
    from services.vent_simulation import VentSimulation
    from services.persistence import GreenhouseStore
    from iot.sensor_math_reference import source_result
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_feature_compatibility import sample
    store=GreenhouseStore(tmp_path/'test.sqlite');sim=VentSimulation(store);evidence=source_result(sample())
    def forbidden(*args,**kwargs):raise AssertionError('guard must run before persistence or reconciliation')
    monkeypatch.setattr(store,'_connect',forbidden);monkeypatch.setattr(sim,'_reconcile_persisted',forbidden)
    values=dict(event_id='e',operation_id='op',override_id='ov',farm='f',plot='p',window='a',expected_version=1,
        simulation=True,simulation_confirmed=True,requested_position='open',operator='operator',reason='reason',duration_s=1)
    kwargs={key:value for key,value in values.items() if key in inspect.signature(getattr(sim,method)).parameters};kwargs[path]=evidence
    with pytest.raises(EvidenceNotEligible) as exc:getattr(sim,method)(**kwargs)
    assert exc.value.path==path and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature=='s3.vent_lifecycle_'+path and not exc.value.decision.actuator_authorized


def test_lifecycle_override_and_failure_actual_validators():
    from services.vent_contracts import validate_override_duration,validate_override_text,validate_desired_state,VentContractError
    from services.vent_simulation import _canonical_evidence
    for duration in (True,0,-1,float('nan'),3601):
        with pytest.raises(VentContractError):validate_override_duration(duration)
    assert validate_override_duration(3600)==3600
    with pytest.raises(VentContractError):validate_override_text(' ',field='reason',max_len=512)
    with pytest.raises(VentContractError):validate_desired_state('unknown')
    assert _canonical_evidence({'freshness_seconds':3,'nested':[{'freshness_seconds':4,'reason':'x'}]})=={'nested':[{'reason':'x'}]}


# Transcribed from simulation_profile_for, _simulation_decision_body and
# simulation_approval_block, not from the generator's field vocabulary.
_SIMULATION_PROFILE_FIELDS = ('media','method','unit','start','target','stop','key','source')


@pytest.mark.parametrize('profile_id',['plain','key.with[delimiters]','a"b','', 'name\\tail'])
@pytest.mark.parametrize('field',_SIMULATION_PROFILE_FIELDS)
def test_simulation_structured_profile_key_and_field_real_boundary(profile_id,field):
    from preprocessing.feature_compatibility import EvidenceNotEligible,_consumer_feature,_path_child
    from services.rule4_simulation import simulation_irrigation_decision
    from iot.sensor_math_reference import source_result
    from test_f02_b3_2_feature_compatibility import sample
    evidence=source_result(sample());profiles={profile_id:{field:evidence}}
    path=_path_child(_path_child('simulation_profiles',profile_id),field)
    assert _consumer_feature('rule4_simulation',path,profile=profiles,segments=(profile_id,field))=='s3.sim_profile_'+field
    with pytest.raises(EvidenceNotEligible) as exc:
        simulation_irrigation_decision('tomato','vegetative','soil',None,None,{}, {},method='capacitive_calibrated',simulation_profiles=profiles)
    assert exc.value.path==path and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature=='s3.sim_profile_'+field and not exc.value.decision.actuator_authorized


@pytest.mark.parametrize('profile_id',['plain','x.y',''])
def test_simulation_structured_profile_entry_boundary(profile_id):
    from preprocessing.feature_compatibility import EvidenceNotEligible,_consumer_feature,_path_child
    from services.rule4_simulation import simulation_irrigation_decision
    from iot.sensor_math_reference import source_result
    from test_f02_b3_2_feature_compatibility import sample
    evidence=source_result(sample());profiles={profile_id:evidence};path=_path_child('simulation_profiles',profile_id)
    assert _consumer_feature('rule4_simulation',path,profile=profiles,segments=(profile_id,))=='s3.sim_profile_entry'
    with pytest.raises(EvidenceNotEligible) as exc:
        simulation_irrigation_decision('tomato','vegetative','soil',None,None,{}, {},method='capacitive_calibrated',simulation_profiles=profiles)
    assert exc.value.path==path and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature=='s3.sim_profile_entry' and not exc.value.decision.actuator_authorized


def test_simulation_profile_finite_grammar_unknown_and_ambiguous(monkeypatch):
    from preprocessing import feature_compatibility as c
    profiles={'x.y':{'start':10,'unknown':1}}
    path='simulation_profiles["x.y"].start'
    assert tuple(c._feature_matrix()['s3_simulation_profile_fields'])==_SIMULATION_PROFILE_FIELDS
    assert c._consumer_feature('rule4_simulation','simulation_profiles["x.y"].unknown',profile=profiles,segments=('x.y','unknown'))=='rule4_simulation.unmapped_input'
    assert c._consumer_feature('rule4_simulation','simulation_profiles.absent.start',profile=profiles,segments=('absent','start'))=='rule4_simulation.unmapped_input'
    assert c._consumer_feature('rule4_simulation','simulation_profiles["x.y"].stop',profile=profiles,segments=('x.y','stop'))=='rule4_simulation.unmapped_input'
    with pytest.raises(ValueError,match='ambiguous structured'):
        c._consumer_feature('rule4_simulation','simulation_profiles.x.y.start',profile=profiles,segments=('x.y','start'))
    m=copy.deepcopy(c._feature_matrix());m['path_aliases'].append({'consumer':'rule4_simulation','pattern':r'^simulation_profiles\["x\.y"\]\.start$','feature':'rule4.air_temperature'})
    monkeypatch.setattr(c,'_feature_matrix',lambda:m)
    with pytest.raises(ValueError,match='ambiguous compatibility'):
        c._consumer_feature('rule4_simulation',path,profile=profiles,segments=('x.y','start'))


def test_simulation_profile_loader_and_direct_match_are_distinct():
    from services.rule4_simulation import _validate_profile,simulation_profile_for,simulation_approval_block,Rule4SimulationError
    entry={'media':'soil','method':'capacitive_calibrated','unit':'%VWC','start':10,'target':20,'stop':20,'source':'fixture'}
    with pytest.raises(Rule4SimulationError):_validate_profile('x',entry)
    assert simulation_profile_for({'':entry},'soil','capacitive_calibrated')==('',entry)
    assert simulation_profile_for({'a':entry,'b':dict(entry)},'soil','capacitive_calibrated')==(None,None)
    assert simulation_approval_block(entry)['simulation_source']=='fixture'


def check_simulation_profile_metadata_oracle(matrix):
    expected={
      'entry':('mapping value','selected through unique media/method match; direct consumer assumes entries provide mapping .get','malformed entry may raise; missing or ambiguous match yields insufficient threshold',None,None),
      'media':('mapping field','direct selector compares this value exactly to requested medium','missing or nonmatching media cannot select profile',None,None),
      'method':('mapping field','direct selector compares this value exactly to requested method','missing or nonmatching method cannot select profile',None,None),
      'unit':('unit string','selected threshold must explicitly use %VWC','missing or different unit returns insufficient threshold_unit',None,None),
      'start':('finite nonboolean number','selected threshold requires 0 <= start < target <= stop <= 100','missing or invalid value returns insufficient threshold','%VWC','soil_vwc'),
      'target':('finite nonboolean number','selected threshold requires 0 <= start < target <= stop <= 100','absent target defaults to stop; invalid value returns insufficient threshold','%VWC','soil_vwc'),
      'stop':('finite nonboolean number','selected threshold requires 0 <= start < target <= stop <= 100','missing or invalid value returns insufficient threshold','%VWC','soil_vwc'),
      'key':('declared profile identity','used in the software-only approval detail for the first media/method match','missing field reports None; not an authenticated profile identity',None,None),
      'source':('declared source','used in the software-only approval detail for the first media/method match','missing field reports None; not an authenticated source',None,None)}
    assert tuple(matrix['s3_simulation_profile_fields'])==_SIMULATION_PROFILE_FIELDS
    for name,(representation,validation,missing,unit,quantity) in expected.items():
        c=matrix['contracts']['s3.sim_profile_'+name]
        assert (c['category'],c['contract_family'],c['representation'],c['validation'],c['missing_behavior'],c['unit'],c['quantity'])==('scientific_configuration','rule4_sim_profile_'+name,representation,validation,missing,unit,quantity)
        assert c['compatibility_role']=='non_measurement'
        assert 'direct consumer does not invoke config loader validation' in c['source_method_profile_time_quality_scope']
        assert 'no production threshold approval or physical actuation' in c['authority_restriction']
    return True


def test_simulation_profile_metadata_oracle():
    from preprocessing.feature_compatibility import _feature_matrix
    assert check_simulation_profile_metadata_oracle(_feature_matrix())


@pytest.mark.parametrize('mutation',['family','category','unit','quantity','representation','validation','missing_behavior','authority_restriction','source_method_profile_time_quality_scope','remove_field','extra_field','missing_contract'])
def test_simulation_profile_metadata_oracle_rejects_mutation(mutation):
    from preprocessing.feature_compatibility import _feature_matrix
    matrix=copy.deepcopy(_feature_matrix());c=matrix['contracts']['s3.sim_profile_target']
    if mutation=='remove_field':matrix['s3_simulation_profile_fields'].remove('target')
    elif mutation=='extra_field':matrix['s3_simulation_profile_fields'].append('future')
    elif mutation=='missing_contract':del matrix['contracts']['s3.sim_profile_target']
    else:c['contract_family' if mutation=='family' else mutation]='wrong'
    with pytest.raises((AssertionError,KeyError)):check_simulation_profile_metadata_oracle(matrix)


_VENT_PROFILE_SETTINGS = {
    'min_cooling_delta_c':('temperature_difference','°C'),
    'min_humidity_ratio_delta_gkg':('humidity_ratio_difference','g/kg'),
    'rh_vent_max_outside_warmer_c':('temperature_difference','°C'),
    'max_vent_cooling_below_target_c':('temperature_difference','°C')}


def vent_profile_settings_expected():
    result={('settings',):('settings',None,None),('settings','rule3'):('rule3',None,None)}
    for field,(quantity,unit) in _VENT_PROFILE_SETTINGS.items():result[('settings','rule3',field)]=(field,quantity,unit)
    return result


def check_vent_profile_settings_oracle(matrix):
    entries=[x for x in matrix['dynamic_profile_grammar'] if x['boundary']=='ventilation' and x['segments'][0]=='settings']
    assert {tuple(e['segments']) for e in entries}==set(vent_profile_settings_expected())
    assert len(entries)==len(vent_profile_settings_expected())
    for parts,(field,quantity,unit) in vent_profile_settings_expected().items():
        entry=next(e for e in entries if tuple(e['segments'])==parts)
        assert entry['feature']=='s3.vent_profile_'+field and entry['execution']=='typed evidence unavailable'
        c=matrix['contracts'][entry['feature']]
        assert (c['category'],c['quantity'],c['unit'],c['contract_family'],c['compatibility_role'])==('scientific_configuration',quantity,unit,'vent_profile_'+field,'non_measurement')
        assert c['representation']==('mapping' if field in ('settings','rule3') else 'finite nonboolean numeric')
        assert c['source_method_profile_time_quality_scope']=='unverified internal profile configuration; not a physical measurement'
        assert c['authority_restriction']=='diagnostic settings only; never independently authorizes a vent movement'
        assert all(c.get(k) for k in ('applicability','validation','missing_behavior','test'))
    c=matrix['contracts']['s3.vent_profile_min_cooling_delta_c']
    assert c['validation']=='controller reads four effective numeric settings; each must be finite and nonnegative'
    assert c['missing_behavior']=='absent setting uses existing controller default; invalid effective numeric setting blocks'
    return True


def test_vent_profile_settings_oracle():
    from preprocessing.feature_compatibility import _feature_matrix
    assert check_vent_profile_settings_oracle(_feature_matrix())


@pytest.mark.parametrize('mutation',['missing_path','extra_path','family','category','unit','quantity','representation','validation','missing_behavior','authority_restriction','source_method_profile_time_quality_scope','binding','duplicate'])
def test_vent_profile_settings_oracle_rejects_mutation(mutation):
    from preprocessing.feature_compatibility import _feature_matrix
    matrix=copy.deepcopy(_feature_matrix());entries=matrix['dynamic_profile_grammar']
    entry=next(x for x in entries if x['boundary']=='ventilation' and x['segments']==['settings','rule3','min_cooling_delta_c'])
    contract=matrix['contracts'][entry['feature']]
    if mutation=='missing_path':entries.remove(entry)
    elif mutation=='extra_path':entries.append({**entry,'segments':['settings','rule3','future']})
    elif mutation=='binding':entry['feature']='s3.vent_profile_rule3'
    elif mutation=='duplicate':entries.append(copy.deepcopy(entry))
    else:contract['contract_family' if mutation=='family' else mutation]='wrong'
    with pytest.raises(AssertionError):check_vent_profile_settings_oracle(matrix)


@pytest.mark.parametrize('parts,field',[(parts,meta[0]) for parts,meta in vent_profile_settings_expected().items()])
def test_vent_profile_settings_actual_boundary(parts,field):
    from datetime import datetime,timezone
    from services.vent_controller import evaluate_vent_decision
    from preprocessing.feature_compatibility import EvidenceNotEligible,_consumer_feature
    from iot.sensor_math_reference import source_result
    from test_f02_b3_2_feature_compatibility import sample
    evidence=source_result(sample());profile={};cursor=profile
    for segment in parts[:-1]:cursor=cursor.setdefault(segment,{})
    cursor[parts[-1]]=evidence
    path='profile_data.'+'.'.join(parts)
    assert _consumer_feature('ventilation',path,profile=profile,segments=parts)=='s3.vent_profile_'+field
    with pytest.raises(EvidenceNotEligible) as exc:
        evaluate_vent_decision(crop='tomato',stage='vegetative',local_dt=datetime.now(timezone.utc),air_t=None,air_rh=None,profile_data=profile)
    assert exc.value.path==path and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature=='s3.vent_profile_'+field and not exc.value.decision.actuator_authorized


def test_vent_profile_settings_actual_validation_and_ambiguity(monkeypatch):
    from services.vent_controller import _rule3_settings
    from preprocessing import feature_compatibility as c
    defaults,error=_rule3_settings({});assert error is None and set(defaults)==set(_VENT_PROFILE_SETTINGS)
    for name in _VENT_PROFILE_SETTINGS:
        for bad in (True,-1,float('inf'),'1'):
            settings,error=_rule3_settings({'settings':{'rule3':{name:bad}}})
            assert settings is None and error
    profile={'settings':{'rule3':{'min_cooling_delta_c':1}}}
    path='profile_data.settings.rule3.min_cooling_delta_c';parts=('settings','rule3','min_cooling_delta_c')
    with pytest.raises(ValueError,match='ambiguous structured'):
        c._consumer_feature('ventilation','profile_data["settings"].rule3.min_cooling_delta_c',profile=profile,segments=parts)
    assert c._consumer_feature('ventilation','profile_data.settings.rule3.other',profile=profile,segments=('settings','rule3','other'))=='ventilation.unmapped_input'
    matrix=copy.deepcopy(c._feature_matrix());entry=next(e for e in matrix['dynamic_profile_grammar'] if e['boundary']=='ventilation' and e['segments']==list(parts))
    matrix['dynamic_profile_grammar'].append({**entry,'feature':'s3.vent_profile_rule3'})
    monkeypatch.setattr(c,'_feature_matrix',lambda:matrix)
    with pytest.raises(ValueError,match='ambiguous compatibility'):
        c._consumer_feature('ventilation',path,profile=profile,segments=parts)


def check_vent_lifecycle_historical_bidirectional_oracle(matrix):
    """Exhaust historical lifecycle rows, not an assertion of all semantics.

    Each subgroup independently transcribes expected paths and exercises actual
    boundaries; here every historical row must be covered in both directions.
    """
    from preprocessing.feature_compatibility import _consumer_feature
    from services.vent_simulation import VentSimulation
    from collections import Counter
    expected={}
    for path,fields in vent_lifecycle_climate_expected().items():expected[path]=fields[0]
    for path,fields in vent_initialization_expected().items():expected[path]=fields[0]
    for path in (*vent_lifecycle_identity_expected(),*vent_create_context_expected(),*vent_confirmation_expected(),*vent_action_expected()):
        assert path not in expected
        expected[path]='s3.vent_lifecycle_'+path
    assert len(expected)==68
    rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']=='vent_lifecycle']
    seen=set()
    for path,feature in expected.items():
        hits=[i for i,r in enumerate(rows) if re.fullmatch(r['path_pattern'],path)]
        assert len(hits)==1,(path,hits)
        seen.add(hits[0]);row=rows[hits[0]]
        assert row['feature']==feature and row.get('contract_family') and not row['validation'].startswith('legacy input follows ')
        matches=[a for a in matrix['path_aliases'] if a['consumer']=='vent_lifecycle' and re.fullmatch(a['pattern'],path)]
        assert len(matches)==1 and matches[0]['feature']==feature
        assert _consumer_feature('vent_lifecycle',path)==feature
        root=path.split('.')[0]
        actual=tuple(name for name in _LIFECYCLE_ALL if root in inspect.signature(getattr(VentSimulation,name)).parameters)
        assert row['actual_entry_points']==['services.vent_simulation.VentSimulation.'+name for name in actual]
    assert len(rows)==64 and seen==set(range(len(rows)))
    ledger_patterns=Counter(r['path_pattern'] for r in rows)
    alias_patterns=Counter(a['pattern'] for a in matrix['path_aliases'] if a['consumer']=='vent_lifecycle')
    assert ledger_patterns==alias_patterns
    return True


def test_vent_lifecycle_historical_bidirectional_oracle():
    from preprocessing.feature_compatibility import _feature_matrix
    assert check_vent_lifecycle_historical_bidirectional_oracle(_feature_matrix())


@pytest.mark.parametrize('mutation',['extra_row','missing_row','duplicate_row','extra_alias','missing_alias','duplicate_alias','method','family','binding'])
def test_vent_lifecycle_historical_bidirectional_oracle_rejects_mutation(mutation,monkeypatch):
    from preprocessing import feature_compatibility as c
    matrix=copy.deepcopy(c._feature_matrix())
    row=next(r for r in matrix['s3_contract_coverage'] if r['consumer']=='vent_lifecycle' and r['path_pattern']=='^reason$')
    alias=next(a for a in matrix['path_aliases'] if a['consumer']=='vent_lifecycle' and a['pattern']=='^reason$')
    if mutation=='extra_row':matrix['s3_contract_coverage'].append({**row,'path_pattern':'^invented$'})
    elif mutation=='missing_row':matrix['s3_contract_coverage'].remove(row)
    elif mutation=='duplicate_row':matrix['s3_contract_coverage'].append(copy.deepcopy(row))
    elif mutation=='extra_alias':matrix['path_aliases'].append({**alias,'pattern':'^invented$'})
    elif mutation=='missing_alias':matrix['path_aliases'].remove(alias)
    elif mutation=='duplicate_alias':matrix['path_aliases'].append(copy.deepcopy(alias))
    elif mutation=='method':row['actual_entry_points'].append('wrong')
    elif mutation=='family':del row['contract_family']
    else:alias['feature']='rule3.air_temperature'
    monkeypatch.setattr(c,'_feature_matrix',lambda:matrix)
    with pytest.raises((AssertionError,ValueError)):check_vent_lifecycle_historical_bidirectional_oracle(matrix)


def test_interim_r6_audit_is_fail_closed_on_unestablished_or_failed_inputs():
    import runpy
    from pathlib import Path
    from preprocessing.feature_compatibility import _feature_matrix
    audit=runpy.run_path(str(Path(__file__).resolve().parents[1]/'docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py'))
    matrix=copy.deepcopy(_feature_matrix())
    assert audit['ledger_issues'](matrix)==[]
    assert not audit['completion_status']([],0,audit['UNESTABLISHED'])
    assert not audit['completion_status']([],1,())
    assert not audit['completion_status'](['missing'],0,())
    row=next(r for r in matrix['s3_contract_coverage'] if r['consumer']=='vent_lifecycle')
    row.pop('contract_family')
    assert any('missing explicit family' in issue for issue in audit['ledger_issues'](matrix))
    row['validation']='legacy input follows altered consumer'
    assert any('generic validation' in issue for issue in audit['ledger_issues'](matrix))


@pytest.mark.parametrize('schema',['current','current_legacy_air','legacy_greenhouse','legacy_both'])
def test_vent_profile_target_layout_boundary(schema):
    """Four supported layouts with structured delimiter-bearing identities."""
    from datetime import datetime,timezone
    from services.vent_controller import _validate_crop_stage,_profile_targets_for_daypart,evaluate_vent_decision
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from iot.sensor_math_reference import source_result
    from test_f02_b3_2_feature_compatibility import sample
    crop='crop.with[delimiters]';stage='stage.with[delimiters]';now=datetime(2026,1,1,12,tzinfo=timezone.utc)
    air={stage:{'day':{'t':[20,30],'rh':[40,70]},'night':{'t':[18,25],'rh':[45,75]}}}
    env={'air':air} if schema in ('current_legacy_air','legacy_both') else {'environmental_requirements':{'air':air}}
    crop_def={'environments':{'greenhouse':env}} if schema in ('current','current_legacy_air') else {'greenhouse':env}
    profile={'crops':{crop:crop_def}}
    selected,error=_validate_crop_stage(profile,crop,stage,'greenhouse')
    assert error is None and _profile_targets_for_daypart(selected['stage_air'],now)['t']==[20.0,30.0]
    evidence=source_result(sample());air[stage]['day']['t'][0]=evidence
    with pytest.raises(EvidenceNotEligible) as exc:
        evaluate_vent_decision(crop=crop,stage=stage,local_dt=now,air_t=None,air_rh=None,profile_data=profile)
    assert exc.value.decision.evidence is evidence and exc.value.decision.consumer_feature=='rule2.profile_air_threshold'
    assert not exc.value.decision.actuator_authorized


def test_vent_profile_validator_modern_legacy_precedence_and_fallbacks():
    from datetime import datetime,timezone
    from services.vent_controller import _validate_crop_stage
    from preprocessing.feature_compatibility import _resolve_dynamic_profile

    def targets(low):
        return {'vegetative':{
            'day':{'t':[low,low+10],'rh':[40,70]},
            'night':{'t':[low-2,low+5],'rh':[45,75]},
        }}

    legacy_air=targets(10);modern_air=targets(20);other_air=targets(30)
    legacy_env={'air':legacy_air}
    modern_env={'environmental_requirements':{'air':modern_air},'air':other_air}
    crop_def={'environments':{'greenhouse':modern_env},'greenhouse':legacy_env}
    profile={'crops':{'tomato':crop_def}}
    context={'crop':'tomato','stage':'vegetative','environment':'greenhouse',
             'local_dt':datetime(2026,1,1,12,tzinfo=timezone.utc)}

    selected,error=_validate_crop_stage(profile,'tomato','vegetative','greenhouse')
    assert error is None and selected['env_def'] is modern_env
    assert selected['stage_air'] is modern_air['vegetative']
    modern_parts=('crops','tomato','environments','greenhouse','environmental_requirements','air','vegetative','day','t')
    legacy_environment_parts=('crops','tomato','greenhouse','air','vegetative','day','t')
    legacy_air_parts=('crops','tomato','environments','greenhouse','air','vegetative','day','t')
    assert _resolve_dynamic_profile(profile,modern_parts,boundary='ventilation',profile_context=context)['status']=='mapped'
    assert _resolve_dynamic_profile(profile,legacy_environment_parts,boundary='ventilation',profile_context=context)['status']=='not_selected'
    assert _resolve_dynamic_profile(profile,legacy_air_parts,boundary='ventilation',profile_context=context)['status']=='not_selected'

    crop_def['environments']['greenhouse']=None
    selected,error=_validate_crop_stage(profile,'tomato','vegetative','greenhouse')
    assert error is None and selected['env_def'] is legacy_env
    assert _resolve_dynamic_profile(profile,legacy_environment_parts,boundary='ventilation',profile_context=context)['status']=='mapped'

    fallback_env={'environmental_requirements':{'air':None},'air':other_air}
    crop_def['environments']['greenhouse']=fallback_env
    selected,error=_validate_crop_stage(profile,'tomato','vegetative','greenhouse')
    assert error is None and selected['stage_air'] is other_air['vegetative']
    fallback_parts=('crops','tomato','environments','greenhouse','air','vegetative','day','t')
    assert _resolve_dynamic_profile(profile,fallback_parts,boundary='ventilation',profile_context=context)['status']=='mapped'

    invalid_env={'environmental_requirements':{'air':{}},'air':other_air}
    crop_def['environments']['greenhouse']=invalid_env
    selected,error=_validate_crop_stage(profile,'tomato','vegetative','greenhouse')
    assert selected is None and error


def test_vent_profile_context_carrier_applicability_selected_and_unselected():
    from datetime import datetime,timezone
    from services.vent_controller import evaluate_vent_decision
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_s2_r1 import all_wrappers

    now=datetime(2026,1,1,12,tzinfo=timezone.utc)
    carriers=all_wrappers()
    for carrier in ('SourceEvidence','Quantity','MeasurementResult','SimulationEvidence','DailyIntegral'):
        for period in ('day','night'):
            evidence=carriers[carrier]
            profile={'crops':{'tomato':{'greenhouse':{'air':{
                'vegetative':{
                    'day':{'t':[20,30],'rh':[40,70]},
                    'night':{'t':[18,25],'rh':[45,75]},
                }
            }}}}}
            profile['crops']['tomato']['greenhouse']['air']['vegetative'][period]['t'][0]=evidence
            with pytest.raises(EvidenceNotEligible) as exc:
                evaluate_vent_decision(crop='tomato',stage='vegetative',local_dt=now,
                                       air_t=None,air_rh=None,profile_data=profile)
            assert exc.value.decision.evidence is evidence
            assert exc.value.decision.consumer_feature=='rule2.profile_air_threshold'
            expected_reason=('profile_context_unassessed_typed_evidence' if period=='day'
                             else 'profile_context_not_selected')
            assert expected_reason in exc.value.decision.reasons
            assert not exc.value.decision.actuator_authorized


def vent_target_grammar_expected():
    expected={}
    for env in (('environments','greenhouse'),('greenhouse',)):
        for air in (('environmental_requirements','air'),('air',)):
            for period in ('day','night'):
                for metric,quantity,unit in (('t','air_temperature','°C'),('rh','relative_humidity','%RH')):
                    base=('crops','$crop')+env+air+('$vent_stage',period,metric)
                    for indexed in (False,True):
                        parts=base+(('$index',) if indexed else ())
                        expected[parts]=(metric,quantity,unit,indexed)
    return expected


def check_vent_target_grammar_oracle(matrix):
    expected=vent_target_grammar_expected()
    entries=[x for x in matrix['dynamic_profile_grammar'] if x['boundary']=='ventilation' and x['segments'][0]=='crops' and not x['feature'].startswith('s3.vent_profile_container_')]
    assert len(expected)==len(entries)==32
    assert {tuple(e['segments']) for e in entries}==set(expected)
    for entry in entries:
        metric,quantity,unit,indexed=expected[tuple(entry['segments'])]
        assert (entry['feature'],entry['category'],entry['quantity'],entry['unit'],entry['contract_family'],entry['representation'])==(
            'rule2.profile_air_threshold','scientific_configuration',quantity,unit,'vent_profile_air_'+metric+('_bound' if indexed else '_pair'),'list element' if indexed else 'two-element list')
        assert entry['validation']=='controller requires finite ordered pair; humidity bounds additionally 0..100'
        assert entry['missing_behavior']=='missing, malformed or incompatible target blocks movement eligibility'
        assert entry['source_method_profile_time_quality_scope']=='unverified internal crop profile target; no physical observation'
        assert entry['authority_restriction']=='configuration only; no physical actuation or verified crop threshold'
        assert entry['applicability'] and entry['test'] and entry['execution']=='typed evidence unavailable'
    return True


def test_vent_target_grammar_oracle():
    from preprocessing.feature_compatibility import _feature_matrix
    assert check_vent_target_grammar_oracle(_feature_matrix())


@pytest.mark.parametrize('mutation',['row','duplicate','extra','family','category','quantity','unit','representation','validation','missing_behavior','authority_restriction','source_method_profile_time_quality_scope','binding'])
def test_vent_target_grammar_oracle_rejects_mutation(mutation):
    from preprocessing.feature_compatibility import _feature_matrix
    matrix=copy.deepcopy(_feature_matrix());entries=matrix['dynamic_profile_grammar']
    row=next(x for x in entries if x['boundary']=='ventilation' and x['segments'][0]=='crops')
    if mutation=='row':entries.remove(row)
    elif mutation=='duplicate':entries.append(copy.deepcopy(row))
    elif mutation=='extra':entries.append({**row,'segments':row['segments']+['future']})
    else:row[{'family':'contract_family','binding':'feature'}.get(mutation,mutation)]='wrong'
    with pytest.raises(AssertionError):check_vent_target_grammar_oracle(matrix)


@pytest.mark.parametrize('env,air,period,metric,indexed',[(env,air,period,metric,indexed) for env in ('current','legacy') for air in ('current','legacy') for period in ('day','night') for metric in ('t','rh') for indexed in (False,True)])
@pytest.mark.parametrize('stage',['stage.with[delimiters]','',17,False,None,('stage',17)])
def test_vent_target_grammar_real_boundary(env,air,period,metric,indexed,stage):
    import json
    from datetime import datetime,timezone
    from services.vent_controller import _validate_crop_stage,_profile_targets_for_daypart,evaluate_vent_decision
    from preprocessing.feature_compatibility import EvidenceNotEligible,_consumer_feature,_resolve_dynamic_profile
    from iot.sensor_math_reference import source_result
    from test_f02_b3_2_feature_compatibility import sample
    crop='crop.with[delimiters]';crop_input=' '+crop.upper()+' '
    now=datetime(2026,1,1,12 if period=='day' else 0,tzinfo=timezone.utc)
    targets={stage:{'day':{'t':[20,30],'rh':[40,70]},'night':{'t':[18,25],'rh':[45,75]}}}
    env_dict={'environmental_requirements':{'air':targets}} if air=='current' else {'air':targets}
    crop_dict={'environments':{'greenhouse':env_dict}} if env=='current' else {'greenhouse':env_dict}
    profile={'crops':{crop:crop_dict}}
    eligibility,error=_validate_crop_stage(profile,crop_input,stage,'greenhouse')
    assert error is None and _profile_targets_for_daypart(eligibility['stage_air'],now)['daypart']==period
    context={'crop':crop_input,'stage':stage,'environment':'greenhouse','local_dt':now}
    parts=('crops',crop)+(('environments','greenhouse') if env=='current' else ('greenhouse',))+(('environmental_requirements','air') if air=='current' else ('air',))+(stage,period,metric)+((1,) if indexed else ())
    path='profile_data.crops['+json.dumps(crop)+']'+('.environments.greenhouse' if env=='current' else '.greenhouse')+('.environmental_requirements.air' if air=='current' else '.air')+'['+json.dumps(stage)+'].'+period+'.'+metric+('[1]' if indexed else '')
    assert _resolve_dynamic_profile(profile,parts,boundary='ventilation',profile_context=context)=={'status':'mapped','feature':'rule2.profile_air_threshold'}
    other='night' if period=='day' else 'day'
    list_parts=parts[:-1] if indexed else parts
    other_parts=list_parts[:-2]+(other,metric)+((1,) if indexed else ())
    assert _resolve_dynamic_profile(profile,other_parts,boundary='ventilation',profile_context=context)['status']=='not_selected'
    for index in (0,1):
        assert _resolve_dynamic_profile(profile,list_parts+(index,),boundary='ventilation',profile_context=context)['status']=='mapped'
    assert _resolve_dynamic_profile(profile,list_parts+(2,),boundary='ventilation',profile_context=context)['status']=='missing_context'
    for index in (-1,True,'0'):
        assert _resolve_dynamic_profile(profile,list_parts+(index,),boundary='ventilation',profile_context=context)['status']=='unmapped'
    for hour,expected in ((5,'night'),(6,'day'),(17,'day'),(18,'night')):
        boundary_dt=datetime(2026,1,1,hour,tzinfo=timezone.utc)
        assert _profile_targets_for_daypart(eligibility['stage_air'],boundary_dt)['daypart']==expected
    evidence=source_result(sample())
    if indexed:targets[stage][period][metric][1]=evidence
    else:targets[stage][period][metric]=evidence
    assert _consumer_feature('ventilation',path,profile=profile,segments=parts)=='rule2.profile_air_threshold'
    with pytest.raises(EvidenceNotEligible) as exc:evaluate_vent_decision(crop=crop_input,stage=stage,local_dt=now,air_t=None,air_rh=None,profile_data=profile)
    assert exc.value.path==path and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature=='rule2.profile_air_threshold' and not exc.value.decision.actuator_authorized


def test_vent_target_grammar_invalid_context_and_competing_mapping(monkeypatch):
    from preprocessing import feature_compatibility as c
    from services.vent_controller import _profile_targets_for_daypart
    from datetime import datetime,timezone
    profile={'crops':{'x.y':{'greenhouse':{'air':{'s':{'day':{'t':[20,30],'rh':[40,70]}}}}}}}
    parts=('crops','x.y','greenhouse','air','s','day','t',0)
    path='profile_data.crops["x.y"].greenhouse.air.s.day.t[0]'
    assert c._consumer_feature('ventilation',path,profile=profile,segments=parts)=='rule2.profile_air_threshold'
    missing=('crops','absent','greenhouse','air','s','day','t',0)
    assert c._consumer_feature('ventilation','profile_data.crops.absent.greenhouse.air.s.day.t[0]',profile=profile,segments=missing)=='ventilation.unmapped_input'
    with pytest.raises(ValueError,match='ambiguous structured'):
        c._consumer_feature('ventilation','profile_data.crops.x.y.greenhouse.air.s.day.t[0]',profile=profile,segments=parts)
    at=datetime(2026,1,1,12,tzinfo=timezone.utc)
    assert _profile_targets_for_daypart({'day':{'t':[30,20],'rh':[40,70]}},at) is None
    assert _profile_targets_for_daypart({'day':{'t':[20,30],'rh':[-1,70]}},at) is None
    matrix=copy.deepcopy(c._feature_matrix());entry=next(e for e in matrix['dynamic_profile_grammar'] if e['boundary']=='ventilation' and e['segments']==['crops','$crop','greenhouse','air','$vent_stage','day','t','$index'])
    matrix['dynamic_profile_grammar'].append({**entry,'feature':'s3.vent_profile_rule3'})
    monkeypatch.setattr(c,'_feature_matrix',lambda:matrix)
    with pytest.raises(ValueError,match='ambiguous compatibility'):
        c._consumer_feature('ventilation',path,profile=profile,segments=parts)


def check_vent_historical_bidirectional_oracle(matrix):
    """All historical controller rows, excluding the separate dynamic grammar."""
    from collections import Counter
    from preprocessing.feature_compatibility import _consumer_feature
    from services.vent_controller import evaluate_vent_decision
    expected={}
    for source in (vent_climate_expected,vent_policy_expected,vent_weather_expected,
                   vent_projection_expected,vent_rule3_expected,vent_context_expected,vent_optional_light_expected):
        for path,fields in source().items():
            assert path not in expected
            expected[path]=fields[0]
    assert len(expected)==163
    rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']=='ventilation'];seen=set()
    parameters=inspect.signature(evaluate_vent_decision).parameters
    for path,feature in expected.items():
        root=re.split(r'[.\[]',path,1)[0]
        assert root in parameters
        hits=[i for i,r in enumerate(rows) if re.fullmatch(r['path_pattern'],path)]
        assert len(hits)==1,(path,hits)
        seen.add(hits[0]);row=rows[hits[0]]
        assert row['feature']==feature and row.get('contract_family') and not row['validation'].startswith('legacy input follows ')
        assert row['entry_point']=='services.vent_controller.evaluate_vent_decision'
        aliases=[a for a in matrix['path_aliases'] if a['consumer']=='ventilation' and re.fullmatch(a['pattern'],path)]
        assert len(aliases)==1 and aliases[0]['feature']==feature
        assert _consumer_feature('ventilation',path)==feature
    assert len(rows)==134 and seen==set(range(len(rows)))
    assert Counter(r['path_pattern'] for r in rows)==Counter(a['pattern'] for a in matrix['path_aliases'] if a['consumer']=='ventilation')
    return True


def test_vent_historical_bidirectional_oracle():
    from preprocessing.feature_compatibility import _feature_matrix
    assert check_vent_historical_bidirectional_oracle(_feature_matrix())


@pytest.mark.parametrize('mutation',['extra_row','missing_row','duplicate_row','extra_alias','missing_alias','duplicate_alias','entry','family','binding'])
def test_vent_historical_bidirectional_oracle_rejects_mutation(mutation,monkeypatch):
    from preprocessing import feature_compatibility as c
    matrix=copy.deepcopy(c._feature_matrix())
    row=next(r for r in matrix['s3_contract_coverage'] if r['consumer']=='ventilation' and r['path_pattern']=='^crop$')
    alias=next(a for a in matrix['path_aliases'] if a['consumer']=='ventilation' and a['pattern']=='^crop$')
    if mutation=='extra_row':matrix['s3_contract_coverage'].append({**row,'path_pattern':'^invented$'})
    elif mutation=='missing_row':matrix['s3_contract_coverage'].remove(row)
    elif mutation=='duplicate_row':matrix['s3_contract_coverage'].append(copy.deepcopy(row))
    elif mutation=='extra_alias':matrix['path_aliases'].append({**alias,'pattern':'^invented$'})
    elif mutation=='missing_alias':matrix['path_aliases'].remove(alias)
    elif mutation=='duplicate_alias':matrix['path_aliases'].append(copy.deepcopy(alias))
    elif mutation=='entry':row['entry_point']='wrong'
    elif mutation=='family':del row['contract_family']
    else:alias['feature']='rule3.air_temperature'
    monkeypatch.setattr(c,'_feature_matrix',lambda:matrix)
    with pytest.raises((AssertionError,ValueError)):check_vent_historical_bidirectional_oracle(matrix)


def vent_profile_containers_expected():
    result={('crops',):'crops',('crops','$crop'):'crop',('crops','$crop','metadata'):'metadata',
            ('crops','$crop','metadata','enabled'):'enabled',('crops','$crop','environments'):'environments'}
    for env in (('environments','greenhouse'),('greenhouse',)):
        root=('crops','$crop')+env
        result[root]='greenhouse';result[root+('environmental_requirements',)]='requirements'
        for air in (('environmental_requirements','air'),('air',)):
            root_air=root+air;result[root_air]='air';result[root_air+('$vent_stage',)]='stage'
            for period in ('day','night'):result[root_air+('$vent_stage',period)]='daypart'
    return result


def check_vent_profile_containers_oracle(matrix):
    expected=vent_profile_containers_expected()
    entries=[x for x in matrix['dynamic_profile_grammar'] if x['boundary']=='ventilation' and x['feature'].startswith('s3.vent_profile_container_')]
    assert len(entries)==len(expected)==25
    assert {tuple(x['segments']) for x in entries}==set(expected)
    for entry in entries:
        field=expected[tuple(entry['segments'])]
        assert entry['feature']=='s3.vent_profile_container_'+field and entry['execution']=='typed evidence unavailable'
        c=matrix['contracts'][entry['feature']]
        assert (c['category'],c['quantity'],c['unit'],c['contract_family'],c['compatibility_role'])==('scientific_configuration',None,None,'vent_profile_container_'+field,'non_measurement')
        assert c['representation']==('optional flag' if field=='enabled' else 'mapping')
        assert c['source_method_profile_time_quality_scope']=='unverified internal crop profile structure'
        assert c['authority_restriction']=='configuration context only; never a physical observation or movement authorization'
        assert all(c.get(k) for k in ('applicability','validation','missing_behavior','test'))
    c=matrix['contracts']['s3.vent_profile_container_enabled']
    assert c['validation']=='only literal False disables crop in controller eligibility'
    assert c['missing_behavior']=='missing and non-False values do not disable crop; this is not profile approval'
    return True


def test_vent_profile_containers_oracle():
    from preprocessing.feature_compatibility import _feature_matrix
    assert check_vent_profile_containers_oracle(_feature_matrix())


@pytest.mark.parametrize('mutation',['missing','extra','duplicate','family','category','unit','quantity','representation','validation','missing_behavior','authority_restriction','source_method_profile_time_quality_scope','binding'])
def test_vent_profile_containers_oracle_rejects_mutation(mutation):
    from preprocessing.feature_compatibility import _feature_matrix
    matrix=copy.deepcopy(_feature_matrix());entries=matrix['dynamic_profile_grammar']
    entry=next(x for x in entries if x['boundary']=='ventilation' and x['segments']==['crops','$crop','metadata','enabled'])
    c=matrix['contracts'][entry['feature']]
    if mutation=='missing':entries.remove(entry)
    elif mutation=='extra':entries.append({**entry,'segments':['crops','$crop','metadata','future']})
    elif mutation=='duplicate':entries.append(copy.deepcopy(entry))
    elif mutation=='binding':entry['feature']='s3.vent_profile_container_crop'
    else:c[{'family':'contract_family'}.get(mutation,mutation)]='wrong'
    with pytest.raises(AssertionError):check_vent_profile_containers_oracle(matrix)


@pytest.mark.parametrize('template,field',list(vent_profile_containers_expected().items()))
def test_vent_profile_container_actual_boundary(template,field):
    from datetime import datetime,timezone
    from services.vent_controller import evaluate_vent_decision
    from preprocessing.feature_compatibility import EvidenceNotEligible,_consumer_feature,_path_child
    from iot.sensor_math_reference import source_result
    from test_f02_b3_2_feature_compatibility import sample
    crop='crop.with[delimiters]';stage='stage.with[delimiters]';now=datetime(2026,1,1,12,tzinfo=timezone.utc)
    targets={stage:{'day':{'t':[20,30],'rh':[40,70]},'night':{'t':[18,25],'rh':[45,75]}}}
    env={'environmental_requirements':{'air':copy.deepcopy(targets)},'air':copy.deepcopy(targets)}
    profile={'crops':{crop:{'metadata':{'enabled':True},'environments':{'greenhouse':copy.deepcopy(env)},'greenhouse':copy.deepcopy(env)}}}
    parts=tuple(crop if x=='$crop' else stage if x=='$vent_stage' else x for x in template)
    evidence=source_result(sample());cursor=profile
    for part in parts[:-1]:cursor=cursor[part]
    cursor[parts[-1]]=evidence
    path='profile_data'
    for part in parts:path=_path_child(path,part)
    assert _consumer_feature('ventilation',path,profile=profile,segments=parts)=='s3.vent_profile_container_'+field
    with pytest.raises(EvidenceNotEligible) as exc:evaluate_vent_decision(crop=crop,stage=stage,local_dt=now,air_t=None,air_rh=None,profile_data=profile)
    assert exc.value.path==path and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature=='s3.vent_profile_container_'+field and not exc.value.decision.actuator_authorized


@pytest.mark.parametrize('last_period', ['day', 'night'])
def test_vent_shared_profile_carrier_reports_first_detected_context(last_period):
    """Aliases need one correct, non-authoritative rejection, not all paths."""
    from datetime import datetime, timezone
    from services.vent_controller import evaluate_vent_decision
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_s2_r1 import all_wrappers

    evidence = all_wrappers()['MeasurementResult']
    shared = [evidence, 30]
    periods = {}
    for period in ('night', 'day') if last_period == 'day' else ('day', 'night'):
        periods[period] = {'t': shared, 'rh': [40, 70]}
    profile = {'crops': {'tomato': {'greenhouse': {'air': {'vegetative': periods}}}}}
    # The same list is also reachable from an ordinary input. Profile context
    # is encountered first by the actual guard's worklist; both selected and
    # unselected profile occurrences are exercised by the insertion order.
    with pytest.raises(EvidenceNotEligible) as exc:
        evaluate_vent_decision(crop='tomato', stage='vegetative',
                               local_dt=datetime(2026, 1, 1, 12, tzinfo=timezone.utc),
                               air_t=None, air_rh=None, forecast={'shared': shared},
                               profile_data=profile)
    assert exc.value.path == f'profile_data.crops.tomato.greenhouse.air.vegetative.{last_period}.t[0]'
    assert exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature == 'rule2.profile_air_threshold'
    reason = ('profile_context_unassessed_typed_evidence' if last_period == 'day'
              else 'profile_context_not_selected')
    assert reason in exc.value.decision.reasons
    assert not exc.value.decision.actuator_authorized


def test_workflow_irrigation_object_root_is_non_measurement_at_actual_boundary(monkeypatch):
    from api import unified_workflow as workflow
    from iot.sensor_math_reference import Quantity
    from preprocessing.feature_compatibility import EvidenceNotEligible, _consumer_feature
    marker=Quantity('soil_ph',6,'pH','decoded','synthetic')
    request=workflow.WorkflowRequest(environment='open_field',scenario='monitor_existing_crop',crop='tomato')
    request.irrigation=marker
    monkeypatch.setattr(workflow,'_resolve_effective_scope',lambda *_: (_ for _ in ()).throw(AssertionError('guard must precede scope')))
    with pytest.raises(EvidenceNotEligible) as caught: workflow._independent_rule4(request)
    assert caught.value.path=='args[0]' and caught.value.decision.evidence is marker
    assert caught.value.decision.consumer_feature=='s3.irrigation_block'
    assert caught.value.decision.dimensional_status=='non_measurement'
    assert not caught.value.decision.physical_model_eligible and not caught.value.decision.actuator_authorized
    assert _consumer_feature('irrigation','args[0].unknown')=='irrigation.unmapped_input'
