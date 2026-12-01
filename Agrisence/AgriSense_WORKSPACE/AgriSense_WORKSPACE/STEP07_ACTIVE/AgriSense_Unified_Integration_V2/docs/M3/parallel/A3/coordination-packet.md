# A3 — Coordination Packet (A3-CP01-R2)

```
LANE=A3
CHECKPOINT=A3_CP01_R2_FINAL_INDEPENDENT_REVIEW

BASE_SHA=d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d
APPROVED_BRANCH=arena/eb780cb6-agrisence
R2_STARTING_HEAD=23566a3684c2ce058dae47c72f3010adc21a46bd

ACTUAL_LOCAL_BRANCH=arena/eb780cb6-agrisence
ACTUAL_LOCAL_HEAD=c41657bda0b4a71b4e25022982a78b8dd908a0d1 (tested executable) + this evidence commit
ACTUAL_REMOTE_HEAD=the commit that contains this packet, on refs/heads/arena/eb780cb6-agrisence
                  (verified with git ls-remote + GitHub branches API immediately before and after the push;
                   SHA reported in the completion message)
FINAL_REMOTE_TREE=tree of that commit (verified remotely; the tested executable's tree is 405590445682e948fd8ebc7db04cb0bc5d16e17d)
WORKTREE_STATUS=clean; nothing staged, unstaged, untracked or ignored-but-unpublished under the A3 trees

INCORRECT_BRANCH=arena/eb780cb6-agrisense
INCORRECT_BRANCH_EXPECTED_HEAD=f27007e37a91555530d006f1c78f50c3e5657d0b
INCORRECT_BRANCH_ACTUAL_HEAD=f27007e37a91555530d006f1c78f50c3e5657d0b
INCORRECT_BRANCH_PRESERVED=YES (no push, no fast-forward, no merge, no rebase, no deletion, no rewrite)
BRANCH_DISCREPANCY_EXPLANATION=two publication channels: session-level publication under the session reference name
  arena/eb780cb6-agrisence (carried the history up to 23566a3) and this lane's manual `git push` commands spelled
  arena/eb780cb6-agrisense (created/advanced the second ref, two doc-only commits ahead: 3b6e2cf, f27007e3;
  only coordination-packet.md and evidence-manifest.sha256; EXECUTABLE_DIFFERENCE=NONE reproduced).
  Per-ref update instants/actors are not recoverable (no push-event history: gh api /events returns 0; no
  server-side reflog; pre-reset local repository destroyed by the sandbox reset). Stated as inferred from
  reproducible facts; no intent or misconduct asserted.

TESTED_EXECUTABLE=c41657bda0b4a71b4e25022982a78b8dd908a0d1
TESTED_TREE=405590445682e948fd8ebc7db04cb0bc5d16e17d
EVIDENCE_HEAD=the commit that contains this packet (reported in the completion message)

A3_F01=ACCEPTED_RETAINED
A3_F02=ACCEPTED_RETAINED
A3_F03_STARTUP_PREVENTION=ACCEPTED_RETAINED
A3_F03_SERVER_PROCESS_ATTESTATION=RESOLVED — record written by the serving process itself before it can answer
  HTTP, derived from the imported api.app and its own store connection; parent re-derives every predicate;
  17 causal partitions all rejected/accepted as required
A3_F04=ACCEPTED_BOUNDED_RETAINED
A3_F05=ACCEPTED_RETAINED
A3_F06=RESOLVED_WITH_DOCUMENTED_HISTORICAL_LIMITATION

INITIAL_SERVER_PID=32780
INITIAL_SERVER_DB_ATTESTATION=VALID (ok=True). PHASE=INITIAL, RUN_ID=d4ad30ef41a4432598486703395f9824,
  ASSIGNMENT_ID=a3-d4ad30ef-iyu60zy8, INTERPRETER=…/runtime/venv/bin/python, PYTHON_VERSION=3.12.12,
  STARTUP_SUPPRESSION=SUPPRESSED_OK, STARTUP_GATE PASS, DB_ENV_NAME=AGRISENSE_DB_PATH,
  DB_ENV_VALUE=APP_DB_PATH=STORE_DB_PATH=EXPECTED_DISPOSABLE_DB=<assignment>/state.sqlite3,
  FORBIDDEN_DB_VARIABLE_ABSENT=True, PRAGMA_MAIN=[0,'main','<assignment>/state.sqlite3'],
  DATABASE_FILE_IDENTITY dev=65024 ino=1575347 size=151552,
  MANDATORY_SERVER_SAFETY gate=PASS tripwire=EMPTY startup=PASS launch=SUPPRESSED_OK db_agreement=PASS
  forbidden_variable=ABSENT verdict=PASS
RESTART_SERVER_PID=32786
RESTART_SERVER_DB_ATTESTATION=VALID (ok=True). PHASE=CONTROLLED_RESTART, same run/assignment/interpreter/DB,
  same DATABASE_FILE_IDENTITY dev=65024 ino=1575347, same MANDATORY_SERVER_SAFETY (verdict=PASS)
DISTINCT_ACTUAL_SERVER_PIDS=YES (32780 != 32786)
SERVER_PARENT_VALIDATION=PASS for both phases (presence, schema, completeness, PID, phase, run, assignment,
  interpreter, version, gate, suppression, safety, tripwire, env name/value, forbidden variable, app/store/
  expected agreement, PRAGMA list+main, file identity dev+ino)
SERVER_CAUSAL_CONTROLS=17/17 PASS (missing, malformed, incomplete x2, PID, run, assignment, phase,
  app/store/PRAGMA x3, forbidden variable, safety, gate, tripwire, file identity, positive);
  aggregate suite 89/89 PASS

SUPPORTED_DURABLE_APPLICATION_OPERATION=POST /api/v1/irrigation/confirmed-dose (trusted-adapter header) then
  GET /api/v1/irrigation/state?crop&medium&moisture_method&local_datetime — from tests/test_api_persistence.py
INITIAL_APPLICATION_RESPONSE=HTTP 200 (confirmed dose recorded)
NONEMPTY_RECORD_CREATED=YES, event_id=a3-r2-confirmed-dose-d4ad30ef41a4432598486703395f9824,
  crop=tomato medium=peat_perlite moisture_method=capacitive_calibrated scope farm=None plot=None
PERSISTED_RECORD_IDENTITY=daily_used_ml=150.0, cycle_used_ml=150.0, last_dose_ml=150.0,
  prev_moisture_vwc_pct=28.0
NONEMPTY_RECORD_RETRIEVED_AFTER_RESTART=YES (HTTP 200 through the same application contract)
RESTART_RETRIEVAL_RESPONSE=daily_used_ml=150.0, cycle_used_ml=150.0, last_dose_ml=150.0,
  prev_moisture_vwc_pct=28.0
RECORD_IDENTITY_AND_VALUES_MATCH=YES (before vs after restart)
SAME_DATABASE_FILE_IDENTITY=YES (dev=65024 ino=1575347 in both attestations; restart probe same_file_identity=True)
CONTROLLED_RESTART_AUTHORIZATION=UNCHANGED (single-use token naming that exact disposable file; no widening)
NORMAL_SERVER_SHUTDOWN=TERMINATED for both phases (exit -15)
PHYSICAL_AUTHORITY=NONE (loopback only, private disposable DB, synthetic measured-dose observation,
  no hardware, no actuation, no production data, no external service)

RUNTIME_REUSED=NO (the runtime did not exist at R2 entry)
RUNTIME_REBUILT=YES_WITH_THE_UNMODIFIED_COMMITTED_RECIPE (authorised after the blocker report)
RUNTIME_PREFLIGHT=LOCAL_RUNTIME_PREFLIGHT=PASS
PACKAGE_FREEZE=PASS (123 entries, 75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597,
  byte-identical to the committed baseline)
PIP_CHECK=PASS (exit 0)
RUNTIME_IDENTITIES=CPython 3.12.12 / SQLite 3.50.4 / OpenSSL 3.0.20 / zlib 1.3.1 / GLVND 1.6.0 /
  torch 2.11.0+cu130 / torchvision 0.26.0+cu130 / tensorflow 2.20.0 / cv2 5.1.0 (all identical);
  .pth bytes 2638ce9e…f5d224 identical to the pinned baseline

R1_REGRESSION_EXECUTABLE=30eba22772b9aa792f28ad3cd7b0ce26421bdf1c
R1_FULL_REGRESSION=6196_PASSED_1_SKIPPED_1_WARNING
R1_A3_CONTROLS=71_OF_71_PASS

R2_EXECUTABLE_CHANGE_SCOPE=SERVER_SPECIFIC_ONLY (a3_launch server branch, a3_serve, controls; the launch flow,
  pytest dispatch, gate, bootstrap, guard, pytest plugin, .pth baseline, a3_run and a3_infer are byte-identical)
COMMON_PYTEST_BOUNDARY_CHANGED=NO
FULL_REGRESSION_DISPOSITION=RETAIN_ACCEPTED_R1_RESULT_WITH_FOCUSED_R2_VERIFICATION
R2_FOCUSED_VERIFICATION=PASS (89/89 controls; initial startup; parent-validated attestation; durable write;
  controlled restart; second attestation; retrieval; nonempty state; both shutdowns)
R2_CHILD_EXIT=0
R2_POST_STATE=PASS (mandatory_safety gate=PASS tripwire=EMPTY startup=PASS launch=SUPPRESSED_OK)
R2_OVERALL_EXIT=0
FULL_SUITE_RERUN=NOT_PERFORMED (no common-boundary change; no R2 test execution is claimed)

PROTECTED_INTEGRITY=PASS (26/26 scientific artifacts, 6/6 registered components match=True, V3 46d4a1d4… and
  V4 61d2ec02… frozen, registries d40a6374…/293a9628…, requirements and both freezes unchanged, shared runtime
  scripts same four blobs, owner inventory and Rule2 artifacts unchanged, default DB + sidecars ABSENT)
PATH_OWNERSHIP=PASS (only docs/M3/parallel/A3/** and scripts/f02_b3_2_runtime/parallel_a3/**; .gitignore,
  application, tests, registries, requirements and shared runtime scripts untouched)
REMOTE_MANIFEST_ENTRIES=verified remotely after the evidence push (see the verification record)
REMOTE_MANIFEST_COMPLETENESS=COMPLETE (0 missing, 0 tree files unlisted)
REMOTE_MANIFEST_BYTE_VERIFICATION=ALL_MATCH (every entry re-hashed from the remote object store, never a local
  sha256sum -c alone)

HISTORICAL_EVIDENCE_PRESERVED=YES (CP01 and R1 evidence untouched, including the R1 zero-row-count backend run
  and its 422 irrigation probe; the two documented lost R1 generator-attempt logs are not reconstructed)
ENVIRONMENT_PROVENANCE_LIMITATIONS=carried unchanged (FRESH_ISOLATED_E2B_DEBIAN_12_X86_64_SANDBOX,
  IMAGE_CONTENT_DIGEST=UNAVAILABLE, PHYSICAL_HOST_ATTESTATION=UNAVAILABLE,
  GENERAL_WINDOWS_LINUX_PORTABILITY=NOT_ESTABLISHED, FIXED_PRIVATE_TMPDIR=ACCEPTED_WITHIN_ISOLATED_SANDBOX_SCOPE)
SHARED_CHANGE_REQUESTS=NONE_RAISED
REMAINING_MATERIAL_BLOCKERS=None for A3 scope; the sandbox reset that destroyed the runtime is recorded as a
  historical limitation, and the runtime's own provenance remains "reconstructed in-sandbox from pinned
  archives", not a vendor-signed distribution
READY_FOR_FINAL_CENTRAL_ACCEPTANCE=YES (pending independent A3 review and central acceptance)

A3_FINAL_ACCEPTANCE=PENDING_INDEPENDENT_AND_CENTRAL_REVIEW
FINAL_COMBINED_RELEASE_RETEST=PENDING
RT02=NOT CLOSED BY A3
M3_B_RUNTIME_EXCEPTION_001=NOT CLOSED BY A3
R12_STRICT_COMPLETION_AUDIT=UNTOUCHED (historically attributed)
```

