"""Tests for integration.py, drivers.py, weather_openmeteo.py.
Run: python3 tests/test_integration.py"""
import os, sys, json, unittest
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from common import *                                      # noqa: E402
from drivers import FakeDriver                            # noqa: E402
from decision_log import DecisionLog                      # noqa: E402
import integration as ig                                  # noqa: E402
import weather_openmeteo as wm                            # noqa: E402
import sim_irrigation as si                               # noqa: E402

NOW = datetime(2026, 10, 25, 10, 0, tzinfo=timezone.utc)


def gh(now, t, rh, ot=18.0, orh=50.0):
    mk = lambda v, u: Reading(v, u, None, now, "ok", "sensor")
    return dict(air_t=mk(t, TEMP_UNIT), air_rh=mk(rh, RH_UNIT),
                outside_t=mk(ot, TEMP_UNIT), outside_rh=mk(orh, RH_UNIT))


class Climate(unittest.TestCase):
    def setUp(self):
        self.drv, self.log = FakeDriver(), DecisionLog()
        self.g = ig.GreenhouseIntegration(self.drv, self.log)

    def test_hot_inside_cool_outside_turns_on_then_off(self):
        a = self.g.step(NOW, "vegetative", **gh(NOW, 33.0, 65.0))
        self.assertTrue(a, "expected a command when hot inside, cool outside")
        self.assertTrue(self.drv.fan_on or self.drv.vent_pos > 0)
        n = NOW
        for _ in range(12):                       # cooled down: must turn OFF
            n += timedelta(minutes=5)
            self.g.step(n, "vegetative", **gh(n, 24.0, 65.0))
        self.assertFalse(self.drv.fan_on)
        self.assertEqual(self.drv.vent_pos, 0.0)

    def test_every_step_logged_with_source(self):
        self.g.step(NOW, "vegetative", **gh(NOW, 33.0, 65.0))
        e = self.log.entries[-1]
        self.assertTrue(e["data_sources"])
        self.assertTrue(e["reasons"])

    def test_link_loss_fail_safe(self):
        self.g.step(NOW, "vegetative", **gh(NOW, 33.0, 65.0))
        self.drv.link = False
        n = NOW + timedelta(minutes=1)
        self.g.step(n, "vegetative", **gh(n, 33.0, 65.0))
        n += timedelta(minutes=3)
        self.g.step(n, "vegetative", **gh(n, 33.0, 65.0))
        self.assertFalse(self.drv.fan_on)
        self.assertEqual(self.drv.vent_pos, 0.0)
        self.assertIn("link_lost_safe_default", [c for _, c in self.g.alerts])

    def test_max_run_watchdog(self):
        g = ig.GreenhouseIntegration(self.drv, self.log, max_run_s=600.0)
        g.step(NOW, "vegetative", **gh(NOW, 36.0, 65.0))
        n = NOW
        for _ in range(5):
            n += timedelta(minutes=5)
            g.step(n, "vegetative", **gh(n, 36.0, 65.0))
        self.assertIn("max_run_exceeded", " ".join(c for _, c in g.alerts))

    def test_naive_time_refused(self):
        with self.assertRaises(ValueError):
            self.g.step(datetime(2026, 10, 25, 10), "vegetative",
                        **gh(NOW, 30, 60))


class Lamp(unittest.TestCase):
    """Lamp wiring (revision 9). Dark overcast morning: the DLI is behind pace."""
    def setUp(self):
        self.drv, self.log = FakeDriver(), DecisionLog()
        self.drv.has_lamp = True
        self.g = ig.GreenhouseIntegration(self.drv, self.log, has_lamp=True,
                                          lamp_max_run_s=2 * 3600.0)
        self.day0 = datetime(2026, 10, 25, 0, 0, tzinfo=timezone.utc)

    def run_steps(self, hours, step_min=10, ppfd=20.0, air_t=24.0, until=None):
        series, n, out = [], self.day0, []
        end = self.day0 + timedelta(hours=hours)
        while n <= end:
            series.append((n, Reading(ppfd, PPFD_UNIT, "par", n)))
            if len(series) >= 2:
                k = gh(n, air_t, 70.0, ot=15.0)
                out.append((n, self.g.step(n, "fruiting", ppfd_series=list(series), **k)))
            n += timedelta(minutes=step_min)
        return out

    def test_lamp_turns_on_when_dli_behind_pace(self):
        self.run_steps(10)
        self.assertTrue(self.drv.lamp_calls and self.drv.lamp_calls[0] is True)

    def test_lamp_stops_after_max_continuous_run(self):
        self.run_steps(10)
        self.assertIn("lamp_max_run_exceeded", [c for _, c in self.g.ex.alerts])

    def test_link_loss_switches_lamp_off(self):
        self.run_steps(8)
        self.assertTrue(self.drv.lamp_on)
        self.drv.link = False
        n = self.day0 + timedelta(hours=8)
        for k in range(3):
            self.g.step(n + timedelta(minutes=2 * k), "fruiting",
                        **gh(n, 24.0, 70.0))
        self.assertFalse(self.drv.lamp_on)

    def test_lamp_stuck_marks_it_unhealthy_and_alerts(self):
        self.drv.stuck.add("lamp")
        self.run_steps(10)
        self.assertIn("lamp_no_response", [c for _, c in self.g.ex.alerts])

    def test_no_lamp_commands_without_lamp(self):
        drv = FakeDriver()
        g = ig.GreenhouseIntegration(drv, DecisionLog())
        n = self.day0 + timedelta(hours=10)
        series = [(n - timedelta(minutes=10 * i), Reading(20.0, PPFD_UNIT, "par", n))
                  for i in range(60, -1, -1)]
        g.step(n, "fruiting", ppfd_series=series, **gh(n, 24.0, 70.0, ot=15.0))
        self.assertEqual(drv.lamp_calls, [])


