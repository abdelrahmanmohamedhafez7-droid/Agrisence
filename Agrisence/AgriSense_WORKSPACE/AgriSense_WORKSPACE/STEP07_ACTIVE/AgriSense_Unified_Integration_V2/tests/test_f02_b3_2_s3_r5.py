"""S3-R5: managed profile and scope failures joined to accounting boundaries."""
from dataclasses import replace
from datetime import timedelta

import pytest
from test_f02_b3_1_r2a_authority import synthetic_registry_clock


@pytest.mark.parametrize('failure', ['policy_pin', 'source_binding', 'farm_scope'])
def test_rejected_managed_binding_never_becomes_irrigation_or_accounting(tmp_path, monkeypatch, failure):
    from iot import sensor_math_reference as math
    from iot.f02_managed_database import ManagedSimulation
    from iot.f02_measurement_context import SimulationMeasurementContext
    from iot.sensor_profile_catalog import CurrentSourceBinding
    from test_f02_b3_1_r2c_priority_b import provision_counter, auth, sessions, counter_context, counter_config, PRINCIPAL, T
    from test_f02_b3_2_s3_r2 import dump
    from test_confirmed_dose_trusted_adapter import _client, _payload, ADAPTER, _event_count
    from preprocessing.feature_compatibility import EvidenceNotEligible, assess_candidate
    from api.unified_workflow import WorkflowRequest, _independent_rule4
    from services.pump_simulation import PumpSimulation, PumpSimulationError

    client, store = _client(monkeypatch, tmp_path)
    # Existing trusted, independent accounting is established before the probe.
    payload = _payload(event_id='trusted-existing', farm='farm', plot='plot')
    first = client.post('/api/v1/irrigation/confirmed-dose', json=payload, headers=ADAPTER)
    assert first.status_code == 200 and first.json()['state']['daily_used_ml'] == 120
    before = dump(store)
    assert _event_count(store) == 1
    sim = PumpSimulation(store)
    (tmp_path/'managed').mkdir(); root = provision_counter(tmp_path/'managed')
    authority=auth(); clock=[T]
    with ManagedSimulation(root,environment='sim',require_b23=True) as lease:
        managed_before = tuple(lease._conn.iterdump())
        s=sessions(lease)
        with counter_context(authority,s,clock) as valid:
            previous=valid.capture({'counter':(98,'good')})['counter']
            clock[0]+=timedelta(seconds=60)
            current=valid.capture({'counter':(2,'good')})['counter']
            delta=valid.counter_delta(previous,current)
            actual=valid.evidence(valid.counter_flow(delta,quantity='volume'))
            assert actual.calculation.value==20 and actual.calculation.unit=='mL'
            assert actual.sources[0].authority.channel=='synthetic-counter'
            assert not actual.scientifically_supported_physical_measurement

            source=authority.historical_profile('r2c-synthetic-counter','1')
            binding=CurrentSourceBinding('counter',PRINCIPAL,'counter-session','n',5,'synthetic-counter',source.id,source.version,source.digest)
            policies=[]
            for alias,pid in (('counter_delta','r2bc-same_boot_counter_delta'),('volume','r2bc-pulse_volume'),('flow','r2bc-pulse_flow')):
                p=authority.historical_profile(pid,'1');policies.append((alias,p.id,p.version,p.digest))
            if failure=='policy_pin':
                old=policies[1];policies[1]=(*old[:3], '0'*64)
            elif failure=='source_binding': binding=replace(binding,channel='incorrect-counter')
            scope='other-farm' if failure=='farm_scope' else 'farm'
            with pytest.raises(math.MeasurementRejected,match='pinned policy|counter scope or source pin'):
                SimulationMeasurementContext(authority,s,tenant='t',farm=scope,plot='plot',bindings=(binding,),policies=tuple(policies),counter_config=counter_config(),clock=lambda:clock[0])
            # No result exists for a context that failed to construct: missing
            # evidence is passed as missing, not replaced by a fabricated value.
            req=WorkflowRequest(environment='open_field',scenario='monitor_existing_crop',crop='tomato',farm='other-farm',plot='plot',irrigation={'simulation':True,'simulation_confirmed':True})
            out=_independent_rule4(req)
            assert not out['evaluated'] and out['status']=='insufficient_data' and not out['pump_command_sent']
            assert 'moisture' in out['missing'] and 'dose' in out['missing']
            with pytest.raises(PumpSimulationError):
                sim.create_operation(event_id='missing-evidence',farm='other-farm',plot='plot',crop='tomato',stage='vegetative',environment='open_field',irrigation={},simulation=True,simulation_confirmed=True)
            # The previously produced reference is still the very same object,
            # but its original scope is not transferred to a different farm.
            decision=assess_candidate('rule4.actual_flow_ml',actual,farm='other-farm',plot='plot',now=clock[0])
            assert decision.evidence is actual and decision.scope_status=='mismatch'
            assert 'scope_mismatch' in decision.reasons and decision.outcome=='unavailable'
            req.irrigation={'actual_flow_ml':actual}
            with pytest.raises(EvidenceNotEligible) as err:_independent_rule4(req)
            assert err.value.path=='args[0].actual_flow_ml' and err.value.decision.evidence is actual
            assert not err.value.decision.actuator_authorized
            with pytest.raises(EvidenceNotEligible) as err:
                sim.create_operation(event_id='typed',farm='other-farm',plot='plot',crop='tomato',stage='vegetative',environment='open_field',irrigation={'actual_flow_ml':actual},simulation=True,simulation_confirmed=True)
            assert err.value.path=='irrigation.actual_flow_ml' and err.value.decision.evidence is actual
            assert dump(store)==before and sim.list_operations()==[] and _event_count(store)==1
        assert tuple(lease._conn.iterdump())==managed_before
    replay=client.post('/api/v1/irrigation/confirmed-dose',json=payload,headers=ADAPTER)
    assert replay.status_code==200 and replay.json()['state']['duplicate'] is True
    assert replay.json()['state']['daily_used_ml']==120 and dump(store)==before


