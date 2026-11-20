"""Tests for rules 1-5 (program logic only; they do not prove a real crop will grow).
Run: python3 tests/test_rules.py"""
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from common import *                                        # noqa: E402
import rule1_suitability as r1                               # noqa: E402
import rule2_soil_prep as r2                                 # noqa: E402
import rule3_greenhouse as r3                                # noqa: E402
import rule4_irrigation as r4                                # noqa: E402
import rule5_disease as r5                                   # noqa: E402

NOW = datetime(2026, 10, 20, 12, 0, tzinfo=timezone.utc)
FRESH = NOW - timedelta(minutes=1)


def ph(v, method="saturated_paste", ts=FRESH, unit="pH", **kw):
    return Reading(v, unit, method, ts, **kw)


def ec(v, method="saturated_paste", ts=FRESH, unit="mS/cm", **kw):
    return Reading(v, unit, method, ts, **kw)


def temp(v, ts=FRESH):
    return Reading(v, TEMP_UNIT, "sht31", ts)


def rh(v, ts=FRESH):
    return Reading(v, RH_UNIT, "sht31", ts)


class Rule1(unittest.TestCase):
    def a(self, p, e, **kw):
        kw.setdefault("now", NOW)
        return r1.assess_crop("tomato", "open_field", p, e, **kw)

    def test_suitable(self):
        res = self.a(ph(6.2), ec(1.5), medium="mineral_soil")
        self.assertEqual(res.status, OK)

    def test_out_of_range(self):
        res = self.a(ph(5.0), ec(1.5))
        self.assertEqual(res.status, ADJUST)
        self.assertIn("ph", res.details["out_of_range"])

    def test_missing_is_not_zero(self):
        res = self.a(None, ec(1.5))
        self.assertEqual(res.status, INSUFFICIENT)
        self.assertIn("ph", res.missing)

    def test_violation_plus_missing_is_conditional(self):
        res = self.a(ph(5.0), None)
        self.assertEqual(res.status, ADJUST)
        self.assertTrue(res.details["conditional"])

    def test_unknown_method_refused(self):
        res = self.a(ph(6.2, method="mystery"), ec(1.5))
        self.assertEqual(res.status, INSUFFICIENT)

    def test_wrong_ph_unit(self):
        res = self.a(ph(6.2, unit="mV"), ec(1.5))
        self.assertIn("ph", res.missing)

    def test_ec_unit_conversion(self):
        res = self.a(ph(6.2), ec(1500, unit="uS/cm"))
        self.assertEqual(res.status, OK)
        res = self.a(ph(6.2), ec(3500, unit="uS/cm"))
        self.assertIn("ec", res.details["out_of_range"])

    def test_ec_high(self):
        self.assertEqual(self.a(ph(6.2), ec(3.0)).status, ADJUST)

    def test_stale_reading(self):
        old = NOW - timedelta(hours=5)
        res = self.a(ph(6.2, ts=old), ec(1.5))
        self.assertIn("ph", res.missing)

    def test_naive_timestamp_rejected(self):
        res = self.a(ph(6.2, ts=datetime(2026, 10, 20, 11, 59)), ec(1.5))
        self.assertIn("ph", res.missing)

    def test_nan_and_bool_rejected(self):
        self.assertIn("ph", self.a(ph(float("nan")), ec(1.5)).missing)
        self.assertIn("ph", self.a(ph(True), ec(1.5)).missing)

    def test_medium_not_covered(self):
        res = self.a(ph(6.2), ec(1.5), medium="rockwool")
        self.assertEqual(res.status, INSUFFICIENT)
        self.assertIn("medium_profile", res.missing)

    def test_soilless_ec_insufficient(self):
        res = r1.assess_crop("tomato", "greenhouse", ph(6.0), ec(2.0),
                             now=NOW, medium="coco")
        self.assertIn("ec", res.missing)

    def test_stage_medium_weather_recorded(self):
        res = self.a(ph(6.2), ec(1.5), stage="fruiting",
                     medium="mineral_soil", weather={"t": 30})
        self.assertEqual(res.details["stage"], "fruiting")
        self.assertEqual(res.details["weather_context"], {"t": 30})

    def test_unknown_crop(self):
        res = r1.assess_crop("wheat", "open_field", ph(6.2), ec(1.5), now=NOW)
        self.assertEqual(res.status, INSUFFICIENT)

    def test_assess_both_and_handoff(self):
        out = r1.assess_both("greenhouse", ph(6.0), ec(1.5), now=NOW)
        self.assertEqual(set(out), {"cucumber", "tomato"})
        self.assertTrue(out["tomato"].details["handoff"]["rule3"])

    def test_provisional_caveat_and_sources(self):
        res = self.a(ph(6.2, source="recorded"), ec(1.5, source="recorded"))
        self.assertIn("caveat", res.details)
        self.assertEqual(res.data_sources, ["recorded"])


