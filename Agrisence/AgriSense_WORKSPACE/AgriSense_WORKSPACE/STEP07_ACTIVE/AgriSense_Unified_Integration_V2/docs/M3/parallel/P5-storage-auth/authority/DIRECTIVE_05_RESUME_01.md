# AGRISENSE AI V1 — INDEPENDENT P5 CENTRAL
# DIRECTIVE 05 — CONTINUATION R1
# FINITE RESTORED-AUTHORITY FRESHNESS CORRECTION
# THEN FINAL CP05 REGRESSION AND HANDOFF

REPOSITORY=abdelrahmanmohamedhafez7-droid/Agrisence
ARENA_SESSION=f5cabea4

EXECUTION_BRANCH=arena/f5cabea4-agrisence
OFFICIAL_BRANCH=parallel/p5-g01-storage-auth

INITIAL_BASE=3649cc69e16ecd49d80ca08a0bf806738a1f888f

EXPECTED_EXECUTION_HEAD=fc7817858491df730e820bb7fcf02b4acd9ca614
EXPECTED_EXECUTION_TREE=53f98a8da99f190177ac2779fa458c31f9ed4e0d
EXPECTED_EXECUTION_PARENT=90cfddbd6d862af9dab0260db54ab2d5f6063f1e

EXPECTED_OFFICIAL_HEAD=72f23bf90bee5f4e4ff78526ad5ff6a1535b457b

MANIFEST_ENTRIES=252
MANIFEST_SHA256=1fe39cc7f95778f47ed0510addd1a84d849ad4bccd211f2b8319c254918ee9ce
MANIFEST_GIT_BLOB=a2d68cfe9053c29f920162b0c78664941a4c1a46

CONTROL_BASELINE_SHA256=a4bb9ab19bbe65ec841981e7ba8c17b2ccb80d84c623635cfed485b2a5ad92ab

ACTIVE_ROOT=Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/

CHECKPOINT=P5_CP05_FOCUSED_REGRESSION_AND_BOUNDED_HANDOFF

CP01_BOUNDED_ACCEPTANCE=APPROVED
CP02_BOUNDED_ACCEPTANCE=APPROVED
CP03_BOUNDED_ACCEPTANCE=APPROVED

CP04_CORRECTION=BLOCKED_BY_POST_ACTIVATION_AUTHORITY_FRESHNESS
FINITE_CORRECTION_AUTHORIZED=TRUE
CP05_AUTHORIZATION=CONDITIONAL_ON_FINITE_CORRECTION_PASS

MERGE_AUTHORIZATION=FALSE
PRODUCTION_AUTHORIZATION=FALSE
CENTRAL_INTEGRATION_AUTHORIZATION=FALSE
OWNER_DATABASE_AUTHORIZATION=FALSE
PHYSICAL_OPERATION_AUTHORIZATION=FALSE
NATIVE_RUNTIME_REBUILD_AUTHORIZATION=FALSE

# 0. INDEPENDENT CENTRAL REVIEW

Independent Central reviewed the latest cumulative patch and
performed authenticated GitHub verification.

Verified:

- Execution ref is fc7817858491df730e820bb7fcf02b4acd9ca614.
- Official ref remains 72f23bf90bee5f4e4ff78526ad5ff6a1535b457b.
- Execution ref is ahead by two commits.
- 24 changed files.
- Zero paths outside the authorized write fence.
- 252/252 manifest entries independently match the patch.
- Manifest Git blob matches GitHub.
- Exact reviewed source blobs match GitHub.
- The previous 308-pass result predates the newly added
  failing security regression.

Independent Central additionally executed 16 focused tests
against the extracted candidate:

14 passed.
1 reproduced security failure.
1 unavailable shared-source dependency (iot package absent
from the isolated review extraction).

Independent runtime:

Python 3.13.5
pytest 9.0.2

This independent result is not a replacement for the Arena
bounded development environment or P1 runtime qualification.

The specific failing test was reproduced independently:

tests/parallel/p5_storage_auth/
test_cp04_correction_post_activation.py::
test_current_revocation_after_equal_current_activation_is_enforced

Observed:

Current source after revocation:
DENY_MEMBERSHIP_REVOKED

Restored candidate:
ALLOW with protected data returned.

The blocker is real.

Do not repeat all earlier CP04 correction design exploration.
Continue directly with the finite correction described below.

# 1. RECOVERY AND REENTRY

The Arena sandbox may have disappeared.

Inspect actual repository, remote, execution branch, local
HEAD/tree/parent, staged/unstaged/untracked files, runtime,
disk resources and retained evidence before modification.

The execution and official branches are intentionally different.

Do NOT reset execution to the older official branch.

Recover the exact execution subject at fc781785 if necessary.

If local HEAD is the initial base and cumulative P5 files are
untracked, compare them against authenticated Git objects.

Preserve all valid unpublished changes.

Use a safe separate checkout when required.

Do not blindly reapply cumulative patches.

All source and evidence for this blocked checkpoint are
already published on the execution branch.

No additional owner attachment should be required.

Read:

authority/P5_CONTROL_BASELINE_V1.json
authority/DIRECTIVE_02.md
authority/DIRECTIVE_03.md
authority/DIRECTIVE_04.md
authority/DIRECTIVE_04_RESUME_01.md
authority/DIRECTIVE_05.md
authority/CHECKPOINT_RESUME.md

CP04_TARGETED_CORRECTION_REPORT.md
STATUS.json
HANDOFF_MANIFEST.json

These paths are relative to:

docs/M3/parallel/P5-storage-auth/

Persist this continuation as:

authority/DIRECTIVE_05_RESUME_01.md

Restore /tmp/p5venv if missing, using actual previously
recorded exact dependency pins.

Record actual runtime identities again.

No global installs, shared requirements changes, unapproved
dependency repinning or P1 rebuild.

No new Arena session.
No competing writer.
No destructive reset.
No git clean.
No force push.
No merge.

# 2. WRITE FENCE

Only paths below ACTIVE_ROOT are writable:

docs/M3/parallel/P5-storage-auth/**
scripts/parallel/p5_storage_auth/**
tests/parallel/p5_storage_auth/**

All shared source, IoT, API, production schemas, services,
requirements, other lanes and global test configuration
remain read-only.

Use exclusively disposable synthetic databases and accounts.

No owner database access.
No physical operation.
No production deployment.
No secrets in evidence.

# 3. PRESERVE EXACT BLOCKER EVIDENCE

Existing evidence:

evidence/CP04-correction/01_original_defect_reproduction.txt
evidence/CP04-correction/02_original_defect_receipt.txt
evidence/CP04-correction/03_full_lane_pytest.txt
evidence/CP04-correction/04_post_activation_security_failure.txt

Preserve these historical files byte-for-byte.

Reviewed source identities at fc781785:

cp04_restore_gate.py
GIT_BLOB=c3b5acd961b22f1593aa1ded9ad7f99963d4fcfd

cp04_restore.py
GIT_BLOB=dc855efae4326350a3e18d6e4239a2d0c10c4bfa

cp02_authorization.py
GIT_BLOB=15d7a05d0ff367bc25c3b149c00b0d3b1648a1db

test_cp04_correction_post_activation.py
GIT_BLOB=4e3b96b95852fd5229cab2d0e505d0a1dfd5369d

Run the existing failing test on the exact blocked subject
before correcting it, preserving the actual result.

Do not remove, skip, xfail or weaken this regression.

# 4. ROOT CAUSE AND FINITE DESIGN DECISION

The ACTIVE_EQUALS_CURRENT marker records a successful
historical comparison.

It does not establish ongoing authoritative freshness.

The common gate must not treat this marker alone as sufficient
to authorize a protected operation.

Independent Central selects the conservative bounded design:

- Restore remains quarantined unless supported authoritative
  freshness verification is available.

- Equal-current activation is a conditional fixture state,
  not a permanent authorization grant.

- Every protected operation must verify current authority
  through a trusted fixture binding.

- If current authority diverges, cannot be verified, becomes
  unavailable or is ambiguous, protected access fails closed.

- Do not implement automatic production authority replication,
  distributed synchronization or a second production authority.

- Do not introduce a production authentication architecture.

- Divergent stale authority remains quarantined under the
  previously selected Option A.

This is a finite correction within the existing P5 candidate.

Do not reopen accepted CP01, CP02 or CP03 behavior beyond
the integration seam strictly required by this correction.

# 5. TRUSTED CURRENT-AUTHORITY BINDING

Provide a bounded trusted fixture binding between the restored
subject and its actual current-authority source.

The binding must be established by the controlled trusted
fixture lifecycle, not by an ordinary request.

Do not trust caller-supplied:

database path;
activation Boolean;
role;
actor;
digest;
authority claim;
context field asserting reconciliation.

An arbitrary path supplied to a restore function is not
independent evidence of authoritative current state.

Explicitly preserve same-process trusted-fixture assumptions.

Verify:

- Actual restored-subject identity.
- Actual current-authority source identity.
- Supported database family and schema.
- Source and target are distinct.
- Source is not an unactivated or stale restored copy.
- Source is admissible under the trusted fixture lifecycle.
- Missing or ambiguous binding results in refusal.

Prevent the ordinary protected request interface from
replacing or choosing its authoritative source.

If the bounded binding does not survive process restart,
deny until it is re-established by the trusted fixture
bootstrap and current authority is verified again.

Do not silently recover authority from an untrusted persisted
path or old cached digest.

Do not claim cryptographic production authority or resistance
to arbitrary trusted administrators with raw SQLite access.

# 6. ACTUAL PROTECTED-OPERATION ENFORCEMENT

Integrate current-authority freshness verification at the
common existing supported CP02 operation boundary.

A separate wrapper that ordinary protected operations can
avoid is insufficient.

Preserve the current authorization pipeline and verify:

list;
detail;
download;
export;
nested lookup;
history;
pagination;
update;
delete.

A positive equal-current marker is only a prerequisite.

It must not independently grant access.

Use the actual authoritative membership, principal, grant,
role and resource authority inventory.

The conservative bounded policy may deny the restored subject
when ANY relevant authority divergence is detected.

Do not automatically reconcile divergent authority.

Keep the existing non-disclosing public denial policy.

A denied protected operation must:

return the appropriate typed denial;
return no protected data;
perform no protected domain mutation;
produce a truthful security audit where supported.

Do not report unexpected runtime exceptions as successful
security controls.

# 7. TRANSACTION AND LINEARIZATION POLICY

A fresh digest comparison immediately followed by an unguarded
protected operation is not sufficient.

The authority source could change between the comparison
and the protected operation.

Use a bounded consistency mechanism that:

- obtains a coherent authoritative state;
- prevents a relevant authority write from interleaving
  unsafely with authorization and protected access;
- retains the required protection through actual protected
  data selection or mutation commit;
- releases all resources on success, refusal or error;
- has a documented acquisition and release ordering;
- fails closed if the required protection cannot be obtained.

A suitable isolated SQLite approach may use a trusted
current-source transaction guard held across the relevant
restored-subject operation.

Verify the actual SQLite transaction semantics rather than
assuming a read transaction blocks concurrent revocation
in WAL mode.

Do not introduce cross-database writes that claim atomic
durability without actual proof.

Use deterministic separate-connection synchronization for
the material orderings.

Required:

A. Revocation commits first.

   The restored protected operation must not return data
   or perform an unauthorized mutation.

B. Protected operation legitimately linearizes first.

   The operation may complete under the documented ordering.
   A subsequent operation must observe the revocation and deny.

C. Current authority becomes unavailable.

   Protected access fails closed.

D. Reopen/restart.

   Stale activation alone cannot authorize protected access.

Avoid sleep-only concurrency tests.

Do not claim retroactive cancellation of an already completed
legitimately authorized operation.

# 8. FINITE MANDATORY REGRESSION CONTROLS

Preserve all existing correction tests.

Add or extend a compact discriminating matrix covering:

1. Equal-current trusted fixture permits an authorized
   principal through an actual protected operation.

2. A principal already revoked at restore remains denied.

3. Membership revocation after equal-current activation
   is enforced by the actual restored operation.

4. Role downgrade after activation is enforced.

5. Applicable device-grant or principal state changes
   invalidate stale restored authority.

6. Protected reads and mutations are denied after
   relevant authority divergence.

7. Missing/unavailable current-authority binding refuses.

8. Reopen/restart cannot reuse stale activation.

9. Both deterministic revocation/operation orderings
   follow the documented transaction policy.

10. Ordinary non-restored CP02 fixtures retain their
    accepted behavior.

11. Pending and structural-only restores remain denied
    for unsupported authority use.

12. Denial outcomes and persisted audits correspond,
    with no unauthorized domain mutation.

13. Backup bytes, original source data and required
    immutable history remain conserved.

14. Historical access and pagination revalidate authority
    at each protected operation.

Review all nine existing supported protected entry points.

Use parameterization to keep the campaign finite.

Do not create redundant test populations solely to inflate
the final test count.

# 9. CAUSAL SECURITY VERIFICATION

Preserve all prior causal evidence.

Add genuine bounded causal controls demonstrating that:

- the current-authority freshness check is necessary;
- an activation marker alone is insufficient;
- the protected-operation consistency mechanism is necessary
  where an actual discriminating test is applicable.

Use disposable copies of the frozen executable subject.

Record:

pristine result;
single isolated enforcement change;
actual discriminating result;
unrelated-error classification;
restored pristine result.

Never commit weakened enforcement source.

Do not redefine security failure as success.

# 10. F02/F03 APPLICABILITY

Preserve the existing structural-only restore disposition
for F02/F03 where current authority activation is unsupported.

Do not activate restored device/session/command authority
without the required approved integration.

Retain backed-up immutable history and revocation state.

Document exact remaining shared F04/F05 ownership and
authority integration requirements.

Do not create a new shared authentication or recovery system.

# 11. CORRECTION ACCEPTANCE GATE

The finite correction may pass only when:

- The existing post-activation regression passes.
- All new mandatory freshness controls pass.
- Legitimately permitted equal-current operations pass.
- Revoked or stale authority cannot authorize operations.
- Missing authority fails closed.
- Concurrency ordering is demonstrated.
- Previous restore, migration, isolation and audit controls
  remain valid.
- Relevant causal controls pass.
- No prior mandatory security test is weakened.
- All changed paths remain within scope.

Run the affected tests first.

Once stable, commit the coherent corrected executable.

Preserve actual failures and legitimate retries.

Publish the coherent correction to the execution branch.

Keep the official branch unchanged until the applicable
acceptance and exact guarded publication requirements
are satisfied.

If a mandatory correction remains unresolved, report the
specific blocker and continue all independent documentation
and verification work that remains valid.

Do not falsely declare CP05 accepted.

# 12. COMPLETE CP05 AFTER THE CORRECTION PASSES

If the finite correction gate passes, immediately execute
the already-authorized Directive 05 Part B.

Do not wait for another generic planning approval.

Do not invent CP06.

Freeze the final executable subject.

Execute on that subject:

- full P5 collection;
- full P5 lane regression;
- final CP01 runner;
- final CP02 runner;
- final CP03 runner;
- final CP04 runner;
- finite CP04 correction controls;
- actual causal campaigns;
- applicable focused governing suites;
- applicable A6 reconciliation;
- requirement crosswalk validation;
- manifest and scope verification.

Retain exact commands, node IDs, runtime, exits, JUnit,
actual failures and legitimate retries.

Do not add historical counts to current test results.

The historical 308-pass result cannot be presented as
the final campaign.

Preserve the known pre-existing vent initialization failure.

Do not fix shared paths within this lane.

Maintain:

A6_INT_01=OPEN_BLOCKING_APPLICABLE_REUSE
B23_SPECIFIC_NEGATIVE_CAUSE=NOT_ESTABLISHED

All owner-controlled production decisions remain pending.

# 13. FINAL HANDOFF

Complete the original Directive 05 final deliverables.

Required:

authority/DIRECTIVE_05_RESUME_01.md
CP04_TARGETED_CORRECTION_REPORT.md
CP05_FINAL_REGRESSION_REPORT.md
CP05_CENTRAL_ADOPTION_ORDER.md
FINAL_CENTRAL_HANDOFF.md

Preserve previous evidence.

Add new evidence under:

evidence/CP04-correction/R1/
evidence/CP05/

Update the exact original T01-T12 matrix and all seven
evidence dimensions.

Update the interface register, P2 discrepancies,
P6/P7/G02 dependency records, STATUS, CHANGELOG,
A6 applicability matrix, recovery records and manifest.

Clearly distinguish:

bounded fixture verification;
production authentication;
production migration;
production restore;
integrated G01 acceptance;
remaining General Central obligations.

No production/integrated claims from fixture evidence.

Prepare the self-contained FINAL_CENTRAL_HANDOFF.md
specified in Directive 05 Section 15.

The handoff must be sufficient for General Central to
review the entire lane without reading this conversation.

# 14. SAVE PROGRESS AND AVOID ANOTHER RECOVERY LOSS

The previous execution spent many tool calls repeating
design inspection before implementation.

Do not repeat that pattern.

Use the existing published report, actual source and
finite correction requirements.

Prioritize the failing regression, enforcement correction
and necessary concurrency verification.

Persist coherent increments promptly.

Update CHECKPOINT_RESUME.md with:

exact executable identity;
actual completed tests;
failed tests;
unrun tests;
next executable action;
retained evidence paths.

If the tool-call limit approaches, save and publish safe
coherent increments before starting another campaign.

Do not rely on temporary files surviving.

Verify the manifest after every packet change.

Official publication must be an exact guarded fast-forward.

No non-fast-forward operation is authorized.

If exact expected-old protection is unavailable, preserve
the verified execution publication and return an adoption
packet instead.

Authenticate both refs after publication.

Prove documentation-only commits preserve the tested
executable subtrees.

# 15. FINAL RETURN

Return the complete Directive 05 Section 19 final report.

Additionally report:

POST_ACTIVATION_REGRESSION=
TRUSTED_AUTHORITY_BINDING=
CURRENT_AUTHORITY_FRESHNESS=
SOURCE_UNAVAILABLE_REFUSAL=
RESTART_FRESHNESS_RESULT=
REVOCATION_LINEARIZATION_RESULT=
AUTHORIZED_POSITIVE_CONTROL=
STALE_MUTATION_REFUSAL=
FRESHNESS_CAUSAL_RESULTS=
CP04_FINITE_CORRECTION_DISPOSITION=

Return exact final executable and publication identities.

Provide final manifest SHA256.

Provide FINAL_CENTRAL_HANDOFF.md as an actual downloadable
artifact if supported.

Use READY_FOR_CENTRAL_BOUNDED_ACCEPTANCE only if every
applicable mandatory bounded gate passes.

Otherwise report the actual partial or blocked disposition.

MERGE_PERFORMED=FALSE
PRODUCTION_APPROVED=FALSE
GENERAL_CENTRAL_APPROVAL=FALSE
G01_INTEGRATED_ACCEPTANCE=FALSE

Complete the finite correction and proceed directly to
CP05 final regression and handoff.

No unrelated scope expansion.

BEGIN IMPLEMENTATION NOW.

# END DIRECTIVE 05 CONTINUATION R1
