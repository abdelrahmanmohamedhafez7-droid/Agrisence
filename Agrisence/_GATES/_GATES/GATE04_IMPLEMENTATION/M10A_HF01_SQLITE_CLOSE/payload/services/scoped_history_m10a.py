"""M10A: opt-in, append-only, metadata-only history of scoped six-frame snapshots.

The 5-part scope is a strict composite key. Never stores the ten sensor values,
images, disease outputs, irrigation decisions, actuator instructions or credentials.
This is a *development-only* SQLite audit checkpoint, not production telemetry.
"""
from __future__ import annotations

import hashlib
import json
from contextlib import contextmanager
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any

_SCOPE_FIELDS = ('farm_id', 'plot_id', 'crop_id', 'device_id', 'session_id')
_SAFE_ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
_MAX_TOTAL = 10000
_MAX_SCOPE = 128
_LOCK = RLock()


class HistoryRejected(ValueError):
    def __init__(self, code: str, http_status: int = 422):
        super().__init__(code)
        self.code = code
        self.http_status = http_status


def safe_db_path(raw: str | None) -> Path:
    """Enforce explicit database location inside the extracted M10A kit only."""
    if not raw or not isinstance(raw, str):
        raise HistoryRejected('m10a_db_path_not_configured', 503)
    path = Path(raw).expanduser()
    if not path.is_absolute() or path.name != 'scoped_history_m10a.sqlite3':
        raise HistoryRejected('m10a_db_path_outside_allowed_location', 503)
    folder = path.parent
    if folder.name != 'M10A_SCOPED_HISTORY' or not folder.is_dir():
        raise HistoryRejected('m10a_db_path_outside_allowed_location', 503)
    if folder.is_symlink() or path.is_symlink() or (path.exists() and not path.is_file()):
        raise HistoryRejected('m10a_db_path_unsafe', 503)
    # Check expected stage folder ancestry; do not resolve away a symlink before checking.
    if folder.parent.name != 'GATE04_IMPLEMENTATION' or folder.parent.parent.name != '_GATES' or folder.parent.parent.parent.name != 'STEP07_ACTIVE':
        raise HistoryRejected('m10a_db_path_outside_allowed_location', 503)
    if any(ancestor.is_symlink() for ancestor in (folder.parent, folder.parent.parent)):
        raise HistoryRejected('m10a_db_path_unsafe', 503)
    return path


def validate_scope(scope: dict[str, Any]) -> dict[str, str]:
    if not isinstance(scope, dict) or set(scope) != set(_SCOPE_FIELDS):
        raise HistoryRejected('m10a_invalid_five_part_scope')
    if any(not isinstance(scope[k], str) or not _SAFE_ID.fullmatch(scope[k]) for k in _SCOPE_FIELDS):
        raise HistoryRejected('m10a_invalid_five_part_scope')
    return {k: scope[k] for k in _SCOPE_FIELDS}


def _utc(dt: datetime) -> str:
    if not isinstance(dt, datetime) or dt.tzinfo is None or dt.utcoffset() is None:
        raise HistoryRejected('m10a_timestamp_must_be_timezone_aware')
    return dt.astimezone(timezone.utc).isoformat(timespec='microseconds')


def snapshot_metadata(readings: list[dict[str, Any]], sequence: int) -> dict[str, Any]:
    """Validate the complete six-frame window and compute a digest; no raw storage."""
    if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 0:
        raise HistoryRejected('m10a_snapshot_sequence_invalid')
    if not isinstance(readings, list) or len(readings) != 6:
        raise HistoryRejected('m10a_six_readings_required', 409)
    canonical = []
    for item in readings:
        if not isinstance(item, dict) or 'timestamp' not in item:
            raise HistoryRejected('m10a_invalid_snapshot')
        stamp = _utc(item['timestamp'])
        row = {'timestamp': stamp}
        for k, v in sorted(item.items()):
            if k == 'timestamp':
                continue
            if not isinstance(k, str) or not re.fullmatch('[A-Za-z][A-Za-z0-9_]{0,63}', k):
                raise HistoryRejected('m10a_invalid_snapshot_feature')
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                raise HistoryRejected('m10a_invalid_snapshot_feature')
            row[k] = float(v)
        canonical.append(row)
    stamps = [x['timestamp'] for x in canonical]
    if stamps != sorted(stamps) or len(set(stamps)) != 6:
        raise HistoryRejected('m10a_snapshot_timestamp_order_invalid')
    try:
        raw = json.dumps(canonical, sort_keys=True, separators=(',', ':'), allow_nan=False)
    except ValueError as exc:
        raise HistoryRejected('m10a_invalid_snapshot_numeric_value') from exc
    return {'snapshot_sha256': hashlib.sha256(raw.encode('utf-8')).hexdigest(),
            'first_timestamp_utc': stamps[0], 'last_timestamp_utc': stamps[-1],
            'readings_used': 6}


