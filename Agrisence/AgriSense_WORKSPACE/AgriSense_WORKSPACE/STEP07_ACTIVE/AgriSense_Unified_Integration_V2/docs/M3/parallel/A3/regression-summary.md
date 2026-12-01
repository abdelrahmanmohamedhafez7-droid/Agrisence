# A3 — Regression Summary

Lane: **A3**. Two runs are recorded here and they are never conflated:

* **CP01 (historical)** — executable `044d915ee1c410c42b949534e7a6452712ab4e48`,
  tree `f8cce4e5be7659a76f0f35b898597709fe5ab6f7`, the CP01 wrapper before the R1
  corrections. This run is historical evidence of *that* executable.
  *(R1/F05: an earlier revision of this file recorded the tree as `214b7b4…`. That was a
  documentation error — no such object exists in this history. The correct tested tree is
  `f8cce4e5…`. The historical integrity snapshots keep their true identities:
  before = `fecbd84d78f0ea01f12378301fb65aa262f05f01`, after = `044d915e…`; the
  intervening commit `044d915` changes only the A3-owned wrapper's `TMPDIR` to satisfy the
  baseline `/tmp` sandbox prerequisite. This was an identity/documentation defect, not a
  scientific-artifact or application regression, and it is not characterised as one.)*
* **CP01-R1 (current)** — executable `30eba22772b9aa792f28ad3cd7b0ce26421bdf1c`,
  tree `05b72003fc63fc1192e1291ba224440e0fd739e9`, the corrected launcher and post-state
  schema. See §6. The CP01 result is **not** relabelled as a run of the R1 wrapper.

---

## 1. Mandatory full backend regression

Literal command (run from the backend root, through the trusted wrapper, exact
interpreter, `pipefail` semantics via the wrapper's own status capture):

```bash
/home/user/agrisence-a3/runtime/venv/bin/python \
  scripts/f02_b3_2_runtime/parallel_a3/a3_run.py --mode pytest --label full-regression-final -- \
  -q tests tests_disease -ra --tb=short --junitxml=<A3_ROOT>/evidence/junit-full-regression.xml
```

| Field | Value |
|---|---|
| Child (pytest) exit status | `0` |
| Post-state status | `PASS` |
| **Overall wrapper status** | **`0`** |
| Result line | `6196 passed, 1 skipped, 1 warning in 195.61s (0:03:15)` |
| Wrapper wall clock (incl. gate + post-state) | 199.008 s |
| Skip | `tests_disease/test_integration_contracts.py:181` — "Ultralytics installed; test the full cucumber model separately" (conditional skip, expected) |
| Warning | 1 (the same single warning class recorded historically) |
| Failures / errors | 0 / 0 |
| JUnit | `evidence/execution/junit-full-regression.xml` (888 KB) |
| Raw log | `evidence/logs/full-regression-final.log` |
| Run id | `bbd21358f57d47558281c874ca9ebc65` |

**Comparison with the historical R12 result** (6196 passed, one conditional skip,
one warning, exit 0): identical counts and identical exit status, now produced on a
runtime that was rebuilt from verified source archives in a fresh sandbox instead of
a pre-existing local environment. The counts are recorded as comparison evidence,
not as a target that was forced.

### 1.1 The database attestation attached to that run

The wrapper's mandatory post-state (Q1) for this exact run:

```
gate_pass          : true
attestation.app_db_path   : <A3_ROOT>/db-assignments/a3-bbd21358-u5fe2lel/state.sqlite3
attestation.store_db_path : (identical)
attestation.pragma_main   : (identical)
attestation.matches       : true
assignment entries        : ["state.sqlite3"]      ← nothing else was created
startup.app_modules_imported_before_gate : []
startup.sitecustomize_loaded / usercustomize_loaded : false / false
startup.pth_files         : [venv …/distutils-precedence.pth]   (venv baseline)
tripwire_hits             : []
```

The repository default database and its sidecars remained absent throughout, and the
assigned directory contained exactly one file.

---

## 2. A3-local finite control suite

```bash
/home/user/agrisence-a3/runtime/venv/bin/python \
  scripts/f02_b3_2_runtime/parallel_a3/a3_controls.py
```

`A3_CONTROLS=PASS`, **39 controls, 39 passed, 0 failed**, 3.8 s.
Machine-readable record: `evidence/execution/control-suite.json`.

Coverage by partition (each control asserts an exact exit status *and* rejection reason):

| Partition | Controls |
|---|---|
| Q3 assignment parent-root | safe root accepted; group/other permissions rejected; symlinked root rejected; wrong-ownership root rejected; missing root rejected |
| Database variables | missing correct var; forbidden var present; forbidden var present-but-empty; conflicting variables |
| Path shape | relative path; non-canonical (`/.`) path |
| Assignment binding | missing assignment; assignment outside trusted root; **sibling** assignment |
| Destinations | protected prefix (`/tmp/agrisence-…`); repository default destination; pre-existing default database |
| Symlinks / pre-existing | dangling target symlink; dangling sidecar symlink; pre-existing target; pre-existing sidecar; symlinked assignment; symlinked assignment-alias parent |
| Q2 startup boundary | `sitecustomize` injection; executable `.pth`; user-site state; `PYTHONSTARTUP`; pre-gate application import via tripwire; proof that the rejected import created no database |
| Q1 post-state enforcement | child 0 + missing post-state; malformed; incomplete; failing app/store/PRAGMA attestation; child exit 7 preserved; positive end-to-end control; caller-supplied DB variable rejected; non-A3 interpreter rejected |
| Isolation | A/B independent per-process database isolation |
| Global | repository default database untouched by the whole suite |

---

## 3. Runtime-sensitive focused and real-model execution

| Execution | Label | Child status | Post-state | Overall |
|---|---|---|---|---|
| Real inference (tomato/cucumber climate + disease + Rule 5 + import orders) | `real-inference` | 0 | PASS | 0 |
| Backend start/stop/probe/restart over loopback HTTP | `backend-startup` | 0 | PASS | 0 |
| Focused re-run of the modules affected by the TMPDIR finding | `focused-tmpdir-fix` | 0 | PASS | 0 (105 passed) |
| Full backend regression | `full-regression-final` | 0 | PASS | 0 |

Details: `CLEAN_RUNTIME_CANDIDATE_REPORT.md` §4–§5 and
`database-isolation-evidence.md`.

---

## 4. Preserved failures and their dispositions

Nothing was deleted to make the result look clean. Both intermediate failures are
recorded with their actual cause and disposition.

### 4.1 First full regression attempt — 328 failed, 5868 passed (exit 1)

* Raw log: `$A3_ROOT/logs/full-regression.log` (ephemeral; the failure signature is
  reproduced below and in the commit message of `044d915`).
* Cause: the A3 wrapper set `TMPDIR` inside the A3 root. The baseline's own
  `iot/f02_b1_preflight.py::_private_sandbox` refuses any private database sandbox
  that is not below `/tmp`, so 328 baseline tests failed closed with
  `SnapshotRejected: sandbox must be a private owned directory below /tmp`.
* Classification: **A3 harness configuration defect, not an application regression.**
* Disposition: `TMPDIR=/tmp/a3-tmp` (0700, owned by this uid, disjoint from every
  historical `/tmp/agrisence-*` destination). Focused re-run of the three affected
  modules: 105 passed. Committed as `044d915`; the full regression was then re-run
  **on that exact commit** with the result above.

### 4.2 Real-inference driver, first attempt — exit 1

* Cause: the driver imported `agrisense.rule5_guidance` directly, which requires the
  vendored rules directory on `sys.path` and therefore raises
  `ModuleNotFoundError: No module named 'common'` when imported standalone.
* Classification: driver bug (wrong entry point), not an application defect.
* Disposition: the driver now calls the application's own supported entry point
  `agrisense.rules_bridge.evaluate_rule(5, payload)` — the same call
  `api/app.py::evaluate_disease_rule_only` makes.

### 4.3 Inference re-runs after the controlled-restart and artifact-record fixes

* `a3_serve.py` first attempt failed closed on a polling `ConnectionRefusedError`
  (treated as a crash instead of a polling outcome); fixed to treat `URLError` as
  "not listening yet". The phase-2 restart then failed closed with guard exit 3
  because the disposable database already existed — which is the guard behaving
  correctly. Disposition: a single-use, token-bound controlled-restart allowance
  (see `database-isolation-evidence.md` §5), not a weakening of ordinary
  fresh-target safety.
* Artifact-identity extraction initially reported 0 entries because the registry
  layout is `models.<crop>.<version>`; fixed, and the tomato climate artifacts were
  added from their recorded identities in `M3_B_RUNTIME_REPRODUCIBILITY.md`.

## 5. What this does *not* claim

* The R12 strict completion audit's known incomplete global S3 obligations are
  **not** closed, suppressed or re-scoped by A3. No audit file was modified.
* Windows execution, LFS byte-integrity across platforms, external-client
  interoperability, Gate SW/FULL, S4/S5 integration and production readiness are
  outside this lane and are not asserted.
* RT02 and `M3-B-RUNTIME-EXCEPTION-001` remain open; A3 does not self-close them.


---

## 6. A3-CP01-R1 re-execution (corrected executable)

Executed on the exact committed executable `30eba22772b9aa792f28ad3cd7b0ce26421bdf1c`
(tree `05b72003…`) through the corrected startup-suppressed launcher:

```bash
<A3_PY> -E -s -S -B scripts/f02_b3_2_runtime/parallel_a3/a3_run.py \
  --mode pytest --label full-regression-r1-final -- \
  -q tests tests_disease -ra --tb=short \
  --junitxml=/home/user/agrisence-a3/evidence/junit-r1-final.xml
```

| Field | CP01 (`044d915`) | **R1 (`30eba22`)** |
|---|---|---|
| Result line | `6196 passed, 1 skipped, 1 warning in 195.61s` | **`6196 passed, 1 skipped, 1 warning in 184.87s`** |
| Child (pytest) exit | 0 | **0** |
| Post-state | PASS | **PASS** (now schema-enforced) |
| Overall wrapper exit | 0 | **0** |
| JUnit testcases / failures / errors / skipped | 6197 / 0 / 0 / 1 | **6197 / 0 / 0 / 1** |
| Startup mode | ordinary Python startup | **`-E -s -S -B` + verified `.pth` bytes + explicit init** |
| `mandatory_safety` | not emitted | `gate=PASS, tripwire=EMPTY, startup=PASS, launch=SUPPRESSED_OK` |
| Hash seed | `PYTHONHASHSEED=0` honoured | randomization active (`-E` makes the variable inert) — recorded, no effect on the result |

The identical test counts are reported as observed, not forced: no test, expectation or
dependency was modified, and the counts were not targeted.

Full raw log: `evidence/r1/logs/full-regression-r1-final.log` (inside
`evidence/r1/logs/r1-final-sequence.log`); JUnit: `evidence/r1/junit-r1-final.xml`;
wrapper JSON: `evidence/r1/wrapper-final-full-regression-r1-final.json`.
