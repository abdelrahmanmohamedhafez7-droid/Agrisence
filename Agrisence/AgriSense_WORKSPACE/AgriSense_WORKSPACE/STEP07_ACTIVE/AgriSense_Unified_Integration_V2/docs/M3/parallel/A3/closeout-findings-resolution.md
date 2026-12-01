# A3 — Final Finite Closeout Record (A, B, C)

```
A3_FINAL_CLOSEOUT=AUTHORIZED
SCOPE=SERVER_VALIDATOR_CONSISTENCY_RECOVERY_EVIDENCE_INTEGRITY_BINDING_ONLY
```

No accepted stage or finding was reopened. Two server-specific validator corrections, one
preservation action, one documentation-identity correction — and one focused verification on
the exact committed executable.

| | |
|---|---|
| Closeout starting HEAD (required) | `365f039f6a7fc55e6b18987a2fc6a246aefb5e7c` / tree `725aae5b5230568baa032ecf974a8a9314822c61` |
| Preservation commit (item B) | `9d830b728791ece002da470e2c2a08e113719bc2` |
| **Final closeout executable (tested)** | **`697f140e8cdc3cb4715f5704aedce6ba84b636c0`** |
| **Tested tree** | **`507a0e69fd0ba179fdcfffda11ed5e9a77b70d39`** |
| Evidence commit | the commit that publishes this record and `evidence/closeout/**` |
| Worktree at every capture | clean |

---

## B — Preservation of the recovered runtime and its original recovery records

The runtime survived this closeout (it was rebuilt in R2 after the sandbox reset that
destroyed the original). Published **unmodified**, in preservation commit `9d830b7`,
before any implementation:

| Artifact | Identity |
|---|---|
| `evidence/closeout/recovery/runtime-build.log` | the original native build transcript — **2,595,860 bytes, 11,466 lines**, sha256 `3e06963719459b379b9d39263a5a71c71e10726f71d3112df7383461449bff4b` (the record the R2 summary described as "deliberately not committed") |
| `evidence/closeout/recovery/runtime-identity-closeout.txt` | interpreter invocation/resolved path, **actual** executable digest, CPython build identity, native identities and linkage, freeze comparison, `pip check`, preflight, `.pth` identity |
| `evidence/closeout/recovery/recovery-environment-closeout.txt` | destination ownership/safety, disk and inode capacity, build-tool identity and provenance, compiler/linker identity, archive verification and package batches verbatim, preflight |
| `evidence/closeout/recovery/integrity-retained-procedure.sh` | the retained integrity procedure (reconstructed after the reset to the recorded format, used unchanged since) |

**Interpreter identity (actual, not expected):**

```
interpreter invocation : /home/user/agrisence-a3/runtime/venv/bin/python
resolved path          : /home/user/agrisence-a3/runtime/python312/bin/python3.12
resolved executable    : sha256 3a411c3157e9884bae358f2298d1c6af299e6b17fbf387423cdd40aa6c4c471b
                         31,457,256 bytes, mode 755, uid/gid 1001, mtime 2026-12-01 22:08:56Z
--version              : Python 3.12.12
build                  : ('main', 'Dec  1 2026 22:08:47') GCC 12.2.0
platform               : Linux-6.1.158+-x86_64-with-glibc2.36
prefix / base_prefix   : …/runtime/venv / …/runtime/python312
```

Runtime identities re-verified, all matching the required values: CPython 3.12.12, SQLite
3.50.4 (`2025-07-30 19:33:53 4d8adfb3…`), OpenSSL 3.0.20, zlib 1.3.1/1.3.1, GLVND 1.6.0
(built from the pinned `e31dd714…` archive; `libGLX.so.0` served from `runtime/deps`),
torch 2.11.0+cu130 / torchvision 0.26.0+cu130 / TF 2.20.0 / cv2 5.1.0. Native linkage:
`_ssl → deps/lib64/libssl.so.3`, `_sqlite3 → deps/lib/libsqlite3.so.0`,
`zlib → deps/lib/libz.so.1`, `libGL → deps/lib/libGLX.so.0`. Freeze: **123 entries,
`75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`, byte-identical** to the
committed baseline. `pip check` exit 0. `LOCAL_RUNTIME_PREFLIGHT=PASS`. `.pth`:
`distutils-precedence.pth`, 151 B, `2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224`
— the pinned value.

**Explicit limitation, stated rather than glossed:** the rebuilt interpreter is **not**
claimed to be byte-identical to the original CP01/R1 native executable. Version, native
library versions, package freeze and `.pth` bytes match exactly; the original binary was
destroyed with the previous sandbox and cannot be compared. No new native build was
performed in this closeout (`NEW_NATIVE_BUILD=NO`).

**Nothing was missing.** Every record above existed at closeout entry; no original was
fabricated, regenerated or back-filled.

---

## A — Server-validator consistency (the two corrections)

Only `a3_serve.py` (validator) and `a3_controls_r2.py` (controls) changed. `a3_launch.py`,
`a3_bootstrap.py`, `a3_db_guard.py`, `a3_pytest_plugin.py`, `a3_pth_baseline.json`,
`a3_run.py` and `a3_infer.py` are byte-identical to the accepted R2 executable.