# Independent transcription of the *service signature and implementation*,
# intentionally not imported from the generator or its family definitions.
POLICY_ORACLE = {
    'event_id': ('device_declaration', None, 'pump_policy_event_identity', 'nonblank string, stripped before audit', 'missing argument fails binding; blank or non-string rejects before reconciliation'),
    'farm': ('scope_metadata', None, 'pump_policy_resource_scope', 'provided value must be a nonblank string, stripped and lowercased before resource lookup', 'missing or None selects absent component; blank or non-string rejects before reconciliation; no physical scope is authenticated'),
    'plot': ('scope_metadata', None, 'pump_policy_resource_scope', 'provided value must be a nonblank string, stripped and lowercased before resource lookup', 'missing or None selects absent component; blank or non-string rejects before reconciliation; no physical scope is authenticated'),
    'max_daily_ml': ('safety_configuration','mL','pump_policy_positive_operational_limit','finite numeric value strictly greater than zero','missing argument fails binding; invalid value rejects before reconciliation'),
    'max_cycle_ml': ('safety_configuration','mL','pump_policy_positive_operational_limit','finite numeric value strictly greater than zero','missing argument fails binding; invalid value rejects before reconciliation'),
    'max_run_s': ('safety_configuration','s','pump_policy_positive_operational_limit','finite numeric value strictly greater than zero','missing argument fails binding; invalid value rejects before reconciliation'),
    'nominal_flow_ml_per_min': ('safety_configuration','mL/min','pump_policy_positive_operational_limit','finite numeric value strictly greater than zero','missing argument fails binding; invalid value rejects before reconciliation'),
    'tolerance_pct': ('safety_configuration','%','pump_policy_tolerance','finite numeric value in inclusive range 0 to 100','None selects existing default; invalid value rejects before reconciliation'),
    'reason': ('advisory_context',None,'pump_policy_change_reason','nonempty stripped reason is recorded in audit','missing or empty reason rejects before reconciliation'),
    'now': ('timestamp',None,'pump_policy_change_time','supplied timestamp must parse and include timezone','None uses server UTC clock; invalid or naive timestamp rejects before reconciliation'),
}


