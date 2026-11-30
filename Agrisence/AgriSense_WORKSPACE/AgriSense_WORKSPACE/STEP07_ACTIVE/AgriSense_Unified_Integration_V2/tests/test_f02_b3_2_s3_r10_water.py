"""Independent acceptance of the direct water-source resolver."""
from datetime import datetime,timezone,timedelta
import copy
import re
import pytest

NOW=datetime(2025,1,1,tzinfo=timezone.utc)

def fixture(mode):
    common={'timestamp':NOW,'quality':'ok','source':'caller declaration'}
    branches={'level_pct':{'type':'tank','tank':{'level_pct':dict(common,value=80,unit='%')}},
              'float_switch':{'type':'tank','tank':{'float_switch':dict(common,state='closed',polarity='closed_when_sufficient')}},
              'network':{'type':'network','network':dict(common,availability='available')},
              'alternative':{'type':'alternative','alternative':dict(common,name='well',availability='available')}}
    return branches[mode]

def leaf(spec,mode):return spec['tank'][mode] if mode in ('level_pct','float_switch') else spec[mode]


def test_water_static_finite_domain_and_pairwise_intersections():
    from preprocessing.feature_compatibility import _feature_matrix,_consumer_feature
    from test_f02_b3_2_s3_r5 import check_water_source_contract_oracle
    matrix=_feature_matrix();assert check_water_source_contract_oracle(matrix)
    roots=['water_source','water_source.type','water_source.tank','water_source.tank.level_pct','water_source.tank.float_switch','water_source.network','water_source.alternative']
    fields={'tank.level_pct':('value','unit','timestamp','quality','source'),'tank.float_switch':('state','polarity','timestamp','quality','source'),'network':('availability','timestamp','quality','source'),'alternative':('name','availability','timestamp','quality','source')}
    paths=roots+['water_source.'+branch+'.'+field for branch,names in fields.items() for field in names]+['now','tank_max_age_s','low_tank_pct']
    assert len(paths)==29 and len(set(paths))==29
    aliases=[x for x in matrix['path_aliases'] if x['consumer']=='water_source']
    rows=[x for x in matrix['s3_contract_coverage'] if x['consumer']=='water_source']
    # Exact escaped anchored literals prove no intersections outside equality;
    # the direct resolver has no structured dynamic profile grammar.
    expected_patterns={'^'+re.escape(x)+'$' for x in paths}
    assert len(aliases)==len(rows)==29
    assert {x['pattern'] for x in aliases}==expected_patterns
    assert {x['path_pattern'] for x in rows}==expected_patterns
    for path in paths:
        matching=[a for a in aliases if re.fullmatch(a['pattern'],path)]
        assert len(matching)==1 and _consumer_feature('water_source',path)==matching[0]['feature']
    for path in ('water_source.scope','water_source.tank.level_pct.value.x','water_source.network[0]','profile_data.crops.test'):
        assert _consumer_feature('water_source',path)=='water_source.unmapped_input'


@pytest.mark.parametrize('mutation',['missing','extra','competing','wrong_feature'])
def test_water_finite_domain_mutations(mutation):
    # Run the retained independent R5 checker against actual matrix mutations;
    # extra alias specifically violates R8's exact row/alias bijection.
    from preprocessing.feature_compatibility import _feature_matrix
    from test_f02_b3_2_s3_r5 import check_water_source_contract_oracle
    from test_f02_b3_2_s3_r8 import check_seven_historical_alias_bijections
    m=copy.deepcopy(_feature_matrix());a=next(x for x in m['path_aliases'] if x['consumer']=='water_source' and x['pattern']==r'^water_source\.network$')
    if mutation=='missing':m['path_aliases'].remove(a)
    elif mutation=='extra':m['path_aliases'].append({**a,'pattern':r'^water_source\.network.*$'})
    elif mutation=='competing':m['path_aliases'].append({**a,'feature':'s3.water_water_source'})
    else:a['feature']='s3.water_water_source'
    with pytest.raises(AssertionError):check_seven_historical_alias_bijections(m)


@pytest.mark.parametrize('bad',[None,[],(),1,'tank'])
def test_water_root_must_be_object(bad):
    from services.water_source import resolve_water_source
    assert resolve_water_source(bad,now=NOW)['status']=='unknown'


