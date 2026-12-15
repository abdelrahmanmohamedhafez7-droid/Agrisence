# D58-D CP04 Integrated Transport Closeout Summary

**Scope:** Bounded software-simulation qualification of `F04_CP04_INTEGRATED_TRANSPORT_CLOSEOUT` executed strictly against the D57 qualified cold runtime (`/home/user/p1-runtime-d57`) and rebuilt Mosquitto `2.0.23` + `f04_identity_forward.so` broker (`/home/user/p1-broker-d57`), on isolated worktree `/tmp/d57-exec-wt`, with zero production source changes.

## 1. D58 Deliverables & Evidence Packet (`docs/M3/central_integration/evidence/f04/cp04-integrated-transport-closeout/`)

| Phase | Artifact | Result / Disposition |
|---|---|---|
| **Entry** | D57 12-check live runtime/broker verification + `A06` old-binding refusal | `12/12` live checks passed (`C13` `f6b3cdf7...`, `1,052` manifest payloads) |
| **D58-A** | `tests/f04_a06_binding.py`, `04_D58_EXACT_D57_A06_REBIND.md`, `junit-d58-a06-rebind-verified.xml` (`0d3e587f`) | `10/10` A06 tests passed (`47.49s`) on exact D57 runtime & broker |
| **D58-B** | `tests/test_f03_cp03_connected.py` (`_vent_clock` docstring), `tests/test_f04_d58_camera_and_vent_scope.py`, `05_D58_CAMERA_AND_VENTILATION_SCOPE.md`, `junit-d58-camera-vent-scope.xml` (`6d33ed73`) | `20/20` camera/vent tests passed (`40.27s`) + `8/8` (`92` deselected) F03 vent/window controls (`1.12s`); `capture_status` refusal & day/night vent scope proven |
| **D58-C** | `tests/test_f04_d58_cp04_integrated_campaign.py`, `06_D58_CP04_INTEGRATED_CAMPAIGN_REPORT.md`, `junit-d58-cp04-integrated-campaign.xml`, `junit-d58-cp04-security-transport.xml`, `junit-d58-cp04-ttl-supervised.xml`, `junit-d58-regression-f02-f03-m3.xml` | `3/3` integrated campaigns passed (`186.82s`); `140/140` + `25/25` = `165/165` existing CP04 suites passed; `6,600/6,615` F02/F03/M3 regression passed (`167/168` F03 w/ 1 skip, `41/41` `test_f02_b4_ingest.py` standalone, `0` D58 regressions) |
| **D58-D** | `07_D58_CP04_CLOSEOUT_READINESS_REGISTER.json`, `08_D58_CP04_CLOSEOUT_SUMMARY.md` | CP04 A–K readiness updated cleanly with all preserved residuals explicit |

## 2. Preserved Governance & Residual Boundaries (Unchanged, Never Weakened)

- `F04_CP03_ACCEPTED = TRUE` (`BOUNDED_SOFTWARE_SIMULATION`)
- `F04_ACCEPTED = PENDING_GENERAL_CENTRAL_DECISION` (technical CP04 qualification packet is complete; formal acceptance remains General Central's decision)
- `F05_ACCEPTED = FALSE`
- `CENTRAL_PROMOTION = DEFERRED`
- `P1_TO_P8 = 8_OF_8_BOUNDED`
- `P5_SHARED = 6_OF_6_ACCEPTED_BOUNDED`, `P5_ACTUAL_IMPORT = PENDING`
- `A6_INT_01 = OPEN`
- `B23_SPECIFIC_NEGATIVE_CAUSE = NOT_ESTABLISHED`
- `A5_R1_Q02 = NOT_CLAIMED`
- `OWNER_ACCOUNTING_COST_RESIDUAL = MEASURED_OPEN`
- `CONNECTED_CAPTURE_ADMISSION = UNSUPPORTED_G03_CLEANLY_REFUSED`
- `C4-2` ventilation policy boundary: zero production threshold or interlock mutations.
