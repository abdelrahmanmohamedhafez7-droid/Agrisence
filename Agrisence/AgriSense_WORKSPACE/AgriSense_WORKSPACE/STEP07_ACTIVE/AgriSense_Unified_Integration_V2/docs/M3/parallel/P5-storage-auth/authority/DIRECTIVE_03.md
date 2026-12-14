# Directive 03 — Operating Record (P5 / G01 CP02 correction + CP03)

This file records, in durable repository form, the operative content of
**Directive 03 — Targeted CP02 Correction + CP03 Storage and Migrations**,
received in Arena session `f5cabea4` on 2026-12-14. It is an operating record
authored for this lane and is **not** a verbatim byte-for-byte reproduction of
the directive message; the binding identities and requirements below are exact.

- Repository: `abdelrahmanmohamedhafez7-droid/Agrisence`
- Official ref: `parallel/p5-g01-storage-auth`
- Execution ref: `arena/f5cabea4-agrisence`
- Checkpoint: `P5_CP03_STORAGE_AND_MIGRATIONS` (Part A first: finite CP02 correction)
- Entry head: `a7d496466eb102856a6c176b05efde35463367ef`
- Entry tree: `f991f028a44540b0d33ed7eb75e938883dc54451`
- Entry parent: `64e2ac19fb68d897ae88df79187c0c911bc23100`
- Previous tested head: `97954ad38b77f19abf336ec458cab128b3e49405` (tree `04ae72d0dee1ddc5ee4dc98b57995f4e00c83a56`)
- Previous manifest sha256: `6f2764c9b47d10cfb2bd3df10a7fbe3d1193bdd1ffa943624fface1dc472faa6` (git blob `be3547ed…`)
- Control baseline sha256: `a4bb9ab19bbe65ec841981e7ba8c17b2ccb80d84c623635cfed485b2a5ad92ab`
- ACTIVE_ROOT: `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/`

## Gate values recorded by the directive

| Gate | Value |
|---|---|
| `CP01_BOUNDED_ACCEPTANCE` | `APPROVED` |
| `CP02_PUBLICATION_ACCEPTANCE` | `APPROVED` |
| `CP02_EXECUTABLE_ACCEPTANCE` | `TARGETED_CORRECTION_REQUIRED` |
| `CP03_AUTHORIZATION` | `CONDITIONAL_ON_CP02_CORRECTION` |
| `CP04_AUTHORIZATION` | `FALSE` |
| `MERGE_AUTHORIZATION` | `FALSE` |
| `CENTRAL_INTEGRATION_AUTHORIZATION` | `FALSE` |
| `PRODUCTION_AUTHORIZATION` | `FALSE` |
| `PHYSICAL_OPERATION_AUTHORIZATION` | `FALSE` |
| `NATIVE_RUNTIME_REBUILD_AUTHORIZATION` | `FALSE` |

## §0–§2 — Independent central review, entry, write fence

Independent Central verified both refs at `a7d49646`, six commits since CP01
publication, eleven since the initial base, 76 changed files since CP01, 116
since the base, zero paths outside the authorized fence, 115/115 manifest
entries, unchanged executable source after the tested CP02 subject, restored
P5-T01..T12 titles, 134/134 JUnit passes, 237 focused existing passes, preserved
initial A06 collection error. Independent Central directly executed additional
controls and reproduced **four material behavioural defects** (C02-R1..R4);
these are not documentation issues and must be corrected before CP03.

Write fence (unchanged): `docs/M3/parallel/P5-storage-auth/**`,
`scripts/parallel/p5_storage_auth/**`, `tests/parallel/p5_storage_auth/**` under
ACTIVE_ROOT. All shared production storage/migrations/API/auth/F01–F05/services/
IoT/requirements/CI/global pytest config/other lanes/Central integration remain
read-only. Synthetic data and disposable private databases only.

## §3 — Exact independently observed subject

- `scripts/parallel/p5_storage_auth/cp02_authorization.py` — git blob
  `5c0810b1f336536efbe083a83c4099ad7751f2f7`, sha256
  `40fc9434d3283be651c628cf516f7970fa03bae895ba7741a0ad60f2010cb2b4`
- `scripts/parallel/p5_storage_auth/cp02_fixture_db.py` — git blob
  `c7ea8a7907a7a824e28930bb28351d745855d5c9`, sha256
  `6bb4f120d5f29fcd61a5eed8a42dbe4ebdd232f6cb0dfd7ca363615d406d2cfb`