def check_policy_contract_oracle(matrix):
    import inspect, re
    from services.pump_simulation import PumpSimulation
    signature=inspect.signature(PumpSimulation.set_policy)
    assert set(signature.parameters)-{'self'} == set(POLICY_ORACLE)
    rows=[row for row in matrix['s3_contract_coverage'] if row['consumer']=='pump_policy']
    assert len(rows)==len(POLICY_ORACLE)
    for name,(category,unit,family,validation,missing) in POLICY_ORACLE.items():
        matched=[r for r in rows if re.fullmatch(r['path_pattern'], name)]
        assert len(matched)==1, name
        row=matched[0];feature='s3.pump_policy_'+name
        assert (row['feature'],row['category'],row['unit'],row.get('contract_family'),row['validation'],row['missing_behavior']) == (feature,category,unit,family,validation,missing)
        matches=[a for a in matrix['path_aliases'] if a['consumer']=='pump_policy' and re.fullmatch(a['pattern'],name)]
        assert len(matches)==1 and matches[0]['feature']==feature
    return True


def test_pump_policy_contract_oracle():
    from preprocessing.feature_compatibility import _consumer_feature, _feature_matrix
    assert check_policy_contract_oracle(_feature_matrix())
    assert _consumer_feature('pump_policy','other_scope')=='pump_policy.unmapped_input'


@pytest.mark.parametrize('mutation',['row_removed','family','category','unit','validation','missing','binding','alias_removed','competing_alias'])
def test_policy_oracle_detects_contract_mutations(mutation):
    import copy
    from preprocessing.feature_compatibility import _feature_matrix
    m=copy.deepcopy(_feature_matrix())
    row=next(r for r in m['s3_contract_coverage'] if r['consumer']=='pump_policy' and r['path_pattern']=='^max_daily_ml$')
    if mutation=='row_removed':m['s3_contract_coverage'].remove(row)
    elif mutation in ('family','category','unit','validation','missing','binding'):
        field={'family':'contract_family','category':'category','unit':'unit','validation':'validation','missing':'missing_behavior','binding':'feature'}[mutation]
        row[field]='incorrect'
    else:
        alias=next(a for a in m['path_aliases'] if a['consumer']=='pump_policy' and a['pattern']=='^max_daily_ml$')
        if mutation=='alias_removed':m['path_aliases'].remove(alias)
        else:m['path_aliases'].append({**alias,'feature':'s3.pump_policy_max_cycle_ml'})
    with pytest.raises(AssertionError):check_policy_contract_oracle(m)


@pytest.mark.parametrize('field,value',[(x,v) for x in ('max_daily_ml','max_cycle_ml','max_run_s','nominal_flow_ml_per_min') for v in (0,-1,float('inf'),True)]+[('tolerance_pct',-1),('tolerance_pct',101),('event_id',' '),('reason',' '),('now','2026-01-01T00:00:00')])
def test_policy_invalid_actual_boundary_precedes_reconciliation(tmp_path,field,value,monkeypatch):
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation, PumpSimulationError
    from test_f02_b3_2_s3_r2 import dump
    store=GreenhouseStore(tmp_path/'store.sqlite');sim=PumpSimulation(store);before=dump(store)
    def forbidden(*args,**kwargs):raise AssertionError('invalid policy must not reach reconciliation')
    monkeypatch.setattr(sim,'_reconcile_resource',forbidden)
    args=dict(event_id='test',farm='f',plot='p',max_daily_ml=400,max_cycle_ml=300,max_run_s=300,nominal_flow_ml_per_min=105,reason='test')
    args[field]=value
    with pytest.raises(PumpSimulationError):sim.set_policy(**args)
    assert dump(store)==before


def test_policy_scope_and_time_are_actual_service_semantics():
    from datetime import datetime, timezone
    from services.pump_simulation import _norm_scope, PumpSimulation, PumpSimulationError
    assert _norm_scope(' F ', ' Plot ')==('f','plot')
    assert _norm_scope(None,' ')==(None,None)
    assert _norm_scope(7,None)==(None,None)
    assert PumpSimulation._now(None,'2026-01-01T00:00:00Z')==datetime(2026,1,1,tzinfo=timezone.utc)
    with pytest.raises(PumpSimulationError):PumpSimulation._now(None,'2026-01-01T00:00:00')


