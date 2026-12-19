"""B3.2 partial boundary: metadata evidence is never an authority token."""
from datetime import datetime, timedelta, timezone
from dataclasses import replace

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
from tests import trusted_adapter_support
from iot.f02_registry import _scope_key
from iot.sensor_math_reference import SourceEvidence, ProfileIdentity, source_result, Quantity
from iot.f02_measurement_context import SimulationEvidence
from preprocessing.feature_compatibility import assess_candidate, legacy_climate_disposition
from preprocessing.data_validator import DataValidator
from data_collection.sensors_manager import SensorsManager
from data_collection.data_merger import DataMerger

NOW = datetime.now(timezone.utc)
PROFILE = ProfileIdentity('test-bme', '1', 'a' * 64)


def sample(*, kind='air_temperature', unit='°C', value=23.0, quality='ok', profile=PROFILE,
           farm='f', plot='p', method='driver_compensated', sensor='BME280', at=NOW):
    return SourceEvidence('simulation', 'node', 'channel', _scope_key(farm, plot), sensor,
                          kind, method, value, unit, 'decoded', quality, at, profile)


def window():
    values = dict(Tair=23.0, Rhair=50.0, CO2air=435.0, VentLee=0, Ventwind=0,
                  Tout=18, Rhout=60, Windsp=2, Rain=0, Iglob=100)
    return [dict(values, timestamp=NOW - timedelta(minutes=25 - i*5)) for i in range(6)]


def test_exact_dimensions_are_not_model_authority_and_original_identity_retained():
    evidence = source_result(sample())
    decision = assess_candidate('Tair', evidence, farm='f', plot='p', now=NOW)
    assert decision.dimensional_match is True
    assert decision.evidence is evidence
    assert decision.outcome == 'unavailable'
    assert decision.physical_model_eligible is False and decision.actuator_authorized is False
    assert 'commissioning_not_established' in decision.reasons
    assert 'freshness_not_established' in decision.reasons
    assert evidence.inputs[0].profile == PROFILE


def test_constructed_simulation_claims_never_authorize():
    result = source_result(sample())
    forged = SimulationEvidence('physical', (), result, PROFILE, 'b'*64, 'trusted', True, True, True, True)
    decision = assess_candidate('Tair', forged, farm='f', plot='p', now=NOW)
    assert decision.evidence is forged and not decision.physical_model_eligible
    assert decision.outcome == 'unavailable'


@pytest.mark.parametrize('feature,source,reason', [
    ('CO2air', sample(kind='experimental_gas_concentration', unit='ppm', value=10), 'incompatible_quantity'),
    ('Iglob', sample(kind='illuminance', unit='lux', value=100, sensor='BH1750'), 'incompatible_quantity'),
    ('Tair', sample(kind='air_temperature', unit='°F', value=70), 'incompatible_unit'),
    ('rule4.water_level', sample(kind='soil_vwc', unit='%VWC', value=30), 'incompatible_quantity'),
    ('rule1.nitrogen', sample(kind='device_nitrogen', unit='mg/kg', value=100), 'incompatible_quantity'),
])
def test_quantity_and_unit_are_not_interchangeable(feature, source, reason):
    result = assess_candidate(feature, source, farm='f', plot='p', now=NOW)
    assert reason in result.reasons and not result.physical_model_eligible


@pytest.mark.parametrize('feature', ['VentLee', 'Ventwind', 'Rain', 'Windsp'])
def test_unknown_training_semantics_remain_unknown(feature):
    decision = assess_candidate(feature, source_result(sample()))
    assert decision.dimensional_match is None
    assert 'unknown_training_semantics' in decision.reasons


def test_scope_quality_profile_and_future_are_checked_without_invented_freshness():
    source = sample(quality='stale', profile=None, farm='other', at=NOW+timedelta(seconds=1))
    result = assess_candidate('Tair', source_result(source), farm='f', plot='p', now=NOW)
    assert {'invalid_quality', 'missing_profile_identity', 'scope_mismatch',
            'future_observation', 'freshness_not_established'} <= set(result.reasons)
    assert 'scope_mismatch' in assess_candidate('Tair', source_result(sample(plot='other')), farm='f', plot='p').reasons
    assert 'invalid_scope' in assess_candidate('Tair', source_result(sample()), farm='', plot='p').reasons


