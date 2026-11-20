"""M11C opt-in, local-only, append-only advisory decision *metadata* history.

Only the guarded API supplies a server-computed M11A/M11B bundle. This layer
persists a strict allowlist: scope identifiers, journey/branch statuses, and
bounded reason codes. Never stores raw soil/sensor data, weather values,
coordinates, disease labels, images, guidance, receipt tokens or commands.
It does not imply agricultural field validation or planting authorization.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any

from services.scoped_history_m10a import validate_scope

_ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
_CODE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._:-]{0,95}$')
_FIELDS = ('farm_id', 'plot_id', 'crop_id', 'device_id', 'session_id')
_LOCK = RLock()
_MAX_ROWS = 10000
_MAX_PER_SCOPE = 128


class DecisionHistoryRejected(ValueError):
    def __init__(self, code: str, http_status: int = 422):
        super().__init__(code)
        self.code = code
        self.http_status = http_status


def safe_db_path(raw: str | None) -> Path:
    if not isinstance(raw, str) or not raw:
        raise DecisionHistoryRejected('m11c_db_path_not_configured', 503)
    path = Path(raw).expanduser()
    if not path.is_absolute() or path.name != 'decision_history_m11c.sqlite3':
        raise DecisionHistoryRejected('m11c_db_path_invalid', 503)
    folder = path.parent
    if (folder.name != 'M11C_DECISION_HISTORY' or
            folder.parent.name != 'GATE04_IMPLEMENTATION' or
            folder.parent.parent.name != '_GATES' or
            folder.parent.parent.parent.name != 'STEP07_ACTIVE' or
            not folder.is_dir()):
        raise DecisionHistoryRejected('m11c_db_path_invalid', 503)
    if (path.is_symlink() or folder.is_symlink() or folder.parent.is_symlink() or
            folder.parent.parent.is_symlink() or
            (path.exists() and not path.is_file())):
        raise DecisionHistoryRejected('m11c_db_path_unsafe', 503)
    return path


def _safe_value(v: Any, field: str, options: set[str] | None = None) -> str:
    if not isinstance(v, str) or not _CODE.fullmatch(v) or (options is not None and v not in options):
        raise DecisionHistoryRejected('m11c_invalid_' + field)
    return v


def _codes(v: Any, field: str) -> list[str]:
    if not isinstance(v, list) or len(v) > 100:
        raise DecisionHistoryRejected('m11c_invalid_' + field)
    result: set[str] = set()
    for obj in v:
        if not isinstance(obj, dict) or not isinstance(obj.get('code'), str):
            raise DecisionHistoryRejected('m11c_invalid_' + field)
        result.add(_safe_value(obj['code'], field))
    if len(result) > 40:
        raise DecisionHistoryRejected('m11c_too_many_codes')
    return sorted(result)


def _missing(v: Any) -> list[str]:
    if not isinstance(v, list) or len(v) > 100:
        raise DecisionHistoryRejected('m11c_invalid_missing')
    if any(not isinstance(x, str) or not _CODE.fullmatch(x) for x in v):
        raise DecisionHistoryRejected('m11c_invalid_missing')
    if len(set(v)) > 40:
        raise DecisionHistoryRejected('m11c_too_many_missing')
    return sorted(set(v))


def project_metadata(bundle: dict[str, Any]) -> dict[str, Any]:
    """Reject fabricated status/unsafe source; return strictly whitelisted scalar fields."""
    if not isinstance(bundle, dict):
        raise DecisionHistoryRejected('m11c_bundle_required')
    version = _safe_value(bundle.get('schema_version'), 'bundle_version', {'m11a.1', 'm11b.1'})
    scope = validate_scope(bundle.get('scope'))
    env = _safe_value(bundle.get('environment'), 'environment', {'open_field', 'greenhouse'})
    scenario = _safe_value(bundle.get('scenario'), 'scenario', {
        'plant_selected_crop','recommend_crop','monitor_existing_crop'})
    crop = bundle.get('crop')
    if scenario == 'recommend_crop':
        if crop is not None or scope['crop_id'] != 'discovery':
            raise DecisionHistoryRejected('m11c_crop_scope_mismatch')
    elif not isinstance(crop, str) or crop != scope['crop_id']:
        raise DecisionHistoryRejected('m11c_crop_scope_mismatch')
    if version == 'm11b.1' and scenario != 'monitor_existing_crop':
        raise DecisionHistoryRejected('m11c_disease_wrong_journey')
    expected_interface = ('gate04_m11b_scoped_image_journey_bundle_v1' if version == 'm11b.1'
                          else 'gate04_m11a_scoped_six_journey_bundle_v1')
    if bundle.get('interface') != expected_interface:
        raise DecisionHistoryRejected('m11c_unrecognized_bundle_interface')
    safety = bundle.get('safety')
    required_safety = ('planting_authorized','irrigation_authorized','physical_command_sent',
                       'simulation_command_sent','hardware_used','decision_persisted',
                       'real_simulator_executed','disease_treatment_authorized')
    if not isinstance(safety, dict) or any(safety.get(k) is not False for k in required_safety):
        raise DecisionHistoryRejected('m11c_unsafe_source_bundle')
    status = _safe_value(bundle.get('status'), 'bundle_status', {'blocked','completed_with_limits'})
    weather = _safe_value(bundle.get('weather_status'), 'weather_status')
    climate = _safe_value(bundle.get('scoped_climate_status'), 'climate_status')
    src = _safe_value(bundle.get('source_workflow'), 'source_workflow')
    rules = bundle.get('rules')
    if not isinstance(rules, dict) or set(rules) != {'rule1','rule2','rule3','rule4','rule5'}:
        raise DecisionHistoryRejected('m11c_invalid_rule_trace')
    rstatus = {}
    for name, item in rules.items():
        if item is None:
            rstatus[name] = 'not_run'
        elif isinstance(item, dict):
            rstatus[name] = _safe_value(item.get('status'), name+'_status')
        else:
            raise DecisionHistoryRejected('m11c_invalid_rule_trace')
    sequence = bundle.get('scoped_snapshot_sequence')
    if sequence is not None and (isinstance(sequence, bool) or not isinstance(sequence,int) or sequence < 0):
        raise DecisionHistoryRejected('m11c_invalid_scoped_sequence')
    if sequence is not None and (env != 'greenhouse' or scenario != 'monitor_existing_crop'):
        raise DecisionHistoryRejected('m11c_invalid_scoped_sequence')
    return {
        'interface':'m11c_advisory_decision_metadata_v1',
        'bundle_version':version,'scope':scope,'environment':env,'scenario':scenario,
        'source_workflow':src,'status':status,'weather_status':weather,
        'scoped_climate_status':climate,'scoped_sequence_reported':sequence,
        'rule_statuses':rstatus,'missing_codes':_missing(bundle.get('missing')),
        'issue_codes':_codes(bundle.get('issues'), 'issues'),
        'conflict_codes':_codes(bundle.get('conflicts'), 'conflicts'),
        'decision_kind':'software_advisory_only','agronomic_field_approved':False,
        'planting_authorized':False,'irrigation_authorized':False,
        'snapshot_checkpoint_verified':False,
        'raw_evidence_persisted':False,
    }


@contextmanager
def _connection(path: Path):
    conn = sqlite3.connect(str(path), timeout=5)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA busy_timeout=5000')
        with conn:
            yield conn
    finally:
        conn.close()


def _init(conn: sqlite3.Connection) -> None:
    conn.execute('''CREATE TABLE IF NOT EXISTS decision_records (
      farm_id TEXT NOT NULL, plot_id TEXT NOT NULL, crop_id TEXT NOT NULL,
      device_id TEXT NOT NULL, session_id TEXT NOT NULL,
      event_id TEXT NOT NULL,
      decision_hash TEXT NOT NULL CHECK(length(decision_hash)=64),
      summary_json TEXT NOT NULL, created_at_utc TEXT NOT NULL,
      PRIMARY KEY(farm_id,plot_id,crop_id,device_id,session_id,event_id)
    )''')
    conn.execute('''CREATE INDEX IF NOT EXISTS decision_lookup ON decision_records
      (farm_id,plot_id,crop_id,device_id,session_id,created_at_utc DESC)''')


def _digest(summary: dict[str, Any]) -> tuple[str,str]:
    raw=json.dumps(summary,sort_keys=True,ensure_ascii=True,separators=(',',':'),allow_nan=False)
    return hashlib.sha256(raw.encode('utf-8')).hexdigest(),raw


def record_advisory(path: Path, event_id: str, bundle: dict[str,Any]) -> dict[str,Any]:
    if not isinstance(event_id, str) or not _ID.fullmatch(event_id):
        raise DecisionHistoryRejected('m11c_invalid_event_id')
    summary = project_metadata(bundle)
    sha,raw = _digest(summary)
    parts=tuple(summary['scope'][x] for x in _FIELDS)
    with _LOCK,_connection(path) as conn:
        conn.execute('BEGIN IMMEDIATE')
        _init(conn)
        existing=conn.execute('''SELECT decision_hash,summary_json FROM decision_records WHERE
          farm_id=? AND plot_id=? AND crop_id=? AND device_id=? AND session_id=? AND event_id=?''',
          (*parts,event_id)).fetchone()
        if existing:
            if existing['decision_hash']!=sha or existing['summary_json']!=raw:
                raise DecisionHistoryRejected('m11c_conflicting_event_id',409)
            inserted=False
        else:
            count=conn.execute('''SELECT COUNT(*) FROM decision_records WHERE
              farm_id=? AND plot_id=? AND crop_id=? AND device_id=? AND session_id=?''',parts).fetchone()[0]
            overall=conn.execute('SELECT COUNT(*) FROM decision_records').fetchone()[0]
            if count>=_MAX_PER_SCOPE or overall>=_MAX_ROWS:
                raise DecisionHistoryRejected('m11c_history_limit_reached',409)
            now=datetime.now(timezone.utc).isoformat(timespec='microseconds')
            conn.execute('''INSERT INTO decision_records VALUES(?,?,?,?,?,?,?,?,?)''',
                         (*parts,event_id,sha,raw,now))
            inserted=True
    return {'interface':'m11c_advisory_decision_checkpoint_v1',
            'status':'recorded' if inserted else 'already_recorded',
            'event_id':event_id,'scope':dict(summary['scope']), 'decision_hash':sha,
            'summary':summary,'database_checkpoint_written':True,
            'raw_evidence_persisted':False,'physical_command_sent':False,
            'simulation_command_sent':False,'field_approval':False}


def query_advisories(path: Path, scope: dict[str,str], limit: int=20) -> dict[str,Any]:
    scope=validate_scope(scope)
    if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=50:
        raise DecisionHistoryRejected('m11c_invalid_limit')
    rows=[]
    if path.exists():
        with _LOCK,_connection(path) as conn:
            _init(conn)
            rows=conn.execute('''SELECT event_id,decision_hash,summary_json,created_at_utc
               FROM decision_records WHERE farm_id=? AND plot_id=? AND crop_id=? AND device_id=? AND session_id=?
               ORDER BY created_at_utc DESC,event_id DESC LIMIT ?''',
               (*(scope[x] for x in _FIELDS),limit)).fetchall()
    records=[]
    for row in rows:
        try:
            summary=json.loads(row['summary_json'])
            sha,_=_digest(summary)
            if sha!=row['decision_hash'] or summary.get('scope')!=scope:
                raise ValueError('corrupted')
        except (ValueError,TypeError,KeyError) as exc:
            raise DecisionHistoryRejected('m11c_integrity_error',500) from exc
        records.append({'event_id':row['event_id'],'decision_hash':row['decision_hash'],
                        'created_at_utc':row['created_at_utc'],'summary':summary})
    return {'interface':'m11c_advisory_decision_history_v1',
            'scope':scope,'records':records,'returned':len(records),'limit':limit,
            'raw_evidence_persisted':False,'physical_command_sent':False,
            'field_approval':False}
