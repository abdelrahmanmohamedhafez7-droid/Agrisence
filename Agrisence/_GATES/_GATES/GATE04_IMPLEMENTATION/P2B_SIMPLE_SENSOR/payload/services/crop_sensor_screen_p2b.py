"""P2B: transparent two-sensor research screening for existing M09B candidates.

NOT a crop recommendation, Rule2 profile activation, agronomic score, or
weather-to-crop suitability calibration. This opt-in panel only shows whether
available pH and instantaneous temperature overlap published *generic* FAO
research ranges. It deliberately cannot authorize planting or rank across
legacy Rule2 profiles and FAO research candidates.
"""
from __future__ import annotations

import math
from typing import Any

from services.crop_catalog_m09 import get_catalog
from services.crop_requirements_m09b import get_requirements, EvidenceUnavailable
from rules.greenhouse_observations import inspect_observation


def _finite(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    v = float(value)
    return v if math.isfinite(v) else None


def _overlap(value: float | None, band: list) -> dict:
    if value is None:
        return {'status': 'missing', 'within_generic_optimal_band': None}
    if (not isinstance(band, list) or len(band) != 2 or
            any(_finite(v) is None for v in band) or band[0] > band[1]):
        raise ValueError('invalid_research_range')
    within = float(band[0]) <= value <= float(band[1])
    return {'status': 'within_generic_band' if within else 'outside_generic_band',
            'within_generic_optimal_band': within,
            'observed': value,
            'source_band': band}


def _ph(pre: dict) -> float | None:
    r1 = pre.get('results', {}).get('rule1', {})
    if not isinstance(r1, dict) or r1.get('invalid', {}).get('timestamp'):
        return None
    row = r1.get('readings', {}).get('ph')
    if (not isinstance(row, dict) or row.get('quality') != 'ok' or row.get('unit') != 'pH' or
            r1.get('invalid', {}).get('ph')):
        return None
    p = _finite(row.get('value'))
    return p if p is not None and 0 <= p <= 14 else None


def _temperature(environment: str, pre: dict, weather: dict) -> tuple[float | None, str]:
    if environment == 'open_field':
        if weather.get('status') != 'completed' or weather.get('source') != 'open_meteo':
            return None, 'external_weather_unavailable_or_unverified'
        t = _finite((weather.get('weather') or {}).get('air_temperature_c'))
        return (t, 'external_weather_current') if t is not None and -90 <= t <= 65 else (None, 'weather_temperature_missing')
    observations = pre.get('context', {}).get('greenhouse_observations') or {}
    if not isinstance(observations, dict):
        return None, 'greenhouse_readings_missing'
    t, err = inspect_observation('air_temperature', observations.get('air_temperature'))
    if err:
        return None, 'greenhouse_air_temperature_'+str(err)
    return _finite(t), 'greenhouse_observations_unverified'


def sensor_screening_from_workflow(workflow: dict) -> dict:
    """Build an opt-in exploratory panel from a once-executed M11A workflow.

    Fail closed if the source files are changed or sensor/Weather evidence lacks
    the intended fields. Never feed research thresholds back into Rule2.
    """
    if not isinstance(workflow, dict) or workflow.get('scenario') != 'recommend_crop':
        raise ValueError('sensor_screening_requires_crop_discovery')
    env = workflow.get('environment')
    if env not in ('open_field', 'greenhouse'):
        raise ValueError('invalid_screening_environment')
    pre = workflow.get('pre_planting')
    weather = workflow.get('weather_context')
    if not isinstance(pre, dict) or not isinstance(weather, dict):
        raise ValueError('preplant_and_weather_required')
    existing = pre.get('results', {}).get('rule2', {}).get('ranked_crops')
    if not isinstance(existing, list) or {r.get('crop_id') for r in existing if isinstance(r, dict)} != {'cucumber', 'tomato'}:
        raise ValueError('legacy_rule2_cohort_changed')
    if any(row.get('status') in ('disabled', 'unsupported_environment') for row in existing):
        raise ValueError('unexpected_legacy_crop_state')
    if weather.get('weather_scored') is not False:
        raise ValueError('weather_scoring_authority_changed')
    try:
        research = get_requirements()
        catalog = get_catalog(environment=env)
    except (EvidenceUnavailable, ValueError, OSError, KeyError) as exc:
        raise ValueError('research_sources_unavailable') from exc
    ids = {r['crop_id'] for r in catalog['crops'] if r.get('record_kind') == 'research_candidate'}
    ph_value = _ph(pre)
    temp_value, temp_source = _temperature(env, pre, weather)
    # GH external weather is required in all six journeys as context;
    # it NEVER replaces indoor temperature for the greenhouse screen.
    weather_ready = weather.get('status') == 'completed' and weather.get('source') == 'open_meteo'
    rows = []
    for cid, obj in research['crops'].items():
        if cid not in ids:
            continue
        q = obj['requirements']
        ph = _overlap(ph_value, q['soil_ph']['optimal'])
        temperature = _overlap(temp_value if weather_ready else None, q['temperature']['optimal'])
        available = ph['within_generic_optimal_band'] is not None and temperature['within_generic_optimal_band'] is not None
        matches = (int(ph['within_generic_optimal_band']) + int(temperature['within_generic_optimal_band'])) if available else None
        rows.append({
            'crop_id': cid,
            'status': 'research_overlap_only' if available else 'insufficient_sensor_or_weather_data',
            'generic_overlap_indicators': {'soil_ph': ph, 'air_temperature': temperature},
            'matched_generic_bands': matches,
            'indicators_compared': 2 if available else (int(ph_value is not None) + int(temp_value is not None and weather_ready)),
            'reference': obj['datasheet_url'],
            'can_recommend': False, 'can_select': False, 'rule2_activated': False,
            'planting_rank': None, 'scientifically_validated_score': None,
        })
    if not ids or {r['crop_id'] for r in rows} != ids:
        raise ValueError('research_cohort_inconsistent')
    # This ordering is only a research OVERLAP SCREEN; it is not a preference
    # order for planting. Do not compare it to the legacy Rule2 scores.
    rows.sort(key=lambda r: (r['matched_generic_bands'] is None,
                             -(r['matched_generic_bands'] or 0), r['crop_id']))
    allowed = bool(weather_ready and ph_value is not None and temp_value is not None)
    return {
        'interface': 'p2b_sensor_only_exploratory_screen_v1',
        'status': 'research_screening_available' if allowed else 'insufficient_sensor_or_weather_data',
        'environment': env,
        'source_policy': 'existing_FAO_EcoCrop_research_only_not_crop_suitability',
        'inputs_used': {
            'rule1_soil_ph': ph_value is not None,
            'external_weather_received': weather_ready,
            'temperature_source': temp_source,
            'greenhouse_air_temperature': env == 'greenhouse' and temp_value is not None,
            'soil_ec_scored_for_new_crops': False,
            'soil_moisture_scored_for_new_crops': False,
            'humidity_scored_for_new_crops': False,
        },
        'existing_rule2': [{
            'crop_id': r.get('crop_id'), 'status': r.get('status'),
            'provisional_partial_score': r.get('partial_score'),
            'coverage_pct': r.get('coverage_pct'),
        } for r in existing],
        'research_candidates_by_overlap_for_review_only': rows,
        'research_candidate_count': len(rows),
        'actual_crop_recommendations': [],
        'limitations': [
            'Research candidate list is NOT planting advice or a production recommendation ranking.',
            'FAO generic soil pH measurement method is unspecified; raw sensor pH is indicative.',
            'FAO temperature period/stage differs from current weather or indoor spot temperature.',
            'Missing candidate-specific EC/moisture/humidity thresholds are not inferred.',
            'Existing Rule2 tomato/cucumber assessments are separate; incomparable scores are not merged.',
            'Rule3/Rule4 greenhouse control is NOT executed for crop discovery.',
        ],
        'safety': {'planting_authorized': False, 'irrigation_authorized': False,
                   'physical_command_sent': False, 'simulation_command_sent': False,
                   'new_crop_activated': False, 'disease_model_required': False},
    }