def check_water_source_contract_oracle(matrix):
    """Direct resolver supported branch vocabulary, transcribed from code."""
    import inspect, re
    from services.water_source import resolve_water_source
    assert tuple(inspect.signature(resolve_water_source).parameters)==('spec','now','tank_max_age_s','low_tank_pct')
    roots=['water_source','water_source.type','water_source.tank','water_source.tank.level_pct','water_source.tank.float_switch','water_source.network','water_source.alternative']
    groups={'tank.level_pct':('value','unit','timestamp','quality','source'),
            'tank.float_switch':('state','polarity','timestamp','quality','source'),
            'network':('availability','timestamp','quality','source'),
            'alternative':('name','availability','timestamp','quality','source')}
    expected={p:('advisory_context',None,'water_source_container') for p in roots}
    for group,fields in groups.items():
        for field in fields:
            category=('measurement' if group=='tank.level_pct' and field=='value' else 'timestamp' if field=='timestamp' else 'reading_metadata' if field in ('unit','quality','source') else 'device_declaration')
            expected['water_source.'+group+'.'+field]=(category,'%' if category=='measurement' else None,'water_source_'+group.replace('.','_')+'_'+field)
    expected.update({'now':('timestamp',None,'water_source_reference_time'),
                     'tank_max_age_s':('safety_configuration','s','water_source_freshness_limit'),
                     'low_tank_pct':('safety_configuration','%','water_source_low_threshold')})
    # Independently record the resolver's field semantics. Integration tests
    # exercise these against real resolver branches, not just these labels.
    semantic={
        'value':('finite numeric 0..100, strictly above the effective low-tank threshold','missing/invalid/low level -> unknown or unavailable; no percentage inferred'),
        'unit':("explicit '%' string",'missing or other unit -> unknown, never converted'),
        'timestamp':('timezone-aware ISO timestamp or datetime, within configured age and future slack','missing/invalid/future -> unknown; stale -> stale'),
        'quality':("explicit 'ok' or 'healthy'",'missing or unsuitable quality -> faulted'),
        'source':('retained as declared provenance, not authenticated','missing source does not itself block the existing resolver'),
        'state':("'open' or 'closed'",'missing/invalid -> unknown'),
        'polarity':("'closed_when_sufficient' or 'closed_when_low'",'missing/invalid -> unknown; never inferred'),
        'availability':('explicit source-specific availability state','unavailable/unknown/faulted or invalid -> no positive availability'),
        'name':('nonempty identity in SUPPORTED_ALTERNATIVE_NAMES','missing/unsupported -> unknown'),
    }
    rows=[x for x in matrix['s3_contract_coverage'] if x['consumer']=='water_source']
    assert len(rows)==len(expected)==29
    for path,(category,unit,family) in expected.items():
        hits=[r for r in rows if re.fullmatch(r['path_pattern'],path)]
        assert len(hits)==1, path
        row=hits[0]
        assert (row['category'],row['unit'],row.get('contract_family'))==(category,unit,family),path
        feature=('rule4.water_level' if category=='measurement' else 's3.water_arg_'+path if path in ('now','tank_max_age_s','low_tank_pct') else 's3.water_'+(path if path in roots else path[len('water_source.'):]).replace('.','_'))
        assert row['feature']==feature
        aliases=[a for a in matrix['path_aliases'] if a['consumer']=='water_source' and re.fullmatch(a['pattern'],path)]
        assert len(aliases)==1 and aliases[0]['feature']==feature
        assert row['validation'] and row['missing_behavior']
        assert not row['validation'].startswith('legacy input follows ') and not row['missing_behavior'].startswith('existing ')
        if path not in roots and path.startswith('water_source.'):
            validation,missing=semantic[path.rsplit('.',1)[-1]]
            assert (row['validation'],row['missing_behavior'])==(validation+'; typed B3.1 evidence rejected without extraction',missing)
    return True


