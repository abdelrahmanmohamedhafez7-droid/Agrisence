# A2-CP02 — Regression Summary (CP03)

**Branch:** `arena/33eb9825-agrisence` · **Baseline:** `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d`
**Runtime:** A2 frozen runtime (`AGRISENCE_RUNTIME_ROOT=/home/user/.cache/agrisence-a2/runtime`,
launcher `/tmp/agrisence-a2/run_a2.sh`), Python 3.12.12, `YOLO_AUTOINSTALL=False`.

## 1. Focused S4 suite (checkpoint 1 evidence; failed attempts preserved)

Literal command (run5, final):

```text
env -u AGRISENCE_DB_PATH AGRISENSE_DB_PATH=/tmp/agrisence-a2-cp02/db-s4run5-KTAZZD/state.sqlite3 PYTHONPATH=<backend>/pytest-plugin:<backend> HOME=/home/user /tmp/agrisence-a2/run_a2.sh -m pytest -q tests_disease/test_parallel_s4_*.py -ra --tb=short
```

| Run | Result | Log |
|---|---|---|
| run1 | 33 failed / 57 passed (contract-shape corrections needed) | `evidence/raw/s4-focused-run1.log` |
| run2 | 14 failed / 77 passed | `evidence/raw/s4-focused-run2.log` |
| run3 | 2 failed / 89 passed | `evidence/raw/s4-focused-run3.log` |
| run4 | 2 failed / 89 passed (patch write missed; preserved) | `evidence/raw/s4-focused-run4.log` |
| **run5** | **91 passed, 0 failed, EXIT=0** | `evidence/raw/s4-focused-run5.log` |

All failed attempts preserved verbatim (CP02 §6: failed attempts are evidence, not deletions).

## 2. CP03 full regression (exact mandated command + JUnit)

Literal invocation:

```text
env -u AGRISENCE_DB_PATH AGRISENSE_DB_PATH=/tmp/agrisence-a2-cp02/db-fullreg-3M49P9/state.sqlite3 PYTHONPATH=<backend>/pytest-plugin:<backend> HOME=/home/user YOLO_AUTOINSTALL=False /tmp/agrisence-a2/run_a2.sh -m pytest -q tests tests_disease -ra --tb=short --junitxml=<backend>/docs/M3/parallel/A2/evidence/junit-full-regression.xml
```

| Metric | Value |
|---|---|
| Result | **6287 passed, 1 skipped, 0 failed, 0 errors** (pytest summary line); JUnit totals: **6288 tests, 0 failures, 0 errors, 1 skipped**, 192.547 s |
| Exit code | **0** |
| JUnit | `evidence/junit-full-regression.xml` (921 175 B) |
| Raw log | `evidence/raw/full-regression.log` (contains the literal command) |
| The 1 skip | `tests_disease/test_integration_contracts.py::test_missing_ultralytics_never_silent_classifier_fallback` — pre-existing conditional skip, message: "Ultralytics installed; test the full cucumber model separately" (absent-dependency contract covered instead by `test_parallel_s4_cucumber_hybrid::test_missing_ultralytics_is_model_unavailable`) |
| Fresh DB | one new exclusive DB per process under `/tmp/agrisence-a2-cp02/db-fullreg-3M49P9/` (outside the repository) |
| `AGRISENCE_DB_PATH` | unset (`env -u`) for every process |

## 3. Prospective DB isolation proofs (before/around test execution)

| Step | Command (literal) | Result |
|---|---|---|
| run1 (failed attempt, preserved) | `env AGRISENCE_DB_PATH=… AGRISENCE_DB_PATH= … db_isolation_proof.py` | FAIL: setting the wrong var to *empty string* is still "set" — fixed invocation uses `env -u` |
| Proof A (run2) | `env -u AGRISENCE_DB_PATH AGRISENSE_DB_PATH=/tmp/agrisence-a2-cp02/proofA2-YCXV83/state.sqlite3 … db_isolation_proof.py --tag A --marker A2CP02-PROOF-A2-20261130T230153Z` | **PASS**: app `_db_path`, `store.db_path`, `PRAGMA database_list` all == assigned path; sidecars confined; wrong var unset; sitecustomize absent; control file absent; repo default DB absent |
| Proof B (run2) | same with `proofB2-ztFRcu` / marker `…B2…` | **PASS** (same checks) |
| Post-hoc two-direction | `… posthoc_isolation_check.py --db-a …YCXV83… --db-b …ztFRcu…` | **PASS**: DB A contains only marker A, DB B only marker B, A-marker invisible in B and vice versa, repo default DB absent |
| Repo default DB after full regression | `ls data/` | `agrisense_state.sqlite3` + `-wal` + `-shm` + `-journal` all **ABSENT** |

