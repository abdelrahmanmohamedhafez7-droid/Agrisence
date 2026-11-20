"""Explicit, local-only M10E audit of server-observed M10D NO-OP phases."""
from __future__ import annotations
import os
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel,ConfigDict,Field
from api.scoped_v2 import ScopeIn,scoped_store,_only_when_explicitly_enabled
from api.scoped_simulation_ack_m10b import ack_registry
from services.simulation_ack_m10b import AckRejected
from services.lifecycle_projection_m10d import LifecycleRejected,project_lifecycle
from services.scoped_history_m10a import safe_db_path,query_checkpoints,HistoryRejected
from services.lifecycle_audit_m10e import AuditRejected,safe_audit_path,record_trace,query_traces

router=APIRouter(prefix='/api/v2/history/scoped/lifecycle',tags=['development-noop-lifecycle-audit'])

class AuditIn(BaseModel):
    model_config=ConfigDict(extra='forbid')
    scope:ScopeIn
    event_id:str=Field(pattern=r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')

class QueryIn(BaseModel):
    model_config=ConfigDict(extra='forbid')
    scope:ScopeIn
    limit:int=Field(default=20,strict=True,ge=1,le=100)

def _guard(request:Request):
    _only_when_explicitly_enabled(request)
    for key in ('AGRISENSE_ENABLE_M10A_SCOPED_HISTORY','AGRISENSE_ENABLE_M10B_SIM_ACK',
                'AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE','AGRISENSE_ENABLE_M10D_LIFECYCLE_PREVIEW',
                'AGRISENSE_ENABLE_M10E_LIFECYCLE_AUDIT'):
        if os.getenv(key) != '1':
            raise HTTPException(status_code=503,detail={'code':'m10e_dependency_or_feature_disabled'})
    try:
        old_db=safe_db_path(os.getenv('AGRISENSE_M10A_HISTORY_DB'))
        new_db=safe_audit_path(os.getenv('AGRISENSE_M10E_AUDIT_DB'))
    except (HistoryRejected,AuditRejected) as exc:
        raise HTTPException(status_code=exc.http_status,detail={'code':exc.code}) from exc
    if not old_db.is_file():
        raise HTTPException(status_code=409,detail={'code':'m10e_m10a_checkpoint_db_absent'})
    return old_db,new_db

@router.post('/checkpoint')
def audit_lifecycle(payload:AuditIn,request:Request):
    old_db,new_db=_guard(request)
    scope=payload.scope.model_dump()
    snapshot=scoped_store.snapshot_for_inference(payload.scope.key())
    if snapshot is None:
        raise HTTPException(status_code=409,detail={'code':'m10e_six_readings_required'})
    rows,seq=snapshot
    try:
        current_ack=ack_registry.query(scope,payload.event_id)
    except AckRejected as exc:
        if exc.code=='m10b_unknown_or_expired_event' and exc.http_status==404:
            current_ack=None
        else:
            raise HTTPException(status_code=exc.http_status,detail={'code':exc.code}) from exc
    try:
        projection=project_lifecycle(scope=scope,event_id=payload.event_id,
                                     readings=rows,sequence=seq,ack_record=current_ack)
        checkpoints=query_checkpoints(old_db,scope,limit=100)['checkpoints']
        match=next((cp for cp in checkpoints
                    if cp['snapshot_sequence']==projection['snapshot_sequence']
                    and cp['snapshot_sha256']==projection['snapshot_sha256']),None)
        return record_trace(new_db,scope=scope,event_id=payload.event_id,
                            lifecycle=projection,checkpoint=match)
    except (LifecycleRejected,HistoryRejected,AuditRejected) as exc:
        raise HTTPException(status_code=exc.http_status,detail={'code':exc.code}) from exc

@router.post('/query')
def audit_query(payload:QueryIn,request:Request):
    _,new_db=_guard(request)
    try:return query_traces(new_db,scope=payload.scope.model_dump(),limit=payload.limit)
    except AuditRejected as exc:
        raise HTTPException(status_code=exc.http_status,detail={'code':exc.code}) from exc
