"""Independent, deliberately bounded Rule 4 signature oracle; no authority."""
import copy
import inspect
import re
import pytest
from preprocessing import feature_compatibility as compat
from rules.backend_adapter import greenhouse_irrigation_decision
from rules.common import Reading
from services import core_component_registry as core
from iot.sensor_math_reference import source_result
from test_f02_b3_2_feature_compatibility import sample

# Transcribed from the pinned callable, not from the generated matrix.
PARAMS = ('crop','stage','medium','moisture','water_level','dose','state',
          'method','now','profile_file','max_age_s','tank_max_age_s','tank_unit',
          'low_tank_pct','actual_flow_ml','flow_tolerance_pct','require_flow_feedback')
MEASUREMENTS = {'moisture':'rule4.soil_moisture', 'water_level':'rule4.water_level',
                'actual_flow_ml':'rule4.actual_flow_ml'}
CATEGORIES = ('applicability_context','applicability_context','applicability_context',
              'measurement','measurement','dose_configuration','irrigation_state',
              'applicability_context','timestamp','scientific_configuration',
              'safety_configuration','safety_configuration','safety_configuration',
              'safety_configuration','measurement','safety_configuration','safety_configuration')
DOSE = ('dose_ml','wait_s','max_cycle_ml','max_daily_ml','max_run_s','flow_ml_per_min','min_response_pct')
STATE = ('daily_used_ml','cycle_used_ml','irrigating','last_dose_time','last_dose_ml','prev_moisture_vwc_pct')


def expected():
    for name, cat in zip(PARAMS, CATEGORIES):
        yield name, MEASUREMENTS.get(name,'rule4.context_'+name), cat
    for name in ('moisture','water_level'):
        yield name+'.value', MEASUREMENTS[name], 'measurement'
        for field in ('unit','timestamp','method','quality','source'):
            yield name+'.'+field, 'rule4.reading_'+field, 'timestamp' if field=='timestamp' else 'reading_metadata'
    for name in DOSE:
        yield 'dose.'+name, 'rule4.dose_'+name, 'dose_configuration'
    for name in STATE:
        yield 'state.'+name, 'rule4.state_'+name, 'timestamp' if name=='last_dose_time' else 'irrigation_state'


def verify():
    matrix=compat._feature_matrix()
    for path, feature, category in expected():
        assert compat._consumer_feature('rule4',path)==feature, path
        assert matrix['contracts'][feature]['category']==category, path
        root=path.split('.')[0]
        index=PARAMS.index(root)
        if index < 7:
            assert compat._consumer_feature('rule4',f'args[{index}]'+path[len(root):])==feature, path
    for path in ('other.moisture','dose.other','state.other','moisture.other','water_level.other','args[0].moisture'):
        assert compat._consumer_feature('rule4',path)=='rule4.unmapped_input', path


def test_independent_signature_paths_and_categories():
    key,entry=core.selected('rule4')
    assert tuple(inspect.signature(core._load_callable('rule4',key,entry)).parameters)==PARAMS
    matrix=compat._feature_matrix()
    assert [(x['parameter'],x['semantic_category']) for x in matrix['s3_rule4_parameters']]==list(zip(PARAMS,CATEGORIES))
    verify()


@pytest.mark.parametrize('mutation',['missing','category','ambiguous'])
def test_oracle_detects_mutations(monkeypatch,mutation):
    matrix=copy.deepcopy(compat._feature_matrix())
    path='dose.flow_ml_per_min'
    if mutation=='missing':
        matrix['path_aliases']=[a for a in matrix['path_aliases'] if not (a['consumer']=='rule4' and re.search(a['pattern'],path))]
    elif mutation=='category': matrix['contracts']['rule4.dose_flow_ml_per_min']['category']='measurement'
    else: matrix['path_aliases'].append({'consumer':'rule4','pattern':r'^dose\.flow_ml_per_min$','feature':'rule4.actual_flow_ml'})
    monkeypatch.setattr(compat,'_feature_matrix',lambda:matrix)
    with pytest.raises((AssertionError,ValueError)): verify()


@pytest.mark.parametrize('index',range(17))
@pytest.mark.parametrize('form',['keyword','mixed'])
def test_verified_binding_preserves_typed_identity_and_path(index,form):
    evidence=source_result(sample())
    values=['tomato','vegetative','soil',Reading(20,'%VWC'),Reading(80,'%'),{}, {},'capacitive_calibrated',None,None,600,600,'%',5,100,15,False]
    values[index]=evidence
    n= min(index,7) if form=='mixed' else 0
    args=values[:n]; kwargs=dict(zip(PARAMS[n:],values[n:]))
    with pytest.raises(compat.EvidenceNotEligible) as exc:
        greenhouse_irrigation_decision(*args, **kwargs)
    assert exc.value.decision.evidence is evidence
    assert exc.value.path==PARAMS[index]
    assert exc.value.decision.consumer_feature==MEASUREMENTS.get(PARAMS[index],'rule4.context_'+PARAMS[index])


def test_positional_identity_and_ambiguity():
    evidence=source_result(sample())
    with pytest.raises(compat.EvidenceNotEligible) as exc:
        greenhouse_irrigation_decision('tomato','vegetative','soil',Reading(evidence,'%VWC'),Reading(80,'%'),{}, {},method='capacitive_calibrated')
    assert exc.value.path=='args[3].value' and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature=='rule4.soil_moisture'
    with pytest.raises(TypeError):
        greenhouse_irrigation_decision('tomato',crop='tomato')