class Rule2(unittest.TestCase):
    def s(self, p, e, **kw):
        return r2.soil_prep("tomato", "open_field", "vegetative",
                            "mineral_soil", p, e, now=NOW, **kw)

    def test_npk_disabled(self):
        self.assertFalse(r2.NPK_BRANCH_ENABLED)
        res = self.s(ph(6.2), ec(1.5),
                     nutrients={"n": Reading(50, "mg/kg", "lab_soil_test", FRESH)})
        self.assertEqual(res.details.get("auto_actions"), "none")
        self.assertNotIn("fertilizer_dose", res.details)

    def test_in_range_gives_positive_reasons(self):
        res = self.s(ph(6.2), ec(1.5))
        self.assertTrue(any("within" in r for r in res.reasons))

    def test_salinity_high(self):
        res = self.s(ph(6.2), ec(3.5))
        self.assertEqual(res.status, ADJUST)

    def test_missing_only_is_insufficient(self):
        res = self.s(None, ec(1.5))
        self.assertEqual(res.status, INSUFFICIENT)

    def test_missing_stage_or_medium(self):
        res = r2.soil_prep("tomato", "open_field", None, None,
                           ph(6.2), ec(1.5), now=NOW)
        self.assertEqual(res.status, INSUFFICIENT)
        self.assertIn("stage", res.missing)

    def test_symptoms_no_dose(self):
        res = self.s(ph(6.2), ec(1.5), symptoms=["yellow_leaves"])
        self.assertNotIn("dose", str(res.details).lower().replace("no dose", ""))

    def test_no_auto_actions(self):
        self.assertEqual(self.s(ph(5.0), ec(1.5)).details.get("auto_actions"),
                         "none")


def day_series(peak=600, hours=24, step=600):
    """PPFD readings over one day, sine-shaped between 06:00 and 18:00."""
    import math
    start = datetime(2026, 10, 19, 0, 0, tzinfo=timezone.utc)
    out = []
    for i in range(0, hours * 3600 + 1, step):
        h = i / 3600
        v = max(0.0, peak * math.sin(math.pi * (h - 6) / 12)) if 6 <= h <= 18 else 0.0
        out.append((start + timedelta(seconds=i), Reading(v, PPFD_UNIT, "par", start + timedelta(seconds=i))))
    return out


def gh(air_t=28.0, air_rh=70.0, outside_t=20.0, outside_rh=40.0, devices=None,
       hour=13, **kw):
    local = datetime(2026, 10, 20, hour, 0, tzinfo=timezone.utc)
    return r3.assess_greenhouse(
        "tomato", "fruiting", local, temp(air_t), rh(air_rh),
        outside_t=temp(outside_t), outside_rh=rh(outside_rh),
        devices=devices, now=NOW, **kw)


FAN_VENT = {"fan": {"readable": True, "healthy": True},
            "vent": {"readable": True, "healthy": True}}


