# D07 — finite implementation and acceptance plan

## 1. Proposed implementation paths

Additive only. No accepted file is modified except `api/app.py` for the read route.

| Path | New/modified | Responsibility |
|---|---|---|
| `iot/f02c_contracts.py` | NEW | `Liveness`, `ChannelFreshness`, `ReasonCode` enums; frozen dataclasses; `project_liveness()`, `project_freshness()` pure functions; threshold-policy object |
| `iot/f02c_schema.py` | NEW | the two projection tables + cycle table, `install_projection(conn)` with `BEGIN IMMEDIATE` + full-validation-then-commit, mirroring `f02_schema.install_schema` |
| `iot/f02c_repository.py` | NEW | evidence reads (accepted receipts, authority chain) + idempotent guarded upserts; reuses the `_load_authority` query shape |
| `iot/f02c_worker.py` | NEW | `F02CWorker`: `evaluate_once()`, `start()`, `stop()`, cycle transaction, health row |
| `iot/f02c_read.py` | NEW | scoped read projection → response dict, with the disclosure discipline of `_load_authority` |
| `api/app.py` | MODIFIED | one additive route; no change to existing routes |
| `tests/test_f02c_*.py` | NEW | see §4 |

Reuse, not duplication:

- Authority revalidation: **copy the query shape** of `iot/f02_ingest.py:227`, not the
  function (it is inside the frozen file and must not be imported into a new
  transaction context it was not designed for). The design explicitly does **not**
  fork a second authority model; it reads the same seven tables with the same
  "all must be active" predicate.
- Freshness decision shape: `eligible` / `reason` / `checks` from
  `services/weather_provider.py`, same discipline.
- Clock seam: `_CLOCK`-style module-level seam, injectable in tests exactly as
  `tests/test_f02_b4_ingest.py:156` already does.

## 2. Modules explicitly NOT created

- No second state machine: pump/window states stay in `services/`.
- No parallel persistence layer: the projection is new *tables*, not a new *store*.
- No scheduler framework, no outbox, no queue, no transport.
- No modification of `iot/f02_ingest.py` or `iot/f02_b23_executor.py` (frozen:
  `8d42790ced…`, `0e5c803fac…`).

## 3. Expected schema delta

Three `CREATE TABLE` statements (D04 §3, §7) behind an explicit installer. No
`ALTER`, no data backfill, no touch to `iot_*` or `GreenhouseStore` tables.
Blocked on **D08-D1** (host selection).

## 4. Required test fixtures

| Fixture | Purpose |
|---|---|
| `seeded_node` | node + tenant + plot + binding + channel + grant, active |
| `accepted_telemetry(node, channel, at, value)` | one accepted observation at a controlled receipt instant |
| `accepted_heartbeat(node, at, claimed)` | one accepted heartbeat with a device claim |
| `duplicate_attempt(node, at)` | an `iot_ingest_attempt` with `duplicate` |
| `revoke_channel_grant(…)` / `supersede_binding(…)` / `new_boot(…)` | authority transitions |
| `FrozenClock` | wraps the `_CLOCK` seam (pattern from `tests/test_f02_b4_ingest.py:156`) |

## 5. Deterministic clock controls

`FrozenClock` for all matrix rows. Boundary rows use exactly `age == T` and
`age == T + 1µs`. No `sleep`, no real time, no `time.monotonic` in assertions.

## 6. Finite acceptance matrix

Twenty rows, one per required behaviour. Each row is a single test with a single
causal assertion. No Cartesian expansion: rows are chosen so that each exercises a
distinct decision path in D02/D03/D04.

