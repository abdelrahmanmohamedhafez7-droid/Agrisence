# GC-G02 S01 CP00 — inventory and authoritative entry preflight

## 1. Entry verification

| item | value | verified how |
| --- | --- | --- |
| branch | `arena/92fe256e-agrisence` | local `HEAD` and `git ls-remote` |
| accepted entry (published) | `f73672066b8ea88e525ef21f36035301261dd6f2` / tree `7060f2e4b47f5fa79697061c05869bc47763d4f2` | `git rev-parse HEAD HEAD^{tree}` |
| qualified executable | `44640ff85e0bc056764ad824712cacbff02ff769` / tree `c12f078d4ff6158ed95a7d05b4ba04ed63c5f18f` | identical `iot/`, `services/`, `tests/` blobs; publication delta is evidence only |

Protected references observed at CP00 (all match the values Central named):

```
main                         d80f903eb4d980c8e21d64447c31fc904f860a86
parallel/central-integration 41db190a46bd7427c0077035df8d13c0ceb34a22
arena/b7904c38-agrisence     3649cc69e16ecd49d80ca08a0bf806738a1f888f
arena/803721a2-agrisence     cf6ec59634987594c0a07ade0611f405cc4826ee
parallel/p1-runtime-recovery ad830a796473485dc0ca9c15db4dd8ba842e5fb4
parallel/p6-g03-camera-inference  d14cd7a4b8fbd6537912ef7c57d79a3f92d53de1
parallel/p7-g04-alerts-notifications dbad70eb21ea8e12644b78b600b69e34ee35cf97
```

## 2. What actually exists (measured, not assumed)

| file | lines | what it really provides | reusable in G02? |
| --- | --- | --- | --- |
| `iot/f02c_worker.py` | 502 | one-shot F02-C projection: `evaluate_once(root, environment, policy)` takes `ManagedSimulation`, runs one `BEGIN IMMEDIATE` transaction, writes liveness/freshness/claims/cycle rows. **External scheduling only** — the module says so itself; no general scheduler. | yes — the monitoring effect |
| `iot/f02c_repository.py` | 819 | the projection's writers/readers (`write_cycle`, `write_liveness`, `write_freshness`, `write_claim`, `channel_subjects`, `advance_clock_high_water`, …) | not called directly by G02 |
| `iot/f02c_contracts.py` | 694 | freshness/liveness policies, `SYNTHETIC_TEST_POLICY`, `verify_policy_identity_durable`, clock canonicalisation | yes — policy identity |
| `iot/f02c_read.py` | 921 | read-only projection views | untouched |
| `iot/f02_b23_executor.py` | 392 | `SimulationExecutor`: one owner thread holding `ManagedSimulation`; **typed** submission only (`submit_ingest`, registry/session methods). No generic callback by design. | the reason monitoring cannot be injected while the gateway owns the sandbox |
| `iot/f02_managed_database.py` | 259 | `ManagedSimulation` — exclusive ownership lease per sandbox | the exclusivity that must not be bypassed |
| `iot/f04_supervised_gateway.py` | ~180 | operational gateway; holds its own `SimulationExecutor` for its lifetime | untouched by G02 |
| `services/g01/identity.py` | 1179 | `G01Authority` sessions/permissions | untouched (no second identity) |
| `services/g01/storage_adoption.py` | 1408 | allocation `admission()` (cross-process `LOCK_SH`), `maintenance_lease`, `adopt_existing_allocation` | used indirectly through the opener |
| `services/g01/sqlite_open_reconciliation.py` | 846 | `ManagedSqliteOpener` + `qualify_campaign` (A6 instrumentation) | used for every G02 open |
| `services/vent_controller.py` | 1800 | `evaluate_vent_decision(...)` — 20 keyword-only inputs, `Reading` provenance, Rule 3 integration, hysteresis/dwell via `reported_state` | **not wired in this cycle** (see residuals) |
| `services/rule4_simulation.py` | 584 | `simulation_irrigation_decision(...)` — software-only advisory, `pump_on=False`, approval block | **wired**: `soil.irrigation.advisory` |
| `services/pump_simulation.py` | 3270 | pump operation lifecycle (manual, API-driven) | untouched (no actuation) |
| `api/app.py` | 2806 | FastAPI app; module import constructs stores/buffers | must not be imported by a worker |
| `api/unified_workflow.py` | 1499 | `evaluate_workflow(WorkflowRequest)` — the API-only orchestration; imports FastAPI and constructs `GreenhouseStore` | **not imported** by G02 (documented residual) |

### In-memory dependencies found

