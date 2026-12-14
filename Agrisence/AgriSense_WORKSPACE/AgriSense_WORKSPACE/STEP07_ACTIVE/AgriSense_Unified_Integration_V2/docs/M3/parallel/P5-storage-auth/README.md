# P5 — G01 storage, identity, authorization, data isolation

Start here: **`STATUS.md`** (readable state) and **`HANDOFF_MANIFEST.json`** (file inventory).
Durable authority: **`authority/P5_CONTROL_BASELINE_V1.json`** (restored P5-T01..T12 exact titles).

| Document | Purpose |
|---|---|
| `STATUS.md` / `STATUS.json` | Current checkpoint state, gate values, results roll-up, flags, next action |
| `authority/P5_CONTROL_BASELINE_V1.json` | Authoritative restored control baseline (exact titles, 7 dimensions, pins) |
| `authority/DIRECTIVE_02.md` | Directive 02 operating record (durable) |
| `authority/CHECKPOINT_RESUME.md` | Resume note across session boundaries |
| `CP01_CORRECTION_REPORT.md` | CP01 requirement-mapping correction (restored titles, withdrawn claims, JUnit alias) |
| `GOVERNING_SOURCE_INVENTORY.md` | P1–P4, A6 (17 gap IDs, `A6_INT_01`), Central integration, G01/G02 conditions, P4 identity, P2 proposals |
| `SOURCE_INVENTORY.md` | Backend storage/identity/session/API source map with verified facts |
| `REQUIREMENT_MATRIX.json` / `.csv` | Restored P5-T01..T12 + auxiliary `P5-A01..A07`, 7 separated dimensions, CP01-corrected and CP02 status |
| `CP02_FINAL_REPORT.md` | CP02 final report (outcome, commits, evidence index, per-control status, publication verification) |
| `CP02_ARCHITECTURE.md` | CP02 candidate architecture, trusted principal boundary, resource graph |
| `REQUIREMENT_TO_TEST_CROSSWALK.md` | Restored control → CP02 test node mapping |
| `CP02_THREAT_MODEL.md` | CP02 threats and mitigations, residual gaps |
| `CP02_IMPLEMENTATION_RECORD.md` | CP02 modules, interfaces, invariants, trust assumptions |
| `CP02_REVOCATION_TRANSACTION_POLICY.md` | Linearization + concurrency policy |
| `A6_ADOPTION_APPLICABILITY_MATRIX.md` | A6_INT_01 predicate applicability + enforcement controls |
| `INTERFACE_REGISTER.md` | Versioned interface register for P6/P7/G02 (`PROPOSED_BOUNDED_CANDIDATE`, `NOT_SHARED_API_IMPLEMENTATION`) |
| `P2_DISCREPANCY_REGISTER.md` | P2 DTO-vs-backend discrepancies (updated) |
| `PATH_ALLOWLIST.md` | Write fence + allowlist validation |
| `PATCH_PROPOSALS.md` | Unapplied shared-change proposals only |
| `HANDOFF_MANIFEST.json` | File manifest (self-hash excluded) + leaf proof + hashes |
| `CHANGELOG.md` | Executable + docs commits, results, limitations |
| `RECOVERY.md` | How to reproduce CP01/CP02 in a disposable environment |
| `evidence/CP01/` | CP01 raw evidence (preserved; JUnit alias noted here) |
| `evidence/CP02/` | CP02 raw evidence (commands, inventories, JUnit, causal, readback) |

**Harness code:** `scripts/parallel/p5_storage_auth/` (`cp01_*`, `cp02_*`) · **Tests:** `tests/parallel/p5_storage_auth/`.

**Scope:** bounded synthetic-only verification of existing accepted primitives and a
bounded CP02 authorization+membership candidate (`PROPOSED_BOUNDED_CANDIDATE`). No production
authentication, no shared API implementation, no G01 integrated acceptance, no Central approval.
