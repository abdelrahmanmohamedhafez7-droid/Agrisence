# CENTRAL_CP01_B_R4_S3_CAUSAL_RESOLUTION — continuation checkpoint

## Identity and preservation

REPOSITORY=`abdelrahmanmohamedhafez7-droid/Agrisence`
ORIGIN=`https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git`
ACTUAL_EXECUTION_BRANCH=`arena/b7904c38-agrisence`
ACTUAL_PUBLICATION_BRANCH=`arena/b7904c38-agrisence`
ENTRY_HEAD=`74957c013772bc4dea732102a1b170b5f7937ced`
ENTRY_TREE=`da318499f1b55e09d9402af74cd02ac2d3dd6a53`
ENTRY_PARENT=`bca1ad5a580492f15c9b2f5df672aeb0fb3bbe0d`
ENTRY_MANIFEST_VERIFICATION=`PASS; 172 SHA256SUMS entries; manifest SHA-256 14bfd5d2e188869e8d8a3d559f0dff280dbde0a9352cdff67ea70e3784189072`
FROZEN_REFERENCE_INTEGRITY=`PASS; A1-A6, canonical Central, A7 immutable source all match requested heads`

The existing `arena-fresh-continuation/` evidence subtree was verified byte-for-byte against its manifest and left unchanged. Its prior failed S3 result remains historical: 3,795 collected, 3,778 passed, 17 failed, pytest exit 1. The exact A1 49-file/3,795-node handoff and source-candidate identity are referenced; A1's own handoff says its execution was NOT_RUN. No historical result is relabeled as fresh.

Initial process inspection found no active pytest/application/R4 process. The prior private attempt/runtime root and checkout are **absent in the current sandbox**: `/home/user/agrisence-cp01b-arena-b7904c38-attempt-002` could not be found. The historical `runtime-survival.json` remains a record that the root/runtime existed at the earlier observation; it does not establish current persistence. No runtime rebuild or replacement was attempted.

## Findings

### R4-A — behavioral/accounting failures

R4_A_BEHAVIORAL_CAUSAL_ANALYSIS=`PARTIALLY_CONFIRMED`
CALENDAR_BOUNDARY_HYPOTHESIS=`PARTIALLY_CONFIRMED`
ACTUAL_ACCOUNTING_AND_TIMEZONE_EVIDENCE=`Strong timing/value correspondence; exact per-operation timestamps, selected trusted farm timezone, and database rows are not present in the preserved artifacts, so the nine individual causes are not certified.`

The preserved R16 fixture helper uses `now - 1600s` for the initial operation; its first confirmation is `now - 1513s`; the second operation/policy is `now - 1100s`; and the second confirmation is `now - 1091s`. R17's reverse-order fixture confirms the 0.1 mL operation at `now - 1591s` and 148 mL operation at `now - 1013s`. The child post-state was timestamped `2026-12-03T00:20:51Z`, with 103.013 s child duration. JUnit cumulative test durations place the nine tests approximately around `00:19:54–00:19:59Z`; this is an estimate, not a per-test wall clock. Under UTC/default timezone, the 148 mL confirmation falls on the prior calendar day while the 0.1 mL confirmation is on the evaluation date. That predicts daily usage 0.1 mL (or 148.0 mL in reverse insertion order), matching the observed 0.1 vs 148.1 accounting, 0.9 vs 0.8 dose, 5.1 vs 153.1 exact sum, and 0.2 vs 148.2 reservation replacement failures.

The trusted resolver is `PumpSimulation._timezone(farm) -> trusted_farm_timezone(farm) or store.trusted_tz`; the store defaults to UTC if no trusted farm location is configured. The child environment did not preserve an attestation of `AGRISENCE_FARM_LOCATIONS`, its configuration digest, or the effective farm timezone. The excluded SQLite files also mean actual persisted confirmation rows could not be inspected. Therefore this is a strong partial causal explanation, not confirmation that all nine share a proven cause. Individual node dispositions and estimates are in `causal-analysis.json`.

