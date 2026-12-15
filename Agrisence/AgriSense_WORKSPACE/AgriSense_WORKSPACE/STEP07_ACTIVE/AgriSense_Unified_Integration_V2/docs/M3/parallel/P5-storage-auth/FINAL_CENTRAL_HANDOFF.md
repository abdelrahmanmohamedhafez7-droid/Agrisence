# P5 final central handoff — PARTIAL, not an acceptance

## A. Executive disposition

The isolated P5 freshness correction is verified on disposable fixtures. The
CP05 handoff remains PARTIAL: an applicable F04/A5/A6 suite has two failed
historical source-pin predicates and three broker-dependent skipped controls.
No lane, project, G01 integrated, General Central or production acceptance is
claimed. `CP05_FINAL_REGRESSION_REPORT.md` is the detailed current receipt.

## B. Repository and source identities

Repository `abdelrahmanmohamedhafez7-droid/Agrisence`; execution
`arena/f5cabea4-agrisence`; official `parallel/p5-g01-storage-auth`; initial
base `3649cc69e16ecd49d80ca08a0bf806738a1f888f`; R1 entry execution
`fc7817858491df730e820bb7fcf02b4acd9ca614`, tree
`53f98a8da99f190177ac2779fa458c31f9ed4e0d`, parent
`90cfddbd6d862af9dab0260db54ab2d5f6063f1e`; official entry
`72f23bf90bee5f4e4ff78526ad5ff6a1535b457b`. Frozen executable
`35667a14965daa19f6edab97628c30f23ca0929c`, tree
`df935acc37e06e5e318af6f7803959d6647a711c`, parent
`385631256ffc6619db97cdff6c5d3d217c6c8eef`; script subtree
`4526493a6c466c555fe87d360abbba98b4b8697b`, test subtree
`965422b4b4c734a70c4e67ed27bb98a06d48fece`.
CP01 tested `1f196c7a6ac7d980f8934e506a9821d0319b3702`; CP02 corrected
`4563769a9d4a3bff8df1ced1526a9cad3483464d`; CP03 corrected
`7ea1a98c578033982e84122e323b7dd9593faf51`; CP04 original
`dbf36d1088f523880bc8dc18f4cc4d68ff622d9f`. CP04 original review pins and
reproduction are in `CP04_TARGETED_CORRECTION_REPORT.md`. Publication identity
must be read from the external receipt, not invented inside this file.

## C. Deliverables

CP01–CP04 reports, correction reports, executable candidates, controls,
source and evidence remain under this P5 directory. CP05 current regression,
adoption order, manifest and authority/recovery records are present. These are
proposals and evidence, not shared source implementation.

## D. Original P5-T01..T12 seven-dimension evidence matrix

The seven dimensions are: existing source; existing tests; new P5 tests;
bounded fixture verification; production/integrated verification; remaining
gaps; external authoritative decisions. CP01 evidence inside each dimension is
historical; CP05 additions identify the current subject. Original titles are
from `authority/P5_CONTROL_BASELINE_V1.json`; no Directive 01 wording is invented.

### P5-T01 — Authenticated permitted user

