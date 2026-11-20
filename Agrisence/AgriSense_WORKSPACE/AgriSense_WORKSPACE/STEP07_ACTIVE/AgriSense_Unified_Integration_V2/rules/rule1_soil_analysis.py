"""Rule 1: soil sensor ingestion, normalization and quality assessment.

This rule never infers soil type from a sensor and never treats EC-derived
NPK placeholders as independent nutrient measurements.
"""
from __future__ import annotations
from datetime import datetime, timezone
import math
from typing import Any

RULE_ID = "rule1_soil_analysis"
RANGES = {
    "soil_moisture": (0.0, 100.0, "%VWC"),
    "soil_temperature": (-40.0, 80.0, "°C"),
    "ec": (0.0, 20000.0, "µS/cm"),
    "ph": (3.0, 9.0, "pH"),
    "nitrogen": (0.0, 2999.0, "mg/kg"),
    "phosphorus": (0.0, 2999.0, "mg/kg"),
    "potassium": (0.0, 2999.0, "mg/kg"),
    # The manual does not specify a trustworthy engineering range/unit for
    # these auxiliary registers; validate non-negativity only.
    "salinity": (0.0, None, "sensor_unit"),
    "tds": (0.0, None, "sensor_unit"),
}


def _number(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise ValueError(f"{field} must be a finite numeric value")
    return float(value)


def _scale(value: Any, field: str, scale: float = 1.0) -> float:
    return _number(value, field) / scale


def analyze_soil(payload: dict, *, now: datetime | None = None) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("soil payload must be an object")
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    raw = payload.get("raw_registers", {})
    if raw is not None and not isinstance(raw, dict):
        raise ValueError("raw_registers must be an object")
    values = payload.get("measurements", {})
    if values is not None and not isinstance(values, dict):
        raise ValueError("measurements must be an object")
    values = dict(values or {})
    # ZTS-3002 Modbus register map. Raw values are retained for auditability.
    if raw:
        mapping = {"soil_moisture": ("0x0000", 10), "soil_temperature": ("0x0001", 10),
                   "ec": ("0x0002", 1), "ph": ("0x0003", 10),
                   "nitrogen": ("0x0004", 1), "phosphorus": ("0x0005", 1),
                   "potassium": ("0x0006", 1), "salinity": ("0x0007", 1), "tds": ("0x0008", 1)}
        for name, (address, divisor) in mapping.items():
            if address in raw and name not in values:
                register = _number(raw[address], f"raw_registers.{address}")
                if name == "soil_temperature" and register >= 32768:
                    register -= 65536
                values[name] = register / divisor
    timestamp = payload.get("timestamp")
    if timestamp is None:
        timestamp = now.isoformat()
    try:
        parsed = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("timestamp must be ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timestamp must include timezone information")
    age = (now.astimezone(timezone.utc) - parsed.astimezone(timezone.utc)).total_seconds()
    if age < -5:
        raise ValueError("soil reading timestamp is in the future")
    max_age = float(payload.get("max_age_seconds", 1800))
    if not math.isfinite(max_age) or max_age < 0:
        raise ValueError("max_age_seconds must be non-negative")
    readings, invalid, missing = {}, {}, []
    for name, (lo, hi, unit) in RANGES.items():
        if name not in values:
            missing.append(name)
            continue
        try:
            value = _number(values[name], name)
            if value < lo or (hi is not None and value > hi):
                raise ValueError(f"outside supported sensor range {lo}..{hi if hi is not None else 'unbounded'}")
            readings[name] = {"value": value, "unit": unit, "timestamp": parsed.isoformat(),
                              "source": payload.get("source", "ZTS-3002"), "quality": "ok"}
        except ValueError as exc:
            invalid[name] = str(exc)
    if age > max_age:
        invalid["timestamp"] = f"stale soil readings ({age:.0f}s old; max {max_age:.0f}s)"
        for reading in readings.values():
            reading["quality"] = "stale"
    # Device documentation says default NPK registers may be f(EC), not independent assays.
    npk_mode = payload.get("npk_mode", "ec_derived_placeholder" if raw else "device_reported_unverified")
    if npk_mode not in {"ec_derived_placeholder", "device_reported_unverified", "independent_sensor", "lab_tested"}:
        raise ValueError("npk_mode is invalid")
    for key in ("nitrogen", "phosphorus", "potassium"):
        if key in readings:
            readings[key]["method"] = npk_mode
            readings[key]["confidence"] = "low" if npk_mode in {"ec_derived_placeholder", "device_reported_unverified"} else "unverified"
    soil_type = payload.get("soil_type")
    medium = payload.get("growing_medium")
    completeness = "complete" if not missing else "partial"
    return {
        "rule": RULE_ID,
        "status": ("insufficient_data" if not readings else
                   "needs_adjustment" if invalid else
                   "partial_assessment" if missing else "suitable_per_available"),
        "completeness": completeness,
        "soil_context": {"soil_type": soil_type, "growing_medium": medium,
                         "environment": payload.get("environment")},
        "readings": readings,
        "missing": missing,
        "invalid": invalid,
        "npk_interpretation": {
            "mode": npk_mode,
            "independent_measurement": npk_mode in {"independent_sensor", "lab_tested"},
            "warning": "NPK values from default ZTS-3002 registers may be EC-derived placeholders; do not use for fertilizer dosing." if npk_mode == "ec_derived_placeholder" else "NPK values are not locally calibrated; treat as indicative only.",
        },
        "raw_registers": raw or {},
        "metadata": {"sensor_model": payload.get("sensor_model", "ZTS-3002"),
                     "timestamp": parsed.isoformat(), "age_seconds": max(0.0, age),
                     "modbus": payload.get("modbus", {"protocol": "Modbus-RTU", "baud": 4800, "parity": "N", "data_bits": 8, "stop_bits": 1, "slave_id": 1})},
    }
