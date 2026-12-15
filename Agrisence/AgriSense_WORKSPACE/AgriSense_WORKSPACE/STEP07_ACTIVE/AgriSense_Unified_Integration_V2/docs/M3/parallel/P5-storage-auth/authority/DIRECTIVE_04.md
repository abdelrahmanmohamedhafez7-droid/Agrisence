# Directive 04 — Operational Record (P5 / G01 Targeted CP03 Correction + CP04)

This file records, in durable repository form, the operative content of
**Directive 04 — Targeted CP03 Correction + CP04 Backup, Restore, History and
Audit**, received in Arena session `f5cabea4` on 2026-12-14. It is an operating
record authored for this lane and is not a verbatim byte-for-byte reproduction;
binding identities and requirements are exact.

- Repository: `abdelrahmanmohamedhafez7-droid/Agrisence`
- Official branch: `parallel/p5-g01-storage-auth`
- Execution branch: `arena/f5cabea4-agrisence`
- Initial base: `3649cc69e16ecd49d80ca08a0bf806738a1f888f`
- Checkpoint: `P5_CP04_BACKUP_RESTORE_HISTORY_AND_AUDIT`
- EXPECTED_ENTRY_HEAD: `5c2602786f454da8815ccc84c6067a756c2faa04`
- EXPECTED_ENTRY_TREE: `1c674824722012d1aa011ae2c87680f87147fc90`
- EXPECTED_ENTRY_PARENT: `73056262d9a7858c7720f9f632e2f2549028d05d`
- PREVIOUS_TESTED_HEAD: `9a3574907d6f5fbda2b65970f023cbfa4ec754b6` (tree `95f3f059d37357d9da7cc6c2de8ebb1f422481c1`)
- PREVIOUS_MANIFEST_SHA256: `8f824430ae658aacda229385c1f5f867159841233800f0b10a6001b299a9c1a6`
- PREVIOUS_MANIFEST_GIT_BLOB: `bf4e97ba88db7acb83b51ba6d303b4b4165f8aa8`
- CONTROL_BASELINE_SHA256: `a4bb9ab19bbe65ec841981e7ba8c17b2ccb80d84c623635cfed485b2a5ad92ab`
- ACTIVE_ROOT: `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/`
- CP01_BOUNDED_ACCEPTANCE=APPROVED; CP02_TARGETED_CORRECTION=CARRIED_BOUNDED;
  CP03_PUBLICATION_ACCEPTANCE=APPROVED; CP03_EXECUTABLE_ACCEPTANCE=TARGETED_CORRECTION_REQUIRED;
  CP04_AUTHORIZATION=CONDITIONAL_ON_CP03_CORRECTION; CP05_AUTHORIZATION=FALSE
- MERGE_AUTHORIZATION=FALSE; CENTRAL_INTEGRATION_AUTHORIZATION=FALSE;
  PRODUCTION_AUTHORIZATION=FALSE; OWNER_DATABASE_AUTHORIZATION=FALSE;
  PHYSICAL_OPERATION_AUTHORIZATION=FALSE; NATIVE_RUNTIME_REBUILD_AUTHORIZATION=FALSE

## §0 Independent Central review

Independent Central authenticated both GitHub refs and verified: both at the
expected published HEAD; five commits since `709eb676`; eighteen commits since
the initial P5 base; 177 changed files, zero outside the write fence; 176/176
manifest entries match extracted patch bytes; manifest git blob matches
authenticated readback; final two docs commits preserve executable source;
published full-lane JUnit = 220 passed, 0 failures/errors/skips; CP03 reports four
nonempty migration families, 9 causal mutants, 10 concurrency/crash controls.

Independent Central executed three additional discriminating controls against
the extracted candidate and reproduced three material storage enforcement
defects (C03-R1, C03-R2, C03-R3). Correct them before CP04. Do not restart
CP01, CP02 or the complete CP03 campaign.

## §1 Entry and durable context

