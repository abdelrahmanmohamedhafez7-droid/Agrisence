"""Opt-in v2 scoped development/simulation data intake; no physical actuation."""
from __future__ import annotations

import os
import re
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator

from services.scoped_readings import ScopeKey, ScopedIngestRejected, ScopedReadingStore
from services.scoped_climate import ScopedClimateError, infer_scoped_climate
from services.scoped_rule3 import review_scoped_environment

router = APIRouter(prefix='/api/v2/readings/scoped', tags=['development-scoped-readings'])
scoped_store = ScopedReadingStore()
_ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')


class ScopeIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    farm_id: str
    plot_id: str
    crop_id: str
    device_id: str
    session_id: str

    @field_validator('farm_id', 'plot_id', 'crop_id', 'device_id', 'session_id')
    @classmethod
    def safe_id(cls, value: str) -> str:
        if not _ID.fullmatch(value):
            raise ValueError('identifier must be 1-64 letters/numbers/._- with an alphanumeric first character')
        return value

    def key(self) -> ScopeKey:
        return ScopeKey(**self.model_dump())


class ScopedReadingIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    scope: ScopeIn
    event_id: str
    sequence: int = Field(ge=0, strict=True)
    timestamp: datetime
    source: Literal['simulation', 'development']
    features: dict[str, Any]

    @field_validator('event_id')
    @classmethod
    def safe_event_id(cls, value: str) -> str:
        if not _ID.fullmatch(value):
            raise ValueError('event_id must be a safe 1-64 character identifier')
        return value


def _only_when_explicitly_enabled(client_request: Request) -> None:
    # This endpoint has no authentication: never enable on a publicly reachable server.
    if os.getenv('AGRISENSE_ENABLE_DEV_SCOPED_V2') != '1':
        raise HTTPException(status_code=503, detail='Development scoped v2 API is disabled by default')
    host = client_request.client.host if client_request.client else ''
    if host not in {'127.0.0.1', '::1', 'testclient'}:
        raise HTTPException(status_code=403, detail='Development scoped v2 API is loopback-only')


@router.post('', status_code=200)
def ingest_scoped_reading(request: ScopedReadingIn, client_request: Request):
    _only_when_explicitly_enabled(client_request)
    try:
        return scoped_store.ingest(
            scope=request.scope.key(), event_id=request.event_id,
            sequence=request.sequence, timestamp=request.timestamp,
            features=request.features,
        ) | {'source': request.source, 'interface': 'development_model_ready_readings_v2'}
    except ScopedIngestRejected as exc:
        message = str(exc)
        code = 409 if ('duplicate' in message or 'sequence must increase' in message) else 422
        raise HTTPException(status_code=code, detail=message) from exc
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post('/status', status_code=200)
def scoped_reading_status(scope: ScopeIn, client_request: Request):
    _only_when_explicitly_enabled(client_request)
    return scoped_store.status(scope.key())


class ScopedClimateIn(BaseModel):
    """Explicit greenhouse-only opt-in; the scope selects an existing buffer."""
    model_config = ConfigDict(extra='forbid')
    scope: ScopeIn
    environment: Literal['greenhouse']


@router.post('/inference', status_code=200)
def scoped_climate_inference(request: ScopedClimateIn, client_request: Request):
    _only_when_explicitly_enabled(client_request)
    # A separate API from /api/v1/cycle: no v1 global buffer, no Rule3/4,
    # no mutable irrigation state, and NO hardware or simulated actuation.
    try:
        return infer_scoped_climate(scoped_store, request.scope.key())
    except ScopedClimateError as exc:
        raise HTTPException(status_code=exc.http_status, detail={
            'code': exc.code, 'message': exc.message,
        }) from exc


class ScopedEnvironmentReviewIn(BaseModel):
    """Development-only scoped, read-only Rule3 assessment; no physical commands."""
    model_config = ConfigDict(extra='forbid')
    scope: ScopeIn
    environment: Literal['greenhouse']
    growth_stage: str
    local_datetime: datetime

    @field_validator('growth_stage')
    @classmethod
    def valid_stage(cls, value: str) -> str:
        if not re.fullmatch(r'[a-z][a-z0-9_]{0,39}', value):
            raise ValueError('growth_stage must be a simple lower-case identifier')
        return value

    @field_validator('local_datetime')
    @classmethod
    def aware_local_datetime(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError('local_datetime requires a timezone offset')
        return value


@router.post('/environment-review', status_code=200)
def scoped_environment_review(request: ScopedEnvironmentReviewIn, client_request: Request):
    _only_when_explicitly_enabled(client_request)
    try:
        return review_scoped_environment(
            scoped_store, request.scope.key(), stage=request.growth_stage,
            local_datetime=request.local_datetime,
        )
    except ScopedClimateError as exc:
        raise HTTPException(status_code=exc.http_status, detail={
            'code': exc.code, 'message': exc.message,
        }) from exc
