# A3-CP01-R2 — Findings Resolution Record (R2-A, R2-B, R2-C)

Scope: `R2_SCOPE=BRANCH_IDENTITY_SERVER_ATTESTATION_NONEMPTY_RESTART_ONLY`. F01, F02, the
accepted startup-prevention correction, F04 and F05 are retained unchanged and were not
reopened. This record supersedes the *blocker* status in
`r2-identity-and-blocker.md` (which remains as the honest R2-P1 record of the reset) but
does not alter any value in it.

| | |
|---|---|
| R2 starting HEAD (required) | `23566a3684c2ce058dae47c72f3010adc21a46bd` / tree `6ecda73d8a8fbf5d531697395d7a6e50aece0e1c` |
| **Tested executable (R2)** | **`c41657bda0b4a71b4e25022982a78b8dd908a0d1`**, tree `405590445682e948fd8ebc7db04cb0bc5d16e17d` |
| Evidence commit | the commit that publishes this record and `evidence/r2/**` |
| Runtime | rebuilt from the pinned archives (the pre-existing runtime had been destroyed); identity reproduced exactly |

---

## R2-A — Branch-publication discrepancy (A3-F06)

Values verified from the **remote** refs and the GitHub API (`evidence/r2/entry-gate.txt`):

```
APPROVED_BRANCH=arena/eb780cb6-agrisence        HEAD=23566a3684c2ce058dae47c72f3010adc21a46bd
INCORRECT_BRANCH=arena/eb780cb6-agrisense       HEAD=f27007e37a91555530d006f1c78f50c3e5657d0b
INCORRECT_BRANCH_AHEAD_OF_APPROVED=2   BEHIND=0   EXECUTABLE_DIFFERENCE=NONE (reproduced)
```

**Explanation.** Two publication channels existed at the same time. The session-level
publication uses the session's own reference name `arena/eb780cb6-agrisence`; this lane's
manual `git push` commands were typed `arena/eb780cb6-agrisense` and therefore created and
advanced a second ref carrying the same commit objects. The incorrect ref is exactly two
**documentation-only** commits ahead (`3b6e2cf` counter correction, `f27007e3`
ahead-count correction), touching only `coordination-packet.md` and
`evidence-manifest.sha256` — hence no executable difference.

**What cannot be established.** The per-ref update instants and actors are not recoverable:
the repository exposes no push-event history (`GET /repos/…/events` → empty list), no
server-side reflog is available to this lane, and the pre-reset local repository that held
the `HEAD` reflog was destroyed by the sandbox reset. The cause above is therefore stated as
*inferred from reproducible facts*; no intent, misconduct or tampering is asserted.

**Disposition.** Both refs preserved: the incorrect branch remains at `f27007e3` and has
received no new push, no fast-forward, no merge, no rebase, no deletion. All R2 publication
targeted `refs/heads/arena/eb780cb6-agrisence`, with the ref spelling verified immediately
before and after each push. The two doc-only corrections that only exist on the incorrect
branch (packet counters, remote-verification record) were re-established on the approved
branch through normal scoped commits.

```
A3_F06=RESOLVED_WITH_DOCUMENTED_HISTORICAL_LIMITATION
```

---

## R2-B — Actual serving-process database attestation

### Implementation (server-specific only)

`a3_launch.py --mode server` now writes an atomic (temp + `os.replace`, mode `0600`)
`a3-server-db-attestation-v1` record **before** uvicorn is started, derived inside the
serving process from the imported `api.app`, its `store` and *that store's own connection*
— never from a parent-side SQLite connection. It fails closed if its own safety verdict is
not `PASS`.

`a3_serve.py` validates every record itself before accepting a process as ready:
presence, schema, completeness, PID, phase, run/assignment identity, interpreter and
Python version, gate, suppression verdict, safety verdict, tripwire, `gate_pass` flag,
startup block, DB env name/value, forbidden-variable absence, app/store/expected-DB
agreement, `PRAGMA database_list`/`main` agreement and the database file identity
(`dev`,`ino`). HTTP 200 can no longer convert absent or invalid evidence into success; the
readiness verdict is `ready AND attestation.ok`.

