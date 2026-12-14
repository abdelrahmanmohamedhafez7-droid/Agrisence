# CP03-R1 validation report — synthetic-only candidate

## Disposition and subject

**Directive 07:** finite CP03-R1 corrections executed; candidate remains unaccepted. No CP03 formal acceptance, M5 completion, final release, runtime qualification, owner restore, or deployment authorization is claimed.

- Execution entry: `6f4e1b071cb82925b56cc2e891b8ff02b7b7d4d5`, tree `483d5d20a1f07c3891857884c65f2bcaff79a87d`, parent `3940e1e678c112503a020900d9057a44a0edf4ef`.
- Official P8 at entry: CP02 `3940e1e678c112503a020900d9057a44a0edf4ef`; it is not to advance under Directive 07.
- Formal CP02 acceptance is recorded separately at `evidence/P8-CP02-R2/INDEPENDENT_CENTRAL_FORMAL_ACCEPTANCE.md`.
- CP01/CP02 executable conservation is checked against the exact CP03-R1 entry commit before publication; only additive changes in the authorized P8 namespaces are intended.

## Actual exact-candidate regression

Working directory: repository root `/home/user/Agrisence`. Runtime: Python `3.11.2`, SQLite `3.40.1`, Linux x86_64 / glibc 2.36. The three independent bounded runners below were executed on the same candidate with `PYTHONWARNINGS=error::ResourceWarning`.

| Population | Collected | Passed | Failed | Errors | Skipped | Command runner | JUnit |
|---|---:|---:|---:|---:|---:|---|---|
| accepted CP01 verifier regression | 28 | 28 | 0 | 0 | 0 | `run_cp01_regression.py` | `evidence/P8-CP03-R1/cp01_regression.junit.xml` |
| accepted CP02-R2 preparation regression | 37 | 37 | 0 | 0 | 0 | `run_staging_tests.py` | `evidence/P8-CP03-R1/cp02_r2_regression.junit.xml` |
| CP03 original plus R1 suite | 62 | 62 | 0 | 0 | 0 | `run_cp03_synthetic_tests.py` | `evidence/P8-CP03-R1/cp03_r1.junit.xml` |
| **Total unique current nodes** | **127** | **127** | **0** | **0** | **0** | exact node union, no overlap | console logs and JUnit above |

The CP03 suite includes the 12 original CP03 identities plus **50 new CP03-R1 nodes**. The 65 accepted CP01/CP02 nodes were executed again, not silently counted from historical runs. Exact node lists, command text, logs, exit results and execution record are kept in this evidence directory. Resource warnings are treated as errors in the recorded full run; no unclosed SQLite connection warning occurred.

Independent Central's separate patch-derived CP03 observation remains distinct: 77 controls collected, 76 passed, one environment-related `FileNotFoundError` in an existing backend documentation check because protected `main.py` was absent. Central also independently ran the prior 12 CP03 tests and standalone rehearsal. Those observations are not added to this local execution count and are not represented as 77/77.

## Corrected synthetic rehearsal facts

`run_synthetic_rehearsal.py` creates its own private campaign `TemporaryDirectory`; no database or backup payload is stored in Git. The sanitized actual record is `evidence/P8-CP03-R1/synthetic_rehearsal.json`.

- SQLite WAL mode; **107,152 WAL bytes** were present when backup began.
- Fixture schema version 1, app ID `1345864497`, schema SHA-256 `c8dfde7ff76b9e786fec8c43723e42489297c28344a07ac1744297a3c5690bb4`.
- Table inventory: `synthetic_parent` 2 rows; `synthetic_child` 3; `synthetic_session_history` 2; `synthetic_audit_history` 3. All use deterministic synthetic values and include PKs, FKs, UNIQUE/CHECK constraints and audit/revocation history.
- Online SQLite backup artifact: **45,056 bytes**, SHA-256 `6185c9ab6e6143cf1c4cd7e2295b053c6878c58e0840b3144e55440d8b613d17`; backup format `p8-synthetic-sqlite-online-backup-v1`.
- Detached expected metadata was checked before SQLite opened the restore source or a restore stage was created: strict metadata schema 1, format, exact bytes/hash, fixture schema/app identity, schema hash, logical digest and per-table inventory.
- Backup and restore: `integrity_check=ok`, `foreign_key_check=[]`; restored logical digest/inventory matched the independently captured fixture expectation.
- A transaction-only parent row was not visible in the backup (`0` rows); the committed WAL-visible records were present. Source logical state after rollback matched the pre-backup state. Source file and backup artifact identities remained unchanged across restore.
- The raw-main-file-only disposable copy was rejected by the fixture identity/schema/integrity boundary and was not equivalent to the Online Backup API snapshot.
- Invalid/missing metadata, wrong outer hash/length, truncation, recomputed-outer-hash logical corruption, otherwise-valid SQLite with an orphan FK, unsupported `user_version`, logical inventory mismatch, existing/outside/symlink/traversal destinations, invalid SQLite, and a controlled interruption were rejected without publishing a failed restore destination. The controlled interruption left no stage file; pre-existing destination content was unchanged.

## Trusted release-manifest controls

`verify_release_candidate` takes separately supplied trusted expected identity; a package manifest cannot establish its own authority. It binds strict schema/version, release ID, repository ID/name, executable commit/tree, contract and registry SHA-256, exact required artifact set, byte lengths, hashes, modes/types, and nonempty qualification-evidence identities. Duplicate JSON keys/records, bool-as-int, wrong/missing/reduced/extra identities, unsafe paths, symlinks, bounds and missing evidence fail closed. A separately named content-only mode is clearly non-qualifying.

The positive case is a fully synthetic expected identity; **release_qualified, release_authorized, deployment_authorized and merge_authorized all remain false**. Negative controls and seven separately identifiable causal tests are mapped in `evidence/P8-CP03-R1/CP03_R1_CORRECTION_MATRIX.md`.

## Inventory, source pins, and boundaries

The pre-R1 remote-ref snapshot is preserved verbatim in `evidence/P8-CP03-R1/PROTECTED_REFS_BEFORE_R1.tsv` (SHA-256 `02edada7d3b2bc5f172863c2b91b87c48be82041d4257ca3f32b6f09af046624`). A fresh `git ls-remote --heads --tags origin` showed 39/40 refs unchanged from that snapshot. One unrelated branch, `refs/heads/arena/803721a2-agrisence`, advanced from `92db303f22dd012dcada5654212e24fb635568b8` to `2c67de5721e836dca81f85412daa5548d8a50786`; fetched commit metadata shows it is a descendant, authored independently at 2026-12-14 23:45:57 UTC (old snapshot commit 23:29:33 UTC). This is an out-of-band concurrent ref update, not modified or pushed by this work. It will not be reset. The execution ref was still at the CP03 entry commit when observed; official P8 remained exactly at accepted CP02. This concurrent movement is disclosed and excluded from the guarantee that all other protected refs remained unchanged.

- Production inventory validation: `INVENTORY_VALID`, 118 source records, 127 unique test records, 15 explicit exclusions.
- Source identities inspected at accepted CP02 commit `3940e1e678c112503a020900d9057a44a0edf4ef`: `services/persistence.py` blob `18cba2a37597fe061242392793b1277768287f76`; `iot/f02_database.py` blob `8b72f6ee983b6c0a7baaf34632127228e80717f3`; `iot/f02_schema.py` blob `6cc8bef382b91b583f295f1449488cb0dea3a45c`; `scripts/f02_b3_2_runtime/database_isolation.py` blob `40348bf4774e82020d126a53ecd3aa10b6d68a63`; and supported migration note blob `846b95bf25c2ffde8c163bc4e4e7b88b98f4e9b4`.
- No source/storage/migration/requirements/P1/CI/shared-lane file changed. The supported fixture is separate from application schemas.
- Nine pending decisions: `FINAL_DATABASE_ENGINE`, `BACKUP_STORAGE_LOCATION`, `BACKUP_ENCRYPTION_AND_KEY_CUSTODY`, `BACKUP_RETENTION`, `RPO`, `RTO`, `ACTUAL_BACKUP_SCHEDULE`, `PRODUCTION_RESTORE_AUTHORIZATION`, `DEPLOYMENT_PROFILE`.
- Not run: full backend regression, real model inference, service/broker startup, package installation, P1 recovery/runtime qualification, protected-image backup, owner/application DB, production restore, migration, staging, deployment, release tag, merge, Central integration or physical actuation. These are outside this directive's authority.

## Publication and authenticated readback

The candidate was published non-force to `refs/heads/arena/21be6054-agrisence`; the push advanced from `6f4e1b071cb82925b56cc2e891b8ff02b7b7d4d5` to `19648040635ee45b4d6f495fb492457848e160aa`. Authenticated fetch/readback confirmed exact commit, tree `943ab0a8282f465d98524628917d677f52a24b7f`, and parent. Readback independently recomputed `HANDOFF_MANIFEST.json` as 42,268 bytes, SHA-256 `cda3a663f0217ed1da6fdba7635ee96a6d9f372cc68acf4f03c53680c506ab8d`; the index-based active manifest audit passed at 152 candidate files, 150 listed, and two declared exclusions. Official P8 remained exactly `3940e1e678c112503a020900d9057a44a0edf4ef`. This is published pending Independent Central review; it is not CP03 acceptance.

## Failed attempt and correction

An initial direct helper smoke call passed a valid allocation but had not created the explicit `backups/` and `restores/` parent directories. The helper correctly refused the missing destination parent before opening/creating any destination. The runner and tests were corrected to create private campaign subdirectories explicitly before execution; no candidate source was mutated, no user data was touched, and the final commands/results above are from the corrected exact candidate.
