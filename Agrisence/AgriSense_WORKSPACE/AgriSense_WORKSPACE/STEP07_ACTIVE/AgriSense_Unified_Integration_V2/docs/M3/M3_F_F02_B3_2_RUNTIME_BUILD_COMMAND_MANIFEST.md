# F02-B3.2 local runtime reconstruction command manifest

This is a record of the **actual private Linux x86-64 build**, not a claim that a fresh deployment host can run it unchanged. Scripts copied from the executed build (a trailing blank line removed from the native script) are `scripts/f02_b3_2_runtime/build-native.sh`, `build-python.sh`, `build-gl.sh`; they are host-specific, use fixed absolute paths and system X11/Xext, libffi and liblzma runtimes. Use a disposable environment and inspect paths/commands before replay. Clean-host replay and independent/owner approval remain open. Build logs and compiled libraries are ephemeral and are not tracked.

Start root `/home/user/.cache/agrisence-b32`. Native tools: gcc 12.2.0, make; no system Python 3.12, no system libGL or needed development headers; `apt-get download zlib1g-dev libsqlite3-dev libssl-dev` returned 100, unable to locate packages (package indexes unavailable). Available system libffi 3.4.4, liblzma 5.4.1, libX11 and libXext are used. No shim or fake OpenGL was used. CP06 historical source archive SHA values are records of bytes, not independent source authentication.

## Download, verify and build

The existing CPython archive was checked first:

```sh
sha256sum /home/user/.cache/agrisence-b32/cpython-3.12.12.tar.gz
# 75fb57ada69fbd9c95964508a0ebb37aa4086dde48debb22771cd8cc4338226c
# If absent: curl -fL -o "$R/cpython-3.12.12.tar.gz" https://codeload.github.com/python/cpython/tar.gz/refs/tags/v3.12.12
bash scripts/f02_b3_2_runtime/build-native.sh
bash scripts/f02_b3_2_runtime/build-python.sh
```

`build-native.sh` downloads zlib 1.3.1, OpenSSL 3.0.20, SQLite 3.50.4 amalgamation, Node's SQLite header, bzip2 1.0.8, xz 5.4.1 headers and libffi 3.4.4 headers; it compiles local zlib, OpenSSL, SQLite with FTS3/4/5 and RTree, and static bzip2. It links the system 5.4.1 liblzma. `build-python.sh` generates the x86-64 libffi public header from the upstream 3.4.4 template and links system 3.4.4 libffi; it configures CPython with explicit module include/link flags and both local library rpaths, then makes a venv. The first attempt to fetch bzip2 used `refs/tags/v1.0.8` and failed HTTP 404 / curl 22; the corrected script uses `refs/tags/bzip2-1.0.8` and succeeded. `build-native.sh` verifies the historical zlib, OpenSSL, SQLite and header hashes; the other archive hashes below were recorded after download and must be checked before replay.

| Source archive | Actual SHA-256 |
|---|---|
| zlib v1.3.1 | `17e88863f3600672ab49182f217281b6fc4d3c762bde361935e436a95214d05c` |
| OpenSSL openssl-3.0.20 | `ae5ca65c744cc402e49dadd6c2bce599cb6601687898bef79cc783f1ef801ece` |
| nature-sqlite main archive | `33b67f7b24829f36517922892089d0038c05f2a673b527f02be64552a5f2a1e4` (mutable branch, hash required) |
| Node commit `d795edb56765d4ec743bcda5a0c1452bed74de0c` archive | `6791cbe6a8232acd046dca71e70f44a287620e68066e2897c79f91932e926e9d` |
| extracted Node SQLite header | `abd1514e0351f79393d1be882830afdb40a8099e8257f311f0bfdf8486f11bea` |
| libarchive/bzip2 bzip2-1.0.8 | `db106b740252669664fd8f3a1c69fe7f689d5cd4b132f82ba82b9afba27627df` |
| tukaani-project/xz v5.4.1 | `65909aecb4a82556b19cead60ea6b10ae93332162ad2406f9639c10ac62d2ad1` |
| libffi/libffi v3.4.4 | `828639972716ed18833df7b659b32060591fe0eb625a8d34078920d33c2dc867` |
| NVIDIA/libglvnd v1.6.0 | `e31dd71441604cf7467397e740af8070caa84133b5ed71241d3d5ca84c950baf` |
| wep21/xorgproto xorgproto-2022.1 | `78217ba3acd517ed5b12933ee24e5c41fb7409ced8e9b4c0fa7bf08464e6d675` |
| hanpfei/chromium-net commit `9df8ce98c2a14fb60c2f581853011e32eb4bed0f` | `cb742411df4f6ad5ebcfc67ab7248a144bd1978bb389e166bbf2aefc604f6e01` |