### Actual records (real processes, `evidence/r2/backend-restart-r2.json`)

| Field | INITIAL | CONTROLLED_RESTART |
|---|---|---|
| `SERVER_PHASE` | `INITIAL` | `CONTROLLED_RESTART` |
| `SERVER_PID` | **32780** | **32786** |
| `RUN_ID` | `d4ad30ef41a4432598486703395f9824` | same |
| `ASSIGNMENT_ID` | `a3-d4ad30ef-iyu60zy8` | same |
| `ASSIGNED_DIR` | `/home/user/agrisence-a3/db-assignments/a3-d4ad30ef-iyu60zy8` | same |
| `INTERPRETER` | `/home/user/agrisence-a3/runtime/venv/bin/python` | same |
| `PYTHON_VERSION` | `3.12.12` | `3.12.12` |
| `STARTUP_SUPPRESSION` | `SUPPRESSED_OK` | `SUPPRESSED_OK` |
| `STARTUP_GATE` | `A3_DB_GUARD=PASS`, `REASON=None`, `startup_problems=None` | same |
| `DB_ENV_NAME` | `AGRISENSE_DB_PATH` | same |
| `DB_ENV_VALUE` | `<assignment>/state.sqlite3` | same |
| `FORBIDDEN_DB_VARIABLE_ABSENT` | `True` | `True` |
| `APP_DB_PATH` | `<assignment>/state.sqlite3` | same |
| `STORE_DB_PATH` | `<assignment>/state.sqlite3` | same |
| `SQLITE_PRAGMA_MAIN` | `[0, 'main', '<assignment>/state.sqlite3']` | same |
| `EXPECTED_DISPOSABLE_DB` | `<assignment>/state.sqlite3` | same |
| `DATABASE_FILE_IDENTITY` | `dev=65024 ino=1575347 size=151552` | `dev=65024 ino=1575347 size=151552` |
| `MANDATORY_SERVER_SAFETY` | `gate=PASS tripwire=EMPTY startup=PASS launch=SUPPRESSED_OK db_agreement=PASS forbidden_variable=ABSENT verdict=PASS` | same |

`DISTINCT_ACTUAL_SERVER_PIDS=True` (32780 ≠ 32786). Parent validation:
`attestation.ok=True, reason=None` for both phases. Raw records:
`evidence/r2/server-attestations/*.json`.

### Finite causal controls — 17/17 PASS (`evidence/r2/control-suite-r2.json`)

| Partition | Control | Observed verdict |
|---|---|---|
| missing | R2-01 no file | `SERVER_ATTESTATION_MISSING` |
| malformed | R2-02 truncated JSON | `SERVER_ATTESTATION_MALFORMED` |
| incomplete | R2-03 `STARTUP_GATE` removed | `SERVER_ATTESTATION_INCOMPLETE` |
| incomplete | R2-03b `startup` block removed | `SERVER_ATTESTATION_STARTUP_INCOMPLETE` |
| identity | R2-04 wrong PID | `SERVER_ATTESTATION_PID_MISMATCH` |
| identity | R2-04b wrong run | `SERVER_ATTESTATION_RUN_MISMATCH` |
| identity | R2-04c wrong assignment | `SERVER_ATTESTATION_ASSIGNMENT_MISMATCH` |
| identity | R2-04d wrong phase | `SERVER_ATTESTATION_PHASE_MISMATCH` |
| disagreement | R2-05 app path | `SERVER_ATTESTATION_DB_DISAGREEMENT` |
| disagreement | R2-05b store path | `SERVER_ATTESTATION_DB_DISAGREEMENT` |
| disagreement | R2-05c PRAGMA main | `SERVER_ATTESTATION_PRAGMA_DISAGREEMENT` |
| disagreement | R2-05d forbidden variable reported present | `SERVER_ATTESTATION_FORBIDDEN_VARIABLE_PRESENT` |
| failed safety | R2-06 `verdict=FAIL` | `SERVER_ATTESTATION_SAFETY_NOT_SATISFIED` |
| failed safety | R2-06b gate failed | `SERVER_ATTESTATION_GATE_NOT_PASSED` |
| failed safety | R2-06c tripwire nonempty | `SERVER_ATTESTATION_TRIPWIRE_NONEMPTY` |
| failed safety | R2-06d file identity mismatch | `SERVER_ATTESTATION_DB_IDENTITY_MISMATCH` |
| positive | R2-07 complete record | accepted (`ok=True`) |

