# S01-CP02 — P5 Exact Adoption and Authority Review

**Checkpoint:** `S01-CP02_P5_EXACT_ADOPTION_AND_AUTHORITY_REVIEW`
**Date:** 2026-12-17
**Subject refs:** official `parallel/p5-g01-storage-auth` @ `72f23bf90bee5f4e4ff78526ad5ff6a1535b457b`; final execution `arena/f5cabea4-agrisence` @ `5cc059968237dd4ef87b4fdd90746bef876bad7e`
**Decision:** **REVIEW ONLY — nothing imported, nothing merged, nothing cherry-picked.**

---

## 1. Identity verification

| Claim | Directive | Actual | Verdict |
|---|---|---|---|
| P5 official head | `72f23bf90bee5f4e4ff78526ad5ff6a1535b457b` | identical | **PASS** |
| P5 final execution head | `5cc059968237dd4ef87b4fdd90746bef876bad7e` | identical | **PASS** |
| P5 tested executable | `35667a14965daa19f6edab97628c30f23ca0929c` | identical, exists | **PASS** |
| Tested executable tree | `df935acc37e06e5e318af6f7803959d6647a711c` | `35667a1^{tree}` = identical | **PASS** |
| Official → execution | 6 ahead, 0 behind, 73 changed paths | **0 behind, 6 ahead, 73 paths** | **PASS** |
| `FINAL_CENTRAL_HANDOFF.md` | `bc5b44da18d9293badf4656a0c67894b78a3ac80` | identical | **PASS** |
| `CP05_FINAL_REGRESSION_REPORT.md` | `6fbe97b34b83b800380e9ff772bb6c77efa5d179` | identical | **PASS** |
| `CP05_CENTRAL_ADOPTION_ORDER.md` | `82d266f88b6ccfa6db5b3f47a399f8d4cb1c9f27` | identical | **PASS** |

The older official CP04 is **not** adopted as final P5. The P5 official branch is **not** promoted.

## 2. Full import-scope byte audit (not a sample)

Tool: `CP02_p5_manifest_audit_tool.py` · Result: `CP02_P5_MANIFEST_BYTE_AUDIT.json` · Verdict **PASS**, defects **0**.

| Dimension | Result |
|---|---|
| Manifest-declared files | **288** |
| Files resolved and verified | **288 / 288** |
| Duplicate paths | 0 |
| Absolute paths | 0 |
| Path traversal (`../`) | 0 |
| Symlinks (`120000`) | 0 |
| Non-regular modes | 0 |
| Missing in executed tree | 0 |
| Byte-length mismatch | 0 |
| **SHA-256 mismatch** | **0** |
| Git attribute collision | 0 |

Subtree OID claims in the manifest — all four **verified equal**:

| Subtree | Manifest | Actual | Match |
|---|---|---|---|
| `scripts/parallel/p5_storage_auth` | `4526493a…` | `4526493a…` | ✔ |
| `tests/parallel/p5_storage_auth` | `965422b4…` | `965422b4…` | ✔ |
| `scripts/parallel` | `42c7bb84…` | `42c7bb84…` | ✔ |
| `tests/parallel` | `d6a21805…` | `d6a21805…` | ✔ |

**Documented exclusion (expected, not a defect):** exactly one path exists under the three audited namespaces but is absent from the manifest — `HANDOFF_MANIFEST.json` itself, which the manifest declares `self_hash_excluded: true`. A file cannot contain its own hash.

**Manifest `qualification` wording is preserved verbatim:** `CP05 PARTIAL` due to two applicable A5/F04 source-pin failures and three skipped A6 broker probes. That historical wording is **not rewritten** here.

## 3. Shared-source impact

| Check | Result |
|---|---|
| P5 changed paths outside its three namespaces | **0** |
| Shared files touched (`api/app.py`, `services/persistence.py`, `iot/f02_sessions.py`, `iot/f03_connected.py`) | **none** |
| Collision with current forward HEAD | **0 files** |
| Import type available | clean **additive-only** |

So the 73 paths are: P5 docs/evidence under `docs/M3/parallel/P5-storage-auth/`, plus `scripts/parallel/p5_storage_auth/` (43 files) and `tests/parallel/p5_storage_auth/` (24 files).

## 4. Reusable-primitive classification (from actual source)

