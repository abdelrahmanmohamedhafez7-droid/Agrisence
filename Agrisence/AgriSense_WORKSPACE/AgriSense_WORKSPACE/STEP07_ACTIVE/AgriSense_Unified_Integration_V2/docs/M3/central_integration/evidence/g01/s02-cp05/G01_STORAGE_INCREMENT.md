# S02-CP05 — Real G01 Storage Adoption Increment

**Checkpoint:** `S02-CP05_REAL_G01_STORAGE_ADOPTION_INCREMENT`
**Date:** 2026-12-17
**Execution ref:** `arena/92fe256e-agrisence` @ entry `9b374469c247debd7b99bd2e544d27b9d8534091`

```text
IMPLEMENTED_CANDIDATE=TRUE
HOST_TESTED=TRUE
NATIVE_QUALIFIED=FALSE
AUTHORITATIVE_REUSE_ACCEPTED=FALSE
G01_AUTHORITY_ACTIVATED=FALSE
G01_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW
```

---

## 1. What was imported, and how

The exact manifest-audited P5 primitives were imported from the final P5 execution subject by checking out the specific paths — **bytes unmodified**, no branch merge, no cherry-pick.

| Item | Value |
|---|---|
| P5 subject commit | `5cc059968237dd4ef87b4fdd90746bef876bad7e` |
| P5 tested executable | `35667a14965daa19f6edab97628c30f23ca0929c` |
| P5 tested tree | `df935acc37e06e5e318af6f7803959d6647a711c` |
| Files imported | **83** (41 script modules, 26 test modules, 16 governing docs) |
| Verified identical to subject | **83 / 83** |
| Map + per-file blob/SHA-256 | `G01_P5_IMPORT_MAP.json` |
| P5 branch merged | **no** |

Only the necessary executable, test and governing-document files were taken; no unrelated files were imported to inflate the package, and no P5 historical campaign was re-run.

## 2. Second authoritative store not created

`R/services/g01/storage_adoption.py` is a thin **policy and provenance adapter**. It imports the primitives and adds G01 boundaries. It contains no schema, no second storage engine, no competing authorization, and no reimplementation of migration/conservation/backup/restore.

## 3. Adopted primitives and symbols

| Primitive | Blob | Adopted symbols | Reuse |
|---|---|---|---|
| `cp03_conservation.py` | `096e5a9c…` | `verify_migration`, `encode_row`, `_row_digest_from_rows` | **as-is** (verification utility) |
| `cp03_migration.py` | `d34ec49d…` | `identify_source`, `describe`, `migrate`, `validate_source`, `candidate_state`, `require_strict_connection` | **via adapter** |
| `cp04_backup.py` | `0b012bd1…` | `backup_snapshot`, `assert_admissible_backup_source`, `snapshot_view`, `build_manifest`, `runtime_identity` | **via adapter** |
| `cp04_restore.py` | `0de6be97…` | `restore_backup`, `verify_restored_state`, `verify_history_protections`, `classify_activation`, `activate_restored_authority` | **via adapter**, activation refused |
| `cp02_principal.py` | `52d07c0d…` | `FixturePrincipalProvider` and the fixture resolution seam | **NOT adopted** — fixture-only, never an authentication authority |
| `cp02_authorization.py` | `a5afadbf…` | `op_*` decision functions | imported and audited, **not wired** to any route |

`FixturePrincipalProvider` is not exposed by the adapter, is not imported by it, and remains unreachable as real authentication.

## 4. G01 boundaries enforced by the adapter

| Boundary | Mechanism | Consequence |
|---|---|---|
| Disposable subjects only | `assert_disposable_subject` requires the path to resolve under the OS temp dir **and** to be a `p5-*` subject | the owner's database can never be reached; the repository path is refused |
| No authority activation | `activate_authority` always raises `AuthorityActivationRefused`; restore results are checked for `authority_activated is False` | a restored database never becomes authoritative |
| Artifact self-verification | backup artifact bytes + SHA-256 recomputed and compared to its own manifest | a mismatched artifact fails closed |
| Restore verification | restored state, schema, history protections and logical digests compared to the manifest | incompatible or corrupt input is refused |