@pytest.mark.parametrize('kind,bad',[('type',None),('type','invalid'),('tank',None),('tank',[]),('tank',{}),('level_pct',None),('level_pct',[]),('float_switch',None),('float_switch',[]),('network',None),('network',[]),('alternative',None),('alternative',[])])
def test_water_containers_missing_and_invalid(kind,bad):
    from services.water_source import resolve_water_source
    if kind=='type':spec={'type':bad}
    elif kind in ('tank','network','alternative'):spec={'type':kind,kind:bad}
    else:spec={'type':'tank','tank':{kind:bad}}
    assert resolve_water_source(spec,now=NOW)['status']=='unknown'


def test_water_ambiguous_tank_branches_never_prioritized():
    from services.water_source import resolve_water_source
    spec=fixture('level_pct');spec['tank']['float_switch']=fixture('float_switch')['tank']['float_switch']
    out=resolve_water_source(spec,now=NOW);assert not out['ok'] and out['status']=='unknown' and 'ambiguous' in out['reason']


@pytest.mark.parametrize('mode',['level_pct','float_switch','network','alternative'])
def test_water_selected_container_valid_source_is_only_declared(mode):
    from services.water_source import resolve_water_source
    out=resolve_water_source(fixture(mode),now=NOW)
    assert out['ok'] and out['status']=='available' and out['provenance']['source']=='caller declaration'
    assert out['provenance']['freshness_seconds']==0
    if mode=='float_switch':assert out['provenance']['switch_is_not_a_continuous_percentage'] and 'level_pct' not in out['provenance']


@pytest.mark.parametrize('mode',['level_pct','float_switch','network','alternative'])
@pytest.mark.parametrize('field,value,status',[('timestamp',None,'unknown'),('timestamp','bad','unknown'),('timestamp','2025-01-01T00:00:00','unknown'),('timestamp',NOW+timedelta(seconds=61),'unknown'),('timestamp',NOW-timedelta(seconds=601),'stale'),('quality',None,'faulted'),('quality','fault','faulted')])
def test_water_all_source_branches_time_and_quality(mode,field,value,status):
    from services.water_source import resolve_water_source
    spec=fixture(mode);leaf(spec,mode)[field]=value;out=resolve_water_source(spec,now=NOW)
    assert not out['ok'] and out['status']==status


@pytest.mark.parametrize('mode',['level_pct','float_switch','network','alternative'])
def test_water_source_claim_optional_and_not_authenticated(mode):
    from services.water_source import resolve_water_source
    spec=fixture(mode);del leaf(spec,mode)['source'];out=resolve_water_source(spec,now=NOW)
    assert out['ok'] and out['provenance']['source'] is None


@pytest.mark.parametrize('state,polarity,available',[('closed','closed_when_sufficient',True),('open','closed_when_sufficient',False),('closed','closed_when_low',False),('open','closed_when_low',True)])
def test_water_float_polarity_never_becomes_percentage(state,polarity,available):
    from services.water_source import resolve_water_source
    spec=fixture('float_switch');leaf(spec,'float_switch').update(state=state,polarity=polarity);out=resolve_water_source(spec,now=NOW)
    assert out['ok'] is available and 'level_pct' not in out['provenance'] and out['provenance']['switch_is_not_a_continuous_percentage']


@pytest.mark.parametrize('mode,field,value,status',[('level_pct','value',5,'unavailable'),('level_pct','value',-1,'unknown'),('level_pct','value',101,'unknown'),('level_pct','value',True,'unknown'),('level_pct','value',10**400,'unknown'),('level_pct','unit',None,'unknown'),('float_switch','state','unknown','unknown'),('float_switch','polarity',None,'unknown'),('network','availability','unavailable','unavailable'),('network','availability','faulted','unknown'),('alternative','availability','faulted','faulted'),('alternative','availability','unknown','unknown'),('alternative','name','unsupported','unknown')])
def test_water_branch_specific_invalids(mode,field,value,status):
    from services.water_source import resolve_water_source
    spec=fixture(mode);leaf(spec,mode)[field]=value;out=resolve_water_source(spec,now=NOW)
    assert not out['ok'] and out['status']==status


