# A3 — Coordination Packet (A3-CP01-R2)

```
LANE=A3
CHECKPOINT=A3_CP01_R2_FINAL_INDEPENDENT_REVIEW

BASE_SHA=d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d
APPROVED_BRANCH=arena/eb780cb6-agrisence
R2_STARTING_HEAD=23566a3684c2ce058dae47c72f3010adc21a46bd

ACTUAL_LOCAL_BRANCH=arena/eb780cb6-agrisence
ACTUAL_LOCAL_HEAD=23566a3684c2ce058dae47c72f3010adc21a46bd at R2-P1 entry, fast-forwarded from the reset baseline d57dfd0;
                    the commit that adds this packet is the new tip and is reported in the R2-P1 completion message
ACTUAL_REMOTE_HEAD=23566a3684c2ce058dae47c72f3010adc21a46bd at R2-P1 entry (verified by git ls-remote and the GitHub branches API)
FINAL_REMOTE_TREE=6ecda73d8a8fbf5d531697395d7a6e50aece0e1c at R2-P1 entry (verified); the R2-P1 packet commit re-trees it
WORKTREE_STATUS=clean on entry after restoration; clean at commit time

INCORRECT_BRANCH=arena/eb780cb6-agrisense
INCORRECT_BRANCH_EXPECTED_HEAD=f27007e37a91555530d006f1c78f50c3e5657d0b
INCORRECT_BRANCH_ACTUAL_HEAD=f27007e37a91555530d006f1c78f50c3e5657d0b
INCORRECT_BRANCH_PRESERVED=YES (untouched: not merged, fast-forwarded, rebased, deleted or rewritten; no new push to it)
BRANCH_DISCREPANCY_EXPLANATION=two publication channels: the session-level publication uses the session reference name
  arena/eb780cb6-agrisence and carried commits up to 23566a3; this lane's manual `git push` commands were spelled
  arena/eb780cb6-agrisense and therefore created/advanced the second ref, which is two documentation-only commits ahead
  (3b6e2cf, f27007e3; only coordination-packet.md and evidence-manifest.sha256; EXECUTABLE_DIFFERENCE=NONE reproduced).
  The per-ref update instant/actor cannot be proven: no push-event history is exposed by the repository
  (gh api /events returns an empty list), no server-side reflog is available, and the pre-reset local repository is gone.
  Stated as inferred from reproducible facts; no intent or misconduct is asserted.

TESTED_EXECUTABLE=NOT_APPLICABLE (no R2 execution occurred — runtime absent; see REMAINING_MATERIAL_BLOCKERS)
TESTED_TREE=NOT_APPLICABLE
EVIDENCE_HEAD=pending: the commit that publishes this packet (reported in the completion message)

A3_F01=ACCEPTED_RETAINED
A3_F02=ACCEPTED_RETAINED
A3_F03_STARTUP_PREVENTION=ACCEPTED_RETAINED
A3_F03_SERVER_PROCESS_ATTESTATION=BLOCKED_MISSING_RUNTIME — implementation point and parent gating specified from source
  (a3_launch.py --mode server after the guarded import; a3_serve.wait_ready must gate on the record, not on HTTP 200);
  NO executable change made, NOT executed
A3_F04=ACCEPTED_BOUNDED_RETAINED
A3_F05=ACCEPTED_RETAINED
A3_F06=CONFIRMED_AND_EXPLAINED_BOUNDED (see above; mechanism inferred, update history unrecoverable)

INITIAL_SERVER_PID=NOT_EXECUTED
INITIAL_SERVER_DB_ATTESTATION=NOT_EXECUTED
RESTART_SERVER_PID=NOT_EXECUTED
RESTART_SERVER_DB_ATTESTATION=NOT_EXECUTED
DISTINCT_ACTUAL_SERVER_PIDS=NOT_EXECUTED
SERVER_PARENT_VALIDATION=NOT_EXECUTED
SERVER_CAUSAL_CONTROLS=NOT_EXECUTED (6 partitions specified: missing, malformed, wrong pid/run/assignment,
  app/store/PRAGMA disagreement, explicit failed safety, valid serving process)

SUPPORTED_DURABLE_APPLICATION_OPERATION=SELECTED_FROM_SOURCE_NOT_EXECUTED
  POST /api/v1/irrigation/confirmed-dose (x-agrisence-trusted-adapter-token) then
  GET /api/v1/irrigation/state?crop&medium&moisture_method&local_datetime;
  fixture: tests/test_api_persistence.py (existing, unmodified)
INITIAL_APPLICATION_RESPONSE=NOT_EXECUTED
NONEMPTY_RECORD_CREATED=NOT_EXECUTED
PERSISTED_RECORD_IDENTITY=NOT_EXECUTED (expected from the fixture: daily_used_ml=150, cycle_used_ml=150,
  last_dose_ml=150, prev_moisture_vwc_pct=28 — expectation, not a result)
NONEMPTY_RECORD_RETRIEVED_AFTER_RESTART=NOT_EXECUTED
RESTART_RETRIEVAL_RESPONSE=NOT_EXECUTED
RECORD_IDENTITY_AND_VALUES_MATCH=NOT_EXECUTED
SAME_DATABASE_FILE_IDENTITY=NOT_RECHECKED (historical R1 value retained as historical evidence only)
CONTROLLED_RESTART_AUTHORIZATION=UNCHANGED (single-use token mechanism untouched)
NORMAL_SERVER_SHUTDOWN=NOT_EXECUTED
PHYSICAL_AUTHORITY=NONE (no hardware, no actuation was performed or is designed into the selected operation)

RUNTIME_REUSED=NO
RUNTIME_REBUILT=NO (recovery cycle not started — assignment requires reporting the blocker first)
RUNTIME_PREFLIGHT=NOT_VERIFIABLE (runtime absent)
PACKAGE_FREEZE=NOT_VERIFIABLE live; the accepted freeze file remains in-repository
  (123 entries, 75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597)
PIP_CHECK=NOT_VERIFIABLE (runtime absent)

R1_REGRESSION_EXECUTABLE=30eba22772b9aa792f28ad3cd7b0ce26421bdf1c
R1_FULL_REGRESSION=6196_PASSED_1_SKIPPED_1_WARNING
R1_A3_CONTROLS=71_OF_71_PASS

R2_EXECUTABLE_CHANGE_SCOPE=NONE (documentation and evidence only)
COMMON_PYTEST_BOUNDARY_CHANGED=NO
FULL_REGRESSION_DISPOSITION=RETAIN_ACCEPTED_R1_RESULT_WITH_FOCUSED_R2_VERIFICATION (unchanged; the focused R2
  verification is deferred with R2-B/R2-C because it requires the runtime)
R2_FOCUSED_VERIFICATION=NOT_EXECUTED
R2_CHILD_EXIT=NOT_APPLICABLE
R2_POST_STATE=NOT_APPLICABLE
R2_OVERALL_EXIT=NOT_APPLICABLE

PROTECTED_INTEGRITY=UNCHANGED_BY_THIS_TURN (no scientific artifact, registry, requirement, shared runtime script,
  application file or test was touched; the runtime needed to recompute the 26/6 identities is absent, so no new
  integrity snapshot is claimed)
PATH_OWNERSHIP=PASS (every changed path is under docs/M3/parallel/A3/**; .gitignore, application, tests, registries,
  requirements and shared runtime scripts untouched)
REMOTE_MANIFEST_ENTRIES=see verification record (regenerated in the R2-P1 evidence commit)
REMOTE_MANIFEST_COMPLETENESS=see verification record
REMOTE_MANIFEST_BYTE_VERIFICATION=see verification record (remote object store, not a local sha256sum -c alone)

HISTORICAL_EVIDENCE_PRESERVED=YES (CP01 and R1 evidence untouched, including the historical 422 irrigation probe and
  the two documented lost generator-attempt logs)
ENVIRONMENT_PROVENANCE_LIMITATIONS=carried unchanged (FRESH_ISOLATED_E2B_DEBIAN_12_X86_64_SANDBOX,
  IMAGE_CONTENT_DIGEST=UNAVAILABLE, PHYSICAL_HOST_ATTESTATION=UNAVAILABLE,
  GENERAL_WINDOWS_LINUX_PORTABILITY=NOT_ESTABLISHED, FIXED_PRIVATE_TMPDIR=ACCEPTED_WITHIN_ISOLATED_SANDBOX_SCOPE)
SHARED_CHANGE_REQUESTS=NONE_RAISED
REMAINING_MATERIAL_BLOCKERS=1 — the A3 runtime (/home/user/agrisence-a3) was removed by the sandbox reset that
  re-cloned the repository at 2026-12-01T21:56:54Z; R2-B and R2-C cannot execute without it; a recovery cycle using
  the verified archive+P yPI recipe (estimated 25-40 min native build plus the 123-package install) is specified in
  r2-identity-and-blocker.md §4.1 and requires authorisation
READY_FOR_FINAL_CENTRAL_ACCEPTANCE=NO (R2-B and R2-C outstanding)

A3_FINAL_ACCEPTANCE=PENDING_INDEPENDENT_AND_CENTRAL_REVIEW
FINAL_COMBINED_RELEASE_RETEST=PENDING
```