* `api/app.py` builds `DataBuffer` instances and a `GreenhouseStore` at import time — a worker that imports it would acquire exactly the client-side state a headless worker must not have. G02 therefore imports neither `api.app` nor `api.unified_workflow` (proved in `tests/g02/test_g02_client_independence.py`).
* `services/g01/api_scope.py` holds a process-global authority singleton (`reset_authority()` exists for tests). G02 does not bind it: scope re-derivation is injected, not global.
* `f02c_worker._CLOCK`, `SYNTHETIC_TEST_POLICY` and the projection's commit-refusal probe are the accepted seams; G02 uses the clock seam and the policy identity, nothing else.

### Ownership topology (the crux of monitoring)

```
F02 sandbox  -- exclusive owner lock (ManagedSimulation) -->
   A. standalone `f02c_worker.evaluate_once`   (takes the lease for one cycle)
   B. supervised gateway `SimulationExecutor`  (holds the lease for its lifetime)
```

A second writer cannot open the sandbox while the gateway runs, and the executor
deliberately exposes no way to inject arbitrary work. G02 therefore schedules
`monitoring.projection`, and when the sandbox is owned the handler reports
`deferred/OWNER_BUSY` — visible in attempts and worker health, never counted as a
successful monitoring cycle. **Owner-thread projection while the gateway runs is not
delivered in this cycle** and is carried as an explicit residual (see CP02/CP04).

## 3. Requirement ledger

| # | Requirement (Central §) | Code | Test | Status |
| --- | --- | --- | --- | --- |
| R1 | versioned, additive, validated schema (§3.1) | `services/g02/schema.py` | `test_the_schema_is_versioned_and_idempotent`, `test_a_wrong_schema_version_is_refused_rather_than_reinterpreted` | DONE |
| R2 | durable schedules, jobs, attempts, workers, leases, outcomes (§3.2) | `services/g02/schema.py`, `store.py` | `tests/g02/*` | DONE |
| R3 | server-owned immutable job identity and trusted scope (§3.3) | `store.enqueue` (job_id + payload digest + scope columns) | `test_enqueue_is_idempotent_and_rejects_conflicting_identity` | DONE |
| R4 | durable idempotency, duplicate detection, conflict rejection (§3.4) | `g02_job.idempotency_key UNIQUE`, `JobConflict` | same | DONE |
| R5 | transactional claim across processes (§3.5) | `store.claim` (`BEGIN IMMEDIATE` CAS) | `test_a_claim_is_a_compare_and_swap`, `test_two_workers_racing_for_one_job_never_both_win` | DONE |
| R6 | lease ownership, expiry, renewal, stale-worker fencing (§3.6) | `renew`, `fence`, `_assert_fence` | `test_a_stale_worker_cannot_finish_a_fenced_job`, `test_a_fenced_worker_cannot_renew_or_complete` | DONE |
| R7 | explicit lifecycle and truthful terminal outcomes (§3.7) | `g02_job.state` + `outcome_code` | store/worker tests | DONE |
| R8 | bounded retry, backoff, terminal failure (§3.8) | `fail`, `_backoff` (2 s · 2ⁿ, cap 900 s) | `test_retry_backoff_then_visible_terminal_failure` | DONE |
| R9 | recovery of interrupted jobs / uncertain outcomes (§3.9) | `reconcile_expired` | `test_an_expired_lease_without_an_effect_is_retried`, `test_an_expired_lease_with_a_durable_effect_is_reconciled_not_repeated`, `test_a_worker_killed_after_claim_is_recovered_not_lost` | DONE |
| R10 | deterministic trusted UTC, clock anomalies, farm timezone (§3.10) | `iso()/parse()` refuse naive instants; injected clock; `available_at` monotonicity | `test_a_naive_instant_is_refused`, `test_a_regressed_clock_is_visible_in_the_store`, `test_restart_across_a_scheduled_boundary_keeps_the_definition` | DONE (farm timezone: reused, not re-implemented — the model layer already owns it) |
| R11 | persistent worker health (§3.11) | `g02_worker`, `heartbeat`, `record_result`, `worker_health` | `test_worker_health_records_progress_and_degradation` | DONE |
| R12 | independent farm/plot/crop/resource/family scheduling (§3.12) | `scope_key`, family filters, per-schedule cadence | `test_concurrent_distinct_scopes_are_all_claimed_once`, `test_family_filters_keep_job_families_independent` | DONE |
| R13 | restart loses no accepted job, no duplicated effect (§3) | `complete` (receipt + state in one transaction) | `test_an_effect_recorded_before_the_acknowledgement_is_never_duplicated` | DONE |
| R14 | managed admission + A6 for every new open (§3) | `store._connection` → `ManagedSqliteOpener` | `tests/g02/test_g02_a6.py` | DONE |
| R15 | migration on representative nonempty copies, backup/restore preserved (§3) | `schema.install` additive | `test_installation_preserves_a_nonempty_database` | DONE (G02 store only; the accepted stores are untouched) |
| R16 | monitoring / freshness integration (§4A) | `handlers.monitoring_projection` | `test_a_deferred_owner_is_not_a_successful_cycle`, `test_a_live_binding_lets_the_monitoring_job_reach_the_worker` | **PARTIAL** — runs when the sandbox is free; owner-thread execution while the gateway runs is outstanding |
| R17 | climate, Rule 3, dual-window ventilation (§4B) | — | `test_an_uninstalled_family_is_blocked_rather_than_faked` | **NOT IMPLEMENTED** (declared, blocked honestly) |
| R18 | soil, irrigation, rule evaluation (§4C) | `handlers.irrigation_advisory` (Rule 4) | `test_an_irrigation_job_produces_the_accepted_advisory_and_never_actuates` | DONE for Rule 4 advisory; broader soil/nutrition rules outstanding |
| R19 | camera scheduling contract, distinct identities (§4D) | `services/g02/camera.py`, `g02_camera_request` | `test_the_camera_dependency_is_absent_and_does_not_block_irrigation`, `test_a_configured_camera_consumer_turns_the_request_into_an_effect` | DONE (consumer absent is represented honestly) |
| R20 | independent executable service, no clients, no default paths (§4E) | `services/g02/__main__.py` | `tests/g02/test_g02_client_independence.py` | DONE |
| R21 | versioned/scoped/deny-by-default status route in the census (§4E) | — | — | **NOT IMPLEMENTED** (no new route was added; residual) |
| R22 | server-owned scheduled authorization, re-derived at execution (§5) | `services/g02/authz.py` | `test_device_scoped_work_is_refused_when_its_binding_is_revoked`, `test_scope_reassignment_is_refused_before_execution` | DONE for device/scope claims; revocation *during* execution relies on the accepted F02/F03 revalidation inside the domain service |
| R23 | causal controls for concurrency/faults/restart (§5) | — | `tests/g02/test_g02_concurrency.py` (7 controls, barriers and a really-killed process) | DONE for the scheduler's own guarantees |
| R24 | sustained activity with all clients closed (§5) | CLI + worker loop | `test_the_cli_installs_and_runs_a_cycle_in_an_isolated_allocation`, `test_a_worker_cycle_creates_no_repository_database` | DONE (short-run; sustained soak left to CP04 evidence) |
| R25 | P6/P7 interface consumption without adopting G03/G04 (§2) | `camera.py` (P6 shapes); P7 not consumed | camera tests | DONE for P6 surface; P7 untouched by design |

