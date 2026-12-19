# GC-G02-S03 / CP02 — ordering and fencing through the protected effect

Status: **CP02 complete, controls green.** Implementation and evidence are additive on top
of S02 (`e06f8b6c`) and CP01 (`ef1821e8`). No S01/S02 test, implementation file or evidence
artifact was modified except where the S02 contract itself changed (a camera request now
requires a claim, and the A6 scheduler population gains the boundary it opens).

## What Central found in S02, and what answers it

| S02 finding | Answer in this checkpoint | Control |
| --- | --- | --- |
| `monitoring_projection()` revalidated authority before the owner-thread queue, not at the queued projection's boundary | `EffectBoundary.__enter__` re-derives the six-dimension decision *after* dequeue, inside the writer-exclusive window | `test_revocation_while_the_request_waits_is_refused_at_the_boundary` |
| the effect gate took a fresh read but held no writer exclusion across the protected commit | the boundary takes `BEGIN IMMEDIATE` on the scheduler store before the F02 transaction opens and releases it after the commit | `test_the_boundary_excludes_a_concurrent_completion_while_it_is_open` |
| `record_camera_request()` accepted a job identity without a claim | the call now requires `claim=`, is fenced on owner/token/fence/attempt/deadline, and raises `StaleWorkerRefused` | `test_a_capture_request_cannot_be_created_outside_its_claim` |
| reconciliation could probe an absent effect while a stale op could still commit | probes are ordered behind the same lock; the probe therefore sees the effect or waits for it | `test_reconciliation_cannot_probe_a_missing_effect_while_a_boundary_is_open` |
| lease renewal was not operational for long work | `runtime.Worker` renews on a real timer and records `last_renewal` | `test_long_running_work_renews_its_lease_and_is_never_reclaimed` |
| a stale worker could resume after a replacement claim | the boundary compares the cycle's attempt with the durable claim's attempt and refuses a superseded one | `test_a_replaced_worker_cannot_write_after_its_fence_is_bumped` |
| a lapsed deadline was only checked at completion | the boundary refuses an expired lease *before* any domain work | `test_an_expired_lease_cannot_be_used_to_write_the_effect` |
| reconciliation was described, not exercised against a real death | a real child process kills itself (`os._exit`) between the F02-C commit and the acknowledgement; the parent reconciles from durable evidence | `test_a_process_killed_after_the_domain_commit_is_reconciled_from_evidence` |

## Implementation

* `services/g02/effects.py` — `EffectOrderingRefused`, `job_id_from_cycle_id`,
  `attempt_from_cycle_id`, `EffectBoundary`, `ProjectionGuard`. Single-use boundary;
  `close()` always releases the transaction, so a refusal inside the domain work cannot
  leave the store locked. The window validates job identity, attempt identity, lease
  state/deadline/token, environment, and the current authority + scope.
* `services/g02/store.py` — `OP_EFFECT_GUARD` (a declared A6 open) and the fenced
  `record_camera_request(..., claim=...)`.
* `services/g02/camera.py` — the scoped request is derived from the *claim*, not from the
  payload.
* `services/g02/handlers.py`, `services/g01/a6_integration.py` — pass the claim.
* `iot/f02_b23_executor.py` — accepts `projection_guard`, opens the boundary after
  dequeue around `project_once_on_lease`, closes it after the commit, and records
  `summary['effect_boundary']`. No generic callable channel: the executor can only run one
  projection under it.
* `services/g02/gateway_composition.py` — builds the composed `OperationalAuthority` and
  the one `ProjectionGuard` the gateway executor installs; `start(executor)`.
* `services/g02/runtime.py` — `_start_renewal` / `_stop_renewal`, `last_renewal`.
* `services/g01/a6_integration.py` — the boundary is now a declared A6 operation
  (`g02-scheduler-effect-guard`), exercised as an explicit negative control in the
  campaign because that allocation composes no authority.

## Observed

Command (from `R`, with the accepted broker/runtime environment):

```
python -B -m pytest -p no:cacheprovider tests/g02 -q --junit-xml=.../junit-g02-cp02.xml
python -B -m pytest -p no:cacheprovider tests/g01 -q --junit-xml=.../junit-g01-cp02.xml
```

* `tests/g02` → **90 passed, 2 skipped** (the two skips are the broker-gated S02 controls;
  CP01's supervised-gateway control ran with the real Mosquitto harness).
* `tests/g01` → **373 passed** (unchanged population; the A6 reconciliation population is
  12 declared operations / 15 opens / 15 attestations, up from 11 / 13 / 13 because the
  effect boundary is itself an authoritative open).
* Real crash control: child exit code **9**, one durable `f02c_evaluation_cycle` row,
  scheduler job still `leased` with **no receipt**, reconciliation recovery code
  `RECONCILED_AFTER_EFFECT`, `effect_state=EFFECT_COMMITTED`, attempt outcome
  `reconciled_after_effect`, and a following worker cycle claiming **0** jobs — the
  projection was proved, never re-run, and no acknowledgement the dead process never wrote
  was fabricated.

## Honest residuals carried forward

* Long-running renewal is proven at the worker level with a deliberately slow handler; a
  sustained multi-minute soak with renewal is CP07.
* The crash control kills the process with `os._exit` after a real F02-C commit; the parent
  reconciles from the same durable stores the operational path uses. It is a real process
  death, but not a SIGKILL from an external supervisor — CP07 exercises supervisor-level
  restart and recovery.
