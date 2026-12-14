# P7 CP01/R1 path allowlist and write-boundary result

## Sole source-tree write allowlist

Only these active-root subtrees are authorized and used for CP01/R1 deliverables:

1. `docs/M3/parallel/P7-alerts-notifications/**` — status, source/requirement crosswalks, interfaces, change record, manifest, and CP01/R1 evidence.
2. `scripts/parallel/p7_alerts_notifications/**` — isolated CP01 candidate adapter, R1 scope/evidence-proposal seam, standard-library runner, and fail-and-restore mutation drivers.
3. `tests/parallel/p7_alerts_notifications/**` — the original 22 CP01 tests and 23 R1 adversarial test methods.

The P7 docs, scripts, and tests namespaces were absent in the entry tree. No file in production routes/workers, shared config/dependencies, central documents, other lanes, databases/migrations, protected state, or physical hardware was written. No dependency or system library was installed. No pytest/canonical runtime was built. `PYTHONDONTWRITEBYTECODE=1` was used for CP01/R1 runs to prevent cache writes.

## Verified boundary

- Entry inspection recorded a clean worktree before the first CP01 write; see `evidence/CP01/ENTRY_BINDING.txt`.
- The historical CP01 path inventory is retained at `evidence/CP01/ALLOWLIST_CHECK.txt`. The final R1 worktree/index allowlist and manifest check is recorded at `evidence/R1/R1_ALLOWLIST_CHECK.txt`.
- The CP01 adapter imports only standard-library modules plus the pinned F02-C contract vocabulary module `iot.f02c_contracts`; the R1 seam imports no route, provider, queue, persistence, or actuation boundary. The R1 candidate remains synthetic/non-dispatchable. AST boundary controls are inventoried in the dedicated test suite.
- Git fetch/deepen/unshallow actions were read-only history retrieval in local Git metadata. CP01 did not move P7/Central refs; historical snapshots and ancestry are preserved in `evidence/CP01/`.
- The literal untracked paths `.../STATUS.md` and `...R1_SOURCE_COVERAGE_MATRIX.md` were verified to contain only `...`, archived byte-for-byte in `evidence/R1/UNEXPECTED_PATHS_RECOVERY.md`, then removed; neither entered the index or manifest.
- Final R1 allowlist verification reports zero changed paths outside the three roots. The allowlist is a write-scope boundary, not proof of G04 acceptance or production qualification. Any later changed path outside these subtrees is a stop-and-review condition.