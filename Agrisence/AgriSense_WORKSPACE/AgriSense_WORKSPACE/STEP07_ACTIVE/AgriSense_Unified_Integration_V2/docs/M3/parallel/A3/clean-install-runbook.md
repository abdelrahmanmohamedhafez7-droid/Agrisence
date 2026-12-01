# A3 — Clean-Install Runbook

A reproducible procedure for rebuilding the runtime A3 actually built, from a bare
Debian-12-class x86_64 host, and running the guarded application/tests on it. Every
step below was executed in this lane on 2026-12-01 (UTC) unless marked otherwise.

> **This is reconstruction guidance, not deployment approval.** It reproduces the A3
> runtime on a comparable host. It does not establish portability to other
> distributions, other ABIs, GPUs, or production deployment.

---

## 1. Supported host prerequisites

| Requirement | A3 values (measured) | Notes |
|---|---|---|
| OS | Debian 12 (bookworm) | other distros untested by A3 |
| Architecture | x86_64, glibc ≥ 2.36 | wheels used are `manylinux_2_28` / `manylinux2014` x86_64 |
| Kernel | 6.1+ | no exotic requirement observed |
| CPU / RAM | 2 vCPU / 3.85 GiB | building CPython + TensorFlow + Torch on 2 vCPU worked; 8 GiB would be more comfortable |
| Disk | ≥ 21 GiB root, 18 GiB free at start | final footprint: 12 GiB used, runtime tree 9.7 GiB |
| Inodes | 5.68 M free | venv alone is ~63 k files |
| Compiler | gcc 12.2.0 | needed for CPython, OpenSSL, zlib, SQLite, bzip2, GLVND |
| Base tools | `make` 4.3, `curl` 7.88.1, `tar` 1.34, `sha256sum`, `perl` | `perl` is required by the OpenSSL assembly generator |
| System runtimes | `libffi.so.8`, `liblzma.so.5`, `libX11.so.6`, `libXext.so.6` | header files are **not** required — upstream headers are built/extracted |
| Network | `codeload.github.com`, `pypi.org` | A3 had no other network access |
| Privileges | **none** (no `apt`, no `/usr/local` writes) | everything installs under the private root |

Check the essentials first:

```bash
cat /etc/os-release; uname -a; ldd --version | head -1; gcc --version | head -1
nproc; free -b; df -B1 /; df -i /
for l in /usr/lib/x86_64-linux-gnu/libffi.so.8 /usr/lib/x86_64-linux-gnu/liblzma.so.5 \
         /usr/lib/x86_64-linux-gnu/libX11.so.6 /usr/lib/x86_64-linux-gnu/libXext.so.6; do
  test -e "$l" && echo "OK $l" || echo "MISSING $l"; done
```

---

## 2. Private roots and environment

```bash
umask 077
export A3_ROOT=/home/user/agrisence-a3          # must be absolute, private, exclusive
mkdir -p "$A3_ROOT"/{runtime,build-tools,home,cache,tmp,db-assignments,evidence,checkout,logs}
chmod 700 "$A3_ROOT"
stat -c '%U:%G %a %n' "$A3_ROOT"                # expect <you>:<you> 700

export AGRISENCE_RUNTIME_ROOT="$A3_ROOT/runtime"
export AGRISENCE_BUILD_TOOLS="$A3_ROOT/build-tools/bin"
export PATH="$AGRISENCE_BUILD_TOOLS:$PATH"
export HOME="$A3_ROOT/home"
export XDG_CACHE_HOME="$A3_ROOT/cache"      XDG_CONFIG_HOME="$A3_ROOT/home/.config"
export XDG_DATA_HOME="$A3_ROOT/home/.local/share"
export PIP_CACHE_DIR="$A3_ROOT/cache/pip"   TORCH_HOME="$A3_ROOT/cache/torch"
export KERAS_HOME="$A3_ROOT/cache/keras"    MPLCONFIGDIR="$A3_ROOT/cache/matplotlib"
export ULTRALYTICS_CONFIG_DIR="$A3_ROOT/home/.config/Ultralytics"
export TMPDIR=/tmp/a3-tmp                        # see §6 — must be below /tmp
export LD_LIBRARY_PATH="$AGRISENCE_RUNTIME_ROOT/deps/lib:$AGRISENCE_RUNTIME_ROOT/deps/lib64"
export YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2
```

