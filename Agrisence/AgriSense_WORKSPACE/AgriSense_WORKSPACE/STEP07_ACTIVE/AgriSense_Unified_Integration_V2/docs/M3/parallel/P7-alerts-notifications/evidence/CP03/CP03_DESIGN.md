# P7 CP03 / CP03-R1 — isolated synthetic notification outbox design

**Current checkpoint:** `P7_CP03_R1_FINITE_CORRECTION`
**Current classification:** bounded synthetic-development candidate; Independent Central CP03 review pending
**Historical baseline:** Directive 08 CP03 design and qualification statements below are retained as the initial checkpoint record; Directive 09 addendum at the end supersedes only the explicitly corrected behaviors and current qualification counts.
**CP02 prerequisite:** `ACCEPTED_BOUNDED` only within the scope recorded at `../CP02/INDEPENDENT_CENTRAL_ACCEPTANCE.json`
**Execution branch:** `arena/f1a30657-agrisence`
**Implementation:** `scripts/parallel/p7_alerts_notifications/cp03_outbox.py`
**Test controls:** `tests/parallel/p7_alerts_notifications/test_cp03_outbox.py` (C01–C32)

## 1. Boundary and data flow

CP03 adds an explicitly file-backed, isolated SQLite candidate. It accepts only synthetic fixture identities and versioned transition labels. It does not attach to a CP02 SQLite file, application database, route, API, service graph, scheduler, background process, or production principal registry. A caller obtains a CP02 `AuditEntry` only through CP02's existing five-dimension scope-filtered read, maps it with `make_transition_from_cp02_audit(...)`, and separately supplies the trusted synthetic scope and caller claims when calling `handoff_transition(...)`.

The transition record carries an immutable transition/audit ID, producer event ID, incident/episode IDs, action, explicit UTC simulation time, status, severity label, and five-dimensional fixture scope. It contains no title, message body, recipient text, or other private notification content. The scope on the transition is a source assertion; it must equal the separately supplied `TrustedScopeContext`, and caller claims must independently match all five dimensions. Neither a payload field nor a matching claim creates recipient authority.

The CP02 lifecycle transaction and CP03 outbox transaction are separate SQLite transactions. A transition can commit in CP02 before its handoff is written to CP03; there is no cross-database atomicity claim. Reconciliation is an explicit replay of the scoped transition into the outbox. Exact replays are suppressed and checked against the durable manifest; a conflicting reuse of a scoped transition ID is refused and audited. A caller must replay source transitions after restart if it needs to reconcile a gap; no live CP02 poller or scheduler is implemented.

## 2. Recipient scope, authority, preferences, and mute

- Every write and consumer read receives both a separately issued synthetic `TrustedScopeContext` and the caller's scope claims. The candidate compares tenant, farm, plot, crop, and device independently and restricts identifiers to visibly synthetic fixture namespaces.
- Recipient registration accepts only a `recipient-fixture-*` identifier, an opaque `synthetic-destination:*` reference, and explicit synthetic channel labels. It refuses email addresses, phone numbers, URLs, or live provider destinations by construction; no destination text is sent anywhere.
- Registration and each grant/revocation operation require a separately supplied `SyntheticOutboxAuthorization` bound to the same five-dimensional fixture scope and an allowlisted synthetic action. Recipient registration does not silently grant `receive_notification`; an explicit scoped grant is required. Revocation of the last receive grant or recipient fences open leases and suppresses pending/retry work.
- Preferences are versioned candidate state (`enabled` plus selected registered channels). A disabled preference or channel is recorded as `SUPPRESSED`; it does not erase the source transition. Updating preferences does not resurrect a notification already suppressed.
- Synthetic mute is a separate outbox state with an explicit end time and finite fixture reason codes. It is not CP02 ACK/read/mute interaction history and does not change incident lifecycle. A notification muted at handoff is recorded as suppressed; clearing a mute does not replay that old notification.
- Authorization, preference, mute, handoff, worker, and outcome operations append redacted scope-filtered audit rows. Audit details do not include destination values or notification message content.

These objects are test fixtures, not a production identity store, principal, user preference contract, tenant authority, or approved recipient policy.

## 3. Schema compatibility and durability

`NotificationOutbox(path, initialized_at=...)` requires an explicit file path; `:memory:` is refused. A previously empty disposable file is initialized as schema version `1`, application identity `P7C3`, policy `p7-cp03-synthetic-outbox-policy/1`, and retry policy `p7-cp03-synthetic-retry/1`. Creation uses a single `BEGIN IMMEDIATE` transaction, foreign keys, WAL, and `synchronous=FULL`.

Every reopen and operation checks the application ID, `PRAGMA user_version`, policy markers, SQLite integrity, foreign keys, the exact expected tables/indexes/triggers and normalized DDL. Unknown objects, schema drift, unsupported version, or damaged hashes fail closed without a repair or upgrade. This is a create-new-only candidate; it contains no migration for CP02, historical databases, existing owner data, or shared application storage. The CP02 global `interaction_id` compatibility limitation remains unchanged and is not addressed here.

