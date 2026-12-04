# D04 — durable state, recovery and concurrency

## 1. The fork: which database hosts the projection

`f02-simulation.sqlite3` carries `CHECK(mode='simulation')` on `iot_deployment` and
`'simulation'` literals in 16 places in `iot/f02_ingest.py`. `data/agrisense_state.sqlite3`
is the production `GreenhouseStore` with no status concept at all
(`grep -c online|offline|freshness|stale` = 0).

Neither is an obvious host. This is raised as **D08-D1** and the design below is
written to be host-agnostic: the projection is a self-contained module that takes a
connection, exactly as `iot/f02_schema.install_schema` does. Choosing the host does
not change the design, which is why it does not block the review.

## 2. Authoritative sources (read-only to the worker)

| Source | Table | Role |
|---|---|---|
| Accepted receipts | `iot_event`, `iot_heartbeat`, `iot_observation` | immutable evidence |
| Attempt outcomes | `iot_ingest_attempt` | duplicate/out-of-order/gap disposition |
| Authority chain | `iot_session`, `iot_boot`, `iot_binding_revision`, `iot_credential_ref`, `iot_channel_grant`, `iot_node_grant`, `iot_node`, `iot_tenant`, `iot_deployment` | eligibility |
| Channel identity | `iot_channel`, `iot_channel_revision` | `measurement_type`, `declared_unit` |

The worker **never writes** to any of these. All are protected by append-only and
immutability triggers (`iot/f02_schema.py:212–222`), so this is enforced, not merely
promised.

## 3. Proposed projection schema

Two tables. `mode`/`environment` mirrored for scope parity with the accepted schema.

```sql
-- per node: server-measured liveness
CREATE TABLE f02c_node_liveness (
  mode            TEXT NOT NULL,
  environment     TEXT NOT NULL,
  node_id         TEXT NOT NULL,
  tenant_id       TEXT NOT NULL,
  liveness        TEXT NOT NULL CHECK(liveness IN ('ONLINE','DEGRADED','OFFLINE','UNKNOWN')),
  reason_code     TEXT NOT NULL,
  last_accepted_receipt_at_utc TEXT,          -- LAST_ELIGIBLE_RECEIPT_TIMESTAMP
  last_claimed_status TEXT,                    -- device claim, display only
  binding_revision INTEGER,
  boot_id          TEXT,
  evaluated_at_utc TEXT NOT NULL,              -- WORKER_EVALUATION_TIMESTAMP of this row
  clock_regression_detected INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (mode, environment, node_id)
);

-- per channel: server-measured freshness
CREATE TABLE f02c_channel_freshness (
  mode            TEXT NOT NULL,
  environment     TEXT NOT NULL,
  node_id         TEXT NOT NULL,
  channel_id      TEXT NOT NULL,
  tenant_id       TEXT NOT NULL,
  farm_key        TEXT NOT NULL,
  plot_key        TEXT NOT NULL,
  measurement_type TEXT,
  freshness       TEXT NOT NULL CHECK(freshness IN ('FRESH','STALE','UNAVAILABLE','UNKNOWN')),
  reason_code     TEXT NOT NULL,
  last_eligible_observation_at_utc TEXT,       -- LAST_ELIGIBLE_OBSERVATION_TIMESTAMP
  last_normalized_value REAL,
  last_normalized_unit  TEXT,
  last_observation_quality TEXT,               -- device claim, display only
  binding_revision INTEGER,
  evaluated_at_utc TEXT NOT NULL,
  PRIMARY KEY (mode, environment, node_id, channel_id)
);
```

Notes that matter:

- Scope keys `(mode, environment, tenant_id)` mirror the accepted `PLOT` prefix, so a
  scoped read is a plain `WHERE` and cannot be widened by a join mistake.
- `farm_key`/`plot_key` on freshness (not on liveness): liveness is a node property,
  freshness is a plot-visible quantity. This is deliberate.
- No physical/actuation column exists, so no downstream can misread one.
- **These are proposals, not applied migrations.** No `install_*` call is proposed
  here and none may be executed without Central review (§16 of the assignment).

## 4. Idempotency, concurrency and the lease question

### Idempotency

`project()` is a pure function of (durable evidence, now, policy). Writing the same
projection twice produces byte-identical rows. `INSERT ... ON CONFLICT DO UPDATE`
keyed on the primary key is therefore safe and idempotent by construction.

To make "no improvement without evidence" checkable across workers, the update is
guarded:

```sql
ON CONFLICT(mode,environment,node_id) DO UPDATE SET ...
WHERE excluded.evaluated_at_utc >= f02c_node_liveness.evaluated_at_utc
  AND NOT (f02c_node_liveness.liveness IN ('OFFLINE','UNKNOWN')
           AND excluded.liveness IN ('ONLINE','DEGRADED')
           AND excluded.last_accepted_receipt_at_utc
               IS f02c_node_liveness.last_accepted_receipt_at_utc)
```

i.e. a stronger state cannot be written over a weaker one unless the underlying
evidence timestamp actually advanced. This is the same discipline as F03's
"no command replay" applied to status.

### Concurrency

| Hazard | Mitigation |
|---|---|
| Two workers evaluate the same node | Both compute the same pure result from the same evidence; last-write-wins is harmless |
| Worker A has stale evidence, worker B fresh | Evidence timestamp guard above refuses A's downgrade-after-improvement |
| Partial write (node updated, channels not) | Single `BEGIN IMMEDIATE` transaction per cycle covering all rows |
| Read during write | SQLite readers see the pre-commit snapshot; no torn read |
| Worker dies mid-transaction | Rollback; projection returns to previous consistent state |

### Is a lease needed?

**Recommendation: no lease in F02-C.** Reasoning:

- The work is idempotent and pure; a lease exists to prevent duplicated *effects*,
  and there are none.
- A lease introduces a new class of failure (expired lease, split brain) that must be
  itself tested, for no correctness gain here.
- Central's instruction is explicit that scheduling/lease policy must be reviewed
  rather than assumed; the reviewable position is "not required for an idempotent,
  side-effect-free projection".

The residual risk is wasted work when two workers run, which is bounded and harmless.
This is **D08-D8**.

## 5. Transaction boundaries

One cycle = one transaction:

```
BEGIN IMMEDIATE
  read evidence (accepted receipts + authority, per subject)
  compute projection rows
  upsert node_liveness, upsert channel_freshness
  record cycle row (see §7)
COMMIT
```

Nothing else writes. There is no cross-database transaction, and none is claimed
(master plan §6.4 forbids claiming cross-DB atomicity; this design has a single
database by construction).

## 6. Recovery after partial processing

| Scenario | Behaviour |
|---|---|
| Crash before COMMIT | Transaction rolled back; previous projection intact; next cycle recomputes from evidence |
| Crash after COMMIT | Projection already consistent; next cycle recomputes identical rows |
| Evidence advanced while worker was down | Recompute uses current durable evidence and current `now`; result is the correct projection for that instant, not a replay of missed cycles |
| Long downtime | Subjects degrade naturally via age; no synthetic catch-up events are invented |
| Clock regressed across restart | `last_evaluation_at_utc` is durable, so the regression is detected after restart too |

Recovery therefore needs **no journal replay and no cursor**. This is a deliberate
consequence of making the projection a pure function; the alternative (incremental
cursor-based projection) would need a durable cursor, gap handling, and a
reconciliation path — three failure modes bought for a performance win that is not
needed at this scale.

**D08-D7** asks Central to confirm the pure-recompute choice against a
cursor/incremental projection.

## 7. Cycle record (health and observability)

```sql
CREATE TABLE f02c_evaluation_cycle (
  cycle_id        TEXT NOT NULL PRIMARY KEY,
  started_at_utc  TEXT NOT NULL,
  finished_at_utc TEXT,
  outcome         TEXT NOT NULL CHECK(outcome IN ('completed','failed','refused')),
  reason_code     TEXT,
  nodes_evaluated INTEGER NOT NULL DEFAULT 0,
  channels_evaluated INTEGER NOT NULL DEFAULT 0,
  clock_regression_detected INTEGER NOT NULL DEFAULT 0
);
```

This is the worker-health surface (§ D05) and the audit trail for "did the worker
actually run". It is append-only by convention; no triggers proposed, since a cycle
row is operational telemetry rather than authoritative evidence.

## 8. Explicitly out of scope

- No command outbox, no transport, no delivery attempt table — those are F03/F04.
  If a durable notification handoff is later required, the boundary is: F02-C writes
  projection rows; a downstream milestone reads them. No callback, queue or trigger
  is proposed now.
- No cross-database atomicity.
- No migration execution in this checkpoint.

## 9. Migration review requirement

Any implementation of §3 requires a reviewed, additive-only migration that:

1. creates new tables only (no `ALTER` of accepted `iot_*` tables),
2. is idempotent (`IF NOT EXISTS`),
3. is applied by an explicit installer, mirroring `install_schema`'s
   `BEGIN IMMEDIATE` + full-validation-then-commit discipline,
4. never touches the incident store or any historical database.

`D08-D1` (host selection) must be resolved before the migration can be written,
because the host determines whether the tables may carry `mode='simulation'` freely.