Same Arena session and execution branch. Verify remote refs, local HEAD/tree/
parent, ancestry, worktree, manifest bytes, protected refs. Read
`authority/P5_CONTROL_BASELINE_V1.json`, `DIRECTIVE_02.md`, `DIRECTIVE_03.md`,
`CHECKPOINT_RESUME.md`, current STATUS, CP03 report, migration contract,
conservation report, Central adoption proposal. Persist this directive as
`authority/DIRECTIVE_04.md`; update `CHECKPOINT_RESUME.md` immediately. Recover
only from exact published GitHub state if env lost; preserve unpublished work;
no reset/clean; no new session; no competing writer.

## §2 Write fence

`docs/M3/parallel/P5-storage-auth/**`, `scripts/parallel/p5_storage_auth/**`,
`tests/parallel/p5_storage_auth/**` only. Everything shared/other-lane/global
config/requirements/Central integration is read-only. Disposable synthetic
SQLite subjects only; no production DB, live credentials, real personal data,
production deployment, physical operation or unapproved dependencies.

---

# PART A — FINITE CP03 CORRECTION

## §3 Exact reviewed source identities (must be reproduced on the original)

- `scripts/parallel/p5_storage_auth/cp03_migration.py`
  GIT_BLOB `4fd35bb0a98881a9963e395617f94d1c433dce35`,
  SHA256 `d9a35b3c58ecaeffd0152e2a04b03ea21d0f7108b2e4bdda247881e0b4f9d235`
- `scripts/parallel/p5_storage_auth/cp03_conservation.py`
  GIT_BLOB `096e5a9c512025549403be6a1cfffb393ccf02bc`,
  SHA256 `a0446cd06f369d284824df7e2cf5b28861f00094be8a808f62b7a22756b492eb`

Reproduce C03-R1..R3 on the original pinned subject before changing
implementation. Keep previous CP03 evidence immutable.

## §4 C03-R1 — Conservation must be a pre-commit gate

Observed: `cp03_migration.migrate()` COMMITs before the AFTER snapshot and
`verify_migration()`. Independent reproduction on a disposable CP02 subject with
injected conservation result problems `["INDEPENDENT_INJECTED_CONSERVATION_FAILURE"]`:
`outcome=migrated, wrote=true, conservation.passed=false, c03_schema_meta=1` —
already committed.

Required correction:
- take BEFORE snapshot under the owned transaction; apply migration inside that
  transaction; validate destination inside it; take authoritative AFTER snapshot
  before COMMIT; perform semantic conservation BEFORE COMMIT.
- successful conservation is a mandatory commit gate; on failure raise typed
  refusal and roll back the complete transaction; if the verifier raises an
  unexpected exception, roll back and propagate.
- never return migrated/success on any conservation failure; no caller
  `verify_conservation=False` bypass of mandatory integrity; pass the exact
  intended migration timestamp into verification; no competing writer may alter
  the authoritative AFTER snapshot between validation and COMMIT.

Discriminating tests: (1) normal migration; (2) injected conservation failure
result; (3) injected verifier exception; (4) actual unexpected domain data
mutation by disposable mutant; (5) no residual marker/schema/partial domain
state; (6) safe subsequent invocation; (7) attempted bypass of mandatory
conservation; (8) competing-writer ordering around conservation. Verify schema
identity, version, rows, logical digests, audit and trust history after
rollback. A false report alone is not a rollback.

## §5 C03-R2 — Exact destination constraint validation

Observed on a migrated CP02 subject: DROP INDEX
`c03_c02_membership_active_level`; CREATE non-unique INDEX same name on
`c02_membership(user_id)`; migrate() again → `already_applied` (name existed,
semantics removed).

Required: do not validate candidate constraints by object name alone. Verify
actual expected definitions of unique/ordinary indexes; indexed columns and
expressions; partial-index predicates; required composite foreign keys;
update/delete FK actions; NOT NULL and CHECK constraints; primary keys;
candidate marker table and immutability triggers; candidate views and selected
scope semantics. Use reference schemas from pinned expected DDL, accepted exact
validators and structural SQLite introspection. Refuse incompatible/weakened
destinations without repair. Tests for same-name replacements (uniqueness, index
column order, predicate, scope view, marker protection). Preserve genuinely
valid idempotent no-write behavior.

