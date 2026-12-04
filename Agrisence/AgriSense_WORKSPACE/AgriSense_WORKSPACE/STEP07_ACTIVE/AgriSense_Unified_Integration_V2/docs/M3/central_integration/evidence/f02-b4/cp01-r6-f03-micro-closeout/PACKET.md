# F03 micro-closeout — packet

CHECKPOINT: CENTRAL_F03_ATTESTATION_MICRO_CLOSEOUT

ENTRY_HEAD: 9d707eb33df818fd8aab3614cf2076d34cf8f1e8
ENTRY_TREE: 5b1288487b25b171c7d26d640c065a105d04ecf3
ACTUAL_REMOTE_ENTRY_HEAD: 9d707eb33df818fd8aab3614cf2076d34cf8f1e8 (git ls-remote, matched entry)

RUNTIME_SURVIVAL: SURVIVED — 5/5 paths present ($WORKTREE, $F02B4_SOURCE, $A3/runtime, $R_RUNTIME, incident store)
RUNTIME_RECOVERY_COUNT: 0 — no recovery performed or needed
LIVE_PRE_FREEZE_MATCH: MATCH 123 entries / 75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597
LIVE_POST_FREEZE_MATCH: MATCH (re-measured after the 121 run, B4 110 and v04 140 — identical digest)
NATIVE_QUALIFICATION: CPython 3.12.12 / SQLite 3.50.4 / OpenSSL 3.0.20 / zlib 1.3.1 / GLVND 1.6.0; pip check clean; pytest-timeout absent

B4_SOURCE_FREEZE_VERIFICATION: PASS — git blobs at the executed candidate, not filesystem hashes
  iot/f02_ingest.py        8d42790ced6b202bf4705d02aaa2d951c66239d1
  iot/f02_b23_executor.py  0e5c803facfc721f442f9ce03438d8a3cf6f5197

F03_CREATING_CONNECTION_REMOVED_FROM_FINAL_PATH: PASS
  attest_application() now raises DatabaseIdentityError. The three callers that
  reached it (plugin session finish, bootstrap finally, launcher-script branch) no
  longer call it. Verified by AST target resolution over the finish chain: zero
  creating operations. The only connect left touches a disposable scratch copy; the
  only open is O_RDONLY with no O_CREAT.

F03_ACTUAL_INITIAL_APPLICATION_ATTESTATION: PASS
  Captured at the legitimate initialization boundary. In pytest that is
  pytest_configure, immediately after the real `import api.app`. Evidence from a
  normal run: captured_at=initialization-boundary, app_module=api.app, matches=True.

F03_FINAL_NON_CREATING_CERTIFICATION: PASS
  Final certification publishes the captured agreement. It never imports. When a
  workload published no application, the child declares application_imported=False
  and the parent records an explicit waiver (script/raw) or refuses (pytest).

F03_ACTUAL_DESCRIPTOR_CONTENT_BINDING: PASS
  source=retained-descriptor-pread. Header, size, dev/ino and nlink come from
  pread/fstat on the descriptor retained BEFORE the workload.

F03_COHERENT_WAL_JOURNAL_DISPOSITION: PASS
  Structural checks run on an isolated disposable byte-copy, not on the live path.
  Measured contrast (probes/wal_probe.py, log controls/f03.wal-probe.log):
    live DB with uncheckpointed committed WAL, writer still open
    isolated copy sees 500 rows; immutable=1 on the live path reports
    OperationalError: no such table: t
  i.e. the R6 structural view could not see committed data at all.

F03_ORIGINAL_FILE_NON_MODIFICATION: PASS
  Main-file sha256 before == after; size and identity unchanged.
F03_SIDECAR_NON_MODIFICATION: PASS
  -wal sha256 before == after (b083932c… both sides); -shm/-journal state unchanged.
  No checkpoint, recovery, repair or alteration was applied to any original.

MISSING_DATABASE_REMAINS_ABSENT: PASS
  Deleted target -> exit 5, target still absent after certification.
MISSING_POST_STATE_ZERO_CHILD_EXIT_REFUSAL: PASS
  Child exits 0 and writes no post-state -> child_status=0, enclosing exit 5,
  reason POST_STATE_MISSING. R6 only established this with child status 3.