class Rule3(unittest.TestCase):
    def cmds(self, res):
        return res.details["commands"]

    def test_in_range_ready(self):
        res = gh(air_t=28.0, air_rh=70.0, devices=FAN_VENT)
        self.assertEqual(self.cmds(res), [])

    def test_hot_outside_cooler_opens_vent(self):
        res = gh(air_t=34.0, outside_t=22.0, devices=FAN_VENT)
        self.assertEqual(res.status, ADJUST)
        self.assertTrue(any(c["device"] in ("vent", "fan") for c in self.cmds(res)))

    def test_outside_hotter_no_command(self):
        res = gh(air_t=34.0, outside_t=38.0, devices=FAN_VENT)
        self.assertEqual(self.cmds(res), [])

    def test_device_down_alerts(self):
        dev = {"fan": {"readable": True, "healthy": False},
               "vent": {"readable": False, "healthy": True}}
        res = gh(air_t=34.0, devices=dev)
        self.assertEqual(self.cmds(res)[0]["device"], "alert")

    def test_commands_need_safety_check(self):
        self.assertTrue(gh(air_t=34.0, devices=FAN_VENT).details["requires_safety_check"])

    def test_night_target_used(self):
        day = gh(air_t=18.0, hour=13, devices=FAN_VENT)
        night = gh(air_t=18.0, hour=2, devices=FAN_VENT)
        self.assertEqual(day.details["factors"]["temp"], "low")
        self.assertNotEqual(night.details["factors"]["temp"], "low")

    def test_rh_high_needs_outside_rh(self):
        res = r3.assess_greenhouse(
            "tomato", "fruiting", datetime(2026, 10, 20, 13, tzinfo=timezone.utc),
            temp(28), rh(95), outside_t=temp(22), devices=FAN_VENT, now=NOW)
        self.assertFalse(any(c.get("reason") == "rh_high" for c in self.cmds(res)))

    def test_rh_high_outside_drier_opens_vent(self):
        res = gh(air_t=28.0, air_rh=95.0, outside_t=28.0, outside_rh=40.0,
                 devices=FAN_VENT)
        self.assertTrue(any(c.get("reason") == "rh_high" for c in self.cmds(res)))

    def test_rh_high_but_outside_too_cold_no_command(self):
        # outside colder than the target and inside near the lower limit:
        # venting would over-cool, so no humidity command
        res = gh(air_t=28.0, air_rh=95.0, outside_t=26.0, outside_rh=40.0,
                 devices=FAN_VENT)
        self.assertFalse(any(c.get("reason") == "rh_high" for c in self.cmds(res)))

    def test_rh_high_outside_wetter_no_command(self):
        res = gh(air_t=28.0, air_rh=95.0, outside_t=28.0, outside_rh=97.0,
                 devices=FAN_VENT)
        self.assertFalse(any(c.get("reason") == "rh_high" for c in self.cmds(res)))

    def test_stale_air_reading(self):
        old = NOW - timedelta(hours=3)
        res = r3.assess_greenhouse(
            "tomato", "fruiting", datetime(2026, 10, 20, 13, tzinfo=timezone.utc),
            temp(30, ts=old), rh(70, ts=old), now=NOW)
        self.assertEqual(res.status, INSUFFICIENT)

    def test_unknown_stage(self):
        res = r3.assess_greenhouse("tomato", "seed", NOW, temp(25), rh(70), now=NOW)
        self.assertEqual(res.status, INSUFFICIENT)

    def test_dli_math_and_units(self):
        start = datetime(2026, 10, 19, tzinfo=timezone.utc)
        s = [(start + timedelta(seconds=i * 600),
              Reading(100.0, PPFD_UNIT, "par", start)) for i in range(0, 145)]
        d = r3.compute_dli(s)
        self.assertAlmostEqual(d["dli_mol"], 100 * 86400 / 1e6, places=1)

    def test_dli_rejects_wrong_unit(self):
        start = datetime(2026, 10, 19, tzinfo=timezone.utc)
        s = [(start + timedelta(seconds=i * 600),
              Reading(500.0, "lux", "par", start)) for i in range(0, 145)]
        with self.assertRaises(Exception):
            r3.compute_dli(s)

    def test_dli_needs_two_readings(self):
        with self.assertRaises(ValueError):
            r3.compute_dli([])

    def test_incomplete_day_not_ready(self):
        res = gh(ppfd_series=day_series(hours=6), devices=FAN_VENT)
        self.assertEqual(res.details["dli"]["complete"], False)
        self.assertNotEqual(res.details["readiness"], "ready")

    def test_daylight_log_can_be_complete(self):
        start = datetime(2026, 10, 19, 6, tzinfo=timezone.utc)
        s = [(start + timedelta(seconds=i * 600),
              Reading(400.0, PPFD_UNIT, "par", start)) for i in range(0, 73)]
        d = r3.compute_dli(s, expected_s=12 * 3600)
        self.assertTrue(d["complete"])

    def test_forecast_is_advisory_only(self):
        base = gh(air_t=28.0, devices=FAN_VENT)
        with_f = gh(air_t=28.0, devices=FAN_VENT,
                    forecast={"temp_15m": 36.0, "rh_15m": 60.0})
        self.assertEqual(self.cmds(base), self.cmds(with_f))

    def test_forecaster_error_is_skipped(self):
        def boom(w):
            raise RuntimeError("x")
        res = gh(air_t=28.0, devices=FAN_VENT, forecaster=boom,
                 forecast_window=[(28, 70, 20, 40, 300)] * 6)
        self.assertIsNotNone(res)

    def test_no_lamp_or_co2_command(self):
        res = gh(air_t=34.0, devices=FAN_VENT, co2=Reading(200, PPM_UNIT, "mh_z19b", FRESH))
        self.assertFalse(any(c["device"] in ("lamp", "light", "co2")
                             for c in self.cmds(res)))


