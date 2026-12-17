# S02-CP01 — Finite Evidence and Audit Correction

**Checkpoint:** `S02-CP01_FINITE_EVIDENCE_AND_AUDIT_CORRECTION`
**Date:** 2026-12-17
**Execution ref:** `arena/92fe256e-agrisence` @ entry `9b374469c247debd7b99bd2e544d27b9d8534091`
**Nature:** additive corrective evidence. **No original S01 record was rewritten.**

---

## 1. The S01 inconsistency, corrected

The S01 audit JSON carried `"ok": false`, `"verdict": "PASS"` and `"defects_found": 0` simultaneously. The cause was a single unflagged namespace path (`HANDOFF_MANIFEST.json`, i.e. the manifest's own self-referenced file) that the probe counted as unlisted and then excluded from the `ok` computation by name, while a separate hand-written patch set `verdict`/`defects_found`. Three fields were derived by three different rules.

The corrected tool derives `defects_found`, `ok`, `verdict` and the process exit status from **one** list of defects, so they cannot disagree.

## 2. Reusable corrected tool (authorized G01 namespace)

`R/scripts/g01/p5_manifest_audit.py` — CLI + library. Read-only. Every Git subprocess raises on non-zero exit; the raise is converted into a recorded defect and a failing verdict.

| # | Required correction | Implementation |
|---|---|---|
| 1 | Recognise exactly the declared self-exclusion | `self_excluded_path` is a single explicit argument; that exact path is the only one permitted to be absent from the manifest |
| 2 | Ignore no other unlisted path | any other path present under an audited prefix → `unlisted_path` defect |
| 3 | Require Git success | `GitSubject.__call__` raises `GitCommandError` on non-zero exit; caught and recorded as `git_failure` |
| 4 | Exact path identity + allowed membership | `ls-tree` entry name must equal the manifest path; path must fall under a declared allowed prefix |
| 5 | Canonical path, blob type, permitted modes | `canonical_relative()` rejects `/`, `\`, `./`, `..`, `//`; `otype` must be `blob`; mode must be `100644`/`100755` (`120000` → `symlink_entry`) |
| 6 | Actual bytes **and** SHA-256 | both compared against the blob actually read from the subject |
| 7 | Manifest count consistency | `counts.files` must equal `len(files)` → `manifest_count_inconsistent` |
| 8 | Every subtree OID | all declared entries checked; each mismatch → `subtree_oid_mismatch` |
| 9 | Exact tested executable tree | `tested_executable_commit^{tree}` must equal `tested_executable_tree` |
| 10 | Evidence vs tested source | per-path classification reported as `publication_head_evidence_files` / `tested_executable_source_files` |
| 11 | No claim about absent fields | manifest declares only `path`/`bytes`/`sha256`; an extra field → `undocumented_manifest_fields`; mode/otype are validated against **Git** and attributed to Git |
| 12 | Errors affect verdict and exit | single defect list → `ok` → `verdict` → `exit_code` |
| 13 | Attribute probe not overstated | `git check-attr` is executed for real and reported as `executed: true` with the claim text *"resolved for sample path only; NOT a whole-scope collision proof"* |
| 14 | Defects/ok/verdict/exit mutually consistent | `defects_found == len(defects)`, `ok == (defects_found == 0)`, `verdict == PASS iff ok`, `exit_code == 0 iff ok` |

## 3. Causal negative controls

`R/tests/g01/test_p5_manifest_audit.py` — **27 controls**, all executing real Git repositories created in disposable temp directories. Every negative control asserts both failure *and* the specific defect kind, so no control can pass vacuously.

| Required control | Test | Result |
|---|---|---|
| Missing file | `test_missing_file_is_a_defect` | PASS |
| Extra unauthorized file | `test_extra_unauthorized_tracked_file_is_a_defect` | PASS |
| Duplicate manifest path | `test_duplicate_manifest_path_is_a_defect` | PASS |
| Traversal | `test_traversal_and_non_canonical_paths_are_defects[../…]` (5 cases) | PASS |
| Symlink / non-regular mode | `test_symlink_entry_is_a_defect` | PASS |
| Incorrect bytes | `test_incorrect_byte_count_is_a_defect` | PASS |
| Incorrect SHA-256 | `test_incorrect_sha256_is_a_defect` | PASS |
| Incorrect subtree identity | `test_incorrect_subtree_identity_is_a_defect` | PASS |
| Incorrect tested executable tree | `test_incorrect_tested_executable_tree_is_a_defect` | PASS |
| Failed Git subprocess | `test_failed_git_subprocess_…` (`git=/bin/false`), `test_unresolvable_subject_commit_…` | PASS |
| Valid manifest self-exclusion | `test_self_excluded_manifest_path_is_recognised_not_a_defect`, `test_self_exclusion_does_not_cover_a_second_unlisted_path` | PASS |

Additional controls: positive honest manifest, count inconsistency, undeclared field, path outside allowed prefixes, missing tested-executable identity, attribute-probe honesty, CLI exit/verdict agreement, unreadable-manifest usage error.

## 4. Corrected audit run against the real import subject

Executed **once**, at actual adoption time, against the exact final P5 subject.

| Item | Value |
|---|---|
| Subject commit | `5cc059968237dd4ef87b4fdd90746bef876bad7e` |
| Manifest | S01-copied reference, Git blob `5540dea08695a0a75c7cd75bbec9d177c4f50632` — **equals the original P5 manifest blob** |
| Declared / audited / verified | **288 / 288 / 288** |
| Defects | **0** |
| `ok` / `verdict` / exit | **true / PASS / 0** |
| Machine record | `P5_CORRECTED_AUDIT.json` |

The manifest's own `tested_executable_commit` (`35667a1…`) tree resolves to `df935acc37e06e5e318af6f7803959d6647a711c`, matching its declared tree; all four declared subtree OIDs match. Historical P5 functional qualification was **not** re-run.

## 5. Adoption-matrix correction

The S01 matrix listed `4526493a6c466c555fe87d360abbba98b4b8697b` in a row whose column header implied an individual file blob. That value is the **`scripts/parallel/p5_storage_auth` subtree OID**, not a file blob. Corrected actual individual identities:

| Source file | Actual blob | Definitions |
|---|---|---|
| `cp02_principal.py` | `52d07c0dfeaf04cb7ea2fa54eae097bd44146adf` | 3 |
| `cp02_authorization.py` | `a5afadbfd6771d804c1ab105120b23c36e5b3823` | 31 |
| `cp03_migration.py` | `d34ec49d2a01c1aa0578d441959c0f2e4696e55c` | 34 |
| `cp03_conservation.py` | `096e5a9c512025549403be6a1cfffb393ccf02bc` | 11 |
| `cp04_backup.py` | `0b012bd137bcdd544ee1571e94b71357347eb95c` | 19 |
| `cp04_restore.py` | `0de6be9796b22b87c0ee784b8d9ca5bbbe1fbf34` | 16 |

Adopted symbols per primitive are recorded in `s02-cp05/G01_STORAGE_INCREMENT.md` §3.

## 6. Additive S01 wording corrections (originals preserved)

| S01 statement | Corrected additive record |
|---|---|
| New execution ref published without prior explicit authorization | **Corrected:** authorization is **prospective** under `GC_S02_CONTINUATION_AND_QUALIFICATION_01`. The GC-S01 procedural deviation (publishing to a newly allocated ref before explicit authorization) is **preserved as a fact** and is not retrospectively authorised. |
| "No concurrent writer was detected" | **Corrected:** no concurrent writer was detected *by the checks performed*. That is not proof that no concurrent writer could exist; the branch owns no lock and Git offers no ownership primitive here. |

## 7. Corrected status semantics

```text
CATALOG_IMPORTED=PASS
HARDWARE_SOURCE_PIN_RECONCILIATION=PASS_9_OF_9
BACKEND_BINDING_VERIFIED=PENDING_ACTUAL_ALIGNMENT
DUAL_FLOAT_PROFILE_EXISTING=VERIFIED_BOUNDED_HOST_SCOPE
DUAL_FLOAT_ADAPTER_VERIFIED=PENDING
PHYSICAL_ENABLEMENT=FALSE
```

`CATALOG_IMPORTED` and the 9/9 pin reconciliation stand unchanged. `BACKEND_BINDING_VERIFIED` is **downgraded** to `PENDING_ACTUAL_ALIGNMENT`: matching the companion's pinned audit proves the audit is accurate, not that the backend implements V3.1. The existing paired-float profile stays `VERIFIED_BOUNDED_HOST_SCOPE`; the adapter remains `PENDING`.

## 8. Ledger

```text
S01_ORIGINAL_BYTES_PRESERVED=TRUE
P5_CORRECTED_AUDIT_OK=TRUE
P5_CORRECTED_AUDIT_EXIT_CODE=0
P5_AUDIT_CAUSAL_CONTROLS=27_PASS
P5_CORRECTED_AUDIT_VERDICT=PASS (288/288, 0 defects)
AUDIT_TOOL=R/scripts/g01/p5_manifest_audit.py
```
