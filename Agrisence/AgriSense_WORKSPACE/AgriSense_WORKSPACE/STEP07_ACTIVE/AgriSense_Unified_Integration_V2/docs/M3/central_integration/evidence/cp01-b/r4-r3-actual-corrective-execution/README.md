# Central CP01-B R4-R3 — bounded source adoption and actual corrective execution

CHECKPOINT=`CENTRAL_CP01_B_R4_R3_BOUNDED_SOURCE_ADOPTION_AND_ACTUAL_EXECUTION`
ENTRY_HEAD=`09f259658fbf71864a385af0fa6f2604d22c2940`
ENTRY_TREE=`27500e8545de43bc2883e610bd989c5d62110738`
ENTRY_PARENT=`7a7e6e6822bd644d3aee8de7666848e1ea4558da`

This is Central's explicitly authorized bounded continuation. Historical evidence is retained in place. R1's 21-entry manifest verifies at SHA-256 `e9ded5e7d6007bdcc77ef1d98b4ee00fb407736ee8d9cd5aeb46766be2c01d23`; the prior preparation's 140-entry manifest verifies at `22a9d0a6456e0019fffa8f6de1dc88c252a89d292ead13437dbe9b560a510fb9`. Historical S3 remains 3,795 collected, 3,778 passed, 17 failed, pytest exit 1, composed verifier FAIL; full regression was not run. Nothing here relabels that result.

## Source adoption

Before edits, `authorized-source-identities-before.json` records the five allowed source paths' actual HEAD Git blob IDs and worktree SHA-256 digests. The implemented integration is limited to the four necessary files `a3_run.py`, `a3_launch.py`, `a3_pytest_plugin.py`, and `database_isolation.py`; `pytest_db_isolation.py` remains unchanged. `a3_run.py` exclusively pre-creates its assigned file and supplies the reviewed private-root/report/TMPDIR layout expected by the existing helper. The unified diff and proposed-source hashes are preserved in `source-adoption.diff` and `authorized-source-identities-after.json` (current local, uncommitted candidate; hashes in the identity record). The adopter host-control file has eight passing checks. The full A3 finite control suite was also attempted with host Python 3.11 before runtime reconstruction and returned 82/113 with 31 runtime-dependent failures; these are preserved in `a3-controls-host.jsonl` and summarized in `prebuild-source-controls.json`. This is not a qualified-runtime result and does not establish a source regression or PASS.

A3 remains the only DB allocator. A3 creates the unique assignment and `state.sqlite3` path. Before importing pytest or application code, the A3 launcher imports the exact existing `database_isolation.py` from `scripts/f02_b3_2_runtime/` after rejecting any preloaded module, validates the exact A3 assigned path and private roots, and installs the stdlib SQLite audit hook. The hook allows only A3's assigned DB, private test-owned `TMPDIR` files, in-memory DBs, and the existing exact hash-pinned immutable read-only fixtures; outside-root and writable fixture opens fail with the existing `DatabaseIsolationError`. It does not allocate/reassign the application DB. After the original A3 pre-import gate passes, the pytest plugin verifies the exact helper import, performs actual application/store/PRAGMA binding, and writes a separate owner-only report beside the A3 post-state, never inside the assignment directory. A3's original post-state validation, assignment-content restrictions, parent/child/runtime checks and cleanup remain authoritative.

The actual application invocation will be through a distinct trusted outer bounded-execution entrypoint with a finite internal case allowlist, after candidate-specific live runtime qualification and safety measurements. There is no arbitrary command argument and no synthetic control report is accepted as dispatch authority. The separate control-only entrypoint can run host controls only; it has no app/test subprocess route. Local nonces and run identifiers correlate one-use execution; they are not signatures or independent Central approval. The exact candidate identity, live measurements and reviewed command map are the binding facts.

## Timezone evidence

Source schema is `{"farms": {name: {"latitude": number, "longitude": number, "region": optional string, "pinned": optional true, "timezone": optional IANA name}}}`. Strict trusted loading checks the timezone through `ZoneInfo`; `trusted_farm_timezone(farm)` reads `AGRISENCE_FARM_LOCATIONS`, and `PumpSimulation._timezone(farm)` falls back to the already-trusted store timezone only when the farm resolver returns `None`. `GreenhouseStore` constructor default is UTC. The production `config/farm_locations.json` remains unchanged. Private owner-only `al_zahra` fixture files for UTC and `Africa/Cairo`, their SHA-256 values and actual runtime resolver outputs will be recorded under execution evidence after qualification; neither fixture asserts real-farm identity or historical configuration.

## Runtime and focused execution boundary

No surviving private qualified runtime or attempt root was found in this sandbox. Central authorizes at most one fresh reconstruction. Any reconstruction must use the pinned 11 archives, 4 recipe digests, exact runtime versions, measured live package freeze, source-built native identity and corrected legitimate symlink handling. Build and qualification evidence will be incrementally screened and copied into this subtree; binaries, archives, venvs, DBs, caches, keys and secrets will remain outside Git. If the single build or an essential prerequisite fails, preserve exact output and stop further app dispatch. No S3 full rerun, integrated full regression, S4 acceptance, S5, merge, deployment, migration, physical actuation, or scientific/proof-source change is in scope.

## Coordination status

`CENTRAL-INTEGRATION-CP01-B-R4-R3-coordination-packet.md` is authoritative for current stage statuses, actual candidate identities, per-node results and remaining blockers. The package manifest covers only the durable R3 evidence subtree payload and excludes itself. Every future commit/push will be additive, normally published only to `refs/heads/arena/b7904c38-agrisence` after checking origin, target branch and frozen references.

## Resumption update — runtime qualified, dispatch rejected by the frozen guard

The single authorized reconstruction was completed and is intact. The runtime is live-qualified at the exact
pinned identities; the durable records are under `runtime-qualification/`, and the rebinding from the build-time
candidate to the final published candidate is recorded separately with provenance.

One bounded dispatch (`r4a-same-day`) was actually executed and actually rejected by the frozen A3 pre-import
guard with `TARGET_OR_SIDECAR_ALREADY_EXISTS`, before any application import, with exit 3 observed by the trusted
outer process. `execution/R4-INTEGRATION-BLOCKER.md` states the exact contradiction; the byte-exact log and exit
file are in `execution/r4a-same-day-attempt-1/`, and the post-attempt filesystem state (assignment contains only
an empty `state.sqlite3`; default DB absent; nonce permanently spent) is in `execution/post-attempt-state/`.

Two integration defects were found and corrected on the way to that dispatch (native-path join; test-helper path
bootstrap), both published in `609e014e`. Two more require Central's decision because they touch frozen code or
Central-reviewed isolation semantics. Nothing in this subtree is an R4-A/R4-B/R4-C/R4-D PASS.