## 5. Executed tests (host)

| Item | Value |
|---|---|
| Command | `python -m pytest tests/g01/ -q` |
| Environment | host CPython **3.11.2**, SQLite **3.40.1**, pytest 9.2.0 |
| Result | **62 passed, 0 failed, 0 errors, 0 skipped**, exit **0** |
| JUnit | `s02-cp02/junit-g01-host.xml` |

Storage-specific controls (14) in `R/tests/g01/test_storage_adoption.py`:

| Control | Result |
|---|---|
| Representative **nonempty** migration, conservation-gated (`pre_commit_enforced`), version → 2, every pre-existing row preserved | PASS |
| Unknown/incompatible source refused, not migrated | PASS |
| Migration failure **rolls back** — version not stamped, row counts unchanged | PASS |
| Migration idempotent on the same subject | PASS |
| WAL-consistent backup matches its manifest; source unchanged | PASS |
| Backup pinned to its snapshot — a real post-snapshot commit (the forward migration) is **absent** from the artifact | PASS |
| Isolated restore verifies logical state; never activates authority | PASS |
| Corrupt artifact rejected | PASS |
| Wrong expected manifest identity rejected | PASS |
| `activate_authority` always refuses (with and without a manifest label) | PASS |
| Non-disposable subject refused | PASS |
| Owner repository path never a subject | PASS |
| Status separates candidate/host/native/authoritative | PASS |
| Provenance blobs match the imported files | PASS |

## 6. Policy-independent work performed vs production authority

Performed **without** activating any unresolved production authority:

- versioned representative nonempty migration on disposable subjects;
- logical row and digest conservation (the primitive's own pre-commit gate);
- transaction rollback and idempotence;
- WAL-consistent disposable backup with snapshot pinning;
- isolated, verified restore with corrupt/incompatible refusal;
- immutable history and authority-state digests compared across restore;
- no restored-authority activation.

**Not** performed, because it would require inventing unapproved policy: production storage engine selection, deployment topology, retention/deletion, credential enrollment, role/membership policy, RPO/RTO, production cutover.

## 7. Remaining owner decisions (the full surface, not a reduction)

The A6 G01 decision packet surface is ten items, not three:

| ID | Decision | Status |
|---|---|---|
| D01 | storage engine | open — SQLite substrate preserved; no production engine migration |
| D02 | deployment topology | open |
| D03 | human authentication / session strategy | **open — blocks human principal activation** |
| D04 | human/device credential model | **open** |
| D05 | enrollment and revocation | open |
| D06 | transport principal propagation | open |
| D07 | tenant membership and role policy | **open** |
| D08 | retention / deletion | open |
| D09 | backup and RPO/RTO | open |
| D10 | migration maintenance / rollback | open |

R25 G01-relevant requirements were reconciled against actual implemented source: the parts that are storage/authorization-primitive level are now host-tested; the parts that depend on the owner-pending identity policy remain explicitly open. G02-dependent requirements are **preserved and not relabelled**. No G02 implementation was started. No dummy inventory modules were added.

## 8. Ledger

```text
G01_STORAGE_INCREMENT_IMPLEMENTED=IMPLEMENTED_CANDIDATE_HOST_TESTED
G01_MIGRATION_TESTS=PASS (4 controls)
G01_BACKUP_RESTORE_TESTS=PASS (5 controls)
G01_AUTHORITY_ACTIVATED=FALSE
G01_OWNER_POLICY_DECISIONS_PENDING=10_OF_10_TRACKED (D03/D04/D07 block human principal activation)
G01_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW
P5_FIXTURE_PRINCIPAL_EXPOSED_AS_AUTHORITY=FALSE
SECOND_AUTHORITATIVE_STORE_CREATED=FALSE
```
