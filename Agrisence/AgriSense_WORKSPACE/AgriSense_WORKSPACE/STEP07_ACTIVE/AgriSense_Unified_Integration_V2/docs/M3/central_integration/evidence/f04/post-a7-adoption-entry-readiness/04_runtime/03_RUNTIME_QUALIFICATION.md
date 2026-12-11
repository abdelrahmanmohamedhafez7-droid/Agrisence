# 03 — runtime recovery and qualification (ACTUAL, measured this session)

## What was found, not assumed

| Path | State at entry |
|---|---|
| `/home/user/agrisence-a3/runtime` | **ABSENT** |
| `/home/user/.cache/agrisence-b32` | ABSENT |
| `/home/user/.cache/agrisence-r3` | ABSENT |
| `/tmp/rbuild` (non-canonical R2 build) | ABSENT |
| `/home/user/pr311` (dev interpreter 3.11.2) | ABSENT |
| System interpreter | CPython 3.11.2 / SQLite 3.40.1 / zlib 1.2.13 — **not qualified** |

Nothing survived. Recovery was performed from the committed canonical procedure
(`docs/M3/central_integration/evidence/f02-b4/cp01-r3-final-verification/recovery/CANONICAL-RECOVERY-PROCEDURE.md`)
and the committed canonical scripts (`scripts/f02_b3_2_runtime/runtime.sh --build`). No arbitrary
version substitutions, no upgrades, no fabricated equivalence.

## Result — every pinned identity reproduced

```
CPython                  3.12.12
SQLite                   3.50.4
SQLite source id         2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3
OpenSSL                  3.0.20 (7 Apr 2026)
zlib compile / runtime   1.3.1 / 1.3.1
GLVND                    1.6.0
PACKAGE_FREEZE_ENTRIES   123          (required 123)
PACKAGE_FREEZE_SHA256    75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597   MATCH
BUILD_TOOLS_FREEZE_SHA256 60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2  MATCH
PTH_SHA256               2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224   MATCH
```

Native linkage (no system fallback on any of the four):

```
_ssl      -> <R>/deps/lib64/libssl.so.3
_sqlite3  -> <R>/deps/lib/libsqlite3.so.0
zlib      -> <R>/deps/lib/libz.so.1
libGL     -> <R>/deps/lib/libGLX.so.0
```

`LOCAL_RUNTIME_PREFLIGHT=PASS`. Every source archive digest was verified by the canonical script.
Artifacts: `runtime/runtime-build.log`, `runtime/runtime-preflight-freeze.txt`,
`runtime/build-tools-freeze.txt`, `runtime/qualification.json`, `runtime/SHA256SUMS.txt`.

## Two environment-specific facts an F04 harness must respect

1. **The A3 launcher refuses a symlinked runtime root** (`LAUNCH_RUNTIME_UNSAFE`, exit 3,
   correctly fail-closed). The runtime therefore had to live at the real path
   `/home/user/agrisence-a3/runtime`, not behind a link.
2. **The built interpreter/extension modules carry an absolute `RUNPATH`** pointing at the build
   directory (`.../central-f04-entry/a3-runtime/deps/lib`). After relocating the runtime to the
   canonical path, a compatibility symlink keeps that `RUNPATH` resolvable. Recovered
   `PACKAGE_FREEZE` / `PTH` were re-verified after the move.

## Isolation verified before any application import

A3 trusted wrapper (`scripts/f02_b3_2_runtime/parallel_a3/a3_run.py`) started with `-E -s -S -B`:
suppression flags asserted, interpreter identity asserted, a **fresh private assignment**
(`/home/user/agrisence-a3/db-assignments/a3-<run_id>/state.sqlite3`, mode 0600) created through the
creation gate *before* `api.app` import, an empty pre-gate tripwire, and mandatory post-state
re-validated by the parent (`post_state=PASS`, `handle_lifecycle` fd released, no leaked descriptor).

## Recovery inputs used (canonical, unmodified)

```
zlib.tar.gz          17e88863f3600672ab49182f217281b6fc4d3c762bde361935e436a95214d05c
openssl.tar.gz       ae5ca65c744cc402e49dadd6c2bce599cb6601687898bef79cc783f1ef801ece
sqlite.tar.gz        33b67f7b24829f36517922892089d0038c05f2a673b527f02be64552a5f2a1e4
sqlite-header.tar.gz 6791cbe6a8232acd046dca71e70f44a287620e68066e2897c79f91932e926e9d
bzip.tar.gz          db106b740252669664fd8f3a1c69fe7f689d5cd4b132f82ba82b9afba27627df
xz.tar.gz            65909aecb4a82556b19cead60ea6b10ae93332162ad2406f9639c10ac62d2ad1
ffi.tar.gz           828639972716ed18833df7b659b32060591fe0eb625a8d34078920d33c2dc867
sqlite3.h            abd1514e0351f79393d1be882830afdb40a8099e8257f311f0bfdf8486f11bea
cpython-3.12.12      75fb57ada69fbd9c95964508a0ebb37aa4086dde48debb22771cd8cc4338226c
glvnd.tar.gz         e31dd71441604cf7467397e740af8070caa84133b5ed71241d3d5ca84c950baf
xorgproto.tar.gz     78217ba3acd517ed5b12933ee24e5c41fb7409ced8e9b4c0fa7bf08464e6d675
```

Every archive was hash-verified by the canonical script during the build; all passed.

## Wall-clock cost (for planning a re-run)

Native libs + CPython + GLVND: ~7 min at `-j2`. Package install (torch 531 MB, tensorflow 621 MB,
CUDA/nvidia wheels): ~5 min. Total ~12 min, ~10 GB, on a 2-vCPU / 4 GB host.
