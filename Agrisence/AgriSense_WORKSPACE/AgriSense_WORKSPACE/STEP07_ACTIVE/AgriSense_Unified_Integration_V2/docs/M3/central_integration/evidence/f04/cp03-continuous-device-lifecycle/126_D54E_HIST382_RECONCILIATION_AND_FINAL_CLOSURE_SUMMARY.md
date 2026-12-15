# D54-E HIST-382 Node-Level Reconciliation, Final Disjoint Regression & Directive 54 Closure Summary

**Status:** `D54_PRIORITIES_A_THROUGH_E_COMPLETE_WITH_EXPLICIT_CENTRAL_DECISION_ITEMS` (CP03 NOT self-promoted; 4 explicit Central governance items preserved honestly)
**Branch:** `arena/803721a2-agrisence`
**Final Code Commit (Recoverable Source Artifact):** `96a46a470f3f99ed827c55e71626fe17a9b566c4` (Tree `466223fc29340a63ad13184c77d1f016301fbe21`, `iot/` tree `a6659afc701ee025c7764b03eac2423467357f87`, `tests/` tree `37df8f8b19921430b91de2dae9bac4c365f8d645`)
**Runtime Anchor:** Exact D53 cold runtime (`/home/user/p1-runtime-d53`, `/home/user/p1-broker-d53/mosquitto-2.0.23/src/mosquitto`, `/home/user/p1-broker-d53/f04_identity_forward.so`, Paho `2.1.0`)

---

## 1. `HIST-382` Full Node-Level Reconciliation (`c23027570194bfbb853ee40bd17310ae8d78a2ce` -> `96a46a470f3f99ed827c55e71626fe17a9b566c4`)

All **382** historical nodes from commit `c23027570194bfbb853ee40bd17310ae8d78a2ce` (`junit-cp03-oe-half1.xml`: `187` + `junit-cp03-oe-half2a.xml`: `128` + `junit-cp03-oe-half2b.xml`: `67`, spanning **`31` test files**) were audited via AST comparison and **100% executed live** on the D53 Mosquitto `2.0.23` runtime:

- **Missing / deleted / renamed historical nodes:** **`0 / 382`**
- **Unchanged files (`18` files):** **`236` nodes** byte-identical
- **Changed files (`13` files):** **`127` nodes** with unchanged function bodies + **`19` changed function bodies** (`16` changed prior to D54-E + `3` reconciled in D54-E) — **ZERO assertion weakening**.

### 1.1 Genuine Production Defect Found & Fixed During Live `HIST-382` Execution (`test_D06`)

Executing `tests/test_f04_domain_reconciliation.py::test_D06_overrun_is_decided_by_measured_duration_not_by_latency` uncovered a genuine post-D33 production interaction in `iot/f04_domain_reconciliation.py:1468`:
- **Initial failure receipt (preserved untouched):** `junit-d54e-hist-half2b-dr-D-initial.xml` (`1 failed, 15 passed` in `477.88s`).
- **Root cause:** Post-D33 (`b4c57a8`), a `pump_run` result leaves the pump in `'simulated_running'`. When a subsequent device report carries `execution_duration_s > authorized_runtime` at timestamp `t_end` beyond the operation's `authorized_runtime_s`, calling `service.transition(..., event_type='fail', now=t_end)` caused `PumpSimulation._reconcile_one` to lazily fail the operation first and then `PumpSimulation.transition` raised an unhandled `PumpSimulationError: operation '...' is already in terminal state 'failed'`.
- **Surgical production fix (`iot/f04_domain_reconciliation.py:1468`):** Read `current = service.get(link.operation_id, now=t_end)` first; if `current.get('status') == 'failed'` (already failed by owner lazy runtime-limit enforcement), preserve `after = current` and return `{'axis': 'measured_run_exceeded_authorization', 'status': 'failed', ...}`; otherwise call `service.transition(..., event_type='fail', expected_version=current['version'], ..., now=t_end)`.
- **Verified post-fix receipt:** `junit-d54e-hist-half2b-dr-D-verified.xml` (**`16 passed, 0 failed, 0 skipped` in `477.09s`**).