def test_dli_and_soil_method_are_not_implied_by_dimensions():
    dli = source_result(sample(kind='dli', unit='mol/m²', value=4))
    soil = source_result(sample(kind='soil_vwc', unit='%VWC', value=30, method='unverified'))
    assert 'daily_coverage_not_established' in assess_candidate('rule3.dli', dli).reasons
    assert 'method_applicability_not_established' in assess_candidate('rule4.soil_moisture', soil).reasons
    assert assess_candidate('rule3.ppfd', None).reasons == ('missing_input',)
    assert assess_candidate('unknown', dli).reasons == ('unknown_consumer_feature',)


def test_estimate_and_plain_quantity_remain_ineligible():
    q = Quantity('irradiance', 100, 'W/m²', 'estimated', 'BH1750',
                 profile_id='fit', profile_version='1', method='experimental')
    d = assess_candidate('Iglob', q)
    assert d.dimensional_match is True and 'experimental_estimate' in d.reasons
    assert not d.physical_model_eligible


def test_actual_model_validator_rejects_evidence_before_numeric_conversion():
    readings = window()
    assert len(DataValidator().validate(readings)) == 6
    evidence = source_result(sample())
    readings[0]['Tair'] = evidence
    with pytest.raises(ValueError, match='B3.1 evidence is not eligible'):
        DataValidator().validate(readings)
    readings = window(); readings[0]['Tair'] = True
    with pytest.raises(ValueError, match='Invalid numeric'):
        DataValidator().validate(readings)


def test_actual_mapping_and_merge_reject_evidence_objects():
    values = {key: value for key, value in window()[0].items() if key != 'timestamp'}
    values['Tair'] = source_result(sample())
    with pytest.raises(ValueError, match='B3.1 evidence is not eligible'):
        SensorsManager().process_reading({'features': values, 'timestamp': NOW})
    with pytest.raises(ValueError, match='B3.1 evidence is not eligible'):
        DataMerger().merge(dict(values, timestamp=NOW), {})


def test_legacy_status_does_not_claim_fixture_or_physical_proof():
    d = legacy_climate_disposition()
    assert d['input_classification'] == 'legacy_scalar_unverified'
    assert d['physical_model_eligible'] is False and d['actuator_authorized'] is False


def test_unavailable_climate_does_not_suppress_independent_rule4(tmp_path, monkeypatch):
    # Simulate model unavailability only. This is not a real-model acceptance test.
    import api.app as api_module
    from services.persistence import GreenhouseStore
    from fastapi import HTTPException
    monkeypatch.setattr(api_module, 'store', GreenhouseStore(tmp_path/'separate.sqlite'))
    farm, plot = 'independent-test', 'plot'
    with TestClient(api_module.app,
                        headers=trusted_adapter_support.adapter_headers(monkeypatch)) as client:
        for row in window():
            payload = {k: row[k] for k in ('Tair','Rhair','CO2air','VentLee','Ventwind','timestamp')}
            payload.update(farm=farm, plot=plot, external={k: row[k] for k in ('Tout','Rhout','Windsp','Rain','Iglob')})
            payload['timestamp'] = payload['timestamp'].isoformat()
            r = client.post('/api/v1/readings', json=payload)
            assert r.status_code == 200, r.text
        def unavailable(_):
            raise api_module.ClimateComponentUnavailable(status_code=422, detail='model unavailable')
        monkeypatch.setattr(api_module, 'run_cycle', unavailable)
        response = client.post('/api/v1/workflow/evaluate', json={
            'environment':'greenhouse','scenario':'monitor_existing_crop','crop':'tomato',
            'farm':farm,'plot':plot,'run_climate_cycle':True,'irrigation':{}})
    assert response.status_code == 200, response.text
    out = response.json()
    assert out['environment_monitoring']['status'] == 'climate_cycle_unavailable'
    assert out['environment_monitoring']['prediction_performed'] is None
    assert out['rule4_independent']['status'] == 'insufficient_data'
    assert out['rule4_independent']['pump_command_sent'] is False
    assert out['disease_monitoring']['status'] == 'awaiting_leaf_image'
    assert 'rule2_team_crop_suitability' not in out['executed_components']


