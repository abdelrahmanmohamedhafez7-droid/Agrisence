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
