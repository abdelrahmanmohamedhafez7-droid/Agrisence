# P7 CP02 — bounded fault and incident lifecycle design

**Checkpoint:** `P7_CP02_R1_FINITE_CORRECTION` (additive to the historical CP02 candidate)
**Disposition:** bounded synthetic-only CP02-R1 candidate; not independently accepted; separate review pending
**Execution branch:** `arena/f1a30657-agrisence`
**CP02 entry:** `09c9a5cc4441e54886e920a12a42e2679e54b733` / tree `e06ccd9e6ee20068d06f31371ed53ee5035a363e`
**CP01 disposition:** independently `ACCEPTED_BOUNDED`; see `../CP01/INDEPENDENT_CENTRAL_ACCEPTANCE.json`.

## Scope and authority boundary

CP02 adds `scripts/parallel/p7_alerts_notifications/cp02_lifecycle.py`, an isolated file-backed SQLite lifecycle candidate. It reuses CP01 `adapter.py` for deterministic source-event identity and R1 `r1_seams.py` for strict source proposal classification and a separately supplied synthetic scope comparison. It does not alter those CP01/R1 source files or any production/shared path.

Every policy rule implemented here is a fixed, versioned test fixture (`p7-cp02-synthetic-policy/1`). Each carries `policy_classification=SYNTHETIC_FIXTURE_ONLY` and `production_approved=false`. CP02's synthetic severities `S1`/`S2` and its recovery age bound are test behavior only. They do not define accepted G04 severity, production freshness, trigger, recovery, or escalation policy. Unknown or absent mappings are recorded as unavailable/inert; an unknown mapping identifier is refused.

Caller scope assertions are kept separately from `SyntheticSimulationContext.scope_context`. The only context used by this candidate is the R1 `synthetic_scope_context`; `compare_scope_claims` compares all five dimensions (`tenant_id`, `farm_id`, `plot_id`, `crop_id`, `device_id`). A match is still `SYNTHETIC_FIXTURE_ONLY`, with no production authentication, recipient authorization, or dispatch permission. The caller's producer `synthetic` flag is preserved as an assertion, not treated as proof of source truth.

## Versioned event and evidence admission

`ProducerEvidence` carries the exact source family/ref/version/blob, source record ID, producer event ID, source state, provenance, and explicit synthetic marker. Event admission also requires caller scope claims, a separate synthetic simulation context, a resource identity when a fixture mapping requires one, and four distinct time values:

1. `source_observed_at` — source observation; may remain absent or invalid and is preserved with an explicit unavailable/invalid classification.
2. `received_at` — receipt time.
3. `processed_at` — processing time.
4. `trusted_simulation_at` — time from the separate synthetic fixture context.

F01's pinned timestamp validator is reused through the R1 proposal seam. CP02 does not infer event order from receipt or processing times and does not add production freshness thresholds. Out-of-order and ambiguous evidence remains in immutable event history with no state rollback.

The source candidate ID comes from `build_notification_candidate` and is distinct from incident correlation. Exact producer payload, scope, resource, policy mapping, source-observation time, and recovery evidence determine the immutable event-content fingerprint. Receipt, processing, and simulation times are stored separately in append-only `event_attempt_log`; a redelivery with the same source evidence but later receipt is suppressed as a replay while its distinct attempt times are retained. Reusing one event ID with conflicting source/policy/scope/recovery content raises `EventIdentityConflict` before lifecycle mutation.

## Incident identity, lifecycle and audit

The incident root key is SHA-256 over `p7-incident-identity/1`, the complete separately matched synthetic scope, resource type, resource ID, and fault code. It excludes producer event identity. The same fault/resource in one scope correlates to one incident episode; different tenants, scope dimensions, resources, or fault codes cannot share that identity. Each resolved recurrence uses a stable root incident ID and a new numbered episode ID.

Only an exact allowlisted fixture rule may create, correlate, escalate, or attempt recovery. A valid synthetic fault opens one episode; distinct storm events are preserved as evidence but correlated without creating additional incidents/audit transitions. Escalation is monotonic within the fixture rank ordering and is append-audited. Unknown, unavailable, invalid, stale, and offline labels never become healthy or physical-state assertions. Offline is not interpreted as stopped.

The fixture first requires the explicit time-consistency order `source_observed_at <= received_at <= processed_at <= trusted_simulation_at`; invalid, unavailable, future, or inconsistent time evidence is preserved without lifecycle effect. Lifecycle comparison then uses the fixture `source_clock_id`, not producer event ID: unrelated clock identities are incomparable and remain `UNORDERED_SOURCE_CLOCK_PRESERVED`; only evidence with the same clock identity can be ordered by source observation, with simulation time a monotonic veto. Older evidence is `OUT_OF_ORDER_PRESERVED`; equal-time distinct events are `ORDERING_AMBIGUOUS_PRESERVED`. These conditions are synthetic fixture rules, not production clock authority or freshness policy. An episode after resolution is allowed only if the earlier episode has a persisted eligible recovery transition and the recurrence is later under the fixture's ordering checks.

Recovery is accepted only under the exact synthetic recovery mapping and when all checks pass: active target episode exists; evidence schema and recovery policy version match; explicit synthetic provenance/marker are present; target incident/episode and resource/fault identity match; evidence source event ID/state and observation time agree with the event; the observation is ordered after the last fault evidence; and the synthetic-only age bound is satisfied. Missing, stale, future, mismatched, unversioned, out-of-scope, or unordered recovery is preserved as a rejected event with no clear. No recovery occurs from silence, elapsed time alone, offline state, absent telemetry, ACK/read/mute, or provider/command status.

