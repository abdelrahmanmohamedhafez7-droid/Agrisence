# P8 CP03 synthetic publication status

**Disposition:** Part A record reconciliation and authenticated closeout readback passed. Independent Central granted bounded CP02-R2 technical acceptance; formal CP02 acceptance remains pending Central adoption. CP03 synthetic backup/restore and bounded artifact-verifier controls are executed and published pending Independent Central review. This is not formal CP03 acceptance, M5 completion, or final-release acceptance.

- Execution branch: `arena/21be6054-agrisence`; R2 entry subject: `faddc4e89b0571011ec49597222135b29528f810`.
- Official P8 ref remained at its accepted CP01 entry `1e7880fb94c1114c6f06cf39a3ba97c8210e618c`; no advancement is authorized.
- CP01 acceptance and its original manifest hash are preserved. CP02 R1 evidence remains preserved under `evidence/P8-CP02-R1/`; the original CP02 manifest identity remains in history.
- R2 defect closure covers profiles/register semantics, non-mapping and non-echoing validation, cgroup fail-closed allocation, read-only runtime observations, source/artifact path-length-hash identity, and a complete active handoff manifest. See `CP02_R2_CORRECTION_MATRIX.md`.
- C08 per-wheel 768 MiB remains **NOT_EXECUTED / UNAVAILABLE**. Unknown resource constraints remain unknown; host observations do not substitute for allocation.
- Arena-local R2 focused controls: **37/37 passed**; bounded CP01 regression: **28/28 passed**. Exact commands, interpreter, node IDs, logs and JUnit are preserved in `evidence/P8-CP02-R2/`. Three disposable counterfactual guard-bypass mutations were rejected by assertions.
- No backend-wide regression, install, native recovery, actual staging, deployment, merge, owner DB access, secret-store access, or actuation is in scope or claimed.
- Arena and Central results are distinct. Arena exact R2: 37/37 focused plus CP01 28/28. Central R2: 65 collected, CP01 28 pass, CP02-R2 36 pass, one environment-related `FileNotFoundError` in patch-only checkout missing protected `main.py`; five static source assertions were subsequently checked through authenticated GitHub. Not a complete 65/65 executable pass. Central granted bounded technical acceptance. Earlier Central R1 user report remains separately preserved.
- Current reconciled inventory target is 65 unique nodes (28 CP01, 37 CP02-R2); historical initial CP02/R1 populations are retained separately, not added to the unique total.

See `STATUS.json` and `evidence/P8-CP02-R2/` for machine-readable state and exact local evidence.

- CP03 synthetic suite: **12/12 passed**; actual rehearsal used a disposable SQLite WAL fixture and synthetic artifact fixture. See `evidence/P8-CP03-SYNTHETIC/` for JUnit, exact results, and safety boundaries.
- SQLite backup and restore use the online backup API, read-only sources, exclusive new destinations, integrity checks, and logical digest comparison. The verifier checks explicit manifest membership, size, SHA-256, traversal/symlink rejection, and resource bounds; it is read-only.
- Pending owner decisions remain: `FINAL_DATABASE_ENGINE`, `BACKUP_STORAGE_LOCATION`, `BACKUP_ENCRYPTION_AND_KEY_CUSTODY`, `BACKUP_RETENTION`, `RPO`, `RTO`, `ACTUAL_BACKUP_SCHEDULE`, `PRODUCTION_RESTORE_AUTHORIZATION`, and `DEPLOYMENT_PROFILE`.
- CP03 did not access owner/production databases or credentials, install packages, use network/services, run migrations, stage, deploy, tag, merge, dispatch externally, or actuate hardware. Official P8 remains at CP01 `1e7880fb94c1114c6f06cf39a3ba97c8210e618c`.
