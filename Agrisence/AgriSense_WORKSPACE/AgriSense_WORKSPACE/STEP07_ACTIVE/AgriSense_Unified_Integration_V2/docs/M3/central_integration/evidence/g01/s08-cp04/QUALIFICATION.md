# S08-CP04 — qualification of the new work

## Qualified runtime execution (new code, native interpreter)

```
PYTHONPATH=/home/user/p1s04-broker/client/lib/python3.12/site-packages \
PYTHONDONTWRITEBYTECODE=1 /home/user/p1s04-runtime/venv/bin/python -B -m pytest tests/g01/ -q
220 passed
```

The whole G01 suite — identity, routes, resource authorization, device authority,
cross-domain migration — passes on the qualified interpreter (CPython 3.12.12,
SQLite 3.50.4, OpenSSL 3.0.20, zlib 1.3.1, numpy 2.1.3) with the separate broker
client path. JUnit: `s08-cp05/junit-g01-s08-native.xml`.

## Runtime identity preserved

```
runtime files newer than the C13 closeout: 0
```

`-B` plus `PYTHONDONTWRITEBYTECODE=1` wrote nothing into the qualified payload, so
the C13 fingerprint `c4405921…` is unchanged. A06 was **not** rerun: no runtime or
binding identity changed.

## Host population

```
pytest tests/g01/ <10 adapted suites> -q     # order A
381 passed
pytest <same suites reversed> -q             # order B
381 passed
```

381 unique identities (was 361 → +20: 9 device authority, 7 cross-domain
migration, 4 farm-wide selection).

## Nonpass disposition

Unchanged and still open: class C (trusted-adapter fixture setup in three suites),
class E (numpy/pandas + missing model artifacts in `f02_b3_2_*`/`m3_b_*`), class F
(unresolved `f05_*`, `f04_d5x`, `regression_v123_fixes`). The S06 full-tree record
(`8799 passed / 245 failed / 125 skipped / 12 errors`) is preserved as executed;
no aggregate green claim is made and no broad unqualified campaign was re-run.
