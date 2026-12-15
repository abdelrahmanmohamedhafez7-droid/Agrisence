# Directive 55 — Bounded A5 & M3-E Amendments, P5 6/6 Obligation Closure, Historical Matrix Reconciliation & Final CP03 Qualification Candidate

`CHECKPOINT=F04_CP03_OWNER_AUTHORIZATION_IMPLEMENTATION`  
`CENTRAL_PROMOTION=DEFERRED`  
`CP03_FINAL_ACCEPTANCE=OPEN_PENDING_CENTRAL_DECISION`  
`BRANCH=arena/803721a2-agrisence`

---

## 1. Exact Bounded A5 Pin Amendment (`F04_D55_A5_EXACT_BOUNDED_PIN_AMENDMENT_01` — Section 5)

### 1.1 Accepted Git Lineage Audit for the 6 Authorized F03 Modules

Every blob in `A5_CP03_D55_AMENDED_PINS` was verified against accepted F04 CP03 git history on `arena/803721a2-agrisence` and backed by passing behavioral qualification (no broad prefix acceptance, no auto-repinning, no production source edits):

| Authorized Module | Historical CP02 / D1 / OE Pin | D55 Exact Full 40-Char SHA-1 Pin | Accepted Commit Lineage (Historical Pin -> Current) |
|---|---|---|---|
| `iot/f03_connected.py` | `4c990707` (CP02) -> `c44be6a1` (D1) | `7635843784afdfe6e356321f6823dcfc5f469512` | `9ac8641` -> `1c1d027` (CP03 connected authority, stop handoff, F03/F04 recovery semantics) |
| `iot/f03_inbox.py` | `39b86c5a` (CP02) -> `e646949b` (OE) | `5eb034d20dc2afdd9809b364055db190e5cc7adf` | `2637485` -> `9061da5` (CP03 receipt admission & provenance durability) |
| `iot/f03_schema.py` | `e3852d62` (CP02) -> `519901fc` (D1) | `63bf999b60a0ee34043c626dca95774a39a0b4ee` | `c69dc23` -> `9024641` (D44/D45/D52 ownership flock, interlock & coupled recovery guard) |
| `iot/f03_wire.py` | `3e0a4a33` (CP02) | `254a0a96407add4b077b06fe4e01ca8cff20b621` | `020c6df` (CP03 canonical F01 v3 wire serialization & validation) |
| `iot/f03_ledger.py` | `c7f87495` (CP02) | `56148f146bd7d3265cac2bb8f51eaf7b5885f69c` | `da407b7` -> `c69dc23` (CP03 durable command/receipt ledger + ownership binding) |
| `iot/f03_outbox.py` | `4b8340b9` (CP02) | `a297c66a00dbf0137d5749da6574745f1cfafae5` | `9261243` -> `b4c57a8` (CP03 possible-send reservation & durable delivery state conservation) |

### 1.2 Protected Unchanged Anchors (`A5_PROTECTED_UNCHANGED_ANCHORS` — 4/4 Byte-Identical)

| Protected Module | Exact Full 40-Char SHA-1 Pin | Status |
|---|---|---|
| `iot/f01_contracts.py` | `33b3d6330de56f6df14e97790a25e30c21a0f45f` | **BYTE-IDENTICAL / UNTOUCHED** |
| `iot/f02_ingest.py` | `8d42790ced6b202bf4705d02aaa2d951c66239d1` | **BYTE-IDENTICAL / UNTOUCHED** |
| `iot/f02_sessions.py` | `bcead1bf72989914e2ec3cb73ac03e0d02223b6f` | **BYTE-IDENTICAL / UNTOUCHED** |
| `iot/f03_contracts.py` | `7276cc8e6e02c01c830c9f0b876b2679d9dd6794` | **BYTE-IDENTICAL / UNTOUCHED** |

### 1.3 Amendment Implementation, Causal Controls & Verification