1. NO human user/credential/membership model exists in the backend. api/app.py has no user authentication dependency (only the deployment shared-secret _trusted_adapter L727). iot/f02_sessions.py SyntheticPrincipal is a device/synthetic harness principal only. iot/f04_principal.py derives candidates from transport context and refuses outside sim/broker. services/persistence.py scopes by farm/plot partitions only and is not authentication.
2. Existing F02/F03 suites cover synthetic device principals and resolved-scope admission only; no existing test authenticates a human user.
3. NONE qualifying. CP01 explicitly lists P5_T01_AUTHENTICATED_PERMITTED_USER under not_claimed (run_cp01.py); CP01 F02 positive control is SYNTHETIC DEVICE authority (SyntheticPrincipal), not an authenticated permitted human user. CP05 final subject: CP02 candidate fixture t01 and test_cp04_freshness.py positive control; synthetic principal only. See evidence/CP05/01_collection.txt and 02_lane_test.txt.
4. CP01 bounded synthetic device authority (positive + 9 denials) is recorded under auxiliary P5-A06; it is NOT T01 verification. CP05 final subject: verified only within disposable synthetic P5 fixtures; no production authentication or integration claim.
5. NONE.
6. No human principal resolution seam, no membership/role model, no API enforcement.; A6-G01-USERS, A6-G02-MEMBERSHIP, A6-G03-ROLES, A6-G08-AUTHN-AUTHZ.; CP05: A5/F04 governing pinned-source mismatches and broker-dependent skipped A6 probes remain external integration obligations.
7. A6-D03 (human authentication & session strategy) — owner-pending; A6-D04 (human vs device credential model) — owner-pending; A6-D06 (transport principal propagation) — owner/Central + F04; A6-D07 (tenant membership & role policy) — owner-pending


### P5-T02 — Unauthenticated and default deny

1. Partial default-deny seams: iot/f02_sessions.py Sessions._authority refuses a non-SyntheticPrincipal / unknown / inactive principal (ProvisioningError 'synthetic authority unavailable'); iot/f03_authority.py admit refuses missing LedgerScope, wrong authorization type, credential-shaped and unresolved-authority caller fields. There is no general unauthenticated default-deny for any HTTP/protected resource.
2. Existing F02/F03 suites exercise refusal of unknown principals and wrong authorization types at those seams.
3. CP01 F02 denials: unknown_principal, wrong_environment, non_principal_context, missing/wrong administrator authorization; CP01 F03 denials: missing_authorization, wrong_authorization_type, credential_shaped_token, credential_shaped_password, unresolved_raw_tenant, unresolved_claim_field, malformed_scope_dict — all refused with unchanged state. CP05 final subject: CP02 t02 default-deny cases; missing binding and source denial in test_cp04_freshness.py. See evidence/CP05/01_collection.txt and 02_lane_test.txt.
4. Bounded denial controls executed on disposable /tmp fixtures (evidence/CP01/08_cp01_results.json); partial only. CP05 final subject: verified only within disposable synthetic P5 fixtures; no production authentication or integration claim.
5. NONE.
6. No unauthenticated/default-deny enforcement over a protected resource surface; no human request context.; Existing denials are primitive-level seam refusals, not resource authorization decisions.; CP05: A5/F04 governing pinned-source mismatches and broker-dependent skipped A6 probes remain external integration obligations.
7. A6-D03, A6-D06 (authentication and principal propagation)


### P5-T03 — Cross-tenant object and list isolation

1. F02 schema scopes every row by (mode, environment, tenant_id, farm_key, plot_key) with composite FKs; F03 scope fixed at LedgerScope with cross_scope_resource refusal; f02c_read ReadScope is narrow-only. There is NO tenant-scoped list/object authorization for callers and NO HTTP row-level tenant enforcement. Legacy GreenhouseStore has free-text farm/plot with no FK and no auth boundary.
2. Existing F02/F03 scope tests cover write-side scope keys at the primitive level; no cross-tenant caller object/list isolation test exists.
3. CP01 F03 cross_scope_resource denial (state unchanged) and F02 wrong_environment denial — write-side bounded scope refusal only. No list isolation, no read/update/delete/download negatives. CP05 final subject: CP02 t03 and CP04 history cross-tenant tests in 01_collection.txt. See evidence/CP05/01_collection.txt and 02_lane_test.txt.
4. Partial: CP01 F03 cross-scope denial on disposable fixture. CP05 final subject: verified only within disposable synthetic P5 fixtures; no production authentication or integration claim.
5. NONE. No tenant row-level security on any API route.
6. No cross-tenant object or list isolation for a caller.; No scoped list/export/read authorization; no existence-disclosure policy.; Legacy store has no tenant boundary.; CP05: A5/F04 governing pinned-source mismatches and broker-dependent skipped A6 probes remain external integration obligations.
7. A6-D06, A6-D07; A6-G05-PLOT-SCOPE, A6-G17-API-SCOPE