@pytest.mark.parametrize('mode',['level_pct','float_switch','network','alternative'])
@pytest.mark.parametrize('age',[None,True,-1,float('nan'),float('inf'),10**400,'600'])
def test_water_invalid_age_limit_never_marks_stale_evidence_available(mode,age):
    from services.water_source import resolve_water_source
    spec=fixture(mode);leaf(spec,mode)['timestamp']=NOW-timedelta(days=10)
    out=resolve_water_source(spec,now=NOW,tank_max_age_s=age)
    assert not out['ok'] and out['status']=='unknown'


@pytest.mark.parametrize('now',['2025-01-01',datetime(2025,1,1),False])
def test_water_invalid_reference_time_fails_closed(now):
    from services.water_source import resolve_water_source
    out=resolve_water_source(fixture('network'),now=now)
    assert not out['ok'] and out['status']=='unknown'


def test_water_threshold_overflow_fails_closed():
    from services.water_source import resolve_water_source
    assert resolve_water_source(fixture('level_pct'),now=NOW,low_tank_pct=10**400)['status']=='unknown'


@pytest.mark.parametrize('field',['rule','status','reasons','missing','references','details','data_sources'])
def test_water_result_source_fields_cannot_leak_typed_evidence_as_available(field):
    from rules.common import Result
    from test_f02_b3_2_s2_r1 import all_wrappers
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from services.water_source import resolve_water_source
    e=all_wrappers()['MeasurementResult'];r=Result('rule','ok');setattr(r,field,e);spec=fixture('network');spec['network']['source']=r
    with pytest.raises(EvidenceNotEligible) as err:resolve_water_source(spec,now=NOW)
    assert err.value.path=='water_source.network.source.'+field and err.value.decision.evidence is e and not err.value.decision.actuator_authorized


@pytest.mark.parametrize('kind',['SourceEvidence','Quantity','MeasurementResult','SimulationEvidence','DailyIntegral'])
@pytest.mark.parametrize('carrier',['direct','dict','list','tuple','reading','result'])
def test_water_actual_source_carrier_equivalence(kind,carrier):
    from rules.common import Reading,Result
    from test_f02_b3_2_s2_r1 import all_wrappers
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from services.water_source import resolve_water_source
    e=all_wrappers()[kind];spec=fixture('network')
    wrappers={'direct':(e,''),'dict':({'x':e},'.x'),'list':([e],'[0]'),'tuple':((e,),'[0]'),'reading':(Reading(e,'x'),'.value'),'result':(Result('rule','ok',details={'x':e}),'.details.x')}
    value,suffix=wrappers[carrier];spec['network']['source']=value
    with pytest.raises(EvidenceNotEligible) as err:resolve_water_source(spec,now=NOW)
    assert err.value.path=='water_source.network.source'+suffix and err.value.decision.evidence is e and not err.value.decision.actuator_authorized


def water_paths():
    roots={'water_source':('level_pct',()),'water_source.type':('level_pct',('type',)),
           'water_source.tank':('level_pct',('tank',)),
           'water_source.tank.level_pct':('level_pct',('tank','level_pct')),
           'water_source.tank.float_switch':('float_switch',('tank','float_switch')),
           'water_source.network':('network',('network',)),'water_source.alternative':('alternative',('alternative',))}
    fields={'tank.level_pct':('value','unit','timestamp','quality','source'),'tank.float_switch':('state','polarity','timestamp','quality','source'),'network':('availability','timestamp','quality','source'),'alternative':('name','availability','timestamp','quality','source')}
    for branch,names in fields.items():
        mode=branch.split('.')[-1]
        for name in names:roots['water_source.'+branch+'.'+name]=(mode,tuple(branch.split('.'))+(name,))
    return roots


@pytest.mark.parametrize('path,mode,parts',[(p,*v) for p,v in water_paths().items()])
def test_water_every_actual_source_path_rejects_original_typed_evidence(path,mode,parts):
    from services.water_source import resolve_water_source
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_s2_r1 import all_wrappers
    e=all_wrappers()['MeasurementResult'];spec=fixture(mode)
    if not parts:spec=e
    else:
        parent=spec
        for key in parts[:-1]:parent=parent[key]
        parent[parts[-1]]=e
    with pytest.raises(EvidenceNotEligible) as err:resolve_water_source(spec,now=NOW)
    assert err.value.path==path and err.value.decision.evidence is e and not err.value.decision.actuator_authorized
    if path=='water_source.tank.level_pct.value':expected='rule4.water_level'
    elif path in ('water_source','water_source.type','water_source.tank','water_source.tank.level_pct','water_source.tank.float_switch','water_source.network','water_source.alternative'):
        expected='s3.water_'+path.replace('.','_')
    else:expected='s3.water_'+path[len('water_source.'):].replace('.','_')
    assert err.value.decision.consumer_feature==expected


