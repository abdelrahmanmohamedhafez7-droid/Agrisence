# D08 — consolidated Central decision table

One table, every unresolved policy, no fragmentation. Nothing below is re-asked if an
accepted authority already answers it — those are listed in §3 as closed.

Numbering `D1…D10` is F02-C-local and does not collide with the master plan's §12 `D1–D12`.

---

## 1. Unresolved decisions

### D1 — Which database hosts the status projection?

- **EXISTING_ACCEPTED_AUTHORITY**: none. Master plan §12 D2: *"Final DB engine and
  hosting … SQLite isolated simulation preserved"*, i.e. the final engine is undecided
  by policy.
- **EXACT_SOURCE_REFERENCE**: `iot/f02_schema.py:81` `CHECK(mode='simulation')`;
  `iot/f02_ingest.py` 16× `'simulation'`; `services/persistence.py` (no status fields,
  `grep -c` = 0); `iot/f02_database.py:27` (the only cross-import, fixture-only).
- **RECOMMENDED_OPTION**: **(a)** new `f02c_*` tables inside `f02-simulation.sqlite3`,
  carrying `mode='simulation'`, keeping F02-C inside the accepted simulation envelope.
- **ALTERNATIVE_OPTIONS_IF_MATERIAL**: (b) tables in `agrisense_state.sqlite3` beside
  `GreenhouseStore` — closer to a production read path but crosses the store boundary
  the frozen B4 code asserts; (c) a third database — cleanest separation, but creates
  a third store and risks the "two competing authoritative stores" prohibition.
- **ENGINEERING_REASON**: (a) reuses the accepted isolation model, inherits the
  immutability/authority tables in the same file so no cross-DB join is needed, and
  keeps every F02-C claim inside the scope Central has already accepted for B4.
- **SAFETY_IMPLICATION**: (a) cannot leak into production data because the mode
  constraint prevents it. (c) would need its own backup/restore and could be lost
  independently of the evidence it projects.
- **DOWNSTREAM_DEPENDENCY**: F03 (outbox shares the ledger DB), G01 (real hosting).
- **IMPLEMENTATION_BLOCKED_UNTIL_DECISION**: **YES**

### D2 — Device liveness thresholds `T_online` / `T_degraded`

- **EXISTING_ACCEPTED_AUTHORITY**: none. Verified: no `offline_after|stale_after|OFFLINE_|STALE_`
  constant exists in non-test source. `TRUSTED_PRODUCTION_CRITERIA` is empty
  (`rules/nutrition_assessment.py:165`), and master plan §12 D8 forbids promoting
  unverified scientific thresholds.
- **EXACT_SOURCE_REFERENCE**: `rules/nutrition_assessment.py:165`;
  `services/weather_provider.py:32` (`DEFAULT_FRESHNESS_SECONDS = 24*3600`) and `:37`
  (`FUTURE_GRACE_SECONDS = 60.0`) — **weather-data staleness, a different domain,
  cited as precedent only, not adopted.**
- **RECOMMENDED_OPTION**: **approve no fixed number in F02-C.** Ship the mechanism with
  `thresholds_approved=False`; every subject projects `UNKNOWN` with
  `THRESHOLD_POLICY_UNAPPROVED` until a separate operational policy assignment
  provides values. Central may alternatively approve provisional simulation-only
  constants (e.g. `T_online = 2 × expected heartbeat interval`, `T_degraded = 3 ×`).
- **ALTERNATIVE_OPTIONS_IF_MATERIAL**: (i) provisional values labelled
  `provisional_unverified` in the runtime output, mirroring the accepted
  `irrigation_simulation_thresholds.json` precedent; (ii) derive `T_online` from the
  heartbeat cadence the node actually demonstrates (self-calibrating — but then a
  silent node can never be detected, so this is offered only to be rejected).
- **ENGINEERING_REASON**: the mechanism is the deliverable; the number is an
  operational policy that Central alone can approve. Inventing one would be exactly
  the "arbitrary operational threshold" the assignment forbids.
- **SAFETY_IMPLICATION**: too-short `T` → false `OFFLINE` → nuisance alerts and
  pressure to "fix" a healthy node. Too-long `T` → a dead node looks alive. Both
  implications are real, which is why this is a policy call.
- **DOWNSTREAM_DEPENDENCY**: G04 offline alerts; M4-C.
- **IMPLEMENTATION_BLOCKED_UNTIL_DECISION**: **NO** (mechanism can be built and tested
  against an injected policy object). Values needed before any operational use.

### D3 — Per-channel freshness windows `T_channel` by measurement type

- **EXISTING_ACCEPTED_AUTHORITY**: none.
- **EXACT_SOURCE_REFERENCE**: `iot/f02_schema.py:97` `iot_channel_revision.measurement_type`
  is a free `TEXT` column, so the type vocabulary is itself not enumerated; no window
  exists anywhere.
- **RECOMMENDED_OPTION**: as D2 — mechanism now, values as policy. If Central wants
  provisional values, they must be **per measurement type**, never one global window
  (soil moisture and CO₂ do not share a cadence).
- **ALTERNATIVE_OPTIONS_IF_MATERIAL**: single global window (simple, wrong for mixed
  cadence — offered as a documented fallback if policy delay is unacceptable).
- **ENGINEERING_REASON**: a single global window would make one channel's cadence
  dictate every other channel's staleness.
- **SAFETY_IMPLICATION**: a slow-but-healthy channel marked `STALE` invites unnecessary
  intervention; a fast channel marked `FRESH` too long hides a real dropout.
- **DOWNSTREAM_DEPENDENCY**: G02 scoped monitoring; G04 green/yellow health.
- **IMPLEMENTATION_BLOCKED_UNTIL_DECISION**: **NO**

### D4 — Is a DEGRADED band retained?

- **EXISTING_ACCEPTED_AUTHORITY**: the vocabulary `online/degraded/offline/unknown`
  exists as a **device claim** in `iot/f02_schema.py:171`.
- **EXACT_SOURCE_REFERENCE**: same.
- **RECOMMENDED_OPTION**: retain `DEGRADED` in the server vocabulary with
  `T_degraded = T_online` (empty band) unless Central supplies a wider value. The state
  is then representable but unreachable.
- **ALTERNATIVE_OPTIONS_IF_MATERIAL**: remove `DEGRADED` from the server vocabulary
  entirely (three states) — cleaner, but collides with the four-state requirement in
  master plan §6.3 and would need re-adding later.
- **ENGINEERING_REASON**: the plan names four states; dropping one now and re-adding it
  later is churn. An empty band is honest: the state exists, the policy does not
  create it.
- **SAFETY_IMPLICATION**: none — an unreachable state cannot mislead.
- **DOWNSTREAM_DEPENDENCY**: G04 yellow health semantics.
- **IMPLEMENTATION_BLOCKED_UNTIL_DECISION**: **NO**

### D5 — Trusted-clock regression grace

- **EXISTING_ACCEPTED_AUTHORITY**: `_iso()` rejects naive/non-UTC instants
  (`iot/f02_ingest.py:141`); no regression grace exists.
- **EXACT_SOURCE_REFERENCE**: `iot/f02_ingest.py:141`; `services/weather_provider.py:37`
  (`FUTURE_GRACE_SECONDS = 60.0`, precedent only); `:1006` comment *"clock-skew grace
  only; no clamping"*.
- **RECOMMENDED_OPTION**: a configurable `clock_regression_grace`, defaulted to a
  bounded small value and recorded in the projection as an anomaly; **no clamping of
  stored evidence** (consistent with the accepted weather code's explicit refusal to
  clamp), and improvement-refusal on any regression **larger** than the grace.
- **ALTERNATIVE_OPTIONS_IF_MATERIAL**: zero grace (any backwards step refuses
  improvement — safest, produces noise on NTP step corrections); no grace at all
  (unsafe — a backwards clock silently resurrects an offline node).
- **ENGINEERING_REASON**: NTP steps are real; refusing all improvement on a 1 ms
  correction would permanently freeze status. Refusing on a large regression is the
  safety-relevant case.
- **SAFETY_IMPLICATION**: an unguarded backwards clock can report `ONLINE` for a node
  that has been silent for hours.
- **DOWNSTREAM_DEPENDENCY**: G02/A7 time discipline.
- **IMPLEMENTATION_BLOCKED_UNTIL_DECISION**: **NO** (default value needed; magnitude
  reviewable)