def test_water_source_contract_oracle():
    from preprocessing.feature_compatibility import _consumer_feature, _feature_matrix
    assert check_water_source_contract_oracle(_feature_matrix())
    assert _consumer_feature('water_source','water_source.tank.unsupported')=='water_source.unmapped_input'


@pytest.mark.parametrize('mutation',['row','category','family','unit','binding','validation','missing','alias','ambiguous'])
def test_water_source_oracle_detects_mutations(mutation):
    import copy
    from preprocessing.feature_compatibility import _feature_matrix
    m=copy.deepcopy(_feature_matrix())
    r=next(r for r in m['s3_contract_coverage'] if r['consumer']=='water_source' and r['path_pattern']==r'^water_source\.tank\.level_pct\.value$')
    if mutation=='row':m['s3_contract_coverage'].remove(r)
    elif mutation in ('category','family','unit','binding','validation','missing'):
        r[{'category':'category','family':'contract_family','unit':'unit','binding':'feature','validation':'validation','missing':'missing_behavior'}[mutation]]='wrong'
    else:
        a=next(a for a in m['path_aliases'] if a['consumer']=='water_source' and a['pattern']==r['path_pattern'])
        if mutation=='alias':m['path_aliases'].remove(a)
        else:m['path_aliases'].append({**a,'feature':'s3.water_water_source'})
    with pytest.raises(AssertionError):check_water_source_contract_oracle(m)


def test_water_source_parameter_actual_freshness_and_threshold_contract():
    from datetime import datetime, timezone, timedelta
    from services.water_source import resolve_water_source
    now=datetime(2026,1,1,12,tzinfo=timezone.utc)
    level={'type':'tank','tank':{'level_pct':{'value':5,'unit':'%','quality':'ok','timestamp':(now-timedelta(seconds=100)).isoformat()}}}
    assert resolve_water_source(level,now=now)['status']=='unavailable' # default 5%
    assert resolve_water_source(level,now=now,low_tank_pct=None)['ok'] is True # None -> 0%
    assert resolve_water_source(level,now=now,low_tank_pct=100)['status']=='unknown'
    assert resolve_water_source(level,now=now,tank_max_age_s=99)['status']=='stale'
    assert resolve_water_source(level,now=now,tank_max_age_s=101,low_tank_pct=0)['ok'] is True


