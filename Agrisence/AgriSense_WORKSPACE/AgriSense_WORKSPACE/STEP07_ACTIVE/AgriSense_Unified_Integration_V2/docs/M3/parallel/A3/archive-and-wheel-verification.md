# A3 — Archive and Wheel Verification

Everything in this document was produced from bytes actually fetched in the A3 clean
host (cold network acquisition into an empty A3 root) and then verified locally.
Hashes are records of downloaded bytes; they authenticate *identity*, not upstream
provenance or publisher signing.

---

## 1. Source archives (11 approved inputs)

`runtime.sh --build` refuses to extract anything it has not verified, and the three
build scripts re-verify each archive themselves. All eleven matched.

| # | Input | URL (as pinned in the R12 scripts) | SHA-256 (actual = expected) |
|---|---|---|---|
| 1 | CPython v3.12.12 | `codeload.github.com/python/cpython/tar.gz/refs/tags/v3.12.12` | `75fb57ada69fbd9c95964508a0ebb37aa4086dde48debb22771cd8cc4338226c` |
| 2 | zlib v1.3.1 | `codeload.github.com/madler/zlib/tar.gz/refs/tags/v1.3.1` | `17e88863f3600672ab49182f217281b6fc4d3c762bde361935e436a95214d05c` |
| 3 | OpenSSL 3.0.20 | `codeload.github.com/openssl/openssl/tar.gz/refs/tags/openssl-3.0.20` | `ae5ca65c744cc402e49dadd6c2bce599cb6601687898bef79cc783f1ef801ece` |
| 4 | SQLite 3.50.4 amalgamation | `codeload.github.com/weiwenhao/nature-sqlite/tar.gz/refs/heads/main` (mutable branch) | `33b67f7b24829f36517922892089d0038c05f2a673b527f02be64552a5f2a1e4` |
| 5 | Node SQLite header source | `codeload.github.com/nodejs/node/tar.gz/d795edb56765d4ec743bcda5a0c1452bed74de0c` | `6791cbe6a8232acd046dca71e70f44a287620e68066e2897c79f91932e926e9d` |
| 6 | bzip2 1.0.8 | `codeload.github.com/libarchive/bzip2/tar.gz/refs/tags/bzip2-1.0.8` | `db106b740252669664fd8f3a1c69fe7f689d5cd4b132f82ba82b9afba27627df` |
| 7 | xz 5.4.1 | `codeload.github.com/tukaani-project/xz/tar.gz/refs/tags/v5.4.1` | `65909aecb4a82556b19cead60ea6b10ae93332162ad2406f9639c10ac62d2ad1` |
| 8 | libffi 3.4.4 | `codeload.github.com/libffi/libffi/tar.gz/refs/tags/v3.4.4` | `828639972716ed18833df7b659b32060591fe0eb625a8d34078920d33c2dc867` |
| 9 | GLVND 1.6.0 | `codeload.github.com/NVIDIA/libglvnd/tar.gz/refs/tags/v1.6.0` | `e31dd71441604cf7467397e740af8070caa84133b5ed71241d3d5ca84c950baf` |
| 10 | xorgproto 2022.1 | `codeload.github.com/wep21/xorgproto/tar.gz/refs/tags/xorgproto-2022.1` | `78217ba3acd517ed5b12933ee24e5c41fb7409ced8e9b4c0fa7bf08464e6d675` |
| 11 | Chromium-net (X11/XCB headers) | `codeload.github.com/hanpfei/chromium-net/tar.gz/9df8ce98c2a14fb60c2f581853011e32eb4bed0f` | `cb742411df4f6ad5ebcfc67ab7248a144bd1978bb389e166bbf2aefc604f6e01` |

Evidence: `evidence/cp01-p1/archive-verification.txt` (raw `sha256sum -c` output, exit 0).

### 1.1 The mutable SQLite URL was guarded by digest

`refs/heads/main` of a third-party mirror is mutable by construction. The build
script pins the exact archive digest, so a changed upstream archive fails closed
before extraction. The archive fetched here matched the approved digest exactly.

### 1.2 SQLite header verified separately

