"""M10B: strictly local, in-memory, *no-op* simulated-ACK contract.

This accepts externally asserted synthetic no-op feedback; it never starts any
simulation, calculates irrigation, issues any commands, or grants clearance.
No crop agronomy or physical state is inferred from an acknowledgement.
"""
from __future__ import annotations

import hashlib
import re
import secrets
import time
from datetime import datetime, timezone
from threading import RLock
from typing import Any

from services.scoped_history_m10a import snapshot_metadata, validate_scope

_FIELDS = ('farm_id', 'plot_id', 'crop_id', 'device_id', 'session_id')
_SAFE_EVENT = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
_SHA = re.compile(r'^[0-9a-f]{64}$')
_OUTCOMES = frozenset({'noop_acknowledged', 'noop_rejected'})
_TTL_SEC = 300.0
_MAX_ENTRIES = 256
_MAX_PER_SCOPE = 32


class AckRejected(ValueError):
    def __init__(self, code: str, http_status: int = 422):
        self.code = code
        self.http_status = http_status
        super().__init__(code)


class NoopAckRegistry:
    """Bounded process-local contract state; no database and no simulator calls."""
    def __init__(self):
        self._lock = RLock()
        self._records: dict[tuple[str, ...], dict[str, Any]] = {}

    def clear_for_tests(self):
        with self._lock:
            self._records.clear()

    @staticmethod
    def _key(scope: dict, event_id: str) -> tuple[str, ...]:
        try:
            norm = validate_scope(scope)
        except (ValueError, TypeError) as exc:
            raise AckRejected('m10b_invalid_scope') from exc
        if not isinstance(event_id, str) or not _SAFE_EVENT.fullmatch(event_id):
            raise AckRejected('m10b_invalid_event_id')
        return tuple(norm[k] for k in _FIELDS) + (event_id,)

    @staticmethod
    def _snapshot(readings: list[dict], sequence: int) -> dict:
        try:
            meta = snapshot_metadata(readings, sequence)
            latest = datetime.fromisoformat(meta['last_timestamp_utc'])
        except (ValueError, TypeError, KeyError) as exc:
            raise AckRejected('m10b_invalid_snapshot', 409) from exc
        age = (datetime.now(timezone.utc) - latest).total_seconds()
        if age < -30 or age > 600:
            raise AckRejected('m10b_snapshot_outside_freshness_window', 409)
        return meta

    def _prune_locked(self, now: float):
        for k in list(self._records):
            if self._records[k]['expires_monotonic'] <= now:
                del self._records[k]

    @staticmethod
    def _visible(rec: dict, *, include_token: bool = False) -> dict:
        out = {
            'interface': 'm10b_scoped_noop_simulation_ack_preview',
            'scope': dict(rec['scope']),
            'event_id': rec['event_id'],
            'snapshot_sequence': rec['snapshot_sequence'],
            'snapshot_sha256': rec['snapshot_sha256'],
            'readings_used': 6,
            'state': rec['state'],
            'ack_source': rec['ack_source'],
            'expires_after_seconds': 300,
            'no_op_only': True,
            'simulator_executed': False,
            'physical_command_sent': False,
            'simulation_command_sent': False,
            'irrigation_authorized': False,
            'lifecycle_state_persisted': False,
            'raw_readings_persisted': False,
            'model_inference_performed': False,
            'external_simulator_ack_verified': False,
        }
        if include_token:
            out['receipt_token'] = rec['token']
        return out

    def prepare(self, scope: dict, event_id: str, readings: list[dict], sequence: int) -> dict:
        key = self._key(scope, event_id)
        meta = self._snapshot(readings, sequence)
        now = time.monotonic()
        with self._lock:
            self._prune_locked(now)
            old = self._records.get(key)
            if old is not None:
                if (old['snapshot_sequence'], old['snapshot_sha256']) != (sequence, meta['snapshot_sha256']):
                    raise AckRejected('m10b_event_snapshot_conflict', 409)
                return self._visible(old, include_token=True)
            scopekey = key[:-1]
            if len(self._records) >= _MAX_ENTRIES or sum(x[:-1] == scopekey for x in self._records) >= _MAX_PER_SCOPE:
                raise AckRejected('m10b_registry_capacity_reached', 409)
            rec = {'scope': dict(zip(_FIELDS, key[:-1])), 'event_id': event_id,
                   'snapshot_sequence': sequence, 'snapshot_sha256': meta['snapshot_sha256'],
                   'token': secrets.token_hex(24), 'state': 'prepared',
                   'ack_source': 'not_received', 'expires_monotonic': now + _TTL_SEC}
            self._records[key] = rec
            return self._visible(rec, include_token=True)

    def acknowledge(self, scope: dict, event_id: str, *, sequence: int, sha256: str,
                    receipt_token: str, outcome: str, source: str,
                    readings: list[dict] | None, current_sequence: int | None) -> dict:
        key = self._key(scope, event_id)
        if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 0:
            raise AckRejected('m10b_invalid_sequence')
        if not isinstance(sha256, str) or not _SHA.fullmatch(sha256):
            raise AckRejected('m10b_invalid_snapshot_hash')
        if not isinstance(receipt_token, str) or not re.fullmatch(r'[0-9a-f]{48}', receipt_token):
            raise AckRejected('m10b_invalid_receipt_token')
        if outcome not in _OUTCOMES or source != 'local_simulator_fixture':
            raise AckRejected('m10b_only_local_noop_feedback_allowed')
        if readings is None or current_sequence is None:
            raise AckRejected('m10b_snapshot_unavailable', 409)
        live = self._snapshot(readings, current_sequence)
        if current_sequence != sequence or live['snapshot_sha256'] != sha256:
            raise AckRejected('m10b_current_snapshot_changed', 409)
        now = time.monotonic()
        with self._lock:
            self._prune_locked(now)
            rec = self._records.get(key)
            if rec is None:
                raise AckRejected('m10b_unknown_or_expired_event', 409)
            if (rec['snapshot_sequence'] != sequence or rec['snapshot_sha256'] != sha256
                    or not secrets.compare_digest(rec['token'], receipt_token)):
                raise AckRejected('m10b_ack_correlation_mismatch', 409)
            if rec['state'] == 'prepared':
                rec['state'] = outcome
                rec['ack_source'] = source
            elif rec['state'] != outcome:
                raise AckRejected('m10b_conflicting_ack_replay', 409)
            return self._visible(rec)

    def query(self, scope: dict, event_id: str) -> dict:
        key = self._key(scope, event_id)
        with self._lock:
            self._prune_locked(time.monotonic())
            rec = self._records.get(key)
            if rec is None:
                raise AckRejected('m10b_unknown_or_expired_event', 404)
            return self._visible(rec)
