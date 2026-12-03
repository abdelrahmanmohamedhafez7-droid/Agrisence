# Central CP01-B R4-R2 executable preparation

Checkpoint: `CENTRAL_CP01_B_R4_R2_EXECUTABLE_PREPARATION`.

`PACKAGE-SHA256-MANIFEST.txt` is the complete recursive SHA-256 inventory for this preparation subtree, including executable sources, the proposal and all retained control evidence/manifests; it excludes itself and ignored `__pycache__` bytecode.

This subtree contains standard-library-only Central-owned executable inputs and controls. It does not import application modules, invoke pytest, launch the source-built runtime, reconstruct a runtime, or issue application authority. The code was prepared against the immutable R2/R4 source procedures; all historical evidence remains unchanged. For bootstrap and qualification, `--repo` is the exact integration root containing `scripts/` (not the checkout root); Git identity and cleanliness are still measured on its enclosing checkout. The dispatched command, cwd, and measured recipe paths now share that single root contract.

## Executable inventory and current disposition

| File | Purpose | Current status |
|---|---|---|
| `r4prep/qualification.py` | Three distinct modes: existing-runtime integrity, source-built qualification and historical comparison; exact source/archive/recipe/runtime/package pins | `IMPLEMENTED_NOT_LIVE_VERIFIED`; no private build evidence/runtime available |
| `r4prep/linkage.py` | Host `readelf` validation of ELF64/x86-64, SONAME, NEEDED, RUNPATH and required private dependency identities | `IMPLEMENTED_NOT_LIVE_VERIFIED`; no candidate ELF files |
| `r4prep/runtime_probe.py` | Startup-suppressed then controlled `.pth` activation, native/runtime versions, package imports, pip check/freeze and CPU-only checks; signed permit required to execute | `IMPLEMENTED_NOT_LIVE_VERIFIED`; target interpreter intentionally not run |
| `r4prep/bootstrap.py` | Strict exact source manifest/archive/recipe/build-tools checks, unique attempt directory, one build dispatch only behind signed one-attempt permit; curl is blocked from PATH | `IMPLEMENTED_NOT_LIVE_VERIFIED`; heavyweight dispatch not authorized |
| `r4prep/authority.py` | Actual Git, protected-file, frozen-ref, runtime-native and command/protocol/driver measurements; signed freshness and replay ledger; application dispatch remains locked | `IMPLEMENTED_NOT_LIVE_VERIFIED`; no application authority issued |
| `r4prep/stage.py`, `outer_observer.py` | Control-only subprocess stage sequence and independently observed enclosing process exit; gates and semantic verdicts fail closed | Synthetic subprocess controls only; no app dispatch path |
| `r4prep/accounting.py` | Deterministic UTC/Cairo date partition, exact arithmetic and future actual-capture validator preserving all nine failed identities | Reference arithmetic only; actual application diagnostic unexecuted |
| `r4prep/accounting_probe.py` | Future A3-bound real diagnostic using existing lifecycle/workflow/HTTP/store interfaces; verifies Central authority before application imports and records actual zone, SQL timestamps, policy, usage, reservation, dose and no-actuation outcomes | `BLOCKED_BY_RUNTIME_AND_FRESH_AUTHORITY`; intentionally never executed here |
| `r4prep/isolation.py` | A3-assignment-bound standard-library SQLite audit guard, no competing allocator | Guard code implemented; pytest/plugin ordering awaits exact Central-approved source adoption |
| `r4prep/preflight.py` | Candidate-relative strict safety/preflight using remeasured records rather than A1 path assumptions | `IMPLEMENTED_NOT_LIVE_VERIFIED`; requires future measured runtime/authority |
| `r4prep/continuous.py` | Single future orchestration contract; current application/runtime path is disabled and rejects dispatch | Synthetic dry-run only; live stages blocked |
| `r4prep/controls.py` | One-command disposable synthetic controls. Does not import project/application code. | Run only after the exact executable candidate is committed. |

## Immutable pins carried into the code

Eleven source archive relative paths and exact SHA-256 values, the four required recipe hashes, CPython 3.12.12, SQLite 3.50.4 and exact source ID, OpenSSL 3.0.20, zlib 1.3.1, GLVND source 1.6.0, six exact build-tool package versions and freeze digest, 123-entry runtime freeze digest, and `.pth` digest are constants in `r4prep/qualification.py`. Historical compiled binary digests remain a separate non-gating comparison map. Newly source-built native hashes are measured and frozen only after the source/build/runtime checks pass; they are not copied from the historical map.

## Invocation (controls only)

From repository root, after committing the final executable source candidate:

```sh
python -I -c "import sys; sys.path.insert(0, '<preparation-parent>'); from r4prep.controls import main; raise SystemExit(main(['--output', '<fresh-private-dir>/controls.json']))"
```

Because `-I` ignores the working-directory module path, use the explicit trusted preparation parent on `PYTHONPATH` only for the host Python command, or invoke the module file with its package parent on `sys.path`; production/source-built Python must never be used for controls. The evidence run in this checkpoint records the exact command, source head/tree, process exit, result counts and output hashes. Do not execute `runtime_probe.py --execute`, `bootstrap.py --execute`, or any application path under this checkpoint.

## Retained synthetic control evidence

Each `execution/controls-NNN/` directory has a `sha256.manifest` covering every file in that run directory (the manifest itself is excluded by design). Earlier failures remain intact. `controls-001` and `controls-002` failed before reporting control counts; `controls-003` through `controls-005` each recorded 32 passed / 1 failed; `controls-006` and `controls-007` each recorded 33 passed / 0 failed; `controls-008` and `controls-009` each recorded 33 passed / 1 failed while the new exact integration-root contract was being corrected. The latest `controls-010` validates the corrected root/dispatch contract and records 34 passed / 0 failed. The latest `controls-011` additionally exercises a synthetic Central-signed build permit, tamper and expiry rejection, single-attempt replay rejection, and confirms the bootstrap's validation-only default gate precedes subprocess dispatch; it records 35 passed / 0 failed. Subsequent `controls-012` added explicit private-runtime symlink-component rejection and recorded 36 passed / 0 failed. `controls-013` then covered the updated qualification/bootstrap implementation at 36 passed / 0 failed. `controls-014` adds the candidate-preflight symlink-boundary control (36/36); `controls-015` adds synthetic freshness, native-identity binding and one-use tests for the future runtime-probe permit (37/37). `controls-016` preserves a failed static source-order assertion (37 passed / 1 failed); its test assertion, not application behavior, was corrected. The latest `controls-017` verifies the Central-permit → A3 guard → application-import ordering statically, plus the current runtime/bootstrap/preflight controls, and records **38 passed / 0 failed, command exit 0, actual child-process exits [0, 0]**. Its `execution-identity.json` binds the exact executable source inputs by per-file SHA-256 and source inventory digest; this is synthetic non-application evidence only.

## Gates still requiring Central review

- The single writer must supply an approved exact execution-candidate head/tree, existing permitted archive root, pinned build-tools freeze and a fresh signed one-attempt build permit before the bootstrap dispatch can run.
- The preserved A3 launcher loads `a3_pytest_plugin` directly. To install the additive Central SQLite guard before application/test imports while preserving A3 as the only assignment allocator, review `SOURCE-PATCH-PROPOSALS.md`; no frozen source has been changed here.
- The future application stage path is default-deny. The Central permit/signature, actual assignment child attestation and stage driver/protocol binding must be reviewed before an application runner is adopted.
- Actual R4-A direct/HTTP/workflow measurements require qualified runtime and execution authority. The new source validates later captured results but does not claim their behavior.
- No S3 rerun, regression, integrated S4, S5, merge or deployment is authorized.