## Part A — Finite CP02 correction (§4–§9)

### §4 C02-R1 — Pagination audit contradiction

Invalid pagination on a valid principal/scope returned
`Decision.reason_class = DENY_MALFORMED_REQUEST` while the persisted audit row
was `outcome = allowed, reason_class = ALLOW`. The invalid-pagination path
called `evaluate_decision()` (which could append an ALLOW audit) then returned a
different denied result. Required: validate the entire operation before
recording its final outcome; exactly one truthful final decision audit per
completed request; a denied operation never carries an ALLOW final audit;
returned decision and persisted audit correspond; invalid requests expose no
inaccessible resource; preserve non-disclosing public denial and trusted actor
attribution; do not hide/ignore the audit row. Regression controls for malformed
pagination, unsupported pagination keys, invalid types and valid pagination.

### §5 C02-R2 — Invalid update audit contradiction

Invalid update value returned `DENY_MALFORMED_REQUEST` with an `ALLOW` audit
row. Validate malformed mutation inputs before recording a final authorization
outcome. Verify denied operation, correct typed reason, truthful persisted
audit, exactly one final outcome audit, unchanged protected domain state, no
false successful-operation receipt. Test valid/invalid update under permitted
and unpermitted principals.

### §6 C02-R3 — Actual resource ancestry

With the crop session closed, detail was `DENY_RESOURCE_INACTIVE` when the
optional crop-session claim was supplied and `ALLOW` when it was omitted; the
actual record ancestry was unchanged. Derive effective ancestry from the actual
authoritative target; optional claims may narrow/validate but omitting them
must not weaken enforcement; apply the governing lifecycle policy consistently;
resolve actual crop membership/restrictions; do not infer device authority from
optional fields; deny mismatched nested claims; verify scope for returned
records; preserve intentional historical-read permissions (closed-crop history
may be readable under an explicit documented historical policy). Exercise
equivalent claims, omitted claims, explicit mismatches, inactive ancestry,
crop-limited membership, overlapping identifiers. Do not alter the governing
production lifecycle or membership policy without authorization.

### §7 C02-R4 — Read authorization consistency

With two SQLite connections, a membership revocation committed after the
authorization check but before the protected read still yielded
`RETURNED_DECISION_ALLOWED=true` and `PROTECTED_DATA_RETURNED=true`. Define and
enforce the bounded read linearization policy: authorization and protected data
selection share a coherent transaction/snapshot or equivalent atomic mechanism;
a revocation committed before the defined linearization point is respected; a
read that linearizes first is documented and proven; do not claim retroactive
cancellation; do not use an authorization result as a reusable permit; prevent
target replacement/re-parenting between authorization and data selection; avoid
unscoped data queries after scoped authorization; keep list/detail/download/
export/history/pagination inside the seam. Deterministic multi-connection
controls for both orderings, explicit synchronization/barriers, no sleep-only
races.

### §8 Related audit and history integrity review

A. Mutation + success audit atomicity: `_run_mutation` committed the protected
mutation before appending the success audit. Inject a deterministic audit-write
failure and verify the documented atomicity contract (prefer committing the
mutation and its mandatory success audit together).
B. Actual actor attribution: review constant actor labels such as
`human_fixture:authorized`; historical mutation provenance must retain the
actual trusted synthetic actor and appropriate operation correlation; never
substitute caller-supplied actor fields.
C. Historical identity preservation: `c02_record_history`/queries scoped only by
`record_id`. Deletion cannot remove required history; historical resource scope
survives deletion; identifier reuse cannot expose previous unrelated history;
re-parenting cannot transfer historical ownership; pagination cannot widen
historical scope; historical authorization uses current valid membership while
preserving original event provenance. Implement only the finite changes needed
in the isolated candidate; do not implement production retention/deletion
policy. Deep backup/history tests belong to CP04.

### §9 Targeted correction acceptance

