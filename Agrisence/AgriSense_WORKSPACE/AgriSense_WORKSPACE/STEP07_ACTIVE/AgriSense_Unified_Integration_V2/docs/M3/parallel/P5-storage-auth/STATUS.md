# P5 — G01 storage, identity, authorization, data isolation

**Lane:** P5 — G01 storage, identity, authorization, data isolation
**Checkpoint in progress:** `P5_CP02_AUTHORIZATION_AND_MEMBERSHIP_CORE`
**Repository:** `abdelrahmanmohamedhafez7-droid/Agrisence` (public)
**Official ref:** `parallel/p5-g01-storage-auth`
**Execution ref:** `arena/f5cabea4-agrisence`
**Initial base:** `3649cc69e16ecd49d80ca08a0bf806738a1f888f`
**CP01 entry head:** `b4d1a0c6fbc6d946f7c30d6d2e39a6be7f272dd4` (tree `4f9c1c4d844a5b19133a2426bbf407013a55b826`)
**CP01 tested executable commit:** `1f196c7a6ac7d980f8934e506a9821d0319b3702` (tree `4d15ae2c2a83c8b6ead77a16c93fca7e1e8fe415`)
**Control baseline:** `authority/P5_CONTROL_BASELINE_V1.json` (sha256 `a4bb9ab19bbe65ec841981e7ba8c17b2ccb80d84c623635cfed485b2a5ad92ab`)

## Current state — CP01 correction increment

`CP01_EXECUTABLE_EVIDENCE = ACCEPTED_BOUNDED_SYNTHETIC` (unchanged).
`CP01_REQUIREMENT_MAPPING = CORRECTION_REQUIRED` → **corrected in this increment**
(`CP01_CORRECTION_REPORT.md`, restored P5-T01..T12 titles, seven separated
dimensions per requirement, auxiliary IDs P5-A01..A07, JUnit filename alias).

`lane_accepted=false`, `project_accepted=false`, `g01_integrated_acceptance=false`,
`production_approved=false`, `merge_authorized=false`.

CP02 status: **correction increment published before broad CP02; CP02 executable
work follows in this same checkpoint** (see the CP02 section below and
`STATUS.json` for live values).

---

## CP01 correction — what changed (docs-only increment)

- Restored exact control titles (Directive 02 §4) replace the rejected CP01
  reconstruction in `REQUIREMENT_MATRIX.json` / `.csv` and this packet.
- Withdrawn insufficient `EXISTING_VERIFIED` for T08/T12 → `EXISTING_PARTIAL`.
- Seven separated dimensions recorded for every primary and auxiliary
  requirement; `reconciliation` statuses: `MISSING` 2 (T01, T09),
  `EXISTING_PARTIAL` 10.
- Obligations CP01 discovered are preserved under auxiliary IDs `P5-A01..A07`.
- JUnit filename reconciled via an explicit alias note (no historical rewrite).
- Prior failed-attempt raw receipts recorded as unavailable, not fabricated.

See `CP01_CORRECTION_REPORT.md` and `authority/P5_CONTROL_BASELINE_V1.json`.

---

## CP01 executable results (accepted, bounded synthetic — preserved)

| Check | Result | Evidence |
|---|---|---|
| Harness collection | 23 tests | `evidence/CP01/05_test-collection.txt` |
| Harness tests | **23 passed**, 0 failed/error/skipped | `06_test-results.txt`, `07_junit-cp01-harness.xml` |
| Runner (`run_cp01.py`) | `ok=true` | `08_cp01_results.json` |
| F02 denials | 9/9 refused, state unchanged | `08_cp01_results.json`, `13_sanitized-logical-outputs.md` |
| F03 denials | 8/8 refused, ledger unchanged | `08_cp01_results.json`, `13_sanitized-logical-outputs.md` |
| Causal control | pristine YES / mutant NO / rebuilt YES; mutant not committed | `causal-control.json`, `causal-mutant.diff` |
| Existing F02/F03 sanity | 26+60+11+40+17 = 154 passed (not counted toward CP01) | `existing-*.txt` |

Historical CP01 counts are never added to the current CP02 run counts.

---

## CP02 — `P5_CP02_AUTHORIZATION_AND_MEMBERSHIP_CORE`

Status: **in progress** (see `STATUS.json` for machine-readable live values and
`evidence/CP02/` for the authoritative CP02 commands/results once captured).

Classification of the CP02 candidate:
`PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_AUTHENTICATION` /
`NOT_SHARED_API_IMPLEMENTATION`.

CP02 deliverables in this packet (written during this checkpoint):

- `CP01_CORRECTION_REPORT.md` — the correction above.
- `CP02_ARCHITECTURE.md` — architecture, trusted principal boundary, resource graph.
- `REQUIREMENT_TO_TEST_CROSSWALK.md` — restored control → CP02 test mapping.
- `CP02_THREAT_MODEL.md` — threats and mitigations with residual gaps.
- `CP02_IMPLEMENTATION_RECORD.md` — modules, interfaces, invariants.
- `CP02_REVOCATION_TRANSACTION_POLICY.md` — linearization and concurrency policy.
- `A6_ADOPTION_APPLICABILITY_MATRIX.md` — A6_INT_01 predicate applicability + controls.
- Updated `INTERFACE_REGISTER.md`, `P2_DISCREPANCY_REGISTER.md`,
  `REQUIREMENT_MATRIX.*`, `CHANGELOG.md`, `HANDOFF_MANIFEST.json`.
- `evidence/CP02/**` — commands, inventories, JUnit, causal campaign, readback.

---

## Standing non-claims

- **Not** G01 integrated acceptance, **not** General Central approval, **not** lane/project acceptance.
- **Not** production authentication, authorization, identity store, migration or storage-engine change.
- **Not** A5/A6 closure or `A6_INT_01` closure (Central determinations).
- **Not** runtime equivalence to the historical P1 qualified runtime.
- **Not** a full PASS on any restored control from bounded/synthetic evidence.

## Next

`EXACT_NEXT_CP = P5_CP03_STORAGE_AND_MIGRATIONS` (not started here).

## Publication notes

- CP01 executable harness was committed and tested first; docs/evidence published in separate
  docs-only commits leaving the executable subtree byte-identical.
- No force push, no history rewrite, no merge; OFFICIAL_REF advances by guarded non-force
  fast-forward only with expected-old verification and authenticated readback.