### P5-T04 — Nested farm/plot/crop/device mismatch

1. F02 plot scope is (tenant, farm, plot); F03 CommandSubmission refuses a resource outside the fixed LedgerScope; F02 session claimed_node is compared with authoritative node. NO crop-session entity exists anywhere in the backend (grep crop_session: zero matches in iot/, services/, api/). Device nesting is tenant->node and plot-level resource bindings.
2. Existing F02/F03 suites test plot-scope and resource-key mismatches at the primitive level.
3. CP01 F02 claimed_node_mismatch denial; CP01 F03 cross_scope_resource denial (plot mismatch). No crop-session or nested-device ancestry control. CP05 final subject: CP02 t04 ancestry mismatch cases and CP02 correction tests. See evidence/CP05/01_collection.txt and 02_lane_test.txt.
4. Partial bounded denials only (claimed node mismatch + cross-scope plot). CP05 final subject: verified only within disposable synthetic P5 fixtures; no production authentication or integration claim.
5. NONE.
6. No crop-session entity in source; no nested ancestry resolution from stored relationships.; No nested farm/plot/crop/device mismatch refusal for callers.; CP05: A5/F04 governing pinned-source mismatches and broker-dependent skipped A6 probes remain external integration obligations.
7. A6-G06-CROP-SESSION (no source entity), A6-D07


### P5-T05 — Revocation during operation and after restart

1. Device/synthetic only: iot/f02_registry.py credential transition revoked atomically invalidates the active session (authority_session_invalidated audit row); validate_replay refuses inconsistent active sessions. No membership/role/device-grant revocation exists for human callers; no in-flight operation-time revocation control.
2. Existing F02 registry/session suites cover credential revocation cascading to session state.
3. CP01 bounded device-credential revocation observation (run_revocation_bounded): session state revoked, 1 invalidation audit row, authorize/reconnect refused before and after lease close/reopen. Explicitly NOT full P5-T05. CP05 final subject: test_cp04_correction_post_activation.py; test_cp04_freshness.py concurrency, restart and revocation controls. See evidence/CP05/01_collection.txt and 02_lane_test.txt.
4. Bounded: device credential revocation + restart persistence on disposable fixture. NOT a P5-T05 claim (cp01_f02_authority.py L247-260). CP05 final subject: verified only within disposable synthetic P5 fixtures; no production authentication or integration claim.
5. NONE.
6. No revocation during an in-flight operation; no deterministic concurrent ordering control.; No membership or role-downgrade revocation.; CP01 bounded credential revocation is NOT P5-T05.; CP05: A5/F04 governing pinned-source mismatches and broker-dependent skipped A6 probes remain external integration obligations.
7. A6-D05 (enrollment & revocation), A6-D07 (membership/role policy)


### P5-T06 — Role escalation and forged actor refusal

1. No human role model exists. Device capability grants exist (iot_node_grant, iot_resource_grant, iot_channel_grant). A forged-actor guard exists at the F02 boot gate: SyntheticAdministrator(actor_ref) must equal 'simulation-harness-admin'.
2. Existing F02 suites exercise the administrator authorization check and capability grant constraints.
3. CP01 F02 forged_administrator_actor denial (state unchanged) and wrong_authorization_type denial. No role escalation control (no roles exist). CP05 final subject: CP02 forged role/actor controls; test_cp04_freshness.py role downgrade. See evidence/CP05/01_collection.txt and 02_lane_test.txt.
4. Bounded forged synthetic-administrator refusal only. CP05 final subject: verified only within disposable synthetic P5 fixtures; no production authentication or integration claim.
5. NONE.
6. No role/permission model to escalate.; No caller-supplied role/permission-field escalation refusal.; CP05: A5/F04 governing pinned-source mismatches and broker-dependent skipped A6 probes remain external integration obligations.
7. A6-D07 (role policy, owner-pending); A6-G03-ROLES