class Pot(unittest.TestCase):
    def setUp(self):
        self.drv, self.log = FakeDriver(), DecisionLog()
        self.th, self.dose = si.default_thresholds(), si.default_dose()
        self.p = ig.PotIntegration(self.drv, self.th, self.dose, self.log)
        self.now = ig.T0 + timedelta(hours=8)

    def m(self, v):
        return Reading(v, "%VWC", "capacitive_calibrated", self.now, "ok", "sensor")

    def test_dry_soil_starts_limited_dose(self):
        run = self.p.step(self.now, self.m(25.0), "ok")
        self.assertGreater(run, 0)
        self.assertLessEqual(run, self.dose["max_run_s"])
        self.assertEqual(self.drv.pump_calls[-1][1], self.dose["max_run_s"])

    def test_low_tank_blocks_pump(self):
        run = self.p.step(self.now, self.m(25.0), "low")
        self.assertEqual(run, 0)
        self.assertEqual(self.drv.pump_calls, [])

    def test_float_weight_mismatch_blocks_pump(self):
        run = self.p.step(self.now, self.m(25.0), "ok", weight_ml=100.0)
        self.assertEqual(run, 0)

    def test_link_loss_stops_pump(self):
        self.drv.link = False
        self.assertEqual(self.p.step(self.now, self.m(25.0), "ok"), 0)
        self.assertEqual(self.drv.pump_stops, 1)
        self.assertEqual(self.drv.pump_calls, [])

    def test_pump_watchdog(self):
        self.p.step(self.now, self.m(25.0), "ok")
        late = self.now + timedelta(seconds=self.dose["max_run_s"] + 30)
        self.assertTrue(self.p.watchdog(late))
        self.assertEqual(self.drv.pump_stops, 1)
        self.assertEqual(self.p.step(late, self.m(25.0), "ok"), 0)   # latched

    def test_logged(self):
        self.p.step(self.now, self.m(25.0), "ok")
        self.assertTrue(self.log.entries[-1]["data_sources"])


SAMPLE = {"utc_offset_seconds": 0,
          "current_units": {"temperature_2m": "°C", "relative_humidity_2m": "%"},
          "current": {"time": "2026-10-25T10:00", "temperature_2m": 28.4,
                      "relative_humidity_2m": 41}}


class Weather(unittest.TestCase):
    def test_parse_current(self):
        t, rh = wm.parse_current(SAMPLE)
        self.assertEqual((t.value, t.unit, rh.value, rh.unit),
                         (28.4, TEMP_UNIT, 41.0, RH_UNIT))
        self.assertEqual(t.source, "recorded")
        self.assertIsNotNone(t.timestamp.tzinfo)

    def test_missing_not_zero(self):
        p = json.loads(json.dumps(SAMPLE))
        p["current"]["relative_humidity_2m"] = None
        t, rh = wm.parse_current(p)
        self.assertIsNotNone(t)
        self.assertIsNone(rh)

    def test_wrong_unit_refused(self):
        p = json.loads(json.dumps(SAMPLE))
        p["current_units"]["temperature_2m"] = "°F"
        self.assertEqual(wm.parse_current(p), (None, None))

    def test_garbage_gives_none(self):
        self.assertEqual(wm.parse_current({}), (None, None))
        self.assertEqual(wm.parse_current({"current": {"time": "x"}}), (None, None))

    def test_urls(self):
        u = wm.forecast_url(30.0, 31.2)
        self.assertIn("temperature_2m", u)
        self.assertIn("timezone=UTC", u)
        with self.assertRaises(ValueError):
            wm.forecast_url(95, 0)
        with self.assertRaises(ValueError):
            wm.archive_url(30, 31, "2026-10-05", "2026-10-01")

    def test_network_failure_gives_none(self):
        def boom(url):
            raise OSError("no network")
        self.assertEqual(wm.current_outside(30, 31, opener=boom), (None, None))

    def test_hourly_length_mismatch(self):
        with self.assertRaises(ValueError):
            wm.parse_hourly({"hourly": {"time": ["2026-10-25T00:00"],
                                        "temperature_2m": [1, 2],
                                        "relative_humidity_2m": [1]}})


if __name__ == "__main__":
    unittest.main()
