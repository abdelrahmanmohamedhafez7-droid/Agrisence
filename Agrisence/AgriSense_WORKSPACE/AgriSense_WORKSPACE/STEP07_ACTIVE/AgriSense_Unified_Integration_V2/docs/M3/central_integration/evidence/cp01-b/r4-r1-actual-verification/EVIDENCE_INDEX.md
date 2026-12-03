# R4-R1 actual corrective verification — evidence index

| Path | Purpose | Status |
|---|---|---|
| `ENVIRONMENT_AND_SCOPE_ASSESSMENT.json` | Entry identity, prior manifest checks, read-only runtime/storage inspection and non-execution state | Initial; update append-only as observations change |
| `R4-R1-STATIC-REVIEW.md` | Static R4-A through R4-D findings and safe verification boundaries | Initial source review |
| `reconstruction-plan.json` | Single authorized private runtime reconstruction plan and exact pins | One build attempt completed with observed exit 0; exact native identities still subject to candidate-specific gate; no retries |
| `reconstruction-progress.json` | Observed private reconstruction progress, archive/tool verification and current qualification phase | Build exit 0; candidate source preflight PASS; candidate runtime preflight pending; no application execution |
| `commands/reconstruct-runtime-once.sh` | Guarded one-attempt recovery procedure; verifies prior manifests and reviewed source build hashes, pins all 11 archives, captures candidate worktree/runtime build logs and actual exit, and forbids application dispatch | Invoked once; exit 0 observed; no application dispatch |
| `candidate-preflight-initial-control.json` | Preserves four fail-closed read-only preflight control exits and their parser/path/schema/reference repairs; no application effects | All four exits recorded; final control repair published |
| `commands/candidate_preflight.py` | Control-only candidate source/protected-state preflight for the clean private worktree | Rerun PASS after four control repairs; no application imports/process |
| `commands/candidate_runtime_preflight.py` | Candidate-specific read-only runtime identity, package, private-root and native-linkage gate; writes evidence only under the private attempt root | First report failed closed; corrected recipe hash control is prepared; rerun pending; no application dispatch |
| `candidate-runtime-preflight-control.json` | Records the malformed 63-character build-python hash pin, corroborating prior evidence, first report identity, measured native hash mismatches, and no-execution boundary | First control defect recorded; corrected gate rerun pending |
| `PUBLISHED_SHA256SUMS` | Manifest for this evidence subtree | Regenerated and verified before publication |

## Scope reminder

All new tracked files for this task are confined to this directory. The preceding `r4-s3-causal-resolution/` and historical failed-execution evidence remain unchanged. This index does not claim an accepted runtime, fresh authority, application execution, S3 rerun, integrated S4 acceptance, or S5 authorization.
