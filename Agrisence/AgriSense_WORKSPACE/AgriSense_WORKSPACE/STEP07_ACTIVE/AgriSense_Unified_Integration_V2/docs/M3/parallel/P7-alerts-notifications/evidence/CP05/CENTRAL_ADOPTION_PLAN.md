# Central adoption plan — P7 G04 after CP05

**Purpose:** ordered prerequisites and decision gates for any future Central adoption of the bounded P7 candidate. This is a plan only. It grants no implementation, production, deployment, migration, live-delivery, physical-operation, or official-ref authority.

## Current boundary

- CP04 is recorded `ACCEPTED_BOUNDED` at `bf4883e76336ccb3c6ca07b33269916bffc1f87e` for its bounded synthetic candidate scope.
- CP05 is a bounded synthetic final-regression handoff. CP05 acceptance and General Central acceptance remain pending independent review.
- P2/P4 production contracts remain pending adoption. Production principal/recipient authority is not established. The accepted P6 durable receipt contract is a mandatory dependency for any receipt-backed indicator adoption; CP04's v2 receipt fixture is synthetic and is not that contract.
- C23 inference interoperability and C29 deployed worker/client independence remain open. Existing-data migration and canonical runtime are not qualified. No live provider, external exactly-once delivery, GPIO, or physical actuation is qualified.

## Ordered gates

### 0. Independent CP05 disposition

**Owner:** Independent Central.
**Inputs:** `FINAL_CENTRAL_HANDOFF.md`, `CP05_CHECKPOINT_CHAIN_AUDIT.json`, `EXECUTABLE_SUBJECT_FREEZE.json`, complete JUnit, causal audit, 13-control coverage, and authoritative lane manifest.
**Required output:** a separately authored review decision that accepts or rejects CP05 within an explicitly bounded synthetic scope. Confirm that no P7-T row is a full-control pass and that the test-log capture limitation is understood.
**Stop condition:** without that review, CP05 remains a candidate; do not infer General Central or G04 acceptance.

### 1. Freeze owner-approved contract versions

**Owners:** Central contract owners for P2, P4, P5/G01, and P6/G03.
**Required inputs:** exact version and content digest for each authoritative contract, effective scope, compatibility window, authority owner, and explicit approval record. Record wire/schema versions, canonical identifiers, timestamps/time authority, error/uncertainty semantics, idempotency and replay behavior, data retention, and deprecation rules.
**Required output:** an adoption baseline with immutable refs/digests and a field-by-field compatibility matrix against the local CP02/CP03/CP04 interfaces.
**Stop condition:** proposals such as `p2-g04-proposed/1.0.0` remain proposals until their owners adopt them; no guessed or relabelled interface is accepted.

### 2. Establish production identity, scope, and recipient authority (P5/G01)

**Owner:** P5/G01 authority owner with Central security review.
**Required inputs:** authenticated principal/session model, membership and revocation source, least-privilege recipient grants, and canonical binding for tenant, farm, plot, crop, and device. Define non-disclosing foreign-scope behavior and audit requirements.
**Required output:** an accepted authority contract that can be consumed by the Central service layer without trusting caller-supplied scope assertions.
**Stop condition:** CP03 synthetic principals/grants and caller claims are not production authority; no real recipient or destination may be enabled before this gate.

### 3. Adopt P2 lifecycle/API semantics

**Owner:** P2 API owner with Central integration review.
**Required inputs:** accepted endpoint/event and DTO versions, lifecycle/status mapping, ACK/read/mute semantics, recipient preferences, error model, authorization binding, and idempotency/replay policy. Reconcile the proposed CP04 mapping without treating ACK or mute as resolution.
**Required output:** a versioned mapping from source event and CP02 lifecycle records to the authoritative P2 contract, including explicit unsupported/unknown behavior.
**Stop condition:** CP04 validators and `p2-g04-proposed/1.0.0` do not authorize route or API behavior.

### 4. Adopt the authoritative P6/G03 durable upload-receipt contract

**Owner:** P6/G03 owner with Central data-integrity review.
**Required inputs:** the accepted durable receipt contract and exact fields for capture, upload attempt, outcome, node/scope, bytes/resource identity, receipt identity, persistence guarantees, and trusted causal timestamps. Define conflict/replay, retention, and recovery behavior.
**Required output:** a versioned adapter and provenance rule proving that an eligible P6 receipt is durable, independently correlated to the exact attempt/capture and authorized scope, and causally ordered.
**Stop condition:** CP04 `P6ReceiptFixture` v2 and CP03 provider receipts/confirmations are synthetic and cannot substitute. No receipt-backed YELLOW intent is promoted until this contract is accepted and adopted.

### 5. Adopt P4/G04 device-output and fault semantics

**Owner:** P4/G04 firmware owner with safety review.
**Required inputs:** authoritative per-device roster and output contract; color/buzzer semantics; timing and expiry; S1/S2 priority; critical latch/recovery; mute authorization and expiry; device receipt/health model; safe behavior under stale/unknown state. Reconcile the two-second CP04 candidate window against the approved device policy rather than assuming it is calibrated.
**Required output:** a versioned P4 contract and mapping that can be reviewed independently of the synthetic CP04 candidate.
**Stop condition:** CP04 returns logical fixture intent only; it does not control GPIO, a timer, a buzzer, or physical hardware.

### 6. Resolve cross-lane interoperability and system architecture

**Owners:** Central architecture plus P2/P4/P5/P6/P7 owners.
**Required inputs:** accepted contracts from gates 1–5. Resolve C23 inference interoperability and C29 deployed worker/client independence explicitly. Define service ownership, source-of-truth boundaries, transactional outbox/receipt flow, authorization checks, concurrency, retry/uncertainty, observability, and failure isolation.
**Required output:** reviewed deployment/data-flow diagram, interface adapters, threat model, failure matrix, and migration/rollback plan.
**Stop condition:** the CP02/CP03/CP04 SQLite candidates do not establish cross-database atomicity, canonical runtime, deployed worker independence, or production reliability.

### 7. Implement only in Central-owned integration paths

**Owners:** designated Central integration maintainers, under their normal review and change-control process.
**Required inputs:** approved interface pins, architecture, migrations and rollback approvals, and separate implementation authorization.
**Required output:** independently reviewable Central changes that consume adopted P2/P4/P5/P6 contracts and preserve scope, provenance, ordering, idempotency, and uncertainty semantics.
**Stop condition:** this P7 handoff does not authorize edits to shared production paths, owner databases, migrations, dependencies, CI/deployment, or other lanes.

### 8. Qualify the integrated canonical runtime and controlled staging

**Owners:** Central test/reliability owners, with contract owners.
**Required checks:** exact deployed interpreter/runtime and dependencies; API/worker/client independence; process restart and concurrency; outages, time rollback, stale/unknown evidence, duplicate storms and out-of-order inputs; scope and revocation; migration on disposable copies; rollback; failure isolation; C23/C29 closure. Validate delivery states against actual provider/recipient evidence without claiming exactly-once semantics unless independently proven.
**Required output:** a fresh, scoped integration qualification package with frozen sources, raw logs/JUnit, contract pins, mutation/causal evidence, and explicit non-claims.
**Stop condition:** no owner data writes, migration, live provider call, notification route, or production operation without separate approval.

### 9. Independent Central integrated-G04 decision and official-ref gate

**Owner:** Independent Central only.
**Required output:** a separate decision that identifies the exact reviewed commit and manifest, the accepted scope, residual risks, and whether the official P7 ref may advance.
**Stop condition:** the P7 execution branch and CP05 handoff do not self-approve or advance `refs/heads/parallel/p7-g04-alerts-notifications`.

### 10. Separate production and physical authorization

**Owners:** designated production, provider, device, and safety authorities.
**Required inputs:** explicit release authority, operational monitoring and rollback, approved provider/recipient behavior, hardware bench qualification, and physical safety acceptance.
**Required output:** separate production and physical decisions.
**Stop condition:** no live notification, external exactly-once claim, GPIO, physical actuation, or production qualification is authorized by CP05.

## Adoption sequence summary

`Independent CP05 review → approved P2/P4/P5/P6 contract pins → P5 authority → P2 lifecycle/API mapping → P6 durable receipt adoption → P4 output/fault contract → C23/C29 and architecture resolution → Central-owned implementation → canonical-runtime/staging qualification → Independent Central integrated-G04 decision → separate production/physical approvals.`
