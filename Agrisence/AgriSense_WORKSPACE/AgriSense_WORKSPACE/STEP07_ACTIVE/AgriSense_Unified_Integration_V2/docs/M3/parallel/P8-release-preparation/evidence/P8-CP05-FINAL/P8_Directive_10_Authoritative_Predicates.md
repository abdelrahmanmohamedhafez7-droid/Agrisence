# DIRECTIVE 10 — AUTHORITATIVE FINAL ACCEPTANCE PREDICATES

This restores the exact mandatory acceptance predicates from Directive 10, Section 10. It supersedes truncated copies of this predicate specification, not any broader scope restrictions.

DIRECTIVE=10
CHECKPOINT=P8_FINAL_CLOSEOUT
REPOSITORY=abdelrahmanmohamedhafez7-droid/Agrisence
ARENA_SESSION=21be6054
EXECUTION_REF=refs/heads/arena/21be6054-agrisence
OFFICIAL_REF=refs/heads/parallel/p8-m5-release-preparation
ORIGINAL_DIRECTIVE_10_ENTRY_HEAD=e01edbd7de927e13286c5a7b3eb094ceae62bb1e
EXPECTED_OFFICIAL_HEAD=629ea02f6af32b5ebeeaf288c84c258a7fed4a95

Preserve any verified progress already completed under Directive 10. Do not reset to the original entry commit or restart completed work.

## EXACT 19 MANDATORY PREDICATES

### 01. F01_CANONICAL_HANDOFF_MANIFEST

PASS only when HANDOFF_MANIFEST.json is the canonical current manifest covering the complete final authorized candidate, with explicit justified self-reference exclusions. Preserve historical manifests.

### 02. F02_CANONICAL_CURRENT_TEST_INVENTORY

PASS only when SOURCE_INVENTORY.json contains every actual current unique test node, including the accepted 127 nodes, eight original CP04 controls and all new controls. Reconcile source pins and preserve justified exclusions.

### 03. F03_G01_AUTHORITY_CORRECTED

PASS only when G01 correctly represents durable repository/storage, users, roles, memberships, farms, plots, crop sessions, ownership, grants, authenticated scope, tenant isolation, IDOR/revocation, transactions, relational constraints, migrations, rollback, nonempty restore and applicable A6 reconciliation.

### 04. F03_M5_01_05_EXACT_COVERAGE

PASS only when the structured qualification matrix contains five individually identifiable requirements:

- M5-01: Reproducible clean installation and exact runtime/artifact identity.
- M5-02: Approved deployment preparation, security, backup/restore and operations.
- M5-03: Integrated journeys, simulation, fault/restart, modularity and test evidence.
- M5-04: Complete engineering and academic documentation.
- M5-05: Exact release candidate manifest and independent/owner acceptance.

All future unexecuted requirements must remain explicitly pending.

### 05. F03_EXTERNAL_GATE_TRACEABILITY

PASS only when the final qualification matrix explicitly covers G01–G06, J1–J6, MOD-01–MOD-12, applicable A5 obligations, A6_INT_01_STRICT_RECONCILIATION_BEFORE_REUSE, outstanding F03 A06 and connected lifecycle, F04/F05, P1/RT02, M4, Gate SW, Gate FULL, integrated regression, real models, Flutter, firmware, staging, hardware and owner approvals.

Each requirement must have its authority, evidence, dependencies, responsible authority, future execution subject, pass/failure criteria and current acceptance state.

### 06. F04_ALL_REQUIRED_NEGATIVE_CONTROLS

PASS only when actual individually identifiable negative tests verify rejection of:

1. Missing required document.
2. Broken internal link.
3. Incorrect pinned source identity.
4. Missing or incorrect artifact identity/version.
5. Duplicate requirement ID.
6. Missing J1–J6 requirement.
7. Missing MOD-01–MOD-12 requirement.
8. Missing M5-01–M5-05 requirement.
9. Missing mandatory integration dependency.
10. Unexecuted future requirement incorrectly marked PASS.
11. Unsupported source-implemented claim.
12. Unexpected file in exact manifest scope.
13. Wrong manifest byte length.
14. Wrong manifest SHA256.
15. Wrong manifest mode.

Preserve all eight original CP04 behavioral controls.

### 07. F05_ALL_THREE_CAUSAL_CONTROLS

PASS only when actual disposable mutation or counterfactual execution demonstrates detection of bypasses involving:

1. Exact required-ID membership enforcement.
2. Future qualification-state enforcement.
3. Manifest integrity or immutable-source enforcement.

Record the original guard, mutated condition, test identity, observed detection and restoration/disposal evidence.

### 08. F06_FINAL_CENTRAL_HANDOFF_EXISTS

PASS only when the following actual file exists:

docs/M3/parallel/P8-release-preparation/FINAL_CENTRAL_HANDOFF.md

CP05_BOUNDED_HANDOFF.md alone is not a substitute.

### 09. F06_FINAL_HANDOFF_REQUIRED_CONTENT

PASS only when FINAL_CENTRAL_HANDOFF.md is self-contained and covers the full CP01–CP05 history, correction rounds, exact accepted identities, tools, deliverables, tests, evidence, requirements, limitations, integration obligations, owner decisions, recovery and General Central adoption instructions.

It must distinguish actual independent acceptance from pending acceptance.

### 10. P8_T01_T11_COVERAGE

PASS only when all eleven mandatory P8 controls are mapped to actual implementation, test nodes and evidence:

