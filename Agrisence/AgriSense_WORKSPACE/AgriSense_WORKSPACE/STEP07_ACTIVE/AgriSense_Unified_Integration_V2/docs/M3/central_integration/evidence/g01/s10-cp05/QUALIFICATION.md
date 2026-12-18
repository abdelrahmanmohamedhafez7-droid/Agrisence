# S10-CP05 — executed qualification (host only)

Environment: replacement host allocation, CPython 3.11.2, SQLite 3.40.1, OpenSSL
3.0.20, isolated venv `/home/user/s10-hostenv`. **Not** the qualified C13 tuple: the
previous runtime is absent from this allocation and no replacement was started.

```
PYTHONDONTWRITEBYTECODE=1 python -B -m pytest tests/g01/ -q -p no:cacheprovider
275 passed

PYTHONDONTWRITEBYTECODE=1 python -B -m pytest tests/g01/ <10 adjacent suites> -q
403 passed
```

JUnit: `junit-g01-s10-g01-only.xml` (275 tests, 0 failures, 0 errors, 0 skips),
`junit-g01-s10-host.xml` (403 tests, 0 failures, 0 errors, 0 skips).

| population | S09 | S10 |
|---|---|---|
| `tests/g01/` | 236 | **275** (+39: 16 adapter controls, 15 migration controls, 13 coordinated-backup controls, 9 crop-session controls, 4 verifier-attested device controls, net of rewrites) |
| adjacent host population | 397 | **403** |

`tests/test_api_crop_routing.py` sits outside the qualified population and is reported
separately: 2 pass with the trusted adapter credential, 1 fails because the host
environment has no `lightgbm`/tensorflow/catboost inference stack. That is an unmet
host dependency, not a green claim and not a regression of this checkpoint.

Nothing here is native qualification. `A6_NATIVE_QUALIFICATION=FALSE`.
