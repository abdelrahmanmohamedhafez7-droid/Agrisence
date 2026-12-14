# CP01 Correction Report (Directive 02 §4)

**Checkpoint:** `P5_CP02_AUTHORIZATION_AND_MEMBERSHIP_CORE` (correction increment)
**Corrects:** `P5_CP01_SOURCE_AND_CONTRACT_INVENTORY` requirement mapping
**Entry head corrected against:** `b4d1a0c6fbc6d946f7c30d6d2e39a6be7f272dd4`
**Tested executable commit (unchanged):** `1f196c7a6ac7d980f8934e506a9821d0319b3702` (tree `4d15ae2c2a83c8b6ead77a16c93fca7e1e8fe415`)
**Control baseline:** `authority/P5_CONTROL_BASELINE_V1.json` (sha256 `a4bb9ab19bbe65ec841981e7ba8c17b2ccb80d84c623635cfed485b2a5ad92ab`)
**Directive record:** `authority/DIRECTIVE_02.md`

This correction is **docs-only**. CP01 executable evidence remains accepted as
bounded synthetic evidence and the executable subtree is untouched. Nothing in
this report rewrites historical CP01 evidence files.

## 1. What was wrong in CP01

### 1.1 Reconstructed control titles (rejected)

CP01 had no verbatim Directive 01 text (it was not persisted and was not
recovered). CP01 recorded a *reconstruction* of P5-T01..T12, explicitly flagged
in the old `provenance_note`. Independent Central review returned
`CP01_REQUIREMENT_MAPPING = CORRECTION_REQUIRED`: the reconstructed titles were
not the original controls.

Directive 02 §4 supplies the **restored exact titles**. They now replace the
reconstructed titles everywhere in the P5 packet and are authoritative.

| ID | Restored exact title (Directive 02 §4) | Old CP01 reconstructed title (withdrawn) |
|---|---|---|
| P5-T01 | Authenticated permitted user | "Authenticated permitted user reaches protected resources" |
| P5-T02 | Unauthenticated and default deny | "Server-side principal resolution (no caller-supplied identity as authority)" |
| P5-T03 | Cross-tenant object and list isolation | "Role and permission enforcement per resource" |
| P5-T04 | Nested farm/plot/crop/device mismatch | "Cross-tenant isolation (IDOR/scope substitution denied)" |
| P5-T05 | Revocation during operation and after restart | "Revocation takes effect and survives restart" |
| P5-T06 | Role escalation and forged actor refusal | "Credential lifecycle (issue, rotate, suspend, revoke) …" |
| P5-T07 | Device principal versus human principal confusion | "Storage authority: single authoritative store …" |
| P5-T08 | Constraint and transaction rollback | "Schema/migration compatibility and version discipline" |
| P5-T09 | Representative nonempty migration | "Transaction boundaries and concurrency safety" |
| P5-T10 | WAL-consistent backup/restore and corrupt input rejection | "Audit trail attribution and immutability" |
| P5-T11 | Historical audit and pagination scope | "Data isolation on read paths (scoped internal read only)" |
| P5-T12 | Causal authorization and constraint mutations | "No caller-controlled ownership / no premature production credential semantics" |

Note that CP01's old T03 (role enforcement) is not T03; the restored T03 is
cross-tenant object and list isolation. The old T08/T12 content does not match
the restored T08/T12. Obligations that CP01 *did* discover in the old
matrix (F03 admission boundary, credential lifecycle, single authority,
schema/version discipline, f02c read, F02 synthetic seam, no-invented-credential
guardrail) are preserved under **auxiliary IDs `P5-A01..P5-A07`** and never
substitute for a restored control.

### 1.2 Insufficient "VERIFIED" statuses (withdrawn)

- **P5-T08 (Constraint and transaction rollback)** was labelled
  `EXISTING_VERIFIED` on the basis of existing F02/F03 primitive tests. That is
  not a P5 control result. Withdrawn → `EXISTING_PARTIAL` (source capability
  only; no P5 constraint/rollback control executed; deferred to CP03).
- **P5-T12 (Causal authorization and constraint mutations)** was labelled
  `EXISTING_VERIFIED` on the basis of one bounded causal control over an
  existing F02 primitive. That covered only a causal authorization mutation of
  the existing claimed-node comparison, not constraint mutations, and the
  predicate used a bare `except Exception` (hardened in CP02, §5). Withdrawn →
  `EXISTING_PARTIAL`.
- The former "MISSING T01/T03, BLOCKED T07" mapping is retired because the
  controls themselves were mis-identified.

### 1.3 Status vocabulary

`EXISTING_VERIFIED` is removed from the current vocabulary: no restored control
has P5 production/integration verification. Added `BOUNDED_CANDIDATE_PARTIAL`
for controls where a P5 candidate exists and is verified **only** at the bounded
synthetic fixture level.

### 1.4 Seven separated dimensions

Every requirement (primary and auxiliary) now carries the seven separated
dimensions required by Directive 02 §4:

1. existing source capability
2. actual existing test evidence
3. actual new P5 test evidence
4. bounded fixture verification
5. actual production/integration verification
6. remaining gaps
7. external authoritative decision dependencies