def dev(state=None, readable=True, healthy=True):
    d = {"readable": readable, "healthy": healthy}
    if state is not None:
        d["state"] = state
    return d


def lamp_gh(hour, dli_flat_ppfd, lamp_state="off", hours_today=0.0,
            air_t=24.0, last_ppfd=None, **kw):
    """Rule 3 call with a partial-day PPFD series and a lamp device."""
    start = datetime(2026, 10, 20, 0, 0, tzinfo=timezone.utc)
    n_end = hour * 3600
    ser = []
    for i in range(0, n_end + 1, 600):
        v = dli_flat_ppfd if last_ppfd is None or i < n_end else last_ppfd
        ser.append((start + timedelta(seconds=i),
                    Reading(v, PPFD_UNIT, "par", start + timedelta(seconds=i))))
    now = start + timedelta(seconds=n_end)
    local = now
    devices = {"fan": dev("off"), "vent": dev("closed"), "lamp": dev(lamp_state)}
    return r3.assess_greenhouse(
        "tomato", "fruiting", local,
        Reading(air_t, TEMP_UNIT, "sht31", now), Reading(70, RH_UNIT, "sht31", now),
        ppfd_series=ser, outside_t=Reading(15, TEMP_UNIT, "x", now),
        outside_rh=Reading(50, RH_UNIT, "x", now), devices=devices, now=now,
        lamp_hours_today=hours_today, **kw)


class Rule3Off(unittest.TestCase):
    def cmds(self, res):
        return res.details["commands"]

    def has(self, res, device, action, reason=None):
        return any(c["device"] == device and c["action"] == action
                   and (reason is None or c["reason"] == reason)
                   for c in self.cmds(res))

    def test_fan_off_when_target_reached(self):
        d = {"fan": dev("on"), "vent": dev("closed")}
        res = gh(air_t=27.5, air_rh=70.0, devices=d)       # 29.4 - 0.5 margin
        self.assertTrue(self.has(res, "fan", "off", "target_reached"))

    def test_hysteresis_keeps_fan_on_near_the_limit(self):
        d = {"fan": dev("on"), "vent": dev("closed")}
        res = gh(air_t=29.2, air_rh=70.0, devices=d, outside_t=20.0)
        self.assertFalse(self.has(res, "fan", "off"))

    def test_vent_closes_when_cold_inside(self):
        d = {"fan": dev("off"), "vent": dev("open")}
        res = gh(air_t=20.0, devices=d)
        self.assertTrue(self.has(res, "vent", "close", "cold_inside"))

    def test_vent_closes_when_not_helping(self):
        d = {"fan": dev("off"), "vent": dev("open")}
        res = gh(air_t=34.0, outside_t=38.0, devices=d)    # outside hotter
        self.assertTrue(self.has(res, "vent", "close", "ventilation_not_helping"))

    def test_no_off_when_still_requested(self):
        d = {"fan": dev("on"), "vent": dev("open")}
        res = gh(air_t=34.0, outside_t=22.0, devices=d)    # vent still wanted
        self.assertFalse(self.has(res, "vent", "close"))

    def test_unknown_state_never_gets_off(self):
        d = {"fan": dev(None), "vent": dev("open", readable=False)}
        res = gh(air_t=20.0, devices=d)
        self.assertFalse(any(c["action"] in ("off", "close") for c in self.cmds(res)))

    def test_state_held_when_air_data_invalid(self):
        old = NOW - timedelta(hours=3)
        res = r3.assess_greenhouse(
            "tomato", "fruiting", datetime(2026, 10, 20, 13, tzinfo=timezone.utc),
            temp(20, ts=old), rh(70, ts=old),
            devices={"fan": dev("on"), "vent": dev("open")}, now=NOW)
        self.assertFalse(any(c["action"] in ("off", "close") for c in self.cmds(res)))

    def test_bool_state_accepted(self):
        d = {"fan": dev(True), "vent": dev(False)}
        res = gh(air_t=27.0, devices=d)
        self.assertTrue(self.has(res, "fan", "off"))


