"""Outside weather from Open-Meteo (plan page 9). Standard library only.

* `forecast_url` / `archive_url` build the request (location and dates come
  from the real experiment; no default coordinates).
* `parse_current` turns the JSON into the two Readings Rule 3 needs
  (outside_t, outside_rh). Bad or missing values give None, never zero.
* `fetch_json(url, opener=None)`: `opener` can be replaced in tests.

Data from the API is tagged source="recorded" (external data, not a sensor
of ours). NOT tested against the live service from the build environment
(network blocked there): tested on a sample payload in the documented format.
"""
import json
import math
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from common import Reading, TEMP_UNIT, RH_UNIT

FORECAST = "https://api.open-meteo.com/v1/forecast"
ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"


def _check_loc(lat, lon):
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("latitude/longitude out of range")


def forecast_url(lat, lon):
    _check_loc(lat, lon)
    q = {"latitude": lat, "longitude": lon, "timezone": "UTC",
         "current": "temperature_2m,relative_humidity_2m"}
    return FORECAST + "?" + urllib.parse.urlencode(q)


def archive_url(lat, lon, start_date, end_date):
    """Historical hourly data for the real experiment place and dates
    (dates as 'YYYY-MM-DD')."""
    _check_loc(lat, lon)
    if datetime.fromisoformat(start_date) > datetime.fromisoformat(end_date):
        raise ValueError("start_date after end_date")
    q = {"latitude": lat, "longitude": lon, "start_date": start_date,
         "end_date": end_date, "timezone": "UTC",
         "hourly": "temperature_2m,relative_humidity_2m"}
    return ARCHIVE + "?" + urllib.parse.urlencode(q)


def fetch_json(url, opener=None, timeout=10):
    opener = opener or (lambda u: urllib.request.urlopen(u, timeout=timeout))
    with opener(url) as r:
        return json.loads(r.read().decode("utf-8"))


def _num(v):
    return float(v) if isinstance(v, (int, float)) and math.isfinite(v) else None


def _time(s, offset_s):
    try:
        t = datetime.fromisoformat(s)
    except (TypeError, ValueError):
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone(timedelta(seconds=offset_s or 0)))
    return t


def parse_current(payload):
    """-> (outside_t Reading | None, outside_rh Reading | None)."""
    cur = (payload or {}).get("current") or {}
    t = _time(cur.get("time"), payload.get("utc_offset_seconds", 0))
    units = (payload or {}).get("current_units") or {}
    if t is None or units.get("temperature_2m") not in (None, "°C") \
            or units.get("relative_humidity_2m") not in (None, "%"):
        return None, None
    tv, rv = _num(cur.get("temperature_2m")), _num(cur.get("relative_humidity_2m"))
    mk = lambda v, u: Reading(v, u, None, t, "ok", "recorded") if v is not None else None
    return mk(tv, TEMP_UNIT), mk(rv, RH_UNIT)


def parse_hourly(payload):
    """Archive/forecast hourly arrays -> list of (time, temp_C, rh_%) with
    missing values kept as None."""
    h = (payload or {}).get("hourly") or {}
    off = (payload or {}).get("utc_offset_seconds", 0)
    times = h.get("time") or []
    ts = h.get("temperature_2m") or []
    rs = h.get("relative_humidity_2m") or []
    if not (len(times) == len(ts) == len(rs)):
        raise ValueError("hourly arrays have different lengths")
    return [(_time(a, off), _num(b), _num(c)) for a, b, c in zip(times, ts, rs)]


def current_outside(lat, lon, opener=None):
    """Fetch and parse; any network/parse problem -> (None, None)."""
    try:
        return parse_current(fetch_json(forecast_url(lat, lon), opener))
    except Exception:
        return None, None