- Amended `tests/test_f04_reuse_predicates.py` (prior blob `53221ab6...`):
  - Preserved all historical pin dictionaries verbatim (`CP02_A5_PROTECTED_BLOBS`, `CP03_D1_AMENDED_BLOBS`, `CP03_OE_AMENDED_BLOBS`) without deleting or overwriting historical records.
  - Added exact full-40-character SHA-1 maps `A5_PROTECTED_UNCHANGED_ANCHORS` (4 files) and `A5_CP03_D55_AMENDED_PINS` (6 files).
  - Added 3 causal & historical discriminator tests:
    1. `test_a5_d55_causal_discriminator_rejects_unauthorized_drift_outside_amended_set` (proves 1-byte drift on any protected anchor fails closed).
    2. `test_a5_d55_causal_discriminator_rejects_drift_inside_amended_set` (proves 1-byte drift on any of the 6 amended F03 modules fails closed).
    3. `test_a5_d55_historical_pins_remain_preserved_and_non_conflated` (proves historical CP02/D1/OE maps stay distinct and non-conflated with D55 pins).
  - Preserved all A5 applicability boundaries, frozen ledger schema check, and A6 tripwires (`test_cp02_new_modules_consume_no_a6_mechanism`, `test_the_a06_file_is_not_cited_as_a6_evidence_in_cp02`, `test_preserved_a6_facts_are_still_stated_where_they_belong`).
- **Execution Receipt:** `junit-d55-a5-amendment-verified.xml` -> **`10 passed, 0 failed, 0 skipped`** (`0.26s`).
- **Preserved Pre-Amendment Failure Receipt:** `junit-d54d-p5-shared-initial.xml` preserved byte-for-byte unchanged.
- **Boundary Statement:** Passing A5 pin identity matching proves exact source identity integrity for CP03; it does **not** claim Central governance acceptance of the standalone `A5_R1_Q02` lane.

---

## 2. M3-E Additive Schema Amendment (`F04_D55_M3E_ADDITIVE_SCHEMA_AMENDMENT_01` — Section 6)

- Amended `tests/test_m3_e_vent_cp03cb_review.py` (prior blob `77b07b25...`) while keeping `services/persistence.py` **UNTOUCHED** (`2a8e6fbb61f18bd0d2e0c2edc4f96f9406a44c09`):
  - Exact allowlist of the **8 permitted additive F04 pump tables** (`AUTHORIZED_F04_ADDITIVE_PUMP_TABLES`):
    1. `pump_stop_authorizations`
    2. `pump_stop_publication_consumptions`
    3. `pump_stop_receipt_provenance`
    4. `pump_stop_receipt_correlations`
    5. `pump_stop_measurement_receipts`
    6. `pump_stop_measurement_confirmations`
    7. `pump_stop_confirmation_audits`
    8. `pump_stop_accounting_debits`
  - Enforced **all 8 required assertions** in `test_b_r3_concurrent_store_initialization_is_safe_and_preserves_history`:
    1. Every worker thread joins cleanly (`not thread.is_alive()`) with zero exceptions (`errors == []`).
    2. Exact preservation of all 4 original M3-D pump tables (`pump_simulation_operations`, `pump_simulation_events`, `pump_simulation_reservations`, `pump_simulation_accounting`).
    3. Zero unauthorized / unexpected `pump_%` tables outside the exact 4 original + 8 permitted additive set.
    4. Exact 0-row initialization of all 8 additive F04 tables on concurrent migration of legacy v1/M3-D database.
    5. Exact row-for-row conservation of pre-existing pump operation, event, reservation, and accounting rows (no row loss, no silent overwrite, no mutation).
    6. Exact vent schema version upgrade and vent history conservation.
    7. Clean post-migration `GreenhouseStore` reopen & readback consistency.
    8. Explicit negative causal discriminator (`test_b_r3_d55_negative_discriminator_rejects_unexpected_pump_table_or_lost_history`) proving 3 narrow failure modes fail closed: (a) an unexpected `pump_*` table outside the exact 8-table allowlist, (b) a non-zero spurious row inside an additive F04 table on legacy migration, and (c) loss/corruption of an original M3-D pump row.
