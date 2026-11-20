"""Local-only, opt-in, read-only M09A candidate crop discovery API."""
from __future__ import annotations
import os
from fastapi import APIRouter, HTTPException, Request
from services.crop_catalog_m09 import get_catalog, CatalogUnavailable

router=APIRouter(prefix='/api/v2/catalog', tags=['Crop Catalog Research Preview'])

def _guard(request: Request) -> None:
    if os.getenv('AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW') != '1':
        raise HTTPException(status_code=503, detail={'code':'m09a_disabled_by_default'})
    host=request.client.host if request.client else ''
    if host not in {'127.0.0.1','::1','testclient'}:
        raise HTTPException(status_code=403, detail={'code':'m09a_loopback_only'})

def _safe_get(environment: str | None):
    if environment is not None and environment not in ('open_field','greenhouse'):
        raise HTTPException(status_code=422, detail={'code':'invalid_environment'})
    try:
        return get_catalog(environment=environment)
    except CatalogUnavailable as exc:
        # No local filesystem paths or active profile values in error output.
        raise HTTPException(status_code=503,detail={'code':'m09a_catalog_unavailable'}) from exc

@router.get('/crops')
def list_research_crops(request:Request, environment: str | None=None):
    _guard(request)
    return _safe_get(environment)

@router.get('/crops/{crop_id}')
def get_research_crop(crop_id: str,request:Request,environment: str | None=None):
    _guard(request)
    if len(crop_id)>64 or not crop_id.isascii() or not crop_id.replace('_','').isalnum():
        raise HTTPException(status_code=404,detail={'code':'crop_not_found'})
    catalog=_safe_get(environment)
    for row in catalog['crops']:
        if row['crop_id']==crop_id:
            return {'interface':catalog['interface'],'crop':row,'limitations':catalog['limitations']}
    raise HTTPException(status_code=404,detail={'code':'crop_not_found'})


# M09B: source-backed research sheets, separate from eligibility and Rule2.
@router.get('/research/requirements')
def list_source_requirements(request: Request):
    _guard(request)  # identical local-only M09A access boundary
    from services.crop_requirements_m09b import get_requirements, EvidenceUnavailable
    try:
        return get_requirements()
    except EvidenceUnavailable as exc:
        raise HTTPException(status_code=503,detail={'code':'m09b_evidence_unavailable'}) from exc

@router.get('/research/requirements/{crop_id}')
def get_source_requirements(crop_id: str, request: Request):
    _guard(request)
    from services.crop_requirements_m09b import get_requirements, EvidenceUnavailable
    try:
        return get_requirements(crop_id)
    except KeyError as exc:
        raise HTTPException(status_code=404,detail={'code':'crop_not_found'}) from exc
    except EvidenceUnavailable as exc:
        raise HTTPException(status_code=503,detail={'code':'m09b_evidence_unavailable'}) from exc

# M09C: documented compatibility boundary between research data and Rule2.
@router.get('/research/rule2-readiness')
def get_rule2_readiness_preview(request: Request, environment: str | None = None):
    _guard(request)  # M09A local-only + explicit opt-in
    if environment is not None and environment not in ('open_field', 'greenhouse'):
        raise HTTPException(status_code=422, detail={'code': 'invalid_environment'})
    from services.crop_rule2_readiness_m09c import get_rule2_readiness, ReadinessUnavailable
    try:
        return get_rule2_readiness(environment=environment)
    except ReadinessUnavailable as exc:
        raise HTTPException(status_code=503, detail={'code': 'm09c_readiness_unavailable'}) from exc

# M09D: real existing-profile Rule1/Rule2 execution + blocked candidate report.
# Research-only routes remain default OFF and loopback-only.
from typing import Any, Literal
from math import isfinite
from pydantic import BaseModel, ConfigDict, Field, model_validator


class M09DPreplantRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    environment: Literal['open_field','greenhouse']
    scenario: Literal['recommend_crop','plant_selected_crop']
    crop: str | None = None
    soil: dict[str, Any]
    soil_type: str | None = None
    growing_medium: str | None = None
    measurement_methods: dict[str,str] = Field(default_factory=dict)
    greenhouse_observations: dict[str,Any] | None = None
    latitude: float | None = None
    longitude: float | None = None

    @model_validator(mode='after')
    def validate_preplant(self):
        if self.scenario == 'recommend_crop' and self.crop is not None:
            raise ValueError('recommend_crop cannot select crop')
        if self.scenario == 'plant_selected_crop' and (not isinstance(self.crop, str) or not self.crop.strip()):
            raise ValueError('selected crop required')
        if self.environment == 'open_field' and self.greenhouse_observations is not None:
            raise ValueError('greenhouse observations cannot be used in open field')
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError('latitude and longitude must be supplied together')
        if self.latitude is not None and (not isfinite(self.latitude) or not isfinite(self.longitude)
                                          or not (-90 <= self.latitude <= 90) or not (-180 <= self.longitude <= 180)):
            raise ValueError('latitude/longitude outside geographic bounds')
        return self


@router.post('/research/preplant-candidate-preview')
def run_m09d_preplant_candidate_preview(request: Request, payload: M09DPreplantRequest):
    _guard(request)
    from services.preplant_candidate_m09d import preplant_candidate_preview, CropNotActive, PreviewUnavailable
    try:
        return preplant_candidate_preview(**payload.model_dump())
    except CropNotActive as exc:
        raise HTTPException(status_code=422,detail={'code':'m09d_crop_not_active_in_rule2'}) from exc
    except PreviewUnavailable as exc:
        raise HTTPException(status_code=503,detail={'code':'m09d_preview_unavailable'}) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422,detail={'code':'m09d_invalid_input'}) from exc

# M09E: read-only comparison matrix with a strict independent-review ranking gate.
@router.post('/research/preplant-comparison-preview')
def run_m09e_preplant_comparison_preview(request: Request, payload: M09DPreplantRequest):
    _guard(request)
    from services.crop_comparison_m09e import preplant_comparison_preview, ComparisonUnavailable
    from services.preplant_candidate_m09d import CropNotActive, PreviewUnavailable
    try:
        return preplant_comparison_preview(**payload.model_dump())
    except CropNotActive as exc:
        raise HTTPException(status_code=422, detail={'code':'m09e_selected_crop_not_active'}) from exc
    except (ComparisonUnavailable, PreviewUnavailable) as exc:
        raise HTTPException(status_code=503, detail={'code':'m09e_comparison_unavailable'}) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail={'code':'m09e_invalid_input'}) from exc