The xorgproto source was fetched from the named mirror/tag and its archive hash differs from CP06's recorded archive `c71bf448…`; this is an explicit reconstruction difference, not a claim of identical downloaded bytes.

OpenGL preparation used the following exact source URLs and local build tools. The GL script expects the three archives extracted/available as below and has fixed paths:

```sh
R=/home/user/.cache/agrisence-b32
/home/user/.cache/agrisence-f02/venv/bin/python -m pip install --no-cache-dir 'meson==1.9.2' 'ninja==1.13.0' 'pkgconfig==1.5.5' 'pkgconf==3.0.7.post0'
cd "$R/src"
curl -fL -o glvnd.tar.gz https://codeload.github.com/NVIDIA/libglvnd/tar.gz/refs/tags/v1.6.0
curl -fL -o xorgproto.tar.gz https://codeload.github.com/wep21/xorgproto/tar.gz/refs/tags/xorgproto-2022.1
curl -fL -o chromium-net.tar.gz https://codeload.github.com/hanpfei/chromium-net/tar.gz/9df8ce98c2a14fb60c2f581853011e32eb4bed0f
# Verify hashes in table, then:
mkdir -p glvnd xorgproto
tar -xf glvnd.tar.gz -C glvnd --strip-components=1
tar -xf xorgproto.tar.gz -C xorgproto --strip-components=1
cd "$BACKEND_ROOT"
bash scripts/f02_b3_2_runtime/build-gl.sh
```

The script extracts X11/XCB headers from the pinned Chromium source, installs xorgproto headers, writes pkg-config descriptors for the actual installed X11/Xext libraries, and builds genuine GLVND with X11/GLX on and EGL/GLES off. It installs privately, not system-wide. The OpenCV runtime requires `LD_LIBRARY_PATH="$R/deps/lib:$R/deps/lib64"`; this also avoids system zlib taking precedence on OpenCV-first import.

## Project packages and tests

```sh
P="$R/venv/bin/python"
C=docs/M3/evidence/cp06-2/pip-freeze-before.txt
export LD_LIBRARY_PATH="$R/deps/lib:$R/deps/lib64"
"$P" -m pip install --no-cache-dir -c "$C" 'torch==2.11.0' 'torchvision==0.26.0'
"$P" -m pip install --no-cache-dir -c "$C" -r requirements-unified.txt
"$P" -m pip install --no-cache-dir -c "$C" 'pi-heif==1.4.0' 'jsonschema==4.26.0'
"$P" -m pip freeze --all
"$P" -m pip check
mkdir -p "$R/pytest-plugin"
printf '"""CP06 Torch-first import bootstrap; no pytest hooks."""\nimport torch\nimport torchvision\n' > "$R/pytest-plugin/cp06_torch_first.py"
export PYTHONPATH="$R/pytest-plugin:$PWD" PYTEST_PLUGINS=cp06_torch_first YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2
# For every acceptance selection, run one isolated process, e.g.:
"$P" scripts/f02_b3_2_runtime/isolated_pytest.py -q tests/test_name.py -ra --tb=short
# The wrapper allocates a fresh owner-only absolute DB per process, sets
# AGRISENSE_DB_PATH, unsets AGRISENCE_DB_PATH, and loads pytest_db_isolation
# before api.app. The child validates _db_path, store.db_path and the actual
# store connection's PRAGMA database_list; it fails closed on any mismatch.
```

