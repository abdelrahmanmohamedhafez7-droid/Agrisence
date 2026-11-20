"""M09E: defensible multi-crop comparison boundary for preplant workflows.

Production path is ALWAYS UNRANKED until a trusted profile release with a
separate agronomic approval flow exists. Incoming HTTP requests cannot supply
an approval or fabricate a profile. The deterministic 3-crop ranking helper is
used solely by isolated contract tests, not by this development API.
"""
from __future__ import annotations

from datetime import datetime, timezone
from math import isfinite
from typing import Mapping

from services.preplant_candidate_m09d import preplant_candidate_preview, PreviewUnavailable


class ComparisonUnavailable(ValueError):
    """Fail-closed on inconsistent upstream preview or evaluation data."""


def _verified_comparable_ranking(assessments: list[dict], trusted_approvals: Mapping[str, dict],
                                 environment: str) -> list[dict]:
    """Pure contract helper; test with synthetic approved fixtures only.

    This cannot grant planting permission. The HTTP preview never passes a
    trusted approvals registry. A future release may use it only after separate
    registry signature, profile validation, and agronomic review gates.
    """
    if environment not in ('open_field', 'greenhouse') or not isinstance(assessments, list) or len(assessments) < 2:
        raise ComparisonUnavailable('invalid_comparison_cohort')
    if not isinstance(trusted_approvals, Mapping):
        raise ComparisonUnavailable('trusted_review_registry_required')
    ids = []
    schema = None
    table = []
    for row in assessments:
        if not isinstance(row, dict):
            raise ComparisonUnavailable('invalid_assessment')
        crop_id = row.get('crop_id')
        if not isinstance(crop_id, str) or not crop_id or crop_id in ids:
            raise ComparisonUnavailable('duplicate_or_invalid_crop')
        ids.append(crop_id)
        approved = trusted_approvals.get(crop_id)
        if not isinstance(approved, dict) or approved.get('approved') is not True:
            raise ComparisonUnavailable('missing_independent_agronomic_approval')
        if (approved.get('crop_id') != crop_id or approved.get('environment') != environment
                or not isinstance(approved.get('reviewer'), str) or not approved.get('reviewer')
                or not isinstance(approved.get('source_ids'), list) or not approved['source_ids']
                or any(not isinstance(x, str) or not x for x in approved['source_ids'])):
            raise ComparisonUnavailable('review_scope_or_provenance_missing')
        approved_at = approved.get('approved_at')
        try:
            stamp = datetime.fromisoformat(approved_at.replace('Z', '+00:00'))
            if stamp.tzinfo is None or stamp > datetime.now(timezone.utc):
                raise ValueError('invalid timestamp')
        except (AttributeError, ValueError, TypeError):
            raise ComparisonUnavailable('review_timestamp_invalid') from None
        if (row.get('status') not in ('suitable_per_available', 'needs_adjustment')
                or row.get('score_basis') != 'all_configured_criteria'
                or row.get('coverage_pct') != 100.0):
            raise ComparisonUnavailable('partial_or_unverified_rule2_assessment')
        criteria = row.get('criteria')
        methods = approved.get('criterion_schema')
        if not isinstance(criteria, dict) or len(criteria) < 2 or not isinstance(methods, dict):
            raise ComparisonUnavailable('criteria_or_methods_missing')
        if set(criteria) != set(methods):
            raise ComparisonUnavailable('criterion_method_mapping_mismatch')
        normalized_schema = []
        for key in sorted(criteria):
            outcome = criteria[key]
            meta = methods[key]
            if (not isinstance(outcome, dict) or outcome.get('status') not in
                ('suitable_per_available', 'needs_adjustment') or not isinstance(meta, dict)
                or not isinstance(meta.get('unit'), str) or not meta.get('unit')
                or not isinstance(meta.get('method'), str) or not meta.get('method')):
                raise ComparisonUnavailable('criterion_evidence_missing')
            if outcome.get('unit') != meta['unit']:
                raise ComparisonUnavailable('criterion_unit_mismatch')
            normalized_schema.append((key, meta['unit'], meta['method']))
        normalized_schema = tuple(normalized_schema)
        if schema is not None and normalized_schema != schema:
            raise ComparisonUnavailable('cross_crop_non_comparable_methods')
        schema = normalized_schema
        score = row.get('score')
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not isfinite(score):
            raise ComparisonUnavailable('numeric_score_unavailable')
        calculated = round(100 * sum(c['status'] == 'suitable_per_available' for c in criteria.values()) / len(criteria), 1)
        if not (0 <= score <= 100) or abs(score - calculated) > 0.051:
            raise ComparisonUnavailable('untrusted_or_inconsistent_score')
        table.append({'crop_id': crop_id, 'score': calculated, 'coverage_pct': 100.0})
    table.sort(key=lambda r: (-r['score'], r['crop_id']))
    last_score = None
    rank = 0
    for i, row in enumerate(table):
        if last_score != row['score']:
            rank = i + 1
        row['rank'] = rank
        last_score = row['score']
    return table


