# GC-G02 S02 — what each checkpoint actually changed

Each entry names the defect or gap it closes, the code, and the control that would fail if
the change were reverted. Commit ids are on `arena/92fe256e-agrisence`.

## CP01–CP03 — durable scheduler v2 semantics (`c93aa006`)

*Schema* (`services/g02/schema.py`): `SCHEMA_VERSION=2`; v2 adds `g02_job.authz_session`
and `g02_job.mode`, `g02_schedule.authz_subject` and `g02_schedule.authz_session`. A v1
store is *refused* (`validate()` raises `SchemaError`) and migrated only by an explicit
`install()` — a scheduler that silently migrated on open would make the schema version a
comment.

*Materialization* (`store.materialize_due`): a schedule is a definition, not work. Each
cycle turns due definitions into durable jobs, once per occurrence
(`occurrence_key="<schedule_id>|<instant>|r<revision>"`, `job_id="job-"+sha256[:24]`),
catch-up capped at 3, and a clock regression aborts the pass and audits it rather than
silently re-running or skipping occurrences.

*Claims, leases, fences*: `BEGIN IMMEDIATE`, per-claim fence, `_assert_fence` on every
mutation; a lapsed deadline is a refusal, not permission. A worker that dies holding a
lease is reconciled by evidence: receipt ⇒ `EFFECT_RECONCILED`; the declared probe proving
the domain effect ⇒ `EFFECT_COMMITTED` (completed as `RECONCILED_AFTER_EFFECT`, never
re-executed); `NO_EFFECT` ⇒ retry or `LEASE_EXPIRED_ATTEMPTS_EXHAUSTED`; a family with no
probe, a raising probe, or an unknown answer ⇒ `blocked` with `EFFECT_OUTCOME_UNCERTAIN`.
S01 called the unprovable case "no effect" and retried it; that could duplicate a real
effect, and it is the single most important correction in this cycle.

*Authority* (`services/g02/authz.py`): six dimensions — configuration, grant, session,
membership, scope, device — re-derived at execution from the accepted G01 authority, and
the same re-derivation again at the protected-effect boundary. Refusal codes are specific
(`PERMISSION_NOT_DECLARED`, `AUTHORITY_CONFIGURATION_MISSING`, `AUTHORITY_NOT_RECORDED`,
`PAYLOAD_SCOPE_CONFLICT`, `SCOPE_REASSIGNED`, `DEVICE_NOT_HELD_BY_SUBJECT`,
`REVOKED_BEFORE_EXECUTION`, `SESSION_EXPIRED`, `MEMBERSHIP_NOT_HELD`,
`BINDING_READER_UNAVAILABLE`), and each control asserts the *absence of the effect*.

Controls: `tests/g02/test_g02_s02_authority.py` (14), `tests/g02/test_g02_store.py` (17),
`tests/g02/test_g02_concurrency.py` (8).

## CP04 — monitoring through the running owner (`72ccec89`)

S01's monitoring handler tried to *become* the F02 owner, so with the supervised gateway
running it degraded to `OWNER_BUSY`; the only alternatives were a second owner (refused) or
a generic callable submission (refused).

* `iot/f02c_worker.py`: the cycle implementation is extracted as
  `project_once_on_lease(managed, conn, *, environment, policy, cycle_id, now, started,
  summary)` — one implementation, one transaction boundary — and `evaluate_once` is now
  policy-check + lease + that call. There is no second copy of the projection logic.
* `iot/f02_b23_executor.py`: `_SealedProjectionRequest` (three immutable fields,
  `__setattr__` refuses, visited explicitly in `_check_request_bounds` — a new carrier is
  never dispatched generically), a `target=='projection'` dispatch that runs the projection
  **on the owner thread inside the owner lease**, and `submit_projection()`. A caller
  policy selector is refused at construction and an environment mismatch at submission, so
  a rejected request never disturbs a running owner or its lease.
* `services/g02`: `WorkerConfig.projection_submitter` → `Worker` → handler context. The
  monitoring handler projects through the owner when one is configured and returns
  `HandlerOutcome("deferred", "OWNER_UNAVAILABLE", …)` when the submission is refused.