def test_window_scope_cadence_and_same_bme_are_diagnostic_only():
    from preprocessing.feature_compatibility import assess_climate_window
    rows = window()
    for row in rows:
        source = sample(at=row['timestamp'])
        row['Tair'] = source_result(source)
        row['Tout'] = source_result(source)
        row.pop('Rain')
    result = assess_climate_window(rows, farm='f', plot='p', now=NOW)
    assert result.evidence is rows and not result.physical_model_eligible
    assert {'same_bme_indoor_outdoor','missing_feature'} <= set(result.reasons)
    assert [d.consumer_feature for d in result.feature_decisions[0]] == [
        'Tair','Rhair','CO2air','VentLee','Ventwind','Tout','Rhout','Windsp','Rain','Iglob']
    assert 'invalid_history_length' in assess_climate_window(rows[:-1], farm='f', plot='p').reasons
    rows[2]['timestamp'] = rows[1]['timestamp']
    assert 'non_increasing_timestamp' in assess_climate_window(rows, farm='f', plot='p').reasons
    rows[2]['timestamp'] = rows[1]['timestamp'] + timedelta(minutes=4)
    assert 'invalid_interval' in assess_climate_window(rows, farm='f', plot='p').reasons
    assert 'scope_mismatch' in assess_climate_window(rows, farm='wrong', plot='p').feature_decisions[0][0].reasons


def test_b31_evidence_is_rejected_in_shared_actual_rule_reading_validator():
    from rules.common import Reading, check_reading
    reading = Reading(source_result(sample(kind='soil_vwc', unit='%VWC', value=30)), '%VWC', NOW)
    valid, reason = check_reading(reading, now=NOW, max_age_s=60, units=['%VWC'])
    assert not valid and 'B3.1 evidence is not eligible' in reason


def test_unsupported_crop_model_does_not_block_real_independent_rule4(tmp_path, monkeypatch):
    import api.app as api_module
    from services.persistence import GreenhouseStore
    monkeypatch.setattr(api_module, 'store', GreenhouseStore(tmp_path/'unsupported.sqlite'))
    farm, plot = 'unsupported-model', 'plot'
    irrigation = {
        'medium':'peat_perlite', 'moisture_method':'capacitive_calibrated',
        'moisture':{'value':30.0,'unit':'%VWC','timestamp':NOW.isoformat(),'method':'capacitive_calibrated'},
        'water_level':{'value':80.0,'unit':'%','timestamp':NOW.isoformat()},
        'dose':{'dose_ml':200.0,'wait_s':300,'max_cycle_ml':300,'max_daily_ml':400,
                'max_run_s':120,'flow_ml_per_min':105},
        'simulation':True,'simulation_confirmed':True,
    }
    with TestClient(api_module.app,
                        headers=trusted_adapter_support.adapter_headers(monkeypatch)) as client:
        for row in window():
            data = {k:row[k] for k in ('Tair','Rhair','CO2air','VentLee','Ventwind','timestamp')}
            data['timestamp'] = data['timestamp'].isoformat()
            data.update(farm=farm, plot=plot, external={k:row[k] for k in ('Tout','Rhout','Windsp','Rain','Iglob')})
            assert client.post('/api/v1/readings', json=data).status_code == 200
        response = client.post('/api/v1/workflow/evaluate', json={
            'environment':'greenhouse','scenario':'monitor_existing_crop','crop':'pepper',
            'farm':farm,'plot':plot,'run_climate_cycle':True,'irrigation':irrigation})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body['environment_monitoring']['status'] == 'climate_cycle_unavailable'
    assert body['rule4_independent']['evaluated'] is True
    assert body['rule4_independent']['pump_command_sent'] is False
    assert body['disease_monitoring']['status'] == 'awaiting_leaf_image'
    assert 'team_climate_model' not in body['executed_components']
    assert body['safety']['actuator_execution_performed'] is False


def test_bme_method_mismatch_is_reported_not_corrected():
    evidence = source_result(sample(method='raw_adc'))
    decision = assess_candidate('Tair', evidence, farm='f', plot='p', now=NOW)
    assert decision.dimensional_match is True
    assert 'incompatible_measurement_method' in decision.reasons
    assert decision.evidence is evidence and not decision.physical_model_eligible