class Rule3Lamp(unittest.TestCase):
    def has(self, res, action, reason=None):
        return any(c["device"] == "lamp" and c["action"] == action
                   and (reason is None or c["reason"] == reason)
                   for c in res.details["commands"])

    def test_no_lamp_command_without_lamp_device(self):
        res = gh(devices=FAN_VENT, ppfd_series=day_series(peak=50))
        self.assertFalse(any(c["device"] == "lamp" for c in res.details["commands"]))

    def test_lamp_on_when_dli_behind_pace(self):
        res = lamp_gh(hour=12, dli_flat_ppfd=20, last_ppfd=20)
        self.assertTrue(self.has(res, "on", "dli_deficit"))
        self.assertTrue(res.details["requires_safety_check"])

    def test_lamp_not_on_when_dli_on_pace(self):
        res = lamp_gh(hour=12, dli_flat_ppfd=400, last_ppfd=20)
        self.assertFalse(self.has(res, "on"))

    def test_lamp_not_on_when_sun_is_bright(self):
        res = lamp_gh(hour=12, dli_flat_ppfd=20, last_ppfd=500)
        self.assertFalse(self.has(res, "on"))

    def test_lamp_not_on_outside_window(self):
        res = lamp_gh(hour=23, dli_flat_ppfd=0, last_ppfd=0)
        self.assertFalse(self.has(res, "on"))

    def test_lamp_not_on_when_hours_unknown(self):
        res = lamp_gh(hour=12, dli_flat_ppfd=20, last_ppfd=20, hours_today=None)
        self.assertFalse(self.has(res, "on"))
        self.assertTrue(any("unknown" in r for r in res.reasons))

    def test_lamp_not_on_after_max_hours(self):
        res = lamp_gh(hour=12, dli_flat_ppfd=20, last_ppfd=20, hours_today=6.0)
        self.assertFalse(self.has(res, "on"))

    def test_lamp_not_on_when_too_hot(self):
        res = lamp_gh(hour=12, dli_flat_ppfd=20, last_ppfd=20, air_t=33.0)
        self.assertFalse(self.has(res, "on"))

    def test_lamp_off_when_dli_target_reached(self):
        res = lamp_gh(hour=12, dli_flat_ppfd=600, last_ppfd=600, lamp_state="on")
        self.assertTrue(self.has(res, "off", "dli_target_reached"))

    def test_lamp_off_at_window_end(self):
        res = lamp_gh(hour=22, dli_flat_ppfd=5, last_ppfd=5, lamp_state="on")
        self.assertTrue(self.has(res, "off", "window_end"))

    def test_lamp_off_at_max_hours(self):
        res = lamp_gh(hour=12, dli_flat_ppfd=20, last_ppfd=20,
                      lamp_state="on", hours_today=6.0)
        self.assertTrue(self.has(res, "off", "max_hours"))

    def test_lamp_off_when_too_hot(self):
        res = lamp_gh(hour=12, dli_flat_ppfd=20, last_ppfd=20,
                      lamp_state="on", air_t=33.0)
        self.assertTrue(self.has(res, "off", "temp_high"))

    def test_lamp_stays_on_while_below_target(self):
        res = lamp_gh(hour=12, dli_flat_ppfd=20, last_ppfd=20, lamp_state="on")
        self.assertFalse(self.has(res, "off"))

    def test_unhealthy_lamp_not_started(self):
        start = datetime(2026, 10, 20, tzinfo=timezone.utc)
        res = lamp_gh(hour=12, dli_flat_ppfd=20, last_ppfd=20)
        self.assertTrue(self.has(res, "on"))               # healthy baseline
        # same call with an unhealthy lamp
        now = start + timedelta(hours=12)
        ser = [(start + timedelta(seconds=i),
                Reading(20, PPFD_UNIT, "par", start)) for i in range(0, 43201, 600)]
        res2 = r3.assess_greenhouse(
            "tomato", "fruiting", now, Reading(24, TEMP_UNIT, "x", now),
            Reading(70, RH_UNIT, "x", now), ppfd_series=ser, now=now,
            devices={"lamp": dev("off", healthy=False)}, lamp_hours_today=0.0)
        self.assertFalse(any(c["device"] == "lamp" for c in res2.details["commands"]))

    def test_unknown_lamp_state(self):
        res = lamp_gh(hour=12, dli_flat_ppfd=20, last_ppfd=20, lamp_state=None)
        self.assertFalse(any(c["device"] == "lamp" for c in res.details["commands"]))


