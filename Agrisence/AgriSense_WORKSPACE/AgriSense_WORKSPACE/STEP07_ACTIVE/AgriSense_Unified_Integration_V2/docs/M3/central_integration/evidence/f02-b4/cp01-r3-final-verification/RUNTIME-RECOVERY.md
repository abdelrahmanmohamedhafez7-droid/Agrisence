# CP01-R3 — canonical runtime recovery result

**CHECKPOINT** `F02_B4_CP01_R3_FINAL_VERIFICATION`

## 1. Survival

```text
RUNTIME_SURVIVAL=PARTIAL_CONSTRUCTED_RECONSTRUCTION_SURVIVED
```

The R1/R2 canonical runtime at `/home/user/cp01b-r4r3-r4r2-attempt/a3-runtime` is
**absent**. The ad-hoc R2 build at `/tmp/rbuild` survived, but it is the
**non-canonical** reconstruction whose freeze Central correctly rejected (21 entries
against 123). It was retained as a fallback and was **not** qualified.

## 2. Recovery method

Bounded recovery continuation **1 of 1**, the only one authorized. Built with the
canonical infrastructure, unmodified:

```text
scripts/f02_b3_2_runtime/runtime.sh --build
  ├─ build-native.sh   (zlib, OpenSSL, SQLite, bzip2, xz headers, libffi)
  ├─ build-python.sh   (CPython 3.12.12 against the local prefix)
  └─ build-gl.sh       (xorgproto + GLVND 1.6.0 via meson/ninja)
then the canonical package installs, then preflight
```

Every source archive digest was verified by the canonical script and passed:

```text
zlib.tar.gz          17e88863f3600672ab49182f217281b6fc4d3c762bde361935e436a95214d05c  OK
openssl.tar.gz       ae5ca65c744cc402e49dadd6c2bce599cb6601687898bef79cc783f1ef801ece  OK
sqlite.tar.gz        33b67f7b24829f36517922892089d0038c05f2a673b527f02be64552a5f2a1e4  OK
sqlite-header.tar.gz 6791cbe6a8232acd046dca71e70f44a287620e68066e2897c79f91932e9269d  OK
bzip.tar.gz          db106b740252669664fd8f3a1c69fe7f689d5cd4b132f82ba82b9afba27627df  OK
xz.tar.gz            65909aecb4a82556b19cead60ea6b10ae93332162ad2406f9639c10ac62d2ad1  OK
ffi.tar.gz           828639972716ed18833df7b659b32060591fe0eb625a8d34078920d33c2dc867  OK
sqlite3.h            abd1514e0351f79393d1be882830afdb40a8099e8257f311f0bfdf8486f11bea  OK
```

## 3. Toolchain prerequisite — a real gap, resolved from preserved material

The canonical preflight requires `meson`, `ninja` and `pkg-config`. All three were
**absent** from this environment. They were not improvised: the preserved
procedure `cp01-b/arena-fresh-continuation/execution/procedure/r2-install-build-tools.sh`
specifies a **separate Python 3.11 build-tooling venv** with pinned versions, and it
was followed exactly:

```text
meson==1.9.2     ninja==1.13.0     pip==23.0.1
pkgconf==3.0.7.post0     pkgconfig==1.5.5     setuptools==66.1.1
```

That is why `BUILD_TOOLS_FREEZE_SHA256` matches: the build tools are their own
venv, not part of the 123-entry runtime freeze.

**Correction to R2:** R2 reported this hash as unreproducible. It is reproducible,
and both the freeze file and the install procedure were in the repository all along.

## 4. Qualified identity — every pin matched

```text
CPython                     3.12.12
SQLite                      3.50.4
SQLite source id            2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3
OpenSSL                     3.0.20
zlib compile / runtime      1.3.1 / 1.3.1
GLVND                       1.6.0

PACKAGE_FREEZE_ENTRIES      123      (required 123)
PACKAGE_FREEZE_SHA256       75d305cf…3597   MATCH
BUILD_TOOLS_FREEZE_SHA256   60a5bf7f…8dd2   MATCH
PTH_SHA256                  2638ce9e…d224   MATCH

pip check                   No broken requirements found.
LOCAL_RUNTIME_PREFLIGHT     PASS
```

The preflight freeze is **byte-identical** to
`docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt`, which is itself
byte-identical to the A2 and A3 read-only references. All three agree.

## 5. Native linkage — verified, not inferred from version strings

```text
_ssl      -> <runtime>/deps/lib64/libssl.so.3
_sqlite3  -> <runtime>/deps/lib/libsqlite3.so.0
zlib      -> <runtime>/deps/lib/libz.so.1
libGL     -> <runtime>/deps/lib/libGLX.so.0   (under the canonical LD_LIBRARY_PATH)
```

No system fallback on any of the four.

## 6. Torch-first bootstrap

The canonical sequence installs `torch==2.11.0` / `torchvision==0.26.0` **first**,
then `requirements-unified.txt`, then `pi-heif` / `jsonschema`. The preflight asserts
`torch.__version__ == 2.11.0+cu130`, `torchvision 0.26.0+cu130`,
`tensorflow 2.20.0`, `cv2 5.1.0`, and that CUDA is **not** available and
ultralytics `AUTOINSTALL` is off. All held.

## 7. Test tooling, isolated from the qualified freeze

`pytest==9.2.0`, `pytest-timeout==2.4.0` and `rfc8785` were added **after** the
qualified freeze was captured. Measured effect: **one** added entry
(`pytest-timeout`); the other two were already pinned in the canonical set. The
recorded `runtime-preflight-freeze.txt` is the pre-tooling snapshot and remains the
qualified artefact.

## 8. Path adaptation

The runtime lives at `/home/user/.cache/agrisence-r3/runtime` rather than the
default `~/.cache/agrisence-b32`. The canonical script supports this through
`AGRISENCE_RUNTIME_ROOT`, which it requires to be absolute. No canonical file was
modified.

## 9. Complete recovery procedure

Published as `recovery/CANONICAL-RECOVERY-PROCEDURE.md`, durable in Git rather than
under `/tmp`.