@pytest.mark.parametrize('arg',['now','tank_max_age_s','low_tank_pct'])
def test_water_actual_argument_roots_reject_typed_evidence(arg):
    from services.water_source import resolve_water_source
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_s2_r1 import all_wrappers
    e=all_wrappers()['MeasurementResult'];kw={'now':NOW};kw[arg]=e
    with pytest.raises(EvidenceNotEligible) as err:resolve_water_source(fixture('network'),**kw)
    assert err.value.path==arg and err.value.decision.evidence is e and err.value.decision.consumer_feature=='s3.water_arg_'+arg and not err.value.decision.actuator_authorized


@pytest.mark.parametrize('field',['value','unit','timestamp','method','quality','source'])
def test_water_reading_metadata_traversed_in_source(field):
    from services.water_source import resolve_water_source
    from rules.common import Reading
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_s2_r1 import all_wrappers
    e=all_wrappers()['MeasurementResult'];r=Reading(1,'x');setattr(r,field,e);spec=fixture('network');spec['network']['source']=r
    with pytest.raises(EvidenceNotEligible) as err:resolve_water_source(spec,now=NOW)
    assert err.value.path=='water_source.network.source.'+field and err.value.decision.evidence is e and not err.value.decision.actuator_authorized


def test_water_two_float_reference_cannot_be_promoted_to_single_switch_or_percentage(tmp_path):
    from services.water_source import resolve_water_source
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from iot.f02_managed_database import ManagedSimulation
    from test_f02_b3_1_r2c_priority_b import provision_v4,auth,sessions,switch_context,T
    root=provision_v4(tmp_path);clock=[T]
    with ManagedSimulation(root,environment='sim') as lease:
        with switch_context(auth(),sessions(lease),clock) as context:
            switches=context.capture_switches({'low':(True,'good'),'high':(False,'good')})
            evidence=context.evidence(context.interpret_switches(switches['low'],switches['high']))
            assert evidence.calculation.unit=='discrete_state' and not evidence.context_details[0].pump_authorized
            spec=fixture('float_switch');spec['tank']['float_switch']['state']=evidence
            with pytest.raises(EvidenceNotEligible) as err:resolve_water_source(spec,now=NOW)
            assert err.value.decision.evidence is evidence and not err.value.decision.actuator_authorized
            assert err.value.path=='water_source.tank.float_switch.state'


def test_water_result_status_omission_mutation_is_detected(monkeypatch):
    import inspect
    from rules.common import Result
    from preprocessing import feature_compatibility as c
    from test_f02_b3_2_s2_r1 import all_wrappers
    from services.water_source import resolve_water_source
    source=inspect.getsource(c.guard_consumer_evidence)
    old="                elif consumer == 'water_source':\n                    pending.append((path + '.status', value.status, parts + ('status',)))\n"
    assert old in source
    namespace=dict(c.__dict__);exec(compile(source.replace(old,'',1),'<intentional water status omission>','exec'),namespace)
    monkeypatch.setattr(c,'guard_consumer_evidence',namespace['guard_consumer_evidence'])
    spec=fixture('network');spec['network']['source']=Result('rule',all_wrappers()['MeasurementResult'])
    # Mutation would allow available; the mandatory rejection assertion catches it.
    with pytest.raises(pytest.fail.Exception):
        with pytest.raises(c.EvidenceNotEligible):resolve_water_source(spec,now=NOW)