### A1 — every mandatory safety predicate is enforced

`REQUIRED_SAFETY` declares the seven members the producer emits with their exact successful
values, and the validator checks all of them:

| Member | Required value |
|---|---|
| `gate` | `PASS` |
| `tripwire` | `EMPTY` |
| `startup` | `PASS` |
| `launch` | `SUPPRESSED_OK` |
| `db_agreement` | `PASS` |
| `forbidden_variable` | `ABSENT` |
| `verdict` | `PASS` |

The block must be an object; each member must exist, be a string and carry exactly its
required value. The aggregate `verdict` has become one member among seven — it is **never**
sufficient on its own. Controlled reasons: `SAFETY_MALFORMED` (not an object),
`SAFETY_MEMBER_MISSING`, `SAFETY_MEMBER_MALFORMED`, `SAFETY_MEMBER_WRONG`. The previous
aggregate check is retained behind the member predicates as defence in depth.

### A2 — actual `PRAGMA database_list` main-row consistency

`SQLITE_PRAGMA_DATABASE_LIST` must be a list of rows containing **exactly one** well-formed
`main` row: three fields, integer `seq`, name `main`, non-empty path. That row must agree in
**identity (`seq`)** and **resolved path** with the separately reported `SQLITE_PRAGMA_MAIN`,
and that path must equal `EXPECTED_DISPOSABLE_DB`, which must already agree with
`DB_ENV_VALUE`, `APP_DB_PATH` and `STORE_DB_PATH`. Controlled reasons:
`PRAGMA_MAIN_ROW_MISSING`, `PRAGMA_MAIN_ROW_DUPLICATE`, `PRAGMA_MAIN_ROW_MALFORMED`,
`PRAGMA_ROW_MALFORMED`, `PRAGMA_MAIN_ROW_IDENTITY_MISMATCH`,
`PRAGMA_MAIN_ROW_DISAGREEMENT`, `PRAGMA_MAIN_ROW_DB_DISAGREEMENT`, plus the retained
`PRAGMA_MAIN_INVALID` / `PRAGMA_DISAGREEMENT`. The producer was **not** changed to simplify
the validator.

### Finite controls (`evidence/closeout/control-suite-closeout.json`)

| Group | New partitions |
|---|---|
| safety block shape | 3 (not an object; only the aggregate verdict; contradiction with `verdict=PASS` and a failing member) |
| safety members | **21** = 7 members × {missing, wrong/explicitly failing, malformed} |
| PRAGMA main row | 8 (missing, duplicated, malformed/short, no row named `main`, identity mismatch, path contradiction, foreign DB, non-row list) |
| **total new** | **32** |

Aggregate suite: **121/121 PASS** (71 retained + 49 R2 partitions, of which 32 are new, plus
1 partition summary). Retained R2-06 now accepts the member-level reason its own mutation
correctly produces; it still requires rejection. Development failure preserved: the first run
after A1 gave 48/49 with R2-06 reporting `SAFETY_MEMBER_WRONG` instead of the aggregate
reason — that is the honest record of the retained control being more precise, not a
regression.

---

## Focused final verification — on the exact committed executable `697f140`

Run strictly after the executable was committed and the worktree was clean.

| Item | Result |
|---|---|
| Controls | **121/121 PASS**, exit 0 (`evidence/closeout/logs/controls-closeout-final.log`) |
| Initial server | PID **34428**, ready 1.02 s, attestation `ok=True`, phase `INITIAL` |
| Controlled restart | PID **34435**, ready 1.02 s, attestation `ok=True`, phase `CONTROLLED_RESTART` |
| Distinct PIDs | **YES** |
| DB agreement | env = app = store = `PRAGMA main` = `<assignment>/state.sqlite3`; `database_list` has exactly one `main` row |
| File identity | `dev=65024 ino=1575594` in both attestations; restart probe `same_file_identity=True` |
| Safety (both) | `gate=PASS tripwire=EMPTY startup=PASS launch=SUPPRESSED_OK db_agreement=PASS forbidden_variable=ABSENT verdict=PASS` |
| Durable write | `POST /api/v1/irrigation/confirmed-dose` → **200** |
| Read-back before restart | `GET /api/v1/irrigation/state` → **200**: `150.0 / 150.0 / 150.0 / 28.0` |
| Read-back after restart | **200**, identical values → `identity_and_values_match_across_restart=True` |
| Nonempty state | `irrigation_events=1`, `irrigation_states=1` |
| Shutdowns | `TERMINATED` (−15) both phases |
| Wrapper | child **0**, post-state **PASS**, overall **0** |
| Physical authority | **NONE** — loopback, private disposable DB, synthetic measured-dose observation, no hardware, no actuation |

Record: `evidence/closeout/backend-restart-closeout.json`,
`evidence/closeout/server-attestations/540d534b…-{initial,restart}.json`,
`evidence/closeout/logs/serve-closeout-final.log`.

---

## C — Exact integrity evidence binding

The historical R2 snapshots are **preserved unchanged** and their true identities are now
stated correctly:

