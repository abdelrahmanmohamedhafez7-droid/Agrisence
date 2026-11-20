"""Guarded explicit checkpoint of server-generated M11A/M11B advisory decisions.

This local development API does not accept untrusted client-provided Decision
Bundles. It computes the result using the existing routes once, then persists
only a strict non-executable summary. Nothing happens on ordinary M11A/B calls.
"""
from __future__ import annotations

import os
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from api.scoped_journey_m11a import JourneyBundleIn, _guard as journey_guard, scoped_journey_bundle
from api.scoped_journey_disease_m11b import _guard as disease_guard, scoped_image_decision_bundle
from api.scoped_v2 import ScopeIn
from services.decision_history_m11c import (
    DecisionHistoryRejected,safe_db_path,record_advisory,query_advisories,
)

router = APIRouter(prefix='/api/v2/history/scoped/decisions', tags=['development-advisory-decision-history'])


class RecordIn(BaseModel):
    model_config=ConfigDict(extra='forbid')
    event_id:str=Field(min_length=1,max_length=64,pattern=r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
    journey:JourneyBundleIn


class QueryIn(BaseModel):
    model_config=ConfigDict(extra='forbid')
    scope:ScopeIn
    limit:int=Field(default=20,ge=1,le=50,strict=True)


def _guard(request:Request) -> None:
    journey_guard(request)
    if os.getenv('AGRISENSE_ENABLE_M11C_DECISION_HISTORY') != '1':
        raise HTTPException(status_code=503,detail={'code':'m11c_disabled_by_default'})


def _db():
    return safe_db_path(os.getenv('AGRISENSE_M11C_DB_PATH'))


def _save(event_id:str,bundle:dict):
    try:
        return record_advisory(_db(),event_id,bundle)
    except DecisionHistoryRejected as exc:
        raise HTTPException(status_code=exc.http_status,detail={'code':exc.code}) from exc


@router.post('/record',status_code=200)
def record_json(payload:RecordIn,request:Request):
    _guard(request)
    bundle=scoped_journey_bundle(payload.journey,request)
    return _save(payload.event_id,bundle)


@router.post('/record-with-image',status_code=200)
async def record_with_image(request:Request,request_json:str=Form(...),file:UploadFile=File(...)):
    _guard(request)
    disease_guard(request)
    try:
        p=RecordIn.model_validate_json(request_json)
    except (ValueError,ValidationError) as exc:
        raise HTTPException(status_code=422,detail={'code':'m11c_invalid_request'}) from exc
    bundle=await scoped_image_decision_bundle(request,p.journey.model_dump_json(),file)
    return _save(p.event_id,bundle)


@router.post('/query',status_code=200)
def query(payload:QueryIn,request:Request):
    _guard(request)
    try:
        return query_advisories(_db(),payload.scope.model_dump(),payload.limit)
    except DecisionHistoryRejected as exc:
        raise HTTPException(status_code=exc.http_status,detail={'code':exc.code}) from exc
