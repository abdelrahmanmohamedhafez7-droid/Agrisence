"""External weather source abstraction for the pre-planting and monitoring journeys.

Design goals
------------
* One source of truth: weather values presented to Rule 2, the outdoor stress
  screening and the combined advisory ranking are all derived from this module.
* Deterministic by default: the shipped fixture provider returns fixed,
  reproducible readings. No network access is required to run the tests.
* Honest failure handling: provider errors, stale readings, missing data and
  failed requests are reported as such — never silently substituted with a
  fabricated value.
* Provenance: every reading carries {source, provider, fetched_at, freshness_s,
  units} so downstream code can report exactly what it used.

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

MAX_TEMPERATURE_C = 65.0
MIN_TEMPERATURE_C = -50.0


class WeatherProviderError(RuntimeError):
    """Raised by the HTTP provider when a live fetch cannot be completed."""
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
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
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
                     fetched_at: datetime, units: str | None = "°C") -> dict:
    return {
        "air_temperature_c": round(float(temperature_c), 2),
        "unit": units,
        "source": source,
        "provider": provider,
        "fetched_at": fetched_at.isoformat(),
    }


def _freshness_s(fetched_at: datetime | None, now: datetime) -> float | None:
    if fetched_at is None:
        return None
    return max(0.0, (now - fetched_at).total_seconds())


class FixtureWeatherProvider:
    """Deterministic, offline fixture provider.

    Reads a fixtures file that can be injected per-region for deterministic
    tests and offline development. Never talks to the network.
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
        key = (region or "default").strip() or "default"
        fixtures = data.get("regions") if isinstance(data.get("regions"), dict) else {}
        entry = fixtures.get(key) or fixtures.get("default")
        if not isinstance(entry, dict):
            raise WeatherProviderError(f"no fixture configured for region {key!r}")
        value = _number(entry.get("air_temperature_c"))
        if value is None:
            raise WeatherProviderError(f"fixture for region {key!r} has no finite air_temperature_c")
        if not MIN_TEMPERATURE_C <= value <= MAX_TEMPERATURE_C:
            raise WeatherProviderError(f"fixture for region {key!r} is out of plausible range")
        fetched_at = _parse_ts(entry.get("fetched_at")) or now_dt
        temperature_source = entry.get("source", "fixture")
        return _reading_payload(
            value,
            source=f"fixture:{region or 'default'}",
            provider=temperature_source,
            fetched_at=fetched_at,
        )


class HttpWeatherProvider:
    """Live-HTTP provider (Open-Meteo, no API key required).

    Implemented but NOT verified in this repository (network access is not
    available in the test/development sandbox and is not assumed in production).
    Every call failure raises WeatherProviderError; no fabricated values are
    ever returned.
    """

    def __init__(self, base_url: str = "https://api.open-meteo.com/v1/forecast",
                 timeout_s: float = 10.0, region_lookup: dict | None = None):
        self.base_url = base_url
        self.timeout_s = timeout_s
        self.region_lookup = region_lookup or {
            "giza": {"latitude": 29.9792, "longitude": 31.1342},
            "cairo": {"latitude": 30.0444, "longitude": 31.2357},
        }

    def fetch(self, region: str | None = None, *, now: Any = None, **_: Any) -> dict:
        key = (region or "giza").strip().lower()
        coords = self.region_lookup.get(key)
        if coords is None:
            raise WeatherProviderError(f"no coordinates configured for region {key!r}")
        try:
            import urllib.request
            import urllib.error
            url = (
                f"{self.base_url}?latitude={coords['latitude']}&longitude={coords['longitude']}"
                "&current=temperature_2m,relative_humidity_2m,windspeed_10m"
                "&timezone=auto"
            )
            with urllib.request.urlopen(url, timeout=self.timeout_s) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            raise WeatherProviderError(f"weather provider unavailable: {exc}") from exc
        current = payload.get("current") if isinstance(payload, dict) else None
        if not isinstance(current, dict):
            raise WeatherProviderError("provider returned no current conditions")
        value = _number(current.get("temperature_2m"))
        if value is None:
            raise WeatherProviderError("provider returned no temperature_2m")
        fetched_at = _parse_ts(current.get("time")) or _aware_now(now)
        return _reading_payload(value, source="http:open-meteo",
                                provider="open-meteo", fetched_at=fetched_at)