- **Full Standalone M3-E Execution Receipt:** `junit-d55-m3e-full-suite-verified.xml` -> **`23 passed, 0 failed, 0 skipped`** (`2.02s`, covering all 22 original standalone M3-E nodes + 1 new 3-case negative causal discriminator).
- **Explicit Distinction Recorded:** The earlier 18-test combined `junit-d54d-p5-shared-initial.xml` receipt was only a combined P5 shared-obligation slice (7 A5 + 10 A6 + 1 M3-E node), **not** a full standalone M3-E suite; full standalone 23/23 M3-E verification is recorded in `junit-d55-m3e-full-suite-verified.xml` and jointly with A5/A6 in `junit-d55-p5-obligations-verified.xml` (`43 passed, 0 failed, 0 skipped`).
- **Preserved Failure Receipt:** `junit-d54d-p5-shared-initial.xml` preserved byte-for-byte unchanged.

---

## 3. P5 6/6 Shared Obligations Closure & Exact `A6_INT_01` Disposition (Section 7)

**Parallel Lane Boundary (Preserved Untouched):**
- **P5 official ref preserved:** `5cc059968237dd4ef87b4fdd90746bef876bad7e` (not reopened, not advanced, not merged).
- **P6 (`d14cd7a4...`), P7 (`dbad70eb...`), P8 (`566f06ab...`):** bounded and untouched; none of P1–P8 imported or merged during CP03 closure.
- **`B23_SPECIFIC_NEGATIVE_CAUSE = NOT_ESTABLISHED`:** preserved unchanged (`ACTUAL_WORKER_ENTRY_REFUSAL = OWNERSHIP_GATE`).

### 3.1 P5 6/6 Transferred Obligations Table

Verified live on the surviving qualified D53 runtime (`Python 3.12.12`, `OpenSSL 3.0.20`, `SQLite 3.50.4`, `Mosquitto 2.0.23`, `f04_identity_forward.so`, `paho-mqtt 2.1.0`) in **`junit-d55-p5-obligations-verified.xml` (`43 passed, 0 failed, 0 skipped`, `8.06s`)**:

| # | P5 Transferred Obligation | Target Test Node(s) | Live D55 Receipt | P5 Obligation Status |
|---|---|---|---|---|
| 1 | A6 Broker Connection Open/Close Conservation | `tests/test_f04_a5_a6_discharge.py::test_A6_1_connection_open_accounting_comes_from_the_broker_not_the_test` | `junit-d55-p5-obligations-verified.xml` (also `junit-d54d-a6-discharge-verified.xml` `fded8205...`) | **`CLOSED_LIVE`** |
| 2 | A6 Broker Delivery Attestation Completeness | `tests/test_f04_a5_a6_discharge.py::test_A6_2_attestation_completeness_every_delivery_carries_an_attestation` | `junit-d55-p5-obligations-verified.xml` (also `junit-d54d-a6-discharge-verified.xml`) | **`CLOSED_LIVE`** |
| 3 | A6 Parent/Child Broker Population Conservation | `tests/test_f04_a5_a6_discharge.py::test_A6_4_parent_child_population_conservation_is_read_from_the_journal` | `junit-d55-p5-obligations-verified.xml` (also `junit-d54d-a6-discharge-verified.xml`) | **`CLOSED_LIVE`** |
| 4 | A5 CP02 Protected Anchor Integrity (`F01/F02/F03_contracts`) | `tests/test_f04_reuse_predicates.py::test_a5_relevant_blobs_are_unchanged_by_cp02` (+ D55 causal drift tests) | `junit-d55-a5-amendment-verified.xml`, `junit-d55-p5-obligations-verified.xml` | **`CLOSED_UNDER_D55_AMENDMENT`** |
| 5 | A5 Exact Bounded CP03 F03 Pin Basis (6 Authorized Blobs) | `tests/test_f04_reuse_predicates.py::test_a5_basis_is_amended_only_where_cp03_d1_was_authorized` (+ D55 causal & historical tests) | `junit-d55-a5-amendment-verified.xml`, `junit-d55-p5-obligations-verified.xml` | **`CLOSED_UNDER_D55_AMENDMENT`** |
| 6 | M3-E Concurrent `GreenhouseStore` Init & Additive Schema Conservation | `tests/test_m3_e_vent_cp03cb_review.py::test_b_r3_concurrent_store_initialization_is_safe_and_preserves_history` (+ full 23-node standalone suite & 3-case negative control) | `junit-d55-m3e-full-suite-verified.xml`, `junit-d55-p5-obligations-verified.xml` | **`CLOSED_UNDER_D55_AMENDMENT`** |