## 2. Corrected CP01 requirement mapping (all 12 restored controls)

| ID | Restored title | CP01 corrected status | Basis |
|---|---|---|---|
| P5-T01 | Authenticated permitted user | `MISSING` | No human principal model; CP01 synthetic device authority is not T01. |
| P5-T02 | Unauthenticated and default deny | `EXISTING_PARTIAL` | Primitive-level refusals only (F02 `_authority`, F03 `admit`); no protected-resource default deny. |
| P5-T03 | Cross-tenant object and list isolation | `EXISTING_PARTIAL` | Scope keys/write-side refusal only; no caller list/object isolation. |
| P5-T04 | Nested farm/plot/crop/device mismatch | `EXISTING_PARTIAL` | Plot-scope + claimed-node refusal; no crop-session entity exists. |
| P5-T05 | Revocation during operation and after restart | `EXISTING_PARTIAL` | CP01 bounded device-credential revocation is NOT T05. |
| P5-T06 | Role escalation and forged actor refusal | `EXISTING_PARTIAL` | Forged synthetic-administrator refusal; no role model. |
| P5-T07 | Device principal versus human principal confusion | `EXISTING_PARTIAL` | Device-domain wrong-type refusal only; no human domain. |
| P5-T08 | Constraint and transaction rollback | `EXISTING_PARTIAL` | Source capability only; no P5 control (deferred CP03). |
| P5-T09 | Representative nonempty migration | `MISSING` | Empty fixture provisioning only; no nonempty migration (deferred CP03). |
| P5-T10 | WAL-consistent backup/restore and corrupt input rejection | `EXISTING_PARTIAL` | Source capability only; no P5 control (deferred CP03). |
| P5-T11 | Historical audit and pagination scope | `EXISTING_PARTIAL` | Immutable audit source; device-side observation; no pagination scope. |
| P5-T12 | Causal authorization and constraint mutations | `EXISTING_PARTIAL` | One existing-primitive causal authorization control; predicate unhardened; no constraint mutation. |

Counts (CP01 corrected): `MISSING` 2 (T01, T09); `EXISTING_PARTIAL` 10.
Auxiliary: 7 (`P5-A03` `BLOCKED_BY_AUTHORITATIVE_SOURCE`, six `EXISTING_PARTIAL`).

CP02 status per control is recorded in `REQUIREMENT_MATRIX.json` (`status_cp02`)
and `STATUS.md` after the CP02 executable work; the CP02 final report carries the
requirement-by-requirement CP02 status.

## 3. JUnit filename reconciliation

Actual CP01 harness JUnit file:
`evidence/CP01/07_junit-cp01-harness.xml` (exists in the published tree; blob
recorded in `HANDOFF_MANIFEST.json`).

Several CP01 references named `junit-cp01-harness.xml` without the `07_`
prefix (`test-summary.json` note and key, `00_commands.log` FILENAME_MAPPING,
`11_scope-verification.txt` raw listing, and the `STATUS.md` evidence column).
Directive 02 §4 requires reconciling this **without rewriting historical
evidence**.

Resolution:

- The canonical file is `evidence/CP01/07_junit-cp01-harness.xml`; it is not
  renamed or rewritten.
- `evidence/CP01/test-summary.json` gained an explicit `filename_alias` note
  mapping `junit-cp01-harness.xml` → `07_junit-cp01-harness.xml`.
- `STATUS.md` now points at the canonical `07_` name.
- The historical raw `11_scope-verification.txt` and `00_commands.log` lines are
  left untouched as historical captures; the alias note explains them.
- A pointer file `evidence/CP01/07_junit-cp01-harness.alias.txt` records the
  alias in the same directory for discoverability.

## 4. Prior failed attempts and missing raw receipts (recorded, not fabricated)

- An earlier CP01 causal attempt failed because `git archive` was invoked before
  the repository root was resolved (`exit 128`). The fix (`git rev-parse
  --show-toplevel`) is in tested commit `1f196c7a`. The raw stderr receipt of
  that first failed attempt is **not available**; CP01 recorded the correction in
  `CHANGELOG.md`/`STATUS.md` history only.
- Earlier CP01 work pre-dating this packet (directive setup, source exploration)
  produced no committed raw receipts; they are **not** reconstructed here.

## 5. What is unchanged

- CP01 executable commits `60a9b16d` → `1f196c7a` and the tested executable tree
  `4d15ae2c` (subtree OIDs `scripts/parallel/p5_storage_auth=73b7a48d…`,
  `tests/parallel/p5_storage_auth=d8f8058c…`).
- CP01 evidence files 00–17 numerical content (only the additive alias note in
  `test-summary.json` and the new alias pointer file).
- Publication history; no force push, no history rewrite.

## 6. Status after this correction

- `CP01_EXECUTABLE_EVIDENCE = ACCEPTED_BOUNDED_SYNTHETIC` (unchanged).
- `CP01_REQUIREMENT_MAPPING` → corrected in this increment (this report).
- `ORIGINAL_CONTROL_MAPPING_VERIFIED = YES` once the restored titles above are
  read back against `authority/P5_CONTROL_BASELINE_V1.json`.