The header is *not* taken from the amalgamation (doing so reintroduced definitions
and broke `_sqlite3` in the earlier CP06 attempt). It is extracted from the pinned
Node commit and checked independently:

```
abd1514e0351f79393d1be882830afdb40a8099e8257f311f0bfdf8486f11bea  deps/include/sqlite3.h
#define SQLITE_VERSION        "3.50.4"
#define SQLITE_SOURCE_ID      "2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3"
```

Runtime `sqlite_source_id()` returns the same string, so compile-time and run-time
identity agree.

### 1.3 R12 vs CP06 xorgproto identities are distinct — not confused

| Identity | Digest | Used here? |
|---|---|---|
| R12 `wep21/xorgproto xorgproto-2022.1` (pinned in `build-gl.sh`) | `78217ba3acd517ed5b12933ee24e5c41fb7409ced8e9b4c0fa7bf08464e6d675` | **yes** |
| CP06 historical archive (recorded in `M3_E_CP06_PRE_RUNTIME_VERIFICATION.md`) | `c71bf448d27997346945043d7aebb495c7162a6df98f3c17301bd6f636be983b` | no |

The final F02 package freeze (`75d305cf…`) and the CP06-2 constraints file
(`5315e2ed…`) are likewise treated as distinct files and never regenerated.

---

## 2. Native libraries built locally

| Library | Version | Where | Note |
|---|---|---|---|
| zlib | 1.3.1 | `deps/lib/libz.so.1.3.1` | compiled; `_zlib` links locally |
| OpenSSL | 3.0.20 | `deps/lib64/lib{crypto,ssl}.so.3` | `./config --prefix=… --openssldir=… shared no-tests` |
| SQLite | 3.50.4 | `deps/lib/libsqlite3.so.0` | FTS3 + FTS3_PARENTHESIS + FTS4 + FTS5 + RTREE |
| bzip2 | 1.0.8 | `deps/lib/libbz2.a` | static |
| liblzma | 5.4.1 (system runtime) | symlink + upstream headers | ABI-matched headers |
| libffi | 3.4.4 (system runtime) | symlink + generated header | header generated from the 3.4.4 template for x86-64 |
| GLVND | 1.6.0 | `deps/lib/libGL.so.1.7.0`, `libGLX.so.0.0.0`, `libGLdispatch.so.0.0.0` | genuine Meson build, X11/GLX on, EGL/GLES off — **not** a stub |

X11/Xext runtimes are the distribution's `libX11.so.6` / `libXext.so.6`; the
*headers* come from the pinned Chromium source, and pkg-config descriptors were
written for the actual installed runtimes.

### 2.1 Observed native linkage

```
_ssl     → libssl.so.3      => /home/user/agrisence-a3/runtime/deps/lib64/libssl.so.3
_sqlite3 → libsqlite3.so.0  => /home/user/agrisence-a3/runtime/deps/lib/libsqlite3.so.0
zlib     → libz.so.1        => /home/user/agrisence-a3/runtime/deps/lib/libz.so.1
libGL.so.1 → libGLX.so.0    => …/deps/lib/libGLX.so.0
             libGLdispatch  => …/deps/lib/libGLdispatch.so.0
```

`libGL.so.1` must be resolvable at import time, i.e. `LD_LIBRARY_PATH` must include
`deps/lib:deps/lib64`. This is a **hard runtime requirement**, and the A3 wrapper
sets it. A first capture of the version probe failed closed with
`ImportError: libGL.so.1` precisely because that variable was missing; the failure
is preserved in `evidence/cp01-p2/runtime-verification-first-attempt.txt`.

---

## 3. Wheel-level record

122 distinct wheels were downloaded from the **default PyPI index** (no
`--index-url`, no `--extra-index-url`, no CUDA wheel host). The full machine-extracted
list is `evidence/cp01-p2/wheel-record.txt`. Headline entries:

