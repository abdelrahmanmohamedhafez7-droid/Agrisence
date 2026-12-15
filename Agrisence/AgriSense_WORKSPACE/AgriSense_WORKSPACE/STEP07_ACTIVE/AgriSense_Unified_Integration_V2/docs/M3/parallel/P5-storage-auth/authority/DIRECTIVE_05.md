# AGRISENSE AI V1 — INDEPENDENT P5 CENTRAL
# DIRECTIVE 05
# FINITE CP04 SECURITY CORRECTION
# + CP05 FINAL REGRESSION AND BOUNDED CENTRAL HANDOFF

REPOSITORY=abdelrahmanmohamedhafez7-droid/Agrisence
ARENA_SESSION=f5cabea4

OFFICIAL_BRANCH=parallel/p5-g01-storage-auth
EXECUTION_BRANCH=arena/f5cabea4-agrisence

INITIAL_BASE=3649cc69e16ecd49d80ca08a0bf806738a1f888f

EXPECTED_ENTRY_HEAD=72f23bf90bee5f4e4ff78526ad5ff6a1535b457b
EXPECTED_ENTRY_TREE=92702d51cda0f6af7d73fa5b2ddea5b27a4f131b
EXPECTED_ENTRY_PARENT=8612a42537c164124fbd7e79dddc053832d7906c

PREVIOUS_TESTED_EXECUTABLE=dbf36d1088f523880bc8dc18f4cc4d68ff622d9f
PREVIOUS_TESTED_TREE=64503b3d1cbd80e56410ce624f089f017072dd18
PREVIOUS_TESTED_PARENT=2ededf90283fd4a89da67c5cab7d75ecb4c62f91

PREVIOUS_MANIFEST_ENTRIES=240
PREVIOUS_MANIFEST_SHA256=6db185ca8087298a4dc02e590748428b5d9aed831306dbaaea0e5cb8b0505843
PREVIOUS_MANIFEST_GIT_BLOB=aa2f6818557eb34c6e28862f80555b4472a386be

CONTROL_BASELINE_SHA256=a4bb9ab19bbe65ec841981e7ba8c17b2ccb80d84c623635cfed485b2a5ad92ab

ACTIVE_ROOT=Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/

CHECKPOINT=P5_CP05_FOCUSED_REGRESSION_AND_BOUNDED_HANDOFF

CP01_BOUNDED_ACCEPTANCE=APPROVED
CP02_BOUNDED_ACCEPTANCE=APPROVED
CP03_BOUNDED_ACCEPTANCE=APPROVED
CP04_PUBLICATION_ACCEPTANCE=APPROVED
CP04_EXECUTABLE_ACCEPTANCE=FINITE_SECURITY_CORRECTION_REQUIRED
CP05_AUTHORIZATION=CONDITIONAL_ON_CP04_SECURITY_CORRECTION

MERGE_AUTHORIZATION=FALSE
CENTRAL_INTEGRATION_AUTHORIZATION=FALSE
PRODUCTION_AUTHORIZATION=FALSE
OWNER_DATABASE_AUTHORIZATION=FALSE
PHYSICAL_OPERATION_AUTHORIZATION=FALSE
NATIVE_RUNTIME_REBUILD_AUTHORIZATION=FALSE

# 0. MISSION AND INDEPENDENT REVIEW

This is the final planned P5 execution directive.

Independent Central verified authenticated GitHub readback:

- Both refs point to 72f23bf90bee5f4e4ff78526ad5ff6a1535b457b.
- 26 commits since the initial P5 base.
- 241 changed files, zero outside the authorized scope.
- Five new commits since the CP03 correction publication.
- 240/240 manifest entries verified independently against
  the extracted cumulative patch.
- The manifest Git blob matches the published GitHub object.
- The final two documentation commits preserve executable code.
- Actual full-lane JUnit evidence reports 292/292 passed.
- Actual dedicated CP04 JUnit evidence reports 40/40 passed.

