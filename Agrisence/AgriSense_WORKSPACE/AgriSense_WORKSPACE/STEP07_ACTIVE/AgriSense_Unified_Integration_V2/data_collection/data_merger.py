"""Merge canonical sensor and API features without silent overwrites."""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from typing import Any

from config.settings import SELECTED_FEATURES, MAX_EXTERNAL_SOURCE_SKEW_SECONDS, BASE_DIR

_MAPPING_PATH = BASE_DIR / "config" / "feature_mapping.json"

# Canonical expected units declared by the mapped sources. Features with no
# documented canonical unit (VentLee, Ventwind, Windsp, Rain) are NOT assigned
# an invented unit.
_EXPECTED_UNITS: dict[str, str] = {}
_MAPPING_READ = False


def _expected_units() -> dict[str, str]:
    global _MAPPING_READ
    if _MAPPING_READ:
        return _EXPECTED_UNITS
    try:
        with _MAPPING_PATH.open("r", encoding="utf-8") as stream:
            mapping = json.load(stream)
        for feature, feature_config in mapping.get("features", {}).items():
            for source in feature_config.get("sources", []) or []:
                candidate = source.get("unit")
                if isinstance(candidate, str) and candidate.strip():
                    _EXPECTED_UNITS[feature] = candidate
                    break
    except (OSError, json.JSONDecodeError):
        # A broken mapping file is surfaced by SensorsManager; the merger stays
        # usable for scalar payloads it can always handle.
        pass
    _MAPPING_READ = True
    return _EXPECTED_UNITS


def expected_units() -> dict[str, str]:
    """The canonical units the merger validates, for callers that must store them.

    A durable row has to say what a number means. This exposes the mapping's own units rather
    than letting a caller invent one; a feature with no documented unit is absent here too.
    """
    return dict(_expected_units())


class DataMerger:
    def __init__(self, max_source_skew_seconds: float = MAX_EXTERNAL_SOURCE_SKEW_SECONDS):
        if max_source_skew_seconds < 0:
            raise ValueError("max_source_skew_seconds cannot be negative.")
        self.max_source_skew_seconds = float(max_source_skew_seconds)
        self._expected_units = _expected_units()

    @staticmethod
    def _timestamp(value: Any) -> datetime:
        if isinstance(value, str):
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Source timestamps must be timezone-aware ISO-8601 values.")
        return value

    def _value(self, value: Any, feature: str) -> float:
        if isinstance(value, dict):
            if value.get("quality", "ok") not in ("ok", "good", "valid"):
                raise ValueError(f"Feature '{feature}' has unacceptable quality.")
            expected_unit = self._expected_units.get(feature)
            if expected_unit:
                actual_unit = value.get("unit")
                if actual_unit is None:
                    raise ValueError(f"Feature '{feature}' must include unit {expected_unit!r}.")
                if actual_unit != expected_unit:
                    raise ValueError(
                        f"Feature '{feature}' unit mismatch: expected {expected_unit!r}, got {actual_unit!r}."
                    )
            value = value.get("value")
        if isinstance(value, bool):
            raise ValueError(f"Feature '{feature}' must be numeric.")
        if not isinstance(value, (int, float, str)):
            from preprocessing.feature_compatibility import reject_b31_evidence
            reject_b31_evidence(feature, value)
        try:
            number = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Feature '{feature}' must be numeric.") from exc
        if not math.isfinite(number):
            raise ValueError(f"Feature '{feature}' must be finite.")
        return number

    def merge(self, sensor_data: dict[str, Any],
              api_data: dict[str, dict[str, Any]]) -> dict[str, Any]:
        if not isinstance(sensor_data, dict) or not isinstance(api_data, dict):
            raise TypeError("sensor_data and api_data must be dictionaries.")

        merged = {k: v for k, v in sensor_data.items() if k != "timestamp"}
        sensor_timestamp = self._timestamp(sensor_data.get("timestamp"))
        for provider_name, provider_data in api_data.items():
            if not isinstance(provider_data, dict):
                raise TypeError(f"Provider '{provider_name}' must return an object.")
            if "error" in provider_data:
                continue
            provider_timestamp = provider_data.get("timestamp")
            if provider_timestamp is not None:
                provider_timestamp = self._timestamp(provider_timestamp)
                skew = abs((provider_timestamp - sensor_timestamp).total_seconds())
                if skew > self.max_source_skew_seconds:
                    raise ValueError(
                        f"Provider '{provider_name}' data is not time-aligned "
                        f"({skew:.1f}s skew; maximum {self.max_source_skew_seconds:.1f}s)."
                    )
            for key, value in provider_data.items():
                if key in {"timestamp", "source", "quality", "metadata"}:
                    continue
                if key not in SELECTED_FEATURES:
                    raise ValueError(f"Provider '{provider_name}' returned unknown feature '{key}'.")
                if key in merged:
                    left = self._value(merged[key], key)
                    right = self._value(value, key)
                    if not math.isclose(left, right, rel_tol=1e-7, abs_tol=1e-7):
                        raise ValueError(f"Conflicting feature '{key}' from provider '{provider_name}'.")
                    continue
                merged[key] = value

        missing = [feature for feature in SELECTED_FEATURES if feature not in merged]
        if missing:
            raise ValueError(f"Missing required model features: {missing}")

        result = {feature: self._value(merged[feature], feature) for feature in SELECTED_FEATURES}
        result["timestamp"] = sensor_timestamp
        return result
