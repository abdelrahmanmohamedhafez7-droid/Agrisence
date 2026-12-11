# 06 — mandatory qualified entry execution matrix

Runtime for **every** row: `/home/user/agrisence-a3/runtime` — CPython 3.12.12, SQLite 3.50.4,
OpenSSL 3.0.20, zlib 1.3.1. Executed through the A3 trusted wrapper
(`a3_run.py` → `a3_launch.py`) with `-E -s -S -B`, private fresh assignment, `TMPDIR=/tmp/a3-tmp`.
The repository worktree was never the execution copy for the replay rows.

| # | Control | Historical evidence | This session, qualified runtime | Verdict |
|---|---|---|---|---|
| 1 | A06 runtime identity + accepted F02-C source | **SKIP** (dev runtime) | **PASS** (2 passed, 66 deselected) | CLOSED |
| 2 | F03 affected population (225 nodes) | 225 collected, 0 fail, 1 skip | 225 collected, **1 fail, 0 skip**, node-set identical | 1 test-environment defect, isolated |
| 3 | F02 dependency subset (785 nodes) | 785 passed | **785 passed**, node-set identical | CLOSED |
| 4 | Six causal mutants (M1–M6) | 6/6 killed on dev runtime | **6/6 killed** on qualified runtime, candidate bytes | CLOSED |
| 5 | Evidence artifact inventory (17) | 17/17 | 17/17 located | CLOSED |
| 6 | R1/R5 durable post-state (reserved 150 → 0, delivered 0, uncertain 150) | recorded | re-measured on qualified runtime: identical accounting, survives service reopen | CLOSED |

## Node-set conservation (not just counts)

```
F03 historical nodes 225  →  this run 225   missing 0   added 0
F02 historical nodes 785  →  this run 785   identical node set: True
```

Artifact: `f03/node_id_conservation.json`.

## The one failure, stated exactly

```
tests.test_f03_cp03_connected::test_B_partial_window_failure_is_conserved
assert outcomes['a'].outcome == 'dispatched'   ->   actual 'failed'   (line 469)
```

Root cause, both mechanisms proven: see `f03/DEFECT_REPORT.md`.
Summary: (1) `rules/common.py:load_json()` resolves the profile name against the **process cwd**,
so from any working directory other than the backend root the vent decision silently returns
`blocked: profile unavailable`; (2) the control's `_init_window` fixture initialises at the **wall
clock** while dispatching at the frozen `NOW = 2026-12-06T00:00:00Z`, so `last_transition_at` is
in the future and the domain correctly refuses (`services/vent_controller.py:465`).

**This is a test-environment defect, not a source defect, and not a runtime defect** — the same
node passes with the one-line `_init_window` anchor correction (validated on a scratch copy:
1 node green, whole file 100/100 green). No test in the repository was edited, no tolerance
changed, no skip converted.

## The historical skip, identified

The historical JUnit's single skip was `test_A06_runtime_identity_is_the_qualified_one`
(skipped because the dev interpreter is not the qualified runtime). It **passes** this session.
`test_A06_accepted_f02c_source_is_unchanged` passes in both. So the historical "1 skip" is now a
real PASS, and the historical 224 passes are now 224 passes + 1 environment-induced failure.

## Historical results are NOT relabeled

`c3beeee0` historical: 225 collected / 224 passed / 1 skipped, 785 dependency passes, 6/6 mutants,
17/17 artifacts — **cited as historical**, exactly as recorded. This session's numbers are reported
as this session's, on a different runtime, with the difference explained above. The equivalence
argument is byte-level (`git diff c3beeee0 HEAD -- iot tests` is empty), not a relabel.