## §6 C03-R3 — Source history protections on reopen

Observed on migrated CP02 fixture: DROP TRIGGER
`c02_record_history_no_update`; migrate() again → `already_applied` (complete
destination validator does not revalidate protected source objects after
candidate migration).

Required: verify the complete expected destination schema; preserve full
expected CP02 source object inventory except precisely documented migration
transformations; verify immutable history and authorization-audit triggers;
verify immutable record identity and anti-reparenting rules; verify unrelated
source DDL unchanged; verify integrity and `foreign_key_check` on idempotent
reopen; refuse missing/weakened protected objects; refuse malformed/inconsistent
marker metadata; keep destination validation and idempotence classification
inside a coherent transaction/snapshot; do not commit/release the validation
transaction before required destination checks.

Review all four families for equivalent problems. The greenhouse validator
relies substantially on object names/counts/light_samples column names — do not
describe it as exact structural validation unless material DDL and constraint
semantics are actually verified. Use pinned source definitions and accepted
fixture schemas; account explicitly for legitimate legacy/current differences.
F02 and F03 accepted validators remain unchanged. Candidate objects validated in
addition to source objects, not instead of them. No unauthorized shared schema
or production migration work.

## §7 Correction validation

For each C03-R1..R3: reproduce on original executable; preserve original failure
evidence; add discriminating regression test; correct the actual enforcement
seam; verify corrected behavior and unaffected positive behavior; verify failed
operations leave no unauthorized state; add causal controls for removed
corrections using disposable copies only; distinguish expected security failure
from unrelated errors. Keep previous CP03 evidence immutable; retain all actual
failed runs and legitimate retries. Run affected tests and full current P5 lane
regression. Update requirement dimensions for T08, T09, T12. Publish a coherent
correction increment. If all mandatory corrections pass, immediately proceed to
CP04; otherwise stop before building backup/restore on an unsafe migration
foundation and report the finite remaining blocker.

## §8 Pre-existing vent regression

Preserve the known obligation:
`tests/test_m3_e_vent_cp03cb_review.py::test_b_r3_concurrent_store_initialization_is_safe_and_preserves_history`.
Arena reported it failed identically at prior published base `709eb676`;
Independent Central verified shared persistence paths were not modified by the P5
candidate. Do not claim it resolved. Preserve surviving raw failure receipts. If
necessary perform a focused same-environment comparison on exact base and current
subject and capture node ID, command, traceback, exit code, source identity,
baseline and current outcome. Do not repeat broad unrelated campaigns solely for
this. Do not edit shared tests or services. Keep it visible as a Central
integration obligation.

---

# PART B — CP04 BACKUP, RESTORE, HISTORY AND AUDIT

## §9 Objectives and governing controls

Primary: P5-T10 (WAL-consistent backup/restore and corrupt input rejection),
P5-T11 (historical audit and pagination scope). Preserve/extend applicable
evidence for T03, T05, T08, T09, T12. Maintain T01–T12 identities. Do not mark
production authentication, production restore or integrated G01 acceptance as
verified.

## §10 Source reconciliation

Inspect actual pinned existing backup/restore primitives in
`iot/f02_database.py`, `iot/f02_managed_database.py`, `iot/f02_schema.py`,
`iot/f02_sessions.py`, `iot/f02c_repository.py`, `iot/f03_schema.py`,
`services/persistence.py`. Read accepted A6 backup feasibility and storage
decisions: `A6_ACCEPTED_EXECUTABLE=400b2919049194a554a9699429a2dee397d61660`,
`A6_FINAL_HANDOFF=0b811b56c9562f3ae88758ce0630d3b4ad4f0a7c`. Preserve A6-D09
(backup strategy/RPO/RTO) and A6-D10 (production migration maintenance) as
pending owner/Central policy. Do not invent production retention/backup
scheduling policy. Reuse accepted SQLite backup/validation semantics where
supported. Document exact schema versions, supported snapshot properties,
runtime limitations and authoritative source boundaries.

## §11 Representative nonempty backup subjects

Use the actual CP03 representative families: greenhouse_store, f02_iot,
f03_command_ledger, corrected CP02 candidate; pre-migration and validated
post-migration where applicable. Include synthetic tenants/resources, active and
revoked memberships, device nonsecret credential references, grants and revoked
sessions, immutable historical events, operation provenance, protected records,
authorization audits, legacy reconciliation records, candidate schema markers.
No substitute empty database; no real owner database.

## §12 WAL-consistent backup

Isolated reusable backup candidate using SQLite supported online backup or exact
accepted equivalent (not uncontrolled copy of live main DB). Demonstrate real
WAL behavior: committed rows in WAL; open writer where appropriate; at least one
committed uncheckpointed change; a separate uncommitted transaction; coherent
backup snapshot; no dirty/partial transaction included; preservation of required
committed state at the documented snapshot linearization point. Separate
connections and deterministic coordination; do not force a checkpoint solely to
avoid testing WAL behavior. Define snapshot semantics under competing writes. Use
the accepted ownership mechanism for managed F02 subjects (do not bypass an
active lease or open an unauthorized second writer). If a live-backup operation
is unsupported by an accepted source boundary, record the limitation and
exercise independent safe fixtures. Verify exact backup source identity and
artifact integrity.

## §13 Backup artifact manifest

Versioned backup manifest contract: backup ID and source family; exact source
schema identity; candidate schema identity where applicable; snapshot identity
and UTC instant; logical table inventory and row counts; canonical logical
digests; immutable history/audit digests; file byte count and SHA256; expected
runtime compatibility; integrity and FK check outcomes; required external
authority reconciliation state. Do not publish actual SQLite backup files to
GitHub; publish only sanitized synthetic metadata/evidence. Do not treat an
unsigned self-declared manifest as trusted production authenticity evidence
(checksum verifies integrity against a trusted expected value, not owner
authorization). Document trust assumptions.

## §14 Safe isolated restore

Restore into newly allocated private disposable target; never overwrite a live
or existing owner database. Require explicit target ownership and isolation;
refuse symlink/hardlink/path substitutions and unexpected existing targets.
Restore sequence: validate expected artifact and manifest identity; verify bytes
and SHA256 before use; open only an isolated candidate copy; verify integrity and
foreign keys; verify exact source/candidate schema and version; verify immutable
audit/history protections; compare canonical logical state to backup manifest;
verify authorization and revocation invariants; expose restored test subject only
after all checks pass. A failed restore cannot leave an apparently accepted
partial target. Preserve original backup artifact unchanged. No production
cutover/deployment.

## §15 Corruption and wrong-subject refusals

Executable tests for: truncated backup; corrupted SQLite content; incorrect
SHA256; incorrect byte count; wrong source family; unsupported future schema
version; malformed/missing manifest fields; mismatched schema/manifest identity;
missing/weakened historical protections; altered authority records; wrong restore
target; interrupted restore; failed integrity validation; foreign-key violations;
ambiguous/incomplete candidate state. Test both artifact and semantic corruption.
A valid SQLite header alone is not sufficient. Distinguish expected typed refusal
from unrelated exceptions. Verify protected source and backup state unchanged.

## §16 Revocation and restore trust conservation

Using representative memberships, sessions, device grants and credential
references. Cases: A revocation in backed-up snapshot → restore preserves
revoked state. B revocation after older backup → older backup alone cannot
establish current authority; restored subject must not silently become accepted
current authority or resurrect access; require authoritative reconciliation or
fail-closed pending activation state. C missing authoritative reconciliation
evidence → refuse authority activation. D contradictory/incomplete authority
evidence → refuse. E verified reconciliation inside explicitly bounded fixture →
demonstrate isolated behavior without claiming an approved production revocation
recovery protocol. No second production authority ledger; no self-declared
fixture attestation as authoritative production approval. Preserve current
external dependencies and unresolved A6 owner decisions.

## §17 History, audit and pagination

Extend corrected CP02 candidate history seam. Exercise: current valid membership
controlling historical access; revoked membership refusal; cross-tenant
historical IDOR; overlapping local identifiers; deleted-resource history
survival; record identifier reuse; immutable original record UID; original actor
and tenant provenance; role downgrade; historical access after isolated
backup/restore; consistent paginated history; malformed/stale/cross-scope
pagination requests; authorization revalidation on every page; absence of
foreign-tenant existence disclosure. Deterministic ordering and stable
tie-breakers. If a pagination cursor is introduced, treat it as untrusted input,
never proof of permission; bind pagination to actual resolved scope; document
behavior when new events arrive between pages; do not claim snapshot-consistent
multi-page export unless proven. Denied operations must not mutate protected
domain history; any allowed security audit append must correspond to the final
decision.

## §18 Causal controls

Genuine discriminating mutations covering applicable: disabled backup integrity
validation; disabled schema/destination verification; missing revocation restore
gate; missing historical tenant-scope enforcement; incorrect audit/history
conservation checks. Select actual enforcement anchors after implementation.
Each mutation: pristine passes; single enforcement weakening; same discriminating
control detects; unexpected errors classified separately; fresh pristine
restoration passes. Never commit mutated source. Keep historical CP01–CP03 causal
evidence intact. Do not manufacture missing mutation results.

## §19 A6 strict adoption

Preserve the original seven `A6_INT_01` predicates; reconcile applicable actual
CP04 backup, restore, authority, history, audit and evidence records: authorized
exceptions only; open authoritative failures affect verdict; missing
attestations fail; identity/outcome correspondence;
duplicate/contradictory/malformed/unmatched refusal; every material invalid
record affects verdict; parent/child attribution and population conservation.
Reuse the accepted mechanism and existing candidate reconciliation code. Verify
actual artifact records, not a self-declared PASS list. Keep
A6_INT_01=OPEN_BLOCKING_APPLICABLE_REUSE; do not close A5/A6 or the separate
B23-specific negative worker-cause probe.

## §20 Central adoption proposals

Update source-pinned P5 adoption package: exact corrected migration candidate;
backup and isolated restore entry points; required authority reconciliation
before activation; actual current versus proposed shared interfaces; schema
adoption order; transaction/failure policy; runtime qualification prerequisites;
rollback/forward-repair limitations; P2 DTO/API reconciliation; P6/P7/G02
consumer dependencies; exact unapplied shared-path patch proposals where
supported. Do not apply shared changes. Where an exact patch cannot safely be
derived before F05, record the concrete unresolved contract, affected paths and
required decision rather than inventing a patch. Do not promote mock/candidate
interfaces into production.

## §21 Runtime and test execution

Reuse surviving bounded development environment; record interpreter, OS,
architecture, SQLite, OpenSSL, dependency versions; no P1 rebuild/runtime
qualification claim. Execute: targeted CP03 correction controls; affected
CP01–CP03 regression; dedicated CP04 collection/execution; all current P5 lane
tests; applicable existing focused backup/history/storage tests; actual causal
campaigns; A6 reconciliation controls; manifest/scope verification. Capture
actual commands, collection inventories, node IDs, exit codes, JUnit, failures,
legitimate retries and runtime. Preserve unrun tests and exact blockers. Do not
silently exclude known failing tests. Test the final frozen executable subject.
Do not sum historic counts into current campaign.

## §22 Durable deliverables

