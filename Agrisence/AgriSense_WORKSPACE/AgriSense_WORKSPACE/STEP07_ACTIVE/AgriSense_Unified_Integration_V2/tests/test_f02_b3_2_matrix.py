"""Executable checks for the *partial* B3.2 matrix and consumer connections."""
from datetime import datetime, timezone
from pathlib import Path
import json

import numpy as np
import pytest
from iot.sensor_math_reference import source_result, LightEstimateSpec, estimate_light
from preprocessing.feature_compatibility import (assess_candidate, guard_consumer_evidence,
    EvidenceNotEligible, separate_optional_rule1_nutrients, _consumer_feature)
from test_f02_b3_2_feature_compatibility import sample, PROFILE
from test_six_journey_contracts import _req

ROOT = Path(__file__).resolve().parents[1]
M = json.loads((ROOT/'config/f02_b3_2_feature_contracts.json').read_text())


def test_matrix_climate_order_and_engineering_match_actual_contract():
    from config.settings import SELECTED_FEATURES, REQUIRED_READINGS, READING_INTERVAL_MINUTES
    from preprocessing.feature_engineering import FeatureEngineering
    from models.cucumber_prediction_pipeline import CucumberPredictionPipeline
    meta = json.loads((ROOT/'artifacts/metadata.json').read_text())
    manifest = json.loads((ROOT/'artifacts/cucumber_ensemble_manifest.json').read_text())
    assert M['status'].startswith('PARTIAL')
    assert M['raw_climate_order'] == meta['selected_features'] == list(SELECTED_FEATURES)
    assert M['climate_window']['number_of_readings'] == REQUIRED_READINGS == 6
    assert M['climate_window']['reading_interval_minutes'] == READING_INTERVAL_MINUTES == 5
    assert M['climate_window']['forecast_horizon_minutes'] == 10
    assert M['tomato_catboost_code_order'][60:] == meta['engineered_features']
    assert len(M['tomato_catboost_code_order']) == 120
    assert all(target['feature_count'] == 122 for target in manifest['targets'].values())
    assert all(len(target['lightgbm_feature_names']) == 122 for target in manifest['targets'].values())
    window = np.arange(60, dtype=float).reshape(6, 10)
    expected = []
    for col in range(10):
        v = window[:,col]; expected.extend([v.mean(), v.std(), v.min(), v.max(), v[-1]-v[0], (v[-1]-v[0])/25])
    assert np.allclose(FeatureEngineering().transform(window), expected)
    time = datetime(2026,1,1,6,0,tzinfo=timezone.utc)
    result = CucumberPredictionPipeline._feature_vector(window,time)[0]
    expected2 = np.r_[window.ravel(), [1., 0.], window[-1]-window[-2], window[-1]-window[-4],
                       window[-1]-window[0], window.mean(axis=0), window.std(axis=0),
                       ((window-window.mean(axis=0))*np.arange(-2.5,3.5)[:,None]).sum(axis=0)/17.5]
    assert len(M['cucumber_ensemble_code_order']) == len(result) == 122
    assert np.allclose(result, expected2)


def test_matrix_rule1_fields_and_explicit_aliases_are_checked():
    from rules.rule1_soil_analysis import RANGES
    assert set(M['rule1_numeric_fields']) == {'measurements.'+name for name in RANGES}
    assert all(entry['feature'] in M['contracts'] for entry in M['path_aliases'])
    assert _consumer_feature('rule3','args[0].readings.lux_series[0].value') == 'rule3.lux'
    assert _consumer_feature('greenhouse_request','args[0].readings.ppfd_series[0][1].value') == 'rule3.ppfd'
    assert _consumer_feature('rule1','args[0].measurements.nitrogen') == 'rule1.reported_nitrogen'
    assert _consumer_feature('rule2','soil_result.readings.soil_moisture.value') == 'rule2.soil_moisture'
    assert _consumer_feature('rule4_simulation','moisture.value') == 'rule4.soil_moisture'
    assert _consumer_feature('rule3','args[0].readings.not_lux_series[0].value') == 'rule3.unmapped_input'


