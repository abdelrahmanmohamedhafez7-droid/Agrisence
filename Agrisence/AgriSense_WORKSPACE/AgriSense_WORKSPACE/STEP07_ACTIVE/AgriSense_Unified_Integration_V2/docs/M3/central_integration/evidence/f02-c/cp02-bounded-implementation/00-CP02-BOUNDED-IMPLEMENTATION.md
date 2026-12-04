# F02-C CP02 — Bounded Implementation (isolated simulation)

**Checkpoint:** `F02_C_CP02_BOUNDED_IMPLEMENTATION`
**Entry head:** `d72990532c570b1525e8f291d6aeb551c28c80ab`
**Entry tree:** `2003347c753a2384b9ce0441bcc79c1e8967a13d`
**Scope:** `F02_C_IMPLEMENTATION_SCOPE=ISOLATED_SIMULATION`
**HTTP route:** `F02_C_HTTP_ROUTE=DEFERRED_TO_G01`
**Production thresholds:** `PRODUCTION_THRESHOLDS=NOT_AUTHORIZED`
**Physical operation:** `PHYSICAL_OPERATION=NOT_AUTHORIZED`

This checkpoint implements, inside the existing isolated simulation database, a
server-side liveness and channel-freshness projection. It creates no HTTP route,
edits no frozen B4 source, adds no second SQLite writer, and produces no physical
authorization of any kind.

---

## 1. What was added

| Path | Status | Purpose |
|---|---|---|
| `iot/f02c_contracts.py` | new | Policy, verdicts, state derivation, canonical instants |
| `iot/f02c_schema.py` | new | Exact versioned `f02c_*` extension, atomic install, validation |
| `iot/f02c_repository.py` | new | Typed evidence reads, evidence-bound projection writes |
| `iot/f02c_worker.py` | new | Standalone one-shot/per-interval worker |
| `iot/f02c_read.py` | new | Scoped internal read contract (no route) |
| `tests/test_f02c_projection.py` | new | 49 tests on the accepted ingress and real lease |
| `iot/f02_managed_database.py` | **modified, additive** | `install_f02c_extension()` + exit-time validation |

`iot/f02_managed_database.py` is the only pre-existing file changed:
**19 lines added, 0 removed** (`git diff --numstat`). Nothing was reordered,
weakened or deleted.

Frozen B4 sources are byte-identical to their accepted publication:

```
8d42790ced6b202bf4705d02aaa2d951c66239d1  iot/f02_ingest.py
0e5c803facfc721f442f9ce03438d8a3cf6f5197  iot/f02_b23_executor.py
```

---

## 2. D1 — the extension lives in the existing store, under the existing lease

Five tables, all in the `f02c_` namespace:

```
f02c_projection_meta      version marker + durable clock high-water
f02c_node_liveness       one row per (mode, environment, node_id)
f02c_channel_freshness   one row per (mode, environment, node_id, channel_id)
f02c_device_claim        device assertions, labelled and separate
f02c_evaluation_cycle    cycle journal (health, not domain state)
```

`CHECK(mode='simulation')` is preserved on every table that carries a mode.

**Why a new namespace is admissible.** Every accepted validator is
prefix-namespaced rather than inventory-exact, and this was measured, not assumed
(`04-namespace-and-inventory.log`):

| Validator | Filter | Objects before | Objects after |
|---|---|---|---|
| `f02_schema._iot_objects` | name/tbl_name starts `iot_` | 106 | 106 |
| `f02_registry_extension._objects` | GLOB `f02_registry_*` | 12 | 12 |
| `f02_b23_validation._objects` | GLOB `f02_b23_*` | 12 | 12 |

`validate_schema` still raises nothing with the extension present, and no accepted
table gained or lost a column (`iot_node` 8, `iot_observation` 27, `iot_event` 19,
`iot_heartbeat` 12). This is a *prefix* property, not an inventory-wide exemption:
no accepted predicate was relaxed, and no `iot_`-prefixed object was added.

**No independent writer.** The worker reaches SQLite only through
`ManagedSimulation`. It holds no writable connection of its own; a test asserts the
module contains no `sqlite3.connect`, no `_writer` and no `writable_schema`. The one
connection it can open is the existing read-only snapshot helper, used only to decide
whether to run at all.

**One consistent snapshot.** The high-water read, all evidence reads and all
projection writes share a single `BEGIN IMMEDIATE` transaction, so the cycle cannot
observe a half-updated world.

---

## 3. D2/D3 — a typed, immutable, inert-by-default policy

`FreshnessPolicy` is frozen and carries `policy_id`, `version`, `approved`,
`qualification`, band windows, per-type channel windows with a mandatory `'*'`
fallback, source-time limits and an evaluation interval.

`usable` is `approved and qualification == 'synthetic_simulation'`. A policy that is
unapproved, or that claims `production` qualification, is **inert**: it yields
`UNKNOWN / THRESHOLD_POLICY_UNAPPROVED` rather than a permissive status. This is
stronger than refusing to construct it, because inertness holds even if such a policy
reaches the projection by another route (test:
`test_unapproved_or_production_qualified_policy_is_inert`).

Only `SYNTHETIC_TEST_POLICY` is constructed in this checkpoint. Its numbers are a
test fixture and are **not** production defaults; `PRODUCTION_LIVENESS_THRESHOLDS`
and `PRODUCTION_CHANNEL_THRESHOLDS` remain `UNAPPROVED`.

---

## 4. D4 — liveness derivation, evaluated in contractual order

Order is: policy usability → authority → clock sanity → age.

```
0 <= age <= T_online                 -> ONLINE    RECENT_ACCEPTED_EVIDENCE
T_online < age <= T_degraded         -> DEGRADED  EVIDENCE_AGING
age > T_degraded                     -> OFFLINE   EVIDENCE_EXPIRED
age < 0 (receipt in the future)      -> UNKNOWN   RECEIPT_IN_FUTURE
```

Negative age is refused **before** the band test, so evidence from the future can never
satisfy `age <= T_online` and report ONLINE. `T_degraded > T_online` is enforced at
construction (`PolicyError`), so DEGRADED is reachable and OFFLINE is not premature.

All four states are demonstrated on real accepted evidence
(`test_liveness_reaches_online_degraded_and_offline`), so the worker is not
permanently inert. Boundary instants are inclusive
(`test_exact_window_boundaries_are_inclusive`).

Per §10, liveness uses the latest **server receipt**, and the channel's current
measurement is ordered by **source time**.

---

## 5. D5 — durable clock high-water, zero grace, recovery permitted

`TRUSTED_CLOCK_REGRESSION_GRACE=0`, `CLOCK_REGRESSION_CAN_REFRESH_STATUS=FALSE`.

The high-water mark is durable in `f02c_projection_meta` and monotone. Monotonicity is
enforced **in the write itself**:

```sql
UPDATE f02c_projection_meta SET clock_high_water_utc=?
WHERE component='f02c_projection'
  AND (clock_high_water_utc IS NULL OR clock_high_water_utc < ?)
```

A single authoritative marker is used rather than a copy in every subject row: with a
per-row copy, "the durable boundary advanced" would itself look like a state change
and would defeat the idempotency guard.

When a cycle's instant is behind the boundary it is still recorded, but evaluation
uses the boundary instead of the suspect instant, so a backward clock cannot refresh a
subject. The cycle is journalled with `clock_regressed=1` and reason
`CLOCK_REGRESSION`. Because the mark is durable and never rewinds, a later
genuinely-forward clock recovers normally — the projection is not frozen
(`test_recovery_after_clock_is_corrected`).

---

## 6. §14 — the upsert is bound to evidence, not to labels

The CP01 guard was **not** adopted verbatim. Each write is an explicit
read-then-decide inside the same `BEGIN IMMEDIATE` snapshot:

1. evidence identity, policy identity and all projected columns unchanged → `skip`;
2. a stored receipt **strictly newer** than the incoming one → `skip` (a stale worker
   in another process cannot displace newer evidence);
3. otherwise → write.

Only *evidence* ordering blocks a write. State labels are never ordered, so both
required behaviours work:

* legitimate degradation from elapsed time (same evidence, later evaluation);
* legitimate recovery after a policy change or clock correction.

Displacement is only meaningful between two **present** selections. An incoming row
with no selection is a *withdrawal* (authority lost, grant revoked, sole eligible
evidence became raw-only) and is allowed to clear the stored selection. Treating
"no incoming selection" as "stale evidence" would freeze a channel `FRESH` forever.
This was found by a failing test, not by inspection.

---

## 7. §13 (D6 → T3) — scoped internal read, no route

`iot/f02c_read.py` exposes `node_status`, `channel_status` and `node_view` over a
caller-supplied `ReadScope`. A caller-supplied tenant string is **not**
authentication, and the module does not pretend otherwise: scope resolution belongs
to the trusted caller, and this layer only refuses results outside the granted set.

Foreign scope gets a **non-disclosing** refusal (`ScopeRefused('scope refused')`) that
carries no node, tenant or count. Farm/plot filters can only narrow; they never widen.

`api/app.py` was not modified and no route exists. `published_http_contract()` emits
the versioned response contract proposed for G01, marked
`DEFERRED_TO_G01` / `REQUIRES_GENERAL_TENANT_READ_AUTHORITY_OWNED_BY_G01`.

---

## 8. D8 (§15) — no new lease table; real competing processes

No lease table was added. Exclusion uses the accepted POSIX startup lock and the
accepted `ManagedSimulation` admission. Concurrency is tested with **actual OS
processes**, never two calls in one process: six concurrent worker processes race for
one lease and produce 2 completed / 5 refused, with exactly one subject row
(`03-autonomy-and-concurrency.log`).

---

## 9. D9 (§16) — standalone worker, genuinely autonomous

The worker imports no API, FastAPI/Flask/Starlette/Uvicorn, `requests`/`httpx`, and no
Flutter or Swagger artifact. It is externally scheduled; this checkpoint adds no
general scheduler.

```
python -m iot.f02c_worker --root <sandbox> --environment <env> [--interval N]
```

Lifecycle: acquire lease → validate → read evidence → derive → write → commit →
release. One `--interval` process ran three unattended cycles and exited 0, and two
further independent one-shot processes each completed, for five durable cycles
(`03-autonomy-and-concurrency.log`).

**Failure reporting is bounded and honest.** Cycles are journalled only when the
database is available; the worker does **not** claim durable in-database failure
logging for the case where the database itself is unavailable — it reports to stdout
with a nonzero exit status instead.

---

## 10. D10 (§17) — a claim is never a verdict; OFFLINE is never physical

Device claims live in their own labelled table with `authority='device_claim'` and are
never merged into the server verdict. `f02c_node_liveness` has no pump, valve, window,
actuation, physical or irrigation column at all — the absence is structural, and a
mutation adding one is caught by the suite. The internal read returns
`physical_state: 'NOT_DETERMINED'`, and `production_thresholds_approved` is `False`.

OFFLINE means only that accepted receipt evidence aged out. It never means a pump
stopped, a window closed, or a device is physically idle.

---

## 11. Defects found and fixed during implementation

These were found by tests failing, not by inspection, and are recorded because each
would have been a silent wrong answer in service.

| # | Defect | Consequence if shipped |
|---|---|---|
| 1 | `iot_channel` has no `binding_revision` | channel subjects query raised; no channel ever evaluated |
| 2 | Accepted instants are **variable width** (`…:00Z` vs `…:00.5Z`) | SQL text ordering/`MAX`/`<` **inverts**: `00.5s` sorts before `00s` |
| 3 | `_source_order` compared instants as text | newest-measurement selection could pick the older reading |
| 4 | Positional column indices in the freshness guard | `current[8]` was `selected_event_id` (`"b1:0"`), raising `PolicyError` on the third cycle |
| 5 | High-water copied into every subject row | boundary advance looked like a state change; idempotency guard defeated |
| 6 | Stale-evidence guard treated withdrawal as staleness | a `FRESH` channel could never be cleared once any value was seen |
| 7 | Predictable refusal raised *inside* the lease | wedged a healthy sandbox permanently (lease marks ownership uncertain) |
| 8 | Lease validated the registry/B23 extensions on exit but not F02-C | a corrupted extension could publish silently |

Fix 2/3 is structural: evidence instants are always compared as parsed values, and only
columns the projection owns are written in fixed-width canonical form. No accepted
receipt timestamp is ever rewritten — the projection never modifies evidence, it only
reads it.

---

## 12. Measurements

Runner: `python -E -B`. All results below are from the logs in this directory.

| Suite | Result |
|---|---|
| `tests/test_f02c_projection.py` | **49 passed** |
| accepted managed-database + B4 suites | **98 passed** |
| accepted registry/sessions/B1/verification suites | **300 passed** |
| total accepted regression | **398 passed, 0 failed** |
| mutation battery | **10 / 10 mutants caught** |
| six concurrent processes | 2 completed, 5 refused, 1 subject row |

Historical S3/S4/S5 populations were **not** re-run; their accepted evidence stands and
is not re-claimed here.

---

## 13. Boundaries held

Not done, by instruction: B4 source edits; `api/app.py` changes; HTTP route; a second
SQLite writer; a general scheduler; production thresholds; migration against default,
historical or owner databases; protected incident residue; F03/F04; deployment; any
physical device operation.

The protected duplicate ref `arena/b7904c38-agrisense@91ff1cf386e38d273f0c7384ac6c4472c480eabb`
is preserved, branch spelling is unmodified, PR #7 is untouched, and the A7 branch was
not consumed.