### D6 — Tenant-scoped read authority

- **EXISTING_ACCEPTED_AUTHORITY**: **none for tenant reads.** The only HTTP auth is an
  HMAC trusted-adapter token for one route (`api/app.py:732`). `api/app.py:391` states
  farm/plot is *not* an authentication boundary.
- **EXACT_SOURCE_REFERENCE**: `api/app.py:732–744`, `:391`, `grep -c 'api_key|Bearer|HTTPBearer|Security('` = 0.
- **RECOMMENDED_OPTION**: **(T2)** introduce a reviewed read principal + tenant-scope
  resolver, coordinated with G01 where users/roles/membership legitimately land.
- **ALTERNATIVE_OPTIONS_IF_MATERIAL**: **(T1)** serve only behind the existing
  trusted-adapter token (single-deployment, no tenant separation); **(T3)** defer the
  read route entirely to G01 and ship F02-C worker-only, exposed to no HTTP client.
- **ENGINEERING_REASON**: T2 is correct but adds a new authority surface; T1 reuses an
  accepted mechanism but cannot express tenant isolation; T3 is the most conservative
  and still satisfies "no dependency on Flutter/user polling" because the worker runs
  independently of any read API.
- **SAFETY_IMPLICATION**: T1/T3 risk cross-tenant disclosure if a route is later exposed
  without review; T3 has no route to disclose through.
- **DOWNSTREAM_DEPENDENCY**: G01, M4-B Flutter integration, M4-B05 GUI.
- **IMPLEMENTATION_BLOCKED_UNTIL_DECISION**: **YES** (blocks the read route only, not
  the worker)

### D7 — Pure recompute vs cursor/incremental projection

- **EXISTING_ACCEPTED_AUTHORITY**: `iot_stream_cursor` + `validate_replay`
  (`iot/f02_sessions.py:46`) provide gap/replay primitives for **ingress**, not for a
  projection.
- **EXACT_SOURCE_REFERENCE**: `iot/f02_schema.py:125`; `iot/f02_sessions.py:46,203`.
- **RECOMMENDED_OPTION**: **pure recompute** (D04 §6). No cursor, no replay, no
  reconciliation path.
- **ALTERNATIVE_OPTIONS_IF_MATERIAL**: incremental with a durable projection cursor and
  an `iot_ingest_attempt`-driven catch-up — faster on large volumes, but requires gap
  handling, a reconciliation pass, and a durable cursor: three new failure modes.
- **ENGINEERING_REASON**: at this scale the recompute cost is a bounded per-cycle
  aggregate; correctness and restart-safety are free rather than defended.
- **SAFETY_IMPLICATION**: a lost cursor in the incremental design silently freezes
  status. Pure recompute cannot drift from evidence by construction.
- **DOWNSTREAM_DEPENDENCY**: G02 scale-out if volumes grow.
- **IMPLEMENTATION_BLOCKED_UNTIL_DECISION**: **NO**

### D8 — Is a worker lease required?

- **EXISTING_ACCEPTED_AUTHORITY**: none; no lease or scheduler exists
  (`grep` finds only the frozen `iot/f02_b23_executor.py` thread).
- **EXACT_SOURCE_REFERENCE**: `iot/f02_b23_executor.py:208` (frozen, not a general worker).
- **RECOMMENDED_OPTION**: **no lease in F02-C.** Guarded idempotent upsert (D04 §4)
  makes duplicate workers harmless.
- **ALTERNATIVE_OPTIONS_IF_MATERIAL**: a single-row advisory lease row with expiry —
  prevents wasted work, adds split-brain testing burden.
- **ENGINEERING_REASON**: a lease protects *effects*; this projection has none. The
  residual cost of two workers is duplicated reads.
- **SAFETY_IMPLICATION**: none; the upsert guard already prevents an unevidenced
  improvement regardless of how many workers race.
- **DOWNSTREAM_DEPENDENCY**: G02 if a shared worker pool is introduced.
- **IMPLEMENTATION_BLOCKED_UNTIL_DECISION**: **NO**

### D9 — Worker evaluation interval and start mechanism

