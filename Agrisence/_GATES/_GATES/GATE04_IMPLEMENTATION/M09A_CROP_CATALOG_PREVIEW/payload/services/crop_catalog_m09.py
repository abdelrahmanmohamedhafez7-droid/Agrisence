"""Read-only candidate catalog; DO NOT use these rows as Rule2 crop profiles.

A candidate is not eligible for agronomic scoring, planting decisions, or
model/irrigation execution. Active legacy capabilities are drawn from the
existing dynamic profiles at request time rather than inferred from candidates.
"""
from __future__ import annotations
import json
import re
from pathlib import Path
from typing import Any

BASE = Path(__file__).resolve().parents[1]
CATALOG = BASE / 'config' / 'crop_catalog_m09_candidates.json'
PROFILES = BASE / 'config' / 'profiles_dynamic_draft.json'
_ID = re.compile(r'^[a-z][a-z0-9_]{1,63}$')
_ALLOWED_ENV = {'open_field', 'greenhouse'}
_BASE_REFS = {'fao_ecocrop','fao_calendar'}
_FORBIDDEN_CANDIDATE_KEYS = {'score','score_pct','thresholds','measurements','pH','ph','ec','npk','temperature','rainfall','season','can_select','can_recommend','enabled','approved','has_disease_model','has_climate_model','has_irrigation_profile'}

class CatalogUnavailable(ValueError):
    pass

def _load_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise CatalogUnavailable('catalog_source_unavailable') from exc
    if not isinstance(data, dict):
        raise CatalogUnavailable('catalog_invalid_root')
    return data

def _registry(path: Path) -> dict:
    data = _load_json(path)
    if data.get('schema_version') != 'm09a-research-candidates-v1' or data.get('status') != 'research_only_not_eligible_for_suitability_scoring':
        raise CatalogUnavailable('catalog_schema_or_status_invalid')
    refs = data.get('references')
    entries = data.get('candidates')
    if not isinstance(refs, dict) or not isinstance(entries, list) or len(entries) < 3:
        raise CatalogUnavailable('catalog_structure_invalid')
    for key, ref in refs.items():
        if not isinstance(key,str) or not isinstance(ref,dict) or not all(isinstance(ref.get(x),str) and ref[x].strip() for x in ('url','title','publisher','scope')) or ref.get('agronomic_thresholds_approved') is not False:
            raise CatalogUnavailable('catalog_reference_invalid')
        if not ref['url'].startswith('https://'):
            raise CatalogUnavailable('catalog_reference_url_invalid')
    if not _BASE_REFS <= set(refs):
        raise CatalogUnavailable('catalog_research_references_missing')
    ids=set()
    for x in entries:
        if not isinstance(x,dict) or set(x) != {'crop_id','name_en','name_ar','potential_environments_for_research','basis_refs'}:
            raise CatalogUnavailable('candidate_fields_invalid')
        if set(x) & _FORBIDDEN_CANDIDATE_KEYS:
            raise CatalogUnavailable('candidate_has_unauthorized_scoring_fields')
        crop_id=x['crop_id']
        if not isinstance(crop_id,str) or not _ID.fullmatch(crop_id) or crop_id in ids or crop_id in {'tomato','cucumber'}:
            raise CatalogUnavailable('candidate_id_invalid_or_duplicate')
        ids.add(crop_id)
        if any(not isinstance(x[z],str) or not x[z].strip() for z in ('name_en','name_ar')):
            raise CatalogUnavailable('candidate_names_invalid')
        env=x['potential_environments_for_research']
        basis=x['basis_refs']
        if not isinstance(env,list) or not env or not all(isinstance(v,str) for v in env) or len(set(env)) != len(env) or not set(env) <= _ALLOWED_ENV:
            raise CatalogUnavailable('candidate_environment_invalid')
        if not isinstance(basis,list) or not basis or not all(isinstance(v,str) for v in basis) or len(set(basis)) != len(basis) or not set(basis) <= set(refs):
            raise CatalogUnavailable('candidate_source_missing')
    return data

