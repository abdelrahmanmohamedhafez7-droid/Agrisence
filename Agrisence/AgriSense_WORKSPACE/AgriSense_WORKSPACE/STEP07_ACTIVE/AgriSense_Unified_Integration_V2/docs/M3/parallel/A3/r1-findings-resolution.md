# A3-CP01-R1 — Findings Resolution Record (F01–F05)

Scope: the five findings confirmed by central engineering after the A3-CP01
independent review. One finite corrective revision; no re-discovery, no runtime
rebuild, no new general-purpose security architecture, no application or test change.

| | |
|---|---|
| Starting HEAD | `3db532f0a6c49523e546a5016076e1872f578343` (expected and observed) |
| Preservation commit (R1-P1) | `e3cdee0ce6011ed8a70f1f8565c74afe01fa63df` |
| Executable candidate (F02–F04) | `163fd0646a90e9ed538203b2a11e698618762a19` |
| **Final tested executable** | **`30eba22772b9aa792f28ad3cd7b0ce26421bdf1c`**, tree `05b72003fc63fc1192e1291ba224440e0fd739e9` |
| Evidence commit | the commit that adds this record and `evidence/r1/**` |
| Runtime | reused unchanged (`RUNTIME_REBUILT=NO`); only the lane's own Python drivers changed |

Every result below was executed on `30eba22` through the corrected trusted launcher,
except where a finding is explicitly about an earlier stage (F01 is about the earlier
publication, F05 about the earlier documentation).

---

## F01 — Manifest members absent from the published tree

**Original finding.** The published `evidence-manifest.sha256` listed 31 members but only
26 existed in the published tree; five were missing:

```
docs/M3/parallel/A3/evidence/logs/controls-final.log
docs/M3/parallel/A3/evidence/logs/full-regression-final.log
docs/M3/parallel/A3/evidence/logs/inference-final.log
docs/M3/parallel/A3/evidence/logs/runtime-build-conclusion.txt
docs/M3/parallel/A3/evidence/logs/serve-final.log
```

**Actual reproduced behaviour.** Confirmed exactly. The manifest was produced by a
filesystem walk that ignores Git ignore rules, while `git add` honours them. Two
unanchored backend-root rules were responsible:

```
.gitignore:8: logs/    → the whole evidence/logs/ directory
.gitignore:12: *.log   → every .log file anywhere (found while staging this fix)
```

Measured: published manifest 31 entries, 26 members in `HEAD`, 27 tracked files under
`docs/M3/parallel/A3/` (26 + the manifest itself). `git check-ignore -v` names both rules.
No original record was ever lost — all five were present in the working tree.

**Correction.** Preservation-only commit `e3cdee0`, before any corrective implementation:
the five originals were recovered and verified **5/5 against their own recorded digests**
(`cef03684…`, `2b86e831…`, `3f3c0f3f…`, `452d7b0d…`, `441084ac…`) and staged with **named
`git add -f`** on exactly those paths. The historical manifest was preserved verbatim as
`evidence-manifest.cp01-historical.sha256` (31 entries, digest `6dc018e0…`, never rewritten).
Seventeen further surviving originals were published for the first time under
`evidence/historical/`: the 328-failure initial regression log, the 33/38 control run, both
pre-fix inference runs, all four server runs, the 2.6 MB native build transcript, the
archive-fetch log and the four A3 driver scripts — copied byte-for-byte, digests recorded.

**Evidence.** `evidence/historical-preservation-inventory.md`;
`evidence/historical/**`; `evidence/logs/**`; `evidence-manifest.cp01-historical.sha256`.
Sensitivity scan over all preserved records: no matches for private keys, cloud
credentials or token patterns.

**Remaining limitation.** The CP01 review was performed against a tree that was missing
those five logs; the preservation commit repairs the *record*, not the historical review.

---

## F02 — Q1 mandatory post-state was not fully enforced

**Original finding.** `a3_run.validate_post_state` verified identity and
app/store/PRAGMA agreement, but obtained the gate, tripwire and startup outcomes through
optional `payload.get(...)` calls, so a child could exit 0 with `gate_pass` false, a
non-empty tripwire or missing startup evidence and still be reported as success.