For each finding: preserve original subject identity; reproduce the defect on
the original subject; add a discriminating regression test; correct the actual
enforcement seam; run the same test against the corrected subject; record exact
failure/pass evidence; verify relevant positive behavior remains intact. Do not
weaken assertions or change denial expectations merely to obtain passes. Include
causal controls demonstrating the test fails when the actual correction is
removed in a disposable copy. Review and revise only affected threat-model
claims. Update requirement dimensions/evidence for T03, T04, T05, T06, T11, T12
as applicable. Do not mark production authentication verified. Run affected
CP01/CP02 tests and complete current P5 lane regression. Publish a coherent
scoped correction checkpoint. If all mandatory corrections pass, immediately
proceed to CP03 without another planning cycle; if any remains unresolved, do
not claim CP02 acceptance and do not build CP03 on the defective seam.

## Part B — CP03 Storage and migrations (§10–§20)

- §10 Objective: isolated reusable storage constraint and migration candidate
  consistent with existing SQLite storage, F02/F03 schema behavior and A6.
  Governing controls P5-T08 (constraint and transaction rollback), P5-T09
  (representative nonempty migration), P5-T12 (causal authorization and
  constraint mutations). P5-T10 remains primarily CP04 backup/restore scope.
  No production database or shared migration; no unapproved storage engine
  change; SQLite remains the candidate engine.
- §11 Source reconciliation: read `services/persistence.py`,
  `iot/f02_database.py`, `iot/f02_schema.py`, `iot/f02_managed_database.py`,
  `iot/f02_registry_extension.py`, `iot/f02_sessions.py`,
  `iot/f02_b23_validation.py`, `iot/f02c_schema.py`, `iot/f02c_repository.py`,
  `iot/f03_schema.py`, and accepted A6 migration/storage feasibility artifacts
  (`A6_ACCEPTED_EXECUTABLE=400b2919049194a554a9699429a2dee397d61660`,
  `A6_FINAL_HANDOFF=0b811b56c9562f3ae88758ce0630d3b4ad4f0a7c`). Recover exact
  supported schema/version identities, migration rules, ownership boundaries,
  immutable histories and constraints. Record source commits, blobs, functions,
  tables, indexes, foreign keys, triggers, existing test nodes. Do not invent an
  accepted unified production schema or create a competing production authority.
- §12 Representative nonempty migration subjects: isolated representative
  nonempty database subjects using actual supported source schemas and fixture
  builders where feasible; also migrate the corrected CP02 candidate fixture if
  required. Include tenants, farms, plots, crop sessions, users/memberships in
  the candidate fixture, devices/grants, revoked/inactive records, sessions and
  nonsecret credential references, immutable audit, protected histories, domain
  state and operation provenance. No real credential material, no owner
  database copies. An unrelated empty toy schema is insufficient.
- §13 Versioned migration candidate under `scripts/parallel/p5_storage_auth/`:
  explicit supported source/destination schema identities; forward/version
  checks; exact structural schema validation; refusal of unknown/incompatible
  schemas; atomic transaction boundaries; idempotent repeat invocation;
  identity/relationship preservation; deterministic behavior; explicit
  foreign-key enforcement; unique constraints and indexes; no silent destructive
  repair; no default/production DB path; no uncontrolled network/external side
  effects. Source-derived version semantics; do not overwrite accepted
  schema-version identifiers. Prepare exact unapplied integration proposals
  where shared adaptation is needed.
- §14 Constraint enforcement: valid tenant/farm/plot/crop relationships; orphan
  child refusal; cross-tenant composite FK refusal; invalid nested membership or
  device-grant refusal; duplicate unique identity refusal; expected NOT NULL and
  CHECK behavior; immutable audit/history protection; required index and
  query-scope verification; ambiguous authority state refusal. Do not rely
  solely on Python prevalidation for database-level invariants. Preserve
  supported legacy records; fail closed and document required reconciliation if
  a legacy state cannot be migrated safely.
- §15 Nonempty data conservation: before/after schema/version identity, table
  inventory, row counts, canonical logical record digests, identity/relationship
  mappings, `foreign_key_check`, `integrity_check`, immutable history and audit
  conservation, revocation state conservation, expected transformed fields,
  introduced/deprecated fields; semantic equivalence via documented deterministic
  projection where representations change; do not claim from counts alone.
- §16 Failure atomicity and recovery: inject bounded failures at material
  migration points after actual intermediate modification; verify rollback,
  original schema identity restored, data/history conserved, no partially
  advanced version marker, no residual schema objects, safe subsequent
  invocation, explicit refusal/quarantine for incompatible states. Do not
  falsely claim process-crash durability from an ordinary exception.
