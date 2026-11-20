"""Conservative outdoor weather adapter for six unified workflows.

This is context, not an agronomic scoring/actuator authority. No default location.
Fetch only for caller-supplied latitude/longitude and never fake fallback values.
"""
from __future__ import annotations

from datetime import datetime, timezone
from math import isfinite
from threading import RLock
from time import monotonic
from typing import Any, Callable
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import json

API_URL = "https://api.open-meteo.com/v1/forecast"
VARIABLES = ("temperature_2m", "relative_humidity_2m", "precipitation", "wind_speed_10m")
EXPECTED_UNITS = {"temperature_2m": "°C", "relative_humidity_2m": "%", "precipitation": "mm", "wind_speed_10m": "km/h"}
FIELD_NAMES = {"temperature_2m": "air_temperature_c", "relative_humidity_2m": "relative_humidity_pct", "precipitation": "precipitation_mm", "wind_speed_10m": "wind_speed_kmh"}
CACHE_SECONDS = 300
MAX_CURRENT_AGE_SECONDS = 3 * 3600


def _finite(value, minimum, maximum):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or not minimum <= value <= maximum:
        raise ValueError("Invalid provider value or unit range")
    return float(value)


def _utc_time(value: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError("Provider time missing")
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if t.tzinfo is None:
        # URL explicitly requests UTC, so naïve ISO timestamps are UTC.
        t = t.replace(tzinfo=timezone.utc)
    return t.astimezone(timezone.utc)


def _fetch_url(url: str) -> dict:
    req = Request(url, headers={"User-Agent": "AgriSense-Development-Weather/1.0", "Accept": "application/json"})
    with urlopen(req, timeout=5.0) as response:
        raw = response.read(512 * 1024 + 1)
    if len(raw) > 512 * 1024:
        raise ValueError("Weather response exceeds size limit")
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Weather response must be an object")
    return data


def _parse(data: dict, lat: float, lon: float, now: datetime) -> dict[str, Any]:
    if data.get("error"):
        raise ValueError("Provider returned an error")
    if not isinstance(data.get("current"), dict) or not isinstance(data.get("current_units"), dict):
        raise ValueError("Provider current weather is missing")
    current, units = data["current"], data["current_units"]
    for name, expected in EXPECTED_UNITS.items():
        if name in current and units.get(name) != expected:
            raise ValueError("Unexpected provider units")
    if "temperature_2m" not in current or "relative_humidity_2m" not in current:
        raise ValueError("Temperature and humidity are required")
    when = _utc_time(current.get("time"))
    age = (now - when).total_seconds()
    if age < -900 or age > MAX_CURRENT_AGE_SECONDS:
        return {"status": "stale", "source": "open_meteo", "location": {"latitude": lat, "longitude": lon},
                "observed_at_utc": when.isoformat(), "reason": "Provider current weather is not fresh", "weather": None,
                "hourly_forecast": [], "weather_scored": False}
    ranges = {"temperature_2m": (-90, 65), "relative_humidity_2m": (0, 100), "precipitation": (0, 2000), "wind_speed_10m": (0, 500)}
    values: dict[str, float] = {}
    for key, (minv, maxv) in ranges.items():
        if key in current and current[key] is not None:
            values[FIELD_NAMES[key]] = _finite(current[key], minv, maxv)
    values["air_temperature"] = values["air_temperature_c"]
    values["air_humidity"] = values["relative_humidity_pct"]
    # Rain and wind are required for the project's complete current-weather
    # contract. Missing values remain absent and explicitly downgrade status.
    missing_current = [FIELD_NAMES[key] for key in VARIABLES if FIELD_NAMES[key] not in values]
    hours: list[dict[str, Any]] = []
    hourly = data.get("hourly")
    hourly_units = data.get("hourly_units")
    if isinstance(hourly, dict) and isinstance(hourly_units, dict) and isinstance(hourly.get("time"), list):
        arrays = {key: hourly.get(key) for key in VARIABLES}
        count = len(hourly["time"])
        if (count <= 168 and all(isinstance(arrays[k], list) and len(arrays[k]) == count and hourly_units.get(k) == EXPECTED_UNITS[k] for k in VARIABLES)):
            for idx in range(count):
                timestamp = _utc_time(hourly["time"][idx])
                if timestamp < now.replace(minute=0, second=0, microsecond=0) or len(hours) >= 24:
                    continue
                row = {"timestamp_utc": timestamp.isoformat()}
                for key, (minv, maxv) in ranges.items():
                    value = arrays[key][idx]
                    row[FIELD_NAMES[key]] = _finite(value, minv, maxv) if value is not None else None
                hours.append(row)
    return {"status": "completed" if len(hours) > 0 and not missing_current else "partial", "source": "open_meteo",
            "location": {"latitude": lat, "longitude": lon},
            "retrieved_at_utc": now.isoformat(), "observed_at_utc": when.isoformat(),
            "weather": values, "hourly_forecast": hours,
            "missing_current_fields": missing_current,
            "forecast_available": bool(hours),
            "units": {v: EXPECTED_UNITS[k] for k, v in FIELD_NAMES.items()},
            "weather_scored": False, "note": "External weather context only; crop-specific weather score not calculated"}


class WeatherContextService:
    def __init__(self, fetch: Callable[[str], dict] | None = None):
        self.fetch = fetch or _fetch_url
        self._lock = RLock()
        self._cache: dict[tuple[float, float], tuple[float, dict]] = {}

    def resolve(self, latitude: float | None, longitude: float | None, provided: dict | None = None) -> dict[str, Any]:
        if provided is not None:
            if not isinstance(provided, dict):
                raise ValueError("weather must be an object")
            return {"status": "provided_unverified", "source": "request_payload_unverified",
                    "location": {"latitude": latitude, "longitude": longitude} if latitude is not None and longitude is not None else None,
                    "weather": provided, "hourly_forecast": [], "weather_scored": False}
        if latitude is None or longitude is None:
            return {"status": "location_required", "source": "none", "weather": None,
                    "hourly_forecast": [], "weather_scored": False,
                    "reason": "Provide both latitude and longitude for external weather retrieval"}
        if not (isfinite(latitude) and isfinite(longitude) and -90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise ValueError("Coordinates must be finite within geographic bounds")
        key = (latitude, longitude)
        with self._lock:
            cached = self._cache.get(key)
            if cached and monotonic() - cached[0] < CACHE_SECONDS:
                return dict(cached[1], cache_hit=True)
        query = {"latitude": latitude, "longitude": longitude, "timezone": "UTC", "forecast_hours": 24,
                 "current": ",".join(VARIABLES), "hourly": ",".join(VARIABLES),
                 "temperature_unit": "celsius", "wind_speed_unit": "kmh", "precipitation_unit": "mm"}
        url = API_URL + "?" + urlencode(query)
        try:
            result = _parse(self.fetch(url), latitude, longitude, datetime.now(timezone.utc))
        except (Exception):
            return {"status": "provider_unavailable", "source": "open_meteo", "weather": None,
                    "location": {"latitude": latitude, "longitude": longitude},
                    "hourly_forecast": [], "weather_scored": False,
                    "reason": "External weather provider unavailable or returned invalid data"}
        if result["status"] in {"completed", "partial"}:
            with self._lock:
                if len(self._cache) >= 128:
                    self._cache.pop(next(iter(self._cache)))
                self._cache[key] = (monotonic(), result)
        return result


weather_service = WeatherContextService()
