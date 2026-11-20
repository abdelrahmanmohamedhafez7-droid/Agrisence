"""Simulation 6 (plan page 7): greenhouse climate, ventilation and light.

Purpose: test whether Rule 3 decisions move a VIRTUAL greenhouse in the
expected direction. This is a small lumped physical model written for this
project (not GreenLight): one air node (temperature, vapour, CO2), a fan, a
vent and optional lamp. Every coefficient is a declared assumption in
GHParams; change them or test a range (see assumption_range in the runner).
A pass here proves the software behaviour inside these assumptions only.

Flow per control step:
    sensors -> Rule 3 (assess_greenhouse) -> ClimateExecutor (safety layer)
            -> actuators -> physics -> new sensor readings
The executor is the simulation's stand-in for the future "safety check"
(page 9 / ESP32). The forecast, if any, is advisory: it never changes a
command. Rule 3 emits only "on" commands, so turning devices OFF is done by
the executor (see release logic) - a gap to settle in the integration layer.
"""
import math
from collections import deque
from dataclasses import dataclass, field, replace

from common import *
from rule3_greenhouse import assess_greenhouse, daypart
from sim_common import SensorModel, clock

RHO_AIR, CP_AIR = 1.2, 1005.0        # kg/m3, J/kg/K
LAMBDA_V, R_V = 2.45e6, 461.5        # J/kg latent heat, J/kg/K vapour


# ---------------------------------------------------------------- psychrometry
def e_sat_pa(t_c):
    """Saturation vapour pressure (Tetens), Pa."""
    return 610.78 * math.exp(17.27 * t_c / (t_c + 237.3))


def rho_v_sat(t_c):
    return e_sat_pa(t_c) / (R_V * (t_c + 273.15))          # kg/m3


def rh_to_rho_v(rh, t_c):
    return rh / 100.0 * rho_v_sat(t_c)


def rho_v_to_rh(rho, t_c):
    return 100.0 * rho / rho_v_sat(t_c)


# ---------------------------------------------------------------- parameters
@dataclass
class GHParams:
    """Declared assumptions (small experimental greenhouse, tomato)."""
    volume_m3: float = 100.0
    floor_area_m2: float = 30.0
    ua_w_k: float = 400.0               # cover heat loss
    heat_capacity_j_k: float = 1.0e6    # air + structure + plants
    leak_m3_s: float = 0.03             # ~1 air change / hour
    fan_flow_m3_s: float = 0.6
    vent_flow_m3_s: float = 1.5         # at fully open (~54 air changes/h)
    vent_travel_s: float = 90.0         # closed -> open
    tau_sol: float = 0.6                # solar transmission of cover
    f_et: float = 0.35                  # share of absorbed solar -> transpiration
    tau_light: float = 0.6              # PAR transmission
    par_per_wm2: float = 2.1            # SIM ONLY: umol/m2/s per W/m2 global
    lamp_power_w: float = 0.0
    lamp_ppfd: float = 0.0
    lamp_heat_fraction: float = 0.8
    fan_power_w: float = 120.0
    co2_out_ppm: float = 420.0
    co2_uptake: float = 3.0e-5          # ppm per second per umol/m2/s PPFD

    def validate(self):
        for name in ("volume_m3", "floor_area_m2", "ua_w_k",
                     "heat_capacity_j_k", "fan_flow_m3_s", "vent_flow_m3_s",
                     "vent_travel_s"):
            if not getattr(self, name) > 0:
                raise ValueError(f"{name} must be > 0")
        for name in ("leak_m3_s", "lamp_power_w", "lamp_ppfd", "fan_power_w",
                     "co2_uptake"):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} must be >= 0")
        for name in ("tau_sol", "f_et", "tau_light", "lamp_heat_fraction"):
            if not 0 <= getattr(self, name) <= 1:
                raise ValueError(f"{name} must be within 0..1")
        return self


# ---------------------------------------------------------------- actuators
class Actuators:
    """Fan, vent and lamp with optional silent faults.

    faults: [(device, kind, start_s, end_s_or_None)]
      fan  kind 'stopped' : ignores commands
      vent kind 'stuck'   : stays where it is
    """

    def __init__(self, p, faults=(), has_fan=True, has_vent=True,
                 has_lamp=False):
        self.p, self.faults = p, list(faults)
        self.has_fan, self.has_vent, self.has_lamp = has_fan, has_vent, has_lamp
        self.lamp_cmd = False
        self.lamp_on = False
        self.lamp_runtime_s = 0.0
        self.lamp_switches = 0
        self.fan_cmd = False
        self.fan_on = False
        self.vent_target = 0.0
        self.vent_pos = 0.0
        self.fan_switches = 0
        self.vent_moves = 0
        self.fan_runtime_s = 0.0

    def _fault(self, device, t_s):
        for dev, kind, a, b in self.faults:
            if dev == device and a <= t_s and (b is None or t_s < b):
                return kind
        return None

    def command(self, fan=None, vent=None, lamp=None):
        if lamp is not None and self.has_lamp:
            self.lamp_cmd = bool(lamp)
        if fan is not None and self.has_fan:
            self.fan_cmd = bool(fan)
        if vent is not None and self.has_vent:
            new = 1.0 if vent else 0.0
            if new != self.vent_target:
                self.vent_moves += 1
            self.vent_target = new

    def step(self, dt, t_s):
        if self.has_lamp:
            want = self.lamp_cmd and self._fault("lamp", t_s) != "stopped"
            if want != self.lamp_on:
                self.lamp_switches += 1
            self.lamp_on = want
            if self.lamp_on:
                self.lamp_runtime_s += dt
        if self.has_fan:
            want = self.fan_cmd and self._fault("fan", t_s) != "stopped"
            if want != self.fan_on:
                self.fan_switches += 1
            self.fan_on = want
            if self.fan_on:
                self.fan_runtime_s += dt
        if self.has_vent and self._fault("vent", t_s) != "stuck":
            rate = dt / self.p.vent_travel_s
            diff = self.vent_target - self.vent_pos
            self.vent_pos += max(-rate, min(rate, diff))

    def readback(self):
        out = {}
        if self.has_fan:
            out["fan"] = {"on": self.fan_on}
        if self.has_vent:
            out["vent"] = {"pos": self.vent_pos}
        if self.has_lamp:
            out["lamp"] = {"on": self.lamp_on}
        return out


# ---------------------------------------------------------------- physics
class GreenhouseModel:
    def __init__(self, p, t_c, rh, co2=420.0):
        self.p = p.validate()
        self.t = float(t_c)
        self.rho_v = min(rh_to_rho_v(rh, t_c), rho_v_sat(t_c))
        self.co2 = float(co2)
        self.ppfd = 0.0

    @property
    def rh(self):
        return min(100.0, rho_v_to_rh(self.rho_v, self.t))

    def step(self, dt, weather, fan_on, vent_pos, lamp_on=False):
        if dt <= 0 or dt > 30:
            raise ValueError("dt must be in (0, 30] s for a stable explicit step")
        p = self.p
        t_out, rh_out, irr = weather
        flow = p.leak_m3_s + (p.fan_flow_m3_s if fan_on else 0.0) \
            + p.vent_flow_m3_s * vent_pos
        q_sol = p.tau_sol * irr * p.floor_area_m2
        e_kg_s = p.f_et * q_sol / LAMBDA_V
        lamp_heat = p.lamp_power_w * p.lamp_heat_fraction if lamp_on else 0.0
        self.ppfd = irr * p.tau_light * p.par_per_wm2 \
            + (p.lamp_ppfd if lamp_on else 0.0)
        d_t = (p.ua_w_k * (t_out - self.t)
               + (1 - p.f_et) * q_sol + lamp_heat
               + RHO_AIR * CP_AIR * flow * (t_out - self.t)) \
            / p.heat_capacity_j_k * dt
        rho_out = rh_to_rho_v(rh_out, t_out)
        d_rho = (flow * (rho_out - self.rho_v) + e_kg_s) / p.volume_m3 * dt
        d_co2 = (flow / p.volume_m3 * (p.co2_out_ppm - self.co2)
                 - p.co2_uptake * self.ppfd) * dt
        self.t += d_t
        self.rho_v = max(0.0, min(self.rho_v + d_rho, rho_v_sat(self.t)))
        self.co2 = max(0.0, self.co2 + d_co2)


# ---------------------------------------------------------------- weather
def diurnal_weather(t_mean, t_amp, rh_mean, rh_amp, i_max,
                    cloud=None, t_shift=None):
    """Synthetic day: (T_out, RH_out, global irradiance W/m2) vs time.
    Replace with a recorded series (e.g. WUR / Meteo-Open) for real tests."""
    def w(t_s):
        h = (t_s / 3600.0) % 24
        s = math.sin(2 * math.pi * (h - 9) / 24)
        t_out = t_mean + t_amp * s + (t_shift(t_s) if t_shift else 0.0)
        rh_out = min(100.0, max(5.0, rh_mean - rh_amp * s))
        irr = i_max * math.sin(math.pi * (h - 6) / 12) if 6 <= h <= 18 else 0.0
        if cloud:
            irr *= cloud(t_s)
        return t_out, rh_out, irr
    return w


# ---------------------------------------------------------------- safety layer
class ClimateExecutor:
    """Stand-in for the future safety check between Rule 3 and the ESP32.

    - verifies each device really responded (readback), else marks it
      unhealthy and raises an alert (the rule then avoids that device)
    - minimum dwell time between changes (no chattering)
    - turns devices OFF when the rule stops asking (Rule 3 only emits ON),
      with hysteresis, and at once if ventilation is not helping or the
      greenhouse is already too cold
    - holds state while data is invalid, then falls back to the safe default
      (fan off, vent closed) and alerts
    """

    def __init__(self, has_fan=True, has_vent=True, min_dwell_s=180.0,
                 response_timeout_s=240.0, hold_max_s=900.0,
                 hyst_t=0.5, hyst_rh=2.0, has_lamp=False):
        self.has_lamp = has_lamp
        self.lamp_cmd, self.lamp_cmd_t, self.lamp_healthy = False, -1e9, True
        self.lamp_runtime_s, self._lamp_day, self._lamp_last_t = 0.0, None, None
        self.has = {"fan": has_fan, "vent": has_vent}
        self.cmd = {"fan": False, "vent": False}
        self.cmd_t = {"fan": -1e9, "vent": -1e9}
        self.healthy = {"fan": True, "vent": True}
        self.min_dwell_s, self.timeout_s = min_dwell_s, response_timeout_s
        self.hold_max_s, self.hyst_t, self.hyst_rh = hold_max_s, hyst_t, hyst_rh
        self.invalid_since = None
        self.alerts = []                       # (t_s, code)

    ALERT_REPEAT_S = 1800.0

    def _alert(self, t_s, code):
        """Record an alert; the same code is not repeated within 30 min."""
        for t_prev, c in reversed(self.alerts):
            if t_s - t_prev >= self.ALERT_REPEAT_S:
                break
            if c == code:
                return
        self.alerts.append((t_s, code))

    def devices_for_rule(self):
        out = {}
        for d in ("fan", "vent"):
            if self.has[d]:
                on = self.cmd[d]
                out[d] = {"readable": True, "healthy": self.healthy[d],
                          "state": ("on" if on else "off") if d == "fan"
                          else ("open" if on else "closed")}
        if self.has_lamp:
            out["lamp"] = {"readable": True, "healthy": self.lamp_healthy,
                           "state": "on" if self.lamp_cmd else "off"}
        return out

    def lamp_hours_today(self):
        return self.lamp_runtime_s / 3600.0

    def decide_lamp(self, t_s, res, lamp_actually_on):
        """Apply the rule's lamp command (ON or OFF) with a dwell time.
        Returns the new lamp command, or None when nothing changes."""
        day = int(t_s // 86400)
        if day != self._lamp_day:                  # new day: reset the hours
            self._lamp_day, self.lamp_runtime_s = day, 0.0
        if self._lamp_last_t is not None and lamp_actually_on:
            self.lamp_runtime_s += t_s - self._lamp_last_t
        self._lamp_last_t = t_s
        if not self.has_lamp:
            return None
        want = None
        for c in res.details.get("commands", []):
            if c.get("device") == "lamp":
                want = c["action"] == "on"
        if want is None or want == self.lamp_cmd:
            return None
        if not want or t_s - self.lamp_cmd_t >= self.min_dwell_s:
            self.lamp_cmd, self.lamp_cmd_t = want, t_s
            return want
        return None

    def update_health(self, t_s, readback):
        if self.has_lamp and "lamp" in readback:
            if (readback["lamp"]["on"] != self.lamp_cmd
                    and t_s - self.lamp_cmd_t >= self.timeout_s
                    and self.lamp_healthy):
                self.lamp_healthy = False
                self._alert(t_s, "lamp_no_response")
        for dev in ("fan", "vent"):
            if not self.has[dev]:
                continue
            if dev == "fan":
                match = readback["fan"]["on"] == self.cmd["fan"]
            else:
                match = abs(readback["vent"]["pos"]
                            - (1.0 if self.cmd["vent"] else 0.0)) < 0.05
            # A device that failed to respond stays unhealthy (latched) until
            # a person resets it: no automatic retry loop.
            if (not match and t_s - self.cmd_t[dev] >= self.timeout_s
                    and self.healthy[dev]):
                self.healthy[dev] = False
                self._alert(t_s, f"{dev}_no_response")

    def reset_device(self, dev):
        """Manual reset after the device was repaired."""
        self.healthy[dev] = True

    def decide(self, t_s, res, air_t, air_rh):
        """Returns {'fan': bool, 'vent': bool} to command, plus a change list."""
        f = res.details.get("factors", {})
        targets = res.details.get("targets") or {}
        requested = {"fan": False, "vent": False}
        rule_off = set()                      # OFF/close asked by Rule 3
        for c in res.details.get("commands", []):
            if c.get("device") in requested and c.get("action") in (
                    "on_or_open", "open"):
                requested[c["device"]] = True
            elif c.get("device") in requested and c.get("action") in (
                    "off", "close"):
                rule_off.add(c["device"])
            elif c.get("device") == "alert":
                self._alert(t_s, "rule_alert:" + str(c.get("reason")))

        valid = f.get("temp") in ("ok", "low", "high") \
            and f.get("rh") in ("ok", "low", "high")
        if not valid:
            if self.invalid_since is None:
                self.invalid_since = t_s
            if t_s - self.invalid_since > self.hold_max_s:
                new = {"fan": False, "vent": False}
                if new != self.cmd:
                    self._alert(t_s, "no_valid_data_safe_default")
                return self._apply(t_s, new, force=True)
            return self._apply(t_s, dict(self.cmd))
        self.invalid_since = None

        new = dict(self.cmd)
        t_hi = (targets.get("t") or [None, None])[1]
        rh_hi = (targets.get("rh") or [None, None])[1]
        for dev in ("fan", "vent"):
            if not self.has[dev]:
                continue
            if requested[dev]:
                new[dev] = True
            elif self.cmd[dev]:
                withheld = f["temp"] == "high" or f["rh"] == "high"
                cold = f["temp"] == "low"
                margins = (t_hi is not None and air_t is not None
                           and air_t <= t_hi - self.hyst_t
                           and (rh_hi is None or air_rh is None
                                or air_rh <= rh_hi - self.hyst_rh))
                if cold or withheld or margins or dev in rule_off:
                    new[dev] = False
        return self._apply(t_s, new, urgent_off=f["temp"] == "low")

    def _apply(self, t_s, new, force=False, urgent_off=False):
        applied = {}
        for dev in ("fan", "vent"):
            if not self.has[dev] or new[dev] == self.cmd[dev]:
                continue
            dwell_ok = t_s - self.cmd_t[dev] >= self.min_dwell_s
            if dwell_ok or force or (urgent_off and not new[dev]):
                self.cmd[dev] = new[dev]
                self.cmd_t[dev] = t_s
                applied[dev] = new[dev]
        return applied


# ---------------------------------------------------------------- scenarios
@dataclass
class Scenario:
    name: str
    description: str
    weather: object
    start_s: float = 8 * 3600
    duration_s: float = 10 * 3600
    t0_c: float = 24.0
    rh0: float = 70.0
    params: GHParams = field(default_factory=GHParams)
    faults: list = field(default_factory=list)
    sensor_faults: dict = field(default_factory=dict)  # name -> {kind: windows}
    has_fan: bool = True
    has_vent: bool = True
    has_lamp: bool = False
    stage: str = "fruiting"
    dt_s: float = 10.0
    control_s: float = 60.0


def _hours(*h):
    return [x * 3600.0 for x in h]


def scenario_library():
    hot = diurnal_weather(29, 4, 55, 15, 900)
    warm = diurnal_weather(23, 4, 50, 15, 850)
    front = diurnal_weather(
        22, 4, 50, 10, 800,
        cloud=lambda t: 0.3 if 12 * 3600 <= t < 14 * 3600 else 1.0,
        t_shift=lambda t: -8.0 if 12 * 3600 <= t < 14 * 3600 else 0.0)
    mild = diurnal_weather(22, 4, 50, 10, 800)
    cloudy = diurnal_weather(22, 3, 70, 10, 800, cloud=lambda t: 0.2)
    return {
        "hot_humid_day": Scenario(
            "hot_humid_day", "Hot day: ventilation limited by warm outside air",
            hot, t0_c=27, rh0=70),
        "weather_change": Scenario(
            "weather_change", "Cold, cloudy front passes 12:00-14:00",
            front, t0_c=26, rh0=65),
        "sensor_dropout": Scenario(
            "sensor_dropout", "Air temperature sensor silent 11:00-11:40",
            mild, t0_c=26, rh0=65,
            sensor_faults={"air_t": {"dropouts": [tuple(_hours(11, 11 + 40 / 60))]}}),
        "fan_stopped": Scenario(
            "fan_stopped", "Fan-only greenhouse, fan dead from 10:00",
            warm, t0_c=26, rh0=65, has_vent=False,
            faults=[("fan", "stopped", 10 * 3600, None)]),
        "vent_stuck": Scenario(
            "vent_stuck", "Vent stuck closed from 09:00, fan healthy",
            warm, t0_c=26, rh0=65,
            faults=[("vent", "stuck", 9 * 3600, None)]),
        "low_light_day": Scenario(
            "low_light_day", "Full overcast day: DLI below the crop minimum",
            cloudy, start_s=0, duration_s=86400, t0_c=18, rh0=75),
        "low_light_day_lamp": Scenario(
            "low_light_day_lamp",
            "Same overcast day with a supplemental lamp (declared assumption)",
            cloudy, start_s=0, duration_s=86400, t0_c=18, rh0=75,
            has_lamp=True,
            params=GHParams(lamp_power_w=600.0, lamp_ppfd=150.0)),
    }


# ---------------------------------------------------------------- forecaster
def demo_forecaster(step_s=300.0, horizon_s=900.0):
    """STAND-IN for the trained model: linear trend from the last two rows.
    rows = 6 x (Tair, Rhair, Tout, Rhout, Tot_PAR), oldest first."""
    def f(rows):
        k = horizon_s / step_s
        return {"temp_15m": rows[-1][0] + (rows[-1][0] - rows[-2][0]) * k,
                "rh_15m": rows[-1][1] + (rows[-1][1] - rows[-2][1]) * k}
    return f


# ---------------------------------------------------------------- runner
def _band(stage, local_dt):
    air = load_json("profiles.json")["crops"]["tomato"]["greenhouse"]["air"]
    return air[stage][daypart(local_dt)]


def run_scenario(sc, controller="rules", forecaster=None, seed=0,
                 window_step_s=300.0, record_log=True):
    """controller: 'rules' (Rule 3 + executor) or 'thermostat' (baseline)."""
    if controller not in ("rules", "thermostat"):
        raise ValueError("controller must be 'rules' or 'thermostat'")
    p = sc.params.validate()
    model = GreenhouseModel(p, sc.t0_c, sc.rh0)
    act = Actuators(p, sc.faults, sc.has_fan, sc.has_vent, sc.has_lamp)
    ex = ClimateExecutor(sc.has_fan, sc.has_vent, has_lamp=sc.has_lamp)

    sens = {
        "air_t": SensorModel(TEMP_UNIT, None, 60, 0.2, seed=seed + 1),
        "air_rh": SensorModel(RH_UNIT, None, 60, 1.0, lo=0, hi=100, seed=seed + 2),
        "out_t": SensorModel(TEMP_UNIT, None, 60, 0.2, seed=seed + 3),
        "out_rh": SensorModel(RH_UNIT, None, 60, 1.0, lo=0, hi=100, seed=seed + 4),
        "ppfd": SensorModel(PPFD_UNIT, None, 60, 5.0, lo=0, seed=seed + 5),
        "co2": SensorModel(PPM_UNIT, None, 60, 5.0, lo=0, seed=seed + 6),
    }
    for name, faults in sc.sensor_faults.items():
        for kind, windows in faults.items():
            getattr(sens[name], kind).extend(windows)

    m = dict(n=0, in_t=0.0, in_rh=0.0, in_both=0.0, t_above_degmin=0.0,
             t_below_degmin=0.0, rh_above_pctmin=0.0, max_t=-1e9, max_rh=-1e9,
             true_dli=0.0)
    log, series, last_ppfd_ts = [], [], None
    hist, warn_times, exc_starts = deque(maxlen=6), [], []
    next_window, prev_out = sc.start_s, False
    latest = {}
    t = sc.start_s
    end = sc.start_s + sc.duration_s
    next_ctrl = sc.start_s + sc.control_s

    while t < end - 1e-9:
        weather = sc.weather(t)
        act.step(sc.dt_s, t)
        model.step(sc.dt_s, weather, act.fan_on, act.vent_pos, act.lamp_on)
        t += sc.dt_s

        latest = {
            "air_t": sens["air_t"].read(t, model.t),
            "air_rh": sens["air_rh"].read(t, model.rh),
            "out_t": sens["out_t"].read(t, weather[0]),
            "out_rh": sens["out_rh"].read(t, weather[1]),
            "ppfd": sens["ppfd"].read(t, model.ppfd),
            "co2": sens["co2"].read(t, model.co2),
        }
        pr = latest["ppfd"]
        if pr is not None and pr.timestamp != last_ppfd_ts:
            series.append((pr.timestamp, pr))
            last_ppfd_ts = pr.timestamp

        band = _band(sc.stage, clock(t))
        dt = sc.dt_s
        ok_t = band["t"][0] <= model.t <= band["t"][1]
        ok_rh = band["rh"][0] <= model.rh <= band["rh"][1]
        m["n"] += 1
        m["in_t"] += dt * ok_t
        m["in_rh"] += dt * ok_rh
        m["in_both"] += dt * (ok_t and ok_rh)
        m["t_above_degmin"] += max(model.t - band["t"][1], 0) * dt / 60
        m["t_below_degmin"] += max(band["t"][0] - model.t, 0) * dt / 60
        m["rh_above_pctmin"] += max(model.rh - band["rh"][1], 0) * dt / 60
        m["max_t"], m["max_rh"] = max(m["max_t"], model.t), max(m["max_rh"], model.rh)
        m["true_dli"] += model.ppfd * dt / 1e6
        out_now = model.t > band["t"][1]
        if out_now and not prev_out:
            exc_starts.append(t)
        prev_out = out_now

        if t >= next_window:
            next_window += window_step_s
            vals = [latest[k].value if latest.get(k) else None
                    for k in ("air_t", "air_rh", "out_t", "out_rh", "ppfd")]
            if None not in vals:
                hist.append(vals)

        if t + 1e-9 < next_ctrl:
            continue
        next_ctrl += sc.control_s
        now = clock(t)

        if controller == "thermostat":
            tr = latest["air_t"]
            if tr is not None and tr.value is not None:
                hi = band["t"][1]
                if tr.value > hi:
                    act.command(vent=True)
                elif tr.value < hi - 0.5:
                    act.command(vent=False)
            continue

        ex.update_health(t, act.readback())
        window = list(hist) if forecaster and len(hist) == 6 else None
        res = assess_greenhouse(
            "tomato", sc.stage, now, latest["air_t"], latest["air_rh"],
            ppfd_series=series or None, co2=latest["co2"],
            outside_t=latest["out_t"], outside_rh=latest["out_rh"],
            devices=ex.devices_for_rule(), now=now, ppfd_log="24h",
            forecaster=forecaster if window else None,
            forecast_window=window,
            lamp_hours_today=ex.lamp_hours_today() if sc.has_lamp else None)
        warned = [r for r in res.reasons if r.startswith("Early warning")]
        if warned:
            warn_times.append(t)
        at = latest["air_t"].value if latest["air_t"] else None
        ar = latest["air_rh"].value if latest["air_rh"] else None
        applied = ex.decide(t, res, at, ar)
        lamp_new = ex.decide_lamp(t, res, act.lamp_on)
        act.command(fan=applied.get("fan"), vent=applied.get("vent"),
                    lamp=lamp_new)
        if record_log:
            log.append({"t": t, "status": res.status,
                        "factors": dict(res.details.get("factors", {})),
                        "rule_commands": list(res.details.get("commands", [])),
                        "applied": applied, "early_warning": bool(warned),
                        "true_t": model.t, "true_rh": model.rh})

    total = m["n"] * sc.dt_s
    warned_exc = sum(any(0 <= e - w <= 900 for w in warn_times) for e in exc_starts)
    final = {}
    if controller == "rules" and log:
        final = log[-1]
    result = {
        "scenario": sc.name, "controller": controller,
        "pct_in_temp_range": 100 * m["in_t"] / total,
        "pct_in_rh_range": 100 * m["in_rh"] / total,
        "pct_in_both": 100 * m["in_both"] / total,
        "temp_above_degmin": m["t_above_degmin"],
        "temp_below_degmin": m["t_below_degmin"],
        "rh_above_pctmin": m["rh_above_pctmin"],
        "max_temp": m["max_t"], "max_rh": m["max_rh"],
        "fan_switches": act.fan_switches, "vent_moves": act.vent_moves,
        "lamp_hours": act.lamp_runtime_s / 3600.0,
        "lamp_switches": act.lamp_switches,
        "fan_kwh": act.fan_runtime_s * p.fan_power_w / 3.6e6,
        "alerts": list(ex.alerts) if controller == "rules" else [],
        "true_dli_mol": m["true_dli"],
        "excursions": len(exc_starts), "warned_excursions": warned_exc,
        "early_warnings": len(warn_times),
        "final_decision": final, "log": log,
        "sources": sorted({r.source for r in latest.values() if r}),
    }
    if controller == "rules" and series and len(series) > 1:
        res_last = assess_greenhouse(
            "tomato", sc.stage, clock(t), latest["air_t"], latest["air_rh"],
            ppfd_series=series, now=clock(t))
        result["rule_dli"] = res_last.details.get("dli")
        result["rule_factors_end"] = res_last.details.get("factors")
    return result
