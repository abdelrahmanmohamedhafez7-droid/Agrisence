"""M10D opt-in loopback-only lifecycle projection of M10B/M10C no-op state."""
from __future__ import annotations

import os

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from api.scoped_v2 import ScopeIn, scoped_store, _only_when_explicitly_enabled
from api.scoped_simulation_ack_m10b import ack_registry
from services.simulation_ack_m10b import AckRejected
from services.lifecycle_projection_m10d import LifecycleRejected, project_lifecycle

router = APIRouter(prefix='/api/v2/lifecycle/scoped', tags=['development-noop-lifecycle'])


class LifecyclePreviewIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    scope: ScopeIn
    event_id: str = Field(pattern=r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')


def _guard(request: Request) -> None:
    _only_when_explicitly_enabled(request)
    for key, code in (
        ('AGRISENSE_ENABLE_M10B_SIM_ACK', 'm10b_disabled_by_default'),
        ('AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE', 'm10c_disabled_by_default'),
        ('AGRISENSE_ENABLE_M10D_LIFECYCLE_PREVIEW', 'm10d_disabled_by_default'),
    ):
        if os.getenv(key) != '1':
            raise HTTPException(status_code=503, detail={'code': code})


@router.post('/preview', status_code=200)
def lifecycle_preview(payload: LifecyclePreviewIn, request: Request):
    _guard(request)
    snapshot = scoped_store.snapshot_for_inference(payload.scope.key())
    if snapshot is None:
        raise HTTPException(status_code=409, detail={'code':'m10d_six_readings_required'})
    rows, seq = snapshot
    try:
        current_ack = ack_registry.query(payload.scope.model_dump(), payload.event_id)
    except AckRejected as exc:
        if exc.code == 'm10b_unknown_or_expired_event' and exc.http_status == 404:
            current_ack = None
        else:
            raise HTTPException(status_code=exc.http_status, detail={'code':exc.code}) from exc
    try:
        return project_lifecycle(scope=payload.scope.model_dump(), event_id=payload.event_id,
                                 readings=rows, sequence=seq, ack_record=current_ack)
    except LifecycleRejected as exc:
        raise HTTPException(status_code=exc.http_status, detail={'code':exc.code}) from exc