A deterministic proposal is preserved at `proposals/deterministic-fixture-time.patch` (9 exact fixture-time replacements across the four affected source test files; proposed time `2026-06-02T12:00:00Z`). Assertions and test population are unchanged. Original and proposed file hashes are in `proposals/deterministic-fixture-time-identities.json`. `git apply --check --unidiff-zero` and `patch --dry-run` both pass; no source patch was applied. This patch is **proposal-only**; Central approval is required before any accepted proof-source change. Existing explicit Cairo-midnight coverage remains unchanged. `calendar_reference_controls.py` passed same-day, UTC-boundary, timezone-conversion, and exact-fraction arithmetic reference controls. These are standard-library reference calculations, not an application/database reproduction.

### R4-B — seven database-isolation failures

R4_B_DATABASE_ISOLATION_COMPOSITION=`CAUSES_ESTABLISHED_STATICALLY; CORRECTIVE_RUNTIME_COMPOSITION_NOT_EXECUTED`
ACTUAL_PLUGIN_ACTIVATION=`Historical run activated A3's a3_pytest_plugin; no evidence shows pytest_db_isolation activated.`
ACTUAL_CHILD_ISOLATION_ATTESTATIONS=`A3 app/store/environment/PRAGMA paths agree and the A3 mandatory gate passed. This does not attest the separate database_isolation SQLite audit hook.`

The exact causes are recorded per node in `causal-analysis.json`: the first three child probes fail before their intended assertions because `database_isolation` is not importable from the A3 launch's constrained `sys.path` (and broad `PYTHONPATH` injection is deliberately suppressed); three direct helper-dependent tests encounter absent `AGRISENSE_ISOLATION_*` assignment/report/root configuration; and the raw-writable-fixture test sees no exception because the SQLite audit plugin/hook was not activated. These are harness activation/import/configuration failures, not evidence of production database behavior.

No adapter was activated in the current checkpoint. A safe composition must retain A3's assignment as the sole database authority, use the exact same assigned `state.sqlite3`, make helper importability an explicit validated path, keep the report outside A3's constrained assignment contents, and prove activation/order, subprocess import behavior, and the raw-write/outside-root refusal under the qualified runtime. Those runtime-bound checks cannot run because the runtime is absent. No second database authority was introduced.

### R4-C — strict preflight

R4_C_STRICT_PREFLIGHT_COMPATIBILITY=`HISTORICAL-LAYOUT ASSUMPTION IDENTIFIED; CANDIDATE PREFLIGHT NOT EXECUTED`.

The failing strict preflight compares runtime root, HOME, XDG cache, and build-tools paths to the hard-coded A1 `EXPECTED_RUNTIME_ROOT`, and requires `TORCHINDUCTOR_CACHE_DIR` and `TRITON_CACHE_DIR`. Ownership, private-mode, real-path, required-cache, protected-default-DB, and build-tools identity checks are genuine safety concerns; equality to the historical A1 root and exact historical path layout are candidate-specific assumptions. The historical audit main entry point was not run or modified, and no historical path or cache marker was spoofed. A candidate-specific preflight cannot be measured without an actual qualified runtime and fresh R4 authority.

### R4-D — stage exit and composed-verifier propagation

R4_D_STAGE_EXIT_CAUSE=`ESTABLISHED`

The historical `r2_application-stages.sh` has `test "$producer_rc" = 0 && test "$verdict_rc" = 0` followed by an unconditional `printf '0'` stage marker. Under Bash `errexit`, the failing left-hand command in an `&&` list is exempt; it skips the right side but does not stop this function, so a failed producer can be recorded as stage-exit 0. The same pattern is present in later stage blocks. Separately, the outer enclosing runner retained exit 1, demonstrating contradictory status layers.

New Central-owned files under this R4 subtree implement fail-closed component assessment and a candidate-/protocol-bound stage driver. The driver records producer, log, wrapper checker/verdict, child-attestation, verifier process/semantic result, postcondition, stage, and enclosing exits separately; it blocks the verifier after invalid authority, producer/logging, wrapper, or attestation failure; rejects missing/malformed/contradictory evidence; and prevents a later independent success from replacing a failed stage. It imports no project application modules.

- **11 pure protocol controls passed, 0 failed.**
- **8 subprocess-level stage-driver controls passed, 0 failed.** They use only synthetic child processes and control-only authority; no application code or qualified runtime was used.
- **Calendar reference controls passed**; they test date partition arithmetic only, not application persistence.

