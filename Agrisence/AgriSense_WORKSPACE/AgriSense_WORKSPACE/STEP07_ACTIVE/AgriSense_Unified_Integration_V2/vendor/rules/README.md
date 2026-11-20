# AgriSense Rules (Rules 1-5)

Run all tests (no extra packages needed): `python3 run_all_tests.py`
(`tests/test_rules.py` 103, `test_sim_greenhouse.py` 23, `test_sim_irrigation.py` 29, `test_decision_log.py` 5, `test_integration.py` 23)

| File | Rule |
|---|---|
| rule1_suitability.py | 1 Land suitability (crop, setting, stage, medium, pH/EC, weather context) |
| rule2_soil_prep.py | 2 Soil preparation and nutrition (NPK branch disabled: `NPK_BRANCH_ENABLED=False`) |
| rule3_greenhouse.py | 3 Greenhouse readiness + DLI + vent/fan commands (commands need the ESP32 safety check) |
| rule4_irrigation.py | 4 Irrigation (pot decision loop + open-field advice) |
| rule5_disease.py | 5 Disease guidance |
| profiles.json / guidance.json | Thresholds and guidance (`verified=false` / `reviewed=false` means needs review) |
| PLAN_CHECK.md | Page-by-page check of the code against the plan (pages 1-6) |

## How the code is used
* Every rule returns a `Result` with `status`, `reasons`, `missing`, `references`, `details`, `data_sources`.
* Missing or invalid data gives `insufficient_data`; it is never replaced by zero.
* A violation plus a missing essential variable gives `needs_adjustment` with `details["conditional"]=True` (rules 1 and 2).
* Rule 4 never switches the pump: `pump_on` is always `False`. The caller keeps this state between calls and passes it back:
  `irrigating` (use `details["irrigating_next"]`), `last_dose_ml`, `last_dose_time` (timezone-aware), `prev_moisture`, `daily_used_ml`, `cycle_used_ml`.
  The caller resets `cycle_used_ml` / `daily_used_ml` at cycle/day boundaries.
* Rule 3 takes `outside_rh` as well as `outside_t`; the humidity vent command needs both.
* Settings live in the JSON files (day hours, outside-warmer margin, irrigation thresholds) or as arguments (`min_response_pct`, `conf_threshold`, `rh_conflict_below`).

## Team must review
1. `profiles.json` values are provisional; match them with CV123/137/268/266/265/296 and record the measurement method. `allowed_media` and `rule3_settings` are provisional too.
2. Pot moisture thresholds must be calibrated on the real medium (`verified` stays false until then).
3. `guidance.json` texts need specialist review against IPM UC.
4. Confidence threshold 0.60 and the RH conflict limit 50 are provisional; tune on validation.
5. Simulations 6 and 7 (pages 7-8) ARE implemented (revision 6, see SIMULATION_NOTES.md). Page 9 integration is done in software (revision 8: `integration.py`, `drivers.py`, `weather_openmeteo.py`, `decision_log.py`). Still open: the real ESP32 driver and firmware limits, Open-Meteo live test, real lamp numbers.
6. The unit tests check program logic only. They do not prove that a real crop will grow.

## Changes in this revision
* Rule 3: no humidity vent command when it is cold inside, or when outside air is colder than the target and inside is near the lower limit.
* Rule 5: RH age is always checked (`now` defaults to the current UTC time); stale RH can no longer create a conflict note.
* Rule 2: in-range pH/EC now produce positive reasons.
* profiles.json: greenhouse air temperatures set from HS788 (tomato) and HS790 (cucumber); open-field pH 6.0-6.5 from CV296; tomato DLI floor 10 (Purdue HO-238-W Table 2, good 14-20). EC limits, RH ranges and cucumber DLI still have NO source in the references and stay provisional.

## Revision 3 (new references: CV123, CV137, IPM UC Cucurbits/Tomato)
* CV123/CV137 are pest/weed chapters: they contain NO soil pH/EC limits. Open-field pH comes from CV296 only.
* EC limits have no source in any provided reference: every profile now has `ec.source = null`, and rules 1 and 2 say so in the result (`details["ec_limit_source"]`).
* Tomato DLI uses Purdue HO-238-W Table 2 (10-12 minimum acceptable, 14-20 good, 22+ high quality); rule 3 reports `details["dli"]["level"]`. Cucumber DLI has no source (provisional).
* guidance.json: each class now has `ipm_section` / `ipm_matched`. `tomato:leaf_mold` has no section in IPM UC Tomato, so `ipm_matched=false`. `reviewed` stays false until a specialist signs off.

## Revision 4
* Rule 3: `compute_dli(..., expected_s=)` and `assess_greenhouse(..., ppfd_log="24h"|"daylight")`. A daylight-only log is no longer always incomplete. Default stays "24h" (old behaviour).
* Rule 1: references now list CV296 (pH) and FAO 29 (EC); CV123/CV137 are marked "crop context only".
* EC: limit 2.5 mS/cm (ECe, saturated paste, mineral soil) for both crops, source FAO 29 Rev.1 (1985). Soilless media / pour-through now give `insufficient` for EC (rules 1 and 2) until a source exists.
* Cucumber DLI: min 15, good 20-30 (MSU + Cornell via Hort Americas; provisional).
* Tests that expected EC 3.0/3.5 to be suitable must be updated.