The constraints are the actual CP06-2 freeze (`5315e2ed…`). `rfc8785==0.1.4` was added by current unmodified project requirements; `jsonschema==4.26.0` and its dependencies are needed by the accepted F02 tests and were already used in the B3.1 minimal environment. The current freeze is in `evidence/f02-b3-2-execution/pip-freeze-before-tests.txt`; it differs only by RFC8785 and jsonschema plus its four dependencies. Exact tests and outcomes are recorded in the execution evidence, not implied by this recipe.

## Continuation hardening (supersedes script descriptions above)

The three scripts are no longer verbatim copies of the original local build: they now accept `AGRISENCE_RUNTIME_ROOT`, verify **all** named input archives before their extraction, verify the Node-extracted SQLite header, reuse cached archive bytes only after digest validation, and refuse pre-existing extracted source trees. SQLite's mutable `main` URL remains guarded by the recorded exact archive SHA; a changed archive fails closed. GLVND/xorgproto are now extracted by the GL script itself after digest checks. Existing build directories intentionally are not reused as proof of source integrity. No tracked dependency requirement or protected model file changed.

The new entry point `scripts/f02_b3_2_runtime/runtime.sh --preflight` checks an existing runtime without rebuilding, including package inventory, `pip check`, model imports, Python/SQLite/zlib/OpenSSL versions and selected native links. `AGRISENCE_RUNTIME_ROOT=/absolute/private/path ... runtime.sh --build` is a host-specific reconstruction attempt that checks tools and system libraries, refuses to overwrite an existing Python or venv, fetches or reuses archives, delegates SHA checks to the scripts and validates the resulting inventory. `AGRISENCE_BUILD_TOOLS` may point to Meson/Ninja binaries. See script for required system paths. The preflight passed on the existing local runtime. Corrupt-archive tests exercise early rejection in all three build scripts. A **separate clean-host full reconstruction was not performed**; transitive packages not in the historical constraints and system ABI prerequisites must be independently resolved and verified. The new build path is not established portable deployment guidance. The historical commands above remain the record of the prior successful build, not a claim that the modified scripts were used for that build.

## Consumer-integration continuation archive checks

The retained 11 source archives were SHA-256 checked against the table above, including CPython and the extracted Node SQLite header. New tests exercise corrupted bytes for each of the 11 archive names in a private temporary root, using temporary copies of the scripts with toy-file digest substitutions; the original approved digest literals are checked before substitution. Every mutated input failed before extraction/compilation. This is a control-flow test, not an independent build. A separate private extraction verified the recorded Node header hash and rejected an altered header. The retained runtime preflight passed; no clean-host replay or portability approval is implied. For pytest restoration, create a plugin containing only `import torch` and `import torchvision`, then export `PYTEST_PLUGINS=cp06_torch_first`, `PYTHONPATH=<plugin-directory>:$PWD`, `YOLO_AUTOINSTALL=False`, `CUDA_VISIBLE_DEVICES=-1`, `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `TF_NUM_INTRAOP_THREADS=1`, `TF_NUM_INTEROP_THREADS=1`, `TF_CPP_MIN_LOG_LEVEL=2`, and `LD_LIBRARY_PATH=<runtime-root>/deps/lib:<runtime-root>/deps/lib64`. Invoke every acceptance pytest process through `scripts/f02_b3_2_runtime/isolated_pytest.py`: each child gets a fresh exclusive absolute `AGRISENSE_DB_PATH`, the misspelled `AGRISENCE_DB_PATH` is removed, configuration is validated before `api.app` import, and the child verifies application `_db_path`, `GreenhouseStore.db_path`, and `PRAGMA database_list` from that store's own `_connect()` connection. A SQLite audit guard blocks file-backed connections outside the private per-run root except for the two exact SHA-pinned legacy fixture files when opened via `mode=ro&immutable=1` with no WAL/SHM sidecars; raw/writable fixture opens are rejected, and tests that inspect fixture rows copy them below their per-test `tmp_path`. The parent also checks the child PPID, UID, resolved executable and executable SHA-256 against the launching runtime. Historical commands above are not retroactively reclassified by this correction; see the R18 historical execution erratum for the earlier `AGRISENCE_DB_PATH` isolation defect.
