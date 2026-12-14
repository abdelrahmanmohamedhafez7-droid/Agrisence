# P5 CP01 — source and contract inventory (bounded, synthetic-only)

**Lane:** P5 — G01 storage, identity, authorization, data isolation
**Checkpoint:** `P5_CP01_SOURCE_AND_CONTRACT_INVENTORY`
**Repository:** `abdelrahmanmohamedhafez7-droid/Agrisence` (public)
**Entry (OFFICIAL_REF):** `parallel/p5-g01-storage-auth` @ `3649cc69e16ecd49d80ca08a0bf806738a1f888f`
**EXECUTION_REF:** `arena/f5cabea4-agrisence`
**Tested executable commit:** `1f196c7a6ac7d980f8934e506a9821d0319b3702` (tree `4d15ae2c2a83c8b6ead77a16c93fca7e1e8fe415`)
**Classification:** `SYNTHETIC_BOUNDED_AUTHORITY_VERIFICATION` (CP01 only)

`lane_accepted=false`, `project_accepted=false`, `g01_integrated_acceptance=false`,
`production_approved=false`, `merge_authorized=false`, `cp02_started=false`.

---

## What CP01 delivered

1. **Entry verification** — verified official/execution ref, entry HEAD `3649cc69…` = base,
   single-parent ancestry, clean tree, and the five pinned source blobs
   (`evidence/CP01/01_entry-verification.txt`, `03_source-pins.txt`, `04_protected-refs-before.txt`).
2. **Governing-source inventory** (`GOVERNING_SOURCE_INVENTORY.md`) — P1–P4, A6 (17 gap IDs,
   `A6_INT_01` predicates, `ROLE_PERMISSIONS`), Central integration evidence, G01/G02 S3 conditions,
   P4 identity compatibility, P2 proposed G01 vocabulary.
3. **Backend source inventory** (`SOURCE_INVENTORY.md`) — F02/F03/F02-C/F01/F04 storage, identity
   and session primitives; API surface; existing relevant tests.
4. **Requirement matrix** (`REQUIREMENT_MATRIX.json` / `.csv`) — P5-T01..T12 with status labels.
5. **Versioned interface register** (`INTERFACE_REGISTER.md`) — `p5-interface-register/0.1.0-draft`,
   `LANE_REVIEWED_DRAFT_ONLY`, for P6/P7/G02.
6. **P2 discrepancy register** (`P2_DISCREPANCY_REGISTER.md`) — 12 DTO discrepancies.
7. **Executable CP01 harness** (`scripts/parallel/p5_storage_auth/**`, `tests/parallel/p5_storage_auth/**`)
   against **real existing primitives** on disposable `/tmp` synthetic sandboxes:
   - F02 managed synthetic principal/session authority: positive + **9 denials** + bounded revocation.
   - F03 caller-authority admission + ledger: positive + **8 denials** with unchanged ledger digest.
   - Causal control: neutralising the claimed-node comparison in `iot/f02_sessions.py` (in a disposable
     `/tmp` copy) makes the denial predicate fail, and the pristine rebuild makes it pass again.
8. **Evidence packet** (`evidence/CP01/**`) + **manifest** (`HANDOFF_MANIFEST.json`).

## CP01 executable results (authoritative)

| Check | Result | Evidence |
|---|---|---|
| Harness collection | 23 tests | `evidence/CP01/05_test-collection.txt` |
| Harness tests | **23 passed**, 0 failed/error/skipped | `06_test-results.txt`, `07_junit-cp01-harness.xml` |
| Runner (`run_cp01.py`) | `ok=true` | `08_cp01_results.json` |
| F02 denials | 9/9 refused, state unchanged | `08_cp01_results.json`, `13_sanitized-logical-outputs.md` |
| F03 denials | 8/8 refused, ledger unchanged | `08_cp01_results.json`, `13_sanitized-logical-outputs.md` |
| Causal control | pristine YES / mutant NO / rebuilt YES; mutant not committed | `causal-control.json`, `causal-mutant.diff` |
| Existing F02/F03 sanity | 26+60+11+40+17 = 154 passed (not counted toward CP01) | `existing-*.txt` |

The executable checks run against the **real** accepted primitives (`ManagedSimulation`, `Registry`,
`Sessions`, `f03_schema.provision`, `f03_authority.admit`, `f03_ledger.submit`), not a mock policy.

## What CP01 does NOT claim (explicit)

- **Not** G01 integrated acceptance, **not** General Central approval, **not** lane/project acceptance.
- **Not** production authentication, authorization, identity store, migration or storage-engine change.
- **Not** P5-T01 authenticated permitted user (human authn is MISSING).
- **Not** A5/A6 closure or `A6_INT_01` closure (Central determinations; remains
  `OPEN_BLOCKING_APPLICABLE_REUSE`).
- **Not** P5-T05 full revocation (only a bounded device-credential revocation observation).
- **Not** runtime equivalence to the historical P1 qualified runtime (dev env labelled explicitly).

## Requirement status roll-up

| Status | Count | IDs |
|---|---|---|
| EXISTING_VERIFIED | 2 | P5-T08, P5-T12 |
| EXISTING_PARTIAL | 7 | P5-T02, T04, T05, T06, T09, T10, T11 |
| MISSING | 2 | P5-T01, P5-T03 |
| BLOCKED_BY_AUTHORITATIVE_SOURCE | 1 | P5-T07 |
| PROPOSAL_REQUIRED (none at control level; see P2 register) | 0 | — |
| EXTERNAL_INTEGRATION_PENDING (none at control level) | 0 | — |

(Some controls also carry sub-gaps with `PROPOSAL_REQUIRED` in the P2 register; the control-level
label above is the dominant status.)

## Next

`EXACT_NEXT_CP = P5_CP02` — **not started.** P5 stops at CP01 pending independent review and
authorization; CP02 requires a fresh directive.

## Publication notes

- Executable harness was committed and tested first; docs/evidence are published in a separate
  docs-only commit that leaves the executable subtree byte-identical (see `HANDOFF_MANIFEST.json`).
- No force push, no history rewrite, no merge; OFFICIAL_REF advance (if any) is fast-forward only
  from the verified expected-old `3649cc69…`.
