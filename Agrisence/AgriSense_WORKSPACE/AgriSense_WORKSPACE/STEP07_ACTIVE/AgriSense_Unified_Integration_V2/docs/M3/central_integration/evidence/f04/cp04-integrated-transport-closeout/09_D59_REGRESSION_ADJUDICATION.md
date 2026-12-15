# D59-A Regression Non-Pass Adjudication & Runtime Controls

**Subject:** `F04_CP04_INTEGRATED_TRANSPORT_CLOSEOUT` (`EXPECTED_EXECUTION_HEAD=09d7c36acc4b5a852a45e44efee607e3c7c5f4ff`, `TESTED_TREE=eb6448fd8400a50148f7e82d6705ab3ed9272b99`).
**Original D58 Receipt Preserved Unchanged:** `junit-d58-regression-f02-f03-m3.xml` (`ORIGINAL_REGRESSION_JUNIT_BLOB=0048dc7c431bdcca6ff645a875f7c34a2c6cf8d0`), `6615` total = `6600` passed, `14` failed, `0` errors, `1` skipped. It is **not** relabeled `6615/6615 PASS`.

---

## 1. Entry & Runtime Survival Verification
- Historical dirty workspace `/home/user/Agrisence` (`HEAD=a3d19838...`, `147` dirty paths) preserved untouched.
- Isolated worktree `/tmp/d57-exec-wt` survived intact at `09d7c36acc4b5a852a45e44efee607e3c7c5f4ff` (`tree=eb6448fd8400a50148f7e82d6705ab3ed9272b99`, `parent=6d33ed737ca38c621d86ecd73aacbf7380710ecc`).
- D57 cold runtime `/home/user/p1-runtime-d57` and broker `/home/user/p1-broker-d57` live; `C13_FINGERPRINT=f6b3cdf783e4d764e65c68bdb23c9d4f4c755d88cfd5f47492a5a1706c152ee6`; `A06_BINDING_BLOB=a0ddc6071c9699fd7a40af7a65571ca4c92dc2f8`.
- Mandatory A06 gate (`tests/test_f03_cp03_entry.py::test_A06_runtime_identity_is_the_qualified_one` + `tests/test_f04_d40_a06_binding.py`): **10/10 passed** (`51.51s`).

---

## 2. Category A — F02 Database Isolation (4 Failures -> Resolved by Launcher Invocation)
- **Correct Mechanism:** `scripts/f02_b3_2_runtime/isolated_pytest.py` (creates private `0700` root, runs `prepare_isolated_environment`, executes `pytest -p pytest_db_isolation`, and enforces `validate_report` parent/PID/executable/store attestation).
- **Fresh Execution:** `tests/test_f02_b3_2_database_isolation.py` via `isolated_pytest.py` -> **8 passed, 0 failed** (`0.34s`), `ISOLATION_CHILD_STATUS=PASS`, `pragma_main_path == store_db_path == assigned_database_path` (`app.sqlite3` inside `0700` temp root), protected fixtures (`vent_legacy_v1_awaiting.sqlite3`, `vent_legacy_v1_moving.sqlite3`) unchanged.
- **Receipt:** `junit-d59-f02-database-isolation.xml`.

---

## 3. Category B — Unexpected Repository Database (1 Failure -> Provenance & Isolated Conservation)
- **Node:** `tests/test_f02_b4_ingest.py::test_repository_database_is_never_created_by_ingress`
- **Provenance Investigation:**
  - Git `HEAD` (`09d7c36a`) and `/home/user/Agrisence` dirty workspace (`a3d19838`) contain **no** `data/agrisense_state.sqlite3` (`data/` has only `.gitkeep` and `AGRIDATA.xlsx`, SHA-256 `d3c24840f4383886da73700fc1a07828a3f176369dfad6b68c59a318fc5019ff`).
  - During the un-isolated D58 `pytest` regression run (with `AGRISENSE_DB_PATH` unset), `tests/test_m3_b_real_models.py` imported `agrisense.api.app` via `TestClient(app)`, creating a newly generated disposable file `data/agrisense_state.sqlite3` (`253,952` bytes, mtime `21:47`), which then triggered the repository-DB-absence invariant in `tests/test_f02_b4_ingest.py`.
  - **Protected databases:** Untouched (`vent_legacy_v1_awaiting.sqlite3` = `616c93acd0afdbe9b607aa45044d99b9bed9a90b534980fa99383cb6c749355c`, `vent_legacy_v1_moving.sqlite3` = `fe362152d5da8106918de2f0ad08dcecd83c26977eed50b594dcf54d8fa130d8`).
  - **Prior Removal Disclosure:** That newly generated `data/agrisense_state.sqlite3` artifact was deleted via `rm -f` during D58 prior to standalone verification (`41/41`) without saving its former digest or a preservation copy; no original digest/artifact of that deleted file exists.
- **Fresh Isolated Execution:** Running `tests/test_f02_b4_ingest.py` (`41/41 passed`, `9.22s`, `junit-d59-f02-b4-ingest.xml`) and `tests/test_m3_b_real_models.py` + `tests/test_m3_b_multipart_rule5.py` (`34/34 passed`, `12.15s`, `junit-d59-m3-cucumber-real-models.xml`) via `isolated_pytest.py` produced **`ISOLATION_CHILD_STATUS=PASS`**, **zero** repository database creation (`data/` contains only `.gitkeep` and `AGRIDATA.xlsx`), and unchanged protected DB SHA-256 hashes before/after.

---

## 4. Category C — Real Cucumber Model & Multipart Rule 5 (3 Failures -> Resolved by P1 Native GL Env)
- **Root Cause:** Un-isolated D58 invocation omitted `LD_LIBRARY_PATH="/home/user/p1-runtime-d57/deps/lib:/home/user/p1-runtime-d57/deps/lib64"` documented in `scripts/f02_b3_2_runtime/runtime.sh` and P1 C12, causing `import cv2` inside `ultralytics==8.4.192` to fail with `ImportError: libGL.so.1`.
- **Verified Loaded Libraries (`/proc/self/maps`):**
  - `/home/user/p1-runtime-d57/deps/lib/libGL.so.1.7.0`
  - `/home/user/p1-runtime-d57/deps/lib/libGLX.so.0.0.0`
  - `/home/user/p1-runtime-d57/deps/lib/libGLdispatch.so.0.0.0`
- **Fresh Isolated Real-Model Execution:** `isolated_pytest.py` with `LD_LIBRARY_PATH` and `YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2` ran `tests/test_m3_b_real_models.py` + `tests/test_m3_b_multipart_rule5.py` -> **34 passed, 0 failed** (`12.15s`), receipt `junit-d59-m3-cucumber-real-models.xml`.
- **Actual Non-Mocked Cucumber Prediction Sample:** `{"confidence": 0.2145, "crop_type": "cucumber", "model_registry_key": "v1", "model_release_status": "development_only_external_validation_pending", "model_version": "cucumber-model-v1.0.0", "predicted_class": "Powdery_Mildew", "raw_predicted_class": "Powdery_Mildew", "raw_status": "accepted", "rule_label": "powdery_mildew", "status": "classified"}` — preserving `model_release_status: development_only_external_validation_pending`.
- **A06 Runtime Fingerprint Conserved:** `f6b3cdf783e4d764e65c68bdb23c9d4f4c755d88cfd5f47492a5a1706c152ee6`.

---