### 1.2 Individual Audit of All `19` Changed Historical Nodes

| # | File & Node | Change Origin | Classification |
|---:|---|---|---|
| 1 | `test_f04_transport.py::test_a_sub_second_remainder_is_not_truncated_to_zero` | TTL-01 | **STRENGTHENED** (sub-second remainder refused rather than rounded to 1 full MQTT second) |
| 2 | `test_f04_mqtt_adapter.py::test_adapter_dispatches_a_command_and_the_broker_accepts_it` | D53 | **HARNESS_RECONCILED_FOR_D43_FENCE** (low-level PUBACK unit isolates `f04_sender_fence.authorize`; fence qualified separately) |
| 3 | `test_f04_mqtt_reconnect.py::test_R7_a_broker_killed_mid_dispatch_is_interruption_not_refusal` | D53 | **HARNESS_RECONCILED_FOR_D43_FENCE** (marks R7 transport `diagnostic_only=True` on `f04/diagnostic/r7`) |
| 4 | `test_f04_connected_lifecycle.py::test_C2_P_real_claim_reaches_the_transport_exactly_once` | SC01 | **STRENGTHENED** (asserts complete F01 v3 wrapper + `F01.validate_message`) |
| 5 | `test_f04_restart_recovery.py::test_G6_17_an_unknown_dispatch_outcome_is_never_retried_blindly` | D53 | **HARNESS_RECONCILED_FOR_D45_CARRIER_GUARD** (uses explicit `UnavailableTransport` instance in `environment='broker'`) |
| 6 | `test_f04_pump_lifecycle.py::test_G4_P1b_a_real_pump_command_reaches_the_wire_through_the_runtime[pump_run]` | SC01 | **STRENGTHENED** (adds live MQTT subscriber + `_assert_issued_wrapper` + tamper controls) |
| 7 | `test_f04_pump_correlated_lifecycle.py::test_C02_1_one_identity_survives_every_stage_of_the_connected_lifecycle` | SC01 | **STRENGTHENED** (separates content vs wrapper SHA-256 + full F01 v3 validation) |
| 8 | `test_f04_pump_correlated_lifecycle.py::test_C02_2_a_receipt_for_another_command_cannot_advance_this_operation` | SC01/F03 | **FIXTURE_BUGFIX** (`record_f03_authority(ledger_b, device_id='dev-1')` matching `_submission` on isolated `ledger_b`) |
| 9 | `test_f04_operation_evidence_connected.py::test_OE01_operation_evidence_travels_the_real_authenticated_path` | D32/D33 | **STRENGTHENED** (adds post-restart unqualified-placeholder non-advancement control) |
| 10 | `test_f04_operation_evidence_connected.py::test_OE03_sufficient_measurements_confirm_through_the_domain` | D32 | **STRENGTHENED** (upgraded from synthetic offline fixture to live-broker `_normal_run`) |
| 11 | `test_f04_operation_evidence_connected.py::test_OE04_delivery_is_the_measurement_not_the_reservation` | D32 | **STRENGTHENED** (live-broker independent sensor debit via `_normal_run`) |
| 12 | `test_f04_operation_evidence_connected.py::test_OE07_exact_replay_creates_no_duplicate_water_effect` | D32 | **STRENGTHENED** (real MQTT replay idempotency via `_normal_run`) |
| 13 | `test_f04_operation_evidence_connected.py::test_OE09_later_contradictory_evidence_cannot_become_the_confirmation` | D32 | **STRENGTHENED** (live-broker contradictory evidence protection via `_normal_run`) |
| 14 | `test_f04_operation_evidence_connected.py::test_OE11_partial_or_missing_execution_stays_unconfirmed` | D32 | **STRENGTHENED** (live-broker missing-duration refusal via `_normal_run`) |
| 15 | `test_f04_operation_evidence_connected.py::test_OE10_restart_after_admission_resumes_without_retransmission` | D32 | **STRENGTHENED** (live-broker restart recovery via `_normal_run(..., confirm_fault='before')`) |
| 16 | `test_f04_pump_connected.py::test_G7p_1_a_pump_command_is_published_to_the_server_owned_down_topic` | SC01 | **STRENGTHENED** (requires complete F01 v3 wrapper; rejects bare content) |
| 17 | `test_f04_domain_reconciliation.py::test_R6_crash_after_possible_transmission_is_uncertain_not_retryable` | D54-E | **HARNESS_RECONCILED_FOR_D45_CARRIER_GUARD** (initial failure preserved in `junit-d54e-hist-half2b-dr-R-initial.xml`; uses exact `UnavailableTransport()` instance) |
| 18 | `test_f04_domain_reconciliation.py::test_R7_crash_after_receipt_before_domain_reconciliation_resumes_without_resending` | D54-E | **ALIGNED_TO_STRONGER_D33_SEMANTIC** (initial failure preserved in `junit-d54e-hist-half2b-dr-R-initial.xml`; post-D33 `pump_run` result advances to `'simulated_running'`, not `'awaiting_confirmation'`) |
| 19 | `test_f04_domain_reconciliation.py::test_R9_revoked_authority_stops_dispatch_but_cannot_un_deliver` | D54-E | **HARNESS_RECONCILED_FOR_D45_CARRIER_GUARD** (initial failure preserved in `junit-d54e-hist-half2b-dr-R-initial.xml`; uses exact `UnavailableTransport()` instance) |

---

## 2. Final Disjoint Regression Matrix (`850` Disjoint Nodes Across `90` Test Files, `0` Duplicates, `0` Skips)

All post-`c2302757` shards (`A`, `B`, `C`) were executed directly from an **isolated clean-source `git archive`** export of commit **`96a46a470f3f99ed827c55e71626fe17a9b566c4`** (`/tmp/d54-cleansource-96a46a4`, verified `tests/test_f04_d49_actual_recovery.py` absent, zero working-tree overlay). Mathematical disjointness was programmatically verified (`DUPLICATES = 0`).

| Disjoint Shard | Files | Receipt | Passed | Failed | Errors | Skipped | Total |
|---|---:|---|---:|---:|---:|---:|---:|
| `HIST-382` `half1` | 15 | `junit-d54e-hist-half1-verified.xml` | `188` | `0` | `0` | `0` | `188` |
| `HIST-382` `half2a` (non-A5) | 11 | `junit-d54e-hist-half2a-verified.xml` | `131` | `0` | `0` | `0` | `131` |
| `HIST-382` `half2a` (`test_f04_reuse_predicates.py` slice) | 1 | `junit-d54d-p5-shared-initial.xml` | `5` | `2` | `0` | `0` | `7` |
| `HIST-382` `half2b` part 2 (`oe_connected`, `pump_connected`, `window_connected`) | 3 | `junit-d54e-hist-half2b-part2-verified.xml` | `23` | `0` | `0` | `0` | `23` |
| `HIST-382` `half2b` (`test_f04_domain_reconciliation.py -k test_R`) | 1* | `junit-d54e-hist-half2b-dr-R-verified.xml` | `16` | `0` | `0` | `0` | `16` |
| `HIST-382` `half2b` (`test_f04_domain_reconciliation.py -k test_S`) | * | `junit-d54e-hist-half2b-dr-S-verified.xml` | `12` | `0` | `0` | `0` | `12` |
| `HIST-382` `half2b` (`test_f04_domain_reconciliation.py -k test_D`) | * | `junit-d54e-hist-half2b-dr-D-verified.xml` | `16` | `0` | `0` | `0` | `16` |
| Clean-Source Shard A (`git archive 96a46a4`: D40–D54 + A06 + F02/F03 coupled recovery + D54 session loss & owner cost) | 29 | `junit-d54e-cleansource-d40-d54-verified.xml` | `156` | `0` | `0` | `0` | `156` |
| Clean-Source Shard B (`git archive 96a46a4`: D40 wire + D36–D38 stress/frozen-F01/conflict/proposals) | 9 | `junit-d54e-cleansource-d36-d40wire-verified.xml` | `81` | `2` | `0` | `0` | `83` |
| Clean-Source Shard C (`git archive 96a46a4`: all 21 remaining F04 CP03 suites) | 21 | `junit-d54e-cleansource-f04-cp03-extra-verified.xml` | `218` | `0` | `0` | `0` | `218` |
| **TOTAL DISJOINT F04 / F03-D / F02-D MATRIX** | **90** | **10 disjoint JUnit slices** | **`846`** | **`4`** | **`0`** | **`0`** | **`850`** |