### P5-T07 — Device principal versus human principal confusion

1. Device/synthetic domain only: SyntheticPrincipal is a harness device principal; F02 refuses any non-SyntheticPrincipal type; F03 FixtureAuthorization is explicitly not device authority; F04 refuses principal derivation outside sim/broker. No human principal domain exists, so cross-domain confusion cannot yet be exercised.
2. Existing F02/F03 suites cover synthetic device principal refusal of wrong types.
3. CP01 F02 non_principal_context denial (passing a raw string principal_ref is refused); CP01 F03 wrong_authorization_type denial. One-sided (device domain only). CP05 final subject: CP01 F02/F03 and CP02 device-vs-human cases; F02/F03 restores structural only. See evidence/CP05/01_collection.txt and 02_lane_test.txt.
4. Partial bounded: wrong-type principal context refusal on device seam. CP05 final subject: verified only within disposable synthetic P5 fixtures; no production authentication or integration claim.
5. NONE.
6. No human principal domain to contrast with the device domain.; No control that a human cannot acquire device authority by claiming a device id.; CP05: A5/F04 governing pinned-source mismatches and broker-dependent skipped A6 probes remain external integration obligations.
7. A6-D04 (human vs device credential model, owner-pending); A6-D06


### P5-T08 — Constraint and transaction rollback

1. Existing F02/F03 primitives enforce schema constraints, immutable/no-delete triggers, BEGIN IMMEDIATE transaction ownership and rollback on failure (iot/f02_database.py, iot/f02_registry.py, iot/f02_schema.py triggers, iot/f03_ledger.py transaction).
2. Existing F02/F03 governing suites exercise constraint and rollback behaviour at the primitive level (re-run in CP01 as sanity, 154 tests, not P5 evidence).
3. CP03: test_cp03_constraints.py (15, incl. competing identity insertions, concurrent conflicting updates, constraint-failure rollback); cp03_constraints (58 refusal/acceptance checks); cp03_controls (10 controls). CP05 final subject: test_cp03_constraints.py and test_cp03_correction.py rollback/conservation controls. See evidence/CP05/01_collection.txt and 02_lane_test.txt.
4. EXECUTED at bounded fixture level (CP03): database-enforced constraint refusals + transaction rollback on disposable subjects; first migrating controlled crash/competing-writer/competing-migrator. NOT production. Directive 04 C03-R1/R2 correction: conservation is a mandatory pre-commit gate (typed ConservationError + full rollback; no bypass; exact timestamp; no competing writer); destination constraint validation is exact structural validation against producer-derived references (index uniqueness/columns/expressions/predicates, composite FK actions, NOT NULL/CHECK/PK, marker table+triggers, views), never object-name-only. Correction regression 30 passed; correction causal 8/8 detected+restored. Still BOUNDED_CANDIDATE_PARTIAL (not production). Evidence evidence/CP03-correction/. CP05 final subject: verified only within disposable synthetic P5 fixtures; no production authentication or integration claim.
5. NONE.
6. No production constraint/rollback integration (bounded synthetic only).; Cross-database coordination remains an owner decision (A6-G14).; CP05: A5/F04 governing pinned-source mismatches and broker-dependent skipped A6 probes remain external integration obligations.
7. A6-G14-TRANSACTIONS (future decision on cross-domain coordination)


### P5-T09 — Representative nonempty migration