The previous environment recovery succeeded.

However, Independent Central independently executed an actual
protected-resource operation on the exact CP04 candidate
extracted from the owner-provided patch.

Two manifestations of one material security boundary defect
were reproduced:

C04-R1:
A restored database classified as pending authoritative
reconciliation still allows protected resource access.

C04-R2:
A reconciliation record can classify divergent restored authority
as active without actually applying or enforcing the current
revocation state.

Correct these defects, then complete CP05 in the same directive.

Do not restart completed checkpoints.
Do not expand the scope into new unrelated features.
Do not begin production integration.

# 1. REENTRY AND POSSIBLE ENVIRONMENT LOSS

The Arena environment may have disappeared or been rehydrated.

Before changing anything inspect:

repository;
remote URL;
actual execution branch;
HEAD/tree/parent;
authenticated remote refs;
staged and unstaged changes;
untracked files;
local runtime;
retained evidence;
available disk and memory.

Read-only commands include:

git remote get-url origin
git branch --show-current
git rev-parse HEAD
git rev-parse 'HEAD^{tree}'
git show -s --format='%H %T %P' HEAD
git status --porcelain=v1 -uall

git ls-remote origin \
  refs/heads/parallel/p5-g01-storage-auth \
  refs/heads/arena/f5cabea4-agrisence

If local HEAD is again the initial base and the working tree
contains cumulative untracked P5 files, do not blindly reset,
checkout over them, or apply the cumulative patch again.

Compare all tracked and untracked files against the exact
published Git objects, including modes and protected paths.

Preserve valid unpublished work.

Recover the exact current published branch and history using
a safe separate checkout if necessary.

All CP04 executable modules and the packet are already
published. No additional owner recovery attachment is
required for the verified published subject.

If the remote ref has legitimately advanced, inspect the exact
new state and resume the actual latest checkpoint.

No new Arena session.
No competing branch or writer.
No destructive reset.
No git clean.
No history rewrite.
No force push.
No merge.

# 2. RESTORE DURABLE AUTHORITY AND RUNTIME

Read under docs/M3/parallel/P5-storage-auth/:

authority/P5_CONTROL_BASELINE_V1.json
authority/DIRECTIVE_02.md
authority/DIRECTIVE_03.md
authority/DIRECTIVE_04.md
authority/DIRECTIVE_04_RESUME_01.md
authority/CHECKPOINT_RESUME.md

STATUS.json
CP04_FINAL_REPORT.md
CP04_RESTORE_AND_REVOCATION_POLICY.md
CP04_CENTRAL_ADOPTION_PROPOSAL.md
HANDOFF_MANIFEST.json

Persist this directive as:

authority/DIRECTIVE_05.md

Update CHECKPOINT_RESUME.md immediately.

Inspect /tmp/p5venv.

If absent, restore only the previously recorded bounded
development dependencies from approved exact pins.

Previously observed environment:

Debian 12 x86_64
CPython 3.11.2
SQLite 3.40.1
OpenSSL 3.0.20
pytest 9.2.0
rfc8785 0.1.4

Use the actual recorded package identities for any additional
focused API test dependencies.

Record actual live identities.

Do not assert historical identities without measuring them.

No global installation.
No dependency repin.
No P1 rebuild.
No requirements changes.
No runtime qualification fabrication.

Historical test evidence remains historical.

# 3. STRICT WRITE FENCE

Only the following paths under ACTIVE_ROOT may be changed:

