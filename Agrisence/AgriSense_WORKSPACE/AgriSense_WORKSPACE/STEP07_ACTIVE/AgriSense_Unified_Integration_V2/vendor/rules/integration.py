"""Integration layer (plan page 9): readings -> rule -> safety -> device,
with every decision logged (reason + data source).

* `GreenhouseIntegration`: Rule 3 + ClimateExecutor (adds the OFF commands that
  Rule 3 never emits, dwell time, readback health) + software watchdogs:
  maximum continuous run time per device, and fail-safe (fan off, vent
  closed) when the link to the ESP32 is lost.
* `PotIntegration`: Rule 4 + IrrigationController (run-time caps, latch
  after no_response / limit_reached) + link-loss stop. Rule 4 itself never
  switches the pump; only this layer sends `pump_start`, with a hard cap that
  the firmware must also enforce.
* Lamp (revision 9): controlled when `has_lamp=True`. Rule 3 decides (provisional numbers), the executor adds dwell time and readback health, this layer adds a max continuous run time and switches the lamp off when the link is lost. The firmware must ALSO cap the lamp run time.
Time base for irrigation is seconds since sim_common.T0 in UTC, so the daily
water counter resets at 00:00 UTC (02:00 Cairo time).
"""
from datetime import timezone

from common import Reading, Result
from decision_log import DecisionLog
from rule3_greenhouse import assess_greenhouse
from sim_common import T0
from sim_greenhouse import ClimateExecutor
from sim_irrigation import IrrigationController, tank_status, validate_config  # noqa: F401


def _secs(now):
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    return now.timestamp()


class GreenhouseIntegration:
    def __init__(self, driver, log=None, has_fan=True, has_vent=True,
                 max_run_s=4 * 3600.0, link_timeout_s=120.0,
                 has_lamp=False, lamp_max_run_s=8 * 3600.0):
        self.driver, self.log = driver, log or DecisionLog()
        self.has_lamp = has_lamp
        self.ex = ClimateExecutor(has_fan, has_vent, has_lamp=has_lamp)
        self.max_run_s, self.link_timeout_s = max_run_s, link_timeout_s
        self.lamp_max_run_s, self.lamp_on_since = lamp_max_run_s, None
        self.on_since = {"fan": None, "vent": None}
        self.link_down_since = None
        self.alerts = self.ex.alerts

    def _watchdog(self, t_s):
        """Force a device OFF when it has run longer than max_run_s."""
        forced = {}
        for dev in ("fan", "vent"):
            if self.ex.cmd[dev]:
                if self.on_since[dev] is None:
                    self.on_since[dev] = t_s
                elif t_s - self.on_since[dev] > self.max_run_s:
                    self.ex.cmd[dev] = False
                    self.ex.cmd_t[dev] = t_s
                    forced[dev] = False
                    self.ex._alert(t_s, f"{dev}_max_run_exceeded")
            else:
                self.on_since[dev] = None
        return forced

    def _fail_safe(self, t_s):
        changed = {}
        for dev in ("fan", "vent"):
            if self.ex.has[dev] and self.ex.cmd[dev]:
                self.ex.cmd[dev] = False
                self.ex.cmd_t[dev] = t_s
                changed[dev] = False
        self.on_since = {"fan": None, "vent": None}
        if self.has_lamp and self.ex.lamp_cmd:
            self.ex.lamp_cmd, self.ex.lamp_cmd_t = False, t_s
            self.lamp_on_since = None
            changed["lamp"] = False
        return changed

    def _lamp_watchdog(self, t_s):
        """Force the lamp OFF when it has run longer than lamp_max_run_s."""
        if not (self.has_lamp and self.ex.lamp_cmd):
            self.lamp_on_since = None
            return {}
        if self.lamp_on_since is None:
            self.lamp_on_since = t_s
        elif t_s - self.lamp_on_since > self.lamp_max_run_s:
            self.ex.lamp_cmd, self.ex.lamp_cmd_t = False, t_s
            self.lamp_on_since = None
            self.ex._alert(t_s, "lamp_max_run_exceeded")
            return {"lamp": False}
        return {}

    def step(self, now, stage, air_t, air_rh, ppfd_series=None, co2=None,
             outside_t=None, outside_rh=None, crop="tomato"):
        t_s = _secs(now)
        if not self.driver.link_ok():
            if self.link_down_since is None:
                self.link_down_since = t_s
            if t_s - self.link_down_since >= self.link_timeout_s:
                applied = self._fail_safe(t_s)
                self.ex._alert(t_s, "link_lost_safe_default")
                self.log.record(
                    Result(rule="3_integration", status="insufficient_data",
                           reasons=["Link to ESP32 lost: fan off, vent closed "
                                    "(safe default). The ESP32 must do the same locally."],
                           data_sources=["sensor"]),
                    now=now, command=applied or None)
                try:
                    self.driver.set_climate(fan=False, vent=False)
                    if self.has_lamp:
                        self.driver.set_lamp(False)
                except Exception:
                    pass
                return applied
            return {}
        self.link_down_since = None

        self.ex.update_health(t_s, self.driver.readback())
        res = assess_greenhouse(
            crop, stage, now, air_t, air_rh, ppfd_series=ppfd_series, co2=co2,
            outside_t=outside_t, outside_rh=outside_rh,
            devices=self.ex.devices_for_rule(), now=now, ppfd_log="24h",
            lamp_hours_today=(self.ex.lamp_hours_today()
                              if self.has_lamp else None))
        at = air_t.value if air_t else None
        ar = air_rh.value if air_rh else None
        applied = self.ex.decide(t_s, res, at, ar)
        applied.update(self._watchdog(t_s))
        lamp_new = None
        if self.has_lamp:
            lamp_on_now = self.driver.readback().get("lamp", {}).get("on")
            lamp_new = self.ex.decide_lamp(t_s, res, bool(lamp_on_now))
            forced = self._lamp_watchdog(t_s)
            if forced:
                lamp_new = False
            if lamp_new is not None:
                applied["lamp"] = lamp_new
                self.lamp_on_since = t_s if lamp_new else None
        for dev in applied:                   # remember when a device went ON
            if dev == "lamp":
                continue
            if self.ex.cmd[dev]:
                self.on_since[dev] = self.on_since[dev] or t_s
            else:
                self.on_since[dev] = None
        if "fan" in applied or "vent" in applied:
            self.driver.set_climate(fan=applied.get("fan"), vent=applied.get("vent"))
        if "lamp" in applied:
            self.driver.set_lamp(applied["lamp"])
        self.log.record(res, now=now, command=applied or None,
                        context={"stage": stage, "alerts": [c for _, c in self.ex.alerts][-3:]})
        return applied