- **EXISTING_ACCEPTED_AUTHORITY**: none; no lifespan/startup hook exists in
  `api/app.py`.
- **EXACT_SOURCE_REFERENCE**: `api/app.py` (no `on_event`/`lifespan`);
  `iot/f02_b23_executor.py:208`.
- **RECOMMENDED_OPTION**: explicit `F02CWorker.start()` from the application bootstrap,
  **not** module import; interval configurable, default documented as provisional.
- **ALTERNATIVE_OPTIONS_IF_MATERIAL**: run `evaluate_once()` from an external timer
  (systemd/cron) with no in-process thread — simplest, most restart-friendly, and it
  sidesteps the concurrent-writer qualification entirely because each run is a fresh
  process.
- **ENGINEERING_REASON**: the external-timer option is genuinely attractive given
  carried-forward qualification 2 (concurrent writers). Offered as first-class.
- **SAFETY_IMPLICATION**: an in-process daemon thread that dies silently serves stale
  status; the cycle-health row makes it observable either way.
- **DOWNSTREAM_DEPENDENCY**: G02 orchestration.
- **IMPLEMENTATION_BLOCKED_UNTIL_DECISION**: **NO** (shape needed; interval is policy)

### D10 — Does `last_claimed_status` appear in the read contract?

- **EXISTING_ACCEPTED_AUTHORITY**: device claims are stored
  (`iot_heartbeat.status`, `iot_observation.quality`).
- **EXACT_SOURCE_REFERENCE**: `iot/f02_schema.py:171`, `:159`.
- **RECOMMENDED_OPTION**: expose it, nested under `authority: "device_claim"` and never
  as the primary field.
- **ALTERNATIVE_OPTIONS_IF_MATERIAL**: omit it entirely (safest against misreading;
  loses operator-useful context such as "the device itself reports a fault").
- **ENGINEERING_REASON**: the fault claim is operationally valuable — a device claiming
  `fault` on a channel is different from a server-side dropout. The nesting makes the
  distinction explicit rather than implied.
- **SAFETY_IMPLICATION**: exposing a claim risks a UI rendering it as truth; the
  nested `authority` field is the mitigation, and it must be enforced in tests.
- **DOWNSTREAM_DEPENDENCY**: M4-B Flutter, M4-B05 GUI rendering rules.
- **IMPLEMENTATION_BLOCKED_UNTIL_DECISION**: **NO**

---

## 2. Summary

| ID | Blocks implementation | Type |
|---|---|---|
| D1 host database | **YES** | architecture |
| D2 liveness thresholds | NO | operational policy |
| D3 channel windows | NO | operational policy |
| D4 DEGRADED band | NO | vocabulary |
| D5 clock regression grace | NO | operational policy |
| D6 read authority | **YES** (read route only) | architecture/security |
| D7 recompute vs cursor | NO | architecture |
| D8 lease | NO | architecture |
| D9 interval/start mechanism | NO | operational |
| D10 claimed-status exposure | NO | contract |

Only **two** decisions block implementation, and only D6 blocks a *route* rather than
the worker. The remaining eight can be answered after the mechanism exists, because
each is injected through a policy object or a configuration value in the design above.

## 3. Closed — already answered by accepted authority, not re-asked

| Question | Accepted answer | Reference |
|---|---|---|
| Receipt timestamp authority | server clock only, no client input | `iot/f02_ingest.py:138` |
| Duplicate must not refresh | structurally true — duplicate writes no event | `iot/f02_ingest.py:494`, `iot/f02_schema.py` unique keys |
| Ordering identity | `(node, boot_id, stream, sequence)` | `iot/f02_schema.py` `EV` |
| Reboot identity | `iot_boot` one-active + new cursors | `iot/f02_schema.py:119,180` |
| Authority revalidation | seven dimensions, all active, non-disclosing | `iot/f02_ingest.py:227` |
| Physical-stop inference | forbidden | master plan §6.3; B4 scope |
| Cross-DB atomicity | forbidden to claim | master plan §6.4 |
| Outbox/transport | F03/F04 only | master plan §6.4, §6.5 |
| Scheduler redesign | G02 only | master plan §6.7 |
| Frontend authority | none | master plan §7.4 |
