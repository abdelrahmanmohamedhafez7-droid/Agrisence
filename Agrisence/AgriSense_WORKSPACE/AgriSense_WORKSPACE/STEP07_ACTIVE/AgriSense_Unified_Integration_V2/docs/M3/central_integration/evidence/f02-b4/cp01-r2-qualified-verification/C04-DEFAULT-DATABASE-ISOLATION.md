# CP01-R2 — C04 default-database incident and isolated startup

**CHECKPOINT** `F02_B4_CP01_R2_QUALIFIED_VERIFICATION`
Host-only development run. Not the qualified Central runtime. Not final acceptance.

## 1. Root cause, re-confirmed at this candidate

`api/app.py` evaluates at **module scope**:

```python
_db_path = Path(os.getenv("AGRISENSE_DB_PATH", str(BASE_DIR / "data" / "agrisense_state.sqlite3")))
store = GreenhouseStore(_db_path, timezone=_irrigation_tz)
```

So importing `api.app` constructs a store and creates a database. The path is
`AGRISENSE_DB_PATH` when set, and the **repository default** when it is not.

Measurement: importing the B3.2 compat module with `AGRISENSE_DB_PATH` set to a
private `/tmp` assignment creates **no** database in the repository. Importing
without it creates `data/agrisense_state.sqlite3` at 151552 B.

## 2. Isolation established before any import

`execution/r2_env_guard.py` is executed as a **separate process** before pytest
starts, so the assignment exists before any collection or import:

```text
status                      ESTABLISHED
assignment_root             /tmp/r2-assignment-ynglcovx
assignment_mode             0o700
assignment_uid              1001
below_tmp                   true
resolved_database           /tmp/r2-assignment-ynglcovx/state.sqlite3
assigned_distinct_from_default  true
default_database_absent_at_start  true
default_database_sidecars_absent  true
```

The guard is fail-closed. Verified negative controls:

| Condition | Result |
|---|---|
| clean backend | `ESTABLISHED` |
| default DB present | `STOPPED_UNEXPECTED_DEFAULT_DATABASE`, file **preserved** |
| only `-wal` sidecar present | `STOPPED_UNEXPECTED_DEFAULT_SIDECAR` |

Residue is never deleted, renamed or migrated. R1's residue is **absent** in this
environment; that is reported as loss of live bytes, not as preservation.

## 3. Full B4 population, guard included, no deselect

```text
FOCUSED_TOTAL_POPULATION=96      (87 R1 population + 9 new R2 controls)
FOCUSED_SELECTED=96
FOCUSED_DESELECTED=0
RESULT=96 passed
```

| Module | Nodes |
|---|---|
| `test_f02_b4_ingest.py` | 41 (**includes** `test_repository_database_is_never_created_by_ingress`) |
| `test_f02_b4_r1_authority.py` | 17 |
| `test_f02_b4_r1_concurrency.py` | 11 |
| `test_f02_b4_r1_faults.py` | 10 |
| `test_f02_b4_r1_profile.py` | 5 |
| `test_f02_b4_r1_restart.py` | 3 |
| `test_f02_b4_r2_verification.py` | 9 |
| **total** | **96** |

The guard runs **and passes**:

```text
tests/test_f02_b4_ingest.py::test_repository_database_is_never_created_by_ingress  PASSED
```

R1 recorded this node as deselected after it fired on real residue. In R2 it is
executed in a workspace where the residue does not exist and the assignment is
private, and it passes honestly.

## 4. The previously excluded B3.2 module now runs

R1 excluded `test_f02_b3_2_feature_compatibility.py` for a missing form-data
parser. Two real dependency gaps were found, not one:

1. `python-multipart` — the form-data parser.
2. **`Pillow`** — `agrisense/images.py` imports `PIL` at module scope, so the
   module could not even be collected without it.

After installing both, the module collected and produced **5 failures**, all
from a third-party incompatibility unrelated to the repository:

```text
TypeError: get_logger() takes 1 positional argument but 3 ... were given
at fastapi/telemetry/_asgi.py:332
```

`fastapi 0.165.1` with `starlette 1.10.0` was installed by default and is mutually
incompatible. Pinning a coherent pair (`fastapi 0.115.6` / `starlette 0.41.3`)
resolves it. **This is an environment defect, and it is recorded as such — the 5
failures were not repository regressions.**

After the pin:

```text
tests/test_f02_b3_2_feature_compatibility.py    27 passed
```

## 5. Neighbour set measured in R2

Per-module counts measured individually at this candidate:

| Module | Nodes |
|---|---|
| `test_f02_b3_1_sensor_math.py` | 17 |
| `test_f02_b3_2_s1_r1.py` | 43 |
| `test_f02_b3_2_s1_r2.py` | 27 |
| `test_f02_b3_2_consumer_adapters.py` | 32 |
| `test_f02_b3_2_feature_compatibility.py` | 27 (previously 0, excluded) |
| **combined run** | **146 passed** |

R1 recorded **61** for its neighbour run. The R1 transcript preserves the count
but **not the module list**, so the 61 cannot be decomposed. It is recorded here
as an unreproducible figure rather than reconstructed by guesswork.

## 6. Default database absence verified after execution

```text
before collection   ABSENT
after execution     ABSENT
```

Checked after every run in this checkpoint, including the 146-node neighbour run.
No `-wal`, `-shm` or `-journal` sidecar appears at the default path.

## 7. Production code untouched

`api/app.py` and `tests/test_f02_b4_ingest.py`'s guard are **not modified**. The
isolation is achieved entirely by assignment before import, which is how the
deployment path is meant to work.

## 8. Environment identity of these runs

These runs are **host-only**, on the sandbox host interpreter, not the qualified
Central runtime:

```text
python   3.11.2
sqlite   3.40.1
openssl  OpenSSL 3.0.20
pytest 9.2.0, fastapi 0.115.6, starlette 0.41.3, pydantic 2.14.4,
python-multipart 0.0.34, Pillow 13.0.0, httpx 0.29.0, anyio 4.16.0, rfc8785 0.1.4
```

Required Central runtime identity remains CPython 3.12.12 / SQLite 3.50.4 /
OpenSSL 3.0.20 with `PACKAGE_FREEZE_ENTRIES=123`. These host numbers are **not**
substituted for it.
