# M3-E CP06-PRE — focused runtime compatibility evidence

## Scope and result

Starting checkout: `arena/39adb68d-agrisence` at `336b94a29812211c8033210805752b59f72aecc6`, in a separate clean clone. This evidence commit changes only this document and its adjacent pip freeze; its parent is the tested SHA. The original dirty checkout was not used for testing or modified. Its HEAD remained `fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd`; before and after, `git status --porcelain -z | sha256sum` was `4c16af753b11c316510bbcf387737aa260eabb4b7aed36ab3bb4a51bdfdfdff2`, `git diff --binary | sha256sum` was `773cd58332c01f0d1955c5c90375eda24dd2f0f9714cb1c2ef85962e6b7472fd`, and `git ls-files --others --exclude-standard -z | sort -z | xargs -0 -r sha256sum | sha256sum` was `13b4cfccaf32f98be15f5accc9ab655737b0bb69a2fa411778de9d80494a6c71`.

The previously blocked OpenCV import and both formerly failing real cucumber disease tests passed in this rebuilt environment. The real HTTP disease/climate startup tests also passed in **both** isolated-process orders. No mocks or assertions were altered. These results support **focused acceptance testing in this exact temporary environment**, not full-repository or deployment acceptance. Independent review remains required.

## Environment and reconstruction

Linux x86-64, GCC 12.2.0; source-built CPython **3.12.12**, venv `/home/user/.cache/agrisence-cp05/venv`; OpenSSL 3.0.20. Requirements were installed unmodified. The exact complete resolved package list is `M3_E_CP06_PRE_PIP_FREEZE.txt`. Key versions: torch 2.11.0 (runtime `2.11.0+cu130`, CUDA unavailable), torchvision 0.26.0, TensorFlow 2.20.0, ultralytics 8.4.192, opencv-python 5.1.0.95 (`cv2.__version__` 5.1.0), NumPy 2.1.3, pandas 2.2.3, pytest 9.2.0. The PyPI Torch wheels include CUDA libraries, but tests ran on CPU; no GPU claim.

The Debian package manager could not fetch package indexes in this network. A **genuine upstream NVIDIA libglvnd 1.6.0** build (not a stub) was installed system-wide under `/usr/local/lib/x86_64-linux-gnu`: `libGL.so.1`, `libGLX.so.0`, `libGLdispatch.so.0`; `ldconfig` registered them. The build used Meson, X11/GLX enabled, EGL/GLES disabled, system X11/Xext runtimes, xorgproto 2022.1 and curated X11/XCB development headers from Chromium source commit `9df8ce98c2a14fb60c2f581853011e32eb4bed0f`. This fixes the loader on this host only; it is not a committed or portable OS dependency. A maintained distribution `libgl1`/GLVND installation is preferable where available.

CPython was built with local zlib 1.3.1, SQLite 3.50.4, bzip2 1.0.8, liblzma 5.4.1, OpenSSL 3.0.20 and matching libffi 3.4.4 headers against the installed system libffi runtime. It was configured with `CPPFLAGS=-I$DEPS/include`, `LDFLAGS="-L$DEPS/lib -Wl,-rpath,$DEPS/lib"`, explicit `LIBSQLITE3_*`, `ZLIB_*`, `LIBFFI_*`, `LIBLZMA_*`, `BZIP2_*` flags and `./configure --prefix="$ROOT/python312" --with-openssl="$DEPS" --with-ensurepip=install`. The first SQLite header extracted from the amalgamation mistakenly included definitions, causing duplicate symbols; it was replaced by the unmodified SQLite 3.50.4 header in Node v24.7.0 commit `d795edb56765d4ec743bcda5a0c1452bed74de0c` (header SHA-256 `abd1514e0351f79393d1be882830afdb40a8099e8257f311f0bfdf8486f11bea`), with matching SQLite source ID, then the Python `_sqlite3` module was rebuilt and reinstalled. A first standard-library SQLite test found FTS4 missing; SQLite was rebuilt with FTS3, FTS3 parentheses, FTS4, FTS5 and RTree enabled; the tests below then passed. No application files or dependency declarations were changed.