Logs: `evidence/raw/db-proof.log` (failed run1), `evidence/raw/db-proof-r2.log` (PASS run2 + posthoc).

## 4. Protected artifact verification (before AND after full regression)

Both runs executed from the backend root:

```text
sha256sum -c docs/M3/evidence/cp06-1/scientific-artifacts.sha256
```

| Set | BEFORE | AFTER |
|---|---|---|
| 26 scientific artifacts | **26 OK / 0 FAIL** (RC=0) | **26 OK / 0 FAIL** (RC=0) |
| V3 `docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V3.md` | `46d4a1d4…c3cdc` MATCH | MATCH |
| V4 `docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md` | `61d2ec02…1309d` MATCH | MATCH |
| Core registry `config/core_component_registry.json` | `f3e2ebe7…c891b` MATCH | MATCH |
| Downstream Rule2 `rules/rule2_comprehensive.py` | `594dbeba…c565b` MATCH | MATCH |
| Owner inventory `docs/M3/OWNER_HARDWARE_INVENTORY_V2.json` | `8c6f3c2c…7adbf` MATCH | MATCH |
| Rule5 frozen `agrisense/rule5_guidance_v1_5_frozen.py` | `0ae9bf19…1fec0` MATCH | MATCH |

Expected shas are the CP01 R2-R2 recorded values (archive member `CP01_R2_R2_REPORT.md` §8,
read-only extraction). Logs: `evidence/raw/protected-before.log`, `evidence/raw/protected-after.log`.

## 5. Production-tree impact

- `git status` after full regression: only the new allowlisted JUnit file was untracked;
  **zero modified tracked files** (production untouched; deny-by-default ownership held).
- No protected artifact modified (section 4).
- No repo-side database created or modified (section 3).


---

# CP02-R1 regression record (single committed-candidate execution)

**TESTED_EXECUTABLE:** `9988760d73d25725d8ef7f33c40db7a325776896`
**TESTED_TREE:** `50af9fa071c258ec3c58868a974730c38f5a4d2c`
**Date (UTC):** 2026-12-01 · **Launcher:** `/tmp/agrisence-a2/run_a2.sh` sha `2a3517dc…` · **Freeze:** `75d305cf…` MATCH

## Focused candidate verification (post-commit; fresh exclusive DB per process)

| Run | Literal command (backend root) | Result |
|---|---|---|
| Disease suite | `env -u AGRISENCE_DB_PATH AGRISENSE_DB_PATH=<fresh> /tmp/agrisence-a2/run_a2.sh -m pytest -q tests_disease -p tests_disease.parallel_s4.db_guard --tb=short -rf` | **214 passed, 1 skipped, exit 0** (log `evidence/raw/r1-focused-disease.log`, DB_GUARD PASS) |
| S4 subset | same form, 8 `test_parallel_s4_*` files | **129 passed, exit 0** (`evidence/raw/r1-s4-guarded-129.log`) |
| Shared/journey | `... run_a2.sh -m pytest -q tests/test_m3_b_multipart_rule5.py tests/test_unified_disease_phase4.py tests/test_m3_c_workflow.py tests/test_unified_workflow_v2.py --tb=short` | **74 passed, exit 0** (`evidence/raw/r1-focused-shared.log`) |
| REAL capture | `... run_a2.sh tests_disease/parallel_s4/real_inference_capture.py` | **exit 0** (`evidence/raw/r1-real-inference-capture.log`, synthetic sha `a419254d…`) |

## ONE final full regression (exactly one execution against the committed candidate)

```text
env -u AGRISENCE_DB_PATH AGRISENSE_DB_PATH=/tmp/agrisence-a2-cp02/db-finalreg-RLixJP/state.sqlite3 /tmp/agrisence-a2/run_a2.sh -m pytest -q tests tests_disease -ra --tb=short -p tests_disease.parallel_s4.db_guard --junitxml=/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/parallel/A2/evidence/junit-full-regression-r1.xml
```
(inner command is literally `"$P" -m pytest -q tests tests_disease -ra --tb=short …` with
`P=/home/user/.cache/agrisence-a2/runtime/venv/bin/python`, executed under the run_a2.sh frozen env.)

