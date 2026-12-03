# Central coordination packet — R4-R2-R1 executable integration readiness

CHECKPOINT=`CENTRAL_CP01_B_R4_R2_R1_EXECUTABLE_INTEGRATION_READINESS`

## Repository, mapping and candidate identity

REPOSITORY=`abdelrahmanmohamedhafez7-droid/Agrisence`
ORIGIN=`https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git`
ACTUAL_EXECUTION_BRANCH=`arena/b7904c38-agrisence`
ACTUAL_PUBLICATION_BRANCH=`arena/b7904c38-agrisence`
BRANCH_STATUS=`active`
EXPECTED_CENTRAL_BASE=`7729d3090f7365466a96682118d1dae92e4380`
CANDIDATE_HEAD=`2f6c8948eef23ff94b3186d0f4be9f5f5bd3024a`
CANDIDATE_TREE=`142d2cb9c67663937ee976546d1d506f2f411f1a`
CANDIDATE_PARENT=`7729d3090f7365466a96682118d1dae92e4380`
PREVIOUS_CENTRAL_ENTRY=`4add5470374a8ba331b871472ffa8cdcf5ee095a`
PREVIOUS_CONTROL_017_SOURCE_HEAD=`7729d3090f7365466a96682118d1dae92e4380`
PREVIOUS_CONTROL_017_SOURCE_TREE=`f407f08af1f92bd95ff9e83ac2e1bb85897a0aa6`
COMMON_BASELINE=`d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d`
CONTINUATION_RELATION=`7 ahead / 0 behind of previous Central entry at prior confirmation`
PREPARATION_SCOPE=`Authorized R1 subtree only`
R1_SUBTREE=`docs/M3/central_integration/evidence/cp01-b/r4-r2-r1-integration-readiness/`

## Result

FINAL_DISPOSITION=`BLOCKED_WITH_EXACT_IMPLEMENTATION_LIMITATIONS`
READY=`NO`
IMPLEMENTED_IN_AUTHORIZED_SUBTREE=`F01 F02 F03 command preparation F04 compiler proposal F05 A3 proposal F06 host-only substitute orchestration`
ACTUAL_A3_INTEGRATION=`MISSING; frozen A3 remains unchanged; source adoption proposal only`
TRUSTED_CENTRAL_APPROVAL_OBJECT=`ABSENT`
CENTRAL_HMAC_KEY_OR_SIGNING_SERVICE=`NOT_ISSUED`
APPLICATION_AUTHORITY=`NOT_ISSUED`
F04_TRUSTED_FARM_TIMEZONE=`BLOCKED; config/farm_locations.json farms map is empty`
LIVE_LOADER_RESOLUTION=`NOT_MEASURED`
ACTUAL_A3_APPLICATION_STAGE=`NOT_RUN`
EXACT_REMAINING_LIMITATIONS=`No Central source-adoption approval or signing authority; no actual A3 launcher/assignment/store/pytest integration; no trusted farm timezone; no native runtime/live-loader proof; no actual A3-bound app stage.`

## Executed host-only evidence

HOST_ONLY_UNITTESTS=`13 passed / 0 failed`
HOST_ONLY_CONNECTED_SUBPROCESS_STAGES=`4 passed: candidate, measurement, control, summary`
HOST_ONLY_CAUSAL_FAILURE_INJECTIONS=`7/7 fail closed: candidate, measurement, control, summary, malformed output, timeout, missing observation`
HOST_ONLY_SQLITE_GUARD=`PASS; actual stdlib audit hook allowed assigned temporary DB and in-memory DB; blocked external path`
HOST_ONLY_NATIVE_FIXTURE_MEASUREMENT=`PASS; actual disposable regular files and symlinks, synthetic bytes; not runtime evidence`
HOST_ONLY_CANDIDATE_GIT_OBSERVATION=`PASS; child independently observed exact candidate HEAD/tree`
HOST_ONLY_CONTROL_EVIDENCE_HASH=`8db89bcfc44e72cb8494e18e949fdcc591b9c02f76614399137ae810ff073984`
HOST_ONLY_NATIVE_FIXTURE_MAP_SHA256=`ed16514335f5e471d9cd0ae403148a0cb8f6037b8fd55ba8cddd8ae8f92850d0`
HOST_ONLY_EVIDENCE=`execution/host-only-orchestration.json; execution/host-controls-unittest.txt`

These are fixed host substitutes only. They prove neither native-runtime qualification, actual production database isolation, application semantics, nor future approval. Failure injections are tests of fail-closed controls, not evidence that corresponding production stages were run.

## Source execution attribution and post-publication reconciliation

SOURCE_EXECUTION_COMMAND=`PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.. python -m unittest -v test_host_controls test_sqlite_guard_host`
SOURCE_EXECUTION_HEAD=`2f6c8948eef23ff94b3186d0f4be9f5f5bd3024a` (committed repository base only)
SOURCE_EXECUTION_TREE=`142d2cb9c67663937ee976546d1d506f2f411f1a` (committed repository base only)
R1_SOURCES_COMMITTED_AT_EXECUTION=`NO; all R1 files were untracked worktree files`
COMMITTED_CANDIDATE_EXECUTION_CLAIM=`NOT MADE`
HOST_LOG_SHA256=`8db89bcfc44e72cb8494e18e949fdcc591b9c02f76614399137ae810ff073984`

The final host-only run completed before publication. The following are the exact post-run hashes of the unchanged source bytes used; after that run no implementation/test source was changed. The report `execution/host-only-orchestration.json` contains this same table and explicitly marks execution as uncommitted. After publication, verify each R1 blob's extracted bytes against these hashes; that proves byte identity with the executed worktree sources, not execution from the commit.

| Source | SHA-256 | Execution status |
|---|---|---|
| `r1prep/__init__.py` | `dd0bc791fd27972456cea691d1d7194824dd0cace93fcf54cdaaf5bed2514f4d` | untracked at execution |
| `r1prep/qualification.py` | `7141d14a9b08fe070b3df4955763bd77f89416c5663a6bf2b4d859c66e87fa8c` | untracked at execution |
| `r1prep/linkage.py` | `2235f743df3f181e11376a88cbb6a3126c02cfd71e17f32cd18cf71b5d760903` | untracked at execution |
| `r1prep/authority.py` | `7b301f141deeee8be8cd137b8d072c1dd5e56a5aa002a92e9a9d03e7e911dc74` | untracked at execution |
| `r1prep/diagnostics.py` | `8876c14c3092bed20155f1cc08bd35b8f0beb7bcb873426087e7ee60fc7da9ff` | untracked at execution |
| `r1prep/orchestration.py` | `e7a16ff2cd9e22eaf538c4d71b6fdee0abecab97d3dd1e59a36266100c6e49be` | untracked at execution |
| `tests/test_host_controls.py` | `3a68ecd6e63d4cf8e42db051721d503b221651dc31d2d05835ff67694aa17b49` | untracked at execution |
| `tests/test_sqlite_guard_host.py` | `6c23036cbf406e5eb7a54f196bd69bcf826ef78e1bc5381b042a08fee7ce128c` | untracked at execution |
| `scripts/f02_b3_2_runtime/database_isolation.py` | `8a4f07714e3aa161ea34f8b657c64083c3560b1bcfcd626f8df95035ee1ad5c7` | tracked at candidate HEAD |

## F01–F06 disposition

F01=`Implemented host controls: distinct pinned files/native bytes/historical comparison/candidate identity; real disposable-file causal cases passed`
F02=`Implemented attempt_root/runtime contract; root/marker substitution, ownership/mode, symlink target, escape and loop checks passed; live-loader gate remains future`
F03=`11 archive pins, 4 recipe pins, build-tools versions/freeze and exact future acquisition/verification/dispatch commands prepared; downloads/build not executed`
F04=`BLOCKED; source signatures and nine failed node IDs retained; actual farm timezone unavailable; no app probes`
F05=`Reviewable proposal with exact source blob IDs, hashes, proposed-delta hashes and ordering; zero A3 edits; stdlib SQLite audit guard exercised in subprocess`
F06=`Connected real subprocess host-only substitute path passed and seven failure injections failed closed; app/runtime modes disabled`

## Preserved historical outcomes and independent status fields

HISTORICAL_S3_COLLECTED=`3795`
HISTORICAL_S3_PASSED=`3778`
HISTORICAL_S3_FAILED=`17`
HISTORICAL_S3_PYTEST_EXIT=`1`
HISTORICAL_COMPOSED_VERIFIER=`FAIL`
HISTORICAL_S3_RELABELED=`NO`
HISTORICAL_FAILURE_CLASSIFICATION=`9 behavioral/accounting, 7 harness/isolation, 1 runtime-assumption mismatch; unresolved/preliminary as preserved`
FULL_REGRESSION=`NOT_RUN`
ADDITIONAL_APPLICATION_TESTS=`0`
APPLICATION_IMPORTS=`0`
APPLICATION_PROBES=`0`
APPLICATION_DATABASE_OPERATIONS=`0`
RUNTIME_RECONSTRUCTIONS=`0`
RUNTIME_DOWNLOADS=`0`
RUNTIME_BUILDS=`0`
A3_APPLICATION_INVOCATIONS=`0`
FROZEN_A3_SOURCE_EDITS=`0`
BACKEND_OR_PRODUCTION_SOURCE_EDITS=`0`
PRIOR_EVIDENCE_REWRITES=`0`
SCIENTIFIC_ARTIFACT_MODIFICATIONS=`0`
OWNER_LOCAL_RUN=`NOT_ISSUED`
MERGE=`NOT_ISSUED`
DEPLOYMENT=`NOT_ISSUED`
MIGRATION=`NOT_ISSUED`
PHYSICAL_ACTUATION=`NOT_ISSUED`
S5=`NOT_ISSUED`