def test_unavailable_disease_inference_preserves_unrelated_monitoring(tmp_path, monkeypatch):
    import io, json
    from PIL import Image
    from agrisense import api as disease_api
    from agrisense.adapters import ModelUnavailable
    from services.persistence import GreenhouseStore
    import api.app as api_module
    monkeypatch.setattr(api_module, 'store', GreenhouseStore(tmp_path/'disease.sqlite'))
    def unavailable(*args, **kwargs):
        raise ModelUnavailable('offline test')
    monkeypatch.setattr(disease_api, 'predict', unavailable)  # failure simulation, not model acceptance
    # contentful stand-in for a capture (a uniform frame is refused by the input-safety guard)
    frame = Image.new('RGB', (128, 128), (30, 110, 40))
    frame.putdata([(30 + (x * 90) // 127, 110 + (x * 40) // 127, 40 + ((x + y) % 40))
                   for y in range(128) for x in range(128)])
    image = io.BytesIO(); frame.save(image, format='PNG')
    req = {'environment':'greenhouse','scenario':'monitor_existing_crop','crop':'tomato'}
    with TestClient(api_module.app,
                        headers=trusted_adapter_support.adapter_headers(monkeypatch)) as client:
        response = client.post('/api/v1/workflow/monitor', data={'request_json':json.dumps(req)},
                               files={'file':('leaf.png', image.getvalue(), 'image/png')})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body['status'] == 'monitoring_partial_disease_unavailable'
    assert body['disease_monitoring']['image_validation'] == 'not_established'
    assert body['disease_monitoring']['prediction'] is None
    assert body['disease_monitoring']['rule5_guidance'] is None
    assert body['environment_monitoring']['status'] == 'climate_cycle_not_requested'
    assert body['rule4_independent']['status'] == 'not_requested'
    assert 'disease_model' not in body['executed_components']
    assert not body['safety']['actuator_execution_performed']


def test_unsupported_disease_crop_has_no_fallback(tmp_path, monkeypatch):
    import json
    import api.app as api_module
    from services.persistence import GreenhouseStore
    monkeypatch.setattr(api_module, 'store', GreenhouseStore(tmp_path/'pepper.sqlite'))
    req = {'environment':'greenhouse','scenario':'monitor_existing_crop','crop':'pepper'}
    with TestClient(api_module.app,
                        headers=trusted_adapter_support.adapter_headers(monkeypatch)) as client:
        response = client.post('/api/v1/workflow/monitor', data={'request_json':json.dumps(req)},
                               files={'file':('leaf.png', b'not decoded', 'image/png')})
    assert response.status_code == 200, response.text
    d = response.json()['disease_monitoring']
    assert d['status'] == 'disease_inference_unavailable'
    assert d['image_received'] and d['image_validation'] == 'not_established'
    assert d['prediction'] is None and d['rule5_guidance'] is None


def test_contradictory_and_missing_float_states_cannot_be_tank_percentage():
    from iot.sensor_math_reference import SwitchConfiguration, interpret_tank
    scope = _scope_key('f', 'p')
    def switch(channel, value):
        return SourceEvidence('simulation', 'node', channel, scope, 'float', 'float_switch',
                              'switch', value, 'boolean', 'decoded', 'ok', NOW, PROFILE)
    # Constructed commissioned=True is a simulation claim, not physical authority.
    config = SwitchConfiguration(True, True, True, scope, 10, 'synthetic-test')
    for low, high, state in ((False, True, 'contradiction'), (None, True, 'missing')):
        evidence = interpret_tank(switch('low', low), switch('high', high), config)
        assert evidence.value == state
        decision = assess_candidate('rule4.water_level', evidence, farm='f', plot='p', now=NOW)
        assert 'incompatible_quantity' in decision.reasons
        assert not decision.actuator_authorized and not decision.physical_model_eligible


def test_actual_rule3_dli_rejects_b31_values_as_rule_reading():
    from rules.common import Reading
    from rules.rule3_dynamic import compute_dli
    value = source_result(sample(kind='ppfd', unit='µmol/m²/s', value=100))
    series = [(NOW, Reading(value, 'µmol/m²/s')),
              (NOW + timedelta(minutes=5), Reading(value, 'µmol/m²/s'))]
    outcome = compute_dli(series)
    assert outcome['complete'] is False and outcome['covered_seconds'] == 0
    assert outcome['rejected_intervals'] == 1


# Reuse the existing fake-predictor fixture only to test response labeling, not
# model accuracy or real artifact loading.
from test_m3_e_climate_cycle_vent import cycle_env, _buffer, _cycle  # noqa: E402,F401


def test_existing_cycle_exposes_unverified_legacy_disposition(cycle_env):
    _buffer(cycle_env)
    response = _cycle(cycle_env)
    assert response.status_code == 200, response.text
    d = response.json()['input_compatibility']
    assert d['input_classification'] == 'legacy_scalar_unverified'
    assert d['physical_model_eligible'] is False and d['actuator_authorized'] is False
    assert cycle_env.predictor.calls == 1