def check_water_metadata(matrix):
    from test_f02_b3_2_s3_r5 import check_water_source_contract_oracle
    assert check_water_source_contract_oracle(matrix)
    rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']=='water_source']
    source='caller declaration, explicit quality and timestamp checked by selected source branch; source itself is not authenticated'
    authority='declared source; no physical verification or actuation authority'
    containers={
      'water_source':('object selecting tank, network or alternative','resolver returns unknown for missing/non-object; callers may instead use documented water_level'),
      'water_source.type':('literal tank, network or alternative','missing or unsupported type returns unknown'),
      'water_source.tank':('object required when type is tank; exactly one level_pct or float_switch key','missing/non-object or both/neither evidence branches return unknown'),
      'water_source.tank.level_pct':('object required for continuous tank branch; value, unit, timestamp and quality checked by resolver','missing/non-object or invalid field returns unknown, stale, faulted or unavailable as applicable'),
      'water_source.tank.float_switch':('object required for discrete tank branch; state, polarity, timestamp and quality checked by resolver','missing/non-object or invalid field returns unknown, stale, faulted or unavailable as applicable'),
      'water_source.network':('object required when type is network; availability, timestamp and quality checked by resolver','missing/non-object or invalid field returns unknown, stale, faulted or unavailable as applicable'),
      'water_source.alternative':('object required when type is alternative; name, availability, timestamp and quality checked by resolver','missing/non-object or invalid field returns unknown, stale, faulted or unavailable as applicable')}
    representations={'value':'finite number excluding bool','unit':'string','timestamp':'aware datetime or ISO timestamp string','quality':'string','source':'declared value; no type validation in resolver','state':'string','polarity':'string','availability':'string','name':'string'}
    for row in rows:
        assert row['source_method_profile_time_quality_scope']==source and row['authority_restriction']==authority
        assert row['entry_point']=='services.water_source.resolve_water_source'
        assert row['quantity']==('continuous_water_level' if row['path_pattern']==r'^water_source\.tank\.level_pct\.value$' else None)
        path=row['path_pattern'][1:-1].replace(r'\.', '.')
        if path in containers:
            validation,missing=containers[path]
            assert (row['representation'],row['applicability'],row['validation'],row['missing_behavior'])==('object or discriminator string as specified','conditional structured water source; branch selected by explicit type',validation+'; typed B3.1 evidence rejected without extraction',missing)
        elif path.startswith('water_source.'):
            group,field=path[len('water_source.'):].rsplit('.',1)
            expected=('optional declared provenance' if field=='source' else 'required for positive evidence')+' when '+group+' branch is selected'
            assert row['representation']==representations[field] and row['applicability']==expected
    special={'now':('aware datetime or None',None,'None selects UTC now; supplied reference must be an aware datetime','None selects UTC server time; invalid reference returns unknown'),
             'tank_max_age_s':('finite non-negative int or float, excluding bool','s','finite non-negative numeric age limit required for freshness comparison','omitted uses 600 seconds; invalid limit returns unknown'),
             'low_tank_pct':('finite int or float excluding bool, or None','%','None normalizes to zero; finite numeric value in range 0 inclusive to 100 exclusive','omitted uses 5 percent; invalid threshold returns unknown for tank')}
    for name,(representation,unit,valid,missing) in special.items():
        r=next(r for r in rows if r['path_pattern']=='^'+name+'$')
        assert (r['representation'],r['unit'],r['validation'],r['missing_behavior'])==(representation,unit,valid,missing)
    return True


def test_water_complete_metadata_independent_oracle():
    from preprocessing.feature_compatibility import _feature_matrix
    assert check_water_metadata(_feature_matrix())


@pytest.mark.parametrize('field',['quantity','source_method_profile_time_quality_scope','authority_restriction','representation','validation','missing_behavior'])
def test_water_metadata_mutations_are_detected(field):
    from preprocessing.feature_compatibility import _feature_matrix
    m=copy.deepcopy(_feature_matrix());r=next(r for r in m['s3_contract_coverage'] if r['consumer']=='water_source' and r['path_pattern']=='^tank_max_age_s$');r[field]='wrong'
    with pytest.raises(AssertionError):check_water_metadata(m)


def test_water_stale_limit_validation_omission_mutation_detected(monkeypatch):
    import inspect
    from services import water_source as w
    source=inspect.getsource(w.resolve_water_source)
    old='    if not valid_age:\n        return _result(False, AVAILABILITY_UNKNOWN, "tank_max_age_s must be a finite non-negative number")\n'
    assert old in source
    ns=dict(w.__dict__);exec(compile(source.replace(old,'',1),'<intentional water freshness omission>','exec'),ns)
    spec=fixture('network');leaf(spec,'network')['timestamp']=NOW-timedelta(days=10)
    out=ns['resolve_water_source'](spec,now=NOW,tank_max_age_s=float('nan'))
    assert out['ok'] is True # mutation demonstrably violates the acceptance test
    with pytest.raises(AssertionError):assert out['status']=='unknown' and not out['ok']
