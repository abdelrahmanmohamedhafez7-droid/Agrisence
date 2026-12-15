# Directive 04 — Recovery and Exact Continuation (RESUME 01)

This file records, in durable repository form, the operative content of
**Directive 04 — Recovery and Exact Continuation After Tool-Call Limit and
Possible Sandbox Loss**, received in Arena session `f5cabea4` on 2026-12-15.
It is an operating record, not a byte-for-byte reproduction; binding identities
are exact.

- Repository: `abdelrahmanmohamedhafez7-droid/Agrisence`
- Official branch: `parallel/p5-g01-storage-auth`
- Execution branch: `arena/f5cabea4-agrisence`
- Initial base: `3649cc69e16ecd49d80ca08a0bf806738a1f888f`
- Checkpoint: `P5_CP04_BACKUP_RESTORE_HISTORY_AND_AUDIT`
- LAST_VERIFIED_REMOTE_HEAD: `aa043b904ff5821ee6fb8fe30856edecd276d8e2`
- LAST_VERIFIED_REMOTE_TREE: `b448b376646225e5689f1faeca597ceb2bbccdad`
- LAST_VERIFIED_REMOTE_PARENT: `a83a5fcbdb99ce7a02f02fcfebd5d63ad0605e76`
- CORRECTED_CP03_EXECUTABLE: `7ea1a98c578033982e84122e323b7dd9593faf51`
- CORRECTED_CP03_TREE: `b4a9bab2d74e032932e78a944ab8f63fc852968b`
- PUBLISHED_MANIFEST_ENTRIES: 200
- PUBLISHED_MANIFEST_SHA256: `03a8f5671304aa1da1af0c30b5d50b79994faa06efaa0da61fb49fec4c949cda`
- PUBLISHED_MANIFEST_GIT_BLOB: `1bd2aa429c4dbb42ca4ef834375e0ba485c59696`
- CONTROL_BASELINE_SHA256: `a4bb9ab19bbe65ec841981e7ba8c17b2ccb80d84c623635cfed485b2a5ad92ab`
- CP03_CORRECTION_PUBLICATION=VERIFIED
- CP04_CONTINUATION_AUTHORIZED=TRUE
- CP05_AUTHORIZATION=FALSE
- MERGE_AUTHORIZATION=FALSE; CENTRAL_INTEGRATION_AUTHORIZATION=FALSE;
  PRODUCTION_AUTHORIZATION=FALSE; OWNER_DATABASE_AUTHORIZATION=FALSE;
  PHYSICAL_OPERATION_AUTHORIZATION=FALSE; NATIVE_RUNTIME_REBUILD_AUTHORIZATION=FALSE

## §0 Recovery context

The previous Arena turn stopped at the tool-call limit; several hours elapsed.
Independent Central authenticated both refs at `aa043b90…`, verified the
cumulative owner-provided patch (207 files; 201 published within the P5 delta;
200/200 manifest entries match), and generated a separate six-file recovery
patch (`P5_CP04_unpublished_recovery_only.patch`, 174359 bytes, sha256
`a15dc85cd21113f1d081128d2660fa206c949533e689ae3405330f95170675f4`) containing
the six unpublished CP04 executable modules. The published CP03 correction
evidence reports 252/252 passed. CP04 is NOT complete; resume CP04, do not
repeat CP01–CP03.

## §1–§4 Reentry and conditional recovery procedure

Read-only reentry first: remote URL, branch, HEAD/tree/parent, authenticated
refs, staged/unstaged/untracked paths, surviving CP04 modules, evidence,
interpreter and resources. Verify remote state rather than trusting historical
values. Preserve valid local work; no destructive reset, no git clean, no
force push, no branch replacement, no new session, no merge.

Recovery artifact conditions:
- `P5_CP04_unpublished_recovery_only.patch` (attached as `.txt` unchanged),
  EXPECTED_BYTES=174359, EXPECTED_SHA256=`a15dc85c…` — NOT the cumulative patch.
- Six module hashes (relative to ACTIVE_ROOT):
  - `scripts/parallel/p5_storage_auth/cp04_a6_adoption.py` sha256 `06152fab…`
  - `scripts/parallel/p5_storage_auth/cp04_backup.py` sha256 `e255d189…`
  - `scripts/parallel/p5_storage_auth/cp04_backup_controls.py` sha256 `317793ef…`
  - `scripts/parallel/p5_storage_auth/cp04_history.py` sha256 `911b6e08…`
  - `scripts/parallel/p5_storage_auth/cp04_interface.py` sha256 `56794ca4…`
  - `scripts/parallel/p5_storage_auth/cp04_restore.py` sha256 `032f0cc8…`

