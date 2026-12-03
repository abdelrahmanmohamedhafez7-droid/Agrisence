# Exact minimal existing-source adoption proposals (not applied)

All existing source is frozen in this checkpoint. These are proposals for subsequent Central approval only.

## P05: A3-safe guard/plugin ordering

Source: `scripts/f02_b3_2_runtime/parallel_a3/a3_launch.py`, near the current pytest dispatch at line 407:

```python
args = ['-p', 'a3_pytest_plugin', *rest]
return int(pytest.main(args))
```

Proposed change, only after Central approves the staged helper location and digest:

```python
# Central's additive guard validates A3's already-assigned paths and installs
# sqlite3's audit hook before A3 plugin execution and test collection. It never
# allocates/reassigns the DB and does not import api.app.
from r4prep.isolation import install_from_a3_environment
install_from_a3_environment()
args = ['-p', 'a3_pytest_plugin', *rest]
return int(pytest.main(args))
```

This is the smallest ordering-safe adoption point: at this point A3 has created and placed the one authoritative assignment in the child environment; A3's own plugin and pytest collection have not yet run. Importing `pytest_db_isolation.py` as an earlier plugin is **not** proposed because that existing plugin imports `api.app` during plugin loading and creates a competing ordering boundary with A3's startup guard. The Central helper must be installed through the already-trusted launcher path, byte-pinned and source-reviewed. The helper implementation is under `r4prep/isolation.py`; its current public entrypoint is not yet added pending this exact path/environment adoption review. Existing A3 post-state and cleanup/report ordering remains authoritative.

## P04: actual diagnostic instrumentation

No canonical proof assertion or application source is proposed for modification. The nine historical node IDs remain in `r4prep/accounting.py`. At the next authorized execution, Central's diagnostic runner should surround the *existing* direct, HTTP and workflow entrypoints and record the actual configured resolver, persisted database rows, exact result/policy/usage/confirmation timestamps, reservation and A3-assigned path. `validate_application_capture()` checks a future capture schema; it is not itself a probe and cannot establish application behavior. No method or schema is invented here.

## No other source patches

P01/P02/P03/P06/P07 are isolated Central-owned files. The R2 runtime recipes, original controls, proof tests, A3 files, protected state and historical failure reports are unchanged. The original integrated 24-file allowlist is not expanded.
