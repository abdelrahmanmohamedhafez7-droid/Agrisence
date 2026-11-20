"""M10B: loopback-only synthetic NO-OP feedback; no simulator execution."""
from __future__ import annotations
import os
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from api.scoped_v2 import ScopeIn, scoped_store, _only_when_explicitly_enabled
from services.simulation_ack_m10b import AckRejected, NoopAckRegistry

router = APIRouter(prefix='/api/v2/simulation/scoped', tags=['development-noop-ack'])
ack_registry = NoopAckRegistry()


class NoopPrepareIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    scope: ScopeIn
    event_id: str = Field(pattern=r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
    source: Literal['local_simulator_fixture']
    intent: Literal['noop_observation_only']


class NoopAckIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    scope: ScopeIn
    event_id: str = Field(pattern=r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
    source: Literal['local_simulator_fixture']
    outcome: Literal['noop_acknowledged', 'noop_rejected']
    snapshot_sequence: int = Field(ge=0, strict=True)
    snapshot_sha256: str = Field(pattern=r'^[0-9a-f]{64}$')
    receipt_token: str = Field(pattern=r'^[0-9a-f]{48}$')


class NoopQueryIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    scope: ScopeIn
    event_id: str = Field(pattern=r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')


def _guard(req: Request):
    _only_when_explicitly_enabled(req)
    if os.getenv('AGRISENSE_ENABLE_M10B_SIM_ACK') != '1':
        raise HTTPException(status_code=503, detail={'code': 'm10b_disabled_by_default'})


def _snapshot(scope):
    return scoped_store.snapshot_for_inference(scope.key())


def _err(exc):
    raise HTTPException(status_code=exc.http_status, detail={'code': exc.code}) from exc


@router.post('/prepare', status_code=200)
def prepare_noop(payload: NoopPrepareIn, request: Request):
    _guard(request)
    snapshot = _snapshot(payload.scope)
    if snapshot is None:
        raise HTTPException(status_code=409, detail={'code': 'm10b_six_readings_required'})
    try:
        rows, seq = snapshot
        return ack_registry.prepare(payload.scope.model_dump(), payload.event_id, rows, seq)
    except AckRejected as exc:
        _err(exc)


@router.post('/ack', status_code=200)
def record_noop_ack(payload: NoopAckIn, request: Request):
    _guard(request)
    snapshot = _snapshot(payload.scope)
    rows, current_seq = snapshot if snapshot is not None else (None, None)
    try:
        return ack_registry.acknowledge(
            payload.scope.model_dump(), payload.event_id,
            sequence=payload.snapshot_sequence, sha256=payload.snapshot_sha256,
            receipt_token=payload.receipt_token, outcome=payload.outcome, source=payload.source,
            readings=rows, current_sequence=current_seq,
        )
    except AckRejected as exc:
        _err(exc)


@router.post('/query', status_code=200)
def query_noop_ack(payload: NoopQueryIn, request: Request):
    _guard(request)
    try:
        return ack_registry.query(payload.scope.model_dump(), payload.event_id)
    except AckRejected as exc:
        _err(exc)
