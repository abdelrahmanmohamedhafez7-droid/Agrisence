"""M09C: fail-closed readiness checklist bridging M09A/M09B to Rule2 contracts.

Read-only. No research numeric values are converted into live Rule2 thresholds.
Does not execute Rule2, enable crops, call ML, fetch weather, or actuate hardware.
"""
from __future__ import annotations

from services.crop_catalog_m09 import get_catalog, CatalogUnavailable
from services.crop_requirements_m09b import get_requirements, EvidenceUnavailable
from rules.profile_validator import validate_profile_file
from services.crop_catalog_m09 import PROFILES


class ReadinessUnavailable(ValueError):
    """Inconsistent upstream catalog or profile evidence; refuse to claim readiness."""


def get_rule2_readiness(*, environment: str | None = None) -> dict:
    if environment not in (None, 'open_field', 'greenhouse'):
        raise ValueError('invalid_environment')
    try:
        catalog = get_catalog(environment=environment)
        research = get_requirements()
        validation = validate_profile_file(PROFILES)
    except (CatalogUnavailable, EvidenceUnavailable, OSError, KeyError, ValueError) as exc:
        raise ReadinessUnavailable('readiness_source_unavailable') from exc
    if validation.get('valid') is not True:
        raise ReadinessUnavailable('existing_rule2_profiles_invalid')
    if catalog.get('status') != 'research_catalog_not_agronomic_approval' or research.get('status') != 'research_only_not_validated_for_egypt':
        raise ReadinessUnavailable('upstream_research_status_changed')
    if research.get('new_recommendable_crops_activated') is not False or research.get('score') is not None:
        raise ReadinessUnavailable('research_must_not_be_scored')
    data = research.get('crops', {})
    if not isinstance(data, dict) or len(data) != 8:
        raise ReadinessUnavailable('unexpected_research_crop_set')
    ready_legacy = []
    research_rows = []
    for row in catalog.get('crops', []):
        crop_id = row.get('crop_id')
        if row.get('record_kind') == 'existing_profile':
            if crop_id not in {'tomato', 'cucumber'}:
                raise ReadinessUnavailable('unexpected_enabled_crop_profile')
            if row.get('can_recommend_v1') is not True or row.get('can_select_v1') is not True:
                raise ReadinessUnavailable('existing_crop_disabled_or_inconsistent')
            ready_legacy.append({'crop_id': crop_id, 'state': 'existing_v1_provisional_only',
                                 'rule2_contract': 'existing_profile_evaluation',
                                 'field_validated': False})
        elif row.get('record_kind') == 'research_candidate':
            if crop_id not in data or row.get('can_recommend_v1') is not False or row.get('can_select_v1') is not False:
                raise ReadinessUnavailable('candidate_promotion_or_id_mismatch')
            record = data[crop_id]
            if (record.get('rule2_scoring_enabled') is not False
                    or record.get('can_recommend') is not False
                    or record.get('crop_specific_approval') is not False):
                raise ReadinessUnavailable('candidate_promotion_forbidden')
            req = record['requirements']
            if (req['rainfall'].get('time_basis') != 'annual'
                    or req['temperature'].get('time_basis') != 'not_specified'
                    or req['soil_ph'].get('measurement_method') != 'not_specified'):
                raise ReadinessUnavailable('unsupported_weather_or_sensor_mapping')
            research_rows.append({
                'crop_id': crop_id,
                'state': 'blocked_pending_egypt_and_measurement_review',
                'can_recommend': False, 'can_select': False,
                'rule2_scoring_enabled': False, 'rule2_score': None,
                'source_url': record['datasheet_url'],
                'missing_for_activation': list(record['missing_for_egypt_activation']),
                'blockers': [
                    'egypt_region_season_cultivar_not_reviewed',
                    'soil_ph_method_not_mapped',
                    'soil_ec_and_nutrient_measurement_profile_missing',
                    'weather_time_basis_not_comparable_to_forecast',
                    'agronomic_reviewer_approval_missing',
                ],
            })
        else:
            raise ReadinessUnavailable('unknown_catalog_record_kind')
    expected_ids = {i for i, r in data.items() if environment is None or
                    environment in next((x.get('research_environments', []) for x in catalog['crops'] if x.get('crop_id') == i), [])}
    if {x['crop_id'] for x in research_rows} != expected_ids:
        raise ReadinessUnavailable('research_set_filtered_inconsistently')
    if environment is None and {x['crop_id'] for x in ready_legacy} != {'tomato', 'cucumber'}:
        raise ReadinessUnavailable('legacy_profiles_missing')
    return {
        'interface': 'm09c_rule2_research_readiness_preview_v1',
        'environment': environment,
        'status': 'blocked_for_new_crops_pending_evidence',
        'existing_v1_provisional': sorted(ready_legacy, key=lambda x: x['crop_id']),
        'research_candidates': sorted(research_rows, key=lambda x: x['crop_id']),
        'existing_profile_count': len(ready_legacy),
        'blocked_candidate_count': len(research_rows),
        'new_recommendable_crops_activated': False,
        'scoring_or_inference_performed': False,
        'weather_api_called': False,
        'physical_command_sent': False,
        'simulation_command_sent': False,
        'rule2_integration_policy': 'DO_NOT_IMPORT_M09B_NUMERIC_RESEARCH_INTO_RULE2; configure validated crop+environment+season+method-specific profiles through separately tested lifecycle change',
        'limitations': [
            'M09C is a readiness checklist, not a new suitability score or multi-crop release.',
            'Existing tomato/cucumber profiles remain provisional and are not field-validated.',
            'Annual rainfall and unspecified-temperature-timescale research cannot be compared to short forecasts.',
            'No new Rule2 crop is activated until Egyptian context, methods, reference records and human review are verified.',
        ],
    }