1. Migration primitives exist in services/persistence.py (additive/versioned migrations) and iot/f02_database.py (provisioning/quarantine); A6-CP01 isolated feasibility studied nonempty legacy migration (A6 evidence, not backend implementation and not P5).
2. Existing persistence/F02 schema tests cover version handling; A6 feasibility tests are A6-owned isolated probes (not P5, not production).
3. CP03: test_cp03_migration.py (27); cp03_cases 4 family cases; cp03_conservation verify_migration. CP05 final subject: test_cp03_migration.py four nonempty subject families and CP03 runner. See evidence/CP05/01_collection.txt and 02_lane_test.txt.
4. EXECUTED (CP03): 4 representative nonempty migrations with before/after schema/version identity, row counts, canonical logical digests, FK/integrity checks, idempotence; not counts alone. NOT production. Directive 04 C03-R1/R2/R3 correction: 4 representative nonempty migrations continue to pass with the mandatory pre-commit conservation gate and exact structural destination validation; reopen re-validates complete destination schema, immutable history/audit triggers, integrity and foreign keys in one coherent snapshot. Still BOUNDED_CANDIDATE_PARTIAL (not production migration). Evidence evidence/CP03-correction/. CP05 final subject: verified only within disposable synthetic P5 fixtures; no production authentication or integration claim.
5. NONE.
6. No production migration sequence or approved rollback/maintenance policy (A6-D10, A6-G12).; Two/three version authorities still coexist; consolidation is an owner decision.; CP05: A5/F04 governing pinned-source mismatches and broker-dependent skipped A6 probes remain external integration obligations.
7. A6-D10 (migration maintenance & rollback policy); A6-G12-MIGRATION-VERSION


### P5-T10 — WAL-consistent backup/restore and corrupt input rejection

1. iot/f02_database.py provides online backup into a validated private destination plus fingerprint/integrity validation; existing tests cover it. No P5 backup/restore or corrupt-input control exists.
2. Existing F02 database/managed-database suites and A6 B5 feasibility cover online backup/restore at the primitive/isolated level.
3. CP03 crash-rollback controls (4, abortive child close) prove crash recovery but not backup/restore; backup/restore and corrupt-input backup rejection remain CP04. CP05 final subject: test_cp04_backup.py corruption, WAL and restore plus correction freshness tests. See evidence/CP05/01_collection.txt and 02_lane_test.txt.
4. NOT_EXECUTED for this control; deferred to CP03 (storage and migrations). CP05 final subject: verified only within disposable synthetic P5 fixtures; no production authentication or integration claim.
5. NONE.
6. WAL-consistent backup/restore and corrupt-input backup rejection controls remain CP04-primary; no approved RPO/RTO.; No approved RPO/RTO or backup policy.; CP05: A5/F04 governing pinned-source mismatches and broker-dependent skipped A6 probes remain external integration obligations.
7. A6-D09 (backup strategy & RPO/RTO); A6-G13-BACKUP-RESTORE


### P5-T11 — Historical audit and pagination scope

1. Immutable audit/history tables exist: F02 iot_registry_audit (+ f02_registry_audit_payload) with no-delete/immutability triggers; F03 immutable ledger/outbox tables; services/persistence.py immutable irrigation/vent events. No scoped history read or pagination scope enforcement exists for callers.
2. Existing F02/F03 suites cover audit/history immutability at the primitive level; no pagination-scope test exists.
3. CP01 F02 positive observes ordered audit actions with actor 'synthetic-principal:<ref>'; revocation writes exactly one 'authority_session_invalidated' row. Device-side audit observation only. CP05 final subject: test_cp04_history.py and freshness matrix covering history/paginate after revocation. See evidence/CP05/01_collection.txt and 02_lane_test.txt.
4. Partial bounded observation of existing audit rows; no history/pagination scope control. CP05 final subject: verified only within disposable synthetic P5 fixtures; no production authentication or integration claim.
5. NONE.
6. No caller-scoped history read or pagination scope enforcement.; No unified human/action audit stream across authorization decisions (immutable authorization audit is delivered in CP02 as a bounded candidate, see status_cp02).; CP05: A5/F04 governing pinned-source mismatches and broker-dependent skipped A6 probes remain external integration obligations.
7. A6-D08 (retention & deletion policy); A6-G15-AUDIT-HISTORY


