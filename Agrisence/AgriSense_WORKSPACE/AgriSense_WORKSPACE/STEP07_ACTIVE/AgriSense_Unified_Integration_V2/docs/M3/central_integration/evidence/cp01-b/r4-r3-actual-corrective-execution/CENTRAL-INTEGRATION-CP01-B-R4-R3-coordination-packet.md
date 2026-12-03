# Central coordination packet — R4-R3 actual corrective execution (resumed)

CHECKPOINT=`CENTRAL_CP01_B_R4_R3_BOUNDED_SOURCE_ADOPTION_AND_ACTUAL_EXECUTION`
REPOSITORY=`abdelrahmanmohamedhafez7-droid/Agrisence`
ORIGIN=`https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git`
AUTHORIZED_EXECUTION_BRANCH=`arena/b7904c38-agrisence`
AUTHORIZED_PUBLICATION_TARGET=`refs/heads/arena/b7904c38-agrisence`
LAST_CENTRAL_VERIFIED_HEAD=`09f259658fbf71864a385af0fa6f2604d22c2940`

## Entry and preserved history

ENTRY_HEAD=`09f259658fbf71864a385af0fa6f2604d22c2940`
ENTRY_TREE=`27500e8545de43bc2883e610bd989c5d62110738`
ENTRY_PARENT=`7a7e6e6822bd644d3aee8de7666848e1ea4558da`
ENTRY_MANIFEST_VERIFICATION=`PASS 21/21; e9ded5e7d6007bdcc77ef1d98b4ee00fb407736ee8d9cd5aeb46766be2c01d23`
PREVIOUS_140_ENTRY_MANIFEST=`PASS 140/140; 22a9d0a6456e0019fffa8f6de1dc88c252a89d292ead13437dbe9b560a510fb9`
HISTORICAL_S3=`3795 collected; 3778 passed; 17 failed; pytest exit 1; composed verifier FAIL` (unchanged, not relabelled)
FULL_REGRESSION=`NOT_RUN`
FRESH_S3_RERUN=`NOT_PERFORMED`
S5=`NOT_STARTED`
MERGE=`NOT_AUTHORIZED_AND_NOT_PERFORMED`
DEPLOYMENT=`NOT_AUTHORIZED_AND_NOT_PERFORMED`
FROZEN_BRANCH_MODIFICATION=`NONE`
PROTECTED_DATABASE_MIGRATION=`NONE`
SCIENTIFIC_OR_PROOF_SOURCE_CHANGE=`NONE`
PHYSICAL_ACTUATION=`NONE`

## Published identity

PUBLISHED_HEAD=`609e014e5cc0ab3384c0459c3b099741930d480d`
PUBLISHED_TREE=`528b75a72b23ae5049c0e2b80b1f5c36989f8ea3`
ACTUAL_REMOTE_HEAD=`609e014e5cc0ab3384c0459c3b099741930d480d` (verified with `git ls-remote`; equal to local HEAD)
WORKTREE=`CLEAN` at every gate, build and dispatch boundary
PRIOR_PUBLISHED_CANDIDATE=`25224b0e4810a86561ffa47d8d21f8ff2b9f2ab1` / `fd5c6e2a920dfc7a617609234bc15491627713bb`
COMMITS_ADDED_THIS_RESUMPTION=`6ae279f` (runtime build + qualification evidence), `609e014e` (two candidate-bound corrections)
COMMITTED_MANIFEST_VERIFICATION=`PASS 61/61` (`SHA256SUMS` in this subtree, self-verifying; `EVIDENCE-LEDGER.json` carries per-file hashes)

## Authorized source adoption (unchanged from previous checkpoint)

AUTHORIZED_SOURCE_ADOPTION_INVENTORY=`4 files: scripts/f02_b3_2_runtime/parallel_a3/{a3_run.py,a3_launch.py,a3_pytest_plugin.py} and scripts/f02_b3_2_runtime/database_isolation.py; pytest_db_isolation.py unchanged; a3_db_guard.py untouched`
SOURCE_ADOPTION_DIFF=`source-adoption.diff SHA-256 7e0da653a60f736442d20db88e50ea036957e77d3031595ab224bd5ec6e99f0b`
A3_SAFETY_INVARIANTS=`A3 remains sole allocator; exact assigned state.sqlite3; forbids the misspelled variable; startup suppression, tripwire and pre-import gate unchanged; app/store/PRAGMA attestation intact; report written outside the assignment directory`

## Runtime reconstruction — single authorized allowance, SPENT