### 3.2 Exact `A6_INT_01` Applicability & Non-Overclosure Disposition

- **`A6_INT_01_STRICT_RECONCILIATION_BEFORE_REUSE` Disposition:** **`OPEN_BLOCKING_APPLICABLE_REUSE`** (NOT closed!).
- **Why `A6_INT_01` is NOT closed by P5's 3 passing A6 controls:** As explicitly documented in `cp02-secure-broker/05_A5_A6_DISPOSITION.md` and `tests/test_f04_a5_a6_discharge.py:194–215`, `test_A6_1`, `test_A6_2`, and `test_A6_4` discharge *broker-journal connection & delivery-attestation conservation* (and fail-closed detection of broker connection leaks). They do **not** establish full `A6_INT_01` strict reconciliation of *managed SQLite open calls* against authoritative attestations, nor do they resolve the historical `B23_SPECIFIC_NEGATIVE_CAUSE` worker-entry residual (`NOT_ESTABLISHED`).
- **Exact Applicability to F04 CP03:** `A6_INT_01` blocks **any downstream checkpoint or reuse claim** that consumes A6 managed-SQLite attestation/reconciliation records or represents F04's reconciliation as accepted downstream applicable reuse. F04 CP03 consumes **no** A6 managed-SQLite reconciliation mechanism (verified by `test_cp02_new_modules_consume_no_a6_mechanism`, `test_the_a06_file_is_not_cited_as_a6_evidence_in_cp02`, and `test_preserved_a6_facts_are_still_stated_where_they_belong`), so `A6_INT_01` remains **`OPEN_BLOCKING_APPLICABLE_REUSE`** carried forward without blocking CP03 acceptance and without claiming closure.

---

## 4. Honest Reconciliation of Historical D54-E `846/850` Matrix (Section 8)

The historical D54-E 10-shard disjoint regression matrix (`846 PASS / 4 FAIL / 0 SKIP` across `850` unique nodes in `90` files, `126_D54E_...md`) is **preserved verbatim and NEVER relabeled `850/850 PASS`**. Each of the 4 historical failures and each excluded suite is accounted for honestly:

| Historical Non-Pass / Exclusion | Preserved Historical Receipt (Untouched) | D55 Factual Disposition & Supporting Receipt |
|---|---|---|
| **Fail 1:** `test_f04_reuse_predicates.py::test_a5_relevant_blobs_are_unchanged_by_cp02` | `junit-d54d-p5-shared-initial.xml` | **Resolved under `F04_D55_A5_EXACT_BOUNDED_PIN_AMENDMENT_01`:** `junit-d55-a5-amendment-verified.xml` (`10p/0f/0s`) & `junit-d55-p5-obligations-verified.xml` (`43p/0f/0s`). |
| **Fail 2:** `test_f04_reuse_predicates.py::test_a5_basis_is_amended_only_where_cp03_d1_was_authorized` | `junit-d54d-p5-shared-initial.xml` | **Resolved under `F04_D55_A5_EXACT_BOUNDED_PIN_AMENDMENT_01`:** `junit-d55-a5-amendment-verified.xml` (`10p/0f/0s`) & `junit-d55-p5-obligations-verified.xml` (`43p/0f/0s`). |
| **Fail 3:** `test_f04_d38_frozen_f01_boundary.py::test_f01_matches_accepted_git_blob` | `junit-d54e-cleansource-d36-d40wire-verified.xml` (`git archive` omits `.git/` by design; no `.git` manufactured inside archive) | **Verified `22/22 PASS` in real Git checkout:** `junit-d54e-d38-frozen-f01-git-verified.xml` (`iot/f01_contracts.py` blob `33b3d6330de56f6df14e97790a25e30c21a0f45f` byte-identical). |
| **Fail 4:** `test_f04_d36_canonical_environment.py::test_d36_canonical_composite_environment` | `junit-d54e-cleansource-d36-d40wire-verified.xml` (historical D36 path pin `/home/user/p1-runtime-f2b79f45`; historical test file preserved untouched) | **Superseded by Central-authorized live D53 runtime A06 qualification:** `tests/f04_a06_binding.py` (`ffc9c033...`), `junit-d54a-a06-rebind-verified.xml` (`10p/0f/0s`), freshly re-verified on D55 entry in `junit-d55-a06-entry-verified.xml` (`10p/0f/0s`). |
| **Excluded 1:** `tests/test_f04_d38_qos_repeated.py` | Tracked pre-D40 historical Paho race reproducer (never silently hidden) | Superseded by deterministic real-broker wire/sender suite (`test_f04_d40_mqtt_wire.py` `20/20` + `test_f04_d53_supervised_sender_qualification.py` `20/20`). |
| **Excluded 2:** `tests/test_f04_d49_actual_recovery.py` + 57 historical untracked D40–D48 files | Never committed; absent from clean-source `git archive`; historical `junit-d49-actual-recovery-initial.xml` preserved untouched | Superseded by committed D50/D51/D52 durable coupled recovery suite (`test_f04_d50_actual_review.py`, `test_f03_d50_review_boundary.py`, `test_f03_d52_coupled_guard_standalone.py`, `test_f04_d52_durable_coupled_recovery.py`). |