@contextmanager
def _connection(path: Path):
    """Commit/rollback AND always close the handle (critical on Windows)."""
    conn = sqlite3.connect(str(path), timeout=5)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA busy_timeout=5000')
        with conn:
            yield conn
    finally:
        conn.close()


def _init(conn: sqlite3.Connection) -> None:
    conn.execute('''CREATE TABLE IF NOT EXISTS scoped_checkpoints (
        farm_id TEXT NOT NULL, plot_id TEXT NOT NULL, crop_id TEXT NOT NULL,
        device_id TEXT NOT NULL, session_id TEXT NOT NULL,
        snapshot_sequence INTEGER NOT NULL CHECK(snapshot_sequence >= 0),
        first_timestamp_utc TEXT NOT NULL, last_timestamp_utc TEXT NOT NULL,
        snapshot_sha256 TEXT NOT NULL CHECK(length(snapshot_sha256)=64),
        created_at_utc TEXT NOT NULL,
        PRIMARY KEY(farm_id,plot_id,crop_id,device_id,session_id,snapshot_sequence)
    )''')
    conn.execute('''CREATE INDEX IF NOT EXISTS scoped_checkpoint_lookup
        ON scoped_checkpoints(farm_id,plot_id,crop_id,device_id,session_id,snapshot_sequence DESC)''')


def save_checkpoint(path: Path, scope: dict[str, str], readings: list[dict[str, Any]], sequence: int) -> dict[str, Any]:
    scope = validate_scope(scope)
    meta = snapshot_metadata(readings, sequence)
    columns = tuple(scope[k] for k in _SCOPE_FIELDS)
    with _LOCK, _connection(path) as conn:
        conn.execute('BEGIN IMMEDIATE')
        _init(conn)
        old = conn.execute('''SELECT snapshot_sha256 FROM scoped_checkpoints WHERE
            farm_id=? AND plot_id=? AND crop_id=? AND device_id=? AND session_id=? AND snapshot_sequence=?''',
                           (*columns, sequence)).fetchone()
        if old is not None:
            if old['snapshot_sha256'] != meta['snapshot_sha256']:
                raise HistoryRejected('m10a_conflicting_checkpoint_sequence', 409)
            inserted = False
        else:
            last = conn.execute('''SELECT MAX(snapshot_sequence) AS seq, COUNT(*) AS n FROM scoped_checkpoints
                WHERE farm_id=? AND plot_id=? AND crop_id=? AND device_id=? AND session_id=?''', columns).fetchone()
            if last['seq'] is not None and sequence <= last['seq']:
                raise HistoryRejected('m10a_nonmonotonic_checkpoint_sequence', 409)
            if last['n'] >= _MAX_SCOPE or conn.execute('SELECT COUNT(*) FROM scoped_checkpoints').fetchone()[0] >= _MAX_TOTAL:
                raise HistoryRejected('m10a_history_limit_reached', 409)
            now = datetime.now(timezone.utc).isoformat(timespec='microseconds')
            conn.execute('''INSERT INTO scoped_checkpoints VALUES(?,?,?,?,?,?,?,?,?,?)''',
                         (*columns, sequence, meta['first_timestamp_utc'], meta['last_timestamp_utc'], meta['snapshot_sha256'], now))
            inserted = True
    return {'interface': 'm10a_scoped_snapshot_checkpoint', 'status': 'recorded' if inserted else 'already_recorded',
            'scope': scope, 'snapshot_sequence': sequence, **meta,
            'physical_command_sent': False, 'simulation_command_sent': False,
            'raw_readings_persisted': False, 'model_inference_performed': False,
            'decision_persisted': False, 'checkpoint_metadata_persisted': True}


def query_checkpoints(path: Path, scope: dict[str, str], limit: int = 20) -> dict[str, Any]:
    scope = validate_scope(scope)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise HistoryRejected('m10a_invalid_limit')
    cols = tuple(scope[k] for k in _SCOPE_FIELDS)
    items: list[dict[str, Any]] = []
    if path.exists():
        with _LOCK, _connection(path) as conn:
            _init(conn)
            data = conn.execute('''SELECT snapshot_sequence, first_timestamp_utc, last_timestamp_utc,
                snapshot_sha256, created_at_utc FROM scoped_checkpoints
                WHERE farm_id=? AND plot_id=? AND crop_id=? AND device_id=? AND session_id=?
                ORDER BY snapshot_sequence DESC LIMIT ?''', (*cols, limit)).fetchall()
            items = [dict(x) for x in data]
    return {'interface': 'm10a_scoped_snapshot_history', 'scope': scope,
            'checkpoints': items, 'returned': len(items), 'limit': limit,
            'raw_readings_persisted': False, 'physical_command_sent': False,
            'simulation_command_sent': False, 'model_inference_performed': False,
            'decision_persisted': False}
