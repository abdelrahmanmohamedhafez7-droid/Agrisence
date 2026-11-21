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
from datetime import datetime, timezone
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


class FixtureWeatherProvider:
    """Deterministic, offline fixture provider.

    Reads a fixtures file that can be injected per-region for deterministic
    tests and offline development. Never talks to the network. The fixture is
    explicitly NOT live data.
    """

    def __init__(self, fixtures_path: str | Path | None = None):
        path = Path(fixtures_path) if fixtures_path else DEFAULT_FIXTURES
        self.fixtures_path = path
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
        entries: list[dict] = []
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
                normalized = {
                    "temperature_2m": "temperature_2m",
                    "relative_humidity_2m": "relative_humidity_pct",
                    "precipitation": "precipitation_mm",
                    "wind_speed_10m": "wind_speed_kmh",
                }[key]
                entry[normalized] = round(float(number), 2)
            if entry.get("temperature_2m") is None and not any(k != "time" for k in entry):
                continue
            entries.append(entry)
        hourly_units = {
            "temperature_2m": units.get("temperature_2m"),
            "relative_humidity_2m": units.get("relative_humidity_2m"),
            "precipitation": units.get("precipitation"),
            "wind_speed_10m": units.get("wind_speed_10m"),
        }
        return (entries, hourly_units)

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
        humidity = _number(current.get("relative_humidity_2m"))
        if humidity is not None:
            payload_out["relative_humidity_pct"] = round(float(humidity), 1)
        precipitation = _number(current.get("precipitation"))
        if precipitation is not None:
            payload_out["precipitation_mm"] = round(float(precipitation), 2)
        wind = _number(current.get("wind_speed_10m"))
        if wind is not None:
            payload_out["wind_speed_kmh"] = round(float(wind), 1)
        units_raw = payload.get("current_units") if isinstance(payload.get("current_units"), dict) else {}
        payload_out["units_detail"] = {
            "temperature_2m": units_raw.get("temperature_2m"),
            "relative_humidity_2m": units_raw.get("relative_humidity_2m"),
            "precipitation": units_raw.get("precipitation"),
            "wind_speed_10m": units_raw.get("wind_speed_10m"),
        }
        payload_out["units_detail"] = {k: v for k, v in payload_out["units_detail"].items() if v}
        parsed_hourly = self._parse_hourly(payload, tz, now)
        if parsed_hourly is not None:
            entries, hourly_units = parsed_hourly
            payload_out["hourly_forecast"] = entries
            payload_out["hourly_units"] = {k: v for k, v in hourly_units.items() if v}
            payload_out["forecast_horizon_hours"] = self.FORECAST_HOURS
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


def normalize_injected_weather(payload: dict, *, now: Any = None,
                              max_age_s: float = DEFAULT_FRESHNESS_SECONDS) -> dict:
    """Normalize an explicitly injected weather object.

    The request payload itself is a source (e.g. IoT adapters or a trusted
    client). Injected readings without a timestamp are NOT reported as fresh
    measurements — they are reported as unverified. Unparseable or future
    timestamps are never silently substituted with 'now'.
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
    unverified = {
        "unit_verified": unit_verified,
        "unit_source": unit_source,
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
        **unverified,
    }


def resolve_weather(payload: dict | None, *, source: str | None = None,
                   region: str | None = None, now: Any = None,
                   max_age_s: float = DEFAULT_FRESHNESS_SECONDS,
                   latitude: Any = None, longitude: Any = None,
                   farm: Any = None, plot: Any = None) -> dict:
    """Resolve the effective weather reading for one workflow step.

    Precedence: an explicitly injected weather object wins (with provenance).
    Otherwise the configured provider supplies the reading. Provider failure
    is reported; never fabricated. With no payload and no explicit source, the
    answer is honestly "missing" — nothing is silently substituted.
    """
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
        return normalized
    if source not in PROVIDERS:
        return {
            "status": "missing",
            "reason": "no weather supplied and no weather_source configured",
            "source": "missing",
            "provider": "none",
            "fetched_at": None,
            "freshness_s": None,
            "provenance": {
                "source": "missing",
                "provider": "none",
                "fetched_at": None,
                "freshness_seconds": None,
                "units": None,
            },
        }
    provider_name = source
    try:
        provider = PROVIDERS[provider_name]()
        reading = provider.fetch(region, now=now_dt, latitude=latitude, longitude=longitude)
    except WeatherProviderError as exc:
        return {
            "status": "provider_failure",
            "reason": str(exc),
            "source": "provider_unavailable",
            "provider": provider_name,
            "fetched_at": None,
            "freshness_s": None,
            "provenance": {
                "source": "provider_unavailable",
                "provider": provider_name,
                "fetched_at": None,
                "freshness_seconds": None,
                "units": None,
                "error": str(exc),
            },
        }
    except Exception as exc:  # defensive; provider bug must never reach callers silently
        return {
            "status": "provider_failure",
            "reason": f"weather provider raised: {exc}",
            "source": "provider_unavailable",
            "provider": provider_name,
            "fetched_at": None,
            "freshness_s": None,
            "provenance": {
                "source": "provider_unavailable",
                "provider": provider_name,
                "fetched_at": None,
                "freshness_seconds": None,
                "units": None,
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
            "provenance": {
                "source": reading.get("source"),
                "provider": reading.get("provider"),
                "fetched_at": None,
                "freshness_seconds": None,
                "units": reading.get("unit", "°C"),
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
            "provenance": {
                "source": reading.get("source"),
                "provider": reading.get("provider"),
                "fetched_at": fetched_at.isoformat(),
                "freshness_seconds": None,
                "units": reading.get("unit"),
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
    }
    if farm:
        prov["farm"] = str(farm)
    if plot:
        prov["plot"] = str(plot)
    reading["provenance"] = prov
    return reading
