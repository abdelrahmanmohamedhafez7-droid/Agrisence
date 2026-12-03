# CP01-B R4-R1 actual corrective verification — source review checkpoint

## Provenance and boundaries

This is an additive checkpoint under the new `r4-r1-actual-verification/` evidence subtree. It does not modify the earlier `r4-s3-causal-resolution/` subtree, the historical 172-entry failed-execution evidence, application/test sources, protected state, scientific artifacts, or frozen lanes. The execution/publication branch is `arena/b7904c38-agrisence`; the required entry was `022484cf39c0723ed9be0fdae4ca264a55fb58d7` (`e1031bb7a8495422cb764511a2b7a144308b02a7`), parent `f4f6d60d0f4374e9bae661b39affd1a82cb58ce4`.

Read-only inspection reconfirmed the R4 payload manifest (13 entries; SHA-256 `fc305eb85444e5e89b02607987ab924bf54b218698dee6b0a17764edb4841041`) and failed-execution manifest (172 entries; SHA-256 `14bfd5d2e188869e8d8a3d559f0dff280dbde0a9352cdff67ea70e3784189072`). Both manifests pass. No application code was imported or executed.

## Runtime and storage

The previously named attempt root/runtime is absent. The prior R2 private rebuild is recorded as rejected because its actual GLVND `libGL` and `libGLX` SHA-256 identities did not match the reviewed pins; that runtime is not reusable. This R4-R1 task has not yet started reconstruction. The task permits at most one reconstruction using the reviewed, pinned sources and exact dependency/native/preflight checks.

The sandbox exposes an x86_64 ext4 root, 2 CPUs, about 3.7 GiB cgroup memory and about 19 GiB free at inspection. Python 3.11.2 and the required native build tools/dependencies are present. Read-only path/mount inspection found no officially documented or mounted durable private artifact store; no persistence guarantee is claimed. The bounded private local attempt root, if used, will be owner-only and outside the repository. Runtime binaries, source archives, package caches, venvs, models, databases and other private runtime data will not be tracked or uploaded. This storage discovery is not treated as a reason to stall source hardening.

## Static findings and R4-R1 verification design

### R4-A: accounting and calendar behavior

R4's calendar controls are reference arithmetic only. They do not import production modules, use a SQLite database, or establish the farm's selected trusted timezone. The preserved causal analysis is explicitly partial. R4-R1 must create a private synthetic SQLite database, use the production direct/HTTP/workflow call paths, preserve exact persisted rows and effective policy/dose, and independently calculate expected same-day and midnight-boundary accounting. It must attest the actual trusted farm-location configuration and effective timezone. No production arithmetic or timezone behavior will be changed.

### R4-B: isolation composition

Static source review preserves A3 as sole assignment allocator and the safety boundary. `a3_run.py` strips caller `PYTHONPATH` and reserved database variables and invokes Python with `-E -s -S -B`; `a3_launch.py` constrains `sys.path`, keeps its own launcher directory first, defers backend exposure until the A3 gate passes, and uses the A3 pytest plugin before collection. The separate `pytest_db_isolation` helper therefore cannot be assumed to import in the child, and a broad environment path or second DB allocator is prohibited. Actual verification must demonstrate the helper's exact import/activation order, child import path behavior, same assigned `state.sqlite3`, SQLite audit guard, report export/cleanup before A3 post-state, immutable fixture handling, and parent/runtime/assignment correlation. No frozen A3 file or test helper has been changed.

### R4-C: candidate strict preflight

The prior strict audit entrypoint assumes A1's exact historical runtime root/cache layout and is not candidate-portable. The genuine owner/mode/realpath, required-cache, protected-default-DB, build-tools identity and actual runtime/native checks must remain. Do not create fake A1 paths or cache markers, edit the frozen audit, or run its historical `main`. Implement a separate candidate-specific preflight that measures the current private root and is explicitly tied to the current source/tree and fresh R4-R1 assignment. Control-only commands/evidence remain disjoint from application dispatch authority.

### R4-D: execution authority and exits

The published R4 stage driver/protocol and their synthetic controls establish only non-application protocol behavior. Actual execution authority must bind fresh measurements for clean source inventory and protected identities, qualified runtime, protocol/driver/verifier/orchestration, strict application command allowlist, assignment and non-replayable attempt, and all parent/child/runtime/assignment/report identities. Every producer, wrapper, logging, verifier, semantic, postcondition, stage, and enclosing exit must be captured from the actual process. Missing, malformed, stale, replayed, contradictory or nonzero mandatory evidence must fail closed. The enclosing exit must be observed by a trusted caller, never inferred from an internal exit file.

## Current state

`NEW_RUNTIME_RECONSTRUCTION=NOT_STARTED`
`RUNTIME_QUALIFICATION=NOT_ESTABLISHED`
`FRESH_APPLICATION_AUTHORITY=NOT_ISSUED`
`APPLICATION_EXECUTION=NOT_STARTED`
`ACCOUNTING_REPRODUCTION=NOT_RUN`
`A3_COMPOSITION=NOT_RUN`
`CANDIDATE_PREFLIGHT=NOT_RUN`
`ACTUAL_STAGE_EXIT_VERIFICATION=NOT_RUN`

This checkpoint records investigation and source-review progress only. It is not application execution, isolation verification, stage qualification, S3, full regression, S4 acceptance, or permission for S5.