All controls use synthetic stand-ins in a throw-away directory; none starts a server, and
none touches the repository default database or any historical database. The aggregate
suite is now **89/89 PASS** (71 retained + 17 R2 partitions + 1 partition summary).

```
A3_F03_SERVER_PROCESS_ATTESTATION=RESOLVED
```

---

## R2-C — Nonempty application-state persistence across restart

**Operation (selected from the existing contract and its baseline fixture, not invented):**

```
POST /api/v1/irrigation/confirmed-dose      (header x-agrisence-trusted-adapter-token)
GET  /api/v1/irrigation/state?crop&medium&moisture_method&local_datetime
```

fixture: `tests/test_api_persistence.py::test_irrigation_state_api_persists_confirmed_dose_and_rejects_duplicate`.
The recorded event is a **measured, already-delivered** dose — an observation, not an
actuation command; no pump, valve or fan is addressed and no physical authority is used.

**Executed sequence and observed results** (`evidence/r2/backend-restart-r2.json`):

| Step | Observation |
|---|---|
| 1. allocate private disposable DB | `<A3_ROOT>/db-assignments/a3-d4ad30ef-iyu60zy8/state.sqlite3` |
| 2. start initial guarded server | ready in 1.02 s, PID 32780, attestation `ok` |
| 4. loopback app ready | `/api/v1/health` 200, 48 OpenAPI paths |
| 5. durable application write | `POST /api/v1/irrigation/confirmed-dose` → **200** |
| 7. read back through the contract | `GET /api/v1/irrigation/state` → **200**, `daily_used_ml=150.0, cycle_used_ml=150.0, last_dose_ml=150.0, prev_moisture_vwc_pct=28.0` |
| 8. record identity | `event_id=a3-r2-confirmed-dose-d4ad30ef41a4432598486703395f9824`, `crop=tomato`, `medium=peat_perlite`, `moisture_method=capacitive_calibrated`, scope `farm=None, plot=None` (legacy unscoped partition, as in the fixture) |
| 9. normal shutdown | `TERMINATED` (exit −15) |
| 10. controlled restart | single-use token, same disposable DB, ready in 1.02 s, PID **32786** |
| 11. second attestation | `CONTROLLED_RESTART`, `ok`, distinct PID |
| 12. file identity retained | `dev=65024 ino=1575347` identical in both records; `same_file_identity=True` |
| 13–15. retrieve the same record | `GET /api/v1/irrigation/state` → **200**, identical four values |
| 15. nonempty durable state | `irrigation_events=1`, `irrigation_states=1`; `nonempty_tables_after_restart=[irrigation_events, irrigation_states]` |
| 16. shutdown + integrity | `TERMINATED` (exit −15); protected integrity unchanged |

```
NONEMPTY_RECORD_CREATED=YES (event_id above)
NONEMPTY_RECORD_RETRIEVED_AFTER_RESTART=YES (values identical before and after)
RECORD_IDENTITY_AND_VALUES_MATCH=YES
SAME_DATABASE_FILE_IDENTITY=YES
A3_NONEMPTY_RESTART_PERSISTENCE=RESOLVED
```

**Historical evidence unchanged.** The R1 backend run and its zero row counts are untouched
and are not relabelled. The historical `GET /api/v1/irrigation/state` **422** in that run is
now explained without being reinterpreted: the endpoint requires a `crop` selector (and the
write path additionally requires the trusted-adapter token), so the earlier parameterless
probe was rejected by the application's own contract. Row-count equality is retained only
as corroboration; the proof of persistence is the application-level retrieval.

**Physical authority: NONE.** Loopback only, private disposable database, synthetic input,
non-actuating operation, no hardware, no production data, no external service.

---

## Runtime recovery (necessary because the runtime had been destroyed)

The R2-P1 record documents that `/home/user/agrisence-a3` no longer existed. The recovery
cycle was authorised and executed with the **unmodified** committed recipe:

1. private roots recreated (`0700`, `umask 077`), `TMPDIR=/tmp/a3-tmp` (`0700`);
2. build tools bootstrapped with the documented pins (meson 1.9.2, ninja, pkg-config 3.0.7);
3. **all 11 source archives re-fetched and verified byte-identical** to the committed pins;
4. `runtime.sh --build` (zlib → OpenSSL → SQLite → bzip2 → lzma/libffi → CPython 3.12.12 →
   venv → xorgproto/GLVND → wheel installs under the CP06-2 constraints) → `BUILD_EXIT=0`;
5. independent verification afterwards.

| Identity | Required | Reproduced |
|---|---|---|
| CPython | 3.12.12 | **3.12.12** |
| SQLite | 3.50.4 (`2025-07-30 19:33:53 4d8adfb3…`) | **identical** |
| OpenSSL | 3.0.20 (7 Apr 2026) | **identical** |
| zlib | 1.3.1 / 1.3.1 | **identical** |
| GLVND | 1.6.0 | **1.6.0**, `libGLX.so.0` from `runtime/deps` |
| torch / torchvision | 2.11.0+cu130 / 0.26.0+cu130 | **identical**, `cuda_available=False` |
| tensorflow / cv2 | 2.20.0 / 5.1.0 | **identical** |
| package freeze | 123 entries, `75d305cf…339597` | **byte-identical** (`FREEZE_BYTE_IDENTICAL=YES`) |
| `pip check` | clean | exit 0 |
| preflight | PASS | `LOCAL_RUNTIME_PREFLIGHT=PASS` |
| `.pth` bytes | `2638ce9e…f5d224` | **identical** |

Record: `evidence/r2/runtime-rebuild-r2.txt`. The 2.5 MB native-build transcript is
deliberately not committed.

---

## Regression disposition (Section 8.1 — preferred server-only correction)

Measured difference between the R1 tested executable and the R2 candidate
(`evidence/r2/executable-difference.txt`):

| Artifact | Status |
|---|---|
| `a3_bootstrap.py`, `a3_db_guard.py`, `a3_pytest_plugin.py`, `a3_pth_baseline.json`, `a3_run.py`, `a3_infer.py`, `a3_probe.py`, `a3_f04_probe.py` | **UNCHANGED** |
| `a3_launch.py` `main()`, `assert_suppressed`, `verify_venv`, `verify_pth_baseline`, `activate_site`, `constrain_path`, pytest dispatch branch | **byte-identical** |
| `a3_launch.py` server dispatch branch | changed (new `write_server_attestation`, attestation before uvicorn) |
| `a3_serve.py`, `a3_controls.py`, `a3_controls_r2.py` | changed/added (server driver + controls only) |

Therefore:

```
R2_EXECUTABLE_CHANGE_SCOPE=SERVER_SPECIFIC_ONLY
COMMON_PYTEST_BOUNDARY_CHANGED=NO
COMMON_GATE_CHANGED=NO
RUNTIME_BEHAVIOUR_CHANGED=NO (same interpreter, same 123-package freeze, unchanged .pth baseline)
FULL_REGRESSION_DISPOSITION=RETAIN_ACCEPTED_R1_RESULT_WITH_FOCUSED_R2_VERIFICATION
R2_FOCUSED_VERIFICATION=PASS (89/89 controls, initial startup, controlled restart, nonempty persistence,
                             generator-independent; no full-suite rerun performed)
```

The R1 result stays attributed to `30eba22772b9aa792f28ad3cd7b0ce26421bdf1c` /
`6196 passed, 1 skipped, 1 warning` / `71 of 71 controls`. **No R2 test-suite execution is
claimed**, and the historical counts were not re-run or forced.

---

## Protected integrity across the R2 execution

> **Closeout correction (item C) — chronology of these two snapshots.** The two retained
> files are **not** a same-executable pair, and this document originally described them
> imprecisely. Their true identities are:
>
> | Snapshot | Captured HEAD | Captured tree | State at capture |
> |---|---|---|---|
> | `integrity-r2-before.txt` | `4622f0542a238f8389d586899cf17603138cd88b` | `b3814755062111aa2984ecd795ebb266f3fb90ca` | the four R2 executable files were still **modified/untracked in the worktree** — the candidate had not yet been committed |
> | `integrity-r2-after.txt` | `c41657bda0b4a71b4e25022982a78b8dd908a0d1` | `405590445682e948fd8ebc7db04cb0bc5d16e17d` | the R2 tested executable, worktree clean |
>
> So the before snapshot was taken **before** the candidate commit, not after it, and the
> pair spans two commit identities. Both files are preserved **unchanged** (headers,
> timestamps, commit identities and contents untouched). The continuation error was in the
> narrative binding, not in the measured values: every protected artifact value is identical
> in both snapshots, and `git diff --name-only 4622f05 c41657b` shows the four A3 executable
> files and nothing else — no scientific artifact, registry, requirement, shared runtime
> script or application file. **This is an evidence-binding documentation defect, not a
> scientific-artifact mutation and not an application regression.** The final closeout
> establishes a genuinely same-executable before/after pair (see
> `closeout-findings-resolution.md` §C).

`evidence/r2/integrity-r2-before.txt` and `integrity-r2-after.txt`, taken either side of the
R2 execution:

* 26 protected scientific artifacts: **26/26 OK**, manifest digest `f5adec18…`;
* six registered core component identities: **6/6 `match=True`** (rule1 `efa6549e…`,
  rule2 `f1d23b18…`, rule3 `fb4cf7ef…`, rule4 `fd034585…`, rule5 `013516d5…`,
  rule5_guidance `31d9f845…`), `previous_active` unchanged;
* `component_registry.json` `d40a6374…`, `model_registry.json` `293a9628…`;
* V3 `46d4a1d4…` and V4 `61d2ec02…` frozen;
* requirements and both recorded freezes unchanged; live freeze `75d305cf…` identical;
* shared runtime scripts: same four git blobs (`08cb0a79…`, `aa39cf30…`, `5d01047b…`,
  `0a6c4b64…`) — the rebuild used them **unmodified**;
* owner inventory and Rule2 artifacts unchanged;
* application default database and all sidecars **ABSENT**; protected external
  destinations absent.

The only differences between the two snapshots are the recorded `git_head`/`git_tree`
(`4622f05` → `c41657b`), the `tracked_file_count` (+1 = the new `a3_controls_r2.py`) and the
worktree-status lines — i.e. the candidate commit itself (see the chronology correction
above). No protected path differs between `4622f05` and `c41657b`
(`git diff --name-only` → the four A3 files only).

---

## Verdict

```
A3_F01=ACCEPTED_RETAINED
A3_F02=ACCEPTED_RETAINED
A3_F03_STARTUP_PREVENTION=ACCEPTED_RETAINED
A3_F03_SERVER_PROCESS_ATTESTATION=RESOLVED (own-process records, parent-validated, 17 causal partitions)
A3_F04=ACCEPTED_BOUNDED_RETAINED
A3_F05=ACCEPTED_RETAINED
A3_F06=RESOLVED_WITH_DOCUMENTED_HISTORICAL_LIMITATION
A3_NONEMPTY_RESTART_PERSISTENCE=RESOLVED (application-level retrieval across a controlled restart)
A3_FINAL_ACCEPTANCE=PENDING_INDEPENDENT_AND_CENTRAL_REVIEW
FINAL_COMBINED_RELEASE_RETEST=PENDING
```