PROVIDERS = {
    "fixture": FixtureWeatherProvider,
    "http": HttpWeatherProvider,
}


def normalize_injected_weather(payload: dict, *, now: Any = None) -> dict:
    """Normalize an explicitly injected weather object.

    The request payload itself is a source (e.g. IoT adapters, sensor bridges,
    or a trusted client test). Values are validated and stamped with provenance.
    """
    now_dt = _aware_now(now)
    if not isinstance(payload, dict):
        return {"status": "invalid", "reason": "weather must be an object"}
    for key in ("air_temperature_c", "air_temperature", "temperature", "temperature_2m", "current"):
        raw = payload.get(key)
        if isinstance(raw, dict):
            raw = raw.get("air_temperature_c", raw.get("temperature_2m", raw.get("value")))
        value = _number(raw)
        if value is not None:
            ts = _parse_ts(payload.get("fetched_at") or payload.get("timestamp"))
            if ts is None and payload.get("fetched_at") is None and payload.get("timestamp") is None:
                ts = None  # no provenance supplied; report as not timestamped
            if not MIN_TEMPERATURE_C <= value <= MAX_TEMPERATURE_C:
                return {"status": "invalid", "reason": "air_temperature_c is out of plausible range"}
            if ts is None:
                # Request payload supplied without a timestamp: treated as a
                # point-in-time observation asserted by the caller. Provenance is
                # honestly recorded as unverified-timestamp.
                status = "fresh"
                note = "request_payload_timestamp_unverified"
                reason = "request-payload weather supplied without a timestamp; treated as asserted current"
            elif _freshness_s(ts, now_dt) <= DEFAULT_FRESHNESS_SECONDS:
                status = "fresh"
                note = None
                reason = None
            else:
                status = "stale"
                note = "request_payload_timestamp_stale"
                reason = "request-payload weather timestamp is stale"
            return {
                "status": status,
                "air_temperature_c": round(value, 2),
                "unit": "°C",
                "source": "request_payload",
                "provider": "request_payload",
                "fetched_at": ts.isoformat() if ts else None,
                "freshness_s": _freshness_s(ts, now_dt),
                "content_in_request": True,
                "provenance_note": note,
                "reason": reason,
            }
    return {"status": "missing", "reason": "no usable air temperature in weather object"}


def resolve_weather(payload: dict | None, *, source: str | None = None,
                   region: str | None = None, now: Any = None,
                   max_age_s: float = DEFAULT_FRESHNESS_SECONDS) -> dict:
    """Resolve the effective weather reading for one workflow step.

    Precedence: an explicitly injected weather object wins (with provenance).
    Otherwise the configured provider supplies the reading. Provider failure
    is reported; never fabricated. With no payload and no explicit source, the
    answer is honestly "missing" — nothing is silently substituted.
    """
    now_dt = _aware_now(now)
    if isinstance(payload, dict):
        normalized = normalize_injected_weather(payload, now=now_dt)
        normalized["source"] = "request_payload"
        normalized["provider"] = "request_payload"
        normalized["provenance"] = {
            "source": "request_payload",
            "provider": "request_payload",
            "fetched_at": normalized.get("fetched_at"),
            "freshness_seconds": normalized.get("freshness_s"),
            "units": normalized.get("unit", "°C"),
        }
        if normalized.get("status") == "fresh" or normalized.get("status") == "stale":
            return {**normalized, "provenance": normalized["provenance"]}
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
        reading = provider.fetch(region, now=now_dt)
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
    freshness = _freshness_s(_parse_ts(reading.get("fetched_at")), now_dt)
    return {
        **reading,
        "status": "fresh" if (freshness is not None and freshness <= max_age_s) else "stale",
        "freshness_s": freshness,
        "provenance": {
            "source": reading.get("source"),
            "provider": reading.get("provider"),
            "fetched_at": reading.get("fetched_at"),
            "freshness_seconds": freshness,
            "units": reading.get("unit", "°C"),
        },
    }