TH = {"start": 35.0, "stop": 55.0, "target": 45.0,
      "method": "capacitive_calibrated", "verified": False}
DOSE = {"dose_ml": 100.0, "wait_s": 300.0, "max_cycle_ml": 1000.0,
        "max_daily_ml": 3000.0, "max_run_s": 60.0, "flow_ml_per_min": 200.0}


def moist(v, ts=FRESH, method="capacitive_calibrated", unit="%VWC"):
    return Reading(v, unit, method, ts)


class Rule4(unittest.TestCase):
    def d(self, m, tank="ok", state=None, dose=None, th=None):
        return r4.pot_decision(m, th or TH, tank, dose or DOSE,
                               state if state is not None else {}, now=NOW)

    def test_pump_never_on_by_rule(self):
        self.assertFalse(self.d(moist(20)).details["pump_on"])

    def test_dry_small_dose(self):
        res = self.d(moist(25))
        self.assertEqual(res.details["decision"], "irrigate")
        self.assertLessEqual(res.details["run_s"], DOSE["max_run_s"])

    def test_wet_enough_no_irrigation(self):
        self.assertNotEqual(self.d(moist(50)).details["decision"], "irrigate")

    def test_stale_reading(self):
        res = self.d(moist(25, ts=NOW - timedelta(hours=2)))
        self.assertEqual(res.status, INSUFFICIENT)

    def test_wrong_method_refused(self):
        self.assertEqual(self.d(moist(25, method="mystery")).status, INSUFFICIENT)

    def test_missing_reading(self):
        self.assertEqual(self.d(None).status, INSUFFICIENT)

    def test_tank_low_blocks(self):
        res = self.d(moist(25), tank="low")
        self.assertNotEqual(res.details["decision"], "irrigate")

    def test_tank_unknown_blocks(self):
        res = self.d(moist(25), tank="unknown")
        self.assertNotEqual(res.details["decision"], "irrigate")

    def test_daily_limit(self):
        res = self.d(moist(25), state={"daily_used_ml": 3000})
        self.assertNotEqual(res.details["decision"], "irrigate")

    def test_cycle_limit(self):
        res = self.d(moist(25), state={"irrigating": True, "cycle_used_ml": 1000})
        self.assertNotEqual(res.details["decision"], "irrigate")

    def test_waits_before_remeasure(self):
        st = {"irrigating": True, "last_dose_ml": 100, "prev_moisture": 25.0,
              "last_dose_time": NOW - timedelta(seconds=30), "cycle_used_ml": 100}
        self.assertEqual(self.d(moist(25), state=st).details["decision"], "waiting")

    def test_continues_if_still_below_target(self):
        st = {"irrigating": True, "last_dose_ml": 100, "prev_moisture": 25.0,
              "last_dose_time": NOW - timedelta(seconds=900), "cycle_used_ml": 100}
        self.assertEqual(self.d(moist(32), state=st).details["decision"], "irrigate")

    def test_no_response_stops(self):
        st = {"irrigating": True, "last_dose_ml": 100, "prev_moisture": 25.0,
              "last_dose_time": NOW - timedelta(seconds=900), "cycle_used_ml": 100}
        self.assertEqual(self.d(moist(25.0), state=st).details["decision"],
                         "no_response")

    def test_min_response_is_a_setting(self):
        st = {"irrigating": True, "last_dose_ml": 100, "prev_moisture": 25.0,
              "last_dose_time": NOW - timedelta(seconds=900), "cycle_used_ml": 100}
        d = dict(DOSE, min_response_pct=5.0)
        res = self.d(moist(27.0), state=st, dose=d)
        self.assertEqual(res.details["decision"], "no_response")

    def test_bad_target_rejected(self):
        res = self.d(moist(25), th=dict(TH, target=90.0))
        self.assertEqual(res.status, INSUFFICIENT)

    def test_provisional_caveat(self):
        self.assertIn("caveat", self.d(moist(25)).details)

    def test_open_field_is_advice_only(self):
        res = r4.open_field_advice("tomato", "fruiting", 100, 5.0, 1.1, 0.8, 0)
        self.assertTrue(res.details["advisory_only"])
        self.assertFalse(res.details["automatic_irrigation"])

    def test_open_field_missing_inputs_no_number(self):
        res = r4.open_field_advice("tomato", None, None, None, None, None)
        self.assertNotEqual(res.status, OK)
        self.assertNotIn("liters", str(res.details).lower())