def test_lux_ppfd_irradiance_and_dli_are_distinct_no_authority():
    lux = source_result(sample(kind='illuminance',unit='lux',value=100,sensor='BH1750',method='decoded_lux'))
    native = assess_candidate('rule3.lux',lux)
    assert native.dimensional_match and not native.physical_model_eligible
    assert not assess_candidate('rule3.ppfd',lux).dimensional_match
    p = LightEstimateSpec(PROFILE,'ppfd',.02,'µmol/m²/s/lux',0,1000,'synthetic spectrum','experimental')
    e = estimate_light(lux,p)
    d = assess_candidate('rule3.ppfd_estimate',e)
    assert d.dimensional_match and 'experimental_estimate' in d.reasons and not d.physical_model_eligible
    assert e.inputs == lux.inputs and e.transformations[-1].identity == 'lux_ppfd_estimate'
    assert dict(e.transformations[-1].parameters)['coefficient'] == repr(.02)
    s = LightEstimateSpec(PROFILE,'irradiance',100,'lm/W',0,1000,'synthetic spectrum','experimental')
    irradiance = estimate_light(lux,s)
    for name in ('rule3.irradiance_estimate','Iglob'):
        d = assess_candidate(name,irradiance)
        assert d.dimensional_match and 'experimental_estimate' in d.reasons and not d.physical_model_eligible
    with pytest.raises(EvidenceNotEligible) as exc:
        guard_consumer_evidence('greenhouse_request', {'readings':{'lux_series':[{'value':lux}]}})
    assert exc.value.decision.consumer_feature == 'rule3.lux' and exc.value.decision.evidence is lux


@pytest.mark.parametrize('environment', ['open_field','greenhouse'])
@pytest.mark.parametrize('scenario', ['recommend_crop','plant_selected_crop'])
def test_optional_device_nutrient_is_reported_and_other_soil_remains_usable(environment,scenario):
    from api.unified_workflow import WorkflowRequest, _result
    req = _req(environment,scenario, None if scenario=='recommend_crop' else 'tomato')
    n = source_result(sample(kind='device_nitrogen',unit='mg/kg',value=100,sensor='ZTS-3002',method='unverified'))
    req['soil']['measurements']['nitrogen'] = n
    before = req['soil']
    clean, decisions = separate_optional_rule1_nutrients(before)
    assert before['measurements']['nitrogen'] is n and decisions[0][1].evidence is n
    assert 'nitrogen' not in clean['measurements']
    out = _result(WorkflowRequest.model_validate(req))
    info = out['pre_planting']['input_compatibility']['excluded_optional_measurements']
    assert len(info)==1 and info[0]['path']=='soil.measurements.nitrogen'
    assert info[0]['dimensional_status']=='dimensionally_compatible' and not info[0]['physical_model_eligible']
    assert out['pre_planting']['results']['rule1']['readings']['ph']['value']==6.2
    assert 'nitrogen' not in out['pre_planting']['results']['rule1']['readings']
    assert not out['safety']['actuator_execution_performed']


def test_no_raw_register_fallback_for_rejected_optional_nutrient():
    from services.preplanting_service import evaluate_preplanting
    n = source_result(sample(kind='device_nitrogen',unit='mg/kg',value=100,sensor='ZTS-3002',method='unverified'))
    soil={'measurements':{'ph':6.2,'nitrogen':n},'raw_registers':{'0x0004':88}}
    out = evaluate_preplanting({'environment':'open_field','soil':soil})
    assert soil['measurements']['nitrogen'] is n and soil['raw_registers']['0x0004']==88
    assert 'nitrogen' not in out['results']['rule1']['readings']
    assert out['results']['rule1']['readings']['ph']['value']==6.2
    assert 'raw_register_fallback_suppressed' in out['input_compatibility']['excluded_optional_evidence'][0]['reasons']


def test_alternate_irrigation_and_ventilation_reject_evidence_before_conversion():
    from rules.common import Reading
    from services.rule4_simulation import simulation_irrigation_decision
    from services.vent_controller import evaluate_vent_decision
    n = source_result(sample(kind='soil_vwc',unit='%VWC',value=30,sensor='ZTS-3002',method='unverified'))
    with pytest.raises(EvidenceNotEligible) as exc:
        simulation_irrigation_decision('tomato','vegetative','mineral_soil',Reading(n,'%VWC'),None,{}, {},method='capacitive_calibrated')
    assert exc.value.decision.consumer_feature == 'rule4.soil_moisture' and exc.value.decision.evidence is n
    air = source_result(sample())
    with pytest.raises(EvidenceNotEligible) as exc:
        evaluate_vent_decision(crop='tomato',stage='vegetative',local_dt=datetime.now(timezone.utc),air_t=Reading(air,'°C'),air_rh=None)
    assert exc.value.decision.consumer_feature == 'rule3.air_temperature' and exc.value.decision.evidence is air
