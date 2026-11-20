"""M10E: development-only append-only *NO-OP lifecycle trace*, not decision history.

Requires a matching, previously saved M10A snapshot checkpoint and server-produced
M10D projection. Never stores raw readings, ACK receipt tokens, plant advice,
irrigation instructions or model outputs. Separate SQLite from protected M10A and
legacy irrigation DB. No implicit writes; explicit local opt-in only at API boundary.
"""
from __future__ import annotations

import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any

from services.scoped_history_m10a import validate_scope

_FIELDS = ('farm_id','plot_id','crop_id','device_id','session_id')
_SHA = re.compile(r'^[a-f0-9]{64}$')
_EVENT = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
_PHASES = {
    ('awaiting_noop_ack','prepared'), ('noop_observed','noop_acknowledged'),
    ('noop_rejected','noop_rejected'), ('snapshot_superseded','prepared'),
    ('snapshot_superseded','noop_acknowledged'), ('snapshot_superseded','noop_rejected'),
}
_FALSE_FIELDS = (
    'real_simulator_executed','external_simulator_feedback_verified',
    'physical_command_sent','simulation_command_sent','irrigation_authorized',
    'lifecycle_state_persisted','raw_readings_persisted','model_inference_performed',
)
_LOCK = RLock()
_MAX_TOTAL = 10000
_MAX_SCOPE = 128

class AuditRejected(ValueError):
    def __init__(self, code: str, http_status: int = 422):
        self.code = code
        self.http_status = http_status
        super().__init__(code)


def safe_audit_path(raw: str | None) -> Path:
    if not isinstance(raw,str) or not raw:
        raise AuditRejected('m10e_audit_db_not_configured',503)
    path = Path(raw).expanduser()
    folder = path.parent
    if (not path.is_absolute() or path.name != 'lifecycle_audit_m10e.sqlite3'
            or folder.name != 'M10E_LIFECYCLE_AUDIT'
            or folder.parent.name != 'GATE04_IMPLEMENTATION'
            or folder.parent.parent.name != '_GATES'
            or folder.parent.parent.parent.name != 'STEP07_ACTIVE'
            or not folder.is_dir()):
        raise AuditRejected('m10e_audit_db_path_not_allowed',503)
    if (path.is_symlink() or (path.exists() and not path.is_file())
            or any(parent.is_symlink() for parent in
                   (folder,folder.parent,folder.parent.parent))):
        raise AuditRejected('m10e_audit_db_path_unsafe',503)
    return path


def validate_record(*, scope: dict[str,str], event_id: str,
                    lifecycle: dict[str,Any], checkpoint: dict[str,Any]) -> tuple[dict[str,str],dict[str,Any]]:
    try:
        clean_scope = validate_scope(scope)
    except (ValueError,TypeError,KeyError) as exc:
        raise AuditRejected('m10e_invalid_five_part_scope') from exc
    if not isinstance(event_id,str) or not _EVENT.fullmatch(event_id):
        raise AuditRejected('m10e_invalid_event_id')
    if (not isinstance(lifecycle,dict) or lifecycle.get('interface') != 'm10d_scoped_lifecycle_projection_preview'
            or lifecycle.get('scope') != clean_scope or lifecycle.get('event_id') != event_id
            or type(lifecycle.get('snapshot_sequence')) is not int
            or lifecycle['snapshot_sequence'] < 0
            or not isinstance(lifecycle.get('snapshot_sha256'),str)
            or not _SHA.fullmatch(lifecycle['snapshot_sha256'])
            or lifecycle.get('readings_used') != 6
            or lifecycle.get('no_op_observation_only') is not True
            or lifecycle.get('agronomic_decision') != 'not_evaluated'
            or lifecycle.get('decision_history_status') != 'not_recorded'
            or any(lifecycle.get(k) is not False for k in _FALSE_FIELDS)):
        raise AuditRejected('m10e_untrusted_or_unsafe_lifecycle',409)
    phase, ack = lifecycle.get('lifecycle_phase'), lifecycle.get('ack_state')
    if (phase,ack) not in _PHASES:
        raise AuditRejected('m10e_only_prepared_or_observed_noop',409)
    if lifecycle.get('ack_matches_current_snapshot') is not (phase != 'snapshot_superseded'):
        raise AuditRejected('m10e_ack_snapshot_status_inconsistent',409)
    if (not isinstance(checkpoint,dict)
            or checkpoint.get('snapshot_sequence') != lifecycle['snapshot_sequence']
            or checkpoint.get('snapshot_sha256') != lifecycle['snapshot_sha256']):
        raise AuditRejected('m10e_matching_m10a_checkpoint_required',409)
    return clean_scope, {'event_id':event_id,'snapshot_sequence':lifecycle['snapshot_sequence'],
                         'snapshot_sha256':lifecycle['snapshot_sha256'],
                         'lifecycle_phase':phase,'ack_state':ack,
                         'ack_matches_current_snapshot':phase!='snapshot_superseded'}


@contextmanager
def _connection(path: Path):
    conn=sqlite3.connect(str(path),timeout=5)
    try:
        conn.row_factory=sqlite3.Row
        conn.execute('PRAGMA busy_timeout=5000')
        with conn:
            yield conn
    finally:
        conn.close()


