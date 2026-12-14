# P8 CP02-R2 status

**Disposition:** R2 correction candidate; pending independent Central review. No formal CP02 acceptance, runtime qualification, staging authorization, or deployment is claimed.

- Execution branch: `arena/21be6054-agrisence`; R2 entry subject: `faddc4e89b0571011ec49597222135b29528f810`.
- Official P8 ref remained at its accepted CP01 entry `1e7880fb94c1114c6f06cf39a3ba97c8210e618c`; no advancement is authorized.
- CP01 acceptance and its original manifest hash are preserved. CP02 R1 evidence remains preserved under `evidence/P8-CP02-R1/`; the original CP02 manifest identity remains in history.
- R2 defect closure covers profiles/register semantics, non-mapping and non-echoing validation, cgroup fail-closed allocation, read-only runtime observations, source/artifact path-length-hash identity, and a complete active handoff manifest. See `CP02_R2_CORRECTION_MATRIX.md`.
- C08 per-wheel 768 MiB remains **NOT_EXECUTED / UNAVAILABLE**. Unknown resource constraints remain unknown; host observations do not substitute for allocation.
- Arena-local R2 focused controls: **37/37 passed**; bounded CP01 regression: **28/28 passed**. Exact commands, interpreter, node IDs, logs and JUnit are preserved in `evidence/P8-CP02-R2/`. Three disposable counterfactual guard-bypass mutations were rejected by assertions.
- No backend-wide regression, install, native recovery, actual staging, deployment, merge, owner DB access, secret-store access, or actuation is in scope or claimed.
- Arena and Central R1 results are distinct: Arena reported CP01 28/28 and R1 26/26; Central's user-reported R1 review was 25 passed and one environment-related `FileNotFoundError` in a patch-only checkout missing protected `main.py`, therefore not a complete independent pass. No R2 Central review has been received.

See `STATUS.json` and `evidence/P8-CP02-R2/` for machine-readable state and exact local evidence.
