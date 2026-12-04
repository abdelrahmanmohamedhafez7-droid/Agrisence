# CP01-R2 — runtime reconstruction recipe (durable)

**CHECKPOINT** `F02_B4_CP01_R2_QUALIFIED_VERIFICATION`
**AUTHORIZATION** exactly one isolated reconstruction (`ADDITIONAL_RECONSTRUCTIONS=0`).
**STATUS OF THE SURVIVING RUNTIME** `RUNTIME_SURVIVAL=FAILED_NOT_SURVIVED`

The R1 runtime is **gone**. This is a loss of live bytes and is not described as
preservation. There is no surviving runtime to revalidate, so the single
authorized reconstruction is used instead.

## 1. Nothing was approximated

No preserved freeze list, `.pth`, or `pyvenv.cfg` was found anywhere in the
repository. The required identity is therefore reproduced from the **recorded
version pins only**, and any identity that cannot be reproduced must be reported
as unreproduced rather than approximated.

Required identity:

| Component | Required |
|---|---|
| CPython | 3.12.12 |
| SQLite | 3.50.4 |
| OpenSSL | 3.0.20 |
| `PACKAGE_FREEZE_ENTRIES` | 123 |
| `PACKAGE_FREEZE_SHA256` | `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597` |
| `BUILD_TOOLS_FREEZE_SHA256` | `60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2` |
| `PTH_SHA256` | `2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224` |

The three package-level hashes depend on the exact installed wheel set. They can
only be confirmed **after** installation; they are not assumed.

## 2. Why source builds

The sandbox has no development headers — no `zlib.h`, `openssl/ssl.h`,
`sqlite3.h`, `ncurses`, `readline` — and no `autoconf`, `pkg-config` or `xxd`.
A system-linked interpreter therefore cannot reproduce the pinned versions. zlib,
OpenSSL and SQLite are built from source into a private prefix, and CPython is
built against that prefix.

## 3. Pinned sources, with measured digests

All four fetched from `codeload.github.com` (the `python.org` FTP host is not
reachable from this environment).

| Source | SHA-256 of the fetched tarball |
|---|---|
| CPython 3.12.12 | `75fb57ada69fbd9c95964508a0ebb37aa4086dde48debb22771cd8cc4338226c` |
| OpenSSL 3.0.20 | `ae5ca65c744cc402e49dadd6c2bce599cb6601687898bef79cc783f1ef801ece` |
| SQLite 3.50.4 | `74ed9d2e5930d79564d92b838a61f943a9df01403b51f479fb64ce9aa5dca70d` |
| zlib 1.3.1 | `17e88863f3600672ab49182f217281b6fc4d3c762bde361935e436a95214d05c` |

Recipe script: `reconstruction/build.sh`,
sha256 `aad2ff27f3c96839ab78b962eb66cfe037dc76d00395b0eec692905ce4af5dcb`.

## 4. Build order

1. zlib → `prefix/lib/libz.so`, `prefix/include/zlib.h`
2. OpenSSL 3.0.20 → static, no-shared, with `zlib` from the prefix
3. SQLite 3.50.4 → amalgamation into the prefix
4. CPython 3.12.12 → `--with-openssl=<prefix>`, `--enable-optimizations`

## 5. What this reconstruction does and does not establish

It establishes a runtime with the pinned component versions, built from pinned
source digests under a recorded recipe.

It does **not** establish native equivalence to the lost R1 runtime. The R1
freeze list is unavailable, so `PACKAGE_FREEZE_ENTRIES=123` and its digest cannot
be reproduced from any artefact in this repository. That gap is reported, not
closed by assertion.

## 6. Ephemeral location

The build lives at `/tmp/rbuild` — outside the repository, deliberately, since
runtime binaries and virtual environments are never published. Only this recipe
and the source digests are durable.