| Module | Actual self-declared class | Real status | Reuse verdict |
|---|---|---|---|
| `cp02_principal.py` | `PROPOSED_BOUNDED_CANDIDATE` / **FIXTURE ONLY** | `FixturePrincipalProvider` only; `provider_kind='fixture_only'`; `is_production_authentication=False`; provenance `cp02_fixture_auth_session`; fixture *tick* space, no wall clock; unknown provider kind refused with `DENY_PRINCIPAL_PROVIDER_UNSUPPORTED` | **REJECTED as authority** · admissible **only** as a test fixture. It must never become the real authentication authority. |
| `cp02_authorization.py` | `PROPOSED_BOUNDED_CANDIDATE` / `NOT_SHARED_API_IMPLEMENTATION` | Wired to nothing in `api/` or `services/`; re-reads authoritative stored state per operation; default deny; caller identifiers are **claims only** | **REUSABLE VIA ADAPTER** after owner policy exists |
| `cp03_migration.py` | `PROPOSED_BOUNDED_CANDIDATE` | Four source families with explicit source identity, single-transaction idempotent forward migration, no candidate objects written into a GreenhouseStore DB | **REUSABLE VIA ADAPTER** (needs owner migration decision) |
| `cp03_conservation.py` | `PROPOSED_BOUNDED_CANDIDATE` | Snapshot-to-snapshot logical conservation: schema/DDL digest, row digests, `foreign_key_check`, `integrity_check`; never row counts alone | **REUSABLE AS-IS** (verification utility) |
| `cp04_backup.py` | `PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_BACKUP_RESTORE_POLICY` | SQLite online `Connection.backup` from a pinned read snapshot; refuses non-`p5-*` `/tmp` subjects — cannot touch an owner database | **REUSABLE VIA ADAPTER** |
| `cp04_restore.py` | `PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_BACKUP_RESTORE_POLICY` | New private `p5-cp04-restore-*` target, exclusive create, rejects symlink/hardlink/path substitution, verifies bytes+SHA256 before use, fail-closed activation | **REUSABLE VIA ADAPTER** |

New P5 dependencies introduced: **none**. P5 does not create a second production identity database, a separate backend, a competing authorization engine, a duplicate device-grant authority, an unapproved PostgreSQL migration, or an approved password/token policy.

## 5. Adoption matrix (bounded, required elements)

| Source file / symbol | Blob | Original requirement IDs | Actual active consumer | Reuse | Current authority | Required new tests | Migration / rollback impact | Shared-path write justification |
|---|---|---|---|---|---|---|---|---|
| `cp02_principal.FixturePrincipalProvider` / `resolve` | in `4526493a…` | P5-T01, T02, T06; A6-G01, G02, G03, G08; A6-D03, D04 | none (lane-only) | **Rejected as authority**; fixture only | not authoritative | must never be registered as a production provider | none | none — no shared write proposed |
| `cp02_authorization.op_*` / `decide` | in `4526493a…` | P5-T02..T06; A6-G05, G17; A6-D06, D07 | none (lane-only) | Adapter | proposed | authorized / missing / wrong-tenant / wrong-role / IDOR / nested mismatch / revoked-before / operation-first / restart | forward-only; no rollback path proven for shared source | requires owner role+membership policy first |
| `cp03_migration.migrate` / `validate_source` / `validate_candidate_destination` | in `4526493a…` | P5-T07..T09; A6-G09..G12 | none | Adapter | proposed | nonempty representative DBs, FK/unique/index, invalid refusal, rollback | four families; `user_version` marker | needs Central migration decision |
| `cp03_conservation.*` | in `4526493a…` | P5-T08 | none | **As-is** | proposed | logical digests, unchanged-table byte identity | read-only | none |
| `cp04_backup.backup_snapshot` | in `4526493a…` | P5-T10; A6-G13 | none | Adapter | proposed | WAL-consistent snapshot under concurrent writer | add-only artifacts in temp root | needs policy decision |
| `cp04_restore.restore_backup` / `activate_restored_authority` | in `4526493a…` | P5-T10, T11; A6-G14 | none | Adapter | proposed | corrupt/incompatible refusal, revocation/history conservation, activation refusal | new target only; never overwrites | fixture marker is **not** a restoration policy |

## 6. Historical evidence accounted, not re-run

- P5 reported **326/326** P5-specific passes and **266** focused governing passes; original external failures/skips retained.
- The **six** specific P5 shared obligations were subsequently accounted for in the F05 Central review and the owner record (`43_*` §4). They are **not** re-run merely because P5's original handoff keeps historical `PARTIAL` wording.
- Their acceptance is **not** `A6_INT_01`. `A6_INT_01` remains open — see `s01-cp03-a6-int-01/A6_INT_01_STATUS.md`.

## 7. P2 / P4 contract impact

| Lane | Impact |
|---|---|
| **P2 Flutter** | P5 `P2_DISCREPANCY_REGISTER.md` records role/session/DTO discrepancies. P2 remains a **mock/development** package (`production:false`). No P2 contract is changed by this review. |
| **P4 Embedded** | P4 device identity is **not** an implemented production contract. `cp02_authorization` expects server-owned device principals; P4's current package cannot supply them. No P4 contract is changed. |

Both remain external dependencies recorded in the interface-gap register.

## 8. Disposition

```text
P5_FINAL_SUBJECT_VERIFIED=PASS
P5_FULL_IMPORT_SCOPE_BYTE_AUDIT=PASS (288/288 files, 0 mismatch, 0 symlink, 0 traversal, 0 duplicate)
P5_ACTUAL_ADOPTION=NOT_PERFORMED_REVIEW_ONLY
P5_BRANCH_MERGED=FALSE
P5_CHERRY_PICKED=FALSE
P5_SHARED_SOURCE_WRITES=0
FIXTURE_PRINCIPAL_EXPOSED_AS_AUTHORITY=FALSE
```

**Why adoption is not performed:** actual reuse requires an owner-approved human/device principal, role, membership, session and revocation policy (`A6-D03`, `A6-D04`, `A6-D07` are owner-pending), plus applicable A6 authority qualification. Implementing shared G01 source before those decisions exist would require inventing credential policy, which the directive forbids.
