# P7 G04 interface register — CP01

CP01 adds one private Python seam at `scripts/parallel/p7_alerts_notifications/adapter.py`. It has no network, file/database, route, scheduler, worker, queue, live-provider, authority-registry, or actuation interface. Callers must supply already validated evidence; this module is not an API or a production contract.

## Python surface

| Symbol | Input/output | Behavior and status |
|---|---|---|
| `EvidenceScope(tenant_id, farm_id, plot_id, crop_id, device_id)` | Five nonblank strings → immutable scope labels | Rejects a missing/blank dimension. The labels are caller assertions only; it does not authenticate or authorize them. |
| `SourceEvidence(scope, source_family, source_record_id, source_event_id, source_state)` | Exact source identity/state → immutable evidence envelope | Rejects missing identifiers/states. For `f02c.liveness` and `f02c.freshness` only, reuses the existing `iot.f02c_contracts` vocabularies; it imports no threshold or time rule. All other source families/states remain opaque. No event ID, source time, measurement, receipt, diagnosis, or recovery evidence is fabricated. |
| `build_notification_candidate(evidence)` | `SourceEvidence` → `NotificationCandidate` | Produces `candidate_id = p7e-<SHA-256>` from a fixed CP01 identity tuple: scope dimensions, source family, record ID, and event ID. It also emits a separate SHA-256 fingerprint over the exact caller-supplied scope/family/record/event/state payload. State is excluded from the candidate key but included in the fingerprint, so a same-identity conflicting payload is visible rather than silently treated as an exact replay. It does not store, deduplicate, sort, clear, replace, or dispatch. |
| `NotificationCandidate` | Immutable in-memory value | Carries exact scope and source labels plus `scope_authority=UNVERIFIED_CALLER_ASSERTION`, `classification_status=UNCLASSIFIED_POLICY_UNAPPROVED`, `resolution_status=UNAVAILABLE_APPROVED_RECOVERY_CONTRACT`, `delivery_state=not_attempted`, and `dispatch_permitted=false`. It is a candidate envelope, not an accepted alert or delivery record. |
| `project_interaction_intent(candidate, action)` | Candidate + exact `acknowledge`, `read`, or `mute` string → `InteractionIntent` | Returns an inert proposal with persistence `NOT_IMPLEMENTED`, authorization `NOT_EVALUATED`, `lifecycle_changed=false`, and `resolution_effect=false`. It does not mutate the candidate. Any other action (including `resolve`) is rejected. |
| `request_resolution(candidate)` | Candidate → always raises `PolicyUnavailable` | There is no approved recovery-evidence schema or accepted G04 resolution policy in CP01. ACK/read/mute are not resolution evidence. |
| `request_indicator_intent(node_id, evidence)` | Node ID + immutable tuple of source facts → always raises `PolicyUnavailable` | No indicator colour is emitted until per-node evidence inventory, durable receipt, freshness/timing policy, and P4/G04 reconciliation are independently accepted. Invalid/missing node identity is rejected separately. No green/yellow/red/buzzer behavior is implemented. |
| `classify_delivery_state(value)` | Exact string / `DeliveryState` / `None` → `DeliveryState` | Preserves only exact values `not_attempted`, `queued`, `provider_accepted`, `delivered`, `provider_error`, `unknown`. All other values become `unknown`. This is vocabulary preservation only: there is no provider, state transition, retry, receipt, or delivery claim. |

## Identity and evidence semantics

- The key is deterministic for the exact caller-supplied scope and producer-owned source identity. The state fingerprint is distinct and must be compared by any future durable owner before treating same-key records as the same payload.
- The adapter contains no clock or ordering comparator. It cannot decide whether an observation is fresh, newest, recovered, stale, or eligible. Distinct source event IDs produce distinct immutable candidates; this does not establish durable anti-storm behavior.
- `OFFLINE` is carried as `OFFLINE`, not `stopped`. F02-C `UNKNOWN`/`UNAVAILABLE` remains distinct from `ONLINE`/`FRESH`. The module does not infer physical state or healthy/normal state.
- A command acknowledgement is carried as a command fact; it does not contain measured-flow fields or resolution effect. An upload fact is not inference/diagnosis. A source status is never mapped to alert severity or lifecycle.
- All five scope dimensions must be present before a candidate can be formed. Their presence is not proof of tenant/farm/plot/crop/device authority; authorization and non-disclosing reads remain outside CP01.
- CP01's identity serializer is local to this adapter and is **not** JCS/F01 canonicalization. F01 raw JSON must continue through the existing strict F01 validator without reserialization.

## Not part of the interface

No REST route, OpenAPI schema, P2 `/api/v2` path, event subscription, scheduler, database, durable outbox, provider receipt, notification preference, recipient policy, alert threshold, recovery transition, per-node indicator output, or device actuation is exposed. The R1-only scope-comparison and evidence-proposal seams are specified in `evidence/R1/R1_SOURCE_COVERAGE_MATRIX.md`; they remain synthetic/non-dispatchable and do not widen this CP01 interface. Any future integration requires accepted exact source/schema pins, authority ownership, evidence and Independent Central review before CP02.