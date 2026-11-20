# AgriSense simulations (plan pages 7 and 8)

Files: `sim_common.py`, `sim_greenhouse.py` (sim 6), `sim_irrigation.py` (sim 7),
`run_simulations.py` (summary tables), `tests/test_sim_greenhouse.py`,
`tests/test_sim_irrigation.py`. Standard library only. The rule files were not
changed.

Run: `python3 run_simulations.py` and
`python3 tests/test_sim_greenhouse.py`, `python3 tests/test_sim_irrigation.py`.

## What a pass means
A pass proves the software behaves as designed INSIDE the declared assumptions
(`GHParams`, `PotParams`). It does not prove the real greenhouse or pot behave
the same way: pump flow, dose, wait time, vent/fan effect and light need
measurement and calibration after installation. All simulated readings carry
`source="simulation"`.

## Sim 6 - greenhouse climate (page 7)
* Model: one air node (temperature, vapour, CO2), fan, vent, optional lamp.
  This is a small lumped model written for the project, NOT GreenLight.
  Weather is synthetic (`diurnal_weather`); replace it with a WUR / Meteo-Open
  series by passing any function `t_s -> (T_out, RH_out, W/m2)`.
* `par_per_wm2` (PAR from global radiation) exists only inside the simulator;
  Rule 3 still never converts lux or W/m2.
* Loop: sensors -> `assess_greenhouse` -> `ClimateExecutor` -> actuators.
* Scenarios (plan list): hot/humid day, weather change, late/missing sensor,
  fan stopped, vent unresponsive, insufficient light.
* Metrics: time in range, overshoot (degree-minutes), switch counts, fan kWh,
  alerts. Rules are compared with a simple thermostat. A forecaster can be
  passed; its effect is measured separately.

## Sim 7 - pot irrigation (page 8)
* Water balance: soil = soil + water reaching soil - ET - drainage; tank
  decreases by water pumped; pumped and delivered are separate (leak).
  Spread delay, saturation, drainage and ET stress are modelled.
* The moisture target must sit inside the medium's limits
  (`validate_config`), each medium has its own thresholds.
* Required tests covered: dry soil + water (limited doses, re-read until
  stop), low/empty tank, float failure and float-vs-weight mismatch, stuck /
  stale / disconnected / spiking sensor, leak, clogged hose, different pump
  flow, fast and slow media, daily limit.
* Metrics: water used, moisture out of range, recovery time, number and time
  of safety stops.

## Findings to settle in the integration layer (page 9)
1. DONE (revision 7): Rule 3 now emits OFF/close commands with hysteresis.
   The `ClimateExecutor` honours them and keeps its own hysteresis as a second
   line of defence; the real ESP32 safety layer must do the same.
2. DONE (revision 7): Rule 3 now has a lamp command (ON on DLI deficit, OFF on
   target/window/max hours/heat). Scenario `low_light_day_lamp` shows DLI going
   from about 5.5 to about 8.8 mol/m2/day with the 6 h/day cap: the cap, not the
   rule, is the limit. The lamp numbers are provisional assumptions.
3. Rule 4 state contract: when a cycle ends, clear `irrigating`,
   `last_dose_ml`, `last_dose_time`, `cycle_used_ml`; otherwise the next cycle
   hours later raises a false `no_response` (regression tests cover it).
4. Settings sensitivity: `min_response_pct` (0.5) must stay well below the rise
   one dose causes AND above sensor noise. With 50 ml doses (clogged hose) the
   false alarm happened in 8/8 seeds. In a slow-spreading medium the wait time
   must cover the spreading time (short wait: false alarms in some seeds).
5. The forecast is advisory in Rule 3 (early-warning reasons only), so it
   cannot improve control by itself. Commands were identical with and without
   it. If you want it to improve control, Rule 3 itself would have to change.
6. Safe default after 15 min without valid air data (fan off, vent closed)
   cost time-in-range in `sensor_dropout` (about 60% vs 67% for a thermostat
   that keeps its last state). It is a safety choice (`hold_max_s`), not a
   free improvement.
7. Humidity is below its band most of the afternoon in these scenarios and
   nothing in scope can raise it, so RH time-in-range is reported but not
   controllable.
8. A failed device stays unhealthy until a person resets it (no retry loop).
   Alerts are repeated at most every 30 minutes.

## Assumptions to replace with measurements
Greenhouse size, heat loss, thermal mass, vent/fan flow, transpiration share,
light transmission, window step of the climate model (`window_step_s`,
default 300 s; set to the real model's sampling interval), pot volume,
retention and drainage, ET, pump flow, spread delay, sensor noise and delay.
