# D60-R4 CP05 — Embedded Protocol Conformance, Real Models (Native GL), and 20-Nonpass Reconciliation

- **Decision Authority:** `F05_D60_R4A_CONTINUOUS_RECOVERY_01` / **DIRECTIVE 60-R4** (`§§9-10, 12`)
- **Branch:** `arena/803721a2-agrisence`
- **Runtime:** `/home/user/p1-runtime-d60r4a`, `/home/user/p1-broker-d60r4a`, `/home/user/p1-evidence-d60r4a` (`C13=1d3207178a95280b40c31096c029d9d68eb3dd9364a0b302509d5b66e659d2a0`)

## 1. §9 P5 Six Shared Obligations Reconciliation

1. **`P5_NO_PRODUCTION_RUNTIME`:** `BOUNDED_SOFTWARE_SIMULATION_NO_PHYSICAL_HARDWARE`; zero physical actuation or production device execution performed.
2. **`P5_REAL_MODELS_GL`:** Re-executed live on `d60r4a` runtime (`/home/user/p1-runtime-d60r4a/deps/lib64` native GL/EGL/GLX): `tests/test_m3_b_real_models.py` + `tests/test_m3_b_multipart_rule5.py` -> **`34 / 34 PASSED`** (`junit-d60r4-m3-real-models.xml`, `sha256=cbc1f3c8465e66a620ce34b9bdd09d36d1923ae2ca43648d1bb9245ab8a7dbd4`, `16.93s`).
3. **`P5_CONFORMANCE_EMBEDDED`:**
   - Frozen `iot/f01_contracts.py` untouched (`blob=33b3d6330de56f6df14e97790a25e30c21a0f45f`, `sha256=2798037d7aad2626723f629da272a2e69f1ff33de180b95a8661a8f9b0a58452`).
   - `tests/fixtures/f01_e2r1/positive.json` untouched (`sha256=116edfbb4aa10d2082e6faf486c20b68cd4aea55565a1cf6a0b9b1e82d12ce48`, `17` canonical protocol vector groups).
   - Live F01 conformance (`test_f01_d2_contracts.py`, `test_f01_e2a_contracts.py`, `test_f01_e2b_artifacts.py`, `test_f01_e2r1_contracts.py`, `test_f04_d38_frozen_f01_boundary.py`) -> **`552 / 552 PASSED`** (`junit-d60r4-f01-conformance.xml`, `sha256=6d83acc7fc2e4cd72ef795def1023d49c52266a7df5ec0b2ee64aeef5a73ecc9`, `4.54s`).
   - Connected F05 MQTT TLS 1.3 mTLS campaign -> **`5 / 5 PASSED`** (`junit-d60r4-f05-integrated-campaign.xml`, `sha256=a55d3e68c82b8b53830010f29b10c841957a1d6933e70d99587bc88326ca36af`, including `microsecond=0` and `microsecond=123456`).
4. **`P5_TARGET_LANGUAGE_PENDING`:** `TARGET_LANGUAGE_INTEROPERABILITY=PENDING` preserved (`16_D60_F05_EMBEDDED_PROTOCOL_SUPPLEMENT.md` `04314a15...` unchanged).
5. **`P5_PHYSICAL_QUALIFICATION_PENDING`:** `PHYSICAL_DEVICE_QUALIFICATION=PENDING` preserved (`0` hardware fieldbus/GPIO/RF drivers).
6. **`P5_GOVERNANCE_GATES_PRESERVED`:** `A6_INT_01`, `B23`, `A5_R1_Q02`, `OWNER_ACCOUNTING_COST_RESIDUAL`, `P1_TO_P8=8_OF_8_BOUNDED`, `P5`, `C4_2_NIGHT_POLICY`, `RT02`, `A2`, `A4`, `A7` all preserved (`F04_PRIOR_ACCEPTANCE=PRESERVED`, `F05_ACCEPTED=FALSE`, `CENTRAL_PROMOTION=DEFERRED`, `SUCCESSOR_ACTIVATION=NOT_YET`).

## 2. §12 Exact Reconciliation of All 20 D60-R3 Original Nonpass Unique Nodes

Across the `9,427` unique nodes manifested in `22_D60_R3_COLLECTED_NODE_MANIFEST.json`, all `20` initial D60-R3 nonpasses (`18` failed + `2` skipped) are accounted for against D60-R4 live verification:

| Category | D60-R3 Nonpass Count | D60-R4 Live Verification & Receipt | D60-R4 Disposition |
| --- | ---: | --- | --- |
| `R25` (`test_f02_b3_2_s3_r25_global_inventory.py`) | 6 | `13/19` (`6` failed, `junit-d60r4-r25-global-inventory.xml`) | Preserved `OPEN_BOUNDED_REQUIREMENT` |
| `D38` (`test_f04_d38_qos_repeated.py`) | 4 | `11/15` (`4` failed `DID NOT RAISE AssertionError`, `junit-d60r4-d38-qos-repeated.xml`) | Preserved intentional negative QoS `DUP` probes |
| `D36` (`test_f04_d36_canonical_environment.py`) | 1 | `0/1` (`junit-d60r4-d36-canonical-env.xml`, `d60r4a` vs `f2b79f45`) | Preserved `OPEN_D60R4A_PATH_DELTA` |
| `B07-R14` (`test_f03_b07_matrix.py`) | 1 | `16/17` (`junit-d60r4-f03-b07-matrix.xml`) + live AST/regex scan across all `14` `iot/f03_*.py` | Bounded OpenSSL Ed25519 `memfd_create`/`subprocess.run` proof preserved |
| `tests/test_persistence.py` (30-day retention) | 1 | **`6/6 PASSED`** (`junit-d60r4-test-persistence.xml`) + live 29d/31d retention boundary check (`r29=0`, `r31=1`) | **CLEARED** |
| `test_f02_b3_2_database_isolation.py` (`-p pytest_db_isolation`) | 4 | **`8/8 PASSED`** (`junit-d60r4-f02-db-isolation-plugin.xml`) | **CLEARED** |
| `B4` ingest (`test_repository_database_is_never_created_by_ingress`) | 1 | **`41/41 PASSED`** (`junit-d60r4-f02-b4-ingest.xml`) in clean isolated checkout with no repo DB | **CLEARED** |
| `F03 CP03 Entry` (`test_A06_accepted_f02c_source_is_unchanged`) | 1 (skip) | **`68/68 PASSED, 0 skipped`** (`junit-d60r4-f03-cp03-entry.xml`) with `fee52a1a` reachable | **CLEARED** |
| `Missing Ultralytics` (`test_missing_ultralytics_never_silent_classifier_fallback`) | 1 (skip) | **`1/1 PASSED, 0 skipped`** (`junit-d60r4-missing-ultralytics-refusal.xml`) in isolated `ultralytics`-free venv | **CLEARED** |
| **Total Reconciled** | **20** | **`8` cleared (`0` skips remaining), `12` preserved non-blocking governance/negative/delta items** | **100% Reconciled (`0` unexpected failures)** |

## 3. Preserved Central-Scope & Governance Pin Findings

1. **`iot/f03_clock.py:102` SQLite Text `<=` Sub-Second Advance Defect (Out of Initial Production Scope):**
   - When `trusted_high_water_utc` is `'2026-12-11T12:00:08Z'` and `f03_clock.admit(..., '2026-12-11T12:00:08.500000Z', ...)` executes, Python `compare_instants` now passes (`+1`), **but** SQL `AND (trusted_high_water_utc IS NULL OR trusted_high_water_utc <= ?)` evaluates `'2026-12-11T12:00:08Z' <= '2026-12-11T12:00:08.500000Z'` as `0` (`'Z'` > `'.'`), silently leaving `trusted_high_water_utc` at `'2026-12-11T12:00:08Z'`.
   - Per §4, `iot/f03_clock.py` was NOT modified without explicit Central scope expansion; preserved for Central disposition.
2. **`tests/test_f04_reuse_predicates.py` A5 Anchor Pin Tripwire (`2` Failures):**
   - `test_a5_relevant_blobs_are_unchanged_by_cp02` and `test_a5_basis_is_amended_only_where_cp03_d1_was_authorized` fail strictly on `iot/f03_contracts.py` changing from `7276cc8e6e02c01c830c9f0b876b2679d9dd6794` to `2bec8ce4bc837b0aeeb58df3c9e477825e42a2b3` (`junit-d60r4-impact-a5-reuse-predicates.xml`, `8/10`). All other A5 anchors & D55 amended pins match verbatim; tripwire preserved untouched for Central A5 pin governance.

## 4. Protected Reference, Database, and Workspace Cleanliness Check

- `/home/user/Agrisence` untouched at `a3d19838a21d3171170545d561fcf727a41a894f` (`146` historical dirty paths preserved).
- Protected remote branches untouched: `main=d80f903eb4d980c8e21d64447c31fc904f860a86`, `arena/b7904c38-agrisence=3649cc69e16ecd49d80ca08a0bf806738a1f888f`, `parallel/p1-runtime-recovery=ad830a796473485dc0ca9c15db4dd8ba842e5fb4`.
- Protected fixtures untouched: `data/AGRIDATA.xlsx` (`d3c24840...`), `vent_legacy_v1_awaiting.sqlite3` (`616c93ac...`), `vent_legacy_v1_moving.sqlite3` (`fe362152...`).
- Cleanliness: `PYCACHE_COUNT=0`, `STRAY_MOSQUITTO=0`.