## 5. Category D — R25 Global Inventory & G01/G02 Adoption (6 Failures -> Preserved Open Downstream G01/G02 Obligations)
- **Lineage Trace (`services/pump_simulation.py`):**
  - R25 historical baseline at `a3d1983`: blob `472fe274546ce59d8daf355bf49be549cfb3d078`, SHA-256 `024075cc0ef01686cfa5ac2259453bd9a85befa60b161573fefec4dcf0554af7` (pinned in `docs/M3/central_integration/evidence/cp01-b/r4-r3-r4-r3-s3-reconciliation/source-adoption/candidate-source-adoption.json` as `UNCHANGED`).
  - Six authorized F04 CP01–CP03 commits (`835d0d0`, `12778a8`, `9514722`, `3c859c5`, `78d9368`, `02537cf`) produced current protected `PUMP_BLOB=6c25f05b6386232f6fb82401531c33f3adf31c69` (`PUMP_SHA256=483db59a2d0af6c672c2de83f9652f1d86e22f083890f60bf3535401a945c427`) via a single contiguous **453-line insertion** (`@@ -1960,4 +1960,457 @@`, `0` deletions) adding owner stop-admission helpers directly above `PumpSimulation.transition`.
- **AST Guard Semantic Conservation:** Across all 33 `EXPECTED_DIRECT_GUARD_CALL_SITES`, `SEMANTIC_TUPLE_EQUAL = True` (`33 == 33` `(rel_path, qualname, consumer_label)` tuples conserved). Thirty-two callsites are at identical line numbers (`pump_create@1492`, `pump_policy@1882`, etc.); only `PumpSimulation.transition` (`'pump_transition'`) shifted `1967 -> 2420` (`+453`). Zero guard callsites were removed or altered.
- **Classification & Disposition:** **Case A** — downstream G01/G02 historical candidate-source-adoption baseline mismatch, **not** an F04/F05 guard or compatibility defect. All 6 nodes are preserved as **`OPEN_BOUNDED_REQUIREMENT`** (open downstream G01/G02 obligations; **not** reported as `PASS`). Successor action: downstream G01/G02 candidate-source re-adoption and R25 independent-callsite re-transcription after formal F04 closure.

---

## 6. Category E — Historical F02-C Source Identity Skip (1 Skip -> Recovered & Passed)
- **Node:** `tests/test_f03_cp03_entry.py::test_A06_accepted_f02c_source_is_unchanged`
- **Resolution:** Fetched historical commit `fee52a1a05e843d0cc0a2ca8c5ab42dcc5941d13` into the isolated checkout ODB (read-only object recovery; no commit or branch mutation). Confirmed `iot/f02c_read.py` blob `bd49046c25428c68000b8a4a0eb7e54a4c84f573` matches historical commit `fee52a1a`.
- **Fresh Execution:** **1 passed, 0 failed, 0 skipped** (`0.41s`), receipt `junit-d59-f03-f02c-identity.xml`.

---

## 7. Finite 15-Node Non-Pass Adjudication Ledger