- T01: Manifest membership, paths, sizes, hashes and tamper refusal.
- T02: Wrong source/ref/ABI and unsupported host.
- T03: Configuration and secret-placeholder rejection.
- T04: Resource preflight.
- T05: WAL-aware synthetic backup/restore and corruption refusal.
- T06: Version and contract mismatch refusal.
- T07: Documentation, links, entrypoints and artifact consistency.
- T08: Rollback safety and immutable evidence.
- T09: Unique test inventory and justified exclusions.
- T10: Causal fail-closed enforcement.
- T11: Synthetic versus actual deployment qualification separation.

### 11. FULL_CURRENT_LANE_REGRESSION

PASS only after actual execution of the entire current P8 test population, preserving:

- CP01: 28 controls.
- CP02-R2: 37 controls.
- CP03-R1: 62 controls.
- Original CP04: eight behavioral controls.
- Every newly implemented negative and causal control.

Require zero failures, errors and unjustified skips. Record actual commands, unique node IDs, interpreter, exits, logs and JUnit or equivalent structured evidence.

Historical passing counts are not fresh execution.

### 12. FINAL_SYNTHETIC_REHEARSAL

PASS only after actual execution of the accepted standalone synthetic SQLite backup/restore rehearsal, with WAL conservation, trusted metadata, integrity, foreign keys, schema and logical equivalence verified.

No owner database access or production qualification.

### 13. PRODUCTION_INVENTORY_VALIDATION

PASS only when the canonical current source inventory validator actually succeeds against the required immutable Git objects, trusted repository identity, source pins, current test inventory and explicit exclusions.

### 14. CURRENT_DOCUMENTATION_VALIDATION

PASS only when actual documentation and qualification-matrix validation succeeds for the current candidate, including required documents, links, pinned sources, artifact identities, unique requirement IDs and pending qualification semantics.

### 15. EXACT_CANONICAL_MANIFEST_AUDIT

PASS only when the complete final canonical manifest is actually audited for exact file-set equality, authorized paths, regular-file types, Git modes, byte lengths, SHA256 and justified exclusions.

Reject missing, unexpected and tampered files.

### 16. ACCEPTED_CP01_CP02_CP03_EXECUTABLES_UNCHANGED

PASS only when actual Git comparison proves that all previously accepted CP01, CP02 and CP03 executable tools and tests remain unchanged relative to their accepted subjects.

### 17. PATH_ALLOWLIST

PASS only when all cumulative P8 changed paths remain exclusively within these namespaces, relative to ACTIVE_ROOT:

- docs/M3/parallel/P8-release-preparation/**
- scripts/parallel/p8_release_preparation/**
- tests/parallel/p8_release_preparation/**

ACTIVE_ROOT=Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/

No unauthorized shared-source, dependency, configuration, CI or other-lane modifications.

### 18. FINAL_PUBLICATION

PASS only after actual successful non-force publication of the complete verified final candidate to:

refs/heads/arena/21be6054-agrisence

A local commit alone is insufficient.

Do not advance the official P8 ref.

### 19. AUTHENTICATED_READBACK

PASS only after authenticated remote verification of the actual published execution HEAD, tree, parent, tested executable identity, canonical manifest and complete candidate boundary.

If a receipt-only commit is required, verify executable subtree conservation.

Record protected reference observations and confirm the official P8 ref remains at the accepted CP03 subject.

## MANDATORY EXACT GATE RECORD

Record all 19 original identifiers separately:

```text
F01_CANONICAL_HANDOFF_MANIFEST=
F02_CANONICAL_CURRENT_TEST_INVENTORY=
F03_G01_AUTHORITY_CORRECTED=
F03_M5_01_05_EXACT_COVERAGE=
F03_EXTERNAL_GATE_TRACEABILITY=
F04_ALL_REQUIRED_NEGATIVE_CONTROLS=
F05_ALL_THREE_CAUSAL_CONTROLS=
F06_FINAL_CENTRAL_HANDOFF_EXISTS=
F06_FINAL_HANDOFF_REQUIRED_CONTENT=
P8_T01_T11_COVERAGE=
FULL_CURRENT_LANE_REGRESSION=
FINAL_SYNTHETIC_REHEARSAL=
PRODUCTION_INVENTORY_VALIDATION=
CURRENT_DOCUMENTATION_VALIDATION=
EXACT_CANONICAL_MANIFEST_AUDIT=
ACCEPTED_CP01_CP02_CP03_EXECUTABLES_UNCHANGED=
PATH_ALLOWLIST=
FINAL_PUBLICATION=
AUTHENTICATED_READBACK=
```

For every predicate, provide its exact supporting evidence path. For executable predicates, include actual command and test/result identity.

Do not substitute, combine, redefine or omit predicates.

Do not fabricate missing evidence. Missing evidence means the predicate has not passed.

## CONTINUATION INSTRUCTIONS

Recover or verify the current isolated worktree if necessary. Preserve the original checkout and its overlay.

Save this authoritative predicate specification under the authorized P8 evidence namespace so it remains available after context compression or environment loss.

Preserve all completed Directive 10 work. Continue only unfinished obligations.

No additional clarification is required for these predicates.

No package installation, native runtime recovery, owner database access, production deployment, Central integration, merge/tag or physical actuation is authorized.

Only when all 19 predicates actually pass, return:

P8_BOUNDED_RELEASE_PREPARATION_COMPLETE_PENDING_INDEPENDENT_CENTRAL_REVIEW

Otherwise report the exact incomplete predicates.

CP04 and CP05 formal acceptance remain with Independent Central.

CONTINUE DIRECTIVE 10 NOW.

# END OF AUTHORITATIVE PREDICATES — 19/19