## Evidence map

| Claim | Artifact |
|---|---|
| Entry identities, both refs, divergence, F06 facts | `evidence/r2/entry-gate.txt` |
| Sandbox reset, 82-file survivor reconciliation, fast-forward recovery | `evidence/r2/workspace-reset-and-survivors.txt` |
| Runtime absence at R2 entry | `evidence/r2/runtime-absence-probe.txt` |
| Runtime rebuild: 11 archives, batches, identity, freeze, linkage, preflight, `.pth` | `evidence/r2/runtime-rebuild-r2.txt` |
| Serving-process attestations (both phases) | `evidence/r2/server-attestations/*.json` |
| Initial start, probes, durable write, restart, retrieval, shutdown, persistence | `evidence/r2/backend-restart-r2.json`, `evidence/r2/logs/serve-r2-final.log` |
| 89-control suite, R2 partitions | `evidence/r2/control-suite-r2.json`, `evidence/r2/logs/controls-r2-final.log` |
| R1→R2 executable scope | `evidence/r2/executable-difference.txt` |
| Protected integrity before/after | `evidence/r2/integrity-r2-before.txt`, `evidence/r2/integrity-r2-after.txt` |
| Literal commands and exits | `evidence/r2/execution-commands.txt` |
| Per-item reasoning | `r2-findings-resolution.md`; R2-P1 blocker history in `r2-identity-and-blocker.md` |

## Boundaries honoured

* Only `docs/M3/parallel/A3/**` and `scripts/f02_b3_2_runtime/parallel_a3/**` were written.
* No application, test, requirement, registry, scientific artifact, shared runtime script,
  `.gitignore`, historical evidence, A1/A2/A4 path or V3/V4 document was modified.
* No PR, merge, reset, force-push, history rewrite, migration, deployment or actuation; no
  new remote branch; nothing published to the incorrect branch.
* The R1 results remain attributed to `30eba22` and are not presented as R2 executions.
