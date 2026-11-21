# AgriSense AI — Remaining Gaps and Dependencies (Gate05 Owner Review)

Date: 2026-11-20

## A. Not production-ready (by design, not by omission)

1. **Agronomic verification.** Zero of 18 crops are agronomically verified:
   `reference_registry` is 40 entries, all unverified; all pH/EC/moisture/temperature
  /weather/environmental thresholds are `provisional_unverified` research estimates.
   Required before any production planting decision: per-crop local lab soil assays,
   a calibrated agronomist review, and a documented verification event per threshold.

2. **Irrigation is blocked.** The only configured threshold channel is
   `peat_perlite` / `capacitive_calibrated`, marked `provisional_unverified`.
   Rule 4 returns `blocked_unverified_threshold` by design. Before enabling:
   agronomist-confirmed thresholds + sensor calibration records + explicit evidence
   fields (`sensor_model`, `calibration_record`, `conditions`).

3. **Weather is a snapshot screen, not a forecast.** Open-field weather is evaluated
   as an advisory single-reading criterion. Forecasts/seasonal correlations are NOT
   computed or claimed. No rainfall, humidity, frost-risk or seasonal suitability
   scoring exists.

4. **Greenhouse external weather** is advisory only and is never substituted for the
   internal sensor readings. No external aerodynamic/leaf-temperature VPD targeting.

5. **Disease (Rule 5) unchanged.** Disease models (cucumber/tomato) and guidance v1.6
   remain the V1.5 outputs. Rule 5 is unchanged by this session, by design and by
   the goal of not re-training. No new disease species or guidance is claimed.

6. **ESP32/hardware is not commissioned.** `DisabledESP32Adapter` is the production
   default; `SimulatedESP32Adapter` exists for offline testing only and is not wired
   into any actuator path. No pump/fan/heater is controlled.

7. **ML inference is not run on preplanting.** Pre-planting does not load models;
   it is a structural advisory path. Disease image inference happens only in
   monitor scenario with an uploaded leaf image.

8. **No persistence of preplanting history** beyond SQLite irrigation state and
   light-sample storage. The V2 preplanting assessment is ephemeral.

## B. Known gaps (honest, actionable)

1. `rule2` lifecycle: the comprehensive engine is registered as a reviewed plugin
   `rule2_comprehensive_v2`. Rollback is intact (`previous_active.rule2 ==
   team_v1_2_4`). All data updates remain subject to `services.core_component_registry`.
2. `config/profiles_dynamic_draft.json` schema is `research_supported_draft` (schema_version 2.0.0).
3. Some new crops lack measured `environmental_requirements` gaps for greenhouse
   (e.g., wheat/maize/potato/grapes/citrus/mango/guava/date_palm/faba_bean only have
   open_field) — expected and documented in their metadata.
4. The `outdoor_weather_screening.json` triggers for crops 3..18 are derived from the
   same research summaries as the profiles (not from separate field studies).
5. Tests remain 394/394 green; no coverage thresholds are enforced (by design;
   reports remain advisory).

## C. External dependencies

- E2B sandbox: 394 tests pass on Linux (Python 3.11.2). Windows runbook is in
  `LOCAL_SETUP_AND_RUNBOOK.md`.
- No network access required for the API through the test suite (local images only).
- No production deployment artifacts (systemd/Docker) are part of this release.

## D. Authorization stated explicitly

This package does NOT authorize a production deploy, live actuation, or
agronomic clearance. It is a review package for the human owner.
