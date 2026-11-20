"""Configurable light-unit conversion for greenhouse Rule 3.

Lux-to-PPFD is spectrum dependent. The built-in daylight factor is an estimate,
not a universal physical constant. Prefer a PAR sensor or site calibration.
"""
from __future__ import annotations

from datetime import datetime
import math
from typing import Any

from .common import Reading, PPFD_UNIT

LUX_UNITS = {"lux", "lx"}


def convert_lux_series_to_ppfd(
    items: list[dict[str, Any]],
    profile: dict[str, Any] | None,
) -> tuple[list[tuple[datetime, Reading]], dict[str, Any]]:
    if not isinstance(items, list):
        raise ValueError("lux_series must be a list")
    if not isinstance(profile, dict) or profile.get("enabled") is not True:
        raise ValueError("Lux-to-PPFD conversion is not enabled in the light_conversion profile")

    factor = profile.get("lux_to_ppfd_factor")
    if isinstance(factor, bool) or not isinstance(factor, (int, float)) or not math.isfinite(float(factor)) or not 0 < float(factor) <= 0.1:
        raise ValueError("light_conversion.lux_to_ppfd_factor must be finite and in (0, 0.1]")

    spectrum = profile.get("spectrum_profile")
    if not isinstance(spectrum, str) or not spectrum.strip():
        raise ValueError("light_conversion.spectrum_profile is required")

    converted: list[tuple[datetime, Reading]] = []
    for index, item in enumerate(items):
        field = f"lux_series[{index}]"
        if not isinstance(item, dict):
            raise ValueError(f"{field} must be an object")
        raw_ts = item.get("timestamp")
        if isinstance(raw_ts, str):
            try:
                timestamp = datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValueError(f"{field}.timestamp must be ISO-8601") from exc
        else:
            timestamp = raw_ts
        if not isinstance(timestamp, datetime) or timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError(f"{field}.timestamp must include timezone information")
        unit = item.get("unit")
        if unit not in LUX_UNITS:
            raise ValueError(f"{field}.unit must be 'lux' or 'lx'; got {unit!r}")
        value = item.get("value")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)) or value < 0:
            raise ValueError(f"{field}.value must be a finite non-negative number")
        quality = item.get("quality", "ok")
        if quality not in ("ok", "good", "valid"):
            raise ValueError(f"{field}.quality is not acceptable: {quality!r}")
        ppfd = float(value) * float(factor)
        converted.append((timestamp, Reading(
            value=ppfd,
            unit=PPFD_UNIT,
            timestamp=timestamp,
            method="lux_to_ppfd_estimate",
            quality=quality,
            source=item.get("source", "BH1750"),
        )))

    return converted, {
        "input_unit": "lux",
        "output_unit": PPFD_UNIT,
        "conversion": "PPFD = Lux * lux_to_ppfd_factor",
        "lux_to_ppfd_factor": float(factor),
        "spectrum_profile": spectrum,
        "status": profile.get("status", "estimated"),
        "calibration_reference": profile.get("calibration_reference"),
        "warning": "Lux-to-PPFD is spectrum dependent; this estimate must be calibrated against a PAR meter for the actual greenhouse light source.",
        "samples_converted": len(converted),
    }
