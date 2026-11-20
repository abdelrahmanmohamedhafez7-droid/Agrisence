"""Independent sanity checks for optional pre-planting greenhouse observations.

These are sensor/physical sanity limits, NOT agronomic suitability thresholds.
Crop- and stage-dependent targets remain in the profile and in Rule 2.
"""
from __future__ import annotations

from math import isfinite
from typing import Any

# Use the same operating sanity ranges as Rule 3 for shared measurements.
# DLI is accumulated daily light: negative values are impossible; we do not
# invent a crop-independent upper bound for it.
OBSERVATION_BOUNDS = {
    "air_temperature": (-10.0, 60.0),  # °C
    "air_humidity": (0.0, 100.0),     # %RH
    "co2_ppm": (0.0, 10000.0),      # ppm
    "dli_mol": (0.0, None),         # mol/m²/day
}
OBSERVATION_UNITS = {
    "air_temperature": "°C",
    "air_humidity": "%RH",
    "co2_ppm": "ppm",
    "dli_mol": "mol/m²/day",
}


def inspect_observation(metric: str, raw: Any) -> tuple[float | None, str | None]:
    """Return (safe value, machine-readable issue) for an optional observation.

    Missing is different from invalid. A quality-failed reading is invalid,
    even if its numeric value happens to be within a healthy crop target.
    """
    if metric not in OBSERVATION_BOUNDS:
        raise ValueError(f"Unsupported greenhouse observation {metric!r}")
    if isinstance(raw, dict):
        if raw.get("quality", "ok") not in (None, "ok", "good"):
            return None, "measurement_quality_invalid"
        unit = raw.get("unit")
        if unit is not None and unit != OBSERVATION_UNITS[metric]:
            return None, "measurement_unit_mismatch"
        raw = raw.get("value")
    if raw is None:
        return None, "measurement_missing"
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not isfinite(float(raw)):
        return None, "measurement_not_finite_numeric"
    number = float(raw)
    minimum, maximum = OBSERVATION_BOUNDS[metric]
    if number < minimum or (maximum is not None and number > maximum):
        return None, "measurement_out_of_physical_bounds"
    return number, None


def validate_observation_payload(observations: dict[str, Any]) -> None:
    """API-level check; Rule 2 independently validates for non-API callers.

    Explicit quality faults remain eligible for *partial assessment* so a bad
    sensor does not hide otherwise usable soil measurements. Malformed values,
    invalid units and out-of-range measurements are rejected at the API edge.
    """
    for metric in OBSERVATION_BOUNDS:
        if metric not in observations:
            continue
        _, reason = inspect_observation(metric, observations[metric])
        if reason not in (None, "measurement_missing", "measurement_quality_invalid"):
            minimum, maximum = OBSERVATION_BOUNDS[metric]
            allowed = f"[{minimum}, {maximum}]" if maximum is not None else f">= {minimum}"
            raise ValueError(f"greenhouse_observations.{metric}: {reason}; expected {allowed} {OBSERVATION_UNITS[metric]}")
