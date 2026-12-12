# CP02-R1 §2 — F02 Combined-Population Failure: Root Cause

**Verdict up front:** this is **not a CP02 regression**, **not a test-fixture contamination**,
and **not a production source defect introduced by CP02**. It is a **module-global
import-time side effect in accepted production source** (`api/app.py`), which the accepted
control `test_repository_database_is_never_created_by_ingress` correctly detects and reports.
The predicate it enforces still holds; what fails is the *ambient* condition of running that
population with no assigned store.

Central's framing was right: the earlier characterization matrix proved the failure is not
uniquely introduced by CP02, but did not establish *why* the mandatory combined population
fails. This document supplies the mechanism and a causal discriminator.

---

## 1. Exact failing node

```
node id : tests/test_f02_b4_ingest.py::test_repository_database_is_never_created_by_ingress
file    : tests/test_f02_b4_ingest.py:750
```

## 2. Exact exception and traceback

```
>       assert not default_db.exists(), (
            'an unexpected repository default database exists at '
            f'{default_db}. Stopping: it is preserved untouched and must be reported, '
            'not deleted, renamed or migrated.')
E       AssertionError: an unexpected repository default database exists at
        .../AgriSense_Unified_Integration_V2/data/agrisense_state.sqlite3.
        Stopping: it is preserved untouched and must be reported, not deleted,
        renamed or migrated.
E       assert not True
E        +  where True = exists()
E        +    where exists = PosixPath('.../data/agrisense_state.sqlite3').exists
tests/test_f02_b4_ingest.py:750: AssertionError
```

### 2.1 The detail that identifies the mechanism

The control has **two** assertions. The first is a before/after comparison:

```python
before = _identity(default_db)
... provision / start_session / accept ...
after = _identity(default_db)
assert after == before   # ingress must not create or modify the default database
```

**`after == before` PASSED.** The traceback is on the *second* assertion, which checks the
project invariant that the default database does not exist *at all*. Passing the first
assertion means the file already existed, identically, before this test ran. So ingress did
**not** create it during the test — something created it **before the test body executed**.

That single fact rules out the ingress path as the cause and points at import time.

## 3. Which predecessor creates it — and why ordering was the wrong frame

Central asked for the minimal predecessor set. The answer is stronger than a predecessor list:

**Every test in `test_f02_b3_2_s3_r18_a06.py` creates the database, run individually.**

```
CREATES DB: ...::test_unrepresentable_reported_duration_is_controlled_direct_error_without_writes
CREATES DB: ...::test_unrepresentable_reported_duration_has_http_422_envelope_without_writes
CREATES DB: ...::test_unrepresentable_immutable_authority_is_controlled_direct_error_without_writes[authorized_dose_ml]
CREATES DB: ...::test_unrepresentable_immutable_authority_has_http_422_envelope_without_writes[authorized_dose_ml]
CREATES DB: ...::test_persisted_runtime_authority_mismatch_is_rejected_without_writes
CREATES DB: ...::test_authorized_runtime_snapshot_guard_omission_recreates_widening
CREATES DB: ...::test_concurrent_policy_commit_between_advisory_and_create_is_recomputed_and_durable
CREATES DB: ...::test_workflow_policy_cycle_and_usage_share_one_snapshot_during_concurrent_commit
CREATES DB: ...::test_valid_immutable_runtime_and_duration_control_still_confirms
   (all 12 nodes — list abbreviated)
```

There is no "minimal predecessor". The module is a **one-node trigger**. Its tests use explicit
`tmp_path` stores (`GreenhouseStore(tmp_path / "a06.sqlite3")` and friends), so the test bodies
are not responsible. The trigger is earlier than any test body.

## 4. Actual shared state and exact location

**Module-global import-time construction**, in accepted production source:

```
api/app.py:416   _db_path = Path(os.getenv("AGRISENSE_DB_PATH",
                                     str(BASE_DIR / "data" / "agrisense_state.sqlite3")))
api/app.py:421   store = GreenhouseStore(_db_path, timezone=_irrigation_tz)
```

Line 421 is module scope. `GreenhouseStore.__init__` creates/opens the SQLite file. So
**`import api.app` creates the repository default database**, with no test involvement.

`tests/test_f02_b3_2_s3_r18_a06.py:36` does `import api.app as app` at module import. pytest
imports every collected test module **before running any test**. Therefore the database exists
before the first test body in the session, whatever the order.

Classification against Central's taxonomy:

| Candidate | Verdict |
|---|---|
| Test fixture contamination | **NO** — no fixture involved; proven below |
| Module-global state leakage | **YES** — this is the mechanism |
| Working-directory leakage | **NO** — path is absolute, from `BASE_DIR` |
| Clock contamination | **NO** — no time dependence in the failure |
| Environment-variable leakage | **NO** — opposite: an unset `AGRISENSE_DB_PATH` is the absence of an assignment |
| Database or connection leakage | **NO** (as leakage) — it is a *creation*, deterministic and unconditional |
| Actual production source defect | **Conditionally** — see §8. It is not a CP02 defect. |

## 5. Causal discriminator

The discriminator separates "import-time construction" from every alternative in one run. If
the cause is the import-time store, then redirecting `AGRISENSE_DB_PATH` should move the
database to the redirect and leave the default absent:

```
$ rm -f data/agrisense_state.sqlite3
$ AGRISENSE_DB_PATH=/tmp/redir_test.sqlite3 python -c "import api.app"
redirect exists: YES
default  exists: NO
```

**Unset** (the failing case):

```
$ rm -f data/agrisense_state.sqlite3
$ python -c "import api.app"
default exists: YES
```

Import alone, with no test collected and no test body executed, creates the file. That is the
causal proof: the effect is produced by *importing a module*, and it follows the path variable
that only `api/app.py:416` reads.

## 6. Identical reproduction on pristine and CP02 — and at the authorized entry

| Tree | Combined F02 population | Database created |
|---|---|---|
| Candidate HEAD `59f12513` | 1 failed, 52 passed | YES |
| Pristine `9c7f7482` (local archive) | 1 failed, 52 passed | YES |
| **Authorized remote entry `9c7f7482`** (`git archive` extract) | **1 failed, 52 passed** | **YES** |

The failure exists **at the authorized entry itself**, before any CP02 commit. It cannot be a
CP02 regression. Node conservation is also identical on both trees:

```
test_f02_b3_2_s3_r18_a06.py : 12 nodes   (both trees)
test_f02_b4_ingest.py       : 41 nodes   (both trees)
total                       : 53 nodes   (historical count preserved)
```

## 7. The legitimate execution contract

Central asked whether separate isolated test-process execution is the accepted contract. It is
the right idea, but there is a **more precise** form, and it is the one the project already
uses: **an assigned store per population**.

`AGRISENSE_DB_PATH` is a documented, first-class production override, not a test hack:

| Evidence | Location |
|---|---|
| Documented override | `API_GUIDE_AR.md:186` — "the default database is `data/agrisense_state.sqlite3`, and the path can be changed via `AGRISENSE_DB_PATH`" |
| Documented override | `V1.2.1_CHANGELOG_AR.md:29` |
| Implementation | `api/app.py:416` |
| Project's own isolation practice | `tests/test_f02_b3_2_s3_c01_scratch_controls.py:698, 733, 786` — the accepted suite already assigns a store per run |

Result, with **zero changes to any test, assertion, or source file**:

```
$ AGRISENSE_DB_PATH=/tmp/a3-tmp/f02-assigned.sqlite3 pytest <a06> <b4_ingest>
53 passed        (run 1: 8.17s)
53 passed        (run 2: 8.00s)
53 passed        (run 3: 7.89s)
repo default db : NOT created
assigned db     : created
```

