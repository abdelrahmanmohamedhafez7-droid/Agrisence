"""M11B: opt-in scoped image monitoring. Reuse the REAL V1.5 inference/Rule5 once.

The same WorkflowRequest/ScopeIn validator as M11A governs input. M11B never
constructs a disease label, treatment, sensor reading, weather or command.
"""
from __future__ import annotations
import os
from fastapi import APIRouter, HTTPException, Request, UploadFile, File, Form
from pydantic import ValidationError
from api.scoped_journey_m11a import JourneyBundleIn, _guard as m11a_guard
from api.scoped_v2 import scoped_store
from api.unified_workflow import monitor_with_optional_image
from services.scoped_climate import ScopedClimateError
from services.scoped_coordination import coordinate_scoped_preview
from services.scoped_journey_bundle_m11a import compose_journey_bundle

router = APIRouter(prefix='/api/v2/workflow/scoped', tags=['development-scoped-image-journey'])


def _guard(request: Request) -> None:
    m11a_guard(request)
    if os.getenv('AGRISENSE_ENABLE_M11B_DISEASE_BUNDLE') != '1':
        raise HTTPException(status_code=503,detail={'code':'m11b_disabled_by_default'})


@router.post('/decision-bundle-with-image',status_code=200)
async def scoped_image_decision_bundle(
        request: Request,
        request_json: str = Form(...),
        file: UploadFile = File(...)):
    _guard(request)
    try:
        p=JourneyBundleIn.model_validate_json(request_json)
    except (ValueError, ValidationError) as exc:
        raise HTTPException(status_code=422,detail={'code':'m11b_invalid_request'}) from exc
    w=p.workflow
    if w.scenario!='monitor_existing_crop':
        raise HTTPException(status_code=422,detail={'code':'m11b_only_monitor_existing_crop'})
    if w.crop not in ('cucumber','tomato'):
        raise HTTPException(status_code=422,detail={'code':'m11b_crop_model_unavailable'})
    if file is None or not file.filename:
        raise HTTPException(status_code=422,detail={'code':'m11b_image_required'})
    # The existing monitored multipart handler does crop registration checks,
    # a SINGLE existing weather resolution, real V1.5 image validation,
    # disease inference, Rule5 confidence/guidance and M04 decision trace.
    # Image is not parsed, written or preprocessed in M11B.
    workflow=await monitor_with_optional_image(request_json=w.model_dump_json(),file=file)
    m07=None;missing=None
    if p.include_scoped_climate:
        try:
            m07=coordinate_scoped_preview(scoped_store,p.scope.key(),
                stage=p.growth_stage,local_datetime=p.local_datetime,
                irrigation=p.irrigation.model_dump(mode='python') if p.irrigation else None)
        except ScopedClimateError as exc:
            if exc.code=='insufficient_scoped_readings': missing=exc.code
            else:raise HTTPException(status_code=exc.http_status,
                detail={'code':exc.code,'message':exc.message}) from exc
    try:
        return compose_journey_bundle(workflow,p.scope.model_dump(),
            scoped_m07=m07,climate_requested=p.include_scoped_climate,
            climate_missing=missing,disease_image_supplied=True)
    except ValueError as exc:
        raise HTTPException(status_code=422,detail={'code':str(exc)[:160]}) from exc