Refuse symlinked, aliased or shared writable roots: `validate_assignment_root()` in
`a3_db_guard.py` checks this every run.

---

## 3. Bootstrapped build tools (verified pins)

```bash
python3 -m venv "$A3_ROOT/build-tools/venv"
"$A3_ROOT/build-tools/venv/bin/python" -m pip install --no-cache-dir \
  'meson==1.9.2' 'ninja==1.13.0' 'pkgconfig==1.5.5' 'pkgconf==3.0.7.post0'
mkdir -p "$A3_ROOT/build-tools/bin"
for t in meson ninja pkg-config; do
  ln -sf "$A3_ROOT/build-tools/venv/bin/$t" "$A3_ROOT/build-tools/bin/$t"; done
meson --version; ninja --version; pkg-config --version   # 1.9.2 / 1.13.0 / 3.0.7
```

`pkg-config` from `pkgconf-pypi` warns when `PKG_CONFIG_PATH` is unset; `build-gl.sh`
sets it to the local prefix, so the warning is benign.

---

## 4. Verify the 11 source archives before any extraction

```bash
cd "$AGRISENCE_RUNTIME_ROOT" && mkdir -p src
# fetch (cold) — skip any file already present
curl -fL --retry 3 -o cpython-3.12.12.tar.gz https://codeload.github.com/python/cpython/tar.gz/refs/tags/v3.12.12
cd src
curl -fL --retry 3 -o zlib.tar.gz        https://codeload.github.com/madler/zlib/tar.gz/refs/tags/v1.3.1
curl -fL --retry 3 -o openssl.tar.gz     https://codeload.github.com/openssl/openssl/tar.gz/refs/tags/openssl-3.0.20
curl -fL --retry 3 -o sqlite.tar.gz      https://codeload.github.com/weiwenhao/nature-sqlite/tar.gz/refs/heads/main
curl -fL --retry 3 -o sqlite-header.tar.gz https://codeload.github.com/nodejs/node/tar.gz/d795edb56765d4ec743bcda5a0c1452bed74de0c
curl -fL --retry 3 -o bzip.tar.gz        https://codeload.github.com/libarchive/bzip2/tar.gz/refs/tags/bzip2-1.0.8
curl -fL --retry 3 -o xz.tar.gz          https://codeload.github.com/tukaani-project/xz/tar.gz/refs/tags/v5.4.1
curl -fL --retry 3 -o ffi.tar.gz         https://codeload.github.com/libffi/libffi/tar.gz/refs/tags/v3.4.4
curl -fL --retry 3 -o glvnd.tar.gz       https://codeload.github.com/NVIDIA/libglvnd/tar.gz/refs/tags/v1.6.0
curl -fL --retry 3 -o xorgproto.tar.gz   https://codeload.github.com/wep21/xorgproto/tar.gz/refs/tags/xorgproto-2022.1
curl -fL --retry 3 -o chromium-net.tar.gz https://codeload.github.com/hanpfei/chromium-net/tar.gz/9df8ce98c2a14fb60c2f581853011e32eb4bed0f
sha256sum -c <<'EOF'
17e88863f3600672ab49182f217281b6fc4d3c762bde361935e436a95214d05c  zlib.tar.gz
ae5ca65c744cc402e49dadd6c2bce599cb6601687898bef79cc783f1ef801ece  openssl.tar.gz
33b67f7b24829f36517922892089d0038c05f2a673b527f02be64552a5f2a1e4  sqlite.tar.gz
6791cbe6a8232acd046dca71e70f44a287620e68066e2897c79f91932e926e9d  sqlite-header.tar.gz
db106b740252669664fd8f3a1c69fe7f689d5cd4b132f82ba82b9afba27627df  bzip.tar.gz
65909aecb4a82556b19cead60ea6b10ae93332162ad2406f9639c10ac62d2ad1  xz.tar.gz
828639972716ed18833df7b659b32060591fe0eb625a8d34078920d33c2dc867  ffi.tar.gz
e31dd71441604cf7467397e740af8070caa84133b5ed71241d3d5ca84c950baf  glvnd.tar.gz
78217ba3acd517ed5b12933ee24e5c41fb7409ced8e9b4c0fa7bf08464e6d675  xorgproto.tar.gz
cb742411df4f6ad5ebcfc67ab7248a144bd1978bb389e166bbf2aefc604f6e01  chromium-net.tar.gz
EOF
echo "75fb57ada69fbd9c95964508a0ebb37aa4086dde48debb22771cd8cc4338226c  $AGRISENCE_RUNTIME_ROOT/cpython-3.12.12.tar.gz" | sha256sum -c -
```

