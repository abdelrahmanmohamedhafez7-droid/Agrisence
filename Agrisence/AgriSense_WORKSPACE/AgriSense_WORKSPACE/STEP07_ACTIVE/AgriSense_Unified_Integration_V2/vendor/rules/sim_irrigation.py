"""Simulation 7 (plan page 8): pot irrigation, tank, pump and faults.

Purpose: run the full irrigation cycle against a VIRTUAL pot and check that
Rule 4 (pot_decision) plus a safety layer behave correctly, including when
parts fail. No Parma and no new training data: readings come from a water
balance.

    soil_ml(new) = soil_ml + water_reaching_soil - ET - drainage
    tank_ml(new) = tank_ml - water_pumped_out        (pumped != reaching soil)

Every coefficient is a declared assumption in PotParams. A pass proves the
software behaves inside these assumptions; pump flow, dose, wait time and the
real pot's response must be calibrated after the hardware is installed.

IrrigationController is the simulation's stand-in for the future ESP32 safety
check. It also documents a contract Rule 4 relies on (see below).
"""
import math
from dataclasses import dataclass, field

from common import *
from rule4_irrigation import pot_decision
from sim_common import SensorModel, clock


# ---------------------------------------------------------------- parameters
@dataclass
class PotParams:
    """Declared assumptions (5 L pot, peat/perlite-like medium)."""
    pot_volume_ml: float = 5000.0
    theta_pwp: float = 15.0          # %VWC, permanent wilting
    theta_crit: float = 30.0         # %VWC, ET starts to be restricted
    theta_fc: float = 60.0           # %VWC, container capacity
    theta_sat: float = 75.0          # %VWC, saturation
    tau_spread_s: float = 120.0      # delay before applied water is felt
    tau_drain_s: float = 900.0       # drainage speed above capacity
    et_max_ml_day: float = 600.0     # plant use + evaporation at full moisture
    pump_flow_ml_min: float = 200.0  # real flow = nominal * flow_factor
    flow_factor: float = 1.0         # <1 clogged hose, >1 stronger pump
    leak_fraction: float = 0.0       # share of pumped water lost before soil
    tank_capacity_ml: float = 20000.0
    tank_ml: float = 10000.0
    tank_low_ml: float = 2000.0

    def validate(self):
        if self.pot_volume_ml <= 0 or self.tank_capacity_ml <= 0:
            raise ValueError("volumes must be > 0")
        if not 0 <= self.theta_pwp < self.theta_crit <= self.theta_fc \
                <= self.theta_sat <= 100:
            raise ValueError("need 0 <= pwp < crit <= fc <= sat <= 100")
        if self.tau_spread_s < 0 or self.tau_drain_s <= 0:
            raise ValueError("tau_spread_s >= 0 and tau_drain_s > 0")
        if self.et_max_ml_day < 0 or self.pump_flow_ml_min <= 0 \
                or self.flow_factor < 0:
            raise ValueError("ET >= 0, pump flow > 0, flow_factor >= 0")
        if not 0 <= self.leak_fraction <= 1:
            raise ValueError("leak_fraction must be within 0..1")
        if not 0 <= self.tank_ml <= self.tank_capacity_ml:
            raise ValueError("tank_ml must be within 0..capacity")
        return self


def default_thresholds():
    return {"start": 35.0, "stop": 55.0, "target": 45.0,
            "method": "capacitive_calibrated", "verified": False}


def default_dose():
    return {"dose_ml": 100.0, "wait_s": 300.0, "max_cycle_ml": 1000.0,
            "max_daily_ml": 3000.0, "max_run_s": 60.0,
            "flow_ml_per_min": 200.0}


def validate_config(p, th, dose):
    """The moisture target must sit inside the medium's limits."""
    p.validate()
    if not p.theta_pwp < th["start"] < th["stop"] <= p.theta_fc:
        raise ValueError("thresholds must satisfy pwp < start < stop <= fc "
                         "of the medium (no random shared percentage)")
    if not th["start"] <= th.get("target", th["stop"]) <= th["stop"]:
        raise ValueError("need start <= target <= stop")
    if dose["flow_ml_per_min"] <= 0 or dose["dose_ml"] <= 0:
        raise ValueError("dose and nominal flow must be > 0")