def _init(conn:sqlite3.Connection):
    conn.execute('''CREATE TABLE IF NOT EXISTS noop_lifecycle_audit (
        audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
        farm_id TEXT NOT NULL,plot_id TEXT NOT NULL,crop_id TEXT NOT NULL,
        device_id TEXT NOT NULL,session_id TEXT NOT NULL,event_id TEXT NOT NULL,
        snapshot_sequence INTEGER NOT NULL CHECK(snapshot_sequence >= 0),
        snapshot_sha256 TEXT NOT NULL CHECK(length(snapshot_sha256)=64),
        lifecycle_phase TEXT NOT NULL,ack_state TEXT NOT NULL,
        ack_matches_current_snapshot INTEGER NOT NULL CHECK(ack_matches_current_snapshot IN (0,1)),
        created_at_utc TEXT NOT NULL,
        UNIQUE(farm_id,plot_id,crop_id,device_id,session_id,event_id,snapshot_sequence,lifecycle_phase)
    )''')
    conn.execute('''CREATE INDEX IF NOT EXISTS noop_audit_scope_lookup ON noop_lifecycle_audit
        (farm_id,plot_id,crop_id,device_id,session_id,audit_id DESC)''')


def record_trace(path:Path, *, scope:dict[str,str], event_id:str,
                 lifecycle:dict[str,Any], checkpoint:dict[str,Any]) -> dict[str,Any]:
    clean, entry=validate_record(scope=scope,event_id=event_id,
                                 lifecycle=lifecycle,checkpoint=checkpoint)
    cols=tuple(clean[k] for k in _FIELDS)
    with _LOCK, _connection(path) as conn:
        conn.execute('BEGIN IMMEDIATE')
        _init(conn)
        existing=conn.execute('''SELECT snapshot_sha256,ack_state,ack_matches_current_snapshot
            FROM noop_lifecycle_audit WHERE farm_id=? AND plot_id=? AND crop_id=?
            AND device_id=? AND session_id=? AND event_id=? AND snapshot_sequence=?
            AND lifecycle_phase=?''',(*cols,event_id,entry['snapshot_sequence'],entry['lifecycle_phase'])).fetchone()
        if existing:
            if (existing['snapshot_sha256'] != entry['snapshot_sha256']
                    or existing['ack_state'] != entry['ack_state']
                    or existing['ack_matches_current_snapshot'] != int(entry['ack_matches_current_snapshot'])):
                raise AuditRejected('m10e_immutable_audit_conflict',409)
            inserted=False
        else:
            scoped_total=conn.execute('''SELECT COUNT(*) FROM noop_lifecycle_audit
                WHERE farm_id=? AND plot_id=? AND crop_id=? AND device_id=? AND session_id=?''',cols).fetchone()[0]
            total=conn.execute('SELECT COUNT(*) FROM noop_lifecycle_audit').fetchone()[0]
            if scoped_total>=_MAX_SCOPE or total>=_MAX_TOTAL:
                raise AuditRejected('m10e_history_capacity_reached',409)
            stamp=datetime.now(timezone.utc).isoformat(timespec='microseconds')
            conn.execute('''INSERT INTO noop_lifecycle_audit
                (farm_id,plot_id,crop_id,device_id,session_id,event_id,snapshot_sequence,
                 snapshot_sha256,lifecycle_phase,ack_state,ack_matches_current_snapshot,created_at_utc)
                 VALUES (?,?,?,?,?,?,?,?,?,?,?,?)''',
                 (*cols,event_id,entry['snapshot_sequence'],entry['snapshot_sha256'],
                  entry['lifecycle_phase'],entry['ack_state'],int(entry['ack_matches_current_snapshot']),stamp))
            inserted=True
    return {'interface':'m10e_noop_lifecycle_audit_checkpoint',
            'status':'recorded' if inserted else 'already_recorded',
            'scope':clean,**entry,'m10a_checkpoint_matched':True,
            'noop_lifecycle_trace_persisted':True,
            'agronomic_decision_persisted':False,
            'raw_readings_persisted':False,'receipt_token_persisted':False,
            'physical_command_sent':False,'simulation_command_sent':False,
            'real_simulator_executed':False,'irrigation_authorized':False}


def query_traces(path:Path,*,scope:dict[str,str],limit:int=20)->dict[str,Any]:
    try: clean=validate_scope(scope)
    except (ValueError,TypeError,KeyError) as exc: raise AuditRejected('m10e_invalid_five_part_scope') from exc
    if type(limit) is not int or limit<1 or limit>100:
        raise AuditRejected('m10e_invalid_query_limit')
    items=[]
    if path.exists():
        with _LOCK,_connection(path) as conn:
            _init(conn)
            cols=tuple(clean[k] for k in _FIELDS)
            rows=conn.execute('''SELECT event_id,snapshot_sequence,snapshot_sha256,lifecycle_phase,
                ack_state,ack_matches_current_snapshot,created_at_utc FROM noop_lifecycle_audit
                WHERE farm_id=? AND plot_id=? AND crop_id=? AND device_id=? AND session_id=?
                ORDER BY audit_id DESC LIMIT ?''',(*cols,limit)).fetchall()
            items=[{**dict(row),'ack_matches_current_snapshot':bool(row['ack_matches_current_snapshot'])} for row in rows]
    return {'interface':'m10e_noop_lifecycle_audit_query','scope':clean,
            'traces':items,'returned':len(items),'limit':limit,
            'agronomic_decision_persisted':False,'raw_readings_persisted':False,
            'receipt_token_persisted':False,'physical_command_sent':False,
            'simulation_command_sent':False,'irrigation_authorized':False}
