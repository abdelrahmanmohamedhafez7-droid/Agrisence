"""External weather source abstraction for the pre-planting and monitoring journeys.

Design goals
------------
* One source of truth: weather values presented to Rule 2, the outdoor stress
  screening and the combined advisory ranking are all derived from this module.
* Deterministic by default: the shipped fixture provider returns fixed,
  reproducible readings that are explicitly labeled as non-live fixtures.
* Honest failure handling: provider errors, stale readings, missing data,
  invalid payloads and future timestamps are reported as such — never silently
  substituted with a fabricated value, never assigned "current time".
* Provenance: every reading carries {source, provider, fetched_at, freshness_s,
  units} so downstream code can report exactly what it used.
* Freshness is verified: timestamps are parsed and checked; there is no clamping
  of future dates or invisible "now" substitution.

The module intentionally does NOT authorize planting or certify any crop.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any

DEFAULT_FIXTURES = Path(__file__).resolve().parents[1] / "config" / "weather_fixtures.json"

# A single external weather observation is treated as fresh only when it is
# no older than this age. Older readings are explicitly stale and are never
# passed to the scoring engine as current data.
DEFAULT_FRESHNESS_SECONDS = 24 * 3600

# A small grace window is allowed for clock skew between the sensor/client and
# the server. Any timestamp beyond this horizon is reported as future-dated,
# which is never treated as fresh evidence.
FUTURE_GRACE_SECONDS = 60.0

MAX_TEMPERATURE_C = 65.0
MIN_TEMPERATURE_C = -50.0

# Acceptable units for the temperature criterion. Anything else is invalid.
TEMPERATURE_UNITS = {"°C", "C", "celsius", "CELSIUS", "c"}

# Explicitly recognised wind-speed units. A value declared in m/s is converted
# to km/h (x3.6) with provenance; anything else is never silently relabeled.
_KMH_UNITS = {"km/h", "kmh", "km/hr", "km/hour", "km/hours", "km h-1", "km h\u207b\u00b9", "kmph"}
_MS_UNITS = {"m/s", "ms", "m/sec", "m/second", "meter/s", "meter/sec", "meter/second", "m sec-1"}

# Documented unit families for optional forecast/current sub-fields. Only
# documented units are accepted; an explicit incompatible unit is rejected
# (never silently relabeled).
_PRECIP_MM_UNITS = {"mm", "millimeter", "millimeters"}
_RH_PCT_UNITS = {"%", "percent", "pct"}


def _first_declared_unit(*values):
    """Return the first explicitly-provided unit value (a blank string is
    preserved, not skipped), so downstream validation fails closed instead
    of silently falling back. Returns None only when NOTHING was provided."""
    for v in values:
        if isinstance(v, str) and v.strip():
            return v
    for v in values:
        if v is not None:
            return v
    return None


def _declared_unit_ok(unit, allowed_units):
    """Return True when the declared unit is absent (None — the key-name
    contract documents the value) or a supported unit in `allowed_units`.
    Any other value — a blank string, a non-string, or an incompatible —
    fails closed; it is never silently relabeled as documented."""
    if unit is None:
        return True
    if not isinstance(unit, str):
        return False
    unit_s = unit.strip().lower()
    return bool(unit_s) and unit_s in allowed_units


def _wind_speed_kmh(value, unit):
    """Validate/convert a wind-speed value to km/h.

    Returns (kmh, provenance): provenance is 'as_is_kmh' or 'converted_from_ms'.
    Returns (None, None) when the unit is missing or unsupported: the
    measurement is honestly omitted (never relabeled as km/h).
    """
    if unit is None:
        return None, None
    if not isinstance(unit, str):
        return None, None
    key = unit.strip().lower()
    if key in _KMH_UNITS:
        return float(value), "as_is_kmh"
    if key in _MS_UNITS:
        return float(value) * 3.6, "converted_from_ms"
    return None, None


# ---------------------------------------------------------------------------
# Central wind-speed unit policy (fail-closed)
# ---------------------------------------------------------------------------
# Documented key conventions:
#   wind_speed_kmh — documented km/h
#   wind_speed_ms  — documented m/s
# Generic keys (wind_speed, wind_speed_10m) document NOTHING — an explicit
# declared unit is required, otherwise the measurement fails closed and is
# never assumed to be km/h or m/s.
#
# A named documented key must NOT be re-interpreted by a conflicting explicit
# declaration: the physical meaning of the value is whatever the key name
# says. An explicit declaration that disagrees with the documented key is
# contradictory and fails closed — the value is never silently re-interpreted
# as the other unit. An explicit declaration that agrees is simply recorded.
#
# Every declared wind-unit key (wind_unit, wind_speed_unit, wind_speed_kmh_unit,
# wind_speed_ms_unit, wind_speed_10m_unit) is inspected: all declarations must
# be strings, must not be blank, must not be unsupported, and must agree on the
# unit family (km/h or m/s). Disagreement, blank/non-string, or unsupported
# declarations all fail closed.
_WIND_VALUE_KEYS = ("wind_speed_kmh", "wind_speed_ms", "wind_speed", "wind_speed_10m")
_WIND_DECLARATION_KEYS = ("wind_unit", "wind_speed_unit", "wind_speed_kmh_unit",
                          "wind_speed_ms_unit", "wind_speed_10m_unit")


def _wind_family_of(unit_raw):
    """Return the unit family ('kmh' or 'ms') a unit declaration names, or
    None when it is missing, blank, non-string, or unsupported."""
    if not isinstance(unit_raw, str):
        return None
    key = unit_raw.strip().lower()
    if not key:
        return None
    if key in _KMH_UNITS:
        return "kmh"
    if key in _MS_UNITS:
        return "ms"
    return None


def _wind_field_resolution(payload):
    """Resolve ONE wind-speed value from a single payload/entry dict.

    Returns a 4-tuple:
      (kmh, note, reason, present)
      - (value, note, None, True)  — accepted; note is provenance text or None
      - (None, None, reason, True) — wind present but unusable (fail closed)
      - (None, None, None, False)  — no wind present in the payload

    `reason` is a stable machine-readable reason:
      wind_unit_missing        — no value or no explicit unit on a generic key
      wind_unit_blank          — declaration present but blank/whitespace
      wind_unit_unsupported    — declaration is non-string, unsupported, or blank-vs-family mismatch
      wind_unit_contradictory  — declarations disagree on the unit family, or a
                                 declaration conflicts with the documented key
      wind_not_numeric         — value key present but not a number
      wind_out_of_range        — |value| outside the documented 0..200 km/h window
    """
    if not isinstance(payload, dict):
        return None, None, None, False

    declarations = [payload.get(k) for k in _WIND_DECLARATION_KEYS
                    if payload.get(k) is not None]
    family = None
    if declarations:
        if any(not isinstance(d, str) for d in declarations):
            return None, None, "wind_unit_unsupported", True
        declared_keys = {d.strip().lower() for d in declarations}
        if any(not k for k in declared_keys):
            return None, None, "wind_unit_blank", True
        families = set()
        for k in declared_keys:
            fam = _wind_family_of(k)
            if fam is None:
                return None, None, "wind_unit_unsupported", True
            families.add(fam)
        if len(families) > 1:
            return None, None, "wind_unit_contradictory", True
        family = next(iter(families))

    # Which value key is present? Documented keys first (documented convention),
    # then generic keys (require an explicit declared unit).
    used_key = None
    for key in _WIND_VALUE_KEYS:
        if payload.get(key) is not None:
            used_key = key
            break
    if used_key is None:
        return None, None, None, False

    raw_value = payload.get(used_key)
    value = _number(raw_value)
    if value is None:
        return None, None, "wind_not_numeric", True

    if used_key == "wind_speed_kmh":
        # `wind_speed_kmh` documents km/h. A declaration that disagrees is
        # contradictory; a declaration that agrees is recorded. An absent
        # declaration is accepted via the key-name convention.
        if family is not None and family != "kmh":
            return None, None, "wind_unit_contradictory", True
        kmh = float(value)
        note = None
    elif used_key == "wind_speed_ms":
        # `wind_speed_ms` documents m/s. Same conflict rule.
        if family is not None and family != "ms":
            return None, None, "wind_unit_contradictory", True
        kmh = float(value) * 3.6  # documented m/s convention (x3.6)
        note = "converted from m/s (x3.6)"
    else:
        # Generic key: nothing about the value is documented by the name —
        # an explicit declared unit is required, otherwise fail closed.
        if family is None:
            return None, None, "wind_unit_missing", True
        if family == "kmh":
            kmh = float(value)
            note = None
        else:
            kmh = float(value) * 3.6
            note = "converted from m/s (x3.6)"

    if not (0.0 <= kmh <= 200.0):
        return None, None, "wind_out_of_range", True
    return kmh, note, None, True


class WeatherProviderError(RuntimeError):
    """Raised when a provider cannot return a usable reading."""
    pass


def _aware_now(now: Any = None) -> datetime:
    if isinstance(now, datetime):
        value = now
    elif isinstance(now, str):
        try:
            value = datetime.fromisoformat(now.replace("Z", "+00:00"))
        except ValueError as exc:
            raise WeatherProviderError("now must be an ISO-8601 datetime") from exc
    else:
        value = datetime.now(timezone.utc)
    if value.tzinfo is None or value.utcoffset() is None:
        raise WeatherProviderError("now must be timezone-aware")
    return value.astimezone(timezone.utc)


def _parse_ts(value: Any) -> datetime | None:
    """Parse an ISO-8601 timestamp to a timezone-aware UTC datetime.

    Returns None for anything that is not an unambiguous, parseable,
    timezone-aware timestamp. Never guesses the current time.
    """
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    if dt.tzinfo is None or dt.utcoffset() is None:
        return None
    return dt.astimezone(timezone.utc)


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _reading_payload(temperature_c: float, *, source: str, provider: str,
                     fetched_at: datetime | None, units: str | None = "°C",
                     unit_verified: bool = True,
                     unit_source: str = "explicit") -> dict:
    return {
        "air_temperature_c": round(float(temperature_c), 2),
        "unit": units,
        "source": source,
        "provider": provider,
        "fetched_at": fetched_at.isoformat() if fetched_at is not None else None,
        "unit_verified": bool(unit_verified),
        "unit_source": unit_source,
    }


def _freshness_s(fetched_at: datetime | None, now: datetime) -> float | None:
    """Age of a reading in seconds. Negative when the timestamp is future.

    NEVER clamps future dates to zero: a future timestamp is explicitly a
    future-dated reading, not a zero-age fresh one.
    """
    if fetched_at is None:
        return None
    return (now - fetched_at).total_seconds()


# ---------------------------------------------------------------------------
# Central eligibility contract (M1-A)
# ---------------------------------------------------------------------------

_TRUSTED_UNIT_SOURCES = {"explicit", "explicit_key_celsius", "provider_contract_celsius"}


def weather_scoring_eligible(reading, *, now: Any = None,
                             max_age_s: float = DEFAULT_FRESHNESS_SECONDS) -> dict:
    """Decide whether a weather reading is eligible for scoring.

    Central, explicit contract shared by Rule 2, the outdoor stress screen and
    advisory ordering. Timestamp freshness is NOT sufficient: a reading must
    also be measurements-valid (finite, plausible temperature; explicitly
    supported unit; identifiable provenance; not future-dated; within window).

    Returns {eligible, provisional, reason, source_key, checks}. A raw legacy
    payload is treated as eligible ONLY for explicitly-Celsius-named keys, and
    is reported provisional (not verified). Anything else is not eligible.
    """
    if not isinstance(reading, dict):
        return {"eligible": False, "provisional": False,
                "reason": "weather must be an object", "source_key": None,
                "checks": {"dict": False}}
    status = reading.get("status")
    value, key = None, None
    for k in ("air_temperature_c", "air_temperature", "temperature_2m",
              "temperature", "current"):
        raw = reading.get(k)
        if isinstance(raw, dict):
            raw = raw.get("air_temperature_c", raw.get("temperature_2m", raw.get("value")))
        numeric = _number(raw)
        if numeric is not None:
            value, key = numeric, k
            break
    if value is None:
        return {"eligible": False, "provisional": False,
                "reason": "weather_temperature_missing", "source_key": None,
                "checks": {"temperature": False}}
    if not (MIN_TEMPERATURE_C <= value <= MAX_TEMPERATURE_C):
        return {"eligible": False, "provisional": False,
                "reason": "weather_temperature_out_of_range",
                "source_key": key,
                "checks": {"temperature": False, "range": False}}
    checks = {"temperature": True, "range": True}
    if status is None:
        # Raw legacy numeric payload, not a resolved reading. Explicitly-Celsius
        # keys are the documented compatibility path: score them, but honestly
        # label them provisional (unverified provenance). Anything else is not
        # eligible -- it must not masquerade as verified scoring evidence.
        if key in ("air_temperature_c", "temperature_2m"):
            return {"eligible": True, "provisional": True,
                    "reason": "legacy_explicit_celsius_unverified",
                    "source_key": key, "checks": checks}
        return {"eligible": False, "provisional": False,
                "reason": "legacy_ambiguous_key_unverified",
                "source_key": key, "checks": checks}
    if status != "fresh":
        return {"eligible": False, "provisional": False,
                "reason": {
                    "stale": "weather_timestamp_stale",
                    "future_dated": "weather_timestamp_future",
                    "unverified": "weather_timestamp_unverified",
                    "missing": "weather_temperature_missing",
                    "invalid": "weather_temperature_invalid",
                    "provider_failure": "weather_provider_unavailable",
                }.get(status, "weather_not_usable"),
                "source_key": key, "checks": checks}
    # status == "fresh": full measurement validity required.
    if not reading.get("unit_verified"):
        return {"eligible": False, "provisional": False,
                "reason": "weather_unit_unverified", "source_key": key,
                "checks": {**checks, "unit_verified": False}}
    unit_source = reading.get("unit_source")
    if unit_source is not None and unit_source not in _TRUSTED_UNIT_SOURCES:
        return {"eligible": False, "provisional": False,
                "reason": "weather_unit_source_untrusted",
                "source_key": key, "checks": {**checks, "unit_source": False}}
    provenance = reading.get("provenance") if isinstance(reading.get("provenance"), dict) else {}
    source = reading.get("source") or provenance.get("source")
    provider = reading.get("provider") or provenance.get("provider")
    if not source or not provider:
        return {"eligible": False, "provisional": False,
                "reason": "weather_provenance_missing", "source_key": key,
                "checks": {**checks, "provenance": False}}
    fetched_raw = reading.get("fetched_at")
    if fetched_raw is None:
        fetched_raw = provenance.get("fetched_at")
    fetched_at = _parse_ts(fetched_raw) if fetched_raw is not None else None
    if fetched_at is None:
        return {"eligible": False, "provisional": False,
                "reason": "weather_timestamp_unparseable",
                "source_key": key, "checks": {**checks, "timestamp": False}}
    now_dt = _aware_now(now) if now is not None else datetime.now(timezone.utc)
    age = _freshness_s(fetched_at, now_dt)
    if age is None or age < -FUTURE_GRACE_SECONDS or age > max_age_s:
        return {"eligible": False, "provisional": False,
                "reason": "weather_outside_freshness_window",
                "source_key": key, "checks": {**checks, "freshness": False}}
    return {"eligible": True, "provisional": False, "reason": None,
            "source_key": key,
            "checks": {**checks, "unit_verified": True, "provenance": True,
                       "freshness": True}}


def _unit_config_error(exc) -> None:
    raise WeatherProviderError(str(exc))


# ---------------------------------------------------------------------------
# Trusted farm location configuration (M1-C.3)
# ---------------------------------------------------------------------------

DEFAULT_FARM_LOCATIONS = Path(__file__).resolve().parents[1] / "config" / "farm_locations.json"

# Requests whose explicit coordinates disagree with the trusted configured
# location beyond this threshold are reported as a location conflict, never
# silently preferred.
LOCATION_CONFLICT_THRESHOLD_DEG = 0.5

_FARM_LOCATIONS_CACHE: dict | None = None


def load_farm_locations(path: str | Path | None = None, *, strict: bool = False) -> dict[str, dict]:
    """Load the trusted, application-configured farm location map.

    Schema: {"farms": {farm_name: {"latitude": float, "longitude": float,
        "region": optional str, "pinned": optional bool}}}. Missing or
    unreadable file is honest empty configuration (never fabricated).
    Farm names are normalized to stripped lowercase.
    """
    global _FARM_LOCATIONS_CACHE
    from pathlib import Path as _Path
    src = _Path(path) if path else DEFAULT_FARM_LOCATIONS
    if strict:
        # Advisory weather may tolerate a missing file; calendar authority must
        # distinguish an absent optional default from explicitly broken config.
        from services.persistence import TrustedTimezoneUnavailable
        def unique_pairs(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise TrustedTimezoneUnavailable("Duplicate trusted configuration key")
                result[key] = value
            return result
        try:
            data = json.loads(src.read_text(encoding="utf-8"), object_pairs_hook=unique_pairs)
        except FileNotFoundError as exc:
            if path is None:
                return {}
            raise TrustedTimezoneUnavailable("Trusted configuration unavailable") from exc
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise TrustedTimezoneUnavailable("Trusted configuration unavailable") from exc
        if not isinstance(data, dict) or not isinstance(data.get("farms"), dict):
            raise TrustedTimezoneUnavailable("Invalid trusted farm configuration")
        seen = set()
        for name, entry in data["farms"].items():
            if not isinstance(name, str) or not name.strip() or not isinstance(entry, dict):
                raise TrustedTimezoneUnavailable("Invalid trusted farm entry")
            key = name.strip().lower()
            if key in seen:
                raise TrustedTimezoneUnavailable("Ambiguous trusted farm identity")
            seen.add(key)
            if "timezone" in entry:
                tz = entry["timezone"]
                if not isinstance(tz, str) or not tz.strip():
                    raise TrustedTimezoneUnavailable("Invalid trusted timezone")
                from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
                try:
                    ZoneInfo(tz.strip())
                except (ZoneInfoNotFoundError, ValueError) as exc:
                    raise TrustedTimezoneUnavailable("Invalid trusted timezone") from exc
    else:
        try:
            data = json.loads(src.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        if not isinstance(data, dict):
            return {}
    farms = data.get("farms") if isinstance(data.get("farms"), dict) else {}
    out: dict[str, dict] = {}
    for name, entry in farms.items():
        if not isinstance(name, str) or not name.strip():
            continue
        if not isinstance(entry, dict):
            continue
        key = name.strip().lower()
        clean: dict = {}
        lat = _number(entry.get("latitude"))
        lon = _number(entry.get("longitude"))
        if lat is not None and lon is not None:
            clean["latitude"] = lat
            clean["longitude"] = lon
        region = entry.get("region")
        if isinstance(region, str) and region.strip():
            clean["region"] = region.strip().lower()
        tz = entry.get("timezone")
        if isinstance(tz, str) and tz.strip():
            # Trusted, explicitly configured per-farm calendar timezone (P0-1).
            # Validated at use time; an unparseable value is rejected honestly.
            clean["timezone"] = tz.strip()
        if entry.get("pinned") is True:
            clean["pinned"] = True
        if clean:
            out[key] = clean
    return out


def trusted_farm_timezone(farm):
    """Resolve trusted per-farm timezone without advisory-weather fallback."""
    import os
    from services.persistence import GreenhouseStore, TrustedTimezoneUnavailable
    explicit = os.environ.get("AGRISENCE_FARM_LOCATIONS")
    if explicit is not None and not explicit.strip():
        raise TrustedTimezoneUnavailable("Invalid trusted configuration path")
    locations = load_farm_locations(explicit, strict=True)
    if farm is None:
        return None
    if not isinstance(farm, str) or not farm.strip():
        raise TrustedTimezoneUnavailable("Invalid trusted farm identity")
    entry = locations.get(farm.strip().lower())
    if not entry or "timezone" not in entry:
        return None
    return GreenhouseStore._resolve_timezone(entry["timezone"], "farm timezone")


def reset_farm_locations_cache() -> None:
    global _FARM_LOCATIONS_CACHE
    _FARM_LOCATIONS_CACHE = None


def resolve_farm_location(farm: Any, *, request_latitude: Any = None,
                           request_longitude: Any = None,
                           configured_locations: dict | None = None) -> dict:
    """Resolve the effective location for the effective farm scope.

    Priority: trusted configured location for the farm > request-explicit
    coordinates > explicit request region > app-configured default location.
    Never invents coordinates from a farm name (G-C3).
    """
    farm_key = str(farm).strip().lower() if isinstance(farm, str) else None
    trusted = None
    if farm_key:
        locations = configured_locations if configured_locations is not None else load_farm_locations()
        trusted = locations.get(farm_key)
    request_lat = _number(request_latitude)
    request_lon = _number(request_longitude)
    if trusted:
        tlat = trusted.get("latitude")
        tlon = trusted.get("longitude")
        located = tlat is not None and tlon is not None
        if located and request_lat is not None and request_lon is not None:
            if abs(request_lat - tlat) > LOCATION_CONFLICT_THRESHOLD_DEG or abs(request_lon - tlon) > LOCATION_CONFLICT_THRESHOLD_DEG:
                return {
                    "status": "location_conflict",
                    "reason": (
                        f"request-explicit coordinates ({request_lat},{request_lon}) conflict with "
                        f"the trusted configured location ({tlat},{tlon}) for farm {farm_key!r}"
                    ),
                    "latitude": tlat, "longitude": tlon,
                    "region": trusted.get("region"),
                    "source": "trusted_farm_config",
                }
        if located:
            return {"status": "ok", "latitude": tlat, "longitude": tlon,
                    "source": "trusted_farm_config", "region": trusted.get("region"),
                    "pinned": trusted.get("pinned") is True}
        # Trusted entry with only a region: trusted region resolution.
        return {"status": "ok", "latitude": None, "longitude": None,
                "source": "trusted_farm_config", "region": trusted.get("region"),
                "pinned": trusted.get("pinned") is True}
    if request_lat is not None and request_lon is not None:
        if not (-90 <= request_lat <= 90) or not (-180 <= request_lon <= 180):
            return {"status": "invalid_location",
                    "reason": f"request coordinates out of range: lat={request_lat}, lon={request_lon}"}
        return {"status": "ok", "latitude": request_lat, "longitude": request_lon,
                "source": "request_explicit", "region": None, "pinned": None}
    if request_lat is not None or request_lon is not None:
        return {"status": "invalid_location",
                "reason": "request coordinates must include both latitude and longitude"}
    return {"status": "no_location", "reason": "no coordinates or trusted region configured for the farm",
            "latitude": None, "longitude": None, "source": None, "region": None, "pinned": None}


def location_for(farm: Any, *, request_latitude=None, request_longitude=None,
                 request_region: str | None = None, config_latitude=None,
                 config_longitude=None, config_region: str | None = None,
                 configured_locations: dict | None = None) -> dict:
    """Resolve the effective weather location across the full policy chain.

    Priority: trusted farm config > request explicit coordinates > request
    region > config coordinates > config region. Never invents coordinates.
    """
    loc = resolve_farm_location(farm, request_latitude=request_latitude,
                                request_longitude=request_longitude,
                                configured_locations=configured_locations)
    if loc.get("status") == "location_conflict":
        return loc
    if loc.get("status") == "ok":
        # Either a trusted entry (with or without explicit coordinates), or
        # valid explicit request coordinates. Both are trusted/authoritative
        # for the request and are never overridden by region/config defaults.
        return loc
    if loc.get("status") == "invalid_location":
        # Invalid explicit request coordinates (out of range, partial, or
        # non-numeric) must NEVER silently fall back to a region or a config
        # default: the explicit request is rejected honestly instead.
        return loc
    # No trusted farm entry, no explicit coordinates: explicit request region
    # wins over the config coordinate pair (documented policy). Config explicit
    # coordinates beat the config region, which is the last-resort fallback.
    if request_region:
        return {"status": "ok", "latitude": None, "longitude": None,
                "source": "request_region", "region": request_region}
    lat = _number(config_latitude)
    lon = _number(config_longitude)
    if lat is not None and lon is not None:
        if not (-90 <= lat <= 90) or not (-180 <= lon <= 180):
            return {"status": "invalid_location",
                    "reason": f"configured coordinates out of range: lat={lat}, lon={lon}"}
        return {"status": "ok", "latitude": lat, "longitude": lon,
                "source": "config_explicit", "region": None}
    if config_region:
        return {"status": "ok", "latitude": None, "longitude": None,
                "source": "config_region", "region": config_region}
    return {"status": "missing_location",
            "reason": "no farm location, no explicit coordinates, no region configured",
            "latitude": None, "longitude": None, "source": None, "region": None}


class FixtureWeatherProvider:
    """Deterministic, offline fixture provider.

    Reads a fixtures file that can be injected per-region for deterministic
    tests and offline development. Never talks to the network. The fixture is
    explicitly NOT live data.

    Freshness anchor (honest and time-stable): each fixture entry may declare
    an `age_seconds` (a known age relative to the effective `now` passed in by
    the caller, defaulting to `default_age_seconds`). With `age_seconds`
    present the fixture is anchored to the caller's effective now, so offline
    fixture readings do not age past the freshness window as wall-clock time
    passes. An explicit static `fetched_at` is still honored verbatim when
    present. Fixtures never masquerade as live measurements; the reading
    carries `provider="fixture"` and the same freshness contract as any other
    provider.
    """

    def __init__(self, fixtures_path: str | Path | None = None, default_age_seconds: float = 300.0):
        path = Path(fixtures_path) if fixtures_path else DEFAULT_FIXTURES
        self.fixtures_path = path
        self.default_age_seconds = float(default_age_seconds)
        self._fixtures: dict[str, Any] | None = None

    def _load(self) -> dict[str, Any]:
        if self._fixtures is None:
            try:
                self._fixtures = json.loads(self.fixtures_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise WeatherProviderError(f"weather fixture file is unreadable: {exc}") from exc
            if not isinstance(self._fixtures, dict):
                raise WeatherProviderError("weather fixture file must be a JSON object")
        return self._fixtures

    def fetch(self, region: str | None = None, *, now: Any = None, **_: Any) -> dict:
        now_dt = _aware_now(now)
        data = self._load()
        fixtures = data.get("regions") if isinstance(data.get("regions"), dict) else {}
        requested = (region or "default").strip().lower()
        if requested not in fixtures:
            raise WeatherProviderError(f"no fixture configured for region {requested!r}")
        entry = fixtures.get(requested)
        value = _number(entry.get("air_temperature_c"))
        if value is None:
            raise WeatherProviderError(f"fixture for region {requested!r} has no finite air_temperature_c")
        if not MIN_TEMPERATURE_C <= value <= MAX_TEMPERATURE_C:
            raise WeatherProviderError(f"fixture for region {requested!r} is out of plausible range")
        age_seconds = _number(entry.get("age_seconds"))
        if age_seconds is None and entry.get("age_seconds") is not None:
            raise WeatherProviderError(f"fixture for region {requested!r} declares unsupported age_seconds")
        if age_seconds is not None:
            if not math.isfinite(age_seconds) or age_seconds < 0:
                raise WeatherProviderError(f"fixture for region {requested!r} has unsupported age_seconds")
            fetched_at = now_dt - timedelta(seconds=age_seconds)
        else:
            fetched_at = _parse_ts(entry.get("fetched_at"))
            if fetched_at is None:
                raise WeatherProviderError(f"fixture for region {requested!r} has no parseable fetched_at timestamp")
        source_name = entry.get("source", "fixture")
        explicit_unit = entry.get("unit")
        if explicit_unit is None:
            # The fixture explicitly declares temperature in degrees Celsius
            # through its air_temperature_c key name.
            unit_verified, unit_source = True, "explicit_key_celsius"
            units = "°C"
        elif _unit_ok(explicit_unit):
            unit_verified, unit_source = True, "explicit"
            units = "°C"
        else:
            raise WeatherProviderError(f"fixture for region {requested!r} declares unsupported unit {explicit_unit!r}")
        return _reading_payload(
            value,
            source=f"fixture:{requested}",
            provider=source_name,
            fetched_at=fetched_at,
            units=units,
            unit_verified=unit_verified,
            unit_source=unit_source,
        )


class HttpWeatherProvider:
    """Live-HTTP provider (Open-Meteo, no API key required).

    Implemented but NOT verified in this repository (no outbound network access
    available in the test/development sandbox). Every call failure raises
    WeatherProviderError; no fabricated values are ever returned.

    Location resolution priority:
      1. explicit coordinates (farm/plot location, from the request)
      2. a named region (looked up in `region_lookup`)
      3. nothing — fail honestly; this provider NEVER silently defaults to a
         fixed city.

    Requested window: current conditions plus the initial 24-hour hourly
    forecast (Open-Meteo `forecast_hours=24`). The hourly window is reported
    as advisory forecast data, never as a suitability score or planting
    clearance.
    """

    CURRENT_VARIABLES = "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m"
    HOURLY_VARIABLES = "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m"
    FORECAST_HOURS = 24

    def __init__(self, base_url: str = "https://api.open-meteo.com/v1/forecast",
                 timeout_s: float = 10.0, region_lookup: dict | None = None):
        self.base_url = base_url
        self.timeout_s = timeout_s
        # Explicit, readable lookup; no hidden dependency on a city being the default.
        self.region_lookup = region_lookup or {
            "giza": {"latitude": 29.9792, "longitude": 31.1342},
            "cairo": {"latitude": 30.0444, "longitude": 31.2357},
            "alexandria": {"latitude": 31.2001, "longitude": 29.9187},
        }

    def _location(self, region: str | None, latitude: Any, longitude: Any) -> tuple[float, float]:
        if latitude is not None and longitude is not None:
            lat = _number(latitude)
            lon = _number(longitude)
            if lat is None or lon is None:
                raise WeatherProviderError("weather location coordinates must be finite numbers")
            if not (-90 <= lat <= 90) or not (-180 <= lon <= 180):
                raise WeatherProviderError(f"weather location out of range: lat={lat}, lon={lon}")
            return lat, lon
        if region is not None and str(region).strip():
            key = str(region).strip().lower()
            coords = self.region_lookup.get(key)
            if coords is None:
                raise WeatherProviderError(
                    f"no coordinates configured for region {key!r}; "
                    "supply explicit farm/plot latitude and longitude"
                )
            return float(coords["latitude"]), float(coords["longitude"])
        raise WeatherProviderError(
            "weather location is required (latitude/longitude or a named region); "
            "refusing to resolve weather against a fixed default city"
        )

    def _resolve_timezone(self, payload: Any) -> Any:
        if not isinstance(payload, dict):
            raise WeatherProviderError("provider returned no payload")
        timezone_name = payload.get("timezone")
        if not isinstance(timezone_name, str) or not timezone_name.strip():
            raise WeatherProviderError("provider returned no timezone; cannot verify the timestamp")
        try:
            from zoneinfo import ZoneInfo
            return ZoneInfo(timezone_name)
        except Exception as exc:
            raise WeatherProviderError(f"provider timezone {timezone_name!r} is not resolvable: {exc}") from exc

    @staticmethod
    def _local_dt_to_utc(raw, tz) -> datetime:
        if not isinstance(raw, str) or not raw.strip():
            raise WeatherProviderError("provider returned no time")
        try:
            local_dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError as exc:
            raise WeatherProviderError(f"provider time {raw!r} is not parseable: {exc}") from exc
        if local_dt.tzinfo is None:
            local_dt = local_dt.replace(tzinfo=tz)
        elif local_dt.tzinfo is not tz:
            local_dt = local_dt.astimezone(tz)
        return local_dt.astimezone(timezone.utc)

    def _parse_hourly(self, payload: Any, tz, now: datetime) -> tuple[list[dict], dict] | None:
        hourly = payload.get("hourly") if isinstance(payload, dict) else None
        if not isinstance(hourly, dict) or not hourly:
            return None
        times = hourly.get("time")
        if not isinstance(times, list):
            return None
        units = payload.get("hourly_units") if isinstance(payload.get("hourly_units"), dict) else {}
        # The hourly forecast is advisory. Temperature is reported only when its
        # declared unit is documented as Celsius (or absent entirely, where the
        # key name is itself the documented °C contract): never a silent °F-as-°C.
        declared_temp_unit = units.get("temperature_2m")
        if declared_temp_unit is not None and not _unit_ok(declared_temp_unit):
            return None
        # Precipitation and relative-humidity declared units are validated the
        # same way temperature is: a declared unit that is not documented as
        # mm/% makes the hourly block unusable — it is never silently relabeled.
        declared_precip_unit = units.get("precipitation")
        if not _declared_unit_ok(declared_precip_unit, _PRECIP_MM_UNITS):
            return None
        declared_rh_unit = units.get("relative_humidity_2m")
        if not _declared_unit_ok(declared_rh_unit, _RH_PCT_UNITS):
            return None
        declared_wind_unit = units.get("wind_speed_10m")
        raw_entries: list[dict] = []
        for index, raw_time in enumerate(times[: self.FORECAST_HOURS]):
            entry: dict = {}
            try:
                entry["time"] = self._local_dt_to_utc(raw_time, tz).isoformat()
            except WeatherProviderError:
                continue
            for key in ("temperature_2m", "relative_humidity_2m", "precipitation", "wind_speed_10m"):
                series = hourly.get(key)
                raw = series[index] if isinstance(series, list) and index < len(series) else None
                number = _number(raw)
                if number is None:
                    continue
                if key == "wind_speed_10m":
                    kmh, wind_source = _wind_speed_kmh(number, declared_wind_unit)
                    if kmh is None:
                        continue
                    entry["wind_speed_kmh"] = round(kmh, 2)
                    continue
                normalized = {
                    "temperature_2m": "temperature_2m",
                    "relative_humidity_2m": "relative_humidity_pct",
                    "precipitation": "precipitation_mm",
                }[key]
                entry[normalized] = round(float(number), 2)
                # Carry the provider's declared unit with the field so the
                # central entry validator sees it — honest unit contract,
                # never a silent relabel.
                if key == "relative_humidity_2m" and declared_rh_unit:
                    entry["humidity_unit"] = declared_rh_unit
                elif key == "precipitation" and declared_precip_unit:
                    entry["precipitation_unit"] = declared_precip_unit
            raw_entries.append(entry)
        # P0-2: re-validate the parsed entries — timestamp parsing, timezone
        # normalization, chronological ordering, dedup, 24h horizon filter and
        # per-variable unit validation — before they may drive any exposure
        # feature. Completeness is reported explicitly.
        validated = _validate_hourly_forecast_entries(raw_entries, now=now,
                                                      horizon_hours=self.FORECAST_HOURS)
        entries = validated["entries"]
        hourly_units = {
            "temperature_2m": units.get("temperature_2m"),
            "relative_humidity_2m": units.get("relative_humidity_2m"),
            "precipitation": units.get("precipitation"),
            "wind_speed_10m": units.get("wind_speed_10m"),
        }
        return (entries, hourly_units, validated["completeness"])

    def _parse_open_meteo(self, payload: Any, now: datetime) -> dict:
        if not isinstance(payload, dict):
            raise WeatherProviderError("provider returned no payload")
        current = payload.get("current")
        if not isinstance(current, dict):
            raise WeatherProviderError("provider returned no current conditions")
        timezone_name = payload.get("timezone")
        if not isinstance(timezone_name, str) or not timezone_name.strip():
            raise WeatherProviderError("provider returned no timezone; cannot verify the timestamp")
        tz = self._resolve_timezone(payload)
        raw_time = current.get("time")
        fetched_at = self._local_dt_to_utc(raw_time, tz)
        value = _number(current.get("temperature_2m"))
        if value is None:
            raise WeatherProviderError("provider returned no temperature_2m")
        if not MIN_TEMPERATURE_C <= value <= MAX_TEMPERATURE_C:
            raise WeatherProviderError(f"provider temperature {value}C is out of plausible range")
        payload_out = _reading_payload(
            value,
            source="http:open-meteo",
            provider="open-meteo",
            fetched_at=fetched_at,
            units="°C",
            unit_verified=True,
            unit_source="provider_contract_celsius",
        )
        # Humidity / precipitation / wind: reported when present, never fabricated.
        units_raw = payload.get("current_units") if isinstance(payload.get("current_units"), dict) else {}
        declared_rh_unit = units_raw.get("relative_humidity_2m")
        humidity = _number(current.get("relative_humidity_2m"))
        if humidity is not None and _declared_unit_ok(declared_rh_unit, _RH_PCT_UNITS):
            # A declared-incompatible unit makes the field unusable — omit it
            # honestly (never silently relabeled as documented %). units_detail
            # still reports the declared unit.
            payload_out["relative_humidity_pct"] = round(float(humidity), 1)
        declared_precip_unit = units_raw.get("precipitation")
        precipitation = _number(current.get("precipitation"))
        if precipitation is not None and _declared_unit_ok(declared_precip_unit, _PRECIP_MM_UNITS):
            payload_out["precipitation_mm"] = round(float(precipitation), 2)
        # Temperature unit: if the provider explicitly declares a unit, validate
        # it before claiming °C. If the unit is absent, the documented key name
        # (temperature_2m) is the documented °C contract — same convention as the
        # fixture provider. An explicitly declared non-Celsius unit is rejected,
        # never silently labeled °C.
        declared_temp_unit = units_raw.get("temperature_2m")
        if declared_temp_unit is not None and not _unit_ok(declared_temp_unit):
            raise WeatherProviderError(
                f"unsupported temperature unit {declared_temp_unit!r}; "
                "refusing to claim °C for this temperature")
        # Wind speed: validated/converted to km/h, never silently relabeled.
        wind_raw = _number(current.get("wind_speed_10m"))
        if wind_raw is not None:
            wind_unit = units_raw.get("wind_speed_10m")
            kmh, wind_source = _wind_speed_kmh(wind_raw, wind_unit)
            if kmh is not None:
                payload_out["wind_speed_kmh"] = round(kmh, 1)
                if wind_source == "converted_from_ms":
                    payload_out["wind_speed_note"] = "converted from m/s (x3.6)"
        payload_out["units_detail"] = {
            "temperature_2m": declared_temp_unit,
            "relative_humidity_2m": units_raw.get("relative_humidity_2m"),
            "precipitation": units_raw.get("precipitation"),
            "wind_speed_10m": units_raw.get("wind_speed_10m"),
        }
        payload_out["units_detail"] = {k: v for k, v in payload_out["units_detail"].items() if v}
        parsed_hourly = self._parse_hourly(payload, tz, now)
        if parsed_hourly is not None:
            entries, hourly_units, completeness = parsed_hourly
            if entries:
                payload_out["hourly_forecast"] = entries
                payload_out["hourly_units"] = {k: v for k, v in hourly_units.items() if v}
                payload_out["forecast_horizon_hours"] = self.FORECAST_HOURS
                payload_out["forecast_completeness"] = completeness
        return payload_out

    def fetch(self, region: str | None = None, *, now: Any = None,
              latitude: Any = None, longitude: Any = None, **_: Any) -> dict:
        now_dt = _aware_now(now)
        lat, lon = self._location(region, latitude, longitude)
        try:
            import urllib.request
            url = (
                f"{self.base_url}?latitude={lat}&longitude={lon}"
                f"&current={self.CURRENT_VARIABLES}"
                f"&hourly={self.HOURLY_VARIABLES}"
                f"&forecast_hours={self.FORECAST_HOURS}"
                "&timezone=auto"
            )
            with urllib.request.urlopen(url, timeout=self.timeout_s) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            raise WeatherProviderError(f"weather provider unavailable: {exc}") from exc
        return self._parse_open_meteo(payload, now_dt)


PROVIDERS = {
    "fixture": FixtureWeatherProvider,
    "http": HttpWeatherProvider,
}


def _unit_ok(unit: Any) -> bool:
    if unit is None:
        return True  # no explicit unit declared; assume °C (documented default)
    if not isinstance(unit, str):
        return False
    return unit.strip() in TEMPERATURE_UNITS


def _optional_field_value(payload, *keys, validator=None):
    """Return the first present, valid numeric optional field (from any key).

    Unsupported/invalid values are honestly dropped (never relabeled).
    """
    for key in keys:
        raw = payload.get(key)
        number = _number(raw)
        if number is None:
            continue
        if validator is not None and not validator(number):
            continue
        return number
    return None


# ---------------------------------------------------------------------------
# P0-2 — hourly forecast entry validation (timestamps, horizon, ordering, dedup)
# ---------------------------------------------------------------------------
# Hourly entries in the 24h forecast are never trusted to be usable just because
# the current observation is fresh. Every entry is re-parsed here: time parsing,
# timezone normalization (UTC), chronological ordering, deduplication, and
# 24-hour-horizon filtering are applied before any feature derived from the
# forecast may be used to influence the exposure status, score, ranking or
# recommendations. Completeness is reported explicitly.
FORECAST_HORIZON_HOURS = 24
_FORECAST_PAST_GRACE_SECONDS = 15 * 60  # clock-skew grace only; no clamping


def _validate_hourly_forecast_entries(hourly, *, now=None,
                                     horizon_hours: int = FORECAST_HORIZON_HOURS) -> dict:
    """Validate + normalize hourly forecast entries for advisory use.

    Returns {entries, completeness, dropped} where:
      - entries: chronologically ordered, deduplicated, horizon-bounded list of
        entries with only documented, unit-validated fields.
      - completeness: {total_provided, valid, deduped, horizon_hours,
        first_valid_time, last_valid_time, stagger_hours}
      - dropped: ordered list of {index, reason} for every entry dropped.
    """
    now_dt = _aware_now(now)
    horizon_end = now_dt + timedelta(hours=int(horizon_hours))
    provided = hourly if isinstance(hourly, list) else []
    valid = []
    dropped = []
    for index, raw_entry in enumerate(provided):
        if not isinstance(raw_entry, dict):
            dropped.append({"index": index, "reason": "entry_not_an_object"})
            continue
        raw_time = raw_entry.get("time") or raw_entry.get("timestamp")
        parsed = _parse_ts(raw_time) if isinstance(raw_time, (str, datetime)) else None
        if parsed is None:
            dropped.append({"index": index, "reason": "malformed_time"})
            continue
        if parsed > horizon_end:
            dropped.append({"index": index, "reason": "beyond_horizon"})
            continue
        if parsed < now_dt - timedelta(seconds=_FORECAST_PAST_GRACE_SECONDS):
            dropped.append({"index": index, "reason": "stale_entry"})
            continue
        entry: dict = {"time": parsed.isoformat()}
        # Temperature: key name is the documented °C contract when no unit is
        # declared; an explicit declared unit must be a supported Celsius unit.
        raw_unit = raw_entry.get("temperature_2m_unit") if raw_entry.get("temperature_2m_unit") is not None else raw_entry.get("temperature_unit")
        _t_raw = raw_entry.get("temperature_2m") if raw_entry.get("temperature_2m") is not None else raw_entry.get("temperature")
        t_n = _number(_t_raw)
        if t_n is not None:
            if raw_unit is not None and not _unit_ok(raw_unit):
                dropped.append({"index": index, "reason": "temperature_unit_unsupported"})
                continue
            if not (MIN_TEMPERATURE_C <= t_n <= MAX_TEMPERATURE_C):
                dropped.append({"index": index, "reason": "temperature_out_of_range"})
                continue
            entry["temperature_2m"] = round(float(t_n), 2)
        # Precipitation: mm only (documented); an explicit declared unit must
        # be mm-family — never silently relabeled.
        _p_raw = raw_entry.get("precipitation_mm") if raw_entry.get("precipitation_mm") is not None else raw_entry.get("precipitation")
        p_n = _number(_p_raw)
        if p_n is not None:
            _precip_unit = _first_declared_unit(raw_entry.get("precipitation_unit"),
                                                raw_entry.get("precipitation_mm_unit"),
                                                raw_entry.get("precipitation_amount_unit"))
            if not _declared_unit_ok(_precip_unit, _PRECIP_MM_UNITS):
                dropped.append({"index": index, "reason": "precipitation_unit_unsupported"})
                continue
            if not (0.0 <= p_n <= 500.0):
                dropped.append({"index": index, "reason": "precipitation_out_of_range"})
                continue
            entry["precipitation_mm"] = round(float(p_n), 2)
        # Relative humidity: 0..100% ; an explicit declared unit must be
        # %-family — never silently relabeled.
        _rh_raw = raw_entry.get("relative_humidity_pct") if raw_entry.get("relative_humidity_pct") is not None else (raw_entry.get("relative_humidity_2m") if raw_entry.get("relative_humidity_2m") is not None else raw_entry.get("humidity"))
        rh_n = _number(_rh_raw)
        if rh_n is not None:
            _rh_unit = _first_declared_unit(raw_entry.get("humidity_unit"),
                                            raw_entry.get("relative_humidity_unit"),
                                            raw_entry.get("relative_humidity_2m_unit"),
                                            raw_entry.get("humidity_2m_unit"))
            if not _declared_unit_ok(_rh_unit, _RH_PCT_UNITS):
                dropped.append({"index": index, "reason": "humidity_unit_unsupported"})
                continue
            if not (0.0 <= rh_n <= 100.0):
                dropped.append({"index": index, "reason": "humidity_out_of_range"})
                continue
            entry["relative_humidity_pct"] = round(float(rh_n), 1)
        # Wind: the named keys document km/h and m/s; generic keys document nothing.
        # Any explicit declaration is checked for consistency and consistency with
        # the documented key. A conflict (declaration disagreeing with the documented
        # key, or declarations disagreeing with each other) fails closed — the entry
        # is dropped, never re-interpreted under a contradictory unit.
        _wind_kmh, _wind_note, _wind_reason, _wind_present = _wind_field_resolution(raw_entry)
        if _wind_present:
            if _wind_kmh is None:
                dropped.append({"index": index, "reason": _wind_reason or "wind_unit_unsupported"})
                continue
            entry["wind_speed_kmh"] = round(float(_wind_kmh), 2)
            if _wind_note:
                entry["wind_speed_note"] = _wind_note
        if len(entry) <= 1:
            dropped.append({"index": index, "reason": "no_usable_fields"})
            continue
        valid.append(entry)
    # Chronological ordering (by time, UTC-normalized).
    valid.sort(key=lambda e: e.get("time") or "")
    # Deduplication by timestamp: keep the earliest entry, record duplicates.
    seen_times: set = set()
    deduped = []
    duplicates = 0
    for entry in valid:
        t = entry.get("time")
        if t in seen_times:
            duplicates += 1
            continue
        seen_times.add(t)
        deduped.append(entry)
    completeness = {
        "total_provided": len(provided),
        "valid": len(deduped),
        "deduplicated": duplicates,
        "dropped": len(dropped),
        "horizon_hours": int(horizon_hours),
        "first_valid_time": deduped[0].get("time") if deduped else None,
        "last_valid_time": deduped[-1].get("time") if deduped else None,
        "dropped_by_reason": {},
    }
    for d in dropped:
        completeness["dropped_by_reason"][d["reason"]] = completeness["dropped_by_reason"].get(d["reason"], 0) + 1
    return {"entries": deduped, "completeness": completeness, "dropped": dropped}


# ---------------------------------------------------------------------------
# P0-1 — per-sub-field eligibility contract
# ---------------------------------------------------------------------------
# Every weather sub-field that can alter the final decision is validated here
# against the reading's own provenance/freshness contract, not only the
# temperature criterion. A sub-field carried inside an unverified/stale/future
# reading is never eligible either: the whole reading is the unit of evidence.

def weather_subfields_validated(reading, *, now=None,
                               max_age_s: float = DEFAULT_FRESHNESS_SECONDS,
                               horizon_hours: int = FORECAST_HORIZON_HOURS) -> dict:
    """Validate every weather sub-field against the central eligibility contract.

    Returns {air_temperature_c, relative_humidity_pct, precipitation_mm,
    wind_speed_kmh, hourly_forecast}; each carries {value, eligible, reason,
    provisional} or {value, eligible, reason, completeness, provisional}.
    Sub-fields are never presented as eligible evidence when the reading as a
    whole is not eligible (unverified/stale/future/out-of-range/missing
    provenance), regardless of whether the temperature criterion passes.
    """
    out: dict = {}
    base = weather_scoring_eligible(reading, now=now, max_age_s=max_age_s)
    base_reason = base.get("reason")
    base_provisional = bool(base.get("provisional"))
    value = base.get("source_key") and reading.get(base.get("source_key"))
    # Temperature sub-field
    temp_val = _number(value) if base.get("source_key") else None
    if base.get("eligible"):
        out["air_temperature_c"] = {"value": round(float(temp_val), 2) if temp_val is not None else None,
                                    "eligible": True, "reason": None, "provisional": base_provisional}
    else:
        out["air_temperature_c"] = {"value": None, "eligible": False,
                                    "reason": base_reason or "weather_not_eligible",
                                    "provisional": False}
    if not base.get("eligible"):
        # Reading not eligible overall: every sub-field is honestly ineligible.
        out["relative_humidity_pct"] = {"value": None, "eligible": False,
                                        "reason": base_reason or "weather_not_eligible",
                                        "provisional": False}
        out["precipitation_mm"] = {"value": None, "eligible": False,
                                  "reason": base_reason or "weather_not_eligible",
                                  "provisional": False}
        out["wind_speed_kmh"] = {"value": None, "eligible": False,
                                  "reason": base_reason or "weather_not_eligible",
                                  "provisional": False}
        out["hourly_forecast"] = {"value": None, "eligible": False,
                                 "reason": base_reason or "weather_not_eligible",
                                 "provisional": False}
        return out
    # Verified/provisional reading: each sub-field validated on its own.
    prov_note = None if not base_provisional else "provisional_legacy_unverified"
    rh = _number(reading.get("relative_humidity_pct") if reading.get("relative_humidity_pct") is not None
                 else reading.get("relative_humidity_2m"))
    rh_unit = _first_declared_unit(reading.get("humidity_unit"),
                                   reading.get("relative_humidity_unit"),
                                   reading.get("relative_humidity_2m_unit"),
                                   reading.get("humidity_2m_unit"))
    if rh is None:
        out["relative_humidity_pct"] = {"value": None, "eligible": False,
                                        "reason": "humidity_out_of_range_or_unit_unsupported",
                                        "provisional": False}
    elif not _declared_unit_ok(rh_unit, _RH_PCT_UNITS):
        out["relative_humidity_pct"] = {"value": None, "eligible": False,
                                        "reason": "humidity_unit_unsupported",
                                        "provisional": False}
    elif not (0.0 <= rh <= 100.0):
        out["relative_humidity_pct"] = {"value": None, "eligible": False,
                                        "reason": "humidity_out_of_range",
                                        "provisional": False}
    else:
        out["relative_humidity_pct"] = {"value": round(float(rh), 1), "eligible": True,
                                        "reason": prov_note, "provisional": base_provisional}
    precip = _number(reading.get("precipitation_mm") if reading.get("precipitation_mm") is not None
                     else reading.get("precipitation"))
    precip_unit = _first_declared_unit(reading.get("precipitation_unit"),
                                       reading.get("precipitation_mm_unit"),
                                       reading.get("precipitation_amount_unit"))
    if precip is None:
        out["precipitation_mm"] = {"value": None, "eligible": False,
                                  "reason": "precipitation_out_of_range",
                                  "provisional": False}
    elif not _declared_unit_ok(precip_unit, _PRECIP_MM_UNITS):
        out["precipitation_mm"] = {"value": None, "eligible": False,
                                  "reason": "precipitation_unit_unsupported",
                                  "provisional": False}
    elif not (0.0 <= precip <= 500.0):
        out["precipitation_mm"] = {"value": None, "eligible": False,
                                  "reason": "precipitation_out_of_range",
                                  "provisional": False}
    else:
        out["precipitation_mm"] = {"value": round(float(precip), 2), "eligible": True,
                                  "reason": prov_note, "provisional": base_provisional}
    # Wind: the named keys document km/h and m/s; generic keys document nothing.
    # Same central policy as normalization + hourly validation — an explicit
    # declaration that contradicts the documented key, or declarations that
    # disagree with each other, fails closed (sub-field ineligible).
    wind, wind_note, wind_reason, wind_present = _wind_field_resolution(reading)
    if wind is not None:
        out["wind_speed_kmh"] = {"value": round(float(wind), 1), "eligible": True,
                                 "reason": prov_note, "provisional": base_provisional}
    elif wind_present:
        # Honest machine-readable reason: the sub-field is ineligible.
        out["wind_speed_kmh"] = {"value": None, "eligible": False,
                                 "reason": wind_reason or "wind_unit_unsupported",
                                 "provisional": False}
    else:
        out["wind_speed_kmh"] = {"value": None, "eligible": False,
                                 "reason": "wind_absent",
                                 "provisional": False}
    hourly = reading.get("hourly_forecast")
    if isinstance(hourly, list) and hourly:
        validated = _validate_hourly_forecast_entries(hourly, now=now, horizon_hours=horizon_hours)
        value_payload = validated.get("entries") or None
        if value_payload:
            out["hourly_forecast"] = {"value": value_payload, "eligible": True,
                                      "reason": prov_note, "provisional": base_provisional,
                                      "completeness": validated.get("completeness")}
        else:
            out["hourly_forecast"] = {"value": None, "eligible": False,
                                      "reason": "hourly_forecast_no_valid_entries",
                                      "provisional": base_provisional,
                                      "completeness": validated.get("completeness")}
    else:
        out["hourly_forecast"] = {"value": None, "eligible": False,
                                  "reason": "hourly_forecast_absent",
                                  "provisional": base_provisional}
    return out


def _optional_weather_fields(payload: dict, *, now=None,
                             horizon_hours: int = FORECAST_HORIZON_HOURS) -> dict:
    """Carry optional weather sub-fields through with honest validation.

    - relative_humidity_pct: 0..100, unit must be % or absent-documented.
    - precipitation_mm: 0..500 mm (single-unit-decimal documented as mm).
    - wind_speed_kmh: any unit explicit in payload is validated/converted to km/h;
      ambiguous/unsupported units are honestly omitted (never relabeled km/h).
    - hourly_forecast: list of entries; EVERY entry is re-parsed (timestamp
      parse/timezone normalization/chronological ordering/dedup/24h horizon
      filtering) before it may be used, with per-variable unit validation and
      explicit completeness reporting (see _validate_hourly_forecast_entries).
    All optional fields are simply absent when not present or unusable.
    """
    out: dict = {}
    rh_unit = _first_declared_unit(payload.get("humidity_unit"),
                                   payload.get("relative_humidity_unit"),
                                   payload.get("relative_humidity_2m_unit"))
    rh = _optional_field_value(payload, "relative_humidity_pct", "relative_humidity_2m",
                              "humidity", validator=lambda n: 0.0 <= n <= 100.0)
    if rh is not None and _declared_unit_ok(rh_unit, _RH_PCT_UNITS):
        out["relative_humidity_pct"] = round(rh, 1)
    precip_unit = _first_declared_unit(payload.get("precipitation_unit"),
                                       payload.get("precipitation_mm_unit"),
                                       payload.get("precipitation_amount_unit"))
    precip = _optional_field_value(payload, "precipitation_mm", "precipitation",
                                    "precipitation_amount", validator=lambda n: 0.0 <= n <= 500.0)
    if precip is not None and _declared_unit_ok(precip_unit, _PRECIP_MM_UNITS):
        out["precipitation_mm"] = round(precip, 2)
    # Wind: the named keys document km/h and m/s; generic keys document nothing.
    # Any explicit declaration is checked for consistency and consistency with
    # the documented key — a conflict fails closed (the field is omitted),
    # never silently re-interpreted or accepted under the contradictory unit.
    wind, wind_note, wind_reason, wind_present = _wind_field_resolution(payload)
    if wind_present:
        if wind is not None:
            out["wind_speed_kmh"] = round(float(wind), 1)
            if wind_note:
                out["wind_speed_note"] = wind_note
    hourly = payload.get("hourly_forecast")
    if isinstance(hourly, list) and hourly:
        validated = _validate_hourly_forecast_entries(hourly, now=now, horizon_hours=horizon_hours)
        if validated["entries"]:
            out["hourly_forecast"] = validated["entries"]
            out["forecast_horizon_hours"] = horizon_hours
            out["forecast_completeness"] = validated["completeness"]
    return out


def normalize_injected_weather(payload: dict, *, now: Any = None,
                              max_age_s: float = DEFAULT_FRESHNESS_SECONDS) -> dict:
    """Normalize an explicitly injected weather object.

    The request payload itself is a source (e.g. IoT adapters or a trusted
    client). Injected readings without a timestamp are NOT reported as fresh
    measurements — they are reported as unverified. Unparseable or future
    timestamps are never silently substituted with 'now'.

    Optional sub-fields (relative humidity, precipitation, wind speed, hourly
    forecast) are carried through with honest validation: a field absent from
    the payload is simply absent — never fabricated. A field present but
    unusable/invalid is honestly omitted (never relabeled) or reported as
    invalid. Optional units declared in the payload are respected; an ambiguous
    unit is honestly rejected rather than assumed.
    """
    now_dt = _aware_now(now)
    if not isinstance(payload, dict):
        return {"status": "invalid", "reason": "weather must be an object"}
    value = None
    unit = payload.get("unit")
    temperature_key = None
    for key in ("air_temperature_c", "air_temperature", "temperature", "temperature_2m", "current"):
        raw = payload.get(key)
        if isinstance(raw, dict):
            raw = raw.get("air_temperature_c", raw.get("temperature_2m", raw.get("value")))
        value = _number(raw)
        if value is not None:
            temperature_key = key
            break
    if value is None:
        return {"status": "missing", "reason": "no usable air temperature in weather object",
                "unit_verified": False, "unit_source": "unknown"}
    if not _unit_ok(unit):
        return {"status": "invalid", "reason": f"unsupported temperature unit {unit!r}",
                "unit_verified": False, "unit_source": "unknown"}
    # Unit provenance: explicit unit > unit-name key convention > assumed/provisional.
    if unit is not None:
        unit_verified = True
        unit_source = "explicit"
    elif temperature_key in ("air_temperature_c", "temperature_2m"):
        unit_verified = True
        unit_source = "explicit_key_celsius"
    else:
        # Ambiguous without an explicit unit: label it provisional and never
        # present it as a verified Celsius measurement.
        unit_verified = False
        unit_source = "assumed_provisional"
    if not MIN_TEMPERATURE_C <= value <= MAX_TEMPERATURE_C:
        return {"status": "invalid", "reason": "air_temperature_c is out of plausible range",
                "unit_verified": unit_verified, "unit_source": unit_source}
    raw_ts = payload.get("fetched_at") or payload.get("timestamp")
    if raw_ts is not None and not isinstance(raw_ts, (str, datetime)):
        return {"status": "invalid", "reason": "timestamp must be an ISO-8601 string or datetime",
                "unit_verified": unit_verified, "unit_source": unit_source}
    optional_out = _optional_weather_fields(payload, now=now_dt)
    unverified = {
        "unit_verified": unit_verified,
        "unit_source": unit_source,
        **optional_out,
    }
    if raw_ts is None:
        # No provenance supplied: honestly "unverified" — never a scored fresh measurement.
        return {
            "status": "unverified",
            "air_temperature_c": round(value, 2),
            "unit": "°C",
            "source": "request_payload",
            "provider": "request_payload",
            "fetched_at": None,
            "freshness_s": None,
            "content_in_request": True,
            "provenance_note": "request_payload_timestamp_unverified",
            "reason": "request-payload weather supplied without a timestamp; not verified as current",
            **unverified,
        }
    ts = _parse_ts(raw_ts)
    if ts is None:
        return {"status": "invalid", "reason": "timestamp could not be parsed; not verified as current",
                "unit_verified": unit_verified, "unit_source": unit_source}
    age = _freshness_s(ts, now_dt)
    if age < -FUTURE_GRACE_SECONDS:
        return {
            "status": "future_dated",
            "air_temperature_c": round(value, 2),
            "unit": "°C",
            "source": "request_payload",
            "provider": "request_payload",
            "fetched_at": ts.isoformat(),
            "freshness_s": age,
            "content_in_request": True,
            "provenance_note": "timestamp_in_future",
            "reason": "request-payload weather timestamp is in the future",
            **unverified,
        }
    if age > max_age_s:
        return {
            "status": "stale",
            "air_temperature_c": round(value, 2),
            "unit": "°C",
            "source": "request_payload",
            "provider": "request_payload",
            "fetched_at": ts.isoformat(),
            "freshness_s": age,
            "content_in_request": True,
            "provenance_note": "request_payload_timestamp_stale",
            "reason": "request-payload weather timestamp is stale",
            **unverified,
        }
    return {
        "status": "fresh",
        "air_temperature_c": round(value, 2),
        "unit": "°C",
        "source": "request_payload",
        "provider": "request_payload",
        "fetched_at": ts.isoformat(),
        "freshness_s": age,
        "content_in_request": True,
        "reason": None,
        **optional_out,
        **unverified,
    }


def resolve_weather(payload: dict | None, *, source: str | None = None,
                   region: str | None = None, now: Any = None,
                   max_age_s: float = DEFAULT_FRESHNESS_SECONDS,
                   latitude: Any = None, longitude: Any = None,
                   farm: Any = None, plot: Any = None,
                   config: Any = None) -> dict:
    """Resolve the effective weather reading for one workflow step.

    Precedence (documented):
      1. Explicit injected `weather` object — always wins, with provenance.
      2. Explicit `source` in the request — wins over application config.
      3. Application-level configuration (`config` or environment variables,
         see services/weather_config.py).
      4. No configuration — honest `missing`; nothing is silently substituted.

    Location resolution (M1-C.3): the effective farm's trusted configured
    location wins over request coordinates; a request coordinate that
    conflicts with a trusted location is reported as a location conflict,
    never silently preferred. Never invents coordinates from a farm name.
    """
    from services.weather_config import WeatherProviderConfig, from_env, WeatherConfigError

    now_dt = _aware_now(now)
    if isinstance(payload, dict):
        normalized = normalize_injected_weather(payload, now=now_dt, max_age_s=max_age_s)
        normalized["source"] = "request_payload"
        normalized["provider"] = "request_payload"
        prov = {
            "source": "request_payload",
            "provider": "request_payload",
            "fetched_at": normalized.get("fetched_at"),
            "freshness_seconds": normalized.get("freshness_s"),
            "units": normalized.get("unit", "°C"),
            "unit_verified": normalized.get("unit_verified"),
            "unit_source": normalized.get("unit_source"),
        }
        if farm:
            prov["farm"] = farm
        if plot:
            prov["plot"] = plot
        normalized["provenance"] = prov
        normalized["usable_for_scoring"] = weather_scoring_eligible(normalized, now=now_dt, max_age_s=max_age_s)["eligible"]
        return normalized

    effective_config = None
    effective_source = source
    if config is not None:
        effective_config = config
        effective_source = effective_source or (config.provider if config.provider != "none" else None)
    else:
        try:
            effective_config = from_env()
        except WeatherConfigError as exc:
            return {
                "status": "provider_failure",
                "reason": f"invalid weather configuration: {exc}",
                "source": "provider_unavailable",
                "provider": "none",
                "fetched_at": None,
                "freshness_s": None,
                "usable_for_scoring": False,
                "provenance": {
                    "source": "provider_unavailable",
                    "provider": "none",
                    "fetched_at": None,
                    "freshness_seconds": None,
                    "units": None,
                    "error": str(exc),
                },
            }
        if effective_source is None:
            effective_source = effective_config.provider if effective_config.provider != "none" else None
    if effective_source not in PROVIDERS:
        return {
            "status": "missing",
            "reason": "no weather supplied and no weather_source configured",
            "source": "missing",
            "provider": "none",
            "fetched_at": None,
            "freshness_s": None,
            "usable_for_scoring": False,
            "provenance": {
                "source": "missing",
                "provider": "none",
                "fetched_at": None,
                "freshness_seconds": None,
                "units": None,
            },
        }

    provider_name = effective_source

    # ---- location resolution (trusted farm config first) ----
    farm_key = str(farm).strip().lower() if isinstance(farm, str) else None
    configured_locations = load_farm_locations(effective_config.farm_locations_path if effective_config else None)
    loc = location_for(
        farm_key,
        request_latitude=latitude,
        request_longitude=longitude,
        request_region=region,
        config_latitude=effective_config.latitude if effective_config else None,
        config_longitude=effective_config.longitude if effective_config else None,
        config_region=effective_config.region if effective_config else None,
        configured_locations=configured_locations,
    )
    location_source = loc.get("source")
    if loc.get("status") == "location_conflict":
        return {
            "status": "location_conflict",
            "reason": loc.get("reason"),
            "source": "location_conflict",
            "provider": provider_name,
            "fetched_at": None,
            "freshness_s": None,
            "usable_for_scoring": False,
            "effective_location": {
                "latitude": loc.get("latitude"),
                "longitude": loc.get("longitude"),
                "region": loc.get("region"),
                "source": location_source,
            },
            "provenance": {
                "source": "location_conflict",
                "provider": provider_name,
                "fetched_at": None,
                "freshness_seconds": None,
                "units": None,
                "farm": str(farm) if farm else None,
                "plot": plot,
                "location_source": location_source,
                "effective_location": {
                    "latitude": loc.get("latitude"),
                    "longitude": loc.get("longitude"),
                    "region": loc.get("region"),
                    "source": location_source,
                },
                "error": loc.get("reason"),
            },
        }
    if loc.get("status") == "invalid_location":
        return {
            "status": "invalid_location",
            "reason": loc.get("reason"),
            "source": "location_invalid",
            "provider": provider_name,
            "fetched_at": None,
            "freshness_s": None,
            "usable_for_scoring": False,
            "effective_location": {
                "latitude": loc.get("latitude"),
                "longitude": loc.get("longitude"),
                "region": loc.get("region"),
                "source": location_source,
            },
            "provenance": {
                "source": "location_invalid",
                "provider": provider_name,
                "fetched_at": None,
                "freshness_seconds": None,
                "units": None,
                "farm": str(farm) if farm else None,
                "plot": plot,
                "location_source": location_source,
                "effective_location": {
                    "latitude": loc.get("latitude"),
                    "longitude": loc.get("longitude"),
                    "region": loc.get("region"),
                    "source": location_source,
                },
                "error": loc.get("reason"),
            },
        }
    if loc.get("status") == "missing_location":
        return {
            "status": "missing_location",
            "reason": loc.get("reason"),
            "source": "missing_location",
            "provider": provider_name,
            "fetched_at": None,
            "freshness_s": None,
            "usable_for_scoring": False,
            "provenance": {
                "source": "missing_location",
                "provider": provider_name,
                "fetched_at": None,
                "freshness_seconds": None,
                "units": None,
                "farm": str(farm) if farm else None,
                "plot": plot,
                "location_source": None,
                "error": loc.get("reason"),
            },
        }

    effective_region = loc.get("region")
    effective_latitude = loc.get("latitude")
    effective_longitude = loc.get("longitude")
    effective_location = {
        "latitude": effective_latitude,
        "longitude": effective_longitude,
        "region": effective_region,
        "source": location_source,
    }
    if provider_name == "fixture" and effective_region is None:
        # Fixture provider requires a region key; coordinates are not a
        # fixture selector.
        return {
            "status": "missing_location",
            "reason": "fixture provider requires a region key; no region configured for the effective farm",
            "source": "missing_location",
            "provider": "fixture",
            "fetched_at": None,
            "freshness_s": None,
            "usable_for_scoring": False,
            "provenance": {
                "source": "missing_location",
                "provider": "fixture",
                "fetched_at": None,
                "freshness_seconds": None,
                "units": None,
                "farm": farm_key,
                "plot": plot,
                "error": "fixture provider requires a region",
            },
        }
    try:
        if provider_name == "fixture":
            fixture_kwargs = {}
            if effective_config is not None and effective_config.fixtures_path:
                fixture_kwargs["fixtures_path"] = effective_config.fixtures_path
            provider = PROVIDERS["fixture"](**fixture_kwargs)
            reading = provider.fetch(
                effective_region, now=now_dt,
                latitude=effective_latitude, longitude=effective_longitude)
        else:
            provider = PROVIDERS["http"](timeout_s=(effective_config.timeout_s if effective_config else 10.0))
            reading = provider.fetch(
                effective_region, now=now_dt,
                latitude=effective_latitude, longitude=effective_longitude)
    except WeatherProviderError as exc:
        return {
            "status": "provider_failure",
            "reason": str(exc),
            "source": "provider_unavailable",
            "provider": provider_name,
            "usable_for_scoring": False,
            "fetched_at": None,
            "freshness_s": None,
            "provenance": {
                "source": "provider_unavailable",
                "provider": provider_name,
                "fetched_at": None,
                "freshness_seconds": None,
                "units": None,
                "farm": str(farm) if farm else None,
                "plot": plot,
                "location_source": location_source,
                "error": str(exc),
            },
        }
    except Exception as exc:  # defensive; provider bug must never reach callers silently
        return {
            "status": "provider_failure",
            "reason": f"weather provider raised: {exc}",
            "source": "provider_unavailable",
            "provider": provider_name,
            "usable_for_scoring": False,
            "fetched_at": None,
            "freshness_s": None,
            "provenance": {
                "source": "provider_unavailable",
                "provider": provider_name,
                "fetched_at": None,
                "freshness_seconds": None,
                "units": None,
                "farm": str(farm) if farm else None,
                "plot": plot,
                "location_source": location_source,
                "error": str(exc),
            },
        }
    fetched_at = _parse_ts(reading.get("fetched_at"))
    if fetched_at is None:
        return {
            "status": "invalid",
            "reason": "provider returned no parseable fetched_at timestamp",
            "source": reading.get("source"),
            "provider": reading.get("provider"),
            "air_temperature_c": reading.get("air_temperature_c"),
            "unit": reading.get("unit", "°C"),
            "fetched_at": None,
            "freshness_s": None,
            "usable_for_scoring": False,
            "provenance": {
                "source": reading.get("source"),
                "provider": reading.get("provider"),
                "fetched_at": None,
                "freshness_seconds": None,
                "units": reading.get("unit", "°C"),
                "farm": farm_key,
                "plot": plot,
                "location_source": location_source,
                "error": "provider fetched_at could not be parsed",
            },
        }
    if not _unit_ok(reading.get("unit")):
        return {
            "status": "invalid",
            "reason": f"provider returned unsupported temperature unit {reading.get('unit')!r}",
            "source": reading.get("source"),
            "provider": reading.get("provider"),
            "fetched_at": fetched_at.isoformat(),
            "freshness_s": None,
            "usable_for_scoring": False,
            "provenance": {
                "source": reading.get("source"),
                "provider": reading.get("provider"),
                "fetched_at": fetched_at.isoformat(),
                "freshness_seconds": None,
                "units": reading.get("unit"),
                "farm": farm_key,
                "plot": plot,
                "location_source": location_source,
                "error": "unsupported unit",
            },
        }
    age = _freshness_s(fetched_at, now_dt)
    if age < -FUTURE_GRACE_SECONDS:
        status = "future_dated"
        reason = "provider timestamp is in the future"
    elif age > max_age_s:
        status = "stale"
        reason = "provider timestamp is stale"
    else:
        status = "fresh"
        reason = None
    reading["status"] = status
    reading["freshness_s"] = age
    reading["reason"] = reason
    prov = {
        "source": reading.get("source"),
        "provider": reading.get("provider"),
        "fetched_at": reading.get("fetched_at"),
        "freshness_seconds": age,
        "units": reading.get("unit", "°C"),
        "unit_verified": reading.get("unit_verified", True),
        "unit_source": reading.get("unit_source", "explicit"),
        "location_source": location_source,
        "effective_location": effective_location,
    }
    if farm:
        prov["farm"] = str(farm)
    if plot:
        prov["plot"] = str(plot)
    reading["provenance"] = prov
    reading["effective_location"] = effective_location
    reading["usable_for_scoring"] = weather_scoring_eligible(reading, now=now_dt, max_age_s=max_age_s)["eligible"]
    return reading