`event_log`, `event_attempt_log`, `lifecycle_audit`, and `interaction_log` are append-only tables protected by SQLite update/delete triggers. `incident_projection` is a mutable current snapshot; each lifecycle transition has a corresponding immutable audit entry and source event. Event identity is durable within the candidate store; interaction identity is durable within the full five-dimension synthetic scope (`interaction_id`, `scope_json`) so a same-ID record in another scope neither collides nor becomes an existence probe. All writes use explicit `BEGIN IMMEDIATE`, `COMMIT`, and `ROLLBACK` with foreign keys, WAL, and `synchronous=FULL` in the local fixture database.

## Interactions

`record_interaction` accepts only `acknowledge`, `read`, or `mute`; each record includes interaction ID, actor ID, separately supplied synthetic actor authorization, caller scope claims, trusted simulation scope, exact incident/episode target, action time, receipt time, processing time, and simulation time. The actor fixture must match the caller and scope, allow the exact action, and target an incident in the same synthetic scope. Conflicting IDs, foreign actors/scopes, missing targets, and `resolve` are refused. Interaction rows are append-only and schema checks force `lifecycle_changed=0` and `resolution_effect=0`.

## Fixed fixture mappings and source reuse

| Mapping family | Explicit fixture evidence / preserved labels | Bounded behavior |
|---|---|---|
| Low tank | `fixture.water_source`; `faulted`/`available`; state labels borrowed from the inventoried water-source vocabulary | Synthetic `LOW_TANK` test incident and synthetic recovery only; no production sensor or threshold mapping. |
| No flow | `fixture.pump_result`; `flow_fault`/`confirmed`; source terms are preserved from the inventoried pump/Rule 4 lifecycle | Synthetic `NO_FLOW` test incident; command ACK is never mapped to measured flow or recovery. |
| Ventilation window | `fixture.ventilation_window`; `unknown_window` | Observation only; unknown window/position never becomes closed, safe, or recovered. |
| Camera capture | `fixture.camera.capture`; `captured` | Observation only; receipt/capture is not inference, diagnosis, or disease evidence. |
| Completed disease inference | `fixture.disease.inference.completed`; explicit completed synthetic finding and pinned synthetic fixture identity | A distinct, unapproved synthetic test mapping only; missing/unavailable inference and camera receipt cannot use it, and no clinical diagnosis or production model result is claimed. |
| F02-C offline | Exact `iot/f02c_contracts.py` source/blob and `OFFLINE` vocabulary | Source-backed label plus synthetic observation rule only; not a physical stopped/fault conclusion. |
| Unknown/unavailable/stale/unmapped | Existing exact F02-C labels where applicable; otherwise explicit `p7-cp02-fixture/1` | Immutable, visible non-lifecycle evidence; no healthy/fresh inference. |

## Directive 06 finite-correction result

The additive CP02-R1 controls verify exact mapping source identity/version/provenance, distinct producer-event and fixture-clock identity, preservation of unrelated clocks as unordered, source/receipt/processing/simulation time consistency, five-dimension consumer-read and aggregate isolation, non-disclosing interaction-target refusal, and separation of camera receipt/unavailable inference from completed synthetic inference. The bounded run passed CP01/R1 45/45, C01–C20 20/20, R1 corrections 7/7, eight causal mutations, the preserved historical dedicated group 65/65, and complete discovery 72/72 with zero failures/errors/skips. This is candidate test evidence only; the detailed node IDs, hashes, mutation evidence, and source freeze are in `R1/execution/` and `R1/mutations/`. Independent Central CP02-R1 review remains pending.

The unsupported `fixture.*` producer families, recovery-evidence schema `p7-cp02-synthetic-recovery-evidence/1`, policy schema `p7-cp02-synthetic-policy/1`, synthetic recovery policy `p7-cp02-synthetic-recovery-policy/1`, and F01/R1 proposal metadata remain visibly versioned and unapproved for production. Source and behavior references are `SOURCE_INVENTORY.md` and `evidence/R1/R1_SOURCE_COVERAGE_MATRIX.md`; neither is expanded into a production mapping by this candidate.

## Persistence limits

The database path is explicit and file-backed; `:memory:` is refused because it cannot demonstrate restart durability. This is a local isolated SQLite fixture only. Tests use temporary directories outside tracked source. There is no database migration for shared application data, production storage service, competing authority registry, worker, scheduler, outbox, provider, route, or notification delivery. The C14-C16 checks demonstrate only this candidate's reopen, cross-process duplicate, transaction rollback, and append-only behavior in the bounded Python 3.11.2 / SQLite 3.40.1 environment.

**Existing interaction-key compatibility limitation:** the current fresh-table definition uses `PRIMARY KEY (interaction_id, scope_json)`, while a prior table with the global `PRIMARY KEY (interaction_id)` remains unchanged when the initializer executes `CREATE TABLE IF NOT EXISTS`. A focused in-memory SQLite DDL probe confirmed that such an existing global-key table keeps the old key and rejects the same opaque interaction ID in a second synthetic scope; a fresh composite-key table accepts both scoped records. No database migration, rebuild, or existing-data compatibility qualification was performed. Do not assume an existing global-key CP02 database is upgraded or compatible with cross-scope interaction-ID reuse.

## Explicit exclusions

No production authentication/authorization, accepted G04 trigger/severity/recovery/recipient policy, freshness threshold, actual physical measurement, camera inference/diagnosis, service graph, delivery, retry/backoff, CP03 outbox, CP04 interface/indicator/buzzer, CP05 integrated regression, canonical runtime qualification, Central integration, merge/PR, physical command, actuation, or live operation is implemented or claimed. All P7-T01–T13 results remain partial CP02 candidate controls only; see `CP02_P7_T01_T13_CROSSWALK.md`.