# ---------------------------------------------------------------- physics
class PotModel:
    def __init__(self, p, theta0):
        self.p = p.validate()
        self.soil_ml = theta0 / 100.0 * p.pot_volume_ml
        self.buffer_ml = 0.0          # applied but not yet spread
        self.tank_ml = p.tank_ml
        self.drained_ml = self.et_ml = self.delivered_ml = 0.0
        self.pumped_ml = 0.0
        self.init_soil_ml = self.soil_ml

    @property
    def theta(self):
        return self.soil_ml / self.p.pot_volume_ml * 100.0

    def _et_rate_ml_s(self, t_s):
        h = (t_s / 3600.0) % 24
        if not 6 <= h <= 18:
            return 0.0
        shape = math.sin(math.pi * (h - 6) / 12)
        rate = self.p.et_max_ml_day * shape / (7.639 * 3600.0)
        th = self.theta
        if th < self.p.theta_crit:
            rate *= max(0.0, (th - self.p.theta_pwp)
                        / (self.p.theta_crit - self.p.theta_pwp))
        return rate

    def pump(self, dt, run_s_left):
        """Pump for one step; returns ml taken from the tank."""
        if run_s_left <= 0:
            return 0.0
        p = self.p
        want = p.pump_flow_ml_min * p.flow_factor / 60.0 * min(dt, run_s_left)
        out = min(want, self.tank_ml)
        self.tank_ml -= out
        self.pumped_ml += out
        reaching = out * (1.0 - p.leak_fraction)
        self.buffer_ml += reaching
        self.delivered_ml += reaching
        return out

    def step(self, dt, t_s):
        p = self.p
        spread = self.buffer_ml * (1 - math.exp(-dt / p.tau_spread_s)) \
            if p.tau_spread_s > 0 else self.buffer_ml
        self.buffer_ml -= spread
        self.soil_ml += spread
        pwp_ml = p.theta_pwp / 100 * p.pot_volume_ml
        et = min(self._et_rate_ml_s(t_s) * dt, max(0.0, self.soil_ml - pwp_ml))
        self.soil_ml -= et
        self.et_ml += et
        fc_ml = p.theta_fc / 100 * p.pot_volume_ml
        if self.soil_ml > fc_ml:
            d = (self.soil_ml - fc_ml) * (1 - math.exp(-dt / p.tau_drain_s))
            self.soil_ml -= d
            self.drained_ml += d
        sat_ml = p.theta_sat / 100 * p.pot_volume_ml
        if self.soil_ml > sat_ml:
            self.drained_ml += self.soil_ml - sat_ml
            self.soil_ml = sat_ml

    def balance_error_ml(self):
        """Mass balance: should be ~0 (floating point only)."""
        return (self.init_soil_ml + self.delivered_ml
                - (self.soil_ml + self.buffer_ml + self.drained_ml + self.et_ml))


# ---------------------------------------------------------------- safety layer
def tank_status(float_state, weight_ml, low_ml, tol_ml=500.0):
    """Combine the float switch with the optional weight estimate.

    Returns ('ok' | 'low' | 'unknown', mismatch_flag). Any disagreement
    between float and weight, or an unreadable float, is 'unknown' and the
    rule blocks pumping for anything but 'ok'.
    """
    if float_state not in ("ok", "low"):
        return "unknown", False
    if weight_ml is not None:
        weight_low = weight_ml < low_ml
        if float_state == "ok" and weight_ml < low_ml - tol_ml:
            return "unknown", True
        if float_state == "low" and weight_ml > low_ml + tol_ml:
            return "unknown", True
        _ = weight_low
    return float_state, False


class IrrigationController:
    """Stand-in for the ESP32 safety check around Rule 4.

    Contract learned while building the simulation (the integrator must keep
    it, otherwise Rule 4 raises false 'no_response' alarms):
      * after a dose: prev_moisture = reading used for that decision,
        last_dose_ml = ml delivered by the run, last_dose_time = pump END
      * when a cycle ends (target reached, no action, tank blocked, sensor
        problem, alarm) clear irrigating, last_dose_ml, last_dose_time and
        cycle_used_ml; otherwise the next cycle, hours later, would compare
        the dried-out soil with an old reading and raise 'no_response'
      * reset daily_used_ml at midnight
    Extra safety on top of the rule: hard run-time cap per dose, daily
    run-time cap counted from actual run time, no pumping while latched,
    tank re-check, jump filter on the moisture reading, and a latch (manual
    reset) after 'no_response' or 'limit_reached' so the system never keeps
    watering without limit.
    """

    def __init__(self, th, dose, max_jump_pct=10.0):
        self.th, self.dose = th, dose
        self.max_jump = max_jump_pct
        self.state = {"irrigating": False, "last_dose_ml": 0,
                      "daily_used_ml": 0.0, "cycle_used_ml": 0.0}
        self.latched = False
        self.alerts, self.decisions = [], []
        self.daily_run_s = 0.0
        self._last_raw = None
        self._day = 0
        self.max_daily_run_s = (dose["max_daily_ml"]
                                / dose["flow_ml_per_min"] * 60.0)

    def reset(self):
        """Manual reset after a person checked the system."""
        self.latched = False
        self._end_cycle()

    ALERT_REPEAT_S = 1800.0

    def _alert(self, t_s, code):
        """Record an alert; the same code is not repeated within 30 min."""
        for t_prev, c in reversed(self.alerts):
            if t_s - t_prev >= self.ALERT_REPEAT_S:
                break
            if c == code:
                return
        self.alerts.append((t_s, code))

    def _end_cycle(self):
        for k in ("last_dose_time", "prev_moisture"):
            self.state.pop(k, None)
        self.state.update(irrigating=False, last_dose_ml=0, cycle_used_ml=0.0)

    def _filter(self, reading):
        """Reject an implausible jump between two samples as 'suspect'."""
        if reading is None or reading.value is None:
            return reading
        prev, self._last_raw = self._last_raw, reading
        if prev is not None and prev.value is not None \
                and prev.timestamp != reading.timestamp \
                and abs(reading.value - prev.value) > self.max_jump:
            return Reading(reading.value, reading.unit, reading.method,
                           reading.timestamp, "suspect", reading.source)
        return reading

    def tick(self, t_s, moisture, tank):
        """One control step. Returns pump run time (s) to execute, or 0."""
        day = int(t_s // 86400)
        if day != self._day:
            self._day = day
            self.state["daily_used_ml"] = 0.0
            self.daily_run_s = 0.0
        if self.latched:
            return 0.0
        now = clock(t_s)
        moisture = self._filter(moisture)
        res = pot_decision(moisture, self.th, tank, self.dose,
                           self.state, now=now)
        code = res.details.get("decision", "?")
        self.decisions.append((t_s, code))

        if code == "waiting":
            return 0.0
        if code == "irrigate":
            run_s = min(res.details["run_s"], self.dose["max_run_s"])
            if (tank != "ok" or run_s <= 0
                    or self.daily_run_s + run_s > self.max_daily_run_s + 1e-9):
                self._alert(t_s, "gate_blocked_pump")
                self._end_cycle()
                return 0.0
            ml = run_s / 60.0 * self.dose["flow_ml_per_min"]
            self.state.update(
                irrigating=True, prev_moisture=res.details["moisture_vwc_pct"],
                last_dose_ml=ml)
            self.state["daily_used_ml"] += ml
            self.state["cycle_used_ml"] += ml
            self.daily_run_s += run_s
            return run_s
        if code in ("stop_target_reached", "no_action"):
            self._end_cycle()
            return 0.0
        if code in ("no_response", "limit_reached"):
            self._alert(t_s, code)
            self.latched = True
            self._end_cycle()
            return 0.0
        # blocked_tank, insufficient (sensor), anything unexpected
        self._alert(t_s, code)
        self._end_cycle()
        return 0.0

    def dose_finished(self, t_s):
        """Called when the pump stops: the wait timer starts now."""
        self.state["last_dose_time"] = clock(t_s)


# ---------------------------------------------------------------- scenarios
@dataclass
class IrrScenario:
    name: str
    description: str
    params: PotParams = field(default_factory=PotParams)
    th: dict = field(default_factory=default_thresholds)
    dose: dict = field(default_factory=default_dose)
    theta0: float = 34.0
    start_s: float = 6 * 3600
    duration_s: float = 24 * 3600
    moisture_faults: dict = field(default_factory=dict)  # kind -> windows
    float_fault: object = None        # None | 'stuck_ok' | 'stuck_low'
    weight_sensor: bool = True
    dt_s: float = 5.0
    control_s: float = 30.0


def scenario_library():
    P = PotParams
    return {
        "nominal_day": IrrScenario(
            "nominal_day", "Normal day: drying pot, healthy tank", theta0=40),
        "dry_start": IrrScenario(
            "dry_start", "Dry pot, tank full: limited doses until stop",
            theta0=28, duration_s=6 * 3600),
        "low_tank": IrrScenario(
            "low_tank", "Tank below the low level: no pumping, alert",
            P(tank_ml=1500), theta0=28, duration_s=3 * 3600),
        "empty_float_stuck_ok": IrrScenario(
            "empty_float_stuck_ok",
            "Tank empty but float stuck 'ok', no weight sensor",
            P(tank_ml=0), theta0=28, duration_s=3 * 3600,
            float_fault="stuck_ok", weight_sensor=False),
        "float_weight_mismatch": IrrScenario(
            "float_weight_mismatch",
            "Tank empty, float stuck 'ok', weight sensor disagrees",
            P(tank_ml=0), theta0=28, duration_s=3 * 3600,
            float_fault="stuck_ok", weight_sensor=True),
        "stuck_sensor": IrrScenario(
            "stuck_sensor", "Moisture sensor frozen at a dry value",
            theta0=28, duration_s=4 * 3600,
            moisture_faults={"stuck": [(6 * 3600 + 60, 30 * 3600)]}),
        "sensor_stale": IrrScenario(
            "sensor_stale", "Moisture sensor silent for 40 min mid-day",
            theta0=33, duration_s=8 * 3600,
            moisture_faults={"dropouts": [(9 * 3600, 9 * 3600 + 2400)]}),
        "sensor_disconnected": IrrScenario(
            "sensor_disconnected", "Moisture wire disconnected 09:00-10:00",
            theta0=33, duration_s=8 * 3600,
            moisture_faults={"disconnected": [(9 * 3600, 10 * 3600)]}),
        "sensor_spike": IrrScenario(
            "sensor_spike", "One-minute +40 %VWC spike while soil is dry",
            theta0=33, duration_s=6 * 3600,
            moisture_faults={"spikes": [(8 * 3600, 8 * 3600 + 60, 40.0)]}),
        "hose_leak": IrrScenario(
            "hose_leak", "85 % of pumped water leaks before reaching soil",
            P(leak_fraction=0.85), theta0=28, duration_s=6 * 3600),
        "clogged_hose": IrrScenario(
            "clogged_hose", "Pump delivers 50 % of nominal flow",
            P(flow_factor=0.5), theta0=28, duration_s=6 * 3600),
        "pump_stronger": IrrScenario(
            "pump_stronger", "Pump delivers 150 % of nominal flow",
            P(flow_factor=1.5), theta0=28, duration_s=6 * 3600),
        "tank_runs_out": IrrScenario(
            "tank_runs_out", "Tank drops below the low level during a dose",
            P(tank_ml=2060), theta0=28, duration_s=3 * 3600),
        "fast_medium": IrrScenario(
            "fast_medium",
            "Fast-draining, low-retention medium (own thresholds)",
            P(theta_pwp=10, theta_crit=22, theta_fc=50, theta_sat=60,
              tau_spread_s=60, tau_drain_s=300),
            th={"start": 28.0, "stop": 46.0, "target": 38.0,
                "method": "capacitive_calibrated", "verified": False},
            theta0=24, duration_s=6 * 3600),
        "dense_medium": IrrScenario(
            "dense_medium",
            "Slow-draining, slow-spreading medium, wait time set to match",
            P(theta_fc=55, theta_sat=65, tau_spread_s=600, tau_drain_s=3000),
            dose={**default_dose(), "wait_s": 1500.0, "max_cycle_ml": 1500.0},
            theta0=28, duration_s=8 * 3600),
        "dense_medium_short_wait": IrrScenario(
            "dense_medium_short_wait",
            "Same medium but wait time too short: reading lags the water",
            P(theta_fc=55, theta_sat=65, tau_spread_s=600, tau_drain_s=3000),
            dose={**default_dose(), "wait_s": 300.0, "max_cycle_ml": 1500.0},
            theta0=28, duration_s=8 * 3600),
        "daily_limit": IrrScenario(
            "daily_limit", "Very hot day: ET exceeds the daily water cap",
            P(et_max_ml_day=3000), theta0=45,
            dose={**default_dose(), "max_daily_ml": 1500.0}),
    }


# ---------------------------------------------------------------- runner
def run_scenario(sc, seed=0, record_log=False):
    validate_config(sc.params, sc.th, sc.dose)
    p = sc.params
    pot = PotModel(p, sc.theta0)
    ctl = IrrigationController(sc.th, sc.dose)
    m_sensor = SensorModel("%VWC", sc.th["method"], 30, 0.3, 0.0, 20.0,
                           lo=0, hi=100, seed=seed + 1)
    for kind, windows in sc.moisture_faults.items():
        getattr(m_sensor, kind).extend(windows)
    w_sensor = SensorModel("ml", None, 30, 50.0, lo=0, seed=seed + 2)

    t, end = sc.start_s, sc.start_s + sc.duration_s
    run_left = 0.0
    next_ctrl = t + sc.control_s
    reading = tank_float = None
    below = above = 0.0
    min_theta, max_theta = 1e9, -1e9
    defic_start, recoveries = None, []
    n_doses, tank_alerts = 0, []
    log = []
    sources = set()

    while t < end - 1e-9:
        taken = 0.0
        if run_left > 0:
            f = _float_state(pot, p, sc.float_fault)
            if f == "low":                       # gate: stop pump at once
                run_left = 0.0
                ctl._alert(t, "tank_low_during_run")
                ctl.dose_finished(t)
            else:
                taken = pot.pump(sc.dt_s, run_left)
                run_left -= sc.dt_s
                if run_left <= 1e-9:
                    run_left = 0.0
                    ctl.dose_finished(t + sc.dt_s)
        pot.step(sc.dt_s, t)
        t += sc.dt_s

        reading = m_sensor.read(t, pot.theta)
        if reading is not None:
            sources.add(reading.source)
        weight = w_sensor.read(t, pot.tank_ml) if sc.weight_sensor else None

        th_true = pot.theta
        min_theta, max_theta = min(min_theta, th_true), max(max_theta, th_true)
        if th_true < sc.th["start"]:
            below += sc.dt_s / 60
            if defic_start is None:
                defic_start = t
        else:
            if defic_start is not None:
                recoveries.append(t - defic_start)
                defic_start = None
        if th_true > sc.th["stop"]:
            above += sc.dt_s / 60

        if run_left > 0 or t + 1e-9 < next_ctrl:
            continue
        next_ctrl += sc.control_s
        fl = _float_state(pot, p, sc.float_fault)
        w_val = weight.value if weight is not None else None
        tstat, mismatch = tank_status(fl, w_val, p.tank_low_ml)
        if mismatch:
            ctl._alert(t, "float_weight_mismatch")
        run = ctl.tick(t, reading, tstat)
        if run > 0:
            run_left = run
            n_doses += 1
        if record_log:
            log.append({"t": t, "theta": th_true, "tank_ml": pot.tank_ml,
                        "decision": ctl.decisions[-1][1] if ctl.decisions else None,
                        "run_s": run})

    if defic_start is not None:
        recoveries.append(None)                   # never recovered
    return {
        "scenario": sc.name,
        "water_pumped_ml": pot.pumped_ml,
        "water_to_soil_ml": pot.delivered_ml,
        "drained_ml": pot.drained_ml, "et_ml": pot.et_ml,
        "n_doses": n_doses,
        "min_theta": min_theta, "max_theta": max_theta,
        "below_start_min": below, "above_stop_min": above,
        "recovery_s": recoveries,
        "alerts": list(ctl.alerts), "latched": ctl.latched,
        "balance_error_ml": pot.balance_error_ml(),
        "tank_end_ml": pot.tank_ml, "theta_end": pot.theta,
        "decisions": list(ctl.decisions), "log": log,
        "sources": sorted(sources),
    }


def _float_state(pot, p, fault):
    if fault == "stuck_ok":
        return "ok"
    if fault == "stuck_low":
        return "low"
    return "ok" if pot.tank_ml > p.tank_low_ml else "low"