| Package | Wheel actually installed | Platform tag |
|---|---|---|
| torch 2.11.0 | `torch-2.11.0-cp312-cp312-manylinux_2_28_x86_64.whl` | manylinux_2_28 x86_64 |
| torchvision 0.26.0 | `torchvision-0.26.0-cp312-cp312-manylinux_2_28_x86_64.whl` | manylinux_2_28 x86_64 |
| tensorflow 2.20.0 | `tensorflow-2.20.0-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl` | manylinux2014 |
| ultralytics 8.4.192 | `ultralytics-8.4.192-py3-none-any.whl` | any |
| numpy 2.1.3 | `numpy-2.1.3-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl` | manylinux2014 |
| pandas 2.2.3 | `pandas-2.2.3-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl` | manylinux2014 |
| catboost 1.2.8 | `catboost-1.2.8-cp312-cp312-manylinux2014_x86_64.whl` | manylinux2014 |
| lightgbm 4.6.0 | `lightgbm-4.6.0-py3-none-manylinux_2_28_x86_64.whl` | manylinux_2_28 |
| xgboost 3.1.3 | `xgboost-3.1.3-py3-none-manylinux_2_28_x86_64.whl` | manylinux_2_28 |
| CUDA runtime stack | 20 `nvidia_*` / `cuda_*` wheels, e.g. `nvidia_cudnn_cu13-9.19.0.56`, `nvidia_cublas-13.1.0.3`, `cuda_toolkit-13.0.2` | manylinux |

**Local version suffix, stated honestly:** the installed metadata reports
`torch 2.11.0+cu130` / `torchvision 0.26.0+cu130` (matching the approved expected
runtime versions) while the wheel *filenames* carry no `+cu130`. The +cu130 marker
comes from the wheel's own metadata as published on the default index. This run does
**not** claim an authenticated CUDA artifact provenance, and it does not use the
CUDA stack: `CUDA_VISIBLE_DEVICES=-1`, `torch.cuda.is_available()` is `False`, and
all execution is CPU.

---

## 4. Package inventory — byte comparison against the recorded freeze

```
$ venv/bin/python -m pip freeze --all > evidence/cp01-p2/pip-freeze-after.txt
$ sha256sum evidence/cp01-p2/pip-freeze-after.txt
75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597
$ sha256sum docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt
75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597
$ cmp …  → FREEZE_BYTE_IDENTICAL=YES      (123 entries)
$ venv/bin/python -m pip check → No broken requirements found.   (exit 0)
```

Nothing was upgraded silently: pip stayed at 25.0.1 and setuptools at 81.0.0, i.e.
exactly what the recorded freeze requires. Torch was installed with the documented
`-c docs/M3/evidence/cp06-2/pip-freeze-before.txt` constraint set, then the unified
requirements were installed under the same constraints, then `pi-heif==1.4.0` and
`jsonschema==4.26.0`.

---

## 5. Scientific artifacts verified during inference

14 artifacts were digested during the real-inference run and compared with their
recorded sources — 14 present, 0 missing, 0 mismatches:

| Artifact | SHA-256 (prefix) | Recorded in |
|---|---|---|
| `models/tomato/v1/best_finetuned_model.pth` | `b5c498e22a2162f6…` | `model_registry.json` |
| `models/cucumber/v1/bestmodel.pt` | `22b80a1570ee0713…` | `model_registry.json` |
| `models/cucumber/v1/lesion_detector_yolo11n.pt` | `15d4399e4f20ff77…` | `model_registry.json` |
| `artifacts/gru_model.keras` | `b885b95e0aee1ccc…` | `docs/M3/M3_B_RUNTIME_REPRODUCIBILITY.md` |
| `artifacts/catboost_tair.cbm` | `1cc640fea649daa8…` | same |
| `artifacts/feature_scaler.json` | `b81d0223989c2941…` | same |
| `artifacts/target_scaler.json` | `1338f8eaaa9b96a8…` | same |
| `artifacts/metadata.json` | `92f504424737647f…` | same |
| `artifacts/cucumber_models/{tair,rhair}_{lightgbm,xgboost,extratrees}` (6 files) | see run output | `artifacts/cucumber_ensemble_manifest.json` |

Full detail: `evidence/inference.json → artifact_identities`.
