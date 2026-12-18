"""Adversarial B3.2 continuation; no object acts as an authority token."""
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
import subprocess
import json
import io

import pytest
from fastapi import HTTPException
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
from PIL import Image

from iot.f02_measurement_context import SimulationEvidence
from iot.sensor_math_reference import DailyIntegral, ProfileIdentity, source_result
from preprocessing.feature_compatibility import assess_candidate, assess_climate_window, reject_b31_evidence
from test_f02_b3_2_feature_compatibility import NOW, PROFILE, sample, window


def wrapped(obj):
    return SimulationEvidence('simulation', (), obj, PROFILE, 'b'*64, 'trusted', True, True, True, True)


def test_dimension_and_method_are_separate_from_execution_authority():
    result = source_result(sample())
    d = assess_candidate('Tair', result, farm='f', plot='p', now=NOW)
    assert d.dimensional_status == 'dimensionally_compatible'
    assert d.method_status == 'reported_driver_compensated_unverified'
    assert d.quality_status == 'reported_admissible_unverified'
    assert d.scope_status == 'reported_match_unverified'
    assert d.time_status == 'freshness_not_established'
    assert d.execution_status == 'not_authorized' and not d.physical_model_eligible
    bad = assess_candidate('Tair', source_result(sample(method='raw_adc')), farm='f', plot='p', now=NOW)
    assert bad.dimensional_status == 'dimensionally_compatible' and bad.method_status == 'incompatible'
    assert bad.scientific_compatibility == 'incompatible'
    assert assess_candidate('CO2air', result).dimensional_status == 'incompatible_quantity_or_unit'
    assert assess_candidate('Rain', result).dimensional_status == 'unknown_training_semantics'
    forged = assess_candidate('Tair', wrapped(result), farm='f', plot='p', now=NOW)
    assert forged.source_classification == 'claimed_simulation_unverified'
    assert forged.execution_status == 'not_authorized'


@pytest.mark.parametrize('wrapper', [lambda x: x, source_result, lambda x: wrapped(source_result(x))])
def test_wrapped_sources_share_time_and_device_checks(wrapper):
    rows = window()
    for row in rows:
        a = sample(at=row['timestamp'] - timedelta(hours=1))
        row['Tair'] = wrapper(a)
        row['Tout'] = wrapper(a)
    d = assess_climate_window(rows, farm='f', plot='p', now=NOW)
    assert {'evidence_time_not_aligned', 'same_bme_indoor_outdoor'} <= set(d.reasons)
    assert not d.physical_model_eligible
    assert d.feature_decisions[0][0].evidence is rows[0]['Tair']


def test_profile_continuity_is_checked_through_wrappers():
    rows = window()
    for index, row in enumerate(rows):
        profile = PROFILE if index < 3 else ProfileIdentity('other', '1', 'c'*64)
        row['Tair'] = wrapped(source_result(sample(at=row['timestamp'], profile=profile)))
    assert 'profile_discontinuity' in assess_climate_window(rows, farm='f', plot='p').reasons


def test_daily_integral_cannot_silently_become_rule_or_model_authority():
    result = source_result(sample(kind='dli', unit='mol/m²', value=4))
    daily = DailyIntegral(result, NOW, NOW + timedelta(days=1), 300, 86400, 300/86400, 1, False, False)
    for obj in (daily, wrapped(daily)):
        d = assess_candidate('rule3.dli', obj, farm='f', plot='p', now=NOW)
        assert d.dimensional_match and 'daily_coverage_incomplete' in d.reasons
        assert 'daily_coverage_not_authoritative' in d.reasons and not d.physical_model_eligible
        with pytest.raises(ValueError, match='B3.1 evidence is not eligible'):
            reject_b31_evidence('rule3.dli', obj)


def test_unrelated_cycle_http_failure_not_relabelled_optional_unavailability(tmp_path, monkeypatch):
    import api.app as app_module
    from services.persistence import GreenhouseStore
    monkeypatch.setattr(app_module, 'store', GreenhouseStore(tmp_path/'app.sqlite'))
    monkeypatch.setattr(app_module, '_buffer_for', lambda *args: type('Ready', (), {'is_ready': lambda self: True})())
    def bad(_):
        raise HTTPException(422, 'bad cycle context')
    monkeypatch.setattr(app_module, 'run_cycle', bad)
    with TestClient(app_module.app) as client:
        r = client.post('/api/v1/workflow/evaluate', json={'environment':'greenhouse', 'scenario':'monitor_existing_crop', 'crop':'tomato', 'farm':'f', 'plot':'p', 'run_climate_cycle':True})
    assert r.status_code == 422 and r.json()['detail'] == 'bad cycle context'


def test_disease_internal_contract_failure_not_relabelled_optional_unavailability(tmp_path, monkeypatch):
    import api.app as app_module
    from agrisense import api as disease_api
    from agrisense.adapters import PredictionContractError
    from services.persistence import GreenhouseStore
    monkeypatch.setattr(app_module, 'store', GreenhouseStore(tmp_path/'app.sqlite'))
    def bad(*args, **kwargs):
        raise PredictionContractError('invalid model result')
    monkeypatch.setattr(disease_api, 'predict', bad)
    image = io.BytesIO(); Image.new('RGB', (128, 128), 'green').save(image, format='PNG')
    req = {'environment':'greenhouse','scenario':'monitor_existing_crop','crop':'tomato'}
    with TestClient(app_module.app) as client:
        r = client.post('/api/v1/workflow/monitor', data={'request_json':json.dumps(req)}, files={'file':('leaf.png', image.getvalue(), 'image/png')})
    assert r.status_code == 503 and 'invalid model result' in r.json()['detail']


