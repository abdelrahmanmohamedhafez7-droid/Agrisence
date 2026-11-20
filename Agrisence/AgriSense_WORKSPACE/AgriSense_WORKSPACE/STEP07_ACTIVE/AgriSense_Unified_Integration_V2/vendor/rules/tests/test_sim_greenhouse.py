"""Tests for simulation 6 (greenhouse). Run: python3 tests/test_sim_greenhouse.py"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from common import *                                    # noqa: E402
import sim_greenhouse as sg                              # noqa: E402
from sim_common import SensorModel, clock                # noqa: E402

LIB = sg.scenario_library()


def run(name, controller="rules", **kw):
    return sg.run_scenario(LIB[name], controller, **kw)


class Physics(unittest.TestCase):
    def test_psychrometrics_round_trip(self):
        for t in (5, 20, 35):
            for rh in (10, 60, 95):
                self.assertAlmostEqual(
                    sg.rho_v_to_rh(sg.rh_to_rho_v(rh, t), t), rh, places=6)

    def test_sun_heats_closed_greenhouse_vent_cools(self):
        w = (25.0, 50.0, 800.0)
        closed = sg.GreenhouseModel(sg.GHParams(), 25, 50)
        vented = sg.GreenhouseModel(sg.GHParams(), 25, 50)
        for _ in range(360):                              # 1 hour
            closed.step(10, w, False, 0.0)
            vented.step(10, w, False, 1.0)
        self.assertGreater(closed.t, 25 + 5)
        self.assertLess(vented.t, closed.t - 3)
        self.assertGreater(vented.t, 25)                  # never below outside

    def test_rh_stays_physical(self):
        m = sg.GreenhouseModel(sg.GHParams(), 25, 95)
        for _ in range(2000):
            m.step(10, (20.0, 90.0, 900.0), False, 0.0)
            self.assertTrue(0 <= m.rh <= 100.0 + 1e-9)

    def test_bad_inputs_rejected(self):
        with self.assertRaises(ValueError):
            sg.GHParams(volume_m3=0).validate()
        with self.assertRaises(ValueError):
            sg.GHParams(f_et=1.5).validate()
        with self.assertRaises(ValueError):
            sg.GreenhouseModel(sg.GHParams(), 25, 50).step(
                60, (20, 50, 0), False, 0)
        with self.assertRaises(ValueError):
            sg.run_scenario(LIB["hot_humid_day"], controller="x")


class Sensors(unittest.TestCase):
    def test_noise_is_deterministic_and_tagged_simulation(self):
        a = SensorModel(TEMP_UNIT, noise_sd=0.5, seed=3)
        b = SensorModel(TEMP_UNIT, noise_sd=0.5, seed=3)
        ra, rb = a.read(0, 20.0), b.read(0, 20.0)
        self.assertEqual(ra.value, rb.value)
        self.assertEqual(ra.source, "simulation")

    def test_dropout_goes_stale_and_disconnect_is_none(self):
        s = SensorModel(TEMP_UNIT, period_s=60, seed=1)
        s.dropouts.append((120, 600))
        s.read(0, 20.0)
        for t in range(10, 600, 10):
            r = s.read(t, 20.0)
        self.assertLessEqual(r.timestamp, clock(60))      # no sample after 120 s
        d = SensorModel(TEMP_UNIT, period_s=10, seed=1)
        d.disconnected.append((0, 100))
        self.assertIsNone(d.read(0, 20.0).value)


class Scenarios(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = {n: sg.run_scenario(s, "rules") for n, s in LIB.items()}
        cls.base = {n: sg.run_scenario(s, "thermostat", record_log=False)
                    for n, s in LIB.items()}

    def test_results_are_deterministic(self):
        again = sg.run_scenario(LIB["weather_change"], "rules")
        self.assertEqual(again["pct_in_both"],
                         self.rules["weather_change"]["pct_in_both"])

    def test_all_data_is_marked_simulation(self):
        for r in self.rules.values():
            self.assertEqual(r["sources"], ["simulation"])

    def test_hot_day_shows_limits_not_success(self):
        """Ventilation cannot cool below outside air: the target is missed
        and the result says so instead of claiming success."""
        r = self.rules["hot_humid_day"]
        self.assertGreater(r["temp_above_degmin"], 1000)
        self.assertLess(r["pct_in_temp_range"], 20)

    def test_no_vent_command_for_temperature_when_outside_is_warmer(self):
        # direct check on the rule with outside warmer than inside
        from rule3_greenhouse import assess_greenhouse
        n = clock(12 * 3600)
        R = lambda v, u: Reading(v, u, None, n)
        res = assess_greenhouse(
            "tomato", "fruiting", n, R(33, TEMP_UNIT), R(60, RH_UNIT),
            outside_t=R(35, TEMP_UNIT), outside_rh=R(40, RH_UNIT),
            devices={"vent": {"readable": True, "healthy": True}}, now=n)
        self.assertEqual(res.details["commands"], [])

    def test_weather_change_rules_not_worse_than_thermostat(self):
        r, b = self.rules["weather_change"], self.base["weather_change"]
        self.assertGreaterEqual(r["pct_in_both"], b["pct_in_both"] - 1)

    def test_sensor_dropout_no_new_commands_then_safe_default_and_alert(self):
        r = self.rules["sensor_dropout"]
        codes = [c for _, c in r["alerts"]]
        self.assertIn("no_valid_data_safe_default", codes)
        stale = [e for e in r["log"]
                 if 11 * 3600 + 11 * 60 <= e["t"] <= 11 * 3600 + 38 * 60]
        self.assertTrue(stale)
        self.assertTrue(all(e["factors"].get("temp") == "insufficient"
                            for e in stale))
        self.assertTrue(all(e["rule_commands"] == [] for e in stale))

    def test_fan_stopped_detected_and_alert_raised(self):
        r = self.rules["fan_stopped"]
        codes = [c for _, c in r["alerts"]]
        self.assertIn("fan_no_response", codes)
        t_alert = [t for t, c in r["alerts"] if c == "fan_no_response"][0]
        self.assertGreaterEqual(t_alert, 10 * 3600)
        self.assertLess(t_alert, 10 * 3600 + 15 * 60)
        # the greenhouse really overheated: unreachable target is reported
        self.assertGreater(r["temp_above_degmin"], 1000)

    def test_vent_stuck_detected_then_fan_takes_over(self):
        r = self.rules["vent_stuck"]
        self.assertIn("vent_no_response", [c for _, c in r["alerts"]])
        t_alert = [t for t, c in r["alerts"] if c == "vent_no_response"][0]
        later = [e for e in r["log"] if e["t"] > t_alert + 300]
        self.assertTrue(any(e["applied"].get("fan") for e in later))
        self.assertGreater(r["pct_in_temp_range"],
                           self.base["vent_stuck"]["pct_in_temp_range"])

    def test_no_chattering_after_device_failure(self):
        # a failed device is latched unhealthy: switches stay small
        self.assertLess(self.rules["vent_stuck"]["fan_switches"], 20)
        self.assertLess(self.rules["fan_stopped"]["fan_switches"], 20)

    def test_low_light_day_dli_judged_and_matches_true_integral(self):
        r = self.rules["low_light_day"]
        dli = r["rule_dli"]
        self.assertTrue(dli["complete"])
        self.assertAlmostEqual(dli["dli_mol"], r["true_dli_mol"],
                               delta=0.05 * r["true_dli_mol"])
        self.assertLess(dli["dli_mol"], 10)               # tomato minimum
        self.assertEqual(r["rule_factors_end"]["light"], "low")

    def test_lamp_commands_only_when_a_lamp_exists(self):
        for name, r in self.rules.items():
            has = LIB[name].has_lamp
            seen = any(c["device"] == "lamp" for e in r["log"]
                       for c in e["rule_commands"])
            if not has:
                self.assertFalse(seen, name)

    def test_lamp_raises_dli_within_hour_and_heat_limits(self):
        base, lamp = self.rules["low_light_day"], self.rules["low_light_day_lamp"]
        self.assertGreater(lamp["true_dli_mol"], base["true_dli_mol"] + 1.0)
        self.assertGreater(lamp["lamp_hours"], 0.5)
        self.assertLessEqual(lamp["lamp_hours"], 6.1)       # max_hours_per_day
        self.assertLessEqual(lamp["lamp_switches"], 6)      # no chattering

    def test_lamp_never_runs_outside_its_window(self):
        r = self.rules["low_light_day_lamp"]
        for e in r["log"]:
            for c in e["rule_commands"]:
                if c["device"] == "lamp" and c["action"] == "on":
                    hour = (e["t"] % 86400) / 3600
                    self.assertTrue(5 <= hour < 21, hour)

    def test_rule_off_commands_are_emitted_and_honoured(self):
        r = self.rules["weather_change"]
        offs = [c for e in r["log"] for c in e["rule_commands"]
                if c["action"] in ("off", "close")]
        self.assertTrue(offs)                                # Rule 3 now emits OFF
        self.assertGreaterEqual(r["fan_switches"] + r["vent_moves"], 2)

    def test_energy_and_switch_counts_reported(self):
        r = self.rules["weather_change"]
        self.assertGreaterEqual(r["fan_kwh"], 0)
        self.assertGreaterEqual(r["vent_moves"], 0)


class ForecastIsAdvisory(unittest.TestCase):
    def test_forecast_never_changes_commands(self):
        sc = LIB["weather_change"]
        a = sg.run_scenario(sc, "rules")
        b = sg.run_scenario(sc, "rules", forecaster=sg.demo_forecaster())
        self.assertEqual([e["applied"] for e in a["log"]],
                         [e["applied"] for e in b["log"]])
        self.assertEqual(a["pct_in_both"], b["pct_in_both"])
        self.assertEqual(a["early_warnings"], 0)
        self.assertGreater(b["early_warnings"], 0)

    def test_broken_forecaster_does_not_break_the_rule(self):
        def boom(rows):
            raise RuntimeError("model crashed")
        sc = LIB["weather_change"]
        a = sg.run_scenario(sc, "rules")
        b = sg.run_scenario(sc, "rules", forecaster=boom)
        self.assertEqual(a["pct_in_both"], b["pct_in_both"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