- §17 Competing writes and transaction ownership: deterministic controls for two
  competing identity insertions, concurrent conflicting updates, migration vs
  existing writer, stale authorization vs protected mutation, rollback after
  injected constraint failure. Exact transaction ownership and documented
  ordering; rejected transactions leave no partial state/version/history/false
  audit/resurrected authority. No sleep-only concurrency evidence. Preserve
  corrected CP02 semantics.
- §18 Causal constraint mutations: genuine isolated causal weakening of the
  candidate's actual constraint/migration enforcement, covering at minimum
  (1) composite FK/equivalent tenant relationship fence, (2) unique identity/
  duplicate refusal, (3) transaction rollback/migration atomicity enforcement,
  (4) incompatible schema/version refusal. Four-step discipline; mutant never
  committed; preserve existing CP02 authorization mutation evidence; T12
  bounded-candidate verified only for explicitly exercised cases.
- §19 A6 strict adoption: preserve original `A6-G01..G17` / `A6-D01..D10`
  identities; read the CP02 applicability matrix and enforcement implementation;
  reconcile CP03 artifacts against the seven `A6_INT_01` predicates; reuse
  actual accepted mechanisms; do not replace authoritative records with
  self-declared passing fixtures; do not globally close `A6_INT_01`; preserve
  separate B23-specific negative worker-cause status; owner production decisions
  remain pending.
- §20 Migration and central adoption proposal: source-pinned proposal containing
  actual source schema, proposed candidate delta, required shared paths, exact
  unapplied patch where supported, data mapping, migration order,
  preconditions, version compatibility, backup prerequisites, failure behavior,
  rollback/safe forward-repair policy, trust-history preservation, API/P2
  compatibility implications, P6/P7/G02 dependencies, remaining production
  decisions. Do not apply the shared patch; CP04 verifies WAL backup/restore and
  further historical audit controls.

## §21–§25 Runtime, deliverables, publication, recovery, exit

- §21 Reuse the surviving bounded development environment; record interpreter,
  OS, architecture, SQLite, OpenSSL and dependency identities; no P1 rebuild/
  global dependency changes/repin/fabricated qualified-runtime evidence. Execute:
  targeted CP02 correction regressions; affected prior CP01/CP02 controls;
  dedicated CP03 collection/execution; full current P5 lane; applicable focused
  existing storage/migration/authority suites; actual causal mutations;
  evidence/manifest/scope verification. Retain failures/retries/collection
  errors/unrun reasons; no silent skip/xfail; test the final frozen executable
  commit.
- §22 Durable deliverables in the P5 packet:
  `authority/DIRECTIVE_03.md`, `CP02_TARGETED_CORRECTION_REPORT.md`,
  `CP03_STORAGE_ARCHITECTURE.md`, `CP03_SOURCE_SCHEMA_INVENTORY.md`,
  `CP03_MIGRATION_CONTRACT.md`, `CP03_DATA_CONSERVATION.md`,
  `CP03_TRANSACTION_AND_ROLLBACK_POLICY.md`, `CP03_CONSTRAINT_MATRIX.md`,
  `CP03_CENTRAL_ADOPTION_PROPOSAL.md`, `CP03_FINAL_REPORT.md`; maintain
  `STATUS.md`, `STATUS.json`, `SOURCE_INVENTORY.md`, `REQUIREMENT_MATRIX.json/
  .csv`, `INTERFACE_REGISTER.md`, `P2_DISCREPANCY_REGISTER.md`,
  `PATH_ALLOWLIST.md`, `CHANGELOG.md`, `HANDOFF_MANIFEST.json`,
  `authority/CHECKPOINT_RESUME.md`. Evidence: `evidence/CP02-correction/`,
  `evidence/CP03/`. Do not overwrite prior historical evidence. Update each
  requirement's evidence dimensions, not just summary status; record bounded
  and production/integration statuses separately.
- §23 Guarded publication: publish the targeted CP02 correction as a coherent
  increment before broad CP03 work; publish CP03 coherent increments promptly;
  verify expected-old identities, ancestry, changed paths, manifest, evidence
  hygiene, protected refs; use the bound execution branch; official advancement
  must remain an exact guarded non-force fast-forward; after final publication
  perform authenticated GitHub readback of both refs and report commit/tree/
  parent; later docs-only commits preserve the tested executable subtree; avoid
  manifest circular references.