Control outputs: `stage-protocol-controls.json`, `stage-driver-controls.json`, and `calendar-reference-controls.json`. This is harness-control evidence, not S3 proof-node execution.

## Exact execution and source status

RUNTIME_SURVIVAL=`ABSENT IN CURRENT SANDBOX; historical evidence preserved`
ADDITIONAL_RUNTIME_RECONSTRUCTIONS=`0`
RUNTIME_REENTRY=`BLOCKED; cannot verify the complete native identity or perform safe reentry without the previously qualified runtime`
FRESH_EXECUTION_AUTHORITY=`NOT CREATED; the prior authority is attempt-specific to 9055dcc and cannot be reused`
FOCUSED_EXECUTION_HEAD=`74957c013772bc4dea732102a1b170b5f7937ced` (non-application controls only)
FOCUSED_EXECUTION_TREE=`da318499f1b55e09d9402af74cd02ac2d3dd6a53`
FOCUSED_COLLECTED/PASSED/FAILED/ERRORS/SKIPPED=`NOT APPLICABLE: no pytest collection or application code execution; 19 protocol/driver controls and one reference-control suite passed`
ACTUAL_APPLICATION_PROCESS_EXITS=`NONE`
PROTECTED_STATE_INTEGRITY=`No existing backend source, prior evidence, protected state, or scientific artifact was modified; source-inventory hashes match`
SCIENTIFIC_ARTIFACT_INTEGRITY=`No scientific artifacts modified`

The source proposal changes only the four R16/R17/R18 test files if separately approved. No tracked existing source file was changed here. The new implementation, controls, analysis, and proposal are confined to the authorized `evidence/cp01-b/r4-s3-causal-resolution/` subtree.

## Publication verification

PUBLISHED_HEAD=`f4f6d60d0f4374e9bae661b39affd1a82cb58ce4`
PUBLISHED_TREE=`575b4cc95fb7ceda9fb1b61cb75593ee72031bbd`
PUBLISHED_PARENT=`74957c013772bc4dea732102a1b170b5f7937ced`
ACTUAL_REMOTE_HEAD=`f4f6d60d0f4374e9bae661b39affd1a82cb58ce4`
COMMITTED_PATH_SCOPE=`PASS; 14 new files, all under this R4 evidence subtree`
COMMITTED_MANIFEST_VERIFICATION=`PASS; 13 R4 payload entries; all hashes rechecked after commit`
PRIOR_EVIDENCE_PATHS=`PASS; all 173 paths remain in the unchanged first publication commit and the historical branch remains frozen`

The additive commit was pushed normally (non-force) only to `refs/heads/arena/b7904c38-agrisence`. The branch is clean. The previous Central branch remains at `bca1ad5a580492f15c9b2f5df672aeb0fb3bbe0d`; canonical Central remains at `41db190a46bd7427c0077035df8d13c0ceb34a22`. Frozen A1-A6 and immutable A7 refs were rechecked and unchanged. The R4 subtree passed text-only credential/private-key screening before publication.

REMAINING_BLOCKERS=`Prior qualified runtime and private attempt root are absent; no new private assignment or fresh measured application authority exists. Therefore application/database boundary reproductions, R4-B integrated activation, candidate preflight, and actual stage execution are blocked.`

S3_HISTORICAL_FAILURE=`PRESERVED`
S3_FULL_RERUN=`NOT_RUN`
FULL_REGRESSION=`NOT_RUN`
INTEGRATED_S4_ACCEPTANCE=`NOT_SELF_AUTHORIZED`
S5=`NOT_STARTED`
MERGE=`NOT_AUTHORIZED`
DEPLOYMENT=`NOT_AUTHORIZED`
PROTECTED_DATABASE_MIGRATION=`NOT_AUTHORIZED`
SCIENTIFIC_ARTIFACT_MODIFICATION=`NOT_AUTHORIZED`
PHYSICAL_ACTUATION=`NOT_AUTHORIZED`
OWNER_LOCAL_EXECUTION=`NOT_REQUESTED`
R4_STATUS=`BLOCKED`