The SQLite archive comes from a **mutable** `main` branch; the pinned digest is what
makes it reproducible. A changed upstream archive must fail here, not later.

---

## 5. Build

```bash
cd <backend root>       # …/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
bash scripts/f02_b3_2_runtime/runtime.sh --build     # immutable R12 recipe, exit 0 expected
```

Sequence it performs: zlib → OpenSSL (`shared no-tests`) → SQLite (`FTS3/FTS4/FTS5/RTREE`,
header from the pinned Node archive) → bzip2 static → lzma/libffi headers → CPython
3.12.12 (`--with-openssl=<deps>`, explicit module flags, rpath to `<deps>/lib{,64}`) →
venv → xorgproto + genuine GLVND → wheel installs under constraints → preflight.

Verify afterwards:

```bash
P="$AGRISENCE_RUNTIME_ROOT/venv/bin/python"
$P -c 'import sys,ssl,sqlite3,zlib;                        \
       assert sys.version_info[:3]==(3,12,12);            \
       assert sqlite3.sqlite_version=="3.50.4";           \
       assert sqlite3.connect(":memory:").execute("select sqlite_source_id()").fetchone()[0] \
              =="2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3"; \
       assert zlib.ZLIB_VERSION==zlib.ZLIB_RUNTIME_VERSION=="1.3.1"; \
       assert ssl.OPENSSL_VERSION.startswith("OpenSSL 3.0.20"); print("OK")'
bash scripts/f02_b3_2_runtime/runtime.sh --preflight   # LOCAL_RUNTIME_PREFLIGHT=PASS
$P -m pip freeze --all | sha256sum                     # 75d305cf…ed339597 (123 entries)
cmp <($P -m pip freeze --all) docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt
$P -m pip check                                        # exit 0
```

---

## 6. Known host/baseline interactions (hit during this build — read before running tests)

1. **`LD_LIBRARY_PATH` is mandatory.** `cv2`/`libGL` and the modified OpenSSL/zlib do not
   resolve without `deps/lib:deps/lib64`. Symptom: `ImportError: libGL.so.1`.
2. **`TMPDIR` must be below `/tmp`.** The baseline's `iot/f02_b1_preflight.py` rejects any
   private database sandbox that is not below `/tmp`. With `TMPDIR` inside a private root,
   328 baseline tests fail closed with `SnapshotRejected`. Use `TMPDIR=/tmp/a3-tmp` (0700).
3. **`AGRISENSE_DB_PATH` must point into a private 0700 directory** whose parent is the
   trusted assignment root; the application opens its store at import time.
4. **Do not create `data/agrisense_state.sqlite3`.** The guard refuses to run if it exists
   (and refuses any run that would target it).
5. **Torch-before-TensorFlow import discipline** is still required for the disease-then-
   climate order; the `a3` wrapper's control path and `PTH`/plugin bootstrap honour it, and
   `PYTEST_PLUGINS=cp06_torch_first`-style pre-import is not assumed.

---

## 7. Safe execution (R1: startup-suppressed launcher)

Every command below carries the **mandatory suppression flags** `-E -s -S -B`. Without
them the wrapper refuses to run (`LAUNCH_NOT_SUPPRESSED`, exit 3) — that is the point:
`-S` means `site` never runs, so no `sitecustomize`, `usercustomize`, `.pth` or user site
can execute before validation; `-E` makes every `PYTHON*` variable inert (including
`PYTHONPATH`, so an injected path cannot shadow an application root); `-B` replaces
`PYTHONDONTWRITEBYTECODE`, which `-E` would otherwise ignore.

