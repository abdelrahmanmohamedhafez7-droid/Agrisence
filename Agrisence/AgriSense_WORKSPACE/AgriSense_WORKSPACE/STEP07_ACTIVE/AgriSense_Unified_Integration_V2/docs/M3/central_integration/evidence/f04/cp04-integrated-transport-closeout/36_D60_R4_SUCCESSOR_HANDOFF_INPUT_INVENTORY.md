# D60-R4 Successor Handoff Input Inventory (§13)

- **Decision Authority:** `F05_D60_R4A_CONTINUOUS_RECOVERY_01` / **DIRECTIVE 60-R4**
- **Checkpoint:** `F05_IOT_INTEGRATION_GATE` (`F04_PRIOR_ACCEPTANCE=PRESERVED`, `F05_ACCEPTED=FALSE`, `CENTRAL_PROMOTION=DEFERRED`, `SUCCESSOR_ACTIVATION=NOT_YET`)
- **Branch:** `arena/803721a2-agrisence`

## 1. Qualified D60-R4A Runtime & Exact A06 Binding

| Artifact / Prefix | Identity / SHA-256 | Notes |
| --- | --- | --- |
| P1 Runtime (`C13`) | `1d3207178a95280b40c31096c029d9d68eb3dd9364a0b302509d5b66e659d2a0` | `/home/user/p1-runtime-d60r4a`, `/home/user/p1-broker-d60r4a`, `/home/user/p1-evidence-d60r4a` from `f2b79f45...`, `1,052` payloads byte-verified in `d60r4a-p1-r7f-export/` (`28_D60_R4A_EXACT_REPLACEMENT_TUPLE.json`) |
| Exact A06 Binding | `tests/f04_a06_binding.py` (`542a1086b764ca6cd03663bb35f56fe1ac61a9351387291c6ee39962d7c3ef11`) | `10/10 PASSED` (`junit-d60r4a-a06-rebind.xml`, `29_D60_R4A_EXACT_A06_REBIND.md`) |
| Clock / STOP Repair | `iot/f03_contracts.py` (`2bec8ce4...` / `68599714...`), `services/pump_simulation.py` (`c6fa63cf...` / `594a9914...`) | `18/18` `CLOCK01`–`CLOCK12` (`junit-d60r4-clock-discriminators-corrected.xml`), `5/5` `F05` (`microsecond=0` & `123456`, `junit-d60r4-f05-integrated-campaign.xml`) |
| Unmodified Core Subjects | `iot/f04_domain_reconciliation.py` (`386de343...`), `services/persistence.py` (`379dfaaf...`), `iot/f01_contracts.py` (`2798037d...`), `iot/f02c_read.py` (`cba5597b...`) | Preserved byte-identical |

## 2. Preserved Flutter & Embedded Handoff Inputs (Verified Unmodified)

| Path | SHA-256 | Role |
| --- | --- | --- |
| `docs_disease/FLUTTER_HANDOFF.md` | `f930f8d7cfa704ccb7dcadd54b4390a0e42e61be136bdbbe22c245d50d778346` | Flutter UI / disease API handoff |
| `docs/M3/M3_A_EMBEDDED_CONTROL_ARCHITECTURE.md` | `0025c64a4427826a00f2a9fee86cece6f679337eeb2ca8f754128fdfef22749a` | Embedded architecture baseline |
| `docs/M3/M3_F_F01_E2_B_CONTRACT_HANDOFF_EVIDENCE.md` | `5b57da17ea0d80865d2c28f3a36a65913da5a3c2538e60f8f5e3dab9b6d2bff8` | F01 E2B handoff |
| `docs/M3/central_integration/evidence/cp01-a/CP01-B-HANDOFF.md` | `6c91c16170e188721c8dd2a4ffa8cd67fc00553515bc8ac8d1dcc11ef6b15a8c` | CP01-B central integration handoff |
| `docs/M3/central_integration/evidence/cp01-a/s3-proof-handoff.json` | `007ce8b4c3b41317f7a5ae8dae146fb10b38ae8de90122438374123853c91b38` | S3 proof handoff manifest |
| `tests/fixtures/f01_e2r1/positive.json` | `116edfbb4aa10d2082e6faf486c20b68cd4aea55565a1cf6a0b9b1e82d12ce48` | `17` canonical protocol vector groups (`552/552` F01 conformance pass) |
| `16_D60_F05_EMBEDDED_PROTOCOL_SUPPLEMENT.md` | `04314a150ce681ea0b96c24a1dc7afa730f7eddc21d3f374e6990a6c71473f80` | Authoritative embedded protocol supplement |

## 3. D60-R4 Closeout Artifacts & Central Review Items

- **CP01-A (`d0237085...`):** `27_D60_R4A_P1_RUNTIME_RECOVERY.md`, `28_D60_R4A_EXACT_REPLACEMENT_TUPLE.json`, `d60r4a-p1-r7f-export/` (`1,052` payload files + manifest + verification).
- **CP01-B (`d60b0a04...`):** `29_D60_R4A_EXACT_A06_REBIND.md`, `junit-d60r4a-a06-rebind.xml` (`10/10`).
- **CP02-A (`e44603bf...`):** `30_D60_R4_CLOCK_CAUSAL_BASELINE.md`, `junit-d60r4-f05-04-whole-second-baseline-failure.xml` (`0/1`), `junit-d60r4-clock-discriminators-baseline-failure.xml` (`6/18`), `tests/test_f04_d60_r4_clock_discriminators.py`.
- **CP02-B (`4c17c1a4...`):** `31_D60_R4_CLOCK_CORRECTION_AND_DISCRIMINATORS.md`, `junit-d60r4-clock-discriminators-corrected.xml` (`18/18`).
- **CP03 (`e14e85a8...`):** `32_D60_R4_F05_WHOLE_AND_FRACTIONAL_CAMPAIGN.md`, `junit-d60r4-f05-integrated-campaign.xml` (`5/5`: `microsecond=0` + `123456`).
- **CP04 (`33a49dea...`):** `33_D60_R4_IMPACT_REQUALIFICATION_AND_OBLIGATIONS.md` + `17` `junit-d60r4-*.xml` receipts.
- **CP05:** `34_D60_R4_EMBEDDED_CONFORMANCE_REAL_MODELS_AND_NONPASS_RECONCILIATION.md`, `35_D60_R4_FINAL_F05_QUALIFICATION_CANDIDATE.json`, `36_D60_R4_SUCCESSOR_HANDOFF_INPUT_INVENTORY.md`, `junit-d60r4-m3-real-models.xml` (`34/34`), `junit-d60r4-f01-conformance.xml` (`552/552`).
- **Open Central Review Dispositions:** `iot/f03_clock.py:102` SQLite text `<=` sub-second advance scope expansion; `tests/test_f04_reuse_predicates.py` A5 pin update for `iot/f03_contracts.py`; `D36` runtime prefix delta; `R25` (`6/19`); `B07-R14` (`14` vs `12` module inventory).
