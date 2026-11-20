import math
from datetime import datetime, timezone
from common import *


def _settings():
    return load_json("profiles.json").get("rule3_settings", {})


def daypart(local_dt: datetime, day_start=None, day_end=None):
    s = _settings()
    day_start = s.get("day_start", 6) if day_start is None else day_start
    day_end = s.get("day_end", 18) if day_end is None else day_end
    return "day" if day_start <= local_dt.hour < day_end else "night"


def compute_dli(
    ppfd_series,
    day_seconds=86400,
    max_gap_s=900,
    min_coverage=0.9,
    expected_s=None,
):
    """DLI (mol/m2/day) = sum(PPFD[umol/m2/s] * dt[s]) / 1e6, PPFD only.

    expected_s: seconds the log should cover. Default = day_seconds (a 24 h
    log with zeros at night). For a daylight-only log pass the photoperiod
    length, so a normal daytime log is not always called incomplete.
    """
    if day_seconds <= 0 or max_gap_s <= 0:
        raise ValueError("day_seconds and max_gap_s must be positive")
    expected_s = day_seconds if expected_s is None else expected_s
    if expected_s <= 0 or expected_s > day_seconds:
        raise ValueError("expected_s must be in (0, day_seconds]")

    series = list(ppfd_series)

    if len(series) < 2:
        raise ValueError("At least two PPFD readings are required")

    for _, r in series:
        if r.unit not in PPFD_UNITS:
            raise ValueError(
                f"PPFD must be in {PPFD_UNIT}, not {r.unit} "
                "(no lux or W/m2 conversion)"
            )

    span = (series[-1][0] - series[0][0]).total_seconds()
    if span > day_seconds:
        raise ValueError(
            "PPFD series spans more than one day; pass one day at a time"
        )

    total, covered, gaps = 0.0, 0.0, 0

    for (t0, r0), (t1, _) in zip(series, series[1:]):
        ok, _ = check_reading(r0, lo=0, hi=3000)
        dt = (t1 - t0).total_seconds()

        if not ok or dt <= 0 or dt > max_gap_s:
            gaps += 1
            continue

        total += r0.value * dt
        covered += dt

    coverage = min(covered / expected_s, 1.0)

    return {
        "dli_mol": total / 1e6,
        "coverage": coverage,
        "gaps": gaps,
        "complete": coverage >= min_coverage and gaps == 0,
    }


_ON_STATES = ("on", "open", True)
_OFF_STATES = ("off", "closed", False)


def _device_state(device):
    """True = on/open, False = off/closed, None = unknown or unreadable."""
    if not device or not device.get("readable"):
        return None
    st = device.get("state")
    if isinstance(st, str):
        st = st.lower()
    if st in _ON_STATES:
        return True
    if st in _OFF_STATES:
        return False
    return None


# Model input: last 6 readings, oldest -> newest, columns in this order.
FORECAST_FEATURES = ("Tair", "Rhair", "Tout", "Rhout", "Tot_PAR")
FORECAST_STEPS = 6


def _forecast_from_model(forecaster, window, res):
    """Call an injected forecaster (e.g. the trained model) safely.

    forecaster(window) -> {"temp_15m": degC, "rh_15m": %RH} or None.
    The forecast is ADVISORY: it only adds early-warning reasons, it never
    creates a device command. Any problem -> no forecast (None), never a
    guess and never an exception.
    """
    try:
        rows = [list(r) for r in window]
        valid = len(rows) == FORECAST_STEPS and all(
            len(r) == len(FORECAST_FEATURES)
            and all(
                isinstance(x, (int, float)) and math.isfinite(x) for x in r
            )
            for r in rows
        )
    except TypeError:
        valid = False

    if not valid:
        res.reasons.append(
            f"Forecast skipped: need {FORECAST_STEPS} finite readings x "
            f"{FORECAST_FEATURES}, oldest to newest"
        )
        return None

    try:
        out = forecaster(rows)
    except Exception as ex:  # a model failure must not break the rule
        res.reasons.append(f"Forecast skipped: model error ({ex})")
        return None

    if out is None:  # model chose not to forecast: that is fine
        return None

    try:
        t, rh = float(out["temp_15m"]), float(out["rh_15m"])
    except (TypeError, KeyError, ValueError):
        res.reasons.append("Forecast skipped: model output not understood")
        return None

    if not (math.isfinite(t) and math.isfinite(rh)
            and -10 <= t <= 60 and 0 <= rh <= 100):
        res.reasons.append("Forecast skipped: model output out of range")
        return None

    res.details["forecast_source"] = "model"
    return {"temp_15m": t, "rh_15m": rh}


def _range_status(v, lo, hi):
    return "low" if v < lo else "high" if v > hi else "ok"