- §24 Tool limit and recovery: persist coherent work and update the durable
  resume record on approach of limits; on reentry inspect published state and
  resume the exact unfinished action; do not restart completed campaigns; do not
  recover missing evidence from prose; do not blindly apply a cumulative patch
  to an advanced branch.
- §25 CP03 exit conditions: all reproduced CP02 defects corrected and tested;
  corrected CP02 bounded behavior stable; actual existing source schemas
  reconciled; reusable versioned migration candidate exists; representative
  nonempty migrations execute; data and trust-history conservation proven;
  database constraint controls pass; injected failure rollback verified;
  deterministic competing-write controls pass; genuine constraint mutants
  detected; applicable A6 strict adoption reconciled; relevant regression
  passes; manifest and scope verification pass; authenticated publication
  verified; remaining CP04 and integrated G01 gates explicit. Do not advance to
  CP04 without independent Central review.

## §26 Mandatory return fields

`CHECKPOINT`, `DISPOSITION`, `ARENA_SESSION`, `OFFICIAL_REF`, `EXECUTION_REF`,
`ENTRY_HEAD/TREE/PARENT`, `CP02_CORRECTION_HEAD/TREE`, `C02_R1..R4_RESULT`,
`AUDIT_ATOMICITY_RESULT`, `ACTOR_PROVENANCE_RESULT`, `HISTORY_IDENTITY_RESULT`,
`CORRECTION_REGRESSION`, `SOURCE_SCHEMA_IDENTITIES`,
`CANDIDATE_SCHEMA_IDENTITIES`, `MIGRATION_MODULES`, `MIGRATION_SUBJECTS`,
`NONEMPTY_MIGRATION_RESULTS`, `BEFORE_AFTER_COUNTS`,
`SEMANTIC_DIGEST_CONSERVATION`, `FOREIGN_KEY_RESULTS`,
`UNIQUE_CONSTRAINT_RESULTS`, `INDEX_AND_SCOPE_RESULTS`,
`INCOMPATIBLE_SCHEMA_REFUSAL`, `IDEMPOTENCE_RESULTS`, `ROLLBACK_RESULTS`,
`CONCURRENCY_RESULTS`, `CONSTRAINT_CAUSAL_RESULTS`, `A6_APPLICABILITY_RESULT`,
`OWNER_DECISIONS_PENDING`, `SHARED_ADOPTION_PROPOSAL`, `RUNTIME_CLASS`,
`ACTUAL_TEST_COMMANDS`, `COLLECTION_COUNTS`, `TEST_COUNTS`, `FAILED_OR_UNRUN`,
`REQUIREMENT_BY_REQUIREMENT_STATUS`, `TESTED_EXECUTABLE_HEAD/TREE`,
`CHANGED_FILES`, `PATH_ALLOWLIST_RESULT`, `PROTECTED_REFS_BEFORE_AFTER`,
`MANIFEST_PATH/ENTRIES/SHA256`, `PUBLISHED_HEAD/TREE/PARENT`,
`AUTHENTICATED_READBACK`, `OFFICIAL_REF_FINAL_HEAD`,
`EXECUTION_REF_FINAL_HEAD`, `WORKTREE_STATUS`, `MERGE_PERFORMED=FALSE`,
`PRODUCTION_APPROVED=FALSE`, `GENERAL_CENTRAL_APPROVAL=FALSE`,
`G01_INTEGRATED_ACCEPTANCE=FALSE`, `EXACT_NEXT_ACTION`,
`EXACT_NEXT_CP=P5_CP04_BACKUP_RESTORE_HISTORY_AND_AUDIT`.

## Standing prohibitions (still binding)

- Write fence only; all other paths read-only. No global pytest config changes.
- No force push, no history rewrite, no merge, no new Arena session.
- Never invent production authentication/role policy/credential lifetime.
- Never commit mutated shared source; mutants only on disposable `/tmp` copies.
- Never mark a full P5 control PASS from partial/synthetic evidence.
- Do not alter F02 lease epoch or solve F04 ACTIVE recovery in P5.
- Do not reopen unrelated A5/A6 or modify P6/P7.

## Sequencing record

`BEGIN THE FINITE CP02 CORRECTION. THEN EXECUTE CP03 IF THE CORRECTION PASSES.`
