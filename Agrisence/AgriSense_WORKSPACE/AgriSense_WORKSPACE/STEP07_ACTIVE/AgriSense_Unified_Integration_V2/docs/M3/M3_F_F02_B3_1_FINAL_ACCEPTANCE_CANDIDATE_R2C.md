# R2-C acceptance disposition — NOT READY

This document is a partial progress handoff, **not** a bounded B3.1 acceptance candidate. See `M3_F_F02_B3_1_R2_C_INTEGRATION_CLOSURE_EVIDENCE.md` for executable evidence, exact open reproduction and regression commands. Existing NOT READY evidence is preserved.

| Item | Current bounded disposition |
|---|---|
| SM-01 | Partial: source evidence and quality in strict paths; legacy helpers and broad integration remain non-authoritative. |
| SM-02 | Bounded FAO and frozen Rule 3 reference; applicability/science and model use still require review. |
| SM-03 | Bounded pinned profiles and lifecycle; no production signing, anti-rollback or physical validation. |
| SM-04 | Offline independent switches; uncommissioned, no trusted capture or actuation. |
| SM-05 | Partial typed units and boundaries; full integration-level consistency open. |
| SM-R01 | Structured source evidence; trusted current VPD slice only. |
| SM-R02 | Indexed history in reference results; other offline histories caller-forgeable. |
| SM-R03 | Bounded pinned authority/history; no production authority. |
| SM-R04 | Bounded light reference; integrated light derivation pending. |
| SM-R05 | Current managed FAO/Rule 3 VPD slice; trusted provider and scope required. |
| SM-R06 | Bounded offline DLI; trusted captured history missing. |
| SM-R07 | Offline parameterized arithmetic; trusted circuit/run/counter/switch contexts missing. |
| SM-R08 | Registry normalization and profile-authorized offline dispatcher; trusted full integration missing. |
| SM-R09 | Partial: reference fit has typed checks, not authenticated instruments or trusted calibration scope. |
| SM-R10 | Partial: offline flow-run description is caller-constructible. |
| SM-R11 | Partial: counter classification and continuity are not trusted history. |
| SM-R12 | Open: offline MQ divider provenance is forgeable; exact reproduction in R2-C evidence. |
| SM-R13 | Partial: result/history invariants not complete; offline inputs are untrusted. |
| PA-01 | Bounded current fixture-clock policy; not a freshness or replay policy. |
| PA-02 | Bounded immutable channel identity guard retained. |
| PA-03 | Partial: frozen current VPD envelope only, not unified family-wide evidence. |
| RC-01 | Addressed at profile dispatcher role type boundary; adversarial cases tested. |
| RC-02 | Addressed: strictly positive DLI coverage at admission and execution. |

Sixteen identities: managed normalization covers `exact_units`, `bme280_driver_compensated_input`, `modbus_affine`, `bh1750_counts`; current managed integration additionally covers `fao56_instantaneous_air_vpd` and `rule3_air_vpd_diagnostic`; pinned offline reference only covers `linear_calibration`, `lux_ppfd_estimate`, `lux_irradiance_estimate`, `dli_civil_day_trapezoid`, `mq135_load_divider`, `mq135_gas_log_fit`, `same_boot_counter_delta`, `pulse_volume`, `pulse_flow`, `independent_float_switches`. The detailed formula/profile/test matrix remains in `config/sensor_reference_profiles/f02-b3-1-r2bc-transformation-coverage-v1.json`.

Physical calibration, model compatibility, production device authentication, durable ingestion/replay and physical actuation are separately pending or unauthorized. Results are never model eligible. See the evidence for the remaining software tasks; do not accept B3.1 yet.