def assess_greenhouse(
    crop,
    stage,
    local_dt,
    air_t: Reading,
    air_rh: Reading,
    ppfd_series=None,
    co2: Reading = None,
    soil_result: Result = None,
    outside_t: Reading = None,
    forecast: dict = None,
    devices: dict = None,
    now=None,
    outside_rh: Reading = None,
    ppfd_log="24h",
    forecaster=None,
    forecast_window=None,
    lamp_hours_today=None,
):
    """lamp_hours_today: hours the lamp already ran today (state kept by the
    caller, like Rule 4). Unknown (None) means no lamp ON command.

    devices[name] may carry "state": "on"/"open"/"off"/"closed" (or a bool).
    A device whose state is unknown is never given an OFF command.

    forecaster / forecast_window (optional): if `forecast` is not given,
    forecaster(forecast_window) is called to build it. The window is 6 rows
    of (Tair, Rhair, Tout, Rhout, Tot_PAR), oldest first. Advisory only.

    ppfd_log: '24h' (log covers the whole day, zeros at night) or
    'daylight' (log covers only the day hours from rule3_settings)."""
    prof = load_json("profiles.json")["crops"].get(crop, {}).get("greenhouse")
    settings = _settings()

    ref = {"cucumber": "CV268", "tomato": "CV266"}.get(crop, "?")

    res = Result(
        rule="3_greenhouse",
        status=OK,
        references=[ref, "Purdue HO-238-W (DLI)"],
    )

    if not prof or stage not in prof.get("air", {}):
        res.status = INSUFFICIENT
        res.missing.append("crop_stage_profile")
        res.reasons.append("No requirements profile for this crop/stage")
        return res

    provisional_caveat(res, prof)

    series_readings = [r for _, r in (ppfd_series or [])]
    res.data_sources = sources_of(
        air_t, air_rh, co2, outside_t, outside_rh, *series_readings
    )

    target = prof["air"][stage][daypart(local_dt)]
    factors = {}
    commands = []

    for name, reading, limits, unit in (
        ("temp", air_t, target["t"], TEMP_UNIT),
        ("rh", air_rh, target["rh"], RH_UNIT),
    ):
        ok, why = check_reading(
            reading,
            now=now,
            max_age_s=600,
            units=[unit],
        )

        if not ok:
            factors[name] = "insufficient"
            res.missing.append(name)
            res.reasons.append(f"{name}: {why}")
        else:
            factors[name] = _range_status(reading.value, limits[0], limits[1])

            if factors[name] != "ok":
                res.reasons.append(
                    f"{name} {reading.value} is {factors[name]} "
                    f"(target {limits[0]}-{limits[1]})"
                )

    if forecast is None and forecaster is not None:
        if forecast_window is None:
            res.reasons.append("Forecast skipped: no readings window given")
        else:
            forecast = _forecast_from_model(forecaster, forecast_window, res)

    if forecast:
        for name, key, limits in (
            ("temp", "temp_15m", target["t"]),
            ("rh", "rh_15m", target["rh"]),
        ):
            value = forecast.get(key)

            if (
                value is not None
                and factors.get(name) == "ok"
                and _range_status(value, limits[0], limits[1]) != "ok"
            ):
                res.reasons.append(
                    f"Early warning: {name} is forecast at {value} "
                    "within 15 minutes, outside the target"
                )

    if ppfd_series:
        try:
            if ppfd_log == "daylight":
                expected = (
                    settings.get("day_end", 18) - settings.get("day_start", 6)
                ) * 3600
            elif ppfd_log == "24h":
                expected = None
            else:
                raise ValueError("ppfd_log must be '24h' or 'daylight'")
            dli = compute_dli(ppfd_series, expected_s=expected)
            dli["log_mode"] = ppfd_log
            res.details["dli"] = dli
            limits = prof["dli_mol"]

            if not dli["complete"]:
                factors["light"] = "incomplete_day"
                res.reasons.append(
                    "DLI is for an incomplete day or has gaps; "
                    "not a final judgement"
                )
            else:
                factors["light"] = _range_status(
                    dli["dli_mol"], limits["min"], limits["max"]
                )
                v = dli["dli_mol"]
                if "good_min" in limits:
                    good_max = limits.get("good_max", limits["max"])
                    hq = limits.get("high_quality_min")
                    dli["level"] = (
                        "below_minimum" if v < limits["min"]
                        else "minimum_acceptable" if v < limits["good_min"]
                        else "good" if v <= good_max
                        else "above_good_range" if hq is None
                        else "between_good_and_high_quality" if v < hq
                        else "high_quality"
                    )
                dli["limit_source"] = limits.get("source")
                if crop == "cucumber":
                    dli["outside_plan_source"] = (
                        "Cucumber DLI limits come from MSU/Cornell, which are "
                        "not in the plan's reference list (provisional)")

                if factors["light"] != "ok":
                    res.reasons.append(
                        f"DLI {dli['dli_mol']:.2f} mol/m²/day "
                        f"is {factors['light']} "
                        f"(target {limits['min']}-{limits['max']})"
                    )

        except (ValueError, TypeError, AttributeError) as ex:
            factors["light"] = "insufficient"
            res.missing.append("light")
            res.reasons.append(f"DLI could not be calculated: {ex}")
    else:
        factors["light"] = "insufficient"
        res.missing.append("light")

    ok, why = check_reading(
        co2,
        now=now,
        max_age_s=900,
        units=[PPM_UNIT],
        lo=0,
        hi=10000,
    )

    if ok:
        factors["co2"] = _range_status(
            co2.value, prof["co2_ppm"]["min"], prof["co2_ppm"]["max"]
        )

        if factors["co2"] == "low":
            res.reasons.append(
                "CO2 is low: review ventilation and CO2 readings; "
                "there is no CO2 injection device"
            )
        elif factors["co2"] == "high":
            res.reasons.append(
                "CO2 is above the target range; verify the reading "
                "and review greenhouse conditions"
            )
    else:
        factors["co2"] = "insufficient"
        res.missing.append("co2")
        res.reasons.append(f"CO2: {why}")

    if soil_result is not None:
        factors["soil"] = soil_result.status

        if soil_result.status == INSUFFICIENT:
            res.missing.append("soil")

    def usable(device_name):
        device = (devices or {}).get(device_name)
        return bool(
            device and device.get("readable") and device.get("healthy")
        )

    ok_out, outside_why = check_reading(
        outside_t, now=now, max_age_s=1800, units=[TEMP_UNIT]
    )
    ok_rh_out, outside_rh_why = check_reading(
        outside_rh, now=now, max_age_s=1800, units=[RH_UNIT], lo=0, hi=100
    )

    if factors.get("temp") == "high":
        if not (usable("fan") or usable("vent")):
            res.reasons.append(
                "Temperature is high but the fan/vent is unavailable "
                "or its state is unknown: alert only, no command"
            )
            commands.append(
                {
                    "device": "alert",
                    "action": "notify_user",
                    "reason": "device_unavailable",
                }
            )

        elif not ok_out:
            res.reasons.append(
                f"Outside temperature is unknown ({outside_why}); "
                "no ventilation command"
            )

        elif outside_t.value >= air_t.value:
            res.reasons.append(
                "Outside air is warmer than inside: ventilation will not cool"
            )

        else:
            device_name = "vent" if usable("vent") else "fan"
            commands.append(
                {
                    "device": device_name,
                    "action": "on_or_open",
                    "reason": "temp_high_outside_cooler",
                }
            )

    if (
        factors.get("rh") == "high"
        and factors.get("temp") != "insufficient"
        and usable("vent")
    ):
        margin = settings.get("rh_vent_max_outside_warmer_c", 5)
        already_open = any(
            c.get("device") == "vent"
            and c.get("action") in ("open", "on_or_open")
            for c in commands
        )

        if not ok_out:
            res.reasons.append(
                f"Humidity is high but outside temperature is unknown "
                f"({outside_why}); no vent command"
            )
        elif not ok_rh_out:
            res.reasons.append(
                f"Humidity is high but outside humidity is unknown "
                f"({outside_rh_why}); no vent command"
            )
        elif factors.get("temp") == "low" or (
            outside_t.value < target["t"][0]
            and air_t.value <= target["t"][0] + 2
        ):
            res.reasons.append(
                "Humidity is high but it is cold inside or outside air is "
                "colder than the temperature target: venting would "
                "over-cool; no vent command"
            )
        elif outside_t.value > air_t.value + margin:
            res.reasons.append(
                "Humidity is high but outside air is much warmer: "
                "venting would raise the temperature; no vent command"
            )
        elif outside_rh.value >= air_rh.value:
            res.reasons.append(
                "Humidity is high but outside air is not drier than inside: "
                "ventilation will not dehumidify; no vent command"
            )
        elif not already_open:
            commands.append(
                {"device": "vent", "action": "open", "reason": "rh_high"}
            )


    # ---- OFF commands (hysteresis) -------------------------------------
    # Rule 3 used to emit ON commands only. A device that is ON/open is now
    # switched OFF/closed when the reason for it is gone. If the air data is
    # not valid the state is held (the safety layer applies its own fallback).
    hyst_t = settings.get("hysteresis_t_c", 0.5)
    hyst_rh = settings.get("hysteresis_rh_pct", 2.0)
    data_ok = (
        factors.get("temp") in ("ok", "low", "high")
        and factors.get("rh") in ("ok", "low", "high")
    )
    requested_on = {
        c["device"]
        for c in commands
        if c.get("action") in ("on_or_open", "open", "on")
    }
    t_hi, rh_hi = target["t"][1], target["rh"][1]

    for dev, off_action in (("fan", "off"), ("vent", "close")):
        d = (devices or {}).get(dev)

        if _device_state(d) is not True or dev in requested_on:
            continue

        if not data_ok:
            res.reasons.append(
                f"{dev} is on but the air data is not valid: state held"
            )
            continue

        why = None
        if factors["temp"] == "low":
            why = "cold_inside"
        elif factors["temp"] == "high" or factors["rh"] == "high":
            why = "ventilation_not_helping"
        elif (
            air_t.value <= t_hi - hyst_t
            and air_rh.value <= rh_hi - hyst_rh
        ):
            why = "target_reached"

        if why:
            commands.append(
                {"device": dev, "action": off_action, "reason": why}
            )

    # ---- Lamp (supplemental light) -------------------------------------
    lamp_cfg = settings.get("lamp", {})
    lamp = (devices or {}).get("lamp")

    if lamp is not None and lamp_cfg.get("enabled", False):
        lamp_state = _device_state(lamp)
        limits = (prof or {}).get("dli_mol", {})
        dli_now = res.details.get("dli")
        w0 = lamp_cfg.get("window_start_h", 5)
        w1 = lamp_cfg.get("window_end_h", 21)
        hour = local_dt.hour + local_dt.minute / 60
        in_window = w0 <= hour < w1
        max_h = lamp_cfg.get("max_hours_per_day", 6)
        target_dli = limits.get("good_min", limits.get("min"))
        temp_high = factors.get("temp") == "high"

        off_why = None
        if lamp_state is True:
            if not in_window:
                off_why = "window_end"
            elif lamp_hours_today is not None and lamp_hours_today >= max_h:
                off_why = "max_hours"
            elif (
                dli_now
                and target_dli is not None
                and dli_now["dli_mol"] >= target_dli
            ):
                off_why = "dli_target_reached"
            elif temp_high:
                off_why = "temp_high"
            if off_why:
                commands.append(
                    {"device": "lamp", "action": "off", "reason": off_why}
                )

        elif lamp_state is False and usable("lamp"):
            ok_p, why_p = (False, "no PPFD readings")
            if ppfd_series:
                last = ppfd_series[-1][1]
                ok_p, why_p = check_reading(
                    last, now=now, max_age_s=600, units=list(PPFD_UNITS),
                    lo=0, hi=3000,
                )
            if not in_window:
                pass
            elif target_dli is None or not dli_now:
                res.reasons.append("Lamp not started: DLI so far is unknown")
            elif not ok_p:
                res.reasons.append(f"Lamp not started: PPFD {why_p}")
            elif lamp_hours_today is None:
                res.reasons.append(
                    "Lamp not started: hours run today are unknown"
                )
            elif lamp_hours_today >= max_h:
                res.reasons.append("Lamp not started: daily hour limit reached")
            elif temp_high:
                res.reasons.append(
                    "Lamp not started: greenhouse is too hot (lamp adds heat)"
                )
            else:
                day0 = settings.get("day_start", 6)
                day1 = settings.get("day_end", 18)
                frac = min(max((hour - day0) / (day1 - day0), 0.0), 1.0)
                expected = target_dli * frac
                last_ppfd = ppfd_series[-1][1].value
                if (
                    dli_now["dli_mol"] < expected
                    and last_ppfd < lamp_cfg.get("ppfd_on_below", 150)
                ):
                    commands.append(
                        {"device": "lamp", "action": "on",
                         "reason": "dli_deficit"}
                    )
                    res.reasons.append(
                        f"DLI so far {dli_now['dli_mol']:.1f} is below the "
                        f"pace {expected:.1f} of target {target_dli}: "
                        "lamp requested"
                    )
        elif lamp_state is None:
            res.reasons.append("Lamp state unknown: no lamp command")

    res.details.update(
        factors=factors,
        targets=target,
        commands=commands,
        requires_safety_check=True,
    )

    bad = [
        name
        for name, value in factors.items()
        if value in ("low", "high", "needs_adjustment")
    ]

    if bad:
        res.status = ADJUST
        res.details["adjust"] = bad
    elif res.missing or "incomplete_day" in factors.values():
        res.status = INSUFFICIENT

    res.details["readiness"] = "ready" if res.status == OK else "conditional"

    return res
