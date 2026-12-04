# CP01-R3 — complete canonical runtime recovery procedure

**CHECKPOINT** `F02_B4_CP01_R3_FINAL_VERIFICATION`
Durable in Git. Nothing here depends on `/tmp` surviving.

## 0. Why this exists

R2's custom script was **not** a complete recovery procedure: its build succeeded
only after ad-hoc SQLite and OpenSSL repairs that the script did not represent, and
its package freeze (21 entries) was not the canonical 123. This procedure replaces
it and is the actual sequence that produced the qualified runtime.

## 1. Prerequisites

Host must provide: `gcc`, `make`, `curl`, `tar`, `sha256sum`. System libraries the
canonical preflight requires:

```text
/usr/lib/x86_64-linux-gnu/libffi.so.8
/usr/lib/x86_64-linux-gnu/liblzma.so.5
/usr/lib/x86_64-linux-gnu/libX11.so.6
/usr/lib/x86_64-linux-gnu/libXext.so.6
```

## 2. Build tools — a separate Python 3.11 tooling venv

This is the step R2 missed, and it is why `BUILD_TOOLS_FREEZE_SHA256` was reported
unreproducible when it is in fact reproducible.

The preserved procedure is
`docs/M3/central_integration/evidence/cp01-b/arena-fresh-continuation/execution/procedure/r2-install-build-tools.sh`.
Follow it exactly:

```bash
CROOT=<your root>
TOOLS=$CROOT/build-tools
export HOME=$CROOT/home XDG_CACHE_HOME=$CROOT/cache TMPDIR=$CROOT/tmp PIP_CACHE_DIR=$CROOT/pip-cache
python3 -c 'import sys; assert sys.version_info[:3] == (3,11,2)'
python3 -m venv "$TOOLS"
"$TOOLS/bin/python" -m pip install --no-cache-dir \
    'meson==1.9.2' 'ninja==1.13.0' 'pkgconf==3.0.7.post0' 'pkgconfig==1.5.5'
export PATH="$TOOLS/bin:$PATH"
```

Resulting freeze, sha256 `60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2`:

```text
meson==1.9.2
ninja==1.13.0
pip==23.0.1
pkgconf==3.0.7.post0
pkgconfig==1.5.5
setuptools==66.1.1
```

`pkg-config` is provided by `pkgconf`; if the binary is named `pkgconf` only, add a
`pkg-config` symlink in `$TOOLS/bin` so meson's lookup succeeds.

## 3. Runtime build — canonical infrastructure, unmodified

```bash
export AGRISENCE_RUNTIME_ROOT=<absolute path>
cd <backend>
bash scripts/f02_b3_2_runtime/runtime.sh --build
```

That performs, in order:

1. `build-native.sh` — verifies and builds zlib 1.3.1, OpenSSL 3.0.20,
   SQLite 3.50.4 (header from the pinned node commit), bzip2 1.0.8, xz headers,
   libffi 3.4.4.
2. `build-python.sh` — `./configure --prefix=$R/python312 --with-openssl=$D --with-ensurepip=install`.
3. `build-gl.sh` — xorgproto (pinned) and GLVND 1.6.0 via meson.
4. Package install, **torch first**:
   `torch==2.11.0` `torchvision==0.26.0`, then `requirements-unified.txt`
   constrained by `docs/M3/evidence/cp06-2/pip-freeze-before.txt`, then
   `pi-heif==1.4.0` `jsonschema==4.26.0`.
5. `preflight`.

All archive digests verified by the script:

```text
zlib.tar.gz          17e88863f3600672ab49182f217281b6fc4d3c762bde361935e436a95214d05c
openssl.tar.gz       ae5ca65c744cc402e49dadd6c2bce599cb6601687898bef79cc783f1ef801ece
sqlite.tar.gz        33b67f7b24829f36517922892089d0038c05f2a673b527f02be64552a5f2a1e4
sqlite-header.tar.gz 6791cbe6a8232acd046dca71e70f44a287620e68066e2897c79f91932e926e9d
bzip.tar.gz          db106b740252669664fd8f3a1c69fe7f689d5cd4b132f82ba82b9afba27627df
xz.tar.gz            65909aecb4a82556b19cead60ea6b10ae93332162ad2406f9639c10ac62d2ad1
ffi.tar.gz           828639972716ed18833df7b659b32060591fe0eb625a8d34078920d33c2dc867
sqlite3.h            abd1514e0351f79393d1be882830afdb40a8099e8257f311f0bfdf8486f11bea
```

Later stages additionally verify: `glvnd.tar.gz`
`78217ba3acd517ed5b12933ee24e5c41fb7409ced8e9b4c0fa7bf08464e6d675`,
`xorgproto.tar.gz` `78217ba3…` (per `build-gl.sh`), `chromium-net.tar.gz`
`6791cbe6…`.

**Disk:** allow ~10 GB for the runtime plus ~2 GB of downloads.

## 4. Qualification gate — must pass before any execution

```bash
cd <backend>
bash scripts/f02_b3_2_runtime/runtime.sh --preflight
# expect: LOCAL_RUNTIME_PREFLIGHT=PASS
```

It asserts, in one statement: `sys.version_info[:3]==(3,12,12)`,
`sqlite3.sqlite_version=="3.50.4"`, the exact `sqlite_source_id`,
`zlib 1.3.1` compile == runtime, `OpenSSL 3.0.20`, torch/torchvision/tensorflow/
keras/cv2/catboost/lightgbm/xgboost/pandas/numpy/ultralytics/pi_heif importable,
CUDA **not** available, ultralytics `AUTOINSTALL` off; and it `cmp`s the freeze
against `docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt`, then
checks native linkage for `_ssl`, `_sqlite3`, `zlib` and `libGL`.

## 5. Expected qualified identity

```text
CPython 3.12.12 · SQLite 3.50.4 · OpenSSL 3.0.20 · zlib 1.3.1 · GLVND 1.6.0
PACKAGE_FREEZE_ENTRIES 123
PACKAGE_FREEZE_SHA256  75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597
BUILD_TOOLS_FREEZE_SHA256 60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2
PTH_SHA256 2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224
```

## 6. Test-only tooling — after the freeze is captured

Add `pytest==9.2.0`, `pytest-timeout`, `rfc8785` **after** the qualified freeze
snapshot. Measured effect: one added entry; the recorded freeze file remains the
pre-tooling snapshot.

## 7. Execution

Always run through `recovery/composed_execute.py` (or `r3_launch.py`). **Never** run
a bare `pytest --collect-only` or `pytest` from a shell without `AGRISENSE_DB_PATH`:
collection imports `api.app`, whose module scope constructs the store at the default
path. That is measured, and it is how the R3 incident occurred.

## 8. Required environment for execution

```bash
export LD_LIBRARY_PATH=$R/deps/lib:$R/deps/lib64
export AGRISENCE_RUNTIME_ROOT=$R
```