def check_simulation_contract_oracle(matrix):
    """Independently enumerate the direct Rule4-simulation finite input roots."""
    import inspect, re
    from services.rule4_simulation import simulation_irrigation_decision
    expected_roots=('crop','stage','medium','moisture','water_level','dose','state','method','now','profile_file','max_age_s','tank_max_age_s','tank_unit','low_tank_pct','actual_flow_ml','flow_tolerance_pct','require_flow_feedback','simulation_profiles','environment','water_source')
    assert tuple(inspect.signature(simulation_irrigation_decision).parameters)==expected_roots
    expected={}
    cat={'crop':'applicability_context','stage':'applicability_context','medium':'applicability_context','method':'applicability_context','now':'timestamp','profile_file':'scientific_configuration','max_age_s':'safety_configuration','tank_max_age_s':'safety_configuration','tank_unit':'safety_configuration','low_tank_pct':'safety_configuration','flow_tolerance_pct':'safety_configuration','require_flow_feedback':'safety_configuration','simulation_profiles':'scientific_configuration','environment':'applicability_context'}
    for root,category in cat.items():expected[root]=('s3.rule4_simulation_'+root,category)
    expected.update({'moisture':('rule4.soil_moisture','measurement'),'water_level':('rule4.water_level','measurement'),'actual_flow_ml':('rule4.actual_flow_ml','measurement'),'dose':('rule4.context_dose','dose_configuration'),'state':('rule4.context_state','irrigation_state'),'water_source':('s3.water_water_source','advisory_context')})
    for root in ('moisture','water_level'):
        for field in ('unit','timestamp','method','quality','source'):
            expected[root+'.'+field]=('rule4.reading_'+field,'timestamp' if field=='timestamp' else 'reading_metadata')
    for field in ('dose_ml','wait_s','max_cycle_ml','max_daily_ml','max_run_s','flow_ml_per_min','min_response_pct'):
        expected['dose.'+field]=('rule4.dose_'+field,'dose_configuration')
    for field in ('daily_used_ml','cycle_used_ml','irrigating','last_dose_time','last_dose_ml','prev_moisture_vwc_pct','cycle_active'):
        expected['state.'+field]=('rule4.state_'+field,'timestamp' if field=='last_dose_time' else 'irrigation_state')
    for suffix in ('type','tank','tank.level_pct','tank.float_switch','network','alternative'):
        expected['water_source.'+suffix]=('s3.water_water_source_'+suffix.replace('.','_'),'advisory_context')
    for group,fields in {'tank.level_pct':('value','unit','timestamp','quality','source'),'tank.float_switch':('state','polarity','timestamp','quality','source'),'network':('availability','timestamp','quality','source'),'alternative':('name','availability','timestamp','quality','source')}.items():
        for field in fields:
            category='measurement' if (group,field)==('tank.level_pct','value') else 'timestamp' if field=='timestamp' else 'reading_metadata' if field in ('unit','quality','source') else 'device_declaration'
            feature='rule4.water_level' if category=='measurement' else 's3.water_'+group.replace('.','_')+'_'+field
            expected['water_source.'+group+'.'+field]=(feature,category)
    rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']=='rule4_simulation']
    assert len(rows)==len(expected)==69
    for path,(feature,category) in expected.items():
        matched=[r for r in rows if re.fullmatch(r['path_pattern'],path)]
        assert len(matched)==1,path
        row=matched[0];assert (row['feature'],row['category'])==(feature,category),path
        if path in ('moisture','water_level'): family='simulation_'+path+'_reading'
        elif path.startswith(('moisture.','water_level.')): family='simulation_reading_metadata_'+path.rsplit('.',1)[-1]
        elif path=='dose': family='simulation_dose_object'
        elif path.startswith('dose.'): family='simulation_dose_'+path[5:]
        elif path=='state': family='simulation_state_object'
        elif path.startswith('state.'): family='simulation_state_'+path[6:]
        elif path=='water_source' or path in ('water_source.type','water_source.tank','water_source.tank.level_pct','water_source.tank.float_switch','water_source.network','water_source.alternative'): family='water_source_container'
        elif path.startswith('water_source.'): family='water_source_'+path[len('water_source.'):].replace('.','_')
        else:
            names={'crop':'crop_selector','stage':'stage_selector','medium':'medium_selector','method':'method_selector','now':'reference_time','profile_file':'crop_profile_file','max_age_s':'moisture_freshness','tank_max_age_s':'tank_freshness','tank_unit':'tank_unit','low_tank_pct':'low_tank_threshold','actual_flow_ml':'delivered_volume_feedback','flow_tolerance_pct':'flow_tolerance','require_flow_feedback':'feedback_requirement','simulation_profiles':'simulation_profiles','environment':'environment_selector'}
            family='simulation_'+names[path]
        assert row.get('contract_family')==family and row['validation'] and row['missing_behavior']
        assert not row['validation'].startswith('legacy input follows ') and not row['missing_behavior'].startswith('existing ')
        if path=='dose.flow_ml_per_min':
            assert row['validation']=='required finite positive configured flow in mL/min'
            assert row['missing_behavior']=='missing or invalid flow rejects the simulation decision'
        aliases=[a for a in matrix['path_aliases'] if a['consumer']=='rule4_simulation' and re.fullmatch(a['pattern'],path)]
        assert len(aliases)==1 and aliases[0]['feature']==feature,path
    for path,quantity,unit in [('moisture','soil_vwc','%VWC'),('water_level','continuous_water_level','%'),('actual_flow_ml','water_volume','mL'),('dose.flow_ml_per_min',None,'mL/min'),('dose.wait_s',None,'s')]:
        row=next(r for r in rows if re.fullmatch(r['path_pattern'],path))
        assert (row['quantity'],row['unit'])==(quantity,unit)
    return True


