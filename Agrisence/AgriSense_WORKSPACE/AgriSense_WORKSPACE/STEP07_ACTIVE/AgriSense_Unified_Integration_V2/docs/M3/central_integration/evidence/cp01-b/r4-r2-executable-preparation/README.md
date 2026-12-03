# Central CP01-B R4-R2 executable preparation

Checkpoint: `CENTRAL_CP01_B_R4_R2_EXECUTABLE_PREPARATION`.

This subtree contains standard-library-only Central-owned executable inputs and controls. It does not import application modules, invoke pytest, launch the source-built runtime, reconstruct a runtime, or issue application authority. The code was prepared against the immutable R2/R4 source procedures; all historical evidence remains unchanged.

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

## Gates still requiring Central review

- The single writer must supply an approved exact execution-candidate head/tree, existing permitted archive root, pinned build-tools freeze and a fresh signed one-attempt build permit before the bootstrap dispatch can run.
- The preserved A3 launcher loads `a3_pytest_plugin` directly. To install the additive Central SQLite guard before application/test imports while preserving A3 as the only assignment allocator, review `SOURCE-PATCH-PROPOSALS.md`; no frozen source has been changed here.
- The future application stage path is default-deny. The Central permit/signature, actual assignment child attestation and stage driver/protocol binding must be reviewed before an application runner is adopted.
- Actual R4-A direct/HTTP/workflow measurements require qualified runtime and execution authority. The new source validates later captured results but does not claim their behavior.
- No S3 rerun, regression, integrated S4, S5, merge or deployment is authorized.