A transition handoff and its immutable recipient manifest, notification rows, handoff-attempt row, and audit row are committed or rolled back together in the outbox database. Named test-only fault points exercise rollback. CP03 stores event identity and a canonical payload hash separately from recipient eligibility, notifications, worker attempts, and synthetic receipts. Immutable source/manifest/audit/receipt identity fields have SQLite guards. No database file, WAL, SHM, or runtime artifact belongs in the repository.

## 4. Deterministic handoff, deduplication, and reconciliation

The handoff uses RFC 8785/JCS via the exact approved `rfc8785==0.1.4` dependency. Its durable key is `(canonical five-dimension scope, transition_id)`; its content digest binds the source event, incident, episode, action, source time, status, severity, scope, and explicit synthetic classification. On first admission, the candidate snapshots currently active recipients with `receive_notification`, their registered channels, destination-reference digests, preferences, and mute status. It inserts one deterministic notification per recipient/channel. Muted or preference-disabled items are durable `SUPPRESSED` records, not silently dropped.

An identical handoff replay creates no additional transition or notification. `reconcile_transition(...)` verifies the original payload hash and the complete notification identity set against the immutable manifest, then records `RECONCILED`. If rows are missing or changed, reconciliation fails closed. A stable transition ID with different immutable content records a conflict and raises `TransitionConflict`. A recipient registered or authorized after the original handoff is not retroactively added by replay; a new accepted source transition is needed for a new recipient snapshot.

The database transaction makes one outbox handoff atomic only within this outbox file. It does not make the CP02 event and CP03 handoff atomic across files and does not establish a delivery guarantee.

## 5. Worker claims, leases, fencing, and retry policy

`claim_due(worker_id, ..., now=...)` is a bounded synchronous candidate method, not a deployed worker or scheduler. It uses `BEGIN IMMEDIATE`, a fixed maximum batch of 50, an explicit caller clock, and an explicit lease duration capped at 300 seconds. A claim creates an immutable attempt identity, increments a monotonic lease generation, binds the synthetic worker ID, scope digest, notification, destination, channel, and exact lease deadline, and returns a deterministic fencing token. A stale, expired, revoked, or superseded claim cannot record an outcome.

Lease expiry is an uncertain attempt. It is recorded as `unknown`; an eligible item can be claimed again with a higher generation while below the bounded attempt limit. This deliberately does not imply exactly-once processing or provider delivery. An interrupted worker might have acted before its receipt was persisted, so a later attempt can be a duplicate in any future real system; no real provider is present here.

The fixed versioned retry policy is `p7-cp03-synthetic-retry/1`: at most four total claims, with deterministic retry delays of 5, 10, and 20 seconds after the first three retryable synthetic failures and no jitter. Permanent failure and exhausted retry count become terminal `FAILED`. A provider result of `unknown` becomes terminal `UNKNOWN` rather than an automatic retry. These are candidate mechanics, not accepted operational retry, escalation, SLA, or delivery policy.

## 6. Synthetic provider outcomes and receipts

There is no provider adapter, SDK, socket, network call, credential, external endpoint, or live FCM/email/SMS/push path. A test caller may submit one of four simulated outcomes for the exact current claim: `accepted`, `retryable_failure`, `permanent_failure`, or `unknown`.

Each outcome produces an immutable `synthetic-provider/1` receipt binding the exact attempt ID, notification ID, opaque synthetic destination reference, five-dimension scope digest, outcome, and explicit reported-at time. Receipt content is canonicalized and hashed. Replaying the exact same result/time returns the same receipt; a conflicting result for that attempt is refused. `accepted` maps only to `PROVIDER_ACCEPTED`; every receipt has `delivery_confirmed=false`. The model has no `DELIVERED` state and no claim of provider acceptance as end-user delivery.

## 7. Consumer reads, audit, and control evidence

Notification, receipt, handoff-attempt, count, and audit read methods all require separate trusted fixture scope plus caller claims and filter by the canonical full scope. Unknown or foreign scoped objects produce no cross-scope row. Consumer notification views omit destinations; synthetic receipt views expose only the opaque synthetic reference required to verify the receipt binding.

C01–C32 cover schema/version refusal, five-dimension scope checks, recipient registration/grants/revocation, preferences/mute separation, transition handoff/dedup/conflict/reconciliation, transaction rollback, subprocess restart, competing-process handoffs and worker claims, lease fencing, deterministic retry/terminal states, provider receipt binding/uncertainty, scope-filtered reads/audit, append-only constraints, and immutable schema identities. Six separate causal mutation campaigns target scope comparison, recipient authorization, handoff deduplication, worker fencing token, retry backoff, and receipt scope binding. Exact run commands, JUnit, runtime identity, stdout/stderr, mutation outputs, source hashes, and aggregate results are in `evidence/CP03/execution/` and `evidence/CP03/mutations/`.

