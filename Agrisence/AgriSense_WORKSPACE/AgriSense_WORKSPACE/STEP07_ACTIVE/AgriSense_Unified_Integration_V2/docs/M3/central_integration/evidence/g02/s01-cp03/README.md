# GC-G02 S01 CP03 — authorization, concurrency and recovery qualification

## Authorization lifecycle

| moment | what is decided | by what |
| --- | --- | --- |
| enqueue | the job exists with a server-owned identity and scope; the idempotency key is bound to that identity | `store.enqueue` |
| claim | which worker may *attempt* it | transactional CAS + lease + fence |
| **execution** | whether the protected effect may still happen | `services/g02/authz.authorize`, re-reading the accepted G01 readers |
| effect | whether it already happened | durable receipt |

`authz.authorize` refuses (`REVOKED_BEFORE_EXECUTION`, `SCOPE_REASSIGNED`,
`AUTHORITY_READER_UNAVAILABLE`, `SCOPE_NOT_AUTHORIZED`) rather than assuming the state
that was true at enqueue time. It introduces no service role and no lasting bearer token:
the device answer comes from the accepted `device_authority.binding_for` reader, injected
by the caller.

## Causal controls (barriers and a real kill, no sleeps)

| control | proves |
| --- | --- |
| `test_two_workers_racing_for_one_job_never_both_win` | two threads released by a barrier; exactly one claim |
| `test_concurrent_distinct_scopes_are_all_claimed_once` | 6 jobs / 3 workers: all claimed, none twice |
| `test_family_filters_keep_job_families_independent` | one family's queue cannot starve or absorb another's |
| `test_a_worker_killed_after_claim_is_recovered_not_lost` | a **SIGKILLed subprocess** that really held the lease; reconciliation retries, the next worker completes |
| `test_an_effect_recorded_before_the_acknowledgement_is_never_duplicated` | effect durable, worker "died" before ack: one receipt, no second execution |
| `test_a_fenced_worker_cannot_renew_or_complete` | stale renewal and stale completion both refused |
| `test_a_stale_worker_cannot_finish_a_fenced_job` | fence bump after expiry; old claim writes nothing |
| `test_retry_backoff_then_visible_terminal_failure` | backoff is real (not claimable early), exhaustion is terminal and visible |
| `test_restart_across_a_scheduled_boundary_keeps_the_definition` | cadence survives a scheduler restart; a not-yet-due schedule is not "overdue" |
| `test_a_regressed_clock_is_visible_in_the_store` | a job due later is not claimable earlier |
| `test_device_scoped_work_is_refused_when_its_binding_is_revoked` | revocation between enqueue and execution blocks the job |
| `test_scope_reassignment_is_refused_before_execution` | farm/plot reassignment blocks the job |
| `test_a_deferred_owner_is_not_a_successful_cycle` | ownership refusal ⇒ `retry_wait` + degraded health |
| `test_the_camera_dependency_is_absent_and_does_not_block_irrigation` | one absent dependency does not stop other families |
| `test_the_cli_installs_and_runs_a_cycle_in_an_isolated_allocation` | headless operation with clients closed |
| `test_the_worker_module_does_not_import_the_api` | no `api.app`, no `api.unified_workflow`, no `fastapi` |
| `test_a_worker_cycle_creates_no_repository_database` | the repository's default paths are untouched |

## Not covered in this cycle (carried as residuals)

* revocation **during** a protected execution for the scheduler's own families — the
  accepted F02/F03 revalidation inside the domain service is what refuses that, and G02
  does not duplicate it; no G02 test drives that path.
* sustained soak with all clients closed (a short headless cycle is proven).
* window A / window B isolation — no climate handler exists yet, so there is nothing to
  isolate.
