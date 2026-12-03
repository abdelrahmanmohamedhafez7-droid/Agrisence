# Bounded runtime reconstruction and live qualification (R4-R3, authorized single allowance)

Attempt root (private, owner-only, outside Git): `/home/user/cp01b-r4r3-attempt-25224b0`
Attempt id: `CP01B-R4R3-0a25b6096d854f8c86f8102bfa14e738`

This subtree publishes the durable records of the single authorized reconstruction. Binaries, archives,
venvs, package caches, models, databases, nonces and archives remain outside Git; only text records are here.

## Identity

- Built and qualified against candidate head `25224b0e4810a86561ffa47d8d21f8ff2b9f2ab1`,
  tree `fd5c6e2a920dfc7a617609234bc15491627713bb` (fresh checkout at `checkout-parent/checkout`). The candidate was
  clean at every build and gate boundary.
- Two additive, candidate-bound corrections were published afterwards (native-path join in `a3_run.py`;
  fail-closed helper bootstrap in the R3 test module). Native binaries were **not** rebuilt: `sha256sum -c` against
  the unchanged `gates/native-hashes.sha256` still passes 9/9, and every live gate was re-run against the rebound
  candidate `609e014e5cc0ab3384c0459c3b099741930d480d` / `528b75a72b23ae5049c0e2b80b1f5c36989f8ea3`.
  The build-time identity is preserved unmodified in `orchestration/r2-runtime-identity.json`; its rebinding,
  with provenance, is in `orchestration/r2-runtime-identity-rebound.json`.
- Reviewed fetch procedure pins 11 archives in the same order as
  `r2-environment-recovery/runtime/source-archives-original.sha256`
  (SHA-256 `bf14438adab2705a6cd81ede13f9aff92cb5507883aab400e5b028106d5a583f`; 11 rows).
- The runtime command identity file has 10 rows (4 build recipes + 6 attempt entrypoints), SHA-256 of the
  preserved authoritative file `fbef3e26b69836c66c89923f619ce96c17d921016104c6b4ba35814502f27fd7`.
  Check `orchestration/prebuild-pin-validation.json`: it reconciles to the *actual* row count; no manifest was edited.
- Four recipe digests were re-verified against their saved pins before build; see
  `orchestration/prebuild-pin-validation.json` and `orchestration/runtime-command-hashes.sha256`.

## Build

| Step | Result |
|---|---|
| Archive fetch (11/11) | PASS, ordered content hashes equal to the original manifest |
| Build tools (meson 1.9.2, ninja 1.13.0, pkgconf 3.0.7.post0, pkgconfig 1.5.5, pip 23.0.1, setuptools 66.1.1) | PASS; freeze identical to the approved 6-entry file |
| Attempt 1 | `BUILD_EXIT=1`, stopped **before any compiler ran**: the attempt-local wrapper still pointed at `$ATTEMPT_ROOT/checkout`, which does not exist in this layout. Recorded, root-caused and corrected; no partial runtime was produced. |
| Attempt 2 | `BUILD_EXIT=0`; `LOCAL_RUNTIME_PREFLIGHT=PASS` |

Attempt 1 is preserved deliberately (`orchestration/attempt-procedure-substitutions.json`): it is a wrapper path
defect, not a build failure, and the second invocation continued the same single authorized reconstruction.

Built runtime: CPython 3.12.12 (GCC 12.2.0), OpenSSL 3.0.20, SQLite 3.50.4 (`source_id 2025-07-30 19:33:53 …`),
zlib 1.3.1, torch 2.11.0+cu130, torchvision 0.26.0+cu130, TensorFlow 2.20.0, Keras 3.13.2, OpenCV 5.1.0,
catboost 1.2.8, lightgbm 4.6.0, xgboost 3.1.3, pandas 2.2.3, numpy 2.1.3, ultralytics 8.4.192.
CUDA absent (`cuda available False`), AutoInstall disabled.

`gates/freeze-before.txt` is byte-identical to the approved 123-entry
`docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt`
(SHA-256 `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`).

## Live qualification

`gates/RUNTIME_REENTRY_PASS.txt` records the aggregate. Individual gates:

| Gate | Result | Record |
|---|---|---|
| Native ELF class/arch, SONAME, linkage | PASS | `gates/runtime-static.json`, `gates/native-linkage.txt`, `gates/native-hashes.sha256` |
| Suppressed startup (`-E -s -S -B`) | PASS | `gates/startup-suppressed.json` |
| Venv prefix + single exact `.pth`, no user site, no app imports | PASS | `gates/venv-prefix.json` |
| Ordinary dependency activation (all pinned versions, CPU-only, no app imports) | PASS | `gates/runtime-dependencies.json` |
| `pip check` | PASS | `gates/pip-check-before.log` |
| Exact 123-entry freeze | PASS | `gates/freeze-before-check.txt` |
| glvnd 1.6.0 (meson introspection + pkg-config) | PASS | `gates/glvnd-project.json`, `gates/glvnd-version-pkgconfig.txt` |
| `runtime.sh --preflight` | PASS | `gates/runtime-preflight-before.log`, `gates/runtime-preflight-verdict.txt` |
| Native hashes unchanged across re-entry | PASS | `gates/native-hashes-before-reentry.txt` vs `…-after-reentry.txt` |

No application module was imported and no application process was started by any qualification step.

## Disclosed template defect

The reviewed `r2_initial_startup.py` asserts `sys.prefix == <runtime>/venv` **together with** `-S`. On CPython
3.12.12 that combination is unsatisfiable: `-S` skips `.pth`/`site` processing, so `pyvenv.cfg` is never
consulted and `sys.prefix` falls back to the base prefix. Verified empirically on this host with a throwaway
venv before changing anything. The attempt therefore ran two probes instead of one:

- `orchestration/r2_initial_startup-suppressed.py` — every suppressed-startup property that is mechanically
  meaningful under `-S`, recording the observed prefix fallback explicitly.
- `orchestration/r2_venv_prefix.py` — site-enabled, asserting the venv prefix, the single exact `.pth`, no
  user site, no `sitecustomize`/`usercustomize` and no application imports.

This is a strengthening, not a weakening: the original asserted one property that cannot hold and omitted the
site-enabled prefix check. The original template is unmodified in the repository.

## Boundary

Runtime qualification is not application qualification. No app import, app probe, database operation,
focused test or stage run had occurred when this subtree was published. No S3 rerun, no full regression,
no S4 acceptance, no S5, no merge, no deployment.