## 4. Source/path impact inventory

New (all under the tracked backend root):

```
services/g02/__init__.py
services/g02/schema.py
services/g02/store.py
services/g02/handlers.py
services/g02/camera.py
services/g02/authz.py
services/g02/runtime.py
services/g02/__main__.py
tests/g02/test_g02_store.py
tests/g02/test_g02_worker.py
tests/g02/test_g02_concurrency.py
tests/g02/test_g02_client_independence.py
tests/g02/test_g02_a6.py
```

Modified (additive only): `services/g01/a6_integration.py` — `G02_PLAN`, `G02_CAMPAIGN`,
`run_g02_campaign()`; `PolicyRefusal` import. No accepted campaign, plan or evidence
file is altered.

Untouched by design: `iot/f02c_*`, `iot/f02_b23_executor.py`, `iot/f02_managed_database.py`,
`iot/f04_*`, `services/persistence.py`, `services/g01/identity.py`,
`services/vent_controller.py`, `services/pump_simulation.py`, `api/*`.

## 5. Decisions recorded at CP00

1. **New store, not a new authority.** `g02_scheduler.sqlite3` lives inside the
   allocation; it is opened only through `ManagedSqliteOpener`, so the G01 admission and
   A6 instrumentation apply unchanged.
2. **No generic callback into the F02 executor.** It deliberately has none; inventing one
   to make monitoring convenient would widen the product's ingestion surface.
3. **Unavailable is a result, not an exception.** A camera with no consumer, a family with
   no handler and a policy that is not approved are durable `blocked` outcomes with codes
   (`CAMERA_CONSUMER_UNAVAILABLE`, `HANDLER_NOT_INSTALLED`, `POLICY_NOT_APPROVED`), never
   successes.
4. **No climate handler in this cycle.** Wiring `evaluate_vent_decision` requires its full
   internal contract (readings with provenance, reported state, weather safety, Rule 3);
   shipping a thin wrapper that bypasses any of that would be a duplicate controller. It
   is declared, blocked, and carried as a residual.
