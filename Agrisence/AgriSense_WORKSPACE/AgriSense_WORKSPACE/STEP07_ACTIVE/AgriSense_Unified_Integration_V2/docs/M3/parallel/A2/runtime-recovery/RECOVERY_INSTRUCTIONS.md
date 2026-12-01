# A2 runtime recovery materials (durable preservation)

Classification: **documentation-only recovery reference** (A2-CP02-R3 §11).
These files preserve the original recovery artifacts as byte-exact copies so
future sandbox resets cannot destroy them. Nothing in this directory is an
execution dependency of the test suite.

## Contents

| File | Bytes | SHA-256 | Classification |
|---|---|---|---|
| `original/run_a2.sh` | 1324 | `2a3517dc3a83304d0db5552134af5225d61b22a847156a47c96208f798397bca` | **HISTORICAL launcher** (original R1/R2-era bytes; mode 0644 here — deliberately non-executable). It does NOT assign `AGRISENSE_DB_PATH` and is NOT a database-safety boundary. The R3 trusted lane wrapper (`tests_disease/parallel_s4/`) is the approved execution boundary. |
| `original/package-freeze.txt` | 2292 | `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597` | Original package inventory; byte-identical to `docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt` and to `runtime/runtime-preflight-freeze.txt`. |
| `original/runtime-build.log` | 2695695 | `350287b1293980e4872306ff53cdf3d404e6a288b7afcc5bc07af8e726393e54` | Actual raw transcript of the authorized R2 `runtime.sh --build` (ends `LOCAL_RUNTIME_PREFLIGHT=PASS` / `BUILD_EXIT=0`). Text-only; credential scan clean (matches were compiler filenames). |
| `SHA256SUMS.txt` | — | — | Digests of the three files above (relative paths). |

## Retained runtime identity (verified 2026-12-01, reused for R3 — not rebuilt)

- Root: `/home/user/.cache/agrisence-a2/runtime`
- Python 3.12.12 · SQLite 3.50.4 (source id
  `2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3`)
  · OpenSSL 3.0.20 · zlib 1.3.1
- `pip freeze --all` == `75d305cf…` (fresh R3 check matched)
- Working historical launcher copy: `/tmp/agrisence-a2/run_a2.sh` (0755,
  same original bytes). The R3 execution wrapper invokes this launcher only
  after its own pre-import validation, or substitutes an equivalent direct
  interpreter invocation with the same environment — see
  `tests_disease/parallel_s4/` wrapper.

## Recovery procedure (if the runtime disappears again)

1. Preserve all surviving workspace files; verify every byte against the
   published remote blobs before any git recovery (byte-verified fast-forward
   protocol only; never reset/force-push).
2. Runtime rebuild requires its OWN authorization — R3 does not grant it.
   If rebuilding is later authorized, replay the immutable R12 scripts
   `scripts/f02_b3_2_runtime/*.sh --build` with
   `AGRISENCE_RUNTIME_ROOT=/home/user/.cache/agrisence-a2/runtime` and
   A2-owned build tools (pinned meson/ninja/pkgconf; never the
   `agrisence-f02` default). Full narrative: `../A2_R2_RUNTIME_RECOVERY.md`.
3. Restore the launcher from `original/run_a2.sh` (verify digest) and the
   torch-first plugin from the documented recipe
   (`"""CP06 Torch-first import bootstrap; no pytest hooks."""` +
   `import torch` + `import torchvision`).
4. Verify identities above before any mutation-capable execution.

## Unavailable historical records (disclosed, not reconstructed)

- R1-era `/tmp` development logs destroyed in the pause wipe — disposition
  recorded in `../A2_R1_DB_INCIDENT.md` §8.
- The R2 full-regression raw log (`../evidence/raw/r2-full-regression.log`)
  is preserved UNCHANGED; its identity binding limitation (no contemporaneous
  commit/tree header inside the raw file) is documented separately in
  `../regression-summary.md` — no retrospective edits were made.
