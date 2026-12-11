# Single observed failure in the affected F03 population — exact reproduction

**Execution:** qualified runtime (CPython 3.12.12 / SQLite 3.50.4), exact candidate source
`c3beeee0` (identical blob bytes to the evidence-only HEAD `a3d19838`), A3 trusted wrapper,
private fresh assignment, post-state PASS.

```
tests.test_f03_cp03_connected::test_B_partial_window_failure_is_conserved   FAILED
assert 'failed' == 'dispatched'      (window A dispatch refused)
224 passed, 1 failed, 0 skipped       (225 collected, historical 785/785 passed)
```

No test was altered, no tolerance lowered, nothing converted to a skip.

## It is not runtime-dependent

The historical JUnit for this node at the published candidate records **PASS** at
`2026-12-05T18:21Z`. It fails today on the qualified runtime. To resolve the ambiguity, the
node was executed **without any mutation** from a second, independent checkout
(`git archive` of the candidate → `/tmp/cand`) and it fails there identically. Same bytes,
same node, older run passed — so the discriminator is the **wall clock**, not the interpreter
or the database.

## Two independent, proven mechanisms

**(1) A cwd-relative profile lookup — proven by cwd swap alone (arm 1).**
`rules/common.py:405 load_json()` resolves the bare relative name
`profiles_dynamic_draft.json` against the **process working directory** and never falls back
to the package's `config/`. The F03 services import successfully from cwd `/tmp`
(`api.app` is imported earlier, so its `chdir` does not apply).

```
cwd=/tmp                    -> blocked: "profile/assessment unavailable: Profile file not found:
                                         profiles_dynamic_draft.json"
cwd=<backend root>          -> profile loads; the decision fails later, for a different reason
```

**(2) Wall-clock / frozen-instant mismatch — the actual cause under the A3 wrapper (pytest cwd =
backend root).**
The control dispatches at the frozen fixture instant `NOW = 2026-12-06T00:00:00Z`, but its
`_init_window` fixture initialises the window at `_vent_clock() - 10min`, where `_vent_clock()`
is **`datetime.now()`**, i.e. the real date. The persisted `last_transition_at` is therefore
5 days in the future relative to the reference instant:

```
decision reasons: ["last_transition_at is in the future"]     (services/vent_controller.py:465)
```

That is a correct, fail-closed domain refusal. The control's fixture is what is wrong: it
mixes the wall clock with a frozen instant.

## Minimal proposed correction (validated, NOT applied to the repository)

`tests/test_f03_cp03_connected.py`, `_init_window` — initialise at the same instant the
control dispatches at:

```python
now=datetime.fromisoformat(NOW.replace('Z', '+00:00')) - timedelta(minutes=10)   # was _vent_clock() - timedelta(minutes=10)
```

Measured on a scratch copy of the candidate bytes:

```
test_B_partial_window_failure_is_conserved                    1 passed
tests/test_f03_cp03_connected.py (full file)                100 passed
```

## Recommendation (for Central, not performed here)

1. Adopt the one-line `_init_window` correction above (test-only; no protected path).
2. Separately raise as an F04 entry predicate: `rules/common.py:load_json()` should resolve the
   profile against the package root, not the caller's cwd. Any F04 harness that imports the
   services from an arbitrary working directory inherits a silent `blocked` verdict. This is a
   production-code change and is **not** authorized in this assignment.