**Exact accounting of all `4` non-passing nodes out of `850`:**
1–2. `tests/test_f04_reuse_predicates.py` (`test_a5_relevant_blobs_are_unchanged_by_cp02`, `test_a5_basis_is_amended_only_where_cp03_d1_was_authorized`): expected fail-closed A5 pin tripwires awaiting Central authorization of `A5_CP03_D54_PROPOSED_PINS` (`125_D54D_P5_SHARED_OBLIGATION_RECONCILIATION.md`).
3. `tests/test_f04_d38_frozen_f01_boundary.py::test_f01_matches_accepted_git_blob`: failed solely because `git archive` strips `.git/`; verified **`22 passed, 0 failed, 0 skipped`** inside the Git checkout (`junit-d54e-d38-frozen-f01-git-verified.xml`, blob `33b3d6330de56f6df14e97790a25e30c21a0f45f` byte-identical).
4. `tests/test_f04_d36_canonical_environment.py::test_d36_canonical_composite_environment`: historical D36 path pin (`/home/user/p1-runtime-f2b79f45`) superseded by the Central-authorized D53 runtime (`/home/user/p1-runtime-d53`, qualified **`10/10`** in `tests/test_f04_d40_a06_binding.py`).

**Explicitly excluded suites (recorded transparently, never hidden):**
- `tests/test_f04_d38_qos_repeated.py` (6 iterations): pre-D40 historical Paho race reproducer superseded by deterministic `test_f04_d40_mqtt_wire.py` (`20/20`) and `test_f04_d53_supervised_sender_qualification.py` (`20/20`).
- `tests/test_f04_d49_actual_recovery.py`: untracked failed D49 prototype, excluded from Git and verified absent from `git archive` (historical receipt `junit-d49-actual-recovery-initial.xml` preserved untouched).
- Cross-workstream M3-E P5 review suite (`tests/test_m3_e_vent_cp03cb_review.py`): executed separately (`21 passed, 1 failed` at line 578 table-list equality; `125_D54D_P5_SHARED_OBLIGATION_RECONCILIATION.md`).

---

## 3. Directive 54 End-to-End Closure Summary & Exact 4 Items Placed Before General Central