## What is in this publication

| File | Content |
|---|---|
| `r2-identity-and-blocker.md` | R2-P1 record: entry gate, workspace reset and survivor reconciliation, R2-A discrepancy explanation and disposition, runtime blocker and recovery plan, read-only preparation for R2-B/R2-C |
| `evidence/r2/entry-gate.txt` | verbatim entry-gate probes (origin, refs, ancestry, divergence, diff, log, API) |
| `evidence/r2/workspace-reset-and-survivors.txt` | reflog evidence of the re-clone, the 82-file survivor audit, and the fast-forward recovery |
| `evidence/r2/runtime-absence-probe.txt` | runtime absence, host toolchain, archive/wheel host reachability, disk, freeze identity |
| `evidence/r2/execution-commands.txt` | every literal command of this turn with observed exits |
| `coordination-packet.md` | this packet |
| `evidence-manifest.sha256` | regenerated complete manifest |

## Standing guarantees for this publication

* Only `docs/M3/parallel/A3/**` was written. No application source, test, requirement,
  registry, scientific artifact, shared runtime script, `.gitignore` or historical evidence
  was modified.
* No push targeted the incorrect ref; no branch was created, merged, rebased, deleted or
  force-pushed; no PR, no migration, no deployment, no actuation.
* No execution result is claimed. The R1 identities remain attributed to
  `30eba22772b9aa792f28ad3cd7b0ce26421bdf1c` and are not presented as R2 executions.