## 8. Explicit exclusions and next gate

CP03 does not approve or implement a production principal/recipient registry, production authority, G04 trigger/severity/recovery/notification policy, P2 route or API, shared database, migration, outbox service, worker/scheduler, actual queue consumer, external provider, live delivery, physical effect, Central integration, or operational use. No cross-database atomicity or exactly-once delivery is claimed. No per-node indicator, color, buzzer, timer, or CP04 behavior is started. P7-T01–T13 remain only partially covered by named synthetic tests; see `CP03_P7_T01_T13_CROSSWALK.md`. CP03 requires separate Independent Central review after bounded qualification; the official P7 ref remains at accepted CP02 until that independent gate changes it.

## Directive 09 finite-correction addendum — qualification snapshot before Directive 10

The following is the current bounded candidate behavior. The D08 text above is preserved as a historical design snapshot where it describes schema version 1, no `DELIVERED` state, six mutation campaigns, or a 104-node combined suite.

- Fresh databases use exact schema version 2 and policy `p7-cp03-synthetic-outbox-policy/2`; reopening the prior version-1 candidate is not a migration path. The candidate remains create-new-only and isolated.
- CP02 handoff is derived from the exact scoped source-store audit plus its event/projection evidence. A caller-supplied audit-shaped value or forged audit capability is not sufficient.
- A synthetic provider receipt still means only `PROVIDER_ACCEPTED` and retains `delivery_confirmed=false`. The separate versioned `p7-cp03-synthetic-delivery-confirmation/1` evidence envelope binds its deterministic identity to notification, attempt, opaque destination, channel, five-dimension scope digest, prior provider receipt/hash/state, and observation time. The local `DELIVERED` state is available only after eligible matching synthetic confirmation evidence is durably inserted and validated; database guards prevent entering or leaving that state without preserving its confirmation. This does not represent a real device receipt, message open, external provider confirmation, or live delivery.
- A provider result time must be at or after both claim and dispatch authorization and strictly before lease expiry. Pre-dispatch revocation cancels the attempt, preserves its history, suppresses the item, and increments the lease-generation fence; after dispatch authorization, suppression closes the attempt as uncertain instead of asserting cancellation.
- Recipient-facing fixture reads require an active separate principal/recipient grant with `read_notifications`, exact recipient binding, and all five scope dimensions. Internal scoped inspection remains distinct from recipient reads.

Fresh bounded qualification used `PYTHONDONTWRITEBYTECODE=1` and `/tmp/p7-cp03-bounded/venv/bin/python` (CPython 3.11.2, SQLite 3.40.1, OpenSSL 3.0.20, `rfc8785==0.1.4`, approved wheel SHA-256 `520d690b448ecf0703691c76e1a34a24ddcd4fc5bc41d589cb7c58ec651bcd48`). CP03 C01–C32 passed **32/32**, preserved CP01/CP02 passed **72/72**, CP03-R1 passed **10/10**, eleven causal mutations passed **11/11**, and dynamically discovered complete testing passed **114/114**; each suite had zero failures, errors, and skips and exit 0. Eight frozen source/test identities matched before and after mutation restore and final complete discovery. Exact commands, JUnit, stdout/stderr, runtime, source hashes, and mutation phases are recorded in `R1/execution/qualification.json`, `R1/execution/source_freeze.json`, and `R1/mutations/mutation-report.json`.

At the D09 qualification snapshot this was bounded synthetic candidate evidence only; no CP03 handoff manifest, commit, push, or post-CP03 readback had yet occurred. Directive 10's scoped publication is recorded below. Independent Central CP03 review remains pending; no official-ref advancement, P7-T full-control acceptance, production integration, provider call, live notification, or physical behavior is claimed. CP04/CP05 remain unstarted.

## Directive 10 handoff disposition — unchanged candidate contract

Directive 10 did not change the CP03 outbox implementation, runtime interfaces, schema, or qualification source subject. All eight frozen identities still match the D09 qualification and source-freeze records. The existing 10/10 CP03-R1 controls, 11/11 causal campaigns, and 114/114 complete-discovery result were reused and their JUnit/mutation semantics were parsed; no qualification tests were rerun. The CP03-R1 identity envelope is at `CP03_R1_HANDOFF_MANIFEST.json`; its namespace inventory is limited to the authorized docs/scripts/tests trees and applies lane-local cache, database/sidecar, runtime, sensitive-material, recovery-patch, and recursive-envelope exclusions. The non-force publication was limited to the execution branch. Official P7 remains at accepted CP02 while CP03 waits for separate Independent Central review; no production, live delivery, exactly-once, CP04/CP05, or physical qualification claim follows.