```
BEFORE  HEAD=4622f0542a238f8389d586899cf17603138cd88b  TREE=b3814755062111aa2984ecd795ebb266f3fb90ca
AFTER   HEAD=c41657bda0b4a71b4e25022982a78b8dd908a0d1  TREE=405590445682e948fd8ebc7db04cb0bc5d16e17d
```

The before snapshot was captured while the four R2 executable files were still modified or
untracked — i.e. **before** the candidate commit, not after it. The R2 documentation
described that ordering imprecisely; the correction is recorded in
`r2-findings-resolution.md` §"Protected integrity across the R2 execution" as a
**documentation/evidence-binding defect**, explicitly distinguished from a scientific
artifact mutation or an application regression (no protected path differs between the two
commits; `git diff --name-only 4622f05 c41657b` lists only the four A3 files).

This closeout then produced a genuine same-executable pair
(`evidence/closeout/integrity-closeout-before.txt`, `-after.txt`):

```
BEFORE_HEAD == TESTED_EXECUTABLE == AFTER_HEAD = 697f140e8cdc3cb4715f5704aedce6ba84b636c0
BEFORE_TREE == TESTED_TREE        == AFTER_TREE = 507a0e69fd0ba179fdcfffda11ed5e9a77b70d39
```

and the two snapshots are **byte-identical apart from their `snapshot_utc` line**
(`diff` after removing that line → 0 lines). Protected values, both captures and unchanged
across the execution:

* 26 protected scientific artifacts **26/26 OK**, manifest `f5adec18…`;
* six registered core components **6/6 `match=True`** (rule1 `efa6549e…`, rule2 `f1d23b18…`,
  rule3 `fb4cf7ef…`, rule4 `fd034585…`, rule5 `013516d5…`, rule5_guidance `31d9f845…`),
  `previous_active` unchanged, `component_registry.json` `d40a6374…`,
  `model_registry.json` `293a9628…`;
* disease artifacts and active/rollback selections unchanged (covered by the artifact
  manifest and the registry digests above);
* V3 `46d4a1d4…`, V4 `61d2ec02…` frozen; requirements and both recorded freezes unchanged;
* live freeze `75d305cf…` **identical**, `pip check` 0;
* shared runtime scripts: same four git blobs (`08cb0a79…`, `aa39cf30…`, `5d01047b…`,
  `0a6c4b64…`) — used unmodified by the recovery build and by this closeout;
* owner inventory `41d905d8…` and the Rule2 artifacts unchanged;
* repository default database **and all three sidecars ABSENT**;
* protected external destinations **ABSENT**; workspace ownership `user:user 0700`,
  worktree clean at both captures.

---

## Regression disposition

```
FULL_REGRESSION_DISPOSITION=RETAIN_ACCEPTED_R1_AND_R2_WITH_FOCUSED_CLOSEOUT_VERIFICATION
R1_TESTED_EXECUTABLE=30eba22772b9aa792f28ad3cd7b0ce26421bdf1c (6196 passed, 1 skipped, 1 warning)
R2_TESTED_EXECUTABLE=c41657bda0b4a71b4e25022982a78b8dd908a0d1 (89/89 controls, 17/17 server partitions)
NEW_COMPREHENSIVE_REGRESSION=NOT_PERFORMED
NEW_MODEL_INFERENCE=NOT_PERFORMED
```

Proof from the actual executable diff (`evidence/closeout/executable-difference-closeout.txt`):
`a3_launch.main`, `assert_suppressed`, `verify_venv`, `verify_pth_baseline`, `activate_site`,
`constrain_path` and the `dispatch` pytest branch are **byte-identical** from the R1 tested
executable through this closeout; `a3_bootstrap.py`, `a3_db_guard.py`,
`a3_pytest_plugin.py`, `a3_pth_baseline.json`, `a3_run.py` and `a3_infer.py` are unchanged
across the same span. Only the server dispatch branch (R2-B) and the server-specific
validator differ. Both historical results stay attributed to their original executables and
no closeout execution is presented as a test-suite run.

---

## Verdict

```
MANDATORY_SAFETY_PREDICATES=ENFORCED (7/7 members, exact values, aggregate verdict not trusted)
PRAGMA_MAIN_ROW_CONSISTENCY=ENFORCED (exactly one well-formed main row, identity+path agreement)
NEW_CAUSAL_CONTROLS=32 (21 member cases + 3 safety-shape + 8 PRAGMA main-row)
FINITE_SERVER_CONTROLS=49/49 PASS    AGGREGATE=121/121 PASS
ACTUAL_SERVER_CONFIRMATION=PASS (distinct PIDs 34428/34435, both attestations valid)
NONEMPTY_RECORD_RESTART_CONFIRMATION=PASS (150/150/150/28 before and after)
SAME_EXECUTABLE_INTEGRITY_PAIR=YES (before == after == 697f140 / 507a0e69)
OUT_OF_SCOPE_CHANGED_PATHS=NONE
A3_FINAL_ACCEPTANCE=PENDING_INDEPENDENT_AND_CENTRAL_REVIEW
FINAL_COMBINED_RELEASE_RETEST=PENDING
```
