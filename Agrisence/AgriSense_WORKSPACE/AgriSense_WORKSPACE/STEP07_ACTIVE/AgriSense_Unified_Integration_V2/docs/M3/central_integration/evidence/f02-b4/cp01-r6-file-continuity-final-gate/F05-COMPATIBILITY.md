# F05 — Restoring actual shared-tooling compatibility

## What R5 got wrong, twice

**First:** R5 ran `a3_controls.py`, `a3_controls_r1.py` and `a3_controls_r2.py` as
nested launcher children. That was never the intended path. The entrypoints are:

| Entrypoint | Intended orchestration |
| --- | --- |
| `a3_controls.py` | **executable**: run directly under the canonical `RUN_ENV`; it imports `a3_controls_r1` and `a3_controls_r2` itself and yields one `{"A3_CONTROLS": …}` verdict |
| `a3_controls_r1.py` | library: imported by `a3_controls.py`, no `__main__` |
| `a3_controls_r2.py` | library: `run_all()` called by `a3_controls.py`, 49 sub-controls |

Running the executable as a launcher child is a category error: those controls
spawn their *own* launcher invocations, so nesting them makes every inner
invocation a grandchild of a launcher run — and the resulting exit 3 was reported
by R5 as a finding.

**Second:** having failed at that, R5 substituted the nine `r3-controls` node ids
for the shared A3 population. Those nine are useful, but they are B4 controls, not
A3 launcher engineering controls.

## What R6 ran

The canonical `RUN_ENV` from `cp01-b/commands/cp01b-application-stages.sh`
reproduced exactly: the same `-u` list, the same `A3_ROOT`, `AGRISENCE_RUNTIME_ROOT`,
`A3_TMPDIR`, `HOME`, `XDG_CACHE_HOME`, `TMPDIR`.

The suite covers, among its 121 controls: pre-import startup rejection, private
assignment creation and ownership, non-application controls, required application
attestation, mandatory post-state validation, exit propagation, script-mode
execution, server-mode attestation, and the new retained identity authority.

| Run | controls | passed | failed | producer exit |
| --- | --- | --- | --- | --- |
| R5 entry baseline (pre-change) | 121 | 104 | **17** | 1 |
| R6 candidate | 121 | **121** | **0** | **0** |

## The regression R5 introduced, identified and closed

R5 refused every script child that authored its own post-state, because such a
child carries no database-identity record. That is 17 accepted A3 controls,
including the whole Q1 partition.

The accepted historical script contract is explicit: children call
`a3_bootstrap.guarded_main(...)`, which runs the gate, resolves the application,
attests, and writes the post-state. **The child writing its own post-state is the
contract, not a violation.**

The corrected rule:

- `db_identity` in the child's post-state is **optional**;
- the parent's **retained handle is mandatory** for every mode;
- a child that *does* present an identity must agree with the retained object, or
  is refused as `CHILD_CERTIFIED_A_DIFFERENT_OBJECT`.

So the accepted contract works unchanged, and no child can self-certify.

## A second, separate defect found while restoring it

Script mode **never performed post-gate database creation at all**. Only the pytest
branch of `dispatch()` called `create_assigned_database_after_gate()`. A script
child therefore had no gate-created object for the parent to retain and certify.

This was invisible while the controls were run the R5 way, because the nesting
failed for other reasons first. It surfaced only when the suite was restored to its
intended orchestration.

Script mode now performs the same post-gate creation as pytest mode, authorised
through the authority's own **single-use restart token** — a token file naming the
exact database, written by the owning process:

```
tmp/restart-tokens/<assignment-id>   containing the exact AGRISENSE_DB_PATH
```

Setting `A3_CONTROLLED_RESTART` alone is refused
(`CONTROLLED_RESTART_NOT_AUTHORISED`, `token_present: False`). That is the guard
working correctly, and it is why no bypass was used.

## Script-mode compatibility, stated plainly

| Case | Result |
| --- | --- |
| script child authors its own post-state via `guarded_main` | **works**, unchanged contract |
| script child does not author post-state | launcher synthesises it; identity still enforced |
| script child certifies a different object than retained | refused `CHILD_CERTIFIED_A_DIFFERENT_OBJECT` |
| script child leaves an uninitialized file and is not a workload | policy-gated, not conflated with destruction |

## Server-mode compatibility

The server attestation writer carries the same identity authority and marks
`mandatory_safety.verdict = FAIL` when the identity has violations. This is
verified by the R2 server-attestation partition inside the suite (49 sub-controls,
all passing), which exercises the validator against synthetic stand-ins and never
starts a server.

**No claim is made that modifying the server writer constitutes server execution.**
No server was started in this checkpoint.

## Non-application controls

`raw` mode legitimately leaves the gate-created file uninitialized, so
`require_initialized` is false for that mode and true for `pytest` and `script`.
Continuity is still required for every mode that reached the child. Both behaviours
are covered by the suite.