## Preservation and manifest checks

PREVIOUS_R4_PREPARATION_ENTRIES=`140`
PREVIOUS_R4_PREPARATION_MANIFEST_SHA256=`22a9d0a6456e0019fffa8f6de1dc88c252a89d292ead13437dbe9b560a510fb9`
PREVIOUS_R4_PREPARATION_MANIFEST_VERIFICATION=`PASS 140/140`
PREVIOUS_CONTROLS_RETAINED=`17`
R1_PACKAGE_MANIFEST=`PACKAGE-SHA256-MANIFEST.txt`
R1_PACKAGE_MANIFEST_VERIFICATION=`PASS 21/21 payload entries; manifest self-excluded by design; digest recorded in final response`
OUT_OF_SCOPE_PATHS=`0`
PROTECTED_126_PATHS=`PRESERVED; no source edits`
SOURCE_PAYLOAD_24_FILES=`PRESERVED`
FROZEN_A3=`PRESERVED; unchanged`
CANONICAL_PROOF_TESTS=`PRESERVED; not run`

## Publication and independent remote reconciliation

PRESERVATION_RESULT=`PASS; additive, normal push; preservation-only scope`
INITIAL_PRESERVATION_COMMIT=`7a7e6e6822bd644d3aee8de7666848e1ea4558da`
INITIAL_PRESERVATION_TREE=`b6fd1a4c4c78f66b6f547022a6fd749135fd94f6`
INITIAL_PRESERVATION_PARENT=`2f6c8948eef23ff94b3186d0f4be9f5f5bd3024a`
INITIAL_PUSH=`PASS; normal non-force push only to refs/heads/arena/b7904c38-agrisence`
REMOTE_FETCH_RECONCILIATION=`PASS; fetched remote target commit/tree/parent and verified complete 22-path delta`
CHANGED_PATHS=`22; every path exclusively under the authorized R1 subtree`
R1_MANIFEST=`PASS 21/21 payload entries; manifest SHA-256 72a935705937fa078ce15ae4d8bac5e6526ab55d71e369bd67fbab7f44889af6; manifest excludes itself`
POST_PUBLICATION_EXECUTED_SOURCE_HASHES=`PASS; all eight R1 source/test blobs equal their post-run hashes; host log hash matches orchestration report; identity does not imply execution from committed candidate`
FROZEN_REFERENCE_INTEGRITY=`PASS; A1-A6, previous Central, canonical Central, and immutable A7 references all match`
WORKTREE_AFTER_INITIAL_PUSH=`CLEAN`
ADDITIONAL_RUNTIME_OR_APPLICATION_EXECUTIONS_FOR_PRESERVATION=`0`
READINESS=`BLOCKED_WITH_EXACT_IMPLEMENTATION_LIMITATIONS; application verification NOT_ESTABLISHED`

The actual remote target after the initial push was commit `7a7e6e6822bd644d3aee8de7666848e1ea4558da`, tree `b6fd1a4c4c78f66b6f547022a6fd749135fd94f6`, parent `2f6c8948eef23ff94b3186d0f4be9f5f5bd3024a`. Independent `git fetch`/remote-ref inspection confirmed it exactly. Frozen ref verification included A1-A6 refs `arena/33eb9825-agrisence`, `arena/39adb68d-agrisence`, `arena/797cdd6a-agrisence`, `arena/ab4efc72-agrisence`, `arena/eb780cb6-agrisence`; previous Central `arena/d047b5b9-agrisence`; canonical Central `parallel/central-integration`; and immutable A7 `parallel/a7-secure-transport`, all at their preserved expected identities. No A7 moving source was used.

The preservation operation performed one commit and one normal, non-force push; no branch switch, merge, deployment, runtime reconstruction, application-mode execution, key issuance, or full regression. Host-only tests were not rerun during publication. This packet’s publication summary records the completed initial preservation and independent verification; its own final content and package manifest are then committed as a same-subtree coordination update, followed by a second normal push and independent remote/worktree check. The final coordination update does not alter any implementation/test sources or the recorded host execution attribution.
