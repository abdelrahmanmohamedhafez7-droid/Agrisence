> **CP05 R1 update:** CP05: no safe exact shared patch before F05/owner authority decisions. Affected paths and behavioral acceptance tests are listed in CP05_CENTRAL_ADOPTION_ORDER.md.

# P5 — Unapplied shared-change patch proposals (CP01)

**Checkpoint:** `P5_CP01_SOURCE_AND_CONTRACT_INVENTORY`
**Status:** `PROPOSAL_REQUIRED` — all patches below are **unapplied**. None is authorised,
reviewed or applied in CP01. They are recorded only so a later authorised checkpoint can decide.

The P5 write fence forbids modifying anything outside
`docs/M3/parallel/P5-storage-auth/**`, `scripts/parallel/p5_storage_auth/**`,
`tests/parallel/p5_storage_auth/**`. Every item that would touch a shared file is therefore a
proposal on paper only.

---

## PP-01 — Single coordinated schema/migration version note (shared docs)

- **Target (shared, read-only):** `iot/f02_schema.py` (`iot_schema_meta.version=1`),
  `iot/f02_database.py` (`expected_user_version=2`), `iot/f03_contracts.py` (`SCHEMA_VERSION=9`).
- **Finding (A6-G12):** two version authorities exist and must be sequenced together; not a defect
  to fix in CP01.
- **Proposed change (unapplied):** add a documentation-only cross-reference note (no code change)
  after an owner/Central migration-sequence decision. **No patch text is applied.**
- **Blocker:** owner/Central migration decision.

## PP-02 — Error-envelope alignment for G01 (API surface, shared)

- **Target (shared):** `api/app.py` error responses.
- **Finding (P2-D-10):** P2 proposes `common/error-envelope.json`; the backend returns FastAPI
  `HTTPException` details and domain exceptions (`ProvisioningError`, `AdmissionRefused`,
  `F03ScopeError`).
- **Proposed change (unapplied):** none in CP01. Mapping an HTTP error envelope onto G01 routes is
  out of scope until G01 routes themselves are authorised. **No patch text is applied.**
- **Blocker:** G01 route authorisation; owner/Central contract decision.

## PP-03 — Storage-engine/consolidation record (shared persistence)

- **Target (shared):** `services/persistence.py`, `iot/f02_database.py`.
- **Finding (A6-G16/G14):** two SQLite authorities coexist; consolidation is an owner decision.
- **Proposed change (unapplied):** none in CP01. Any consolidation is a future authorised migration
  with its own evidence. **No patch text is applied.**
- **Blocker:** owner storage-engine decision.

## PP-04 — Human identity/membership/role model (new shared modules)

- **Target (would be shared):** a future identity module (does not exist).
- **Finding (A6-G01/G02/G03):** no human principal/membership/role model exists.
- **Proposed change (unapplied):** **none written.** Designing credentials/tokens/session lifetime
  requires an authoritative owner/Central requirement and is expressly forbidden to invent in P5.
- **Blocker:** authoritative requirement (A6-G01/G02/G03/G08/G09).

---

**Invariant:** No patch in this file has been applied, and CP01's tested executable tree
(`4d15ae2c…`) contains only lane-owned harness/test files.
