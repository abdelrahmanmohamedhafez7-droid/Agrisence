"""In-memory, scope-isolated model-ready readings for development and simulation.

This is *not* a calibrated ESP32 driver, not persistent state, and never acts on hardware.
Legacy /api/v1/readings and /api/v1/cycle continue using their existing buffer.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import RLock
from time import monotonic
from typing import Any

from config.settings import REQUIRED_READINGS, SELECTED_FEATURES
from data_collection.data_buffer import DataBuffer, ReadingIntervalRestarted


@dataclass(frozen=True)
class ScopeKey:
    farm_id: str
    plot_id: str
    crop_id: str
    device_id: str
    session_id: str

    def as_dict(self) -> dict[str, str]:
        return dict(farm_id=self.farm_id, plot_id=self.plot_id, crop_id=self.crop_id,
                    device_id=self.device_id, session_id=self.session_id)


class ScopedIngestRejected(ValueError):
    """Rejected ingest with no accepted new reading."""


@dataclass
class _State:
    readings: DataBuffer = field(default_factory=DataBuffer)
    last_sequence: int = -1
    event_ids: set[str] = field(default_factory=set)
    last_seen: float = field(default_factory=monotonic)


class ScopedReadingStore:
    """Thread-safe, bounded in-memory store; each five-part scope owns one buffer.

    Scope count is capped. Idle scope eviction intentionally discards replay history:
    this is an ephemeral development interface, not a durable ingestion gateway.
    """

    def __init__(self, *, max_scopes: int = 128, idle_ttl_seconds: float = 3600):
        if max_scopes < 1 or idle_ttl_seconds <= 0:
            raise ValueError('Invalid scoped-store limits')
        self._lock = RLock()
        self._states: dict[ScopeKey, _State] = {}
        self.max_scopes = max_scopes
        self.idle_ttl_seconds = idle_ttl_seconds

    def _drop_idle(self) -> None:
        now = monotonic()
        for scope, state in list(self._states.items()):
            if now - state.last_seen > self.idle_ttl_seconds:
                del self._states[scope]

    def ingest(self, *, scope: ScopeKey, event_id: str, sequence: int,
               timestamp: datetime, features: dict[str, Any]) -> dict[str, Any]:
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ScopedIngestRejected('timestamp must include timezone')
        # Six cadenced readings span 25 minutes; accept historical samples for replay,
        # but prevent arbitrarily old/replayed day-old frames.
        age = (datetime.now(timezone.utc) - timestamp.astimezone(timezone.utc)).total_seconds()
        if age > 86400:
            raise ScopedIngestRejected('timestamp is older than the 24-hour development replay window')
        if not isinstance(features, dict) or set(features) != set(SELECTED_FEATURES):
            raise ScopedIngestRejected('features must match the ten model contract names exactly')
        with self._lock:
            self._drop_idle()
            state = self._states.get(scope)
            if state is None:
                if len(self._states) >= self.max_scopes:
                    raise ScopedIngestRejected('max_scopes reached; no new scope accepted')
                state = _State()
                # Register only after first sample is actually accepted.
                is_new = True
            else:
                is_new = False
                if event_id in state.event_ids:
                    raise ScopedIngestRejected('duplicate event_id for this scope')
                if len(state.event_ids) >= 2048:
                    raise ScopedIngestRejected('event replay ledger exhausted; start a new session scope')
                if sequence <= state.last_sequence:
                    raise ScopedIngestRejected('sequence must increase within the same scope')
            reading = dict(features)
            reading['timestamp'] = timestamp
            restarted = False
            restart_reason = None
            try:
                state.readings.add_reading(reading)
            except ReadingIntervalRestarted as exc:
                restarted = True
                restart_reason = str(exc)
            # All other errors leave this scope's accepted readings/sequence intact.
            if is_new:
                self._states[scope] = state
            state.last_sequence = sequence
            state.event_ids.add(event_id)
            state.last_seen = monotonic()
            return {
                'status': 'buffer_restarted' if restarted else ('ready' if state.readings.is_ready() else 'collecting'),
                'reason': 'irregular_reading_interval' if restarted else None,
                'restart_detail': restart_reason,
                'scope': scope.as_dict(),
                'readings_collected': len(state.readings),
                'readings_required': REQUIRED_READINGS,
                'ready_for_future_scoped_inference': state.readings.is_ready(),
                'accepted_event_id': event_id,
                'accepted_sequence': sequence,
                'model_inference_performed': False,
                'physical_command_sent': False,
                'persistent_storage': False,
            }

    def status(self, scope: ScopeKey) -> dict[str, Any]:
        with self._lock:
            self._drop_idle()
            state = self._states.get(scope)
            return {
                'scope': scope.as_dict(),
                'readings_collected': len(state.readings) if state else 0,
                'readings_required': REQUIRED_READINGS,
                'ready_for_future_scoped_inference': bool(state and state.readings.is_ready()),
                'last_sequence': state.last_sequence if state else None,
                'model_inference_performed': False,
                'physical_command_sent': False,
                'persistent_storage': False,
            }

    def snapshot_for_inference(self, scope: ScopeKey) -> tuple[list[dict[str, Any]], int] | None:
        """Return a consistent COPY of one scope's six readings and sequence.

        This method never consumes, clears, or modifies the accepted readings.
        A concurrent ingest may extend/restart a buffer *after* this snapshot;
        inference still uses the captured six-row window, not shared state.
        """
        with self._lock:
            self._drop_idle()
            state = self._states.get(scope)
            if state is None or not state.readings.is_ready():
                return None
            readings = state.readings.get_readings()
            if readings is None:
                return None
            return [dict(reading) for reading in readings], state.last_sequence

    def clear_for_tests(self) -> None:
        with self._lock:
            self._states.clear()