Source archive SHA-256s: CPython v3.12.12 `75fb57ada69fbd9c95964508a0ebb37aa4086dde48debb22771cd8cc4338226c`; zlib v1.3.1 `17e88863f3600672ab49182f217281b6fc4d3c762bde361935e436a95214d05c`; SQLite 3.50.4 amalgamation from `weiwenhao/nature-sqlite` main `33b67f7b24829f36517922892089d0038c05f2a673b527f02be64552a5f2a1e4`; libglvnd v1.6.0 `e31dd71441604cf7467397e740af8070caa84133b5ed71241d3d5ca84c950baf`; xorgproto 2022.1 `c71bf448d27997346945043d7aebb495c7162a6df98f3c17301bd6f636be983b`; OpenSSL 3.0.20 `ae5ca65c744cc402e49dadd6c2bce599cb6601687898bef79cc783f1ef801ece`. These record downloaded bytes, not independent provenance authentication.

## Executed verification

Commands below were run from backend directory `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2` in the clean checkout; `ROOT=/home/user/.cache/agrisence-cp05`.

```bash
"$ROOT/venv/bin/python" -m pip install --no-cache-dir 'torch==2.11.0' 'torchvision==0.26.0'
"$ROOT/venv/bin/python" -m pip install --no-cache-dir -r requirements-unified.txt
"$ROOT/venv/bin/python" -c 'import cv2; print("cv2",cv2.__version__,cv2.__file__)'
"$ROOT/venv/bin/python" -m pip check
export PYTHONPATH="$PWD" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1
"$ROOT/venv/bin/python" -m pytest -q \
  tests/test_m3_b_real_models.py::test_cucumber_disease_real_inference_real_weights \
  tests/test_m3_b_real_models.py::test_disease_endpoint_real_end_to_end_both_crops \
  tests/test_m3_b_startup.py::test_import_order_disease_first_subprocess \
  tests/test_m3_b_startup.py::test_import_order_climate_first_subprocess
"$ROOT/venv/bin/python" -m test test_zlib test_sqlite3 -j2
```

Results: both installs exit 0; `import cv2` exit 0, version 5.1.0; `pip check` exit 0, `No broken requirements found.` Focused pytest exit 0: **4 passed, 1 warning in 27.08s** (Starlette's `httpx` deprecation warning). The two startup tests use separate Python subprocesses and actual HTTP test-client operations, assert successful real tomato disease classification and real climate forecast, and assert no actuator, pump, ESP32 or ventilation execution. Standard-library tests exit 0: `test_zlib` and `test_sqlite3` passed; **550 tests run, 7 skipped**. The initial SQLite test run failed only on missing FTS4 before the rebuilt library described above.

```bash
"$ROOT/venv/bin/python" -c 'import sys,sqlite3,zlib,ssl; print(sys.version); print("sqlite",sqlite3.sqlite_version, sqlite3.connect(":memory:").execute("select sqlite_source_id()").fetchone()[0]); print("zlib",zlib.ZLIB_VERSION,zlib.ZLIB_RUNTIME_VERSION); print(ssl.OPENSSL_VERSION)'
ldd "$ROOT/python312/lib/python3.12/lib-dynload/_sqlite3.cpython-312-x86_64-linux-gnu.so"
ldd "$ROOT/python312/lib/python3.12/lib-dynload/zlib.cpython-312-x86_64-linux-gnu.so"
```

SQLite compile header `SQLITE_VERSION` **3.50.4**, header `SQLITE_SOURCE_ID` and runtime `sqlite_source_id()` both `2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3`; runtime version **3.50.4**. Zlib compile/runtime versions **1.3.1 / 1.3.1**. `ldd` resolves both SQLite and zlib from `$ROOT/deps/lib`. The earlier environment's reported SQLite 3.50.4 headers / 3.40.1 runtime and zlib 1.3.1 headers / 1.2.13 runtime mismatches do **not** apply to this reconstruction; they do not establish suitability of the lost earlier environment.

## Limits / remaining gates

The clone, venv, source-build tooling and `/usr/local` libraries are ephemeral and can disappear on reset; reproducing the environment on another host remains a deployment gate. These focused tests do not establish full-suite, cross-platform, production, security, GPU, scientific or physical-hardware acceptance. The historical `cucumber-strict` and trusted-timezone exclusions and `M3-B-RUNTIME-EXCEPTION-001` / model-runtime obligations are not cleared or rewritten by this evidence. Historical M3-B limitations remain recorded in `M3_B_RUNTIME_REPRODUCIBILITY.md`. No full suite, tracked dependency changes, artifact replacement, retraining, physical actuation, M3-F, PR, merge or force push was performed. Stop for independent review.
