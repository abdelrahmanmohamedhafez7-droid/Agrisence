"""M09D local-only preplant evaluation of EXISTING profiles + blocked research rows.

This is an integration demo, not additional crop approval, field suitability,
planting authorization or rainfall/temperature scoring. Never mutates profiles,
registries or devices and never invokes ML/irrigation/simulation.
"""
from __future__ import annotations

from services.crop_rule2_readiness_m09c import get_rule2_readiness, ReadinessUnavailable
from services.preplanting_service import evaluate_preplanting
from services.weather_context import weather_service


class PreviewUnavailable(ValueError):
    """Fail closed when upstream profile/research evidence is inconsistent."""


class CropNotActive(ValueError):
    """Selected crop does not have an active Rule2 profile."""


def preplant_candidate_preview(*, environment: str, scenario: str, crop: str | None,
                               soil: dict, soil_type: str | None = None,
                               growing_medium: str | None = None,
                               measurement_methods: dict | None = None,
                               greenhouse_observations: dict | None = None,
                               latitude: float | None = None,
                               longitude: float | None = None) -> dict:
    if environment not in ('open_field', 'greenhouse') or scenario not in ('recommend_crop', 'plant_selected_crop'):
        raise ValueError('invalid_preplant_scope')
    if scenario == 'recommend_crop' and crop is not None:
        raise ValueError('recommend_crop_must_not_select_crop')
    if scenario == 'plant_selected_crop' and (not isinstance(crop,str) or not crop):
        raise ValueError('selected_crop_required')
    if not isinstance(soil, dict):
        raise ValueError('soil_object_required')
    if environment == 'open_field' and greenhouse_observations is not None:
        raise ValueError('greenhouse_observations_not_valid_in_open_field')
    if (latitude is None) != (longitude is None):
        raise ValueError('coordinate_pair_required')

    try:
        readiness = get_rule2_readiness(environment=environment)
    except (ReadinessUnavailable, KeyError, ValueError) as exc:
        raise PreviewUnavailable('rule2_evidence_unavailable') from exc
    if readiness.get('status') != 'blocked_for_new_crops_pending_evidence' or readiness.get('new_recommendable_crops_activated') is not False:
        raise PreviewUnavailable('research_eligibility_changed')
    active = {row['crop_id'] for row in readiness['existing_v1_provisional']}
    blocked = {row['crop_id'] for row in readiness['research_candidates']}
    if active != {'tomato','cucumber'} or active & blocked or not (1 <= len(blocked) <= 8):
        raise PreviewUnavailable('unexpected_crop_capabilities')
    if crop is not None and crop not in active:
        raise CropNotActive('selected_crop_not_active_in_rule2')

    # Re-use the actual team's Rule1 + Rule2 path. No thresholds from M09B.
    try:
        result = evaluate_preplanting({
            'environment': environment, 'soil': soil, 'target_crop': crop,
            'soil_type': soil_type, 'growing_medium': growing_medium,
            'measurement_methods': measurement_methods or {},
            'greenhouse_observations': greenhouse_observations,
        })
    except ValueError:
        raise  # Input validation is a 422 and MUST NOT be converted to "approved".

    if result.get('safety',{}).get('ml_inference_performed') is not False or result.get('safety',{}).get('pump_command_sent') is not False:
        raise PreviewUnavailable('preplanting_safety_contract_changed')
    if result.get('results',{}).get('rule3',{}).get('evaluated') is not False or result.get('results',{}).get('rule4',{}).get('evaluated') is not False:
        raise PreviewUnavailable('control_branch_executed')
    evaluated = result['results']['rule2'].get('ranked_crops')
    if not isinstance(evaluated, list) or {r.get('crop_id') for r in evaluated} != ({crop} if crop else active):
        raise PreviewUnavailable('rule2_scope_mismatch')
    if any(r.get('crop_id') in blocked for r in evaluated):
        raise PreviewUnavailable('candidate_routed_to_rule2')

    # Fetch external weather independently; never score it into Rule2 without
    # crop/region/season/time-basis validated thresholds. Missing location is explicit.
    weather = weather_service.resolve(latitude, longitude, None)
    if not isinstance(weather,dict) or weather.get('weather_scored') is not False:
        raise PreviewUnavailable('weather_provenance_contract_changed')
    # Never expose a fabricated weather score, final planting permit, or a
    # cross-crop ranking over unapproved research candidates.
    return {
        'interface': 'm09d_preplant_existing_profiles_and_blocked_candidates_preview_v1',
        'scenario': scenario, 'environment': environment, 'crop': crop,
        'status': 'provisional_existing_profiles_only',
        'rule1_status': result['results']['rule1']['status'],
        'rule1_missing': result['results']['rule1'].get('missing',[]),
        'rule1_invalid': result['results']['rule1'].get('invalid',{}),
        'rule2_status': result['results']['rule2']['status'],
        'existing_profile_evaluations': evaluated,
        'existing_profile_count': len(evaluated),
        'blocked_research_candidates': [{
            'crop_id': row['crop_id'], 'status': row['state'],
            'missing_for_activation': row['missing_for_activation'],
            'can_recommend': False, 'score': None,
        } for row in readiness['research_candidates']],
        'blocked_candidate_count': len(blocked),
        'weather_context': weather,
        'weather_scored': False,
        'combined_suitability_score': None,
        'planting_clearance': {'authorized': False,
                               'reason': 'unverified_crop_profiles_and_weather_calibration'},
        'execution': {'rule1': 'evaluated', 'rule2': 'evaluated_on_existing_profiles',
                      'rule3': 'not_invoked_preplant', 'rule4': 'not_invoked_preplant',
                      'disease_model': 'not_invoked_preplant', 'rule5': 'not_invoked_preplant'},
        'safety': {'ml_inference_performed': False, 'hardware_used': False,
                   'physical_command_sent': False, 'simulation_command_sent': False,
                   'persistent_storage_modified': False},
        'limitations': [
            'Existing Rule2 profile evaluations are provisional and not field-validated.',
            'Eight FAO research candidates are explicitly blocked from Rule2.',
            'Weather is fetched as independent external context, not used to score planting suitability.',
            'No planting authorization, physical or simulated actuation is possible via this route.',
        ],
    }