```bash
cd <backend root>
A3PY="$AGRISENCE_RUNTIME_ROOT/venv/bin/python"

# full regression (guarded, fresh disposable DB, mandatory post-state)
"$A3PY" -E -s -S -B scripts/f02_b3_2_runtime/parallel_a3/a3_run.py \
        --mode pytest --label full-regression-final -- \
        -q tests tests_disease -ra --tb=short \
        --junitxml="$A3_ROOT/evidence/junit-full-regression.xml"

# finite safety controls (71 controls: Q1/Q2/Q3 + R1 causal sets)
"$A3PY" -E -s -S -B scripts/f02_b3_2_runtime/parallel_a3/a3_controls.py

# real-model inference (no mocks)
"$A3PY" -E -s -S -B scripts/f02_b3_2_runtime/parallel_a3/a3_run.py \
        --mode script --label real-inference -- a3_infer.py

# loopback backend start/stop/probe/restart
"$A3PY" -E -s -S -B scripts/f02_b3_2_runtime/parallel_a3/a3_run.py \
        --mode script --label backend-startup -- a3_serve.py

# canonical generator reproducibility check, through the same boundary
"$A3PY" -E -s -S -B scripts/f02_b3_2_runtime/parallel_a3/a3_run.py \
        --mode script --label generator-check -- $PWD/scripts/generate_f02_b3_2_partial_matrix.py --check
```

The wrapper never runs application code itself: it launches
`python -E -s -S -B a3_launch.py --mode <pytest|script|server> -- …`, which

1. asserts the suppression flags and that `site` never ran;
2. locates the venv by canonical path (owner, mode, `pyvenv.cfg`);
3. hashes every `.pth` against `a3_pth_baseline.json` **before** anything executes it
   (unknown file, changed bytes, symlink or missing baseline member ⇒ rejection);
4. activates only that verified directory, constrains `sys.path`;
5. installs the tripwire and runs the gate **before the backend root is on `sys.path`**;
6. dispatches to pytest, the driver script or the real server.

Never launch `python -m pytest` directly against the backend: that bypasses the gate, the
tripwire and the mandatory post-state, and it can target the repository default database.
Never set `AGRISENSE_DB_PATH`/`A3_LANE_PROCESS_DIR` yourself — the wrapper rejects
pre-set values by design. If a `.pth` legitimately changes (a new wheel install), re-freeze
the baseline deliberately (`a3_pth_baseline.json` keeps the provenance fields) and record
why; never edit the digest to make a run pass.

---

## 8. Controlled recovery

The runtime is ephemeral and deliberately **not** committed. To recover after a reset:

1. Re-check out the executable candidate commit (recorded in `coordination-packet.md`;
   the current one is `30eba22772b9aa792f28ad3cd7b0ce26421bdf1c`, tree `05b72003…`).
2. Re-run §1–§5 verbatim from a bare host. All identities in §4 must match; a mismatch is
   a hard stop, not something to work around.
3. Re-run `runtime.sh --preflight` and confirm the freeze digest `75d305cf…` and
   `pip check` exit 0.
4. Re-run the control suite, then the regression.
5. Compare against `evidence/integrity-before.txt` / `-after.txt` and
   `evidence-manifest.sha256`.

Do not reuse another lane's environment, compiled libraries, caches or databases, and do
not "repair" a digest mismatch by editing the expected value.

---

## 9. Measured resource requirements (this run)

| Resource | Observed |
|---|---|
| Build wall clock (archives already verified → preflight) | ~9 min on 2 vCPU |
| Full regression | 195.6 s (199.0 s including gate + post-state) |
| Control suite | 3.8 s |
| Inference run | 26.3 s |
| Backend start/probe/restart | 3.5 s |
| Peak disk during build | 12 GiB used of 21 GiB |
| Runtime tree | 9.7 GiB |

---

## 10. Unsupported / not verified

* Non-Debian distributions, non-glibc ABIs, aarch64, musl.
* Windows execution, cross-platform LFS/byte-integrity, line-ending portability.
* GPU execution (no CUDA device; `CUDA_VISIBLE_DEVICES=-1`).
* Public deployment, TLS termination, reverse proxies, production credentials.
* External-client interoperability and integrated S3/S4/S5 acceptance.