| # | Exact Pytest Node Identity | Original Outcome (`0048dc7c`) | Governing Requirement | Causal Classification | Correct Invocation | Fresh Receipt / Evidence | Disposition | Remaining Blocker |
|---|---|---|---|---|---|---|---|---|
| 1 | `tests/test_f02_b3_2_database_isolation.py::test_real_store_with_ineffective_path_is_rejected_without_identity_patching` | `FAIL (DatabaseIsolationError)` | F02 B3.2 DB isolation pre-import guard | Invocation mismatch (run outside `isolated_pytest.py`) | `isolated_pytest.py tests/test_f02_b3_2_database_isolation.py` | `junit-d59-f02-database-isolation.xml` (`8/8 PASS`) | Applicable / Qualified under isolated launcher | None |
| 2 | `tests/test_f02_b3_2_database_isolation.py::test_child_attestation_rejects_parent_or_runtime_identity_mismatch` | `FAIL (DatabaseIsolationError)` | F02 B3.2 child attestation contract | Invocation mismatch (run outside `isolated_pytest.py`) | `isolated_pytest.py tests/test_f02_b3_2_database_isolation.py` | `junit-d59-f02-database-isolation.xml` (`8/8 PASS`) | Applicable / Qualified under isolated launcher | None |
| 3 | `tests/test_f02_b3_2_database_isolation.py::test_hash_pinned_fixture_raw_writable_connection_is_blocked` | `FAIL (DID NOT RAISE DatabaseIsolationError)` | F02 B3.2 fixture write protection | Invocation mismatch (`pytest_db_isolation` plugin absent) | `isolated_pytest.py tests/test_f02_b3_2_database_isolation.py` | `junit-d59-f02-database-isolation.xml` (`8/8 PASS`) | Applicable / Qualified under isolated launcher | None |
| 4 | `tests/test_f02_b3_2_database_isolation.py::test_sqlite_open_outside_private_root_is_blocked_before_file_mutation` | `FAIL (DatabaseIsolationError)` | F02 B3.2 private-root sqlite confinement | Invocation mismatch (run outside `isolated_pytest.py`) | `isolated_pytest.py tests/test_f02_b3_2_database_isolation.py` | `junit-d59-f02-database-isolation.xml` (`8/8 PASS`) | Applicable / Qualified under isolated launcher | None |
| 5 | `tests/test_f02_b4_ingest.py::test_repository_database_is_never_created_by_ingress` | `FAIL (default DB existed)` | F02 B4 zero repository DB pollution | Prior un-isolated `TestClient(app)` in `test_m3_b_real_models` generated disposable `data/agrisense_state.sqlite3` (deleted in D58 without saving digest) | `isolated_pytest.py tests/test_f02_b4_ingest.py` | `junit-d59-f02-b4-ingest.xml` (`41/41 PASS`) + `junit-d59-m3-cucumber-real-models.xml` (`0` DB pollution) | Applicable / Qualified under isolated launcher | Former deleted artifact digest unrecoverable (fact disclosed) |
| 6 | `tests/test_m3_b_multipart_rule5.py::test_multipart_monitor_real_inference_and_schema[cucumber]` | `FAIL (disease_unavailable)` | M3 Cucumber multipart Rule 5 real inference | Missing `LD_LIBRARY_PATH` to `/home/user/p1-runtime-d57/deps/lib` (`libGL.so.1`) | `LD_LIBRARY_PATH=/home/user/p1-runtime-d57/deps/lib:... isolated_pytest.py ...` | `junit-d59-m3-cucumber-real-models.xml` (`34/34 PASS`) | Applicable / Qualified under C12 GL env | None (`development_only_external_validation_pending` preserved) |
| 7 | `tests/test_m3_b_real_models.py::test_cucumber_disease_real_inference_real_weights` | `FAIL (ModelUnavailable: libGL.so.1)` | M3 Cucumber real weights inference | Missing `LD_LIBRARY_PATH` to `/home/user/p1-runtime-d57/deps/lib` | `LD_LIBRARY_PATH=/home/user/p1-runtime-d57/deps/lib:... isolated_pytest.py ...` | `junit-d59-m3-cucumber-real-models.xml` (`34/34 PASS`) | Applicable / Qualified under C12 GL env | None (`development_only_external_validation_pending` preserved) |
| 8 | `tests/test_m3_b_real_models.py::test_disease_endpoint_real_end_to_end_both_crops` | `FAIL (503 libGL.so.1)` | M3 HTTP `/api/v1/disease/predict` both crops | Missing `LD_LIBRARY_PATH` to `/home/user/p1-runtime-d57/deps/lib` | `LD_LIBRARY_PATH=/home/user/p1-runtime-d57/deps/lib:... isolated_pytest.py ...` | `junit-d59-m3-cucumber-real-models.xml` (`34/34 PASS`) | Applicable / Qualified under C12 GL env | None |
| 9 | `tests/test_f02_b3_2_s3_r25_global_inventory.py::test_g01_g02_global_gate_is_conditional_and_accepts_complete_inputs` | `FAIL (pump_simulation drift)` | Downstream G01/G02 global adoption gate | Case A: Authorized F04 pump owner-stop insertion (`+453` lines) shifted `services/pump_simulation.py` beyond CP01-B pinned digest | Not re-run for PASS; audited via git/AST | `09_D59_REGRESSION_ADJUDICATION.md` §5 (`33/33` guard tuples conserved) | Downstream G01/G02 obligation (**NOT PASS**) | Downstream G01/G02 candidate-source re-adoption post-F04 |
| 10 | `tests/test_f02_b3_2_s3_r25_global_inventory.py::test_g01_g02_global_gate_rejects_identity_and_source_inventory_mutations` | `FAIL (pump_simulation drift)` | Downstream G01/G02 global adoption gate | Case A: Authorized F04 pump owner-stop insertion beyond CP01-B pinned digest | Not re-run for PASS; audited via git/AST | `09_D59_REGRESSION_ADJUDICATION.md` §5 | Downstream G01/G02 obligation (**NOT PASS**) | Downstream G01/G02 candidate-source re-adoption post-F04 |
| 11 | `tests/test_f02_b3_2_s3_r25_global_inventory.py::test_g01_g02_global_gate_requires_child_and_generator_prerequisites` | `FAIL (pump_simulation drift)` | Downstream G01/G02 global adoption gate | Case A: Authorized F04 pump owner-stop insertion beyond CP01-B pinned digest | Not re-run for PASS; audited via git/AST | `09_D59_REGRESSION_ADJUDICATION.md` §5 | Downstream G01/G02 obligation (**NOT PASS**) | Downstream G01/G02 candidate-source re-adoption post-F04 |
| 12 | `tests/test_f02_b3_2_s3_r25_global_inventory.py::test_guard_callsite_inventory_matches_independent_source_transcription` | `FAIL (1967 != 2420)` | R25 AST line-number transcription (`pump_transition`) | Case A: `+453` lines inserted directly above `PumpSimulation.transition` (`1967 -> 2420`); zero semantic guard drift | AST reconciliation across all `33` callsites | `09_D59_REGRESSION_ADJUDICATION.md` §5 (`SEMANTIC_TUPLE_EQUAL=True`) | Downstream G01/G02 line re-transcription (**NOT PASS**) | R25 callsite line re-transcription in downstream G01/G02 |
| 13 | `tests/test_f02_b3_2_s3_r25_global_inventory.py::test_condition_source_callsite_and_proof_references_resolve` | `FAIL (line/digest mismatch)` | R25 condition-to-callsite binding | Case A: Same `pump_transition` line shift `1967 -> 2420` from authorized F04 pump stop admission | AST + git diff verification | `09_D59_REGRESSION_ADJUDICATION.md` §5 | Downstream G01/G02 line re-transcription (**NOT PASS**) | Downstream G01/G02 condition-callsite table refresh |
| 14 | `tests/test_f02_b3_2_s3_r25_global_inventory.py::test_g01_g02_candidate_source_adoption_is_separate_and_fail_closed` | `FAIL (pump_simulation drift)` | Downstream G01/G02 candidate source adoption | Case A: `candidate-source-adoption.json` pins `a3d1983` digest `024075cc...` (`UNCHANGED`), predating F04 pump stop commits | Audited against `candidate-source-adoption.json` + git log | `09_D59_REGRESSION_ADJUDICATION.md` §5 | Downstream G01/G02 obligation (**NOT PASS**) | Downstream G01/G02 candidate-source re-adoption post-F04 |
| 15 | `tests/test_f03_cp03_entry.py::test_A06_accepted_f02c_source_is_unchanged` | `SKIP (commit not reachable)` | F03 CP03 F02-C source identity (`fee52a1a`) | Missing historical commit `fee52a1a` in pruned local ODB | `git fetch origin fee52a1a...` + `pytest test_A06_accepted_f02c_source_is_unchanged` | `junit-d59-f03-f02c-identity.xml` (`1/1 PASS`, `bd49046c...`) | Applicable / Qualified | None |