- **Result: 6325 passed, 1 skipped, 0 failed, 0 errors — EXIT_CODE=0, WALL_SECONDS=211**
  (pytest summary `6325 passed, 1 skipped, 1 warning in 204.84s`).
- The 1 skip = pre-existing conditional `test_missing_ultralytics_never_silent_classifier_fallback`
  (preserved; not weakened). The 1 warning = pre-existing StarletteDeprecation.
- JUnit `evidence/junit-full-regression-r1.xml`: tests=6326, failures=0, errors=0, skipped=1
  — agrees with the log (6325 + 1).
- DB_GUARD_JSON PASS inside the log: wrong var unset, correct var fresh exclusive DB,
  `api.app._db_path`/store/`PRAGMA database_list` match, sitecustomize absent, default DB absent.
- Raw stdout/stderr: `evidence/raw/r1-full-regression.log` (includes literal invocation header,
  guard JSON, exit code, wall time). Failed/aborted attempts preserved separately.

## R05 protected before/after (final execution)

| Set | BEFORE (`r1-integrity-before.log`) | AFTER (`r1-integrity-after.log`) |
|---|---|---|
| 26 scientific artifacts | **26 OK / 0 fail — PASS** | **26 OK / 0 fail — PASS** |
| Six registered component digests | all MATCH | all MATCH |
| Rollback artifacts (guidance v1_4, rule5 v1_5 frozen) | MATCH | MATCH |
| V3/V4/core registry/Rule2/owner inventory | MATCH | MATCH |
| Shared matrix + generator `--check` | MATCH (read-only) | MATCH (read-only) |
| Default DB absence | PASS | PASS |

## CP02-R2 single final full regression (post-executables)

| Field | Value |
|---|---|
| Source | executable commit `bd633a7af140ff595eaad9b0fd1529d7971b62a7` (adapters R2-C + guard R2-B + tests R2-B/C/D) |
| Command | `env -u AGRISENCE_DB_PATH AGRISENSE_DB_PATH=/tmp/agrisence-a2-cp02/r2final.gL2MDEIw/state.sqlite3 HOME=/home/user/.agrisence-a2 YOLO_AUTOINSTALL=False /tmp/agrisence-a2/run_a2.sh -m pytest -q -p tests_disease.parallel_s4.db_guard tests tests_disease -ra --tb=short --junitxml=docs/M3/parallel/A2/evidence/junit-full-regression-r2.xml` |
| Result | **6350 passed, 1 skipped, 0 failed, exit 0, 182.60 s** (1 pre-existing StarletteDeprecation warning) |
| Skip | pre-existing conditional `tests_disease/test_integration_contracts.py:181` (Ultralytics installed; full cucumber tested separately) |
| JUnit | `evidence/junit-full-regression-r2.xml`: tests=6351, failures=0, errors=0, skipped=1 — agrees |
| Guard | `DB_GUARD_JSON PASS` in-process (triple match on fresh exclusive lane DB); default DB absent after run |
| Protected | BEFORE `r2-protected-before.log` + AFTER `r2-protected-after.log`: 26/26 scientific, six component digests + rollbacks, V3/V4/core/Rule2/owner, matrix + generator `--check` — all MATCH, `failures: []` |
| Raw log | `evidence/raw/r2-full-regression.log` (literal command header + guard JSON + summary) |
| Attribution | R2 only; R1 6325P/1S + JUnit 6326 remain historical-only |

## CP02-R2 supplementary proofs

- Focused (pre-final): S4 lane **154 passed** (`r2-focused-s4.log`), `tests_disease`
  **239 passed, 1 skipped** (`r2-focused-disease.log`), shared/journey **74 passed**
  (`r2-focused-shared.log`).
- DB-safety controls: **15 negative + 1 positive = 16 passed** with per-case REASON codes
  and 5-line proofs (`r2b-db-guard-controls.log`).
- DB isolation proof PASS (`r2-db-proof.log`); real-inference capture exit 0
  (`r2-real-inference-capture.log`, frozen values, no accuracy claim).

## CP02-R3 single final full regression (post-executables; supersedes nothing above)

R2/R1 counts remain historical-only (R1 6325P/1S/1W, R2 6350P/1S/1W — never
attributed to R3). This section records THE one R3 final regression.

| Field | Value |
|---|---|
| Source | executable commit `71a9df1fabd70e75d938c0ddedcd270b30f7605c` (tree `6cd4969f17f02dc4ae9d0ac570b2a035021c0e88`; R3-A/B/D guard+wrapper, R3-C controls, R3-E sentinel binding, R3-F Rule5 fix, eight-condition doc) |
| Command | `env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH -u AGRISENCE_LANE_PROCESS_DIR /tmp/agrisence-a2/run_a2.sh -m tests_disease.parallel_s4.run_lane -- -q -p tests_disease.parallel_s4.db_guard tests tests_disease -ra --tb=short --junitxml=docs/M3/parallel/A2/evidence/junit-full-regression-r3.xml` (cwd backend root; direct redirection — pipeline status NOT_APPLICABLE) |
| Result | **6367 passed, 1 skipped, 0 failed, 0 errors, pytest exit 0, enclosing exit 0, wall 179 s** (pytest-reported 173.66 s) |
| Count reconciliation | R2 6350 + R3 new sentinel-identity tests 8 + controls net +9 (16→25) = 6367 — no count inflation; every R3 addition maps to an authorized control |
| Skip | pre-existing conditional `tests_disease/test_integration_contracts.py:181` (unchanged) |
| JUnit | `evidence/junit-full-regression-r3.xml`: tests=6368, failures=0, errors=0, skipped=1, time=173.364 — agrees with raw summary |
| Warnings | 2: StarletteDeprecation (pre-existing) + PytestAssertRewrite for `tests_disease.parallel_s4.db_guard` (expected: the pre-pytest gate imports the plugin module before pytest can rewrite asserts; benign, no test impact) |
| Assignment | trusted wrapper `run_lane` allocated fresh `/tmp/agrisence-a2-cp02/proc-fu8l2a71` (0700, uid-owned) and bound `AGRISENSE_DB_PATH`+`AGRISENCE_LANE_PROCESS_DIR`; pre-gate meta_path tripwire **CLEAN**; in-process guard attestation `DB_GUARD_JSON=PASS` with `CANONICAL_AGREEMENT=YES`, `SIDECAR_CONFINEMENT=YES`, `PROTECTED_DEFAULT_DATABASE_STATE=ABSENT`, `FORBIDDEN_VAR_VALUE=null` |
| Post-state | wrapper `default_db_state=ABSENT`, no stray objects in assignment dir; repo default DB ABSENT after all executions |
| Protected | BEFORE `r3-protected-before.log` + AFTER `r3-protected-after.log`: 26/26 scientific, six component digests + rollbacks, V3/V4/core/Rule2/owner, matrix + generator `--check` — all MATCH, `failures: []` |
| Raw log | `evidence/raw/r3-full-regression.log` (complete stdout/stderr + status block + summaries) |
| Identity record | `evidence/raw/r3-execution-identity.log` (contemporaneous: executable/tree/remote SHAs, clean-worktree observation, literal invocation, env membership, runtime identity, post-state) |
| Attribution | R3 only; R1/R2 counts remain historical-only |

## CP02-R3 focused verification (pre-final)

- DB-safety controls via wrapper: **25 passed** (`r3-controls.log`) — 23
  negatives (retained 15 with assignment binding + dangling/existing target
  symlink, dangling sidecar symlink, assignment unset, other-valid-dir
  parent, default-DB dangling symlink, startup-hook sitecustomize, wrapper
  earliest-boundary rejection) + 2 positives (fresh-dir attestation,
  wrapper collect-only boundary); each negative carries the five-line causal
  proof with an independent meta_path import tripwire.
- Sentinel identity + F03 + Rule5: **61 passed** (`r3-f03-sentinel-focused.log`).
- S4 lane: **171 passed** (`r3-focused-s4.log`); `tests_disease`
  **256 passed, 1 skipped** (`r3-focused-disease.log`); shared/journey
  **74 passed** (`r3-focused-shared.log`).
- DB isolation proof PASS tag=r3-final (`r3-db-proof.log`); real-inference
  capture exit 0 (`r3-real-inference-capture.log`, tomato 0.396649 /
  cucumber 0.2139 frozen anchors, no accuracy claim).
