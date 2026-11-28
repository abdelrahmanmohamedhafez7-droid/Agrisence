"""Rolling model input buffer with strict ordering and bounded cadence tolerance."""
from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta, timezone
import math
from typing import Dict, List, Optional

from config.settings import (SELECTED_FEATURES, REQUIRED_READINGS, READING_INTERVAL_MINUTES, READING_INTERVAL_TOLERANCE_SECONDS)


class ReadingIntervalRestarted(ValueError):
    """An accepted new-sequence seed after a cadence break.

    Unlike a rejected reading, this event intentionally changes buffer state.
    API callers must acknowledge that the reading *was stored* instead of
    reporting an ordinary failed write.
    """

    def __init__(self, delta_s: float, expected_s: float, tolerance_s: float):
        self.delta_s = delta_s
        self.expected_s = expected_s
        self.tolerance_s = tolerance_s
        super().__init__(
            f"Reading interval was {delta_s:.1f}s; expected {expected_s}s "
            f"(±{tolerance_s:.0f}s). Buffer restarted with this reading."
        )


class DataBuffer:
    def __init__(self, interval_tolerance_seconds: float = READING_INTERVAL_TOLERANCE_SECONDS,
                 reject_future_seconds: float = 30.0):
        if interval_tolerance_seconds < 0 or reject_future_seconds < 0:
            raise ValueError("Timestamp tolerances must be non-negative.")
        self.buffer = deque(maxlen=REQUIRED_READINGS)
        self.interval_tolerance_seconds = float(interval_tolerance_seconds)
        self.reject_future_seconds = float(reject_future_seconds)

    @staticmethod
    def _parse_timestamp(value):
        if isinstance(value, str):
            try:
                value = datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValueError("Timestamp must be valid ISO-8601.") from exc
        if not isinstance(value, datetime):
            raise TypeError("Timestamp must be a datetime or ISO string.")
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Timestamp must include timezone information.")
        return value

    def add_reading(self, reading: Dict) -> None:
        if not isinstance(reading, dict):
            raise TypeError("Reading must be a dictionary.")
        missing = [f for f in SELECTED_FEATURES if f not in reading]
        if missing:
            raise ValueError(f"Missing model features: {missing}")

        timestamp = self._parse_timestamp(reading.get("timestamp"))
        now = datetime.now(timezone.utc)
        future_seconds = (timestamp.astimezone(timezone.utc) - now).total_seconds()
        if future_seconds > self.reject_future_seconds:
            raise ValueError("Reading timestamp is too far in the future.")

        clean = {}
        for feature in SELECTED_FEATURES:
            value = reading[feature]
            # Do not coerce typed evidence or discard its diagnostic identity.
            # This boundary can also be called directly, bypassing the merger.
            from preprocessing.feature_compatibility import reject_b31_evidence
            reject_b31_evidence(feature, value)
            if isinstance(value, bool):
                raise ValueError(f"{feature} must be numeric.")
            try:
                number = float(value)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{feature} must be numeric.") from exc
            if not math.isfinite(number):
                raise ValueError(f"{feature} must be finite.")
            clean[feature] = number
        clean["timestamp"] = timestamp

        if self.buffer:
            previous = self.buffer[-1]["timestamp"]
            delta = (timestamp.astimezone(timezone.utc) - previous.astimezone(timezone.utc)).total_seconds()
            if delta <= 0:
                raise ValueError("Reading timestamp must be later than the previous reading.")
            expected = READING_INTERVAL_MINUTES * 60
            if abs(delta - expected) > self.interval_tolerance_seconds:
                # Do not mix sequences across a missing/irregular interval.
                self.buffer.clear()
                self.buffer.append(clean)
                raise ReadingIntervalRestarted(delta, expected, self.interval_tolerance_seconds)

        self.buffer.append(clean)

    def is_ready(self) -> bool:
        return len(self.buffer) == REQUIRED_READINGS

    def get_readings(self) -> Optional[List[Dict]]:
        return list(self.buffer) if self.is_ready() else None

    def get_feature_matrix(self) -> Optional[List[List[float]]]:
        readings = self.get_readings()
        if readings is None:
            return None
        return [[reading[feature] for feature in SELECTED_FEATURES] for reading in readings]

    def clear(self) -> None:
        self.buffer.clear()

    def __len__(self) -> int:
        return len(self.buffer)
