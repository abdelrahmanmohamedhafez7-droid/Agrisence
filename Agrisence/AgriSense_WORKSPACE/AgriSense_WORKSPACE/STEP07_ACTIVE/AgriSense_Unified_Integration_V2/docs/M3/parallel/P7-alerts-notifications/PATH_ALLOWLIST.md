# P7 path allowlist and Directive 16 CP05 write-boundary result

## Current Directive 16 scope and result

Only these active-root subtrees are authorized for CP05 deliverables and any scoped publication:

1. `docs/M3/parallel/P7-alerts-notifications/**` — CP05 status, changelog, source/interface/requirement/path records, final handoff, and evidence/manifest envelopes.
2. `scripts/parallel/p7_alerts_notifications/**` — existing bounded P7 executable subject; frozen and unchanged by CP05.
3. `tests/parallel/p7_alerts_notifications/**` — existing bounded P7 tests/fixtures; frozen and unchanged by CP05.

CP05 changed documentation/evidence only. No production route/worker/service, shared configuration/dependency, database/migration, CI/deployment, Central or other-lane path, protected state, or physical hardware was written. The one fresh complete run used `PYTHONDONTWRITEBYTECODE=1`; no executable or generated runtime artifacts were added.

The initial CP05 candidate commit `f55a58baab0e7caae69dfd3ffc92c622812578a2` was published non-force only to the existing `refs/heads/arena/f1a30657-agrisence` execution ref, and authenticated readback verified it. At that readback the official P7 ref remained at accepted CP04 `bf4883e76336ccb3c6ca07b33269916bffc1f87e` and `main` at `d80f903eb4d980c8e21d64447c31fc904f860a86`; see `evidence/CP05/CP05_PUBLICATION_READBACK.json`. This documentation/evidence closeout remains scoped to the same allowlist; the latest execution-ref identity is intentionally obtained from live readback rather than embedded recursively. Do not advance the official P7 ref. No PR, merge, Central integration, production operation, live delivery, GPIO, or physical actuation is authorized or claimed. This path boundary is not proof of full P7/G04 acceptance.

The two untracked recovery patch sidecars remain byte-identical, unstaged, excluded from the CP05 manifest and publication; neither was applied. Historical CP01–CP04 scope/evidence sections below are preserved as point-in-time records and are superseded only for current CP05 status by this Directive 16 section.

## Historical CP01/R1 allowlist snapshot (retained)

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

## Directive 05 CP02 write boundary

Directive 05 extended work only within the same three roots: `docs/M3/parallel/P7-alerts-notifications/**`, `scripts/parallel/p7_alerts_notifications/**`, and `tests/parallel/p7_alerts_notifications/**`. CP02 added the isolated synthetic-only lifecycle candidate, its dedicated tests/qualification driver, and CP02 evidence. Production/shared routes, workers, databases/migrations, registries, dependencies, central docs, other lanes, CI/release/deployment, and physical paths remain read-only. The two untracked historical R1 recovery patches are deliberately excluded from staging, manifests, and publication; fresh before/after protected-ref snapshots are recorded under `evidence/CP02/`.

## Directive 06 CP02-R1 write and publication boundary

Directive 06 keeps the exact same three active-root allowlist and authorizes only finite CP02-R1 corrections, their isolated tests/qualification evidence, a separate R1 manifest envelope, and scoped publication of the qualified increment to `refs/heads/arena/f1a30657-agrisence` without force. The official `refs/heads/parallel/p7-g04-alerts-notifications` must remain at accepted CP01 unless separately authorized. CP03/CP04/CP05, production/shared paths, canonical-runtime changes, Central integration, PR/merge, and physical paths remain outside scope. The pre-R1 CP02 manifest and its artifacts are byte-preserved. Both historical R1 recovery patches remain untracked, unstaged, and excluded from the current manifest and any publication.