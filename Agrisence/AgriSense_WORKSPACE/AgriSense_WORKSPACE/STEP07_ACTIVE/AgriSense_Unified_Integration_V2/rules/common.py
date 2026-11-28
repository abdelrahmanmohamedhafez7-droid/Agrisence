
"""AgriSense AI - Shared utilities for Rule 3 and Rule 4."""

from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional
import json
import math


# =========================================================
# 1. RULE STATUSES
# =========================================================

OK = "suitable_per_available"
ADJUST = "needs_adjustment"
INSUFFICIENT = "insufficient_data"

RESULT_SCHEMA_VERSION = "1.0"

RESULT_STATUSES = frozenset({
    OK,
    ADJUST,
    INSUFFICIENT,
})

# Backward compatibility with the previous local common.py
STATUS_OK = "ok"
STATUS_WARNING = "warning"
STATUS_BLOCKED = "blocked"
STATUS_ERROR = "error"
STATUS_NEEDS_REVIEW = "needs_review"

VALID_STATUSES = {
    *RESULT_STATUSES,
    STATUS_OK,
    STATUS_WARNING,
    STATUS_BLOCKED,
    STATUS_ERROR,
    STATUS_NEEDS_REVIEW,
}


# =========================================================
# 2. UNITS
# =========================================================

TEMP_UNIT = "°C"
RH_UNIT = "%RH"
PPM_UNIT = "ppm"

PPFD_UNIT = "µmol/m²/s"
PPFD_UNITS = (
    PPFD_UNIT,
    "μmol/m²/s",
    "umol/m2/s",
)

VWC_UNIT = "%VWC"
VWC_UNITS = (
    VWC_UNIT,
    "m3/m3",
    "m³/m³",
    "cm3/cm3",
    "cm³/cm³",
    "fraction",
)


# =========================================================
# 3. COMMON READING STRUCTURE
# =========================================================

@dataclass
class Reading:
    value: Any
    unit: str
    timestamp: Any = None
    method: Optional[str] = None
    quality: Optional[str] = "ok"
    source: Optional[str] = None

    def to_dict(self) -> dict:
        timestamp = self.timestamp
        if isinstance(timestamp, datetime):
            timestamp = timestamp.isoformat()

        return {
            "value": self.value,
            "unit": self.unit,
            "timestamp": timestamp,
            "method": self.method,
            "quality": self.quality,
            "source": self.source,
        }


# =========================================================
# 4. COMMON RULE RESULT
# =========================================================

@dataclass
class Result:
    rule: str
    status: str
    reasons: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    references: list[Any] = field(default_factory=list)
    details: dict = field(default_factory=dict)
    data_sources: list[Any] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


# =========================================================
# 5. TIMESTAMP HELPERS
# =========================================================

def parse_timestamp(timestamp: Any) -> datetime:
    """Parse an ISO-8601 string or datetime. Timezone is mandatory."""

    if isinstance(timestamp, datetime):
        parsed = timestamp

    elif isinstance(timestamp, str) and timestamp.strip():
        try:
            parsed = datetime.fromisoformat(
                timestamp.strip().replace("Z", "+00:00")
            )
        except ValueError as exc:
            raise ValueError(
                f"Invalid timestamp format: {timestamp}"
            ) from exc

    else:
        raise ValueError("Timestamp must be a datetime or ISO-8601 string.")

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("Timestamp must include timezone information.")

    return parsed


def validate_timestamp(timestamp: Any) -> bool:
    parse_timestamp(timestamp)
    return True


def is_reading_fresh(
    timestamp: Any,
    max_age_seconds: float,
    now: Optional[datetime] = None,
) -> bool:
    """Return True only for a non-future reading within the age limit."""

    if (
        isinstance(max_age_seconds, bool)
        or not isinstance(max_age_seconds, (int, float))
        or not math.isfinite(float(max_age_seconds))
        or max_age_seconds < 0
    ):
        raise ValueError("max_age_seconds must be finite and non-negative.")

    reading_time = parse_timestamp(timestamp)
    current_time = now or datetime.now(timezone.utc)

    if current_time.tzinfo is None or current_time.utcoffset() is None:
        raise ValueError("Current time must include timezone information.")

    age = (
        current_time.astimezone(timezone.utc)
        - reading_time.astimezone(timezone.utc)
    ).total_seconds()

    return 0 <= age <= float(max_age_seconds)


# =========================================================
# 6. READING VALIDATION
# =========================================================

def check_reading(
    reading: Optional[Reading],
    *,
    now: Optional[datetime] = None,
    max_age_s: Optional[float] = None,
    units: Optional[list[str] | tuple[str, ...]] = None,
    lo: Optional[float] = None,
    hi: Optional[float] = None,
    methods: Optional[list[str] | tuple[str, ...]] = None,
) -> tuple[bool, str]:
    """
    Validate a Reading object.

    Returns:
        (True, "ok") when valid.
        (False, reason) when invalid.
    """

    if not isinstance(reading, Reading):
        return False, "reading is missing or is not a Reading object"

    value = reading.value

    if not isinstance(value, (int, float, str, bool)):
        from preprocessing.feature_compatibility import is_b31_evidence
        if is_b31_evidence(value):
            return False, "B3.1 evidence is not eligible as a rule scalar"

    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
    ):
        return False, "reading value must be a finite number"

    if not isinstance(reading.unit, str) or not reading.unit.strip():
        return False, "reading unit is missing or invalid"

    if units is not None and reading.unit not in units:
        return False, (
            f"unit mismatch: expected one of {list(units)}, "
            f"received {reading.unit!r}"
        )

    if methods is not None and reading.method not in methods:
        return False, (
            f"measurement method mismatch: expected one of {list(methods)}, "
            f"received {reading.method!r}"
        )

    if reading.quality not in (None, "ok", "good"):
        return False, f"reading quality is not acceptable: {reading.quality!r}"

    numeric_value = float(value)

    if lo is not None and numeric_value < lo:
        return False, f"reading is below the minimum allowed value ({lo})"

    if hi is not None and numeric_value > hi:
        return False, f"reading is above the maximum allowed value ({hi})"

    if max_age_s is not None:
        try:
            fresh = is_reading_fresh(
                reading.timestamp,
                max_age_s,
                now,
            )
        except (TypeError, ValueError) as exc:
            return False, str(exc)

        if not fresh:
            return False, "reading is stale or has a future timestamp"

    elif reading.timestamp is not None:
        try:
            parse_timestamp(reading.timestamp)
        except (TypeError, ValueError) as exc:
            return False, str(exc)

    return True, "ok"


def validate_reading(
    reading: dict,
    expected_unit: Optional[str] = None,
    max_age_seconds: Optional[float] = None,
    now: Optional[datetime] = None,
) -> bool:
    """Backward-compatible dictionary reading validator."""

    if not isinstance(reading, dict):
        raise TypeError("Reading must be a dictionary.")

    required = {"value", "unit", "timestamp"}
    missing = required - reading.keys()

    if missing:
        raise ValueError(f"Missing reading fields: {sorted(missing)}")

    item = Reading(
        value=reading["value"],
        unit=reading["unit"],
        timestamp=reading["timestamp"],
        method=reading.get("method"),
        quality=reading.get("quality", "ok"),
        source=reading.get("source"),
    )

    valid, reason = check_reading(
        item,
        now=now,
        max_age_s=max_age_seconds,
        units=[expected_unit] if expected_unit is not None else None,
    )

    if not valid:
        raise ValueError(reason)

    return True


# =========================================================
# 7. DATA SOURCE HELPER
# =========================================================

def sources_of(*readings) -> list[str]:
    """Return unique, non-empty source names from readings."""

    sources = []

    for reading in readings:
        if isinstance(reading, Reading):
            source = reading.source
            if isinstance(source, str) and source.strip():
                if source not in sources:
                    sources.append(source)

    return sources


# =========================================================
# 8. UNIT CONVERSION
# =========================================================

def to_vwc_pct(value: float, unit: str) -> float:
    """
    Convert supported volumetric water content units to percentage.

    No conversion is guessed for unsupported units.
    """

    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
    ):
        raise ValueError("VWC value must be a finite number.")

    value = float(value)

    if unit == "%VWC":
        result = value

    elif unit in ("m3/m3", "m³/m³", "cm3/cm3", "cm³/cm³", "fraction"):
        result = value * 100.0

    else:
        raise ValueError(f"Unsupported VWC unit: {unit!r}")

    if not 0 <= result <= 100:
        raise ValueError("Converted VWC must be between 0 and 100%.")

    return result


UNIT_CONVERSIONS = {
    ("C", "F"): lambda value: (value * 9 / 5) + 32,
    ("°C", "°F"): lambda value: (value * 9 / 5) + 32,
    ("F", "C"): lambda value: (value - 32) * 5 / 9,
    ("°F", "°C"): lambda value: (value - 32) * 5 / 9,
    ("m/s", "km/h"): lambda value: value * 3.6,
    ("km/h", "m/s"): lambda value: value / 3.6,
    ("Pa", "kPa"): lambda value: value / 1000,
    ("kPa", "Pa"): lambda value: value * 1000,
}


def convert_unit(
    value: float,
    from_unit: str,
    to_unit: str,
) -> float:
    """Convert only explicitly supported units."""

    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
    ):
        raise ValueError("Value must be a finite number.")

    value = float(value)

    if from_unit == to_unit:
        return value

    conversion = UNIT_CONVERSIONS.get((from_unit, to_unit))

    if conversion is None:
        raise ValueError(
            f"Unsupported conversion: {from_unit} to {to_unit}."
        )

    return conversion(value)


# =========================================================
# 9. JSON PROFILE LOADING
# =========================================================

def load_json(file_path: str | Path) -> dict:
    """Load a JSON profile from the supplied path."""

    path = Path(file_path)

    if not path.is_absolute() and not path.exists():
        config_path = Path("config") / path
        if config_path.exists():
            path = config_path

    if not path.exists():
        raise FileNotFoundError(f"Profile file not found: {path}")

    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, dict):
        raise ValueError("Profile JSON root must be an object/dictionary.")

    return data


# =========================================================
# 10. RESULT VALIDATION
# =========================================================

def validate_result(result: Any) -> bool:
    """Validate the shared Rule result contract."""

    if isinstance(result, Result):
        result = result.to_dict()

    if not isinstance(result, dict):
        raise TypeError("Rule result must be a dictionary or Result.")

    required = {
        "rule",
        "status",
        "reasons",
        "missing",
        "references",
        "details",
        "data_sources",
    }

    missing = required - result.keys()

    if missing:
        raise ValueError(f"Missing result fields: {sorted(missing)}")

    if not isinstance(result["rule"], str) or not result["rule"].strip():
        raise ValueError("Result rule must be a non-empty string.")

    if result["status"] not in VALID_STATUSES:
        raise ValueError(f"Invalid result status: {result['status']}")

    for name in ("reasons", "missing", "references", "data_sources"):
        if not isinstance(result[name], list):
            raise ValueError(f"Result field '{name}' must be a list.")

    if not isinstance(result["details"], dict):
        raise ValueError("Result details must be a dictionary.")

    return True


# =========================================================
# 11. RESULT CREATION
# =========================================================

def create_result(
    rule: str,
    status: str,
    reasons: Optional[list] = None,
    missing: Optional[list] = None,
    references: Optional[list] = None,
    details: Optional[dict] = None,
    data_sources: Optional[list] = None,
) -> Result:

    result = Result(
        rule=rule,
        status=status,
        reasons=list(reasons) if reasons is not None else [],
        missing=list(missing) if missing is not None else [],
        references=list(references) if references is not None else [],
        details=dict(details) if details is not None else {},
        data_sources=list(data_sources) if data_sources is not None else [],
    )

    validate_result(result)
    return result