def preplant_comparison_preview(**kwargs) -> dict:
    """Expose actual existing-profile assessments, but NO new score/rank or permit."""
    base = preplant_candidate_preview(**kwargs)
    if (base.get('interface') != 'm09d_preplant_existing_profiles_and_blocked_candidates_preview_v1'
            or base.get('status') != 'provisional_existing_profiles_only'
            or base.get('planting_clearance', {}).get('authorized') is not False
            or base.get('weather_scored') is not False
            or base.get('combined_suitability_score') is not None):
        raise ComparisonUnavailable('m09d_safety_or_provenance_contract_changed')
    rows = base.get('existing_profile_evaluations')
    blocked = base.get('blocked_research_candidates')
    if not isinstance(rows, list) or not isinstance(blocked, list) or len(rows) not in (1, 2):
        raise ComparisonUnavailable('unexpected_existing_cohort')
    expected = {'tomato', 'cucumber'} if base['scenario'] == 'recommend_crop' else {base['crop']}
    if {r.get('crop_id') for r in rows if isinstance(r, dict)} != expected:
        raise ComparisonUnavailable('upstream_cohort_changed')
    if (len(blocked) != base.get('blocked_candidate_count')
            or any(not isinstance(x, dict) or x.get('can_recommend') is not False or x.get('score') is not None
                   for x in blocked)):
        raise ComparisonUnavailable('research_crop_promoted_or_inconsistent')
    if any(base.get('safety', {}).values()):
        raise ComparisonUnavailable('unsafe_upstream_preview')
    display_rows = []
    for row in rows:
        if not isinstance(row.get('criteria'), dict):
            raise ComparisonUnavailable('invalid_existing_profile_criteria')
        display_rows.append({
            'crop_id': row['crop_id'], 'assessment_status': row.get('status'),
            'coverage_pct': row.get('coverage_pct'),
            'provisional_rule2_partial_score': row.get('partial_score'),
            'scientifically_validated_score': None, 'planting_rank': None,
            'criteria': row['criteria'],
            'limitations': row.get('limitations', []),
        })
    display_rows.sort(key=lambda x:x['crop_id'])  # UI display order, not rank
    return {
        'interface': 'm09e_preplant_comparability_and_rank_gate_preview_v1',
        'environment': base['environment'], 'scenario': base['scenario'], 'crop': base['crop'],
        'status': 'provisional_unranked_pending_review',
        'existing_profile_count': len(display_rows),
        'existing_profile_comparison': display_rows,
        'blocked_research_candidates': blocked,
        'blocked_candidate_count': len(blocked),
        'scientifically_validated_ranking': [],
        'ranked_crop_count': 0,
        'production_multi_crop_ranking_implemented': False,
        'weather_context': base['weather_context'],
        'weather_scored': False,
        'combined_suitability_score': None,
        'planting_clearance': {'authorized': False, 'reason': 'agronomic_profiles_not_approved'},
        'next_review_requirements': [
            'For each new crop: Egypt region, season and cultivar evidence',
            'Soil pH and EC measurement method, unit, calibration and crop-specific ranges',
            'Same comparable criteria and coverage for all candidates in ranking cohort',
            'External weather time-window alignment and validated response policy',
            'Independent agronomic approval and signed versioned release before scoring',
        ],
        'safety': {'hardware_used': False, 'physical_command_sent': False,
                   'simulation_command_sent': False, 'persistent_storage_modified': False,
                   'model_inference_performed': False},
        'limitations': ['Comparing provisional Rule2 observations is not a field-validated ranking.',
                        'All existing display rows have null planting_rank and scientifically_validated_score.',
                        'FAO research candidates are blocked and cannot join live Rule2 scoring.',
                        'The internal 3-crop ranking contract is tested only with synthetic fixtures.',
                        'No planting permission or device action is possible.'],
    }
