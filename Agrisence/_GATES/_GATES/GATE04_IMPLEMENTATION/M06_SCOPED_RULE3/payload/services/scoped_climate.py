"""Read-only scoped greenhouse climate inference for DEVELOPMENT ONLY.

No Rule 3, Rule 4, irrigation state, simulator command or ESP32 path is used.
The existing v1 cycle and its global buffer remain unchanged.
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from threading import RLock
import logging

from config.settings import BASE_DIR, MAX_INPUT_AGE_SECONDS, REQUIRED_READINGS
from services.scoped_readings import ScopeKey, ScopedReadingStore

_log = logging.getLogger('agrisense.scoped_climate')
_model_lock = RLock()
_router = None
_router_fingerprint = None


class ScopedClimateError(Exception):
    def __init__(self, http_status: int, code: str, message: str):
        self.http_status = http_status
        self.code = code
        self.message = message
        super().__init__(message)


def _predict(crop_id: str, readings: list[dict]):
    """Serialise model reload/predict while following registry file changes.

    The registry may be updated by the existing model registry API.
    Only explicitly enabled crop pipelines are allowed.
    """
    global _router, _router_fingerprint
    registry_path = BASE_DIR / 'config' / 'crop_models.json'
    with _model_lock:
        fingerprint = sha256(registry_path.read_bytes()).hexdigest()
        if _router is None or _router_fingerprint != fingerprint:
            from models.crop_model_router import CropModelRouter
            _router = CropModelRouter(registry_path)
            _router_fingerprint = fingerprint
        enabled = {item['id'] for item in _router.list_crops() if item['enabled']}
        if crop_id not in enabled:
            raise ScopedClimateError(422, 'unsupported_crop_model',
                                     'No enabled climate model is registered for this scope crop')
        return _router.predict(crop_id, readings)


def infer_scoped_climate_with_snapshot(store: ScopedReadingStore, scope: ScopeKey) -> tuple[dict, list[dict]]:
    """Predict using one immutable scoped window, exposing that exact window internally."""
    snapshot = store.snapshot_for_inference(scope)
    if snapshot is None:
        raise ScopedClimateError(409, 'insufficient_scoped_readings',
                                 f'Need {REQUIRED_READINGS} valid chronological readings for this exact scope')
    readings, last_sequence = snapshot
    if len(readings) != REQUIRED_READINGS:
        raise ScopedClimateError(409, 'insufficient_scoped_readings', 'Scoped window is incomplete')
    latest = readings[-1]['timestamp']
    if not isinstance(latest, datetime) or latest.tzinfo is None or latest.utcoffset() is None:
        raise ScopedClimateError(422, 'invalid_reading_timestamp', 'Latest reading has no timezone')
    age = (datetime.now(timezone.utc) - latest.astimezone(timezone.utc)).total_seconds()
    if age < -30 or age > MAX_INPUT_AGE_SECONDS:
        raise ScopedClimateError(409, 'stale_scoped_readings',
                                 'Latest scoped reading is stale or beyond the future tolerance')
    try:
        prediction = _predict(scope.crop_id, readings)
    except ScopedClimateError:
        raise
    except (KeyError, ValueError) as exc:
        # Do not expose local model artifact paths through the public response.
        _log.warning('Scoped climate prediction input rejected: %s', type(exc).__name__)
        raise ScopedClimateError(422, 'model_input_rejected', 'Model input was rejected') from exc
    except Exception as exc:
        _log.exception('Scoped climate prediction failed')
        raise ScopedClimateError(503, 'model_unavailable',
                                 'Climate model is unavailable; no decision was made') from exc
    result = {
        'status': 'completed',
        'interface': 'development_scoped_climate_inference_v2',
        'scope': scope.as_dict(),
        'last_sequence': last_sequence,
        'readings_used': len(readings),
        'latest_reading_timestamp': latest.astimezone(timezone.utc).isoformat(),
        'prediction': prediction,
        'rule3_evaluated': False,
        'rule4_evaluated': False,
        'legacy_v1_cycle_used': False,
        'simulation_command_sent': False,
        'physical_command_sent': False,
        'persistent_storage': False,
    }
    return result, readings


def infer_scoped_climate(store: ScopedReadingStore, scope: ScopeKey) -> dict:
    """Backwards-compatible M05 inference interface."""
    result, _ = infer_scoped_climate_with_snapshot(store, scope)
    return result
