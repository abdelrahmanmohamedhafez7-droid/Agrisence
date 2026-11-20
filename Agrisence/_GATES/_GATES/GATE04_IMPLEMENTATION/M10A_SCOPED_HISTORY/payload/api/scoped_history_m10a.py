"""Opt-in loopback-only, metadata-only persistent scoped snapshot history (M10A)."""
from __future__ import annotations
import os
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from api.scoped_v2 import ScopeIn, scoped_store, _only_when_explicitly_enabled
from services.scoped_history_m10a import HistoryRejected, safe_db_path, save_checkpoint, query_checkpoints

router = APIRouter(prefix='/api/v2/history/scoped', tags=['development-scoped-history'])

class HistoryCheckpointIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    scope: ScopeIn

class HistoryQueryIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    scope: ScopeIn
    limit: int = Field(default=20, strict=True, ge=1, le=100)


def _guard(request: Request):
    _only_when_explicitly_enabled(request)
    if os.getenv('AGRISENSE_ENABLE_M10A_SCOPED_HISTORY') != '1':
        raise HTTPException(status_code=503, detail={'code':'m10a_disabled_by_default'})
    try:
        return safe_db_path(os.getenv('AGRISENSE_M10A_HISTORY_DB'))
    except HistoryRejected as exc:
        raise HTTPException(status_code=exc.http_status, detail={'code':exc.code}) from exc


@router.post('/checkpoint')
def record_snapshot_checkpoint(payload: HistoryCheckpointIn, request: Request):
    path = _guard(request)
    snapshot = scoped_store.snapshot_for_inference(payload.scope.key())
    if snapshot is None:
        raise HTTPException(status_code=409, detail={'code':'m10a_six_readings_required'})
    try:
        readings, sequence = snapshot
        return save_checkpoint(path, payload.scope.model_dump(), readings, sequence)
    except HistoryRejected as exc:
        raise HTTPException(status_code=exc.http_status, detail={'code':exc.code}) from exc


@router.post('/query')
def query_snapshot_history(payload: HistoryQueryIn, request: Request):
    path = _guard(request)
    try:
        return query_checkpoints(path, payload.scope.model_dump(), payload.limit)
    except HistoryRejected as exc:
        raise HTTPException(status_code=exc.http_status, detail={'code':exc.code}) from exc
