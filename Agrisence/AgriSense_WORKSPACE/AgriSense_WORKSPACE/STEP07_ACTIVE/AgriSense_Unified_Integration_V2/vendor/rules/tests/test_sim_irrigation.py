"""Tests for simulation 7 (pot irrigation). Run: python3 tests/test_sim_irrigation.py"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from common import *                                    # noqa: E402
import sim_irrigation as si                              # noqa: E402
from sim_common import clock                             # noqa: E402

LIB = si.scenario_library()
CODES = lambda r: [c for _, c in r["alerts"]]


class Config(unittest.TestCase):
    def test_defaults_valid(self):
        si.validate_config(si.PotParams(), si.default_thresholds(),
                           si.default_dose())

    def test_target_must_be_inside_medium_limits(self):
        p = si.PotParams(theta_fc=50)                    # stop 55 > fc 50
        with self.assertRaises(ValueError):
            si.validate_config(p, si.default_thresholds(), si.default_dose())
        with self.assertRaises(ValueError):
            si.PotParams(theta_pwp=40, theta_crit=30).validate()
        with self.assertRaises(ValueError):
            si.PotParams(leak_fraction=2).validate()
        with self.assertRaises(ValueError):
            si.PotParams(tank_ml=-1).validate()


class Physics(unittest.TestCase):
    def test_mass_balance_closes_in_every_scenario(self):
        for name, sc in LIB.items():
            r = si.run_scenario(sc)
            self.assertLess(abs(r["balance_error_ml"]), 1e-6, name)

    def test_moisture_never_exceeds_saturation_or_goes_below_wilting(self):
        for name, sc in LIB.items():
            r = si.run_scenario(sc)
            self.assertLessEqual(r["max_theta"], sc.params.theta_sat + 1e-6, name)
            self.assertGreaterEqual(r["min_theta"], sc.params.theta_pwp - 1e-6, name)

    def test_tank_decreases_by_pumped_water_and_never_negative(self):
        for name, sc in LIB.items():
            r = si.run_scenario(sc)
            self.assertAlmostEqual(
                r["tank_end_ml"], sc.params.tank_ml - r["water_pumped_ml"], 6)
            self.assertGreaterEqual(r["tank_end_ml"], -1e-9)

    def test_pumped_and_delivered_are_separate(self):
        r = si.run_scenario(LIB["hose_leak"])
        self.assertGreater(r["water_pumped_ml"], r["water_to_soil_ml"])
        self.assertAlmostEqual(r["water_to_soil_ml"],
                               0.15 * r["water_pumped_ml"], 6)

    def test_all_data_marked_simulation(self):
        self.assertEqual(si.run_scenario(LIB["nominal_day"])["sources"],
                         ["simulation"])


class RequiredTests(unittest.TestCase):
    def test_dry_soil_full_tank_limited_doses_until_stop(self):
        sc = LIB["dry_start"]
        r = si.run_scenario(sc)
        self.assertGreaterEqual(r["n_doses"], 2)
        self.assertLessEqual(r["water_pumped_ml"], sc.dose["max_cycle_ml"])
        self.assertLessEqual(r["max_theta"], sc.th["stop"])
        self.assertGreaterEqual(r["theta_end"], sc.th["start"])
        self.assertEqual(r["alerts"], [])
        self.assertEqual(len(r["recovery_s"]), 1)
        self.assertIsNotNone(r["recovery_s"][0])

    def test_pump_never_runs_during_wait_and_stops_between_doses(self):
        sc = LIB["dry_start"]
        r = si.run_scenario(sc, record_log=True)
        runs = [e["t"] for e in r["log"] if e["run_s"] > 0]
        for a, b in zip(runs, runs[1:]):
            self.assertGreaterEqual(b - a, sc.dose["wait_s"])
        for e in r["log"]:
            self.assertLessEqual(e["run_s"], sc.dose["max_run_s"])

    def test_low_tank_blocks_pumping_and_alerts(self):
        r = si.run_scenario(LIB["low_tank"])
        self.assertEqual(r["water_pumped_ml"], 0)
        self.assertIn("blocked_tank", CODES(r))

    def test_tank_runs_low_during_dose_pump_is_cut(self):
        r = si.run_scenario(LIB["tank_runs_out"])
        self.assertIn("tank_low_during_run", CODES(r))
        self.assertLess(r["water_pumped_ml"], 100)
        self.assertIn("blocked_tank", CODES(r))

    def test_float_stuck_ok_on_empty_tank_stops_after_one_dose(self):
        r = si.run_scenario(LIB["empty_float_stuck_ok"])
        self.assertEqual(r["n_doses"], 1)
        self.assertTrue(r["latched"])
        self.assertIn("no_response", CODES(r))

    def test_float_vs_weight_mismatch_blocks_before_any_pumping(self):
        r = si.run_scenario(LIB["float_weight_mismatch"])
        self.assertEqual(r["n_doses"], 0)
        self.assertIn("float_weight_mismatch", CODES(r))

    def test_tank_status_logic(self):
        self.assertEqual(si.tank_status("ok", None, 2000), ("ok", False))
        self.assertEqual(si.tank_status("low", None, 2000), ("low", False))
        self.assertEqual(si.tank_status("ok", 100, 2000), ("unknown", True))
        self.assertEqual(si.tank_status("low", 9000, 2000), ("unknown", True))
        self.assertEqual(si.tank_status("???", 9000, 2000), ("unknown", False))
        self.assertEqual(si.tank_status("ok", 1900, 2000), ("ok", False))

    def test_stuck_sensor_one_dose_then_safe_stop(self):
        r = si.run_scenario(LIB["stuck_sensor"])
        self.assertEqual(r["n_doses"], 1)
        self.assertTrue(r["latched"])
        self.assertLessEqual(r["water_pumped_ml"], 100 + 1e-6)

    def test_stale_and_disconnected_sensor_safe_stop_then_recover(self):
        for name in ("sensor_stale", "sensor_disconnected"):
            r = si.run_scenario(LIB[name])
            self.assertIn("insufficient", CODES(r), name)
            self.assertFalse(r["latched"], name)
            self.assertGreater(r["n_doses"], 0, name)

    def test_no_pumping_while_sensor_is_bad(self):
        sc = LIB["sensor_disconnected"]
        r = si.run_scenario(sc, record_log=True)
        for e in r["log"]:
            if 9 * 3600 + 60 <= e["t"] < 10 * 3600:
                self.assertEqual(e["run_s"], 0, e["t"])

    def test_spike_is_rejected_not_obeyed(self):
        r = si.run_scenario(LIB["sensor_spike"])
        self.assertIn("insufficient", CODES(r))
        self.assertFalse(r["latched"])

    def test_leak_never_waters_without_limit(self):
        r = si.run_scenario(LIB["hose_leak"])
        self.assertEqual(r["n_doses"], 1)
        self.assertTrue(r["latched"])
        self.assertIn("no_response", CODES(r))

    def test_pump_flow_mismatch_stays_bounded(self):
        for name in ("clogged_hose", "pump_stronger"):
            for seed in range(6):
                sc = LIB[name]
                r = si.run_scenario(sc, seed=seed)
                self.assertLessEqual(r["water_pumped_ml"],
                                     sc.dose["max_cycle_ml"] * 1.5 + 1, name)
                self.assertLessEqual(r["water_pumped_ml"],
                                     sc.dose["max_daily_ml"] * 1.5 + 1, name)

    def test_daily_limit_enforced_and_alerted(self):
        sc = LIB["daily_limit"]
        r = si.run_scenario(sc)
        self.assertLessEqual(r["water_pumped_ml"], sc.dose["max_daily_ml"] + 1e-6)
        self.assertIn("limit_reached", CODES(r))
        self.assertTrue(r["latched"])

    def test_media_with_own_thresholds_stay_in_range(self):
        for name in ("fast_medium", "dense_medium"):
            sc = LIB[name]
            r = si.run_scenario(sc)
            self.assertLessEqual(r["max_theta"], sc.th["stop"] + 2, name)
            self.assertEqual(r["alerts"], [], name)

    def test_wait_time_too_short_for_slow_medium_is_visible(self):
        """Settings sensitivity: with a slow-spreading medium a short wait
        makes the reading lag the water; across seeds some runs raise a
        false 'no_response' that the matched wait time does not."""
        bad = sum(si.run_scenario(LIB["dense_medium_short_wait"], seed=s)["latched"]
                  for s in range(6))
        good = sum(si.run_scenario(LIB["dense_medium"], seed=s)["latched"]
                   for s in range(6))
        self.assertGreater(bad, good)


class StateContract(unittest.TestCase):
    def test_nominal_day_has_no_false_alarms(self):
        """Regression: without clearing last_dose at the end of a cycle,
        Rule 4 raises 'no_response' hours later."""
        r = si.run_scenario(LIB["nominal_day"])
        self.assertEqual(r["alerts"], [])
        self.assertGreaterEqual(r["n_doses"], 3)
        self.assertGreaterEqual(r["min_theta"], 33)

    def test_rule4_false_alarm_if_state_not_cleared(self):
        from rule4_irrigation import pot_decision
        th, dose = si.default_thresholds(), si.default_dose()
        n = clock(12 * 3600)
        state = {"irrigating": False, "last_dose_ml": 100, "prev_moisture": 38.0,
                 "last_dose_time": clock(6 * 3600), "daily_used_ml": 100,
                 "cycle_used_ml": 100}
        mo = Reading(34.0, "%VWC", th["method"], n)
        res = pot_decision(mo, th, "ok", dose, state, now=n)
        self.assertEqual(res.details["decision"], "no_response")

    def test_controller_clears_state_when_cycle_ends(self):
        c = si.IrrigationController(si.default_thresholds(), si.default_dose())
        c.state.update(irrigating=True, last_dose_ml=100,
                       prev_moisture=40.0, last_dose_time=clock(0),
                       cycle_used_ml=100.0)
        c._end_cycle()
        self.assertFalse(c.state["irrigating"])
        self.assertEqual(c.state["last_dose_ml"], 0)
        self.assertNotIn("last_dose_time", c.state)

    def test_latch_blocks_until_manual_reset(self):
        c = si.IrrigationController(si.default_thresholds(), si.default_dose())
        c.latched = True
        n = clock(100)
        mo = Reading(20.0, "%VWC", "capacitive_calibrated", n)
        self.assertEqual(c.tick(100, mo, "ok"), 0.0)
        c.reset()
        self.assertGreater(c.tick(100, mo, "ok"), 0.0)

    def test_daily_counters_reset_at_midnight(self):
        c = si.IrrigationController(si.default_thresholds(), si.default_dose())
        c.state["daily_used_ml"] = 999.0
        c.daily_run_s = 100.0
        n = clock(86400 + 10)
        mo = Reading(50.0, "%VWC", "capacitive_calibrated", n)
        c.tick(86400 + 10, mo, "ok")
        self.assertEqual(c.state["daily_used_ml"], 0.0)

    def test_determinism(self):
        a = si.run_scenario(LIB["nominal_day"], seed=4)
        b = si.run_scenario(LIB["nominal_day"], seed=4)
        self.assertEqual(a["water_pumped_ml"], b["water_pumped_ml"])
        self.assertEqual(a["decisions"], b["decisions"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
