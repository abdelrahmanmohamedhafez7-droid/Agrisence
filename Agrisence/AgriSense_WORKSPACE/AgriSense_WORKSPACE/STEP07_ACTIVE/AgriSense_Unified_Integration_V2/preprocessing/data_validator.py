"""Validate the complete config-driven chronological model input contract."""
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import List

from config.settings import (
    SELECTED_FEATURES, REQUIRED_READINGS,
    READING_INTERVAL_MINUTES, READING_INTERVAL_TOLERANCE_SECONDS, BASE_DIR,
)


_BOUNDS_PATH = BASE_DIR / "config" / "feature_bounds.json"
try:
    _BOUNDS_CONFIG = json.loads(_BOUNDS_PATH.read_text(encoding="utf-8"))
except (OSError, json.JSONDecodeError) as exc:
    raise RuntimeError(f"Unable to load physical feature bounds: {exc}") from exc
if _BOUNDS_CONFIG.get("feature_order") != SELECTED_FEATURES:
    raise RuntimeError("Physical feature bounds order does not match the frozen model feature contract.")
_FEATURE_BOUNDS = _BOUNDS_CONFIG.get("bounds", {})
if set(_FEATURE_BOUNDS) != set(SELECTED_FEATURES):
    raise RuntimeError("Physical feature bounds must define every model input feature exactly once.")


class DataValidator:
    @staticmethod
    def _timestamp(value, index):
        if isinstance(value, str):
            try:
                value = datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValueError(f"Reading {index} timestamp must be valid ISO-8601.") from exc
        if not isinstance(value, datetime):
            raise ValueError(f"Reading {index} must contain a timestamp.")
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(f"Reading {index} timestamp must include timezone information.")
        return value.astimezone(timezone.utc)

    def validate(self, readings: List[dict]) -> List[List[float]]:
        if not isinstance(readings, list):
            raise TypeError("Readings must be provided as a list.")
        if len(readings) != REQUIRED_READINGS:
            raise ValueError(f"Expected {REQUIRED_READINGS} readings, got {len(readings)}.")

        feature_matrix = []
        timestamps = []
        for index, reading in enumerate(readings):
            if not isinstance(reading, dict):
                raise TypeError(f"Reading {index} must be a dictionary.")
            missing = [feature for feature in SELECTED_FEATURES if feature not in reading]
            if missing:
                raise ValueError(f"Reading {index} is missing features: {missing}")
            timestamps.append(self._timestamp(reading.get("timestamp"), index))
            row = []
            for feature in SELECTED_FEATURES:
                raw_value = reading[feature]
                # An evidence object is never an inference capability, even if
                # it claims matching dimensions or a caller supplies flags.
                if not isinstance(raw_value, (int, float, str)):
                    from preprocessing.feature_compatibility import reject_b31_evidence
                    reject_b31_evidence(feature, raw_value)
                if isinstance(raw_value, bool):
                    raise ValueError(f"Invalid numeric value for {feature} in reading {index}.")
                try:
                    value = float(raw_value)
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"Invalid numeric value for {feature} in reading {index}.") from exc
                if not math.isfinite(value):
                    raise ValueError(f"Non-finite value for {feature} in reading {index}.")
                bounds = _FEATURE_BOUNDS[feature]
                lower, upper = bounds.get("min"), bounds.get("max")
                if lower is not None and value < float(lower):
                    raise ValueError(
                        f"{feature}={value:g} in reading {index} is below the accepted minimum {lower} {bounds.get('unit', '')}."
                    )
                if upper is not None and value > float(upper):
                    raise ValueError(
                        f"{feature}={value:g} in reading {index} exceeds the accepted maximum {upper} {bounds.get('unit', '')}."
                    )
                allowed = bounds.get("allowed_values")
                if allowed:
                    tolerance = float(bounds.get("tolerance", 0.0))
                    nearest = min((float(candidate) for candidate in allowed), key=lambda candidate: abs(value - candidate))
                    if abs(value - nearest) > tolerance:
                        raise ValueError(
                            f"{feature} in reading {index} must be one of {allowed}; got {value:g}."
                        )
                    value = nearest
                row.append(value)
            feature_matrix.append(row)

        expected_seconds = READING_INTERVAL_MINUTES * 60
        for index, (previous, current) in enumerate(zip(timestamps, timestamps[1:]), start=1):
            delta = (current - previous).total_seconds()
            if delta <= 0:
                raise ValueError(f"Reading timestamps must increase; problem at reading {index}.")
            if abs(delta - expected_seconds) > READING_INTERVAL_TOLERANCE_SECONDS:
                raise ValueError(
                    f"Reading interval at index {index} is {delta:.1f}s; "
                    f"expected {expected_seconds}s ± {READING_INTERVAL_TOLERANCE_SECONDS}s."
                )
        return feature_matrix
