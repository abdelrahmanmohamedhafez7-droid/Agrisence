"""M11A: opt-in local six-journey fusion using ACTUAL existing component routes.

Caller supplies exact five-part identity. V1 workflow executes only safe branches
and M07 scoped climate may be requested for an existing greenhouse crop. NEVER
invoke v1 global-buffer climate cycle on this scoped route.
"""
from __future__ import annotations
import os
from datetime import datetime
from typing import Literal
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, model_validator

from api.scoped_v2 import ScopeIn, ScopedIrrigationPreviewIn, _only_when_explicitly_enabled, scoped_store
from api.unified_workflow import WorkflowRequest, _result
from services.decision_fusion import with_decision_summary
from services.decision_policy_m08 import reconcile_workflow_v1
from services.scoped_climate import ScopedClimateError
from services.scoped_coordination import coordinate_scoped_preview
from services.scoped_journey_bundle_m11a import compose_journey_bundle

router=APIRouter(prefix='/api/v2/workflow/scoped',tags=['development-scoped-unified-journey'])

class JourneyBundleIn(BaseModel):
    model_config=ConfigDict(extra='forbid')
    scope:ScopeIn
    workflow:WorkflowRequest
    include_scoped_climate:bool=False
    growth_stage:str='vegetative'
    local_datetime:datetime|None=None
    irrigation:ScopedIrrigationPreviewIn|None=None

    @model_validator(mode='after')
    def coherent(self):
        w=self.workflow
        if w.run_climate_cycle or w.climate_context is not None:
            raise ValueError('m11a_disallows_legacy_global_buffer_climate')
        if w.disease_model_version is not None:
            raise ValueError('m11a_disease_requires_multipart_image_workflow')
        if (w.scenario=='recommend_crop' and self.scope.crop_id!='discovery') or (
            w.scenario!='recommend_crop' and self.scope.crop_id!=w.crop):
            raise ValueError('m11a_scope_crop_mismatch')
        if self.include_scoped_climate:
            if w.environment!='greenhouse' or w.scenario!='monitor_existing_crop':
                raise ValueError('m11a_scoped_climate_only_existing_greenhouse')
            if self.local_datetime is None or self.local_datetime.tzinfo is None or self.local_datetime.utcoffset() is None:
                raise ValueError('m11a_local_datetime_with_timezone_required')
        elif self.irrigation is not None or self.local_datetime is not None:
            raise ValueError('m11a_no_climate_context_without_explicit_request')
        if self.irrigation is not None and self.irrigation.scope != self.scope:
            raise ValueError('m11a_irrigation_scope_mismatch')
        return self


def _guard(request:Request)->None:
    _only_when_explicitly_enabled(request)
    if os.getenv('AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE')!='1':
        raise HTTPException(status_code=503,detail={'code':'m11a_disabled_by_default'})


@router.post('/decision-bundle',status_code=200)
def scoped_journey_bundle(payload:JourneyBundleIn,request:Request):
    _guard(request)
    w=payload.workflow
    try:
        # Executes real existing Rule1/2 and weather-service once. Global v1
        # climate and image inference cannot run: explicitly prohibited above.
        v1=with_decision_summary(_result(w))
        m07=None;missing=None
        if payload.include_scoped_climate:
            try:
                m07=coordinate_scoped_preview(scoped_store,payload.scope.key(),
                    stage=payload.growth_stage,local_datetime=payload.local_datetime,
                    irrigation=payload.irrigation.model_dump(mode='python') if payload.irrigation else None)
            except ScopedClimateError as exc:
                if exc.code=='insufficient_scoped_readings':
                    missing=exc.code
                else:
                    raise HTTPException(status_code=exc.http_status,detail={'code':exc.code,'message':exc.message}) from exc
        return compose_journey_bundle(v1,payload.scope.model_dump(),scoped_m07=m07,
                                      climate_requested=payload.include_scoped_climate,
                                      climate_missing=missing)
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=422,detail={'code':str(exc)[:160]}) from exc
    except Exception as exc:
        # Never surface internal model paths / DB keys / stack traces.
        raise HTTPException(status_code=503,detail={'code':'m11a_evidence_unavailable'}) from exc
