"""Merge canonical sensor and API features without silent overwrites."""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

from config.settings import SELECTED_FEATURES, MAX_EXTERNAL_SOURCE_SKEW_SECONDS


class DataMerger:
    def __init__(self, max_source_skew_seconds: float = MAX_EXTERNAL_SOURCE_SKEW_SECONDS):
        if max_source_skew_seconds < 0:
            raise ValueError("max_source_skew_seconds cannot be negative.")
        self.max_source_skew_seconds = float(max_source_skew_seconds)

    @staticmethod
    def _timestamp(value: Any) -> datetime:
        if isinstance(value, str):
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Source timestamps must be timezone-aware ISO-8601 values.")
        return value

    @staticmethod
    def _value(value: Any, feature: str) -> float:
        if isinstance(value, dict):
            if value.get("quality", "ok") not in ("ok", "good", "valid"):
                raise ValueError(f"Feature '{feature}' has unacceptable quality.")
            value = value.get("value")
        if isinstance(value, bool):
            raise ValueError(f"Feature '{feature}' must be numeric.")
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