**Actual reproduced behaviour.** Reproduced with schema-complete synthetic post-states
(`a3_controls_r1.controls_q1_r1`). Before the correction, tampering with `gate_pass`,
`tripwire_hits`, `startup` or the launch evidence produced `post_state_status=PASS` and
overall `0` — the child was trusted.

**Correction (`a3_run.validate_post_state`).** The post-state is now a schema with
predicates. Required and enforced:

| Field | Requirement |
|---|---|
| `run_id`, `db_path`, `assigned_dir`, `interpreter`, `version` | present, `str`, equal to the parent's own values (`version` = 3.12.12) |
| `gate_pass` | `is True` (identity, not truthiness) → else `POST_STATE_GATE_NOT_PASSED` |
| `tripwire_hits` | `list` and empty → else `POST_STATE_TRIPWIRE_NONEMPTY` |
| `startup` | object with 11 required keys → else `POST_STATE_INCOMPLETE` / `_STARTUP_INCOMPLETE` |
| `startup.user_site_enabled` / `sitecustomize_loaded` / `usercustomize_loaded` / `pythonstartup_set` / `pythonhome_set` | each `is False` → specific `POST_STATE_*_ACTIVE` reason |
| `startup.app_modules_imported_before_gate` | `list`, empty |
| `startup.pth_files` + `startup.pth_verified` | every `.pth` must be in the pinned baseline **and** the child's digest must equal it → else `POST_STATE_PTH_UNVERIFIED` |
| `startup.problems` | absent/empty |
| `startup.launch` | `present is True`, `verdict == 'SUPPRESSED_OK'`, all three flags `True` → else `POST_STATE_LAUNCH_MISSING` / `_NOT_SUPPRESSED` |
| `mandatory_safety` | `gate=PASS`, `tripwire=EMPTY`, `startup=PASS`, `launch=SUPPRESSED_OK` → else `POST_STATE_SAFETY_NOT_SATISFIED` |
| `attestation.*` | unchanged, plus `matches is True` and one agreed path |
| parent-side | default DB and 3 sidecars absent; assignment holds only `state.sqlite3{,-wal,-shm,-journal}`; no symlink; no escape |

The parent re-derives every predicate from the raw fields. The child's
`mandatory_safety` string block is treated as *evidence*, never as authority.

**Causal controls (`Q1-R1-01 … 06`, all PASS, exit 5 where a failure is required):**

| Control | Child | Post-state | Overall | Reason |
|---|---|---|---|---|
| Q1-R1-01 `gate_pass=false` | 0 | FAIL | **5** | `POST_STATE_GATE_NOT_PASSED` |
| Q1-R1-02 `startup` removed | 0 | FAIL | **5** | `POST_STATE_INCOMPLETE` (`missing=["startup"]`) |
| Q1-R1-03 `tripwire_hits=["api"]` | 0 | FAIL | **5** | `POST_STATE_TRIPWIRE_NONEMPTY` |
| Q1-R1-04 `mandatory_safety.startup="FAIL"` | 0 | FAIL | **5** | `POST_STATE_SAFETY_NOT_SATISFIED` |
| Q1-R1-04b `startup.launch={}` | 0 | FAIL | **5** | `POST_STATE_LAUNCH_MISSING` |
| Q1-R1-04c `pth_verified={}` | 0 | FAIL | **5** | `POST_STATE_PTH_UNVERIFIED` |
| Q1-R1-04d `user_site_enabled=True` | 0 | FAIL | **5** | `POST_STATE_USER_SITE_ACTIVE` |
| Q1-R1-05 child exit 7, valid record | 7 | PASS | **7** (preserved) | — |
| Q1-R1-06 untampered positive | 0 | PASS | **0** | — |

Retained from CP01 and still passing: missing file, malformed, incomplete,
attestation mismatch, reserved caller variables, non-A3 interpreter.

**Evidence.** `evidence/r1/control-suite-r1.json` (71/71 PASS);
`evidence/r1/logs/controls-r1-final.log`.

---

## F03 — The real Q2 startup boundary

**Original finding.** The trusted wrapper started through ordinary Python startup, so
`site`/`sitecustomize`/`usercustomize`/`.pth`/`PYTHON*` injection could execute *before*
any validation; the tripwire recorded pre-gate imports but did not prevent them; the
early-import control imported `api` rather than a database-initialising stand-in; the
server driver launched an additional ordinary interpreter; and `distutils-precedence.pth`
was allowed by filename.

**Actual reproduced behaviour.** Confirmed. With `PYTHONPATH` pointing at a directory
containing a mutating `sitecustomize.py`, an ordinary `python -c` startup executed it and
created a database (recorded as the causality half of the control below).

**Correction.**

1. **New `a3_launch.py`** — every application-capable process is now started as
   `python -E -s -S -B a3_launch.py --mode <pytest|script|server> -- …`. With `-S`, `site`
   never runs: no `sitecustomize`, no `usercustomize`, no `.pth` processing, no
   site-packages, no user site; `-E` makes every `PYTHON*` variable inert (including
   `PYTHONPATH`, which is why an injected path cannot shadow `api`); `-B` replaces
   `PYTHONDONTWRITEBYTECODE`, which `-E` would have ignored.
2. The launcher asserts the flags actually took effect and that `site` never ran, then
   verifies the virtualenv by canonical path (owner, mode, `pyvenv.cfg`). Recorded fact:
   **under no-site startup CPython 3.12 does not detect the venv**, so `sys.prefix` is the
   base runtime; the launcher therefore derives site-packages explicitly and records the
   difference. No different interpreter and no system package is used.
3. **`a3_pth_baseline.json`** pins the SHA-256 of the bytes actually installed, with
   provenance ("a freeze of observed bytes, not authenticated historical evidence"). The
   launcher hashes every `.pth` before `site.addsitedir` sees it: unknown file, changed
   bytes, symlink, non-regular file or a missing baseline member is a hard rejection —
   approval is never by filename. `site.addsitedir` is then applied to that one verified
   directory, preserving standard `.pth` semantics (the setuptools distutils shim).
4. `sys.path` is constrained to the runtime, the venv, the launcher directory and (only
   **after** the gate) the backend root — so application roots are not importable before
   validation at all.
5. The tripwire and the fail-closed gate run before the backend root is added.
6. The wrapper refuses to run unless **it** was started suppressed
   (`LAUNCH_NOT_SUPPRESSED`, exit 3), and it launches every child through the launcher:
   pytest (`-p a3_pytest_plugin` added by the launcher), driver scripts, the **server
   grandchild** (`--mode server`, replacing the old `python -c` preamble), and the
   import-order probes (each now in its own suppressed process with its own disposable
   assignment). Only `--mode raw` — reserved for negative controls — uses a plain
   interpreter, and it is labelled `raw_mode_without_gate` in the wrapper record.
7. `a3_db_guard.startup_boundary()` now verifies `.pth` **bytes** (not names), rejects an
   application root shadowed by any earlier `sys.path` entry (`APP_ROOT_SHADOWED`), and
   records the launcher state.

**Prevention controls (each pairs prevention with executability of the same stand-in):**

| Injection | Through the launcher | Causality proof (unsuppressed) |
|---|---|---|
| `sitecustomize.py` on `PYTHONPATH` | exit 0, **no marker, no database created** | same stand-in executes and creates the database |
| executable `.pth` outside the baseline (fake runtime root) | exit 3 `LAUNCH_PTH_NOT_IN_BASELINE`, **no mutation** | `site.addsitedir` of that directory executes it and mutates |
| `usercustomize.py` in the user site | exit 0, `user_site_enabled=false`, **no mutation** | user-site machinery executes it and mutates |
| `PYTHONSTARTUP` script | exit 0, **no mutation** | direct `exec` of the same file mutates |
| `PYTHONPATH` shadow `api/` package | exit 0, attestation is the **real** `api.app`, **no mutation** | unsuppressed `import api` imports the shadow and mutates |
| `.pth` byte-modified **inside the real venv** | exit 3 `LAUNCH_PTH_DIGEST_MISMATCH`, **no mutation** | — (restored byte-identically and re-verified) |
| positive control | exit 0, `SUPPRESSED_OK`, `.pth` digest verified, real models load | — |

**Reported honestly.** Because `-E` makes `PYTHONHASHSEED` inert, the R1 runs have hash
randomization enabled (CP01 had `PYTHONHASHSEED=0`). This is recorded in the launcher
state (`pythonhashseed_honoured: false`) and had no effect on the result: 6196 passed.

**Evidence.** `evidence/r1/logs/controls-r1-final.log` (F03 section);
`scripts/f02_b3_2_runtime/parallel_a3/a3_launch.py`; `a3_pth_baseline.json`.

---

## F04 — Q3 original-path and TMPDIR safety

**Original finding.** `A3_ROOT` and the assignment parent-root were resolved before their
literal components were inspected, so a symlink or alias could be hidden by resolution;
`TMPDIR` used `mkdir(parents=True, exist_ok=True)` + `chmod` without verifying an existing
destination.

**Actual reproduced behaviour.** Confirmed: with `A3_ROOT="…/f04//a3-real"` the wrapper
normalised the path and ran successfully (control initially failed), and an existing
`0777` `TMPDIR` was silently repaired by `chmod`.

**Correction (`a3_run`).**

* `_literal_components()` splits the **raw** environment string and refuses a non-absolute
  path, an unnormalised path, `'.'`/`'..'` components, duplicate separators, and a
  relative path — before any `Path()` conversion (which would have normalised the alias
  away).
* `validate_literal_dir()` walks every component with `lstat`: a symlink anywhere in the
  chain, a non-directory, a foreign owner or group/other bits on the leaf is a rejection.
  A missing leaf may be **created 0700** only if the whole parent chain is real and safe.
  An unsafe existing destination is **rejected, never repaired**: nothing is `chmod`-ed,
  emptied or deleted.
* `ensure_tmpdir()` applies that rule to `TMPDIR`, which stays **below `/tmp`**
  (`/tmp/a3-tmp`) because the baseline `iot/f02_b1_preflight.py` requires its private
  sandboxes there. The `TMPDIR` inside the A3 root is not reintroduced.
* The database contract is unchanged: `AGRISENSE_DB_PATH` required,
  `AGRISENCE_DB_PATH` entirely absent (including empty), default database untouched.

**Controls (all PASS):**

| Control | Observed |
|---|---|
| symlinked `A3_ROOT` | exit 3 `A3_ROOT_UNSAFE` (raw path in the verdict) |
| symlinked assignment parent-root | exit 3 `ASSIGNMENT_ROOT_UNSAFE`; symlink still present, mode unchanged |
| duplicate separator `…//a3-real` | exit 3 `A3_ROOT_UNSAFE` |
| `..` component | exit 3 `A3_ROOT_UNSAFE` |
| relative path | exit 3 `A3_ROOT_UNSAFE` |
| existing `0777` TMPDIR | exit 3 `TMPDIR_PERMISSIONS_UNSAFE`; **mode 0777 before and after** (not repaired) |
| root-owned TMPDIR | exit 3 `TMPDIR_OWNERSHIP_UNSAFE`; **uid 0 before and after** |
| missing private leaf | accepted, created `0700` by this uid (`created: true`) |
| live `/tmp/a3-tmp` | real dir, `0700`, uid match, `realpath` equal |
| restart-token directory | `0700`, empty after the run |

**Evidence.** `evidence/r1/logs/controls-r1-final.log` (F04 section).

---

## F05 — Exact execution identity and evidence binding

**Original finding.** `regression-summary.md` recorded the historical tested tree as
`214b7b4…`. The actual historical tested tree is
`f8cce4e5be7659a76f0f35b898597709fe5ab6f7`.

**Actual reproduced behaviour.** Confirmed by inspection; `214b7b4…` does not correspond to
any object in the history of the tested executable.

**Correction.** The historical reference is corrected in `regression-summary.md`, and the
historical integrity snapshots keep their true identities:

```
HISTORICAL_INTEGRITY_BEFORE_HEAD=fecbd84d78f0ea01f12378301fb65aa262f05f01
HISTORICAL_INTEGRITY_AFTER_HEAD =044d915ee1c410c42b949534e7a6452712ab4e48
```

