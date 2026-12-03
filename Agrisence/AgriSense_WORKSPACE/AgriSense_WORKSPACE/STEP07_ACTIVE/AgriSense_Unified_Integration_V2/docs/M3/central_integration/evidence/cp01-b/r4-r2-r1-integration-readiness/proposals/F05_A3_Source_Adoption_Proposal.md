# F05 — reviewable A3 source-adoption proposal (NOT applied)

Frozen A3 sources remain unchanged. This is a Central review proposal, not an authorized patch and not a future run authorization. Existing A3 remains the sole database-assignment authority. No caller-provided or arbitrary TMPDIR database is accepted as an assignment.

## Original source identities

The Git blob IDs are from the fixed candidate HEAD `2f6c8948eef23ff94b3186d0f4be9f5f5bd3024a`; worktree SHA-256s are preserved separately in `proposals/F05_A3_Source_Adoption_Proposal.json`.

| Order | Frozen source | Role | Adoption intent |
|---:|---|---|---|
| 1 | `scripts/f02_b3_2_runtime/parallel_a3/a3_bootstrap.py` | earliest in-process import tripwire and pre-import gate | only after independent outer approval, invoke it before any app import; preserve tripwire and fail-closed guard semantics |
| 2 | `scripts/f02_b3_2_runtime/parallel_a3/a3_db_guard.py` | trusted assignment-root, pth-baseline, startup and post-state checks | preserve unchanged as A3's owner of DB assignment and mandatory safety predicates |
| 3 | `scripts/f02_b3_2_runtime/parallel_a3/a3_run.py` | creates A3 assignment, environment, child invocation and outer post-state validation | retain the allocated assignment identity; add only reviewed evidence forwarding and host-only control mode, never caller DB path override |
| 4 | `scripts/f02_b3_2_runtime/parallel_a3/a3_launch.py` | launch/dispatch boundary and runtime/PTH checks | insert an allowlisted stage selector ahead of existing dispatch; existing application-mode dispatch stays disabled until a separately signed approval and Central adoption |
| 5 | `scripts/f02_b3_2_runtime/parallel_a3/a3_pytest_plugin.py` | pytest lifecycle hooks and app/store binding call | no pytest mode from control-only path; preserve current guard-before-collection order |
| 6 | `scripts/f02_b3_2_runtime/database_isolation.py` | disposable S3 root contract, SQLite audit hook, exact store binding | preserve exact A3 assignment and immutable fixture allowlist; no TMPDIR-to-DB inference |
| 7 | `scripts/f02_b3_2_runtime/pytest_db_isolation.py` | isolation plugin import and actual app binding | not loaded by the control-only substitute; future application-approved mode only |

## Proposed call order

1. Trusted outer process verifies immutable candidate HEAD/tree, protected files, archive/recipe pins, native measurement, command-spec digest and trusted approval object. Correlation IDs alone are explicitly not authorization.
2. In a future A3-adopted mode, outer process requests exactly one A3 assignment through `a3_run`'s existing assignment allocator; it supplies no DB path and does not create an owner-local path.
3. A3 derives the environment and writes its assignment path; the new outer protocol records that path as evidence but cannot alter it.
4. `a3_launch` validates required runtime/PTH state; `a3_bootstrap.enter_guarded_context()` and `a3_db_guard.preimport_gate()` run before application imports.
5. A3's existing DB guard verifies its assigned path and startup state. Only then may a separately authorized future application mode enter app code.
6. For S3 pytest only, `pytest_db_isolation` first validates A3-provided isolation environment and installs `database_isolation.install_sqlite_open_guard`; then the plugin imports app/store and `verify_store_binding` checks configured path, actual store path and SQLite `PRAGMA database_list` main path.
7. Child writes raw post-state. The A3 outer `a3_run` parent independently observes child exit and rederives all mandatory predicates; composed verifier validates exact JUnit and inventories. Every failed, missing or malformed observation blocks downstream stages.
8. On any failure at any boundary, preserve reports and stop. No retry-by-relabel, application execution, destructive cleanup or owner DB write is implied.

## Proposed source hash identities

For this proposal, “proposed SHA-256” means hash of the per-file adoption-delta specification bytes in the JSON record; it is **not** a hash of an unapplied A3 source file. This makes the proposal exactly reviewable without falsely claiming a patch or mutating frozen A3. Central approval must produce an actual diff and new source blob/hash before adoption.

## Helper/dependency trust

- `r1prep` helpers are untrusted control code until their own digest is measured by a trusted outer process. They cannot mint Central approval or authenticate their own results.
- Python stdlib (`subprocess`, `hashlib`, `json`, `pathlib`, `sqlite3`) is used only as host-control functionality in this work; the helper itself is not part of A3 trust until reviewed and pinned.
- Existing A3 sources are the trusted source to preserve assignment, PTH, startup and post-state semantics; they do not themselves supply Central signing authority.
- The host-only SQLite check uses a subprocess to import only `database_isolation.py`, and checks a real stdlib SQLite audit event against an assigned temporary path and an external path. It did not import `api.app`, initialize a production store, run pytest, or write a repository database.

**Disposition:** proposed source adoption only; frozen A3 source edits `0`; actual A3 invocation `0`; application imports `0`; application authority `NOT_ISSUED`.