| # | Behaviour | Expected causal outcome |
|---|---|---|
| 1 | Initial unknown state | node → `UNKNOWN`/`NO_ACCEPTED_EVIDENCE`; channel → `UNKNOWN`; **rows exist** (not absent) |
| 2 | Fresh eligible heartbeat | `ONLINE`/`RECENT_ACCEPTED_EVIDENCE` |
| 3 | Fresh eligible telemetry | node `ONLINE`; that channel `FRESH` |
| 4 | Liveness vs freshness diverge | node `ONLINE` while channel `STALE` (telemetry old, heartbeat fresh) — the states are independent |
| 5 | Exact freshness boundary | at `age == T_channel` → `FRESH`; at `T+1µs` → `STALE` |
| 6 | Exact liveness boundary | at `age == T_online` → `ONLINE`; `T+1µs` → still `ONLINE` if `≤ T_degraded`, i.e. `DEGRADED` |
| 7 | Missing channel data | channel with no observation → `UNKNOWN`, node unaffected |
| 8 | Unsupported channel data | `normalization_status='unsupported'` → `UNAVAILABLE`/`NORMALIZATION_UNSUPPORTED`, never `STALE` |
| 9 | Duplicate receipt without refresh | duplicate attempt after `T_channel` elapsed → channel still `STALE`; `received_at_utc` unchanged |
| 10 | Delayed observation | old `observed_at`, fresh receipt → `FRESH` on receipt age, ordering by D03 keys |
| 11 | Out-of-order delivery | recorded `out_of_order`; not eligible; projection unchanged |
| 12 | Future source timestamp | device instant far ahead → liveness unaffected; if beyond grace, `CLOCK_INCONSISTENT`; **no clamping** |
| 13 | Clock regression | `now` moves back → no improvement; `UNKNOWN`/`TRUSTED_CLOCK_REGRESSION`; degradation still allowed |
| 14 | Session superseded | `revoke_session` → node `UNKNOWN`/`AUTHORITY_NOT_ACTIVE`; channels `UNAVAILABLE` |
| 15 | Binding revision change | newer binding → old-revision observations not eligible; channel recomputed on new revision |
| 16 | Revoked authority | `iot_channel_grant.status='revoked'` → `UNAVAILABLE`, disclosure not widened |
| 17 | Device reboot | new `boot_id` → projection recomputes; liveness age unaffected by boot change; no reset of last eligible receipt |
| 18 | Restart recovery from nonempty persisted state | worker stopped, evidence advanced, worker restarted → projection equals the pure recompute; `last_evaluation_at_utc` respected |
| 19 | Idempotent transition | two identical cycles → row bytes identical; `evaluated_at_utc` advances only if `now` advanced |
| 20 | Concurrent worker execution | two workers same evidence → identical result; stale worker cannot downgrade after improvement (guard) |
| 21 | Failure during projection persistence | injected mid-transaction failure → rollback, previous projection intact, cycle row `failed` |
| 22 | Scoped read access | authorised tenant sees node; foreign tenant gets non-disclosing refusal; farm/plot in query never widens |
| 23 | Independent execution with clients closed | nonempty projection produced and read with API process not started and no client polling |
| 24 | Offline without physical-stop inference | `OFFLINE` projection carries no `pump_running`/`window_position`; test asserts the field set, i.e. absence is enforced |

Rows 1–24 map 1:1 onto the behaviours required by the assignment. Where the
assignment lists a behaviour that is a *combination* (e.g. "liveness versus freshness"),
one row covers the divergence rather than every pair.

## 7. Directly affected regression population

| Population | Why affected | Size |
|---|---|---|
| `tests/test_f02_b4_*.py` (8 modules) | reads the same immutable tables the projection reads | 110 (accepted) |
| `tests/test_f02_b1_schema.py`, `test_f02_b1_3_database.py` | schema invariants; an additive migration must not perturb them | small |
| `tests/test_f02_b2_*.py` | registry/binding/session authority surface | small |
| `tests/test_f02_b3_2_s2*.py` (v04) | script-mode/shared-tooling path if the worker uses it | 140 |

Deliberately **not** re-run at design time: S3–S5 historical populations and the whole
B4 suite. The assignment forbids repeating them for design. They are specified above
as the regression set for the *implementation* checkpoint only.

## 8. Required live lifecycle verification (future, not this checkpoint)

For implementation acceptance, and only then:

- worker started as a real process against a disposable database,
- writers active concurrently (this is where the carried-forward qualification bites),
- projection read with all clients stopped,
- WAL-aware verification of the projection file, using the F03 isolated-copy
  discipline for the *original* and an explicit quiescence statement for the live file,
- explicit statement that no live server/transport claim is made unless actually run.