def _profiles(path: Path) -> dict:
    data=_load_json(path)
    crops=data.get('crops')
    if not isinstance(crops,dict):
        raise CatalogUnavailable('active_profiles_unavailable')
    # We never assess scientific correctness from structural validity.
    from rules.profile_validator import validate_profiles
    report=validate_profiles(data)
    if not report.get('valid'):
        raise CatalogUnavailable('active_profiles_failed_validation')
    return crops

def get_catalog(*, environment: str | None=None, catalog_path: Path | None=None,
                profile_path: Path | None=None) -> dict[str,Any]:
    if environment is not None and environment not in _ALLOWED_ENV:
        raise ValueError('invalid_environment')
    source=_registry(catalog_path or CATALOG)
    active=_profiles(profile_path or PROFILES)
    rows=[]
    research_ids={item['crop_id'] for item in source['candidates']}
    if set(active) & research_ids:
        # The legacy V1 API has independent profile-management operations.
        # Never claim that a catalog preview can override their authorization.
        raise CatalogUnavailable('candidate_profile_collision_requires_lifecycle_review')
    for crop_id in sorted(active):
        profile=active[crop_id]
        if not isinstance(profile,dict):
            raise CatalogUnavailable('invalid_active_profile')
        metadata=profile.get('metadata',{})
        envs=profile.get('supported_environments',[])
        if not isinstance(metadata,dict) or not isinstance(envs,list):
            raise CatalogUnavailable('invalid_active_metadata')
        enabled=metadata.get('enabled') is True
        valid_envs=[x for x in envs if x in _ALLOWED_ENV]
        if environment is not None and environment not in valid_envs:
            continue
        flag=enabled and (environment is None or environment in valid_envs)
        rows.append({
            'crop_id':crop_id,'name_en':metadata.get('display_name',crop_id),
            'name_ar':None,'record_kind':'existing_profile',
            'profile_status':metadata.get('data_status','unspecified'),
            'review_status':'existing_provisional_advisory_not_field_approved',
            'supported_environments':valid_envs,'research_environments':[],
            'can_select_v1':flag,'can_recommend_v1':flag,
            'model_capabilities_verified_by_catalog':False,
            'has_disease_model':None,'has_climate_model':None,'has_irrigation_profile':None,
            'candidate_source_ids':[], 'scoring_policy':'existing_rule2_unverified_advisory_only',
        })
    for item in source['candidates']:
        envs=item['potential_environments_for_research']
        if environment is not None and environment not in envs:
            continue
        rows.append({
            'crop_id':item['crop_id'],'name_en':item['name_en'],'name_ar':item['name_ar'],
            'record_kind':'research_candidate','profile_status':'not_implemented',
            'review_status':'requires_crop_specific_parameters_and_egyptian_agronomic_review',
            'supported_environments':[], 'research_environments':list(envs),
            'can_select_v1':False,'can_recommend_v1':False,
            'model_capabilities_verified_by_catalog':False,
            'has_disease_model':False,'has_climate_model':False,'has_irrigation_profile':False,
            'candidate_source_ids':list(item['basis_refs']),
            'scoring_policy':'not_scored',
        })
    return {
        'interface':'m09a_crop_catalog_research_preview_v2', 'status':'research_catalog_not_agronomic_approval',
        'environment':environment,'active_profile_count':sum(x['record_kind']=='existing_profile' for x in rows),
        'research_candidate_count':sum(x['record_kind']=='research_candidate' for x in rows),
        'crops':rows,
        'references':source['references'],
        'limitations':[
            'Research candidates are NOT enabled for Rule2 ranking, planting, monitoring, or hardware.',
            'Existing profile suitability scores are provisional, not planting clearance.',
            'No climate/disease model capability readiness probe is performed by this catalog.',
            'Crop-specific numeric ranges, seasons and methods require separate sourced review.',
        ],
        'hardware_command_sent':False,'model_inference_performed':False,
    }