FAILED_HANDSHAKE_REFUSAL: PASS
  Workload replaces the object with a valid database -> child 0, exit 5,
  violations ASSIGNED_DB_UNLINKED_DURING_WORKLOAD + ASSIGNED_DB_REPLACED_AFTER_WORKLOAD.
RETAINED_DESCRIPTOR_RELEASE: PASS — released exactly once on success and on refusal
  (closed_fd=3, released=True, fd_leaked=False in both cases).
VALID_REPLACEMENT_REFUSAL: PASS — a valid substitute is still refused on identity.

ACTUAL_A3_AFFECTED_CONTROLS: a3_controls.py + _r1 + _r2 (121), plus a3_probe.py
ACTUAL_A3_RESULTS: 121/121 PASS, exit 0 (controls/f03.a3-121.log, .suite.json)

SCRIPT_MODE_COMPATIBILITY: PASS — real script workload, content retained-descriptor-pread,
  pages=2, exit 0, with an explicit no-application disposition. Requiring the
  attestation in script mode refuses (exit 5) instead of creating.
SERVER_MODE_QUALIFICATION: NOT CLAIMED — R6 verified the synthetic validator partition only.
  No live server was started here; source editing is not server execution.

EXECUTED_CANDIDATE_HEAD: 4cf42f52c40ac531b6a1232947673a7c0c67e20b
EXECUTED_CANDIDATE_TREE: 07e6ba19a6ba4b61900f21d840adfce813ecee43
B4_COLLECTED: 110  B4_PASSED: 110  B4_FAILED: 0  B4_SKIPPED: 0  B4_DESELECTED: 0
  (single run, previous exact selector, after publication; JUnit executions/b4-110.junit.xml)

RETAINED_R6_B12_B23_EVIDENCE: RETAINED, not re-run (288 / 146)
RETAINED_R6_B3_EVIDENCE: RETAINED, not re-run (146)
RETAINED_R6_V04_EVIDENCE: RETAINED, not re-run (7)
AFFECTED_ADDITIONAL_REGRESSION_IF_REQUIRED: YES — tests/test_f02_b3_2_s2*.py 140 tests,
  140 passed, 0 failed/error/skipped (executions/v04-7.*). Run because the certification
  semantics changed for every script-mode child, which is a direct dependency.

ACTUAL_JUNIT: executions/b4-110.junit.xml, executions/v04-7.junit.xml
ACTUAL_PROCESS_EXITS: 121 controls 0; B4 110 → 0; v04 140 → 0; each finite control as listed above
ACTUAL_MANDATORY_POST_STATE: PASS on every successful run; each refusal names its reason
ACTUAL_RUNTIME_QUALIFICATION: unchanged, re-measured post-run

INCIDENT_RESIDUE_DISPOSITION: preserved, unmodified — 151552 bytes,
  c03dbcc3fbc276b1081f1f369ff5a91fb805971d1d6b86cd3bc0502478a6c134
PROTECTED_REFERENCES: unchanged — A7 d57dfd05, duplicate 91ff1cf3, prev-central bca1ad5a

COMMITTED_MANIFEST_VERIFICATION: see MANIFEST.json + verify.sh (fresh-clone verification)
PUBLISHED_HEAD: 4cf42f52c40ac531b6a1232947673a7c0c67e20b
PUBLISHED_TREE: 0c332bf25d6c5238f742138c695ca4b439eb6edb
ACTUAL_REMOTE_HEAD: f7f0b4f83db029bdbb65e4bed8481ddff484434f
FINAL_WORKTREE_STATUS: clean, 0 changes
REMAINING_CONCRETE_BLOCKERS: none for F03
B4_FINAL_ACCEPTANCE_RECOMMENDATION: B4_FINAL_ACCEPTANCE_RECOMMENDED — the creating
  operations are off the final path, the content claim matches the bytes it measures,
  the WAL disposition is proven rather than assumed, and the zero-child-exit refusal
  now exists. B4 source is unchanged at the accepted identities.
STATUS: F03_COMPLETE / B4_FINAL_CERTIFICATION_RECOMMENDED