CASE A (local environment survived): inventory, compare against artifact,
preserve newer valid local changes, do not reapply the patch; resume from the
latest coherent execution point. CASE B (lost): recover the exact authenticated
branch, verify base, verify/apply only the six-file increment in a disposable
checkout, preserve a recovery receipt, never apply the cumulative 207-file
patch. CASE C (partial): restore only genuinely missing files. CASE D
(artifact unavailable): continue from surviving verified source; report exact
missing files.

## §5 Development environment recovery

Recreate the bounded disposable venv only from repo-pinned dependencies;
record actual OS/arch, Python path/version, SQLite/OpenSSL, dependency versions,
resources. No global pip install, no requirements/lockfile change, no P1 rebuild
claim. Historical observed identity: Debian 12 x86_64, CPython 3.11.2,
SQLite 3.40.1, OpenSSL 3.0.20, pytest 9.2.0, rfc8785 0.1.4, venv `/tmp/p5venv`.

## §6 Write fence

`docs/M3/parallel/P5-storage-auth/**`, `scripts/parallel/p5_storage_auth/**`,
`tests/parallel/p5_storage_auth/**` only. Everything shared is read-only.

## §7 Save recovered work promptly

Verify source identity/syntax/scope/hygiene before persisting; label untested
increments explicitly as unqualified; publish a coherent scoped increment to
the bound execution branch with guarded fast-forward; advance the official
branch only with the expected-old guard. Record exact source hashes, local
commit/tree, authenticated remote identity.

## §8 Resume CP04 implementation

Complete: representative nonempty backup subjects; committed-uncheckpointed WAL
snapshot controls; uncommitted-transaction exclusion; managed F02 lease-boundary
preservation; exact manifest validation; isolated nonempty restore and logical
conservation; corruption/truncation/wrong-subject refusal; exact source/candidate
schema and immutable-history checks; stale-backup revocation and authority
activation gates; missing/contradictory reconciliation refusal; historical scope,
identity and pagination controls; genuine causal weakening campaigns; applicable
actual A6 reconciliation; dedicated CP04 tests and runner; full current P5
regression; source-pinned adoption proposals; durable evidence and final
publication packet.

## §9 Critical restore invariants

Artifact integrity checked before restore acceptance; manifest digests never
treated as production authenticity; exact schema checks not bypassable by
same-name objects; failed restore leaves no apparently accepted target; existing
targets never overwritten; source and backup artifacts unchanged; symlink and
hardlink substitutions refused; uncommitted WAL content excluded; revoked
credentials/memberships stay revoked; stale snapshots cannot silently become
current authority; all restored authority consumers respect the activation gate;
missing/contradictory current authority evidence fails closed; history queries
preserve original tenant/resource identity; pagination revalidates current
authorization; audit outcomes correspond to returned decisions. Do not accept a
status-flag-only activation test when an executable enforcement seam exists.
Preserve fixture-only trust assumptions.

## §10 Test execution

Focused smoke first, then full dedicated CP04 controls and causal tests; do not
modify shared conftest. Run dedicated CP04 collection/execution, full P5 lane
collection/execution, focused existing storage/backup/history tests, CP04 causal
campaign, actual A6 reconciliation, manifest/scope verification. Test the final
frozen executable commit; retain failures/commands/exit codes/JUnit; do not
reuse the historical 252-pass result as new CP04 evidence; do not manufacture
lost evidence. The pre-existing vent initialization regression remains open.

## §11–§12 A6 and durable checkpoint

Keep A6_INT_01=OPEN_BLOCKING_APPLICABLE_REUSE and
B23_SPECIFIC_NEGATIVE_CAUSE=NOT_ESTABLISHED; reconcile actual CP04 artifact
populations; no global A5/A6 closure, no production auth/restore claim, no G01
acceptance. Update `authority/CHECKPOINT_RESUME.md`; persist coherent
increments frequently; do not rely on /tmp or running processes surviving.

## §13–§14 Final CP04 publication and mandatory return

Required docs: `CP04_BACKUP_RESTORE_ARCHITECTURE.md`,
`CP04_BACKUP_MANIFEST_CONTRACT.md`, `CP04_WAL_SNAPSHOT_POLICY.md`,
`CP04_RESTORE_AND_REVOCATION_POLICY.md`, `CP04_HISTORY_AND_AUDIT_MATRIX.md`,
`CP04_CENTRAL_ADOPTION_PROPOSAL.md`, `CP04_FINAL_REPORT.md`; maintain
requirement matrix, interface register, STATUS files, A6 matrix, changelog,
handoff manifest, resume instructions; evidence `evidence/CP04/`. Do not commit
backup database bytes, runtime dirs, secrets or personal data. Verify manifest
entries and control baseline; full changed-path scope; guarded expected-old
publication; authenticated readback of both refs; prove final docs-only commits
preserve the tested executable subtree. Return the complete §25 report plus
recovery fields. If CP04 complete, stop for independent Central review.
EXACT_NEXT_CP=P5_CP05_FOCUSED_REGRESSION_AND_BOUNDED_HANDOFF (do not begin
without authorization).