def test_simulation_contract_oracle():
    from preprocessing.feature_compatibility import _feature_matrix, _consumer_feature
    assert check_simulation_contract_oracle(_feature_matrix())
    assert _consumer_feature('rule4_simulation','dose.unknown_field')=='rule4_simulation.unmapped_input'


@pytest.mark.parametrize('mutation',['row','category','unit','feature','family','validation','missing','alias','ambiguous'])
def test_simulation_oracle_detects_mutations(mutation):
    import copy
    from preprocessing.feature_compatibility import _feature_matrix
    m=copy.deepcopy(_feature_matrix())
    r=next(r for r in m['s3_contract_coverage'] if r['consumer']=='rule4_simulation' and r['path_pattern']==r'^dose\.flow_ml_per_min$')
    if mutation=='row':m['s3_contract_coverage'].remove(r)
    elif mutation in ('category','unit','feature','family','validation','missing'):
        r[{'family':'contract_family','missing':'missing_behavior'}.get(mutation,mutation)]='wrong'
    else:
        a=next(a for a in m['path_aliases'] if a['consumer']=='rule4_simulation' and a['pattern']==r['path_pattern'])
        if mutation=='alias':m['path_aliases'].remove(a)
        else:m['path_aliases'].append({**a,'feature':'rule4.dose_dose_ml'})
    with pytest.raises(AssertionError):check_simulation_contract_oracle(m)


def check_greenhouse_contract_oracle(matrix):
    """Finite greenhouse Rule4 request paths derived from the adapter reads."""
    import re
    root='args[0].';expected={}
    for name,feature in [('soil_moisture','rule4.soil_moisture'),('water_level','rule4.water_level')]:
        for suffix in ('','.value'):expected[root+'readings.'+name+suffix]=(feature,'measurement')
        for field in ('unit','timestamp','method','quality','source'):
            expected[root+'readings.'+name+'.'+field]=('rule4.reading_'+field,'timestamp' if field=='timestamp' else 'reading_metadata')
    for field in ('medium','moisture_method'):expected[root+'context.'+field]=('s3.backend_'+field,'applicability_context')
    expected[root+'config.irrigation']=('s3.backend_irrigation','advisory_context')
    for field in ('tank_unit','low_tank_pct','flow_tolerance_pct','require_flow_feedback'):
        expected[root+'config.irrigation.'+field]=('s3.backend_'+field,'safety_configuration')
    expected[root+'config.irrigation.actual_flow_ml']=('rule4.actual_flow_ml','measurement')
    for base,fields in [('dose',('dose_ml','wait_s','max_cycle_ml','max_daily_ml','max_run_s','flow_ml_per_min','min_response_pct')),('state',('daily_used_ml','cycle_used_ml','irrigating','last_dose_time','last_dose_ml','prev_moisture_vwc_pct'))]:
        category='dose_configuration' if base=='dose' else 'irrigation_state'
        expected[root+'config.irrigation.'+base]=('rule4.context_'+base,category)
        for field in fields:expected[root+'config.irrigation.'+base+'.'+field]=('rule4.'+base+'_'+field,'timestamp' if field=='last_dose_time' else category)
    rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']=='greenhouse_request']
    assert len(expected)==len(rows)==37
    for path,(feature,category) in expected.items():
        hit=[r for r in rows if re.fullmatch(r['path_pattern'],path)]
        assert len(hit)==1,path
        row=hit[0];assert (row['feature'],row['category'])==(feature,category),path
        short=path[len(root):]
        if short.startswith('readings.'):
            bits=short.split('.'); family='greenhouse_reading_'+bits[1]+'_'+(bits[2] if len(bits)==3 else 'reading')
        elif short.startswith('context.'):family='greenhouse_irrigation_context_'+short.split('.')[1]
        elif short=='config.irrigation':family='greenhouse_irrigation_config'
        else:
            tail=short[len('config.irrigation.'):]
            if tail in ('dose','state'):family='greenhouse_'+tail+'_object'
            elif tail.startswith(('dose.','state.')):family='greenhouse_'+tail.replace('.','_')
            else:family='greenhouse_'+{'tank_unit':'tank_unit','low_tank_pct':'low_tank_threshold','flow_tolerance_pct':'flow_tolerance','require_flow_feedback':'feedback_requirement','actual_flow_ml':'delivered_volume_feedback'}[tail]
        assert row.get('contract_family')==family
        assert not row['validation'].startswith('legacy input follows ') and not row['missing_behavior'].startswith('existing ')
        if short=='readings.soil_moisture':
            assert row['validation']=='finite numeric value and nonempty unit via _reading/check_reading; selected rule imposes additional unit/method/age checks'
            assert row['missing_behavior']=='missing reading remains None; invalid supplied reading raises ValueError'
        aliases=[a for a in matrix['path_aliases'] if a['consumer']=='greenhouse_request' and re.fullmatch(a['pattern'],path)]
        assert aliases and set(a['feature'] for a in aliases)=={feature},path
    for path,quantity,unit in [('readings.soil_moisture','soil_vwc','%VWC'),('readings.water_level','continuous_water_level','%'),('config.irrigation.actual_flow_ml','water_volume','mL')]:
        row=next(r for r in rows if re.fullmatch(r['path_pattern'],root+path))
        assert (row['quantity'],row['unit'])==(quantity,unit)
    return True


