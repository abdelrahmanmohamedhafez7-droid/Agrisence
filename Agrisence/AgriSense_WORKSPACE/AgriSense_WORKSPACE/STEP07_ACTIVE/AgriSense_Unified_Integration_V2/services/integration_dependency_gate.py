"""Fail-closed model removal/disable guard for unified active workflows.

This is applied at the public API boundary. The upstream CropModelRouter CRUD
also remains available to local offline tools and tests. For controlled model
upgrades, deploy candidate profiles/variants in a staging release, preflight,
then activate; do not hot-swap a pipeline used by an enabled crop workflow.
"""
from __future__ import annotations

from services.profile_service import ProfileService
from models.crop_model_router import CropModelRouter


def _active_profile(crop: str, profile_service: ProfileService | None = None) -> bool:
    p = (profile_service or ProfileService())
    try:profile=p.get_crop(crop)
    except KeyError:return False
    return profile.get('metadata',{}).get('enabled',True) is True


def check_model_change(crop: str, operation: str, new_spec: dict|None=None,
                       profile_service: ProfileService|None=None,
                       router: CropModelRouter|None=None) -> dict:
    """Check against currently enabled crop workflows, no side effects."""
    if operation not in ('delete','upsert'):
        raise ValueError('Unsupported model operation')
    profile_active = _active_profile(crop, profile_service)
    blocked = []
    if profile_active:
        if operation == 'delete':
            blocked.append('crop_profile_enabled_for_workflow')
        elif not isinstance(new_spec,dict) or new_spec.get('enabled',True) is not True:
            blocked.append('enabled_crop_requires_enabled_climate_model')
        else:
            existing = (router or CropModelRouter())._registry['crops'].get(crop)
            if existing and existing.get('pipeline')!=new_spec.get('pipeline'):
                blocked.append('active_crop_pipeline_replacement_needs_staged_release_preflight')
    return {'crop':crop,'operation':operation,'active_crop_profile':profile_active,
            'dependencies':blocked, 'allowed':not blocked,
            'required_action':'Disable or migrate the dependent crop workflow via reviewed staging and rollback first' if blocked else None}


def check_profile_change(crop: str, operation: str, new_profile: dict|None=None,
                         profile_service: ProfileService|None=None,
                         router: CropModelRouter|None=None) -> dict:
    """Fail closed for removal/disabling of a crop used by live V1 workflows.

    Threshold/profile improvements are allowed after existing profile-schema
    validation, but disabling an active tomato/cucumber workflow needs a
    separately reviewed workflow migration, not a standalone HTTP request.
    """
    if operation not in ('delete','upsert'):
        raise ValueError('Unsupported crop profile operation')
    from services.workflow_graph import CROPS
    crop_registry=(router or CropModelRouter())._registry
    model_enabled=bool(crop_registry.get('crops',{}).get(crop,{}).get('enabled',False))
    is_v1_crop=crop in CROPS
    protected=is_v1_crop or model_enabled
    blocked=[]
    if protected:
        if operation=='delete':
            blocked.append('crop_required_by_active_workflow')
        elif not isinstance(new_profile,dict) or new_profile.get('metadata',{}).get('enabled',True) is not True:
            blocked.append('active_workflow_crop_profile_cannot_be_disabled')
    return {'crop':crop,'operation':operation,'active_workflow_dependency':protected,
            'dependencies':blocked,'allowed':not blocked,
            'required_action':'Staged workflow migration and rollback are required before disabling/removing this crop' if blocked else None}