The intervening commit `044d915` modifies only the A3-owned wrapper (`TMPDIR` below
`/tmp`, the baseline sandbox prerequisite). **This is a documentation-identity defect, not
a scientific-artifact or application regression**, and it is not presented as one. No raw
historical evidence was edited.

**R1 binding.** The corrected executable was committed *before* the final verification:

| Item | Value |
|---|---|
| Candidate (F02–F04) | `163fd06` |
| Final tested executable | `30eba22` (tree `05b7200`) — launcher post-state fix for plain scripts |
| Before-execution integrity | `evidence/r1/integrity-r1-before.txt`, `snapshot_utc=2026-12-01T19:40:30Z`, `git_head=30eba22…` |
| After-execution integrity | `evidence/r1/integrity-r1-after.txt`, same `git_head`; **content identical** to `before` apart from the snapshot timestamp |
| Commands | `evidence/r1/execution-commands.txt` (literal) |

Executed on `30eba22`, each through the corrected launcher:

| Proof | Result |
|---|---|
| `pytest -q tests tests_disease -ra --tb=short` (wrapper `--mode pytest`) | **6196 passed, 1 skipped, 1 warning in 184.87 s**, wrapper exit **0**, post-state PASS |
| JUnit | `evidence/r1/junit-r1-final.xml` — 6197 testcases, 0 failures, 0 errors, 1 skipped |
| Control suite | **71/71 PASS**, exit 0 |
| Backend start/probe/stop/restart | start 1.02 s, 48 OpenAPI paths, 6×200 readings, evaluate 200 `monitoring_partial_without_image`, restart `same_file_identity=true`, 13 tables, persistence true, both phases `TERMINATED` (−15) |
| Real inference | tomato 79.342809 / 23.6 (`persistence_fallback`), CatBoost 23.632693; cucumber 19.917275 / 83.916804; tomato `Tomato___Leaf_Mold` 0.464331; cucumber `Powdery_Mildew` 0.2145; Rule 5 `inconclusive`, `guidance_only_no_actuation=true`; 14/14 artifact digests match |
| Import order | 3/3 exit 0 — `STARTUP_OK`; `DISEASE_OK→CLIMATE_OK→STARTUP_OK`; `CLIMATE_OK→DISEASE_OK→STARTUP_OK` |
| Generator `--check` | **MATCH** — regenerated output byte-identical to `config/f02_b3_2_feature_contracts.json`, exit 0, no diff output |

**Generator command provenance.** The canonical command is documented in
`docs/M3/M3_F_F02_B3_2_S1_R2/R3/R5_CLOSURE_EVIDENCE.md` and
`docs/M3/M3_F_F02_B3_2_MATRIX_INTEGRATION_EVIDENCE.md`:
`scripts/generate_f02_b3_2_partial_matrix.py --check`, which compares the regenerated JSON
with the committed file and exits 0 only when identical. R1 runs it **through the guarded
boundary**; the documented `-W ignore::SyntaxWarning` filter is not added by the launcher
(warning filters are not part of the safety boundary), so the script's pre-existing
`SyntaxWarning`s appear in the log and do not affect the verdict.

**RT01 / R12 disposition.** Archive-integrity and freeze identities were re-verified
unchanged (§ integrity). The historical incomplete R12 S3 strict-completion audit is
untouched and remains historically attributed: A3 does not own S3 closure and did not
change that audit, its expectations or its scope.

**Remaining limitation.** The R1 result is a *re-execution of the same scope on a corrected
executable*; it does not retroactively convert the CP01 run into a run of the R1 wrapper,
and CP01 remains reported as historical evidence with its own identity.

---

## Aggregate

| | |
|---|---|
| Changes | 6 modified + 5 new A3-owned Python/JSON files, 3 new documentation files, evidence only |
| Non-A3 paths touched | none; `.gitignore` unmodified |
| Runtime | reused; no native build, no package installation, freeze byte-identical, `pip check` 0 |
| Protected state | before/after snapshots identical; default DB and 3 sidecars absent |
| Failures preserved | the 328-failure CP01 regression, 33/38 controls, both inference failures, all four server runs, and the ten R1 intermediate defects this revision fixed |
