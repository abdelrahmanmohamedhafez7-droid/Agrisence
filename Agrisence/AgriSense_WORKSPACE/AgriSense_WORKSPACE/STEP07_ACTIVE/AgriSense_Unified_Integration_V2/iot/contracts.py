"""Versioned, transport-independent ESP32 telemetry envelope.

This does not convert sensor units into ML model features. That mapping is
owned by SensorsManager and must respect the trained model contract.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from math import isfinite
from typing import Any

TELEMETRY_SCHEMA_VERSION = "1.0"
# Operational defaults, not calibration or proof of physical sensor accuracy.
MAX_TELEMETRY_AGE_S = 600
MAX_CLOCK_LEAD_S = 30


class TelemetryRejected(ValueError):
    """Malformed, stale, duplicated, or non-monotonic telemetry."""


@dataclass(frozen=True)
class SensorSample:
    value: float
    unit: str
    quality: str = "ok"


@dataclass(frozen=True)
class TelemetryEnvelope:
    schema_version: str
    device_id: str
    sequence: int
    timestamp: datetime
    readings: dict[str, SensorSample]


def validate_telemetry(frame: dict[str, Any], *, now: datetime | None = None) -> TelemetryEnvelope:
    """Validate a single frame; no sockets, actuation, or database side effects."""
    if not isinstance(frame, dict):
        raise TelemetryRejected("Telemetry frame must be an object")
    if frame.get("schema_version") != TELEMETRY_SCHEMA_VERSION:
        raise TelemetryRejected("Unsupported telemetry schema_version")
    device_id = frame.get("device_id")
    if not isinstance(device_id, str) or not device_id.strip() or len(device_id) > 128:
        raise TelemetryRejected("device_id must be a non-empty identifier (up to 128 characters)")
    sequence = frame.get("sequence")
    if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 0:
        raise TelemetryRejected("sequence must be a non-negative integer")
    timestamp = frame.get("timestamp")
    if isinstance(timestamp, str):
        try:
            timestamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        except ValueError as exc:
            raise TelemetryRejected("Invalid ISO-8601 timestamp") from exc
    if not isinstance(timestamp, datetime) or timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise TelemetryRejected("Timestamp must have timezone information")
    reference = now or datetime.now(timezone.utc)
    if not isinstance(reference, datetime) or reference.tzinfo is None or reference.utcoffset() is None:
        raise TelemetryRejected("now must be timezone-aware")
    age_s = (reference.astimezone(timezone.utc) - timestamp.astimezone(timezone.utc)).total_seconds()
    if age_s > MAX_TELEMETRY_AGE_S or age_s < -MAX_CLOCK_LEAD_S:
        raise TelemetryRejected("Telemetry timestamp outside allowed freshness window")
    raw_readings = frame.get("readings")
    if not isinstance(raw_readings, dict) or not raw_readings:
        raise TelemetryRejected("readings must be a non-empty sensor mapping")
    if len(raw_readings) > 64:
        raise TelemetryRejected("Too many sensors in telemetry frame")
    readings: dict[str, SensorSample] = {}
    for name, sample in raw_readings.items():
        if not isinstance(name, str) or not name.strip() or len(name) > 128:
            raise TelemetryRejected("Sensor names must be non-empty strings")
        if not isinstance(sample, dict):
            raise TelemetryRejected(f"{name}: expected an object with value and unit")
        value = sample.get("value")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(float(value)):
            raise TelemetryRejected(f"{name}: value must be a finite numeric measurement")
        unit = sample.get("unit")
        if not isinstance(unit, str) or not unit.strip() or len(unit) > 40:
            raise TelemetryRejected(f"{name}: unit must be explicitly declared")
        quality = sample.get("quality", "ok")
        if quality not in ("ok", "good", "fault", "stale"):
            raise TelemetryRejected(f"{name}: unrecognized quality status")
        readings[name] = SensorSample(float(value), unit, quality)
    return TelemetryEnvelope(TELEMETRY_SCHEMA_VERSION, device_id.strip(), sequence, timestamp, readings)


TELEMETRY_EXAMPLE = {
    "schema_version": TELEMETRY_SCHEMA_VERSION,
    "device_id": "esp32-example",
    "sequence": 1,
    "timestamp": "2026-11-16T12:00:00+02:00",
    "readings": {
        "Tair": {"value": 25.0, "unit": "°C", "quality": "ok"},
        "Rhair": {"value": 65.0, "unit": "%RH", "quality": "ok"},
    },
}