@pytest.mark.parametrize('script,filename,subdir', [
    ('build-native.sh', 'zlib.tar.gz', 'src'),
    ('build-python.sh', 'cpython-3.12.12.tar.gz', ''),
    ('build-gl.sh', 'chromium-net.tar.gz', 'src'),
])
def test_corrupted_archives_fail_before_extraction(tmp_path, script, filename, subdir):
    import os
    root = tmp_path / 'runtime'; path = root / subdir / filename
    path.parent.mkdir(parents=True); path.write_bytes(b'corrupted archive')
    (root/'deps'/'include').mkdir(parents=True)
    env = dict(os.environ, AGRISENCE_RUNTIME_ROOT=str(root))
    entry = Path(__file__).resolve().parents[1] / 'scripts' / 'f02_b3_2_runtime' / script
    proc = subprocess.run(['bash', str(entry)], env=env, text=True, capture_output=True)
    assert proc.returncode != 0 and 'FAILED' in proc.stdout + proc.stderr
    assert not (root/'src'/'zlib').exists()
    assert not (root/'src'/'cpython').exists()
    assert not (root/'src'/'glvnd').exists()


def test_actual_soil_consumer_rejects_evidence_not_raw_or_lab_assay():
    from rules.rule1_soil_analysis import analyze_soil
    measurement = source_result(sample(kind='device_nitrogen', unit='mg/kg', value=100, sensor='ZTS-3002', method='unverified'))
    decision = assess_candidate('rule1.nitrogen', measurement, farm='f', plot='p', now=NOW)
    assert decision.dimensional_status == 'incompatible_quantity_or_unit'
    out = analyze_soil({'measurements': {'ph': 6.0, 'nitrogen': measurement}, 'timestamp': NOW.isoformat()}, now=NOW)
    assert 'nitrogen' not in out['readings']
    assert 'finite numeric value' in out['invalid']['nitrogen']
    assert out['readings']['ph']['value'] == 6.0


def test_actual_crop_suitability_refuses_typed_evidence():
    from rules.rule2_crop_suitability import assess_crop
    evidence = source_result(sample(kind='soil_ph', unit='pH', value=6.0, sensor='ZTS-3002', method='unverified'))
    crop = {'supported_environments':['greenhouse'], 'environments':{'greenhouse':{'measurements':{'ph':{'min':5, 'max':7, 'unit':'pH'}}}}}
    soil = {'soil_context':{}, 'readings':{'ph':{'value':evidence, 'unit':'pH', 'quality':'ok'}}}
    out = assess_crop('tomato', crop, environment='greenhouse', soil_result=soil)
    assert out['criteria']['ph']['reason'] == 'measurement_not_finite_numeric'
    assert out['criteria']['ph']['status'] == 'insufficient_data'
    assert not assess_candidate('rule2.ph', evidence).physical_model_eligible


def test_partial_field_inventories_match_runtime_contracts_without_completeness_claim():
    from config.settings import SELECTED_FEATURES
    from rules.rule1_soil_analysis import RANGES
    root = Path(__file__).resolve().parents[1] / 'docs' / 'M3'
    climate = json.loads((root/'M3_F_F02_B3_2_PARTIAL_CLIMATE_INPUT_INVENTORY.json').read_text())
    soil = json.loads((root/'M3_F_F02_B3_2_PARTIAL_RULE1_FIELD_INVENTORY.json').read_text())
    assert [x['feature'] for x in climate['features']] == list(SELECTED_FEATURES)
    assert {x['feature'].removeprefix('measurements.') for x in soil['features']} == set(RANGES)
    for item in soil['features']:
        field = item['feature'].removeprefix('measurements.')
        lo, hi, unit = RANGES[field]
        assert item['code_range'] == {'min':lo, 'max':hi, 'unit':unit}
        assert item['scientific_compatibility'] == 'not established'
    assert soil['status'].startswith('PARTIAL') and climate['status'].startswith('INCOMPLETE')


def test_missing_foreign_and_unknown_consumer_are_distinct():
    assert assess_candidate('Tair', None).dimensional_status == 'missing_input'
    assert assess_candidate('Tair', 22.0).source_classification == 'legacy_or_foreign'
    assert assess_candidate('unknown.feature', source_result(sample())).dimensional_status == 'unavailable_consumer'


def test_quantity_timestamp_checks_do_not_create_source_or_authority():
    from iot.sensor_math_reference import Quantity
    q = Quantity('air_temperature', 23, '°C', 'decoded', 'unstructured', observed_at=NOW + timedelta(hours=1))
    decision = assess_candidate('Tair', q, farm='f', plot='p', now=NOW)
    assert 'future_observation' in decision.reasons
    assert decision.time_status == 'invalid' and not decision.physical_model_eligible
    rows = window(); rows[-1]['Tair'] = q
    assert 'evidence_time_not_aligned' in assess_climate_window(rows, farm='f', plot='p', now=NOW).reasons


def test_unsupported_crop_cannot_hide_invalid_mimetype_or_model_version(tmp_path, monkeypatch):
    import api.app as app_module
    from services.persistence import GreenhouseStore
    monkeypatch.setattr(app_module, 'store', GreenhouseStore(tmp_path/'app.sqlite'))
    req = {'environment':'greenhouse','scenario':'monitor_existing_crop','crop':'pepper'}
    with TestClient(app_module.app) as client:
        bad_type = client.post('/api/v1/workflow/monitor', data={'request_json':json.dumps(req)}, files={'file':('leaf.txt', b'data', 'text/plain')})
        req['disease_model_version'] = 'not-a-version'
        bad_version = client.post('/api/v1/workflow/monitor', data={'request_json':json.dumps(req)}, files={'file':('leaf.png', b'data', 'image/png')})
    assert bad_type.status_code == 415
    assert bad_version.status_code == 422