### P5-T12 — Causal authorization and constraint mutations

1. One enforcement anchor is causally testable in existing source: the claimed-node comparison in iot/f02_sessions.py Sessions._authority.
2. Existing suites test the behaviour, not causal mutation of the enforcement.
3. CP03: test_cp03_causal.py (2) + cp03_causal 9 mutants M1..M9; CP02 authorization mutants M1..M7 preserved. CP05 final subject: CP01–04 causal tests and correction/freshness causal campaign receipts 09 and 10. See evidence/CP05/01_collection.txt and 02_lane_test.txt.
4. EXECUTED (CP03): 9 constraint/migration causal mutants detected behaviorally + restored; never committed. NOT production. Directive 04 correction: 8-mutant correction causal campaign DC1..DC8 (conservation gate, bypass refusal, rollback, structural comparison, missing-object detection, candidate-view definition, marker metadata, embedded greenhouse validation) detected behaviourally + restored on disposable copies; never committed. Original 9-mutant campaign preserved. Still BOUNDED_CANDIDATE_PARTIAL. Evidence evidence/CP03-correction/05_causal_campaigns.json. CP05 final subject: verified only within disposable synthetic P5 fixtures; no production authentication or integration claim.
5. NONE.
6. Causal constraint coverage bounded to the explicitly exercised cases; not a full production constraint proof.; CP05: A5/F04 governing pinned-source mismatches and broker-dependent skipped A6 probes remain external integration obligations.
7. No separately recorded decision; production/integration review remains required.

## E. A6 and decisions

A6_INT_01 remains OPEN_BLOCKING_APPLICABLE_REUSE; B23_SPECIFIC_NEGATIVE_CAUSE
NOT_ESTABLISHED. A6-G01..G17, D01..D10 and the seven actual-population
predicates are retained in the applicability matrix. F04 governing source pins
and skipped broker probes are open; no global A5/A6 closure. Identity, roles,
credentials, retention, backup/recovery, transport and deployment are owner and
Central decisions.

## F. Architecture and reusable inventory

P5 scripts are under `scripts/parallel/p5_storage_auth/`: `cp02_principal`
and `cp02_authorization.op_*` model fixture authorization; `cp03_migration`
and `cp03_conservation` model schema validation/transaction conservation;
`cp04_backup`, `cp04_restore`, `cp04_history`, `cp04_restore_gate` model
isolated backup, restore and history. They are lane-local draft candidates,
not production authentication, storage or a shared API.

## G. Actual commands and evidence

On frozen executable: full lane collection 326 and execution 326 passed;
CP01–CP04 runners all exit 0; separately 266 focused existing tests passed,
one warning. Source identities, exact node IDs, JUnit, runner JSON and command
context are under `evidence/CP05/`. CP04 correction causal 2/2 and freshness
causal 2/2 detected/restored; CP04 prior causal 7/7. Counts overlap and are
not summed. Earlier 308-pass run predates the security regression.

## H. Negative, causal, restart and conservation controls

Pending and stale restores deny nine supported operation types; role,
principal, grant and membership changes are covered; denial audits match and
protected domain data does not change. Restart lacks trusted process binding
and denies. Separate-connection tests establish revocation-first denial and
operation-first writer exclusion. Causal mutations execute only in disposable
extractions, classify unrelated errors and rebuild pristine identity. Backup,
migration and history controls remain in the lane suite.

## I. Failures, retries and unrun controls

Blocked `fc781785` original test reproduced; R1 focused setup initially used an
inadmissible temporary-root layout (raw output not retained; failure cause and
retry recorded), then passed. Prior stale-classification mutant was masked by
independent freshness, so its classification assertion was added without
removing its actual operation assertion; retry passed. Known vent regression
still fails at the unchanged pump-table assertion. F04 A5 pin checks fail for
`iot/f03_wire.py` and `iot/f03_connected.py`; both current blobs and pin test
blob equal the initial base. Three A6 broker probes skipped: no mosquitto source
to build forwarding plugin, and no native rebuild authorized. Raw receipts
are in CP05 evidence; no hidden exclusion counts as a pass.

