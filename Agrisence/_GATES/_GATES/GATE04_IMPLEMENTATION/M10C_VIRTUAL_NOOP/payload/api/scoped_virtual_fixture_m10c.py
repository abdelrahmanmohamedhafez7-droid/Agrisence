"""M10C opt-in loopback-only local no-op end-to-end simulation fixture."""
from __future__ import annotations

import os
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from api.scoped_v2 import ScopeIn, scoped_store, _only_when_explicitly_enabled
from api.scoped_simulation_ack_m10b import ack_registry
from services.simulation_ack_m10b import AckRejected
from services.virtual_fixture_m10c import execute_local_noop

router = APIRouter(prefix='/api/v2/simulation/scoped/virtual-fixture',
                   tags=['development-virtual-noop-fixture'])


class VirtualFixtureIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    scope: ScopeIn
    event_id: str = Field(pattern=r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
    mode: Literal['deterministic_metadata_noop']
    intent: Literal['verify_scoped_ack_protocol_only']


def _guard(request: Request) -> None:
    _only_when_explicitly_enabled(request)
    if os.getenv('AGRISENSE_ENABLE_M10B_SIM_ACK') != '1':
        raise HTTPException(status_code=503, detail={'code': 'm10b_disabled_by_default'})
    if os.getenv('AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE') != '1':
        raise HTTPException(status_code=503, detail={'code': 'm10c_disabled_by_default'})


@router.post('/execute-noop', status_code=200)
def execute_fixture(payload: VirtualFixtureIn, request: Request):
    _guard(request)
    scoped = payload.scope
    snapshot = scoped_store.snapshot_for_inference(scoped.key())
    if snapshot is None:
        raise HTTPException(status_code=409, detail={'code':'m10c_six_readings_required'})
    try:
        rows, sequence = snapshot
        return execute_local_noop(
            registry=ack_registry,
            scope=scoped.model_dump(), event_id=payload.event_id,
            readings=rows, sequence=sequence,
            live_snapshot=lambda: scoped_store.snapshot_for_inference(scoped.key()))
    except AckRejected as exc:
        raise HTTPException(status_code=exc.http_status, detail={'code': exc.code}) from exc
