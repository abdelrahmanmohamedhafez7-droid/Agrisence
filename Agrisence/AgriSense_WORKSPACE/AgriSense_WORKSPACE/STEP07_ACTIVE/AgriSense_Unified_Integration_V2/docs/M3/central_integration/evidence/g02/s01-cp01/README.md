# GC-G02 S01 CP01 — durable job store and scheduler

## Schema (versioned, additive)

`services/g02/schema.py`, `SCHEMA_VERSION = 1`, one file `g02_scheduler.sqlite3` inside
the allocation root — next to, never inside, the F02/F03/G01 stores.

| table | purpose |
| --- | --- |
| `g02_meta` | component + schema version + environment; an old store is *refused*, not reinterpreted |
| `g02_schedule` | durable definition: family, trusted scope, interval, mode, policy identity, enablement, revision |
| `g02_job` | server-owned `job_id`, `payload_sha256`, UNIQUE `idempotency_key`, state, attempts, `fence`, lease owner/token/expiry, truthful outcome |
| `g02_attempt` | every attempt, including interrupted ones (`executing` → `interrupted`) |
| `g02_worker` | identity, heartbeat, last cycle/success/failure, consecutive failures, degraded reason |
| `g02_effect_receipt` | the durable proof an effect happened, keyed by idempotency key |
| `g02_camera_request` | P6 capture request: distinct capture/inference identities, scope, consumer state |
| `g02_audit` | attributable transitions |

Installation is `CREATE TABLE IF NOT EXISTS` + version row: running it on a nonempty
database adds only the G02 tables. Proven in
`tests/g02/test_g02_store.py::test_installation_preserves_a_nonempty_database`
(pre-existing table and row survive; `PRAGMA integrity_check` is `ok`).

## Claim, lease and fence semantics

```
BEGIN IMMEDIATE
  SELECT job WHERE state IN ('pending','retry_wait')
    AND available_at_utc <= :now
    AND (lease_expires_at_utc IS NULL OR lease_expires_at_utc <= :now)
  UPDATE job SET state='leased', lease_owner=?, lease_token=?, fence=fence+1,
                 lease_expires_at_utc=?, attempt_count=attempt_count+1
   WHERE job_id=? AND state IN ('pending','retry_wait') AND (lease ... <= :now)
  rowcount == 1  -> the claim is real;  0 -> somebody else won, try the next row
COMMIT
```

Completion, failure and blocking all `_assert_fence` inside the write transaction:
`state='leased' AND lease_owner=? AND lease_token=? AND fence=?`. A worker whose lease
expired and was re-claimed raises `StaleWorkerRefused` and writes nothing.

## Idempotency is not claimed from the lease

A lease bounds *who may finish*. It never asserts that computation happened once. What
makes a retry safe is the receipt:

* `complete()` writes `g02_effect_receipt` **and** the terminal state in one transaction;
* `reconcile_expired()` treats a job whose receipt exists as `RECONCILED_AFTER_EFFECT`
  (completed from evidence, never re-executed) and a job without one as
  `LEASE_EXPIRED_NO_EFFECT` → `retry_wait` with a bumped fence;
* each family declares `idempotent_effect` in `handlers.FAMILIES`; a non-idempotent
  family would have to reconcile against its own durable evidence instead of re-running.

## Retry policy

`delay = 2 s · 2^(attempt-1)`, capped at 900 s, `max_attempts` 1..10 per job. Exhaustion
yields `state='failed'` with the service's own `error_kind` — visible, terminal, never a
silent drop. A structurally impossible job (`HANDLER_NOT_INSTALLED`,
`POLICY_NOT_APPROVED`, `INPUTS_INCOMPLETE`, `CAMERA_CONSUMER_UNAVAILABLE`,
`REVOKED_BEFORE_EXECUTION`) is `blocked` rather than retried forever.

## A6 for every open

`services/g02/store.py` never calls `sqlite3.connect`. Every operation goes through
`ManagedSqliteOpener.managed_connection` with one operation id per authoritative call
site (`g02-scheduler-install|schedule|enqueue|claim|complete|heartbeat|reconcile|camera|read`),
and `_connection` refuses any id outside `OPERATIONS`. Declared population and campaign:
`services/g01/a6_integration.G02_PLAN` / `run_g02_campaign` (CP04 evidence).