Controls (`tests/g02/test_g02_s02_owner_thread.py`, 3): the projection is produced on the
owner thread with `executor_thread_owned=True` and durable rows readable afterwards; a
scheduled occurrence completes with `effect_state=EFFECT_COMMITTED`, receipt
`effect_kind=f02c_projection`, cycle identity `projection_cycle_id(job)` and the declared
probe agreeing from durable state; with no owner the occurrence is `retry_wait` /
`OWNER_UNAVAILABLE` with **no** cycle row and **no** receipt, and the same cycle completes
once an owner exists again.

## CP05 — climate through the accepted controller (`0b45f529`)

`services/g02/handlers.py::climate_vent_advisory` calls the accepted
`services.vent_controller.evaluate_vent_decision` with the accepted `VentSimulation`
projection of the real vent state store. Readings are not payload inputs: they come from
the operational reader seam whose implementation is the accepted F02-C scoped read
(`services/g02/sensors.py`), which refuses rather than fabricates (`SENSOR_STORE_ABSENT`,
`SENSOR_SCOPE_REFUSED`, `SENSOR_NOT_AUTHORIZED`, `SENSOR_CHANNEL_ABSENT`,
`SENSOR_STALE`/`SENSOR_<freshness>`, `SENSOR_VALUE_ABSENT`).

Window A and Window B are separate durable occurrences with separate decisions, so a stale
window cannot move the other and neither can borrow the other's evidence. The handler
never actuates: the effect is a receipt naming the decision, and `PHYSICAL_ENABLEMENT`
stays FALSE.

Controls: `tests/g02/test_g02_s02_climate.py` (7).

## CP06 — scoped, versioned interface (`6b1cf5da`)

Three routes under `/api/v1/g02/scheduler/*`, each classified in the accepted G01 route
policy as `HUMAN_AUTHENTICATED` (`services/g01/route_policy.py`), with
`contract="g02-scheduler-http/1"` and a `scope_filter` that is derived from the *caller's*
memberships (`{'global': True, 'scopes': [['*','']]}` for an owner,
`{'global': False, 'scopes': [['farm-b','']]}` for a farm-scoped operator — both measured
in the CP08 campaign). `503 G02_NOT_CONFIGURED` when no store exists, `404
G02_UNKNOWN_SCHEDULE` for an unknown schedule. The interface never provisions a store, is
never on the worker's execution path, and a worker cycle in a fresh process that never
imports the API is a control, not a claim.

Controls: `tests/g02/test_g02_s02_api.py` (7), route census `tests/g01/test_route_coverage.py`
(15).

## CP07 — migration, restore, soak, A6 population (`903d1d81`, `8cfe5353`)

* `test_g02_s02_storage.py` (4): restore resumes scheduling and reconciles truthfully;
  pending camera requests survive restore with `consumer_state=UNAVAILABLE` and no
  fabricated image; a v1 store is refused and migrated additively by `install()` with no
  job loss; a cycle writes only inside its allocation.
* `test_g02_s02_soak.py` (gated, executed): sustained operation over measured elapsed time —
  two families, two farms, recurring occurrences, a killed worker reconciled through a real
  probe, the missing capture consumer isolated to its own family.
* `test_g02_a6.py` +1 control: the two-phase reconcile and the effect probe are declared
  call sites, not exceptions — observed opens stay inside `G02_PLAN`, and the population is
  unchanged at **11 operations / 13 root opens**.

## CP08 — frozen native campaign and independent A06 (`8cfe5353`)

`tests/g02/test_g02_s02_campaign.py` declares the campaign (cadences, families, farms,
worker topology, API sampling, invariants), prints it, then executes it with the real
components in one process: the real executor owner thread, the real F02-C projection, the
real store and G01 authority, the real FastAPI app over the real HTTP layer with a real
login, a real cross-scope read and a real anonymous refusal, a worker that dies holding a
lease recovered by a real probe, and a missing capture consumer that blocks only itself.
Gated on `G02_CAMPAIGN_SECONDS`; a skip is never a pass. Detail and the measured report:
`04_FROZEN_NATIVE_CAMPAIGN.md`.

`scripts/g01/g02_s02_a06_qualification.py` runs A06 natively outside the test harness on a
fresh private allocation and exits non-zero unless the population reconciles exactly:
`05_A06_INDEPENDENT_QUALIFICATION.md`.
