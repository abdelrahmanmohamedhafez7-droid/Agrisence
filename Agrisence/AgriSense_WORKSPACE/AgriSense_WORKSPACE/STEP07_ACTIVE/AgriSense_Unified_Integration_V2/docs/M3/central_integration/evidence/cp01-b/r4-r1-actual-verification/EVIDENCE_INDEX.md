# R4-R1 actual corrective verification — evidence index

| Path | Purpose | Status |
|---|---|---|
| `ENVIRONMENT_AND_SCOPE_ASSESSMENT.json` | Entry identity, prior manifest checks, read-only runtime/storage inspection and non-execution state | Initial; update append-only as observations change |
| `R4-R1-STATIC-REVIEW.md` | Static R4-A through R4-D findings and safe verification boundaries | Initial source review |
| `reconstruction-plan.json` | Single authorized private runtime reconstruction plan and exact pins | Ready; not started |
| `commands/reconstruct-runtime-once.sh` | Guarded one-attempt recovery procedure; verifies prior manifests and reviewed source build hashes, pins all 11 archives, captures candidate worktree/runtime build logs and actual exit, and forbids application dispatch | Ready; not started |
| `PUBLISHED_SHA256SUMS` | Manifest for this evidence subtree | To be generated before publication |

## Scope reminder

All new tracked files for this task are confined to this directory. The preceding `r4-s3-causal-resolution/` and historical failed-execution evidence remain unchanged. This index does not claim an accepted runtime, fresh authority, application execution, S3 rerun, integrated S4 acceptance, or S5 authorization.
