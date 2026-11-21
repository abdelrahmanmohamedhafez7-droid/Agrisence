"""Application-level weather provider configuration (M1-D).

Reads reproducible environment-based configuration so a deployment can choose
which provider supplies external weather when the request does not supply one.

Precedence (documented, deterministic):
  1. Explicit injected `weather` payload on the request — always wins (provenance
     reported).
  2. Explicit `weather_source` on the request — wins over application config.
  3. Application-level configuration below — used when neither is supplied.
  4. No configuration — honest `missing` status (nothing is silently substituted).

Never hardcodes a live/unsafe default: the shipped default is "none" (offline),
so tests and offline development never issue unexpected network calls.

Environment variables:
  AGRISENCE_WEATHER_PROVIDER   none | fixture | http   (default: none)
  AGRISENCE_WEATHER_REGION     region name for fixture/http (e.g. giza)
  AGRISENCE_WEATHER_LATITUDE   explicit fallback latitude (config-level, never invented)
  AGRISENCE_WEATHER_LONGITUDE  explicit fallback longitude
  AGRISENCE_WEATHER_TIMEOUT_S  HTTP timeout in seconds (default: 10)
  AGRISENCE_WEATHER_FIXTURES   explicit fixture JSON path (default: shipped fixtures)
  AGRISENCE_FARM_LOCATIONS     explicit trusted farm-location JSON path (default: config/farm_locations.json)
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Mapping

_VALID_PROVIDERS = ("none", "fixture", "http")


class WeatherConfigError(ValueError):
    pass


@dataclass(frozen=True)
class WeatherProviderConfig:
    """Effective application weather configuration (normalized, validated)."""
    provider: str  # none | fixture | http
    region: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    timeout_s: float = 10.0
    fixtures_path: str | None = None
    farm_locations_path: str | None = None
    source_note: str = "none"

    @property
    def enabled(self) -> bool:
        return self.provider != "none"


def _number(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        try:
            out = float(value)
        except ValueError:
            return None
        return out if out != float("inf") and out != float("-inf") else None
    keep = str(value).strip()
    if not keep:
        return None
    try:
        out = float(keep)
    except ValueError:
        return None
    return out if out == out and abs(out) != float("inf") else None


def from_env(env: Mapping[str, str] | None = None) -> WeatherProviderConfig:
    """Build the effective application weather config from the environment.

    Any invalid value raises WeatherConfigError (which the resolver converts
    into an honest provider_failure, never a crash).
    """
    env = env if env is not None else os.environ

    def _get(name: str) -> str | None:
        raw = env.get(name)
        if raw is None:
            return None
        raw = str(raw).strip()
        return raw or None

    provider = (_get("AGRISENCE_WEATHER_PROVIDER") or "none").lower()
    if provider not in _VALID_PROVIDERS:
        raise WeatherConfigError(
            f"invalid AGRISENCE_WEATHER_PROVIDER {provider!r}; "
            f"expected one of {', '.join(_VALID_PROVIDERS)}"
        )
    region = _get("AGRISENCE_WEATHER_REGION")
    latitude = _number(_get("AGRISENCE_WEATHER_LATITUDE"))
    longitude = _number(_get("AGRISENCE_WEATHER_LONGITUDE"))
    timeout_raw = _get("AGRISENCE_WEATHER_TIMEOUT_S")
    timeout_s = 10.0
    if timeout_raw is not None:
        try:
            timeout_s = float(timeout_raw)
        except ValueError as exc:
            raise WeatherConfigError("AGRISENCE_WEATHER_TIMEOUT_S must be a number") from exc
        if not (0.1 <= timeout_s <= 120.0):
            raise WeatherConfigError("AGRISENCE_WEATHER_TIMEOUT_S must be between 0.1 and 120 seconds")
    fixtures_path = _get("AGRISENCE_WEATHER_FIXTURES")
    farm_locations_path = _get("AGRISENCE_FARM_LOCATIONS")
    if latitude is not None and (not -90 <= latitude <= 90):
        raise WeatherConfigError("AGRISENCE_WEATHER_LATITUDE out of range")
    if longitude is not None and (not -180 <= longitude <= 180):
        raise WeatherConfigError("AGRISENCE_WEATHER_LONGITUDE out of range")
    if latitude is None and longitude is None:
        pass
    elif latitude is None or longitude is None:
        raise WeatherConfigError("latitude and longitude must be supplied together")
    source_note = "env" if provider != "none" else "none"
    return WeatherProviderConfig(
        provider=provider,
        region=region,
        latitude=latitude,
        longitude=longitude,
        timeout_s=timeout_s,
        fixtures_path=fixtures_path,
        farm_locations_path=farm_locations_path,
        source_note=source_note,
    )


def as_provider_kwargs() -> dict:
    """Backward-compatible helper: an empty config behaves like 'none'."""
    return {}