## Revision 5
* Rule 3: optional `forecaster` and `forecast_window` on `assess_greenhouse`. Window = last 6 readings of (Tair, Rhair, Tout, Rhout, Tot_PAR), oldest first. `forecaster(window)` returns {"temp_15m", "rh_15m"} or None. Advisory only: adds early-warning reasons, never creates a device command. Invalid window/output or model error -> forecast skipped. Rule 3 does not import the model.

## Revision 6
* New: simulations 6 and 7 (`sim_*.py`, `run_simulations.py`, `tests/test_sim_*.py`) and `SIMULATION_NOTES.md`. Rule files unchanged. Standard library only.


## Revision 7
* Docs fixed: README item 5 and PLAN_CHECK.md pages 7-9 no longer say the simulations are not implemented.
* New: `decision_log.py` (page 9: log every decision with its reason and data source: recorded / simulation / sensor) and `tests/test_decision_log.py`. Rule and simulation files unchanged.

## Revision 8 (page 9 integration, software side)
* `integration.py`: `GreenhouseIntegration` = Rule 3 + ClimateExecutor (adds the OFF commands Rule 3 never emits, dwell time, readback health) + max continuous run time per device + fail-safe (fan off, vent closed) after the link to the ESP32 is lost. `PotIntegration` = Rule 4 + IrrigationController + hard pump run cap + pump stop on link loss + pump watchdog (latches). Every step goes to `DecisionLog` with reason and data source.
* `drivers.py`: `DeviceDriver` interface for the real ESP32 link and `FakeDriver` for tests. The firmware must ALSO enforce the run-time cap and fail-safe locally.
* `weather_openmeteo.py`: URL builders (forecast, archive), parsing to Rule 3 inputs (outside_t, outside_rh), units checked, missing value = None (never 0), network error = (None, None). NOT tested against the live service (blocked in the build environment); tested on a sample payload only. Source tag is "recorded".
* Daily irrigation counter resets at 00:00 UTC (02:00 Cairo).
* Still open: real ESP32 driver, GreenLight (a decision for the team). The lamp rule exists in Rule 3 since revision 9 (provisional numbers).

## Revision 9 (our branch merged: rules tests, OFF commands, lamp)
* Rule 3 now emits OFF commands. `devices[name]["state"]` = "on"/"open"/"off"/"closed" (or bool). Fan -> action `off`, vent -> action `close`, with reasons `cold_inside`, `ventilation_not_helping`, `target_reached` (hysteresis `hysteresis_t_c` 0.5 and `hysteresis_rh_pct` 2.0 in rule3_settings). A device whose state is unknown or unreadable never gets an OFF command; if the air data is invalid the state is held and the safety layer applies its own fallback.
* Rule 3 now has a lamp rule. It acts only when a `lamp` device is passed and `rule3_settings.lamp.enabled` is true. ON (`dli_deficit`) when: inside the window, DLI so far is behind the pace of the crop target (tomato 14, cucumber 20), the latest PPFD is fresh and below `ppfd_on_below`, hours run today are below `max_hours_per_day`, and it is not too hot. OFF when: DLI target reached, window end, max hours, or temperature high (the lamp adds heat). The new argument `lamp_hours_today` is kept by the caller; unknown means no ON command.
* ALL lamp numbers are PROVISIONAL placeholders (window 05-21 h, max 6 h/day, ppfd_on_below 150). Replace them with the real lamp and photoperiod.
* Simulation 6: new scenario `low_light_day_lamp` (600 W, 150 umol/m2/s assumed). The executor applies Rule 3's OFF and lamp commands (dwell time, readback, health). Existing scenario results did not change.
* Integration (revision 9): `GreenhouseIntegration(..., has_lamp=True)` now drives the lamp: Rule 3 decides, the executor adds dwell time and readback health (`lamp_no_response` alert), a max continuous run time (`lamp_max_run_s`, default 8 h) and lamp OFF on link loss. `DeviceDriver.set_lamp(on)` is new; `readback()` returns `"lamp": {"on": bool}` when a lamp exists. The ESP32 firmware must also cap the lamp run time.

## Revision 10 (alignment with AgriSense_Rules_and_Simulation_Final.pdf)
* Rule 5: new optional `stage` and `setting` ("open_field"/"greenhouse") arguments (plan page 6 inputs). Recorded in `details`; guidance is unchanged. An unknown setting gives `insufficient_data`.
* Rule 1: `details["refs_outside_plan"]` lists the FAO 29 EC source, which is not in the plan's reference list.
* Rule 3: cucumber DLI results carry `dli["outside_plan_source"]` (MSU/Cornell are not in the plan's list).
* Still a deviation from the plan: simulation 6 uses a small lumped model and synthetic weather, not GreenLight/WUR (team decision).