ADDITIONAL_RUNTIME_RECONSTRUCTIONS=`0`
RECONSTRUCTION_ALLOWANCE=`SPENT and not re-consumed`
RUNTIME_SURVIVAL=`PRESENT and INTEGRITY-VERIFIED (9.7 GB under the owner-only attempt root)`
RUNTIME_BUILD_EXIT=`0` (`LOCAL_RUNTIME_PREFLIGHT=PASS`)
ATTEMPT_1=`BUILD_EXIT=1, stopped before any compiler ran — attempt-local wrapper still pointed at $ATTEMPT_ROOT/checkout, which does not exist in this layout. Root-caused, corrected, documented; no partial runtime produced.`
ATTEMPT_2=`BUILD_EXIT=0` (same single authorized reconstruction continued)
SOURCE_ARCHIVES=`11/11 verified; ordered content hashes equal to the original 11-row manifest; fetch script SHA-256 105396cb0ecda49273ef37d75ce79c791e5412df4c749388d11c335cba13c49c`
PREBUILD_PIN_VALIDATION=`PASS, reconciled to the actual 10-row command-hash file (SHA-256 fbef3e26b69836c66c89923f619ce96c17d921016104c6b4ba35814502f27fd7); no manifest edited`
ACTUAL_NATIVE_IDENTITY_FREEZE=`9/9 native files hashed and pinned; all ELF64/x86-64 with correct SONAMEs; native hashes unchanged before/after re-entry`
ACTUAL_PACKAGE_FREEZE=`123 entries, SHA-256 75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597 — byte-identical to the approved baseline`
RUNTIME_VERSIONS=`CPython 3.12.12; OpenSSL 3.0.20; SQLite 3.50.4 (source id 2025-07-30 19:33:53 4d8adfb3…); zlib 1.3.1; glvnd 1.6.0; torch 2.11.0+cu130; TF 2.20.0; OpenCV 5.1.0`
ACTUAL_RUNTIME_QUALIFICATION=`PASS — native linkage, suppressed startup, venv prefix + single exact .pth, dependency activation, pip check, exact freeze, glvnd identity, runtime.sh --preflight`
ACTUAL_A3_SAFETY_PREREQUISITES=`PASS — owner-only roots, modes, no symlinks, private attempt layout, TMPDIR contract checked`

### Disclosed template defect in the reviewed qualification recipe

`r2_initial_startup.py` asserted `sys.prefix == <runtime>/venv` **together with `-S`**. That is unsatisfiable on
CPython 3.12.12: `-S` skips site/pyvenv processing, so `sys.prefix` falls back to the base prefix. Verified
empirically with a throwaway venv before any change. Replaced by two probes that together assert strictly more:
a suppression probe (`-S`, recording the observed fallback explicitly) and a site-enabled probe that asserts the
venv prefix, the single exact `.pth`, no user site and no application imports. The repository template is
**unmodified**.

## Fresh measured execution authority

FRESH_MEASURED_EXECUTION_AUTHORITY=`ISSUED for exactly two bounded R4-A cases` (`r4a-same-day`, `r4a-midnight`)
AUTHORITY_SHA256=`14ae99001593bd27746cb4ca510919d63cf1829a0e1c83823a6decefd2a2015f`
AUTHORITY_BINDING=`candidate head+tree, published remote head, protected baseline 126/126 PASS, frozen refs 8/8 PASS, runtime identity, native manifest, 123-entry freeze, default DB and sidecars absent`
EXECUTION_TRUST_BOUNDARY=`fixed internal case allowlist (no caller command tail) + A3 authoritative assignment + trusted outer exit observation + one-use nonce ledger`
NONCE_REPLAY=`PREVENTED — nonce `aaf05515…` is permanently consumed; the same case label cannot be dispatched again`

## Actual application dispatch — attempted once, rejected by the frozen guard

DISPATCH_ATTEMPTS=`1` (`r4a-same-day`)
OUTER_OBSERVED_EXIT=`3`
WRAPPER_EXIT=`3`
CHILD_EXIT=`3`
APPLICATION_IMPORT_REACHED=`NO`
APPLICATION_EXECUTION=`NOT_STARTED`
DATABASE_MUTATION=`NONE_BY_GUARD`
TESTS_COLLECTED=`0`
POST_STATE=`FAIL / POST_STATE_MISSING` (correct: the child never ran to completion)
ACCOUNTING_REPRODUCTION=`NOT_RUN`
A3_COMPOSITION=`NOT_RUN`
CANDIDATE_PREFLIGHT=`PREFLIGHT PASSED; guard rejected at the child's pre-import gate`
ACTUAL_STAGE_EXIT_VERIFICATION=`PARTIAL — outer exit 3 actually observed; no successful stage exists to verify`