class Rule5(unittest.TestCase):
    def g(self, label="powdery_mildew", conf=0.9, crop="cucumber", **kw):
        return r5.disease_guidance(crop, label, conf, now=NOW, **kw)

    def test_known_class(self):
        res = self.g()
        self.assertEqual(res.status, OK)
        self.assertTrue(res.details["specialist_confirmation"])
        self.assertTrue(res.details["actions"])

    def test_bad_image(self):
        self.assertEqual(self.g(image_ok=False).status, INSUFFICIENT)

    def test_low_confidence_inconclusive(self):
        res = self.g(conf=0.3)
        self.assertEqual(res.details["result_type"], "inconclusive")
        self.assertNotIn("actions", res.details)

    def test_nan_confidence_is_inconclusive(self):
        self.assertEqual(self.g(conf=float("nan")).details["result_type"],
                         "inconclusive")

    def test_class_not_in_model_list(self):
        self.assertEqual(self.g(model_classes=["healthy"]).status, INSUFFICIENT)

    def test_label_from_other_crop_has_no_guidance(self):
        res = self.g(label="late_blight", crop="cucumber")
        self.assertEqual(res.details.get("result_type"), "no_approved_guidance")

    def test_healthy_is_not_a_guarantee(self):
        res = self.g(label="healthy")
        self.assertIn("not a guarantee", " ".join(res.details["actions"]))
        self.assertFalse(res.details["specialist_confirmation"])

    def test_env_conflict(self):
        res = self.g(rh=rh(20))
        self.assertIn("conflict", res.details["note"])

    def test_stale_rh_never_conflicts(self):
        res = self.g(rh=rh(20, ts=NOW - timedelta(hours=5)))
        self.assertNotIn("conflict", res.details["note"])

    def test_wrong_unit_rh_never_conflicts(self):
        res = self.g(rh=Reading(20, "ratio", "x", FRESH))
        self.assertNotIn("conflict", res.details["note"])

    def test_unknown_crop(self):
        self.assertEqual(self.g(crop="wheat").status, INSUFFICIENT)

    def test_bad_threshold(self):
        self.assertEqual(self.g(conf_threshold=0).status, INSUFFICIENT)

    def test_provisional_caveat(self):
        self.assertIn("caveat", self.g().details)

    def test_no_pesticides_in_guidance(self):
        text = str(load_json("guidance.json")).lower()
        for w in ("spray", "fungicide", "pesticide recipe", "mg/l", "ml/l"):
            if w == "pesticide recipe":
                continue
            self.assertNotIn(w + " ", text.replace("no pesticide recipes", ""), w)

    def test_every_class_has_actions_and_flags(self):
        for k, v in load_json("guidance.json")["classes"].items():
            self.assertTrue(v["actions"], k)
            self.assertIn("reviewed", v, k)


    def test_stage_and_setting_recorded(self):
        res = self.g(stage="fruiting", setting="greenhouse")
        self.assertEqual(res.details["stage"], "fruiting")
        self.assertEqual(res.details["setting"], "greenhouse")
        self.assertEqual(res.status, OK)

    def test_unknown_setting_is_insufficient(self):
        self.assertEqual(self.g(setting="balcony").status, INSUFFICIENT)

    def test_rule1_flags_reference_outside_plan(self):
        res = r1.assess_crop("tomato", "open_field",
                             Reading(6.2, "pH", "soil_water_1:2", FRESH),
                             Reading(1.0, "mS/cm", "saturated_paste", FRESH),
                             now=NOW)
        self.assertIn("refs_outside_plan", res.details)


if __name__ == "__main__":
    unittest.main()