---

## 5. Exact-Subject Final CP03 Qualification Candidate Summary & Standing Non-Claims (Sections 9–11)

- **Only 2 Tracked Executable/Test Files Modified in D55** (zero production source files edited; `iot/`, `services/`, `api/`, `scripts/` byte-identical to accepted D54 baseline `4b32f5f6...`):
  1. `tests/test_f04_reuse_predicates.py` (`F04_D55_A5_EXACT_BOUNDED_PIN_AMENDMENT_01`)
  2. `tests/test_m3_e_vent_cp03cb_review.py` (`F04_D55_M3E_ADDITIVE_SCHEMA_AMENDMENT_01`)
- **Additive D55 Evidence Receipts & Reports Published on `origin/arena/803721a2-agrisence`:**
  - `junit-d55-a06-entry-verified.xml` (`10p/0f/0s`, live D53 runtime)
  - `junit-d55-a5-amendment-verified.xml` (`10p/0f/0s`)
  - `junit-d55-m3e-full-suite-verified.xml` (`23p/0f/0s`, full standalone M3-E suite)
  - `junit-d55-p5-obligations-verified.xml` (`43p/0f/0s`, live D53 combined P5 6/6 closure)
  - `127_D55_CONTROL_LEDGER_ADJUDICATION_AND_OWNER_SCOPE.md`
  - `128_D55_A5_M3E_P5_CLOSURE_AND_FINAL_CP03_CANDIDATE.md`
- **Stale Patch Exclusion:** Patches 55, 56, and 57 (`9751c494...`) are byte-identical stale artifacts and are **never** cited as new D55 evidence; all D55 evidence is recovered and verified directly from authenticated Git commits on `origin/arena/803721a2-agrisence`.
- **Explicit Standing Governance Non-Claims:**
  - `CENTRAL_PROMOTION = DEFERRED`
  - `CP03_FINAL_ACCEPTANCE = OPEN_PENDING_CENTRAL_DECISION` (no self-promotion)
  - `A5_R1_Q02` standalone lane governance acceptance: `NOT_CLAIMED`
  - `A6_INT_01_STRICT_RECONCILIATION_BEFORE_REUSE`: `OPEN_BLOCKING_APPLICABLE_REUSE` (not closed)
  - `B23_SPECIFIC_NEGATIVE_CAUSE`: `NOT_ESTABLISHED`
  - `OWNER_ACCOUNTING_COST_RESIDUAL`: `MEASURED_OPEN_FOR_INTEGRATED_SCALABILITY`
  - `CP04`, `F05`, `G01–G06`, `P1–P8` merges, real credentials, production operation, physical actuation: **NONE STARTED / NONE CLAIMED**.