The A3 bounded preflight passed in full — candidate bound, native identity re-measured, live freeze equal to the
pin, `pip check` clean, versions correct, nonce consumed atomically, timezone fixture validated. The frozen
pre-import guard then rejected the launch: `A3_DB_GUARD=FAIL, REASON=TARGET_OR_SIDECAR_ALREADY_EXISTS`.

## Remaining blockers (Central decision required)

**D4 — hard contradiction, blocks every bounded case.** The adopted `a3_run.py` pre-creates
`<assignment>/state.sqlite3` (`O_CREAT|O_EXCL`) before launch, and the adopted `database_isolation.py` requires it
to already exist. The frozen `a3_db_guard.py` section H requires the target **and** all sidecars to be **absent**
on first launch. Both cannot hold. The only escape is the controlled-restart token contract, which is reserved
for an A3-owned restart and would be fabricated if produced by hand.

Resolution options, all outside the current authorization:

- **A** authorise `a3_db_guard.py` and accept the A3-owned, owner-only, sidecar-free pre-created file (smallest
  change; edits a file outside the authorized four);
- **B** reverse the pre-creation contract in `a3_run.py` and `database_isolation.py` (both authorized, but
  rewrites the isolation semantics Central reviewed);
- **C** authorise dispatch through the existing controlled-restart contract with an explicit assignment-bound
  token (no source change; converts first launch into a declared restart).

**D3 — TMPDIR contradiction, surfaces as soon as D4 is resolved.** `a3_run.py` binds `A3_TMPDIR` to the literal
`/tmp/a3-tmp`, but it runs with `TMPDIR=<A3>/tmp`, so `tempfile` created `<A3>/tmp/a3-tmp`; `/tmp/a3-tmp` was
never created (verified). `database_isolation.validate_environment` additionally requires `TMPDIR` to be a
private directory **below the isolation root**. A running child therefore cannot satisfy both today.

D1 and D2 (below) are already fixed and published; they are recorded because they were found during this
resumption and had to be corrected before any dispatch was possible.

## Defect register

| ID | Component | Status | Detail |
|---|---|---|---|
| D1 | `a3_run.bounded_r4_preflight` | `FIXED_AND_PUBLISHED` (`609e014e`) | native files were resolved through `attempt_root/a3-runtime/runtime/…`, duplicating the `runtime/` component; corrected to `a3_root / rel`. The preflight could never have passed before this fix. |
| D2 | R3 R4-A test module | `FIXED_AND_PUBLISHED` (`609e014e`) | the module imports reviewed helpers from `<backend>/tests`, absent from the launcher's constrained `sys.path`; added a fail-closed bootstrap that derives the backend root from the measured `sys.path` only. |
| D3 | `a3_run` TMPDIR binding | `CONFIRMED_NOT_FIXED` | see above. |
| D4 | pre-create vs frozen guard | `CONFIRMED_NOT_FIXED` | see above. |

## Integrity, publication and status

PROTECTED_STATE_INTEGRITY=`PASS 126/126 unchanged against the preserved baseline; default DB and sidecars absent`
SCIENTIFIC_ARTIFACT_INTEGRITY=`no changes`
FROZEN_REFERENCE_INTEGRITY=`PASS 8/8 exact refs re-queried live, including immutable A7 `refs/heads/parallel/a7-secure-transport` at `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d`; moving A7 execution ref never queried or consumed`
PUBLICATION=`additive only, to refs/heads/arena/b7904c38-agrisence`
REMAINING_BLOCKERS=`D4 (hard) and D3 (subordinate); both are source-contract decisions reserved to Central`
R4_R3_STATUS=`BLOCKED_WITH_ACTUAL_ENGINEERING_EVIDENCE`

## Honest summary of what this checkpoint does and does not establish

It establishes that the runtime is genuinely reconstructed, live-qualified at the exact pinned identities, and
survives; that the candidate is committed, clean, published and integrity-checked; that a real execution
authority was issued and bound; and that a real dispatch was attempted with its actual non-zero exit captured by
a trusted outer observer. Four integration defects were found this resumption; two were fixed and published,
two require Central's decision because they touch code outside the authorized inventory or Central-reviewed
isolation semantics.

It does **not** establish accounting behavior, midnight-boundary behavior, A3 isolation composition, candidate
preflight results, or successful stage exits — because no application code has been imported yet. Nothing here
should be read as a PASS for R4-A through R4-D. The single authorized reconstruction was spent on a runtime that
is intact and reusable; finishing the R4 work needs only the D3/D4 decision, not another build.