Add: `authority/DIRECTIVE_04.md`, `CP03_TARGETED_CORRECTION_REPORT.md`,
`CP04_BACKUP_RESTORE_ARCHITECTURE.md`, `CP04_BACKUP_MANIFEST_CONTRACT.md`,
`CP04_WAL_SNAPSHOT_POLICY.md`, `CP04_RESTORE_AND_REVOCATION_POLICY.md`,
`CP04_HISTORY_AND_AUDIT_MATRIX.md`, `CP04_CENTRAL_ADOPTION_PROPOSAL.md`,
`CP04_FINAL_REPORT.md`.
Maintain: `STATUS.md`, `STATUS.json`, `SOURCE_INVENTORY.md`,
`REQUIREMENT_MATRIX.json`, `REQUIREMENT_MATRIX.csv`, `INTERFACE_REGISTER.md`,
`P2_DISCREPANCY_REGISTER.md`, `PATH_ALLOWLIST.md`, `CHANGELOG.md`,
`HANDOFF_MANIFEST.json`, `A6_ADOPTION_APPLICABILITY_MATRIX.md`,
`authority/CHECKPOINT_RESUME.md`.
Evidence: `evidence/CP03-correction/`, `evidence/CP04/`. Preserve earlier
evidence. Do not commit backup databases, private runtime roots, credentials, raw
secrets or personal information. Update all seven evidence dimensions per
relevant requirement; do not merely change summary status labels.

## §23 Publication and tool-limit survival

Publish targeted CP03 correction before broad CP04. Persist coherent executable
increments promptly. For every publication verify expected-old remote identity,
local ancestry, complete path allowlist, staged/untracked paths, evidence
hygiene, manifest hashes, protected refs. Use existing execution branch only.
Advance official ref through exact guarded fast-forward; never permit a
non-fast-forward outcome; if exact expected-old guard cannot be enforced, preserve
the execution publication and return an adoption packet. A plain ancestry-checked
non-force push must not be described as an atomic compare-and-swap unless proven.
After publication authenticate both refs and verify HEAD/tree/parent. Prove
executable subtree identity across docs-only commits. On approach of tool limits:
update `CHECKPOINT_RESUME.md`, persist coherent safe work, record completed/unrun
nodes, record exact next executable action, publish when safely possible. Do not
leave all CP04 work untracked. On restart resume the exact unfinished node; do
not restart completed campaigns.

## §24 CP04 exit conditions

C03-R1/R2/R3 corrected and regression-tested; conservation is a mandatory
pre-commit gate; exact destination constraints enforced; immutable history
protections validated on reopen; representative WAL-consistent backup succeeds;
isolated nonempty restore succeeds; corrupt/incompatible subjects refused;
revocation cannot be silently resurrected; history and pagination remain
scope-safe; causal controls detect material weakening; relevant regression
passes; A6 applicability reconciled; evidence and manifest complete; publication
and path scope independently verifiable; remaining integrated/production
prerequisites explicit. Do not begin CP05 without independent Central review.

## §25 Mandatory return

See the directive message §25 (`CHECKPOINT`, `DISPOSITION`, identities,
`C03_R1..R3_RESULT`, `CONSERVATION_PRECOMMIT_GATE`, `EXACT_DESTINATION_VALIDATION`,
`HISTORY_PROTECTION_VALIDATION`, `CORRECTION_CAUSAL_RESULTS`, backup/WAL/restore/
corruption/wrong-subject/revocation/history/pagination/audit/CP04-causal results,
`A6_APPLICABILITY_RESULT`, `OWNER_DECISIONS_PENDING`,
`PREEXISTING_VENT_REGRESSION_STATUS`, `SHARED_ADOPTION_PROPOSALS`,
`RUNTIME_CLASS`, test counts, `FAILED_OR_UNRUN`,
`REQUIREMENT_BY_REQUIREMENT_STATUS`, executable identities, `CHANGED_FILES`,
`PATH_ALLOWLIST_RESULT`, `PROTECTED_REFS_BEFORE_AFTER`, manifest fields,
publication/readback fields, `WORKTREE_STATUS`, non-approval flags,
`EXACT_NEXT_ACTION`, `EXACT_NEXT_CP=P5_CP05_FOCUSED_REGRESSION_AND_BOUNDED_HANDOFF`).