docs/M3/parallel/P5-storage-auth/**
scripts/parallel/p5_storage_auth/**
tests/parallel/p5_storage_auth/**

All shared services, APIs, schemas, production migrations,
IoT source, other lanes, root requirements, global test
configuration and Central integration paths remain read-only.

Only synthetic disposable databases may be accessed.

Do not publish credentials, personal data, actual backup DBs,
private runtime roots or secret-bearing logs.

# PART A — FINITE CP04 SECURITY CORRECTION

# 4. EXACT REVIEWED SOURCE IDENTITIES

scripts/parallel/p5_storage_auth/cp04_restore.py

GIT_BLOB=
833a7e36521631781657f5a721cb08e24147702e

SHA256=
032f0cc8a59ccccf8ca5e97c3469842897667c694e74ff458ed73bb8057f3164

scripts/parallel/p5_storage_auth/cp04_backup.py

GIT_BLOB=
0b012bd137bcdd544ee1571e94b71357347eb95c

SHA256=
e255d1892b0e96aab79cb458847bb38f55241b92699fd0d34564e2a4dc96c370

Independent Central matched these extracted source blobs
against authenticated GitHub readback.

The defects were reproduced using actual unmodified candidate
functions and real disposable SQLite databases.

# 5. REPRODUCE THE EXACT INDEPENDENT FINDING

Execute the following reproduction on an isolated extraction
of the original pinned executable before changing it.

Run from ACTIVE_ROOT using the verified development interpreter.

--- BEGIN REPRODUCTION ---

from scripts.parallel.p5_storage_auth import (
    cp02_fixture_db as fx,
    cp02_authorization as az,
    cp02_interface as it,
    cp02_revocation as rev,
    cp04_backup as backup,
    cp04_restore as restore,
    cp04_interface as iface,
)
from scripts.parallel.p5_storage_auth.cp02_principal import (
    FixturePrincipalProvider,
)
import shutil

fixture = fx.create_fixture()
roots = []

def protected_read(path, correlation):
    conn = fx.open_connection(path)
    try:
        result = az.op_detail(
            conn,
            provider=FixturePrincipalProvider(),
            context_ref=fx.CTX_BOB,
            claims=it.RequestClaims(
                tenant_id="p5-ta",
                farm_id="f1",
                plot_id="p1",
                crop_session_id="c1",
                record_id="rec-1",
            ),
            now_tick=50,
            correlation_id=correlation,
        )
        return (
            result.allowed,
            result.decision.reason_class,
            result.value is not None,
        )
    finally:
        conn.close()

try:
    source = fixture["db_path"]

    bk = backup.backup_snapshot(
        source,
        snapshot_at_utc="2026-12-14T00:00:00Z",
    )
    roots.append(bk["backup_root"])

    rev.revoke_membership_on_connection(source, "m-bob")

    print(
        "CURRENT",
        protected_read(source, "review-current"),
    )

    pending = restore.restore_backup(
        bk["backup_root"],
        expected_manifest_sha256=bk["manifest_sha256"],
        current_authority_path=source,
    )
    roots.append(pending["restored_root"])

    print(
        "PENDING",
        pending["activation"]["activation_state"],
        pending["authority_activated"],
        protected_read(
            pending["restored_db_path"],
            "review-pending",
        ),
    )

    record = {
        "record_schema": iface.BACKUP_AUTHORITY_RECORD_SCHEMA,
        "restored_authority_digest":
            pending["activation"]["restored_authority_digest"],
        "current_authority_digest":
            pending["activation"]["current_authority_digest"],
        "evidence_source": "independent-fixture",
        "fixture_only": True,
        "outcome": "reconciled_current_authority_applied",
    }

    reconciled = restore.restore_backup(
        bk["backup_root"],
        expected_manifest_sha256=bk["manifest_sha256"],
        current_authority_path=source,
        reconciliation_record=record,
    )
    roots.append(reconciled["restored_root"])

    print(
        "RECONCILED",
        reconciled["activation"]["activation_state"],
        reconciled["authority_activated"],
        protected_read(
            reconciled["restored_db_path"],
            "review-reconciled",
        ),
    )

finally:
    for root in roots:
        shutil.rmtree(root, ignore_errors=True)
    fx.dispose_fixture_root(fixture["root"])

--- END REPRODUCTION ---

Independent Central observed exactly:

CURRENT
(False, 'DENY_MEMBERSHIP_REVOKED', False)

PENDING
PENDING_AUTHORITATIVE_RECONCILIATION
False
(True, 'ALLOW', True)

RECONCILED
ACTIVE_AFTER_VERIFIED_BOUNDED_RECONCILIATION
True
(True, 'ALLOW', True)

Preserve actual original-subject reproduction evidence.

Do not reduce the test to checking an activation flag.

# 6. C04-R1 — ENFORCE THE RESTORED AUTHORITY GATE

The pending activation state is currently descriptive.

The restored database is exposed, and the existing CP02
authorization operations do not enforce that state.

Correct the actual lane-local authority consumption seam.

Requirements:

- A pending or refused restored authority cannot authorize
  protected operations.
- Direct use of the supported candidate authorization entry
  points against a restored subject must not bypass the gate.
- Gate state must be bound to the actual restored subject.
- A caller-supplied Boolean or context field cannot activate it.
- Reopening the restored subject cannot clear the restriction.
- Absence or ambiguity of required activation information
  must fail closed for restored authority.
- Fresh ordinary CP02 fixtures retain their supported
  non-restored behavior.
- Same-process fixture trust assumptions remain explicit.

Cover supported:

list;
detail;
download;
export;
nested lookup;
history;
pagination;
update;
delete.

Apply the gate at the common actual enforcement boundary.

Do not solve the finding solely by adding a wrapper that
existing supported operations can bypass.

Offline integrity inspection of a quarantined snapshot may
remain available without granting resource authorization.

Do not weaken exact schema validation or create an alternate
production identity store.

If a lane-local activation marker is needed, version it,
validate its exact structure and preserve the CP03/CP04
source-schema and conservation contracts.

Document the bounded threat model.

Do not claim resistance to an arbitrary trusted in-process
administrator with direct unrestricted SQLite access.

# 7. C04-R2 — REAL RECONCILIATION, NOT SELF-DECLARED ACTIVATION

classify_activation currently accepts a record claiming:

reconciled_current_authority_applied

while the restored database still retains divergent older
authority state.

The function performs classification, not application.

Do not activate stale authority solely because the record's
digests and wording match.

Choose a safe bounded implementation:

A. Keep divergent restored authority pending until actual
   approved current-state reconciliation has been performed
   and verified.

Or:

B. Implement a narrowly scoped fixture reconciliation that
   atomically applies authoritative current revocation state,
   verifies identity and complete relevant authority digests,
   conserves protected history and proves actual access refusal.

Production reconciliation policy remains unapproved.

Option A is acceptable for unresolved production semantics
provided the bounded positive reconciliation control is still
demonstrated safely through actual verified equal/current
authority or an explicitly approved fixture-only mechanism.

Do not fabricate production authorization.

For a divergent stale backup:

- A self-declared reconciliation record is insufficient.
- Matching record strings do not prove state application.
- Revoked users cannot become authorized.
- Revoked grants and inactive principals cannot become active.
- The authority gate must not rely on a cached decision.
- Reconciliation failure leaves the subject quarantined.
- Current-authority comparisons must use a coherent snapshot.

For a valid positive case:

- Use actual current authority.
- Verify the protected operation, not only activation status.
- Confirm that current revoked principals remain denied.
- Preserve independent authorized principals' permitted access.
- Clearly label the fixture-only status.

# 8. F02/F03 APPLICABILITY REVIEW

Independent source inspection also found that
classify_activation returns NOT_APPLICABLE for families other
than cp02_candidate_fixture, although authority inventories
exist for F02 and F03.

Review this finite applicability issue.

Do not interpret NOT_APPLICABLE as authorization to use
restored F02 device credentials, sessions, grants or F03
command authority as current.

For restored F02/F03 subjects:

- Preserve all backed-up revocation and operation history.
- Explicitly distinguish structural restore from authority use.
- Exercise applicable existing authority seams where safely
  supported by the candidate.
- Do not claim current device/session authority without
  authoritative reconciliation.
- If actual integration requires F04/F05 or shared ownership
  changes, keep activation unsupported and document the exact
  integration prerequisite.

No new shared authority implementation is authorized.

# 9. FINITE REGRESSION AND CAUSAL CONTROLS

Add discriminating regression tests for:

1. Pending restored subject denies actual protected reads.
2. Pending restored subject denies actual protected mutations.
3. Gate survives close/reopen.
4. No caller-controlled activation bypass.
5. Self-declared divergent reconciliation cannot activate.
6. Revocation after backup remains enforced.
7. Missing or contradictory reconciliation fails closed.
8. Valid bounded reconciliation allows an independently
   permitted principal.
9. Revoked principal remains denied after valid reconciliation.
10. Audit outcomes match actual decisions.
11. Source, backup and immutable history remain conserved.
12. Ordinary CP02 behavior remains unchanged.

Use exact applicable denial classes.
Unexpected runtime or programming exceptions cannot count
as successful security refusal.

Add genuine causal controls targeting at least:

- removal of the common restored-authority gate;
- acceptance of divergent stale authority through a
  self-declared reconciliation record.

For each mutant:

pristine discriminating test passes;
single actual enforcement weakening;
same test detects the weakening;
unrelated errors are separately classified;
fresh pristine extraction passes;
mutant never committed.

Review the existing CP04 causal campaign so it measures
actual protected behavior, not merely activation labels.

Preserve historical tests and evidence.

Run affected tests and the full P5 lane.

Publish the coherent finite correction increment.

If the mandatory security correction fails, stop and report
the exact blocker. Do not claim CP05 acceptance.

If it passes, proceed directly to Part B.

# PART B — CP05 FINAL REGRESSION AND BOUNDED HANDOFF

# 10. FINAL SCOPE FREEZE

This checkpoint closes the planned isolated P5 development
package.

Do not invent a CP06 or reopen accepted work without a
material correctness, security or evidence defect.

No new unrelated features.

Freeze the final executable subject after mandatory correction.

Record exact:

commit;
tree;
parent;
script subtree;
test subtree;
protected source identities.

All subsequent docs-only publication must preserve the
tested executable source.

# 11. ORIGINAL REQUIREMENT CLOSURE MATRIX

Use the exact durable control baseline.

P5-T01: Authenticated permitted user.
P5-T02: Unauthenticated and default deny.
P5-T03: Cross-tenant object and list isolation.
P5-T04: Nested farm/plot/crop/device mismatch.
P5-T05: Revocation during operation and after restart.
P5-T06: Role escalation and forged actor refusal.
P5-T07: Device principal versus human principal confusion.
P5-T08: Constraint and transaction rollback.
P5-T09: Representative nonempty migration.
P5-T10: WAL-consistent backup/restore and corrupt input rejection.
P5-T11: Historical audit and pagination scope.
P5-T12: Causal authorization and constraint mutations.

For every original control report separately:

existing source capability;
existing actual test evidence;
new P5 actual test evidence;
bounded candidate verification;
production/integrated verification;
remaining gaps;
external authoritative decision dependencies.

Do not mark actual human authentication as verified using
a fixture principal.
Do not mark production migration or restore as approved
using disposable databases.
Do not describe unresolved external acceptance conditions
as completed.

All mandatory independent P5 deliverables must be present.

# 12. A6 AND EXISTING GOVERNING TESTS

Preserve:

A6_INT_01=OPEN_BLOCKING_APPLICABLE_REUSE
B23_SPECIFIC_NEGATIVE_CAUSE=NOT_ESTABLISHED

Preserve all A6-G01..G17, A6-D01..D10 and the original
seven strict reconciliation predicates.

Verify applicable actual CP01-CP05 artifact populations.

Do not globally close A5/A6.

Review the accepted A6 executable and evidence.

Run applicable existing governing A6/storage/API/contract
tests on the final subject where supported by the bounded
environment.

Preserve the known existing regression:

tests/test_m3_e_vent_cp03cb_review.py::
test_b_r3_concurrent_store_initialization_is_safe_and_preserves_history

Do not hide or fix this shared-path issue inside P5.
Record its known baseline/current comparison, exact source
identity and available raw failure evidence.
If raw receipts are unavailable, label that limitation.
It remains a General Central integration obligation.

# 13. FINAL EXECUTABLE REGRESSION

On the exact frozen executable subject execute:

1. Explicit full P5 collection.
2. Full P5 lane test execution.
3. Final CP01 runner.
4. Final CP02 runner.
5. Final CP03 runner.
6. Final CP04 runner.
7. Finite CP04 correction regression and causal controls.
8. Applicable focused existing governing suites.
9. Applicable A6 reconciliation.
10. Requirement crosswalk validation.
11. Scope and manifest verification.

Use actual existing command interfaces and correct paths.
Do not invent runner flags.

Capture:

commands;
interpreter and dependency identities;
collection inventories;
node IDs;
exit codes;
JUnit;
actual raw or sanitized logs;
failure and retry receipts;
unrun tests and precise reasons;
causal mutation detection/restoration evidence.

Do not count historical tests as newly executed tests.
Do not combine dedicated and full-lane counts into an
inflated total when they overlap.
Do not silently skip or exclude mandatory failures.
External/runtime prerequisites must remain explicit.

# 14. INTEGRATION AND CONSUMER HANDOFF

Review all P5 proposed interfaces against actual pinned:

P2 Flutter handoff;
P4 embedded identity contract;
A6 storage/auth feasibility;
F01/F02/F03 governing contracts;
existing P6/P7/G02 dependency proposals where available.

Read-only access to other lanes is authorized.
Do not change their branches or documents.

Provide a clear adoption sequence for General Central.

At minimum include:

- exact reusable P5 modules and entry points;
- actual fixture-only boundaries;
- migration ordering and preconditions;
- backup and rollback strategy;
- restore quarantine and authority reconciliation;
- trusted human/device principal separation;
- membership, grant and revocation policy;
- historical access and pagination semantics;
- current versus proposed DTO/API interfaces;
- applicable A6 predicates;
- unresolved owner decisions;
- F04/F05 integration prerequisites;
- runtime qualification requirements;
- exact unapplied shared-path patch proposals where safe.

If an exact shared patch cannot safely be derived before F05,
identify the affected source paths, functions, required delta,
unresolved decision and acceptance test.
Do not invent a speculative patch.
Do not apply shared changes.
Do not make an unapproved production role, password hashing,
token/session, storage engine, retention, RPO/RTO, or
deployment decision.

# 15. FINAL CENTRAL HANDOFF FILE

Create:

docs/M3/parallel/P5-storage-auth/FINAL_CENTRAL_HANDOFF.md

This is the authoritative self-contained P5 final handoff.
General Central must be able to review the package without
reading the Arena conversation.

Include:

A. Executive engineering disposition.

B. Repository and exact source identities:
   official and execution refs;
   initial base;
   all checkpoint entry and tested executable commits;
   correction subjects;
   final executable tree;
   publication identities.

C. CP01-CP05 deliverable inventory.

D. Complete original P5-T01..T12 evidence matrix.

E. A6 strict adoption and unresolved authoritative decisions.

F. Architecture and reusable module inventory.

G. Actual test commands, counts, exits and evidence paths.

H. Negative, causal, restart, concurrency and conservation
   controls.

I. Actual failures, retries and unrun tests.

J. Runtime identity and qualification boundaries.

K. Migration, backup, restore and rollback behavior.

L. Restore authority gate correction and independently
   reproduced original defect.

M. P2/P4 compatibility and P6/P7/G02 interface proposals.

N. Shared-path adoption proposals and required Central
   integration order.

O. Security limitations and external dependencies.

P. Exact bounded acceptance scope requested.

Q. Open integrated G01, F04/F05 and production obligations.

R. No merge, no production deployment and no physical
   operation attestations.

S. Manifest location, SHA256 and publication verification.

Avoid circular references.
Record the exact final executable identity in the handoff.
A publication receipt committed later may reference its
verified predecessor; it must not falsely claim to contain
its own final commit or hash.
Return the actual final publication identity externally in
the closing report.

# 16. DURABLE FINAL PACKET

Add:

authority/DIRECTIVE_05.md
CP04_TARGETED_CORRECTION_REPORT.md
CP05_FINAL_REGRESSION_REPORT.md
CP05_CENTRAL_ADOPTION_ORDER.md
FINAL_CENTRAL_HANDOFF.md

Evidence:

evidence/CP04-correction/
evidence/CP05/

Maintain all existing authoritative records:

STATUS.md
STATUS.json
SOURCE_INVENTORY.md
REQUIREMENT_MATRIX.json
REQUIREMENT_MATRIX.csv
REQUIREMENT_TO_TEST_CROSSWALK.md
INTERFACE_REGISTER.md
P2_DISCREPANCY_REGISTER.md
PATH_ALLOWLIST.md
PATCH_PROPOSALS.md
A6_ADOPTION_APPLICABILITY_MATRIX.md
CHANGELOG.md
HANDOFF_MANIFEST.json
authority/CHECKPOINT_RESUME.md
RECOVERY.md

Preserve all historical evidence.
Recompute status counts from actual rows.
Do not leave stale CP04/CP05 pending or authorization flags
that contradict the final bounded disposition.
All production, integration and General Central approval
flags must remain false unless separately issued by the
actual authority.

# 17. PUBLICATION AND TOOL-LIMIT SURVIVAL

Persist the finite correction promptly.
Do not leave final work entirely untracked.

Before publication verify:

actual current remote refs;
expected-old identity;
fast-forward ancestry;
complete changed-path scope;
staged, unstaged and untracked paths;
manifest integrity;
evidence hygiene;
protected refs.

Use the existing execution branch.
Advance official ref only through the authorized guarded
fast-forward procedure.
No non-fast-forward outcome is permitted.

If exact expected-old protection is unavailable, preserve
the execution publication and return an adoption packet.
Do not claim atomic compare-and-swap semantics for a plain
push unless actually established.
After final publication authenticate both refs and record
actual HEAD/tree/parent.
Prove any final documentation commits leave the tested
executable subtree unchanged.

If another tool-call limit approaches:
save coherent verified increments;
publish when safely possible;
update CHECKPOINT_RESUME.md;
preserve actual test receipts;
return the exact next executable node and remaining tests.
Do not rely on the sandbox or /tmp surviving.
Do not initiate a new campaign to repeat completed work.

# 18. FINAL DISPOSITION GATE

Use:

READY_FOR_CENTRAL_BOUNDED_ACCEPTANCE

only if all mandatory independent P5 deliverables and applicable
bounded candidate tests pass, including the finite CP04
security correction.

If a mandatory independent requirement is unresolved, use a
truthful PARTIAL or BLOCKED disposition instead.

External production/integration decisions may remain pending
without falsely claiming their acceptance.

Do not claim:

G01_INTEGRATED_ACCEPTANCE;
PROJECT_ACCEPTED;
GENERAL_CENTRAL_APPROVAL;
PRODUCTION_AUTHENTICATION_APPROVED;
PRODUCTION_MIGRATION_APPROVED;
PRODUCTION_RESTORE_APPROVED;
A6_GLOBAL_CLOSURE.

The final P5 candidate is submitted to General Central.

No merge or promotion into any shared branch.

# 19. MANDATORY FINAL RETURN

Return a self-contained final report:

LANE=P5
CHECKPOINT=P5_CP05_FOCUSED_REGRESSION_AND_BOUNDED_HANDOFF
DISPOSITION=
REPOSITORY=
ARENA_SESSION=
OFFICIAL_REF=
EXECUTION_REF=
INITIAL_BASE=
ENTRY_HEAD=
ENTRY_TREE=
ENTRY_PARENT=

ENVIRONMENT_SURVIVED=
REPOSITORY_RECOVERED=
RUNTIME_RECOVERED=

C04_R1_ORIGINAL_REPRODUCTION=
C04_R2_ORIGINAL_REPRODUCTION=
RESTORE_GATE_CORRECTION=
ACTUAL_PROTECTED_OPERATION_REFUSAL=
REOPEN_GATE_PERSISTENCE=
STALE_RECONCILIATION_REFUSAL=
VALID_BOUNDED_RECONCILIATION=
CURRENT_REVOKED_PRINCIPAL_DENIAL=
F02_F03_RESTORE_AUTHORITY_DISPOSITION=
CORRECTION_CAUSAL_RESULTS=

CP01_DISPOSITION=
CP02_DISPOSITION=
CP03_DISPOSITION=
CP04_DISPOSITION=
CP05_DISPOSITION=

P5_T01_TO_T12_STATUS=
A6_ADOPTION_STATUS=
OWNER_DECISIONS_PENDING=
EXTERNAL_INTEGRATION_PENDING=

RUNTIME_CLASS=
ACTUAL_FINAL_TEST_COMMANDS=
FINAL_COLLECTION_COUNTS=
FINAL_TEST_COUNTS=
FINAL_RUNNER_RESULTS=
CAUSAL_CONTROL_RESULTS=
FAILED_OR_UNRUN=
PREEXISTING_VENT_REGRESSION=

FINAL_TESTED_EXECUTABLE_HEAD=
FINAL_TESTED_EXECUTABLE_TREE=
FINAL_TESTED_EXECUTABLE_PARENT=
FINAL_SCRIPT_SUBTREE=
FINAL_TEST_SUBTREE=

FINAL_HANDOFF_PATH=
FINAL_HANDOFF_BYTES=
FINAL_HANDOFF_SHA256=
FINAL_HANDOFF_GIT_BLOB=

MANIFEST_PATH=
MANIFEST_ENTRIES=
MANIFEST_SHA256=
MANIFEST_GIT_BLOB=

TOTAL_CHANGED_FILES=
PATH_ALLOWLIST_RESULT=
PROTECTED_REFS_BEFORE_AFTER=

FINAL_PUBLISHED_HEAD=
FINAL_PUBLISHED_TREE=
FINAL_PUBLISHED_PARENT=
OFFICIAL_REF_FINAL_HEAD=
EXECUTION_REF_FINAL_HEAD=
AUTHENTICATED_READBACK=
WORKTREE_STATUS=

SHARED_ADOPTION_PROPOSAL=
BOUNDED_ACCEPTANCE_REQUESTED=
OPEN_INTEGRATION_OBLIGATIONS=

MERGE_PERFORMED=FALSE
PRODUCTION_APPROVED=FALSE
GENERAL_CENTRAL_APPROVAL=FALSE
G01_INTEGRATED_ACCEPTANCE=FALSE

EXACT_NEXT_ACTION=INDEPENDENT_CENTRAL_FINAL_REVIEW

Return the final handoff document as an actual downloadable
artifact if the platform supports it.

The published GitHub path remains authoritative.
Do not invent an artifact link.

Stop after final publication and return.

BEGIN FINITE CP04 SECURITY CORRECTION.
THEN EXECUTE CP05 IF ALL CORRECTION GATES PASS.

# END DIRECTIVE 05
