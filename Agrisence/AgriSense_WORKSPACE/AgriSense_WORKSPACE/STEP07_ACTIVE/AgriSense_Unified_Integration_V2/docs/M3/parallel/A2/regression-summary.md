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