class PotIntegration:
    def __init__(self, driver, th, dose, log=None, hard_cap_factor=1.0):
        self.driver, self.log = driver, log or DecisionLog()
        self.ctrl = IrrigationController(th, dose)
        self.hard_cap_s = dose["max_run_s"] * hard_cap_factor
        self.pump_running_since = None

    def _t(self, now):
        return (now - T0).total_seconds()

    def step(self, now, moisture, float_state, weight_ml=None, tank_low_ml=2000.0):
        """moisture: Reading. Returns the pump run time sent (s) or 0."""
        t_s = self._t(now)
        if not self.driver.link_ok():
            self.driver.pump_stop()
            self.pump_running_since = None
            self.ctrl._alert(t_s, "link_lost_pump_stopped")
            self.log.record(
                Result(rule="4_integration", status="insufficient_data",
                       reasons=["Link to ESP32 lost: pump stopped, no new dose."],
                       data_sources=["sensor"]), now=now, command="pump_stop")
            return 0.0
        tank, mismatch = tank_status(float_state, weight_ml, tank_low_ml)
        run_s = self.ctrl.tick(t_s, moisture, tank)
        last = self.ctrl.decisions[-1][1] if self.ctrl.decisions else "?"
        if run_s > 0:
            run_s = min(run_s, self.hard_cap_s)
            self.driver.pump_start(run_s, self.hard_cap_s)
            self.pump_running_since = t_s
        src = [moisture.source] if moisture is not None else ["sensor"]
        self.log.record(
            Result(rule="4_integration", status="insufficient_data" if last in (
                "insufficient", "blocked_tank") else "suitable_per_available",
                reasons=[f"decision: {last}", f"tank: {tank}"
                         + (" (float/weight mismatch)" if mismatch else "")],
                data_sources=src),
            now=now, command=({"pump_run_s": run_s} if run_s else None),
            context={"alerts": [c for _, c in self.ctrl.alerts][-3:]})
        return run_s

    def pump_finished(self, now):
        """Call when the ESP32 reports the pump stopped (starts the wait timer)."""
        self.ctrl.dose_finished(self._t(now))
        self.pump_running_since = None

    def watchdog(self, now):
        """Call often: stop the pump if it runs longer than the hard cap."""
        t_s = self._t(now)
        if self.pump_running_since is not None \
                and t_s - self.pump_running_since > self.hard_cap_s + 5:
            self.driver.pump_stop()
            self.pump_running_since = None
            self.ctrl.latched = True
            self.ctrl._alert(t_s, "pump_max_run_exceeded")
            return True
        return False