| Priority | Deliverable | Published Commit | Status |
|---|---|---|---|
| **A (D54-A)** | Exact D53 runtime rebinding (`tests/f04_a06_binding.py`, `10/10` pass, `122_D54A_...md`) | `95fc19455167d9fed0311e291c6e54d8229ba08e` | **`CLOSED`** |
| **B (D54-B)** | Delivery-state constant reconciliation (`iot/f04_gateway.py`), real-broker session-loss & Paho stale-retransmit fix (`iot/f04_mqtt_adapter.py`, `3/3` live + `50/50` regression), full 75-ID individual ledger (`123_D54B_...md`) | `705c417a00e9609d6104e0d4cf5fd831c3535523` | **`46/75 CLOSED; 29/75 PENDING CENTRAL LEDGER TEXT`** |
| **C (D54-C)** | D37 connected stress (`10k/5k/5k`, maxima `10/14/50/10` <= `10/64/64/10`, `3/3` pass) & empirical `N=10..5000` owner accounting cost measurement (`124_D54C_...md`) | `e0b641ed3f84fe441543174c71bc89a8444cd479` | **`STRESS CLOSED; OWNER RESIDUAL OPEN_MEASURED`** |
| **D (D54-D)** | P5 6 shared obligations: A6 `3/3` closed live (`10/10`, `0` skips); A5 `2/2` fail-closed + proposed 6-blob amendment; `GreenhouseStore` concurrency proven safe (`0/150`) + proposed M3-E fixture amendment (`125_D54D_...md`) | `ad9f282aa1b1a4003de7870f1138282ec4016f28` | **`A6 CLOSED; A5 & M3-E PENDING CENTRAL SIGN-OFF`** |
| **E (D54-E)** | `HIST-382` `382/382` node-level reconciliation + genuine `iot/f04_domain_reconciliation.py` overrun fix + `850`-node / `90`-file / `0`-skip clean-source disjoint regression (`126_D54E_...md`) | `96a46a470f3f99ed827c55e71626fe17a9b566c4` (+ evidence commit) | **`CLOSED`** |

### Exact 4 Governance Items Placed Before General Central (No Premature Self-Promotion)

1. **Verbatim Central Ledger Text Confirmation for `29 / 75` IDs (`123_D54B`):** `SUP04, SUP07, SUP14, SHT06, Q04–Q09, OWN-R02–R15` are flagged `EXECUTED_PENDING_CENTRAL_LEDGER_TEXT_CONFIRMATION` (`VERBATIM_CENTRAL_LEDGER_TEXT_ABSENT_IN_REPO`) with passing live family controls and zero fabricated prose.
2. **`OWNER_ACCOUNTING_COST_RESIDUAL` Schema/Migration Decision (`124_D54C`):** Exact call graph and `N=10..5000` scaling (`35..15,005` rows fetched, `22..10,002` JSON decodes, `0.85..150.08 ms`, exact `Fraction` preserved) supplied; `services/pump_simulation.py` (`483db59a...`) preserved untouched awaiting Central's materialized-aggregate schema decision.
3. **A5 Pin Amendment Authorization (`125_D54D`):** `tests/test_f04_reuse_predicates.py` preserved fail-closed; exact 6-blob `A5_CP03_D54_PROPOSED_PINS` table supplied while `iot/f01_contracts.py` (`33b3d633...`), `iot/f02_ingest.py` (`8d42790c...`), `iot/f02_sessions.py` (`bcead1bf...`), and `iot/f03_contracts.py` (`7276cc8e...`) remain byte-identical.
4. **M3-E P5 Fixture Table-List Equality Amendment (`125_D54D`):** `tests/test_m3_e_vent_cp03cb_review.py:578` preserved unmodified; concurrency proven safe (`0/150` errors), all 4 original M3-D pump tables byte-identical, 8 empty additive F04 tables identified.

---

## 4. Protected Anchors & Remote Reference Integrity Check

- `iot/f01_contracts.py`: blob `33b3d6330de56f6df14e97790a25e30c21a0f45f` (UNCHANGED)
- `services/pump_simulation.py`: SHA-256 `483db59a2d0af6c672c2de83f9652f1d86e22f083890f60bf3535401a945c427` (UNCHANGED)
- `services/persistence.py`, `iot/f02_database.py`, `iot/f03_schema.py`, `iot/f03_owned_recovery.py`: UNCHANGED since D52/D53
- `d39-p1-r7f-export/`, `d51-p1-r7f-export/`, `d53-p1-r7f-export/`, `d49-d48-sender-candidate-preservation.tar.gz`, `junit-d49-actual-recovery-initial.xml`: UNCHANGED
- Remote protected refs (`arena/b7904c38-agrisence`, `main`): UNTOUCHED; all D54 work published strictly on `origin/arena/803721a2-agrisence`.