def test_greenhouse_contract_oracle():
    from preprocessing.feature_compatibility import _feature_matrix, _consumer_feature
    assert check_greenhouse_contract_oracle(_feature_matrix())
    assert _consumer_feature('greenhouse_request','args[0].config.irrigation.unknown')=='greenhouse_request.unmapped_input'


@pytest.mark.parametrize('mutation',['row','category','unit','feature','family','validation','missing','alias','competing'])
def test_greenhouse_oracle_detects_mutations(mutation):
    import copy
    from preprocessing.feature_compatibility import _feature_matrix
    m=copy.deepcopy(_feature_matrix())
    r=next(r for r in m['s3_contract_coverage'] if r['consumer']=='greenhouse_request' and r['path_pattern']==r'^args\[0\]\.readings\.soil_moisture$')
    if mutation=='row':m['s3_contract_coverage'].remove(r)
    elif mutation in ('category','unit','feature','family','validation','missing'):r[{'family':'contract_family','missing':'missing_behavior'}.get(mutation,mutation)]='wrong'
    else:
        a=next(a for a in m['path_aliases'] if a['consumer']=='greenhouse_request' and a['pattern']==r['path_pattern'])
        if mutation=='alias':m['path_aliases'].remove(a)
        else:m['path_aliases'].append({**a,'feature':'rule4.water_level'})
    with pytest.raises(AssertionError):check_greenhouse_contract_oracle(m)


def test_greenhouse_actual_reading_defaults_and_timestamp_validation():
    from datetime import datetime,timezone,timedelta
    from rules.backend_adapter import _reading
    now=datetime(2026,1,1,tzinfo=timezone.utc)
    value={'value':30,'unit':'%VWC'}
    reading=_reading({'soil_moisture':value},'soil_moisture',now)
    assert reading.timestamp is None and reading.quality=='ok' and reading.source=='sensor'
    assert _reading({},'soil_moisture',now) is None
    for bad in ({'value':True,'unit':'%VWC'},{'value':30}, {'value':30,'unit':'%VWC','quality':'fault'}, {'value':30,'unit':'%VWC','timestamp':(now+timedelta(seconds=6)).isoformat()}):
        with pytest.raises(ValueError):_reading({'soil_moisture':bad},'soil_moisture',now)


def test_greenhouse_source_metadata_semantics_at_actual_boundary():
    # Reuse the independently transcribed parameter cases and boundary test;
    # do not reopen the accepted shared-carrier cross-product.
    from test_f02_b3_2_s3_r9 import (GREENHOUSE_SOURCE_METADATA,
        test_greenhouse_source_metadata_actual_boundary,
        test_greenhouse_unknown_descendants_and_scalar_request_preserved)
    for path, expected in GREENHOUSE_SOURCE_METADATA.items():
        test_greenhouse_source_metadata_actual_boundary(path, expected)
    test_greenhouse_unknown_descendants_and_scalar_request_preserved()