## J. Runtime qualification

Debian 12 x86_64 / CPython 3.11.2 / SQLite 3.40.1 / pytest 9.2.0; dependencies
recreated from recorded exact CP04 pins in `/tmp/p5venv`. No P1 runtime rebuild,
production qualification, or native broker qualification is claimed.

## K. Migration, backup, restore, rollback

Four actual source families are represented in bounded migration controls;
exact destination validation and pre-commit conservation gate remain. Backup
pins a WAL-consistent snapshot and verifies manifest/digests. Restore is into
an isolated private target; failures clean partial targets. No production
migration, retention, RPO/RTO or rollback policy is approved.

## L. Restored authority correction

The original pending restore and self-declared divergent reconciliation allowed
protected access; the original evidence is retained. R1 additionally reproduces
and fixes stale activation after a later current-source revocation. A trusted
fixture-lifecycle, in-process file identity binding and SQLite source IMMEDIATE
writer reservation are required at every protected operation; source schema
and all relevant authority/resource tables are compared while the guard is held
through target access/commit. Missing binding, unavailable source or divergence
deny. Reopen in another process does not restore the binding. The marker is
not a grant and is not cryptographic or resistant to unrestricted trusted
administrators. F02/F03 restores are structural only pending F04/F05 approved
shared authority integration.

## M. P2/P4 and P6/P7/G02

P2 DTOs and roles remain proposals, not implemented endpoints; reconcile role,
scope, human session, error envelope and asynchronous report discrepancies in
`P2_DISCREPANCY_REGISTER.md`. P4 device identity is not a human principal and
requires its own trusted transport boundary. P6/P7/G02 may review draft IR-06
through IR-09, but must not assume deployment or acceptance.

## N. Adoption and shared paths

Follow `CP05_CENTRAL_ADOPTION_ORDER.md`: resolve A5/A6 ownership and broker
prerequisites, approve principal/policy contracts, plan migration/backup and
rollback, then design authority reconciliation and integration. Candidate
shared paths include `api/app.py`, `services/persistence.py`,
`iot/f02_sessions.py`, `iot/f03_connected.py`; exact patch cannot safely be
derived before owner/F05 decisions and none has been applied.

## O. Security and external dependencies

No production principal provider, production identity store, distributed
freshness, tamper-proof binding, shared restore gate or access-control API is
implemented. A conservative comparison can deny future operations after a
restored-only record update. Integration must supply authority ownership,
fencing, lifecycle, locking, audit and recovery semantics and qualify runtime.

## P. Bounded acceptance request

Correction tests are submitted for independent review, not blanket acceptance.
CP05 PARTIAL is the current disposition pending evaluation of governing A5
pin mismatches and skipped A6 broker tests. Human authentication is not proved.

## Q. Remaining obligations

Central must evaluate F03/F04 pin drift, run applicable broker controls with
authorized prerequisites, resolve the known vent failure, adopt or reject the
candidate, and handle F04/F05/G01 integration and production decisions.

## R. Explicit attestations

MERGE_PERFORMED=FALSE; PRODUCTION_APPROVED=FALSE;
GENERAL_CENTRAL_APPROVAL=FALSE; G01_INTEGRATED_ACCEPTANCE=FALSE. No physical
operation, owner DB access or production deployment was performed.

## S. Manifest and publication

`HANDOFF_MANIFEST.json` is the non-self-hashing inventory. Its final hash and
actual publication identity are recorded externally after publication, avoiding
a self-reference. Official ref is not advanced by this execution-branch-only
session; Central must use its authorized adoption process.