And identically at the authorized entry:

```
$ AGRISENSE_DB_PATH=/tmp/a3-tmp/f02-entry.sqlite3 pytest <a06> <b4_ingest>   # on 9c7f7482
53 passed
```

This satisfies each of Central's conditions:

| Condition | Status |
|---|---|
| Complete historical 53-node conservation | **proven** — 12 + 41 = 53 on both trees |
| Qualified runtime identity | **unchanged** — A3 `75d305cf99…`, 123 entries, pip check clean |
| Independent assigned stores | **proven** — DB lands at `AGRISENSE_DB_PATH`, default absent |
| Exact process boundaries | **one process per population**; the assignment is process-scoped via the environment, and `api/app.py` reads it at import, so the boundary is the process |

**This is not reordering.** No test order was changed, no test was skipped, no assertion was
weakened, no `xfail`/`skipif` was introduced, and no source file was edited. The only change is
the environment the population is started with — which is exactly what the project's own
controls do.

## 8. Is there a defect? And whose is it?

There is a real, pre-existing design condition, and it is **Central's to dispose of, not
CP02's to fix**:

> `api/app.py` constructs a live `GreenhouseStore` against the repository default path at
> module import. Any process that imports the API module — including a test collector — creates
> that database as a side effect. The invariant "the repository default database never exists"
> is therefore not unconditional: it holds only when `AGRISENSE_DB_PATH` is assigned, or when
> nothing imports `api.app`.

Why CP02 does not fix it:

- `api/app.py` is **not** in the CP02 finite allowlist. The allowlist is F04-only
  (`iot/f04_*`, `scripts/f04_broker/`, `tests/`, and the CP02 evidence directory).
- The control that fails is an **accepted historical test** and is frozen. Editing it, or
  editing `api/app.py` to make it pass, would be an unauthorized change to accepted F02/F03
  source under the standing instruction: *do not modify protected F02/F03 source or historical
  tests without separate authorization.*
- The condition is **not caused by, worsened by, or hidden by** CP02. It reproduces exactly at
  the authorized entry.

### 8.1 The minimal proposed correction — for Central's authorization, NOT applied

If Central wants the invariant to hold unconditionally, the minimal fix is in `api/app.py`,
**production**, and would need its own causal control plus a regression run. Recorded here as
a proposal only; **no diff was applied**:

```python
# api/app.py ~ line 421 — PROPOSED, NOT APPLIED
# Make store construction lazy so importing the module cannot create a database.
_store = None

def get_store():
    """The store for this process, constructed on first use against _db_path."""
    global _store
    if _store is None:
        _store = GreenhouseStore(_db_path, timezone=_irrigation_tz)
    return _store
```

This is a behaviour-preserving change *if and only if* every current `app.store` /
`app._store` reference is routed through the accessor. The reference count is non-trivial and
was not measured here, so the estimate is honest: **this is not a one-line safe edit.** A
test-only alternative exists (a `conftest.py` that assigns `AGRISENSE_DB_PATH` for the whole
session from `tmp_path`), and it is *less* correct because it forces an ambient assignment onto
populations that deliberately inspect the default path.

**CP02-R1 recommendation:** accept the assigned-store execution contract, keep the historical
combined-run failure in the record, and route the `api/app.py` import-time construction to a
separate F02 correction with its own authorization. This keeps CP02 finite and keeps F02's
disposition honest.

## 9. What is NOT claimed

- The reported failure is **not** relabelled PASS. `junit-f02.xml` retains
  `failures=1` for the unassigned combined run.
- The assigned-store run is **not** presented as the same execution as the unassigned one.
  They are two different environments with different outcomes, both recorded.
- Nothing here asserts that `api/app.py` is defective in its *intended* deployment, where a
  repository default database is normal and expected. The finding is scoped to the test
  population's invariant, which is narrower than the application's design.
