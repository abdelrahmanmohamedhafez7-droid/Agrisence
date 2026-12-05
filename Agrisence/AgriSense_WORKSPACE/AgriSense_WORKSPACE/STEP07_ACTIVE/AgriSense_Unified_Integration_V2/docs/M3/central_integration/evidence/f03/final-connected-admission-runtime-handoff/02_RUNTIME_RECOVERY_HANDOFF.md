# Runtime recovery and exact-candidate verification handoff

Reproducible instructions for the one remaining blocker. No new runtime framework, no
downloads attempted in this assignment, no TLS relaxation.

## Canonical qualification target

```
CPython               3.12.12
SQLite                3.50.4
OpenSSL               3.0.20
zlib                  1.3.1
GLVND                 1.6.0
PACKAGE_FREEZE_ENTRIES      123
PACKAGE_FREEZE_SHA256       75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597
BUILD_TOOLS_FREEZE_SHA256   60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2
PTH_SHA256                  2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224
```

## State found

```
/home/user/agrisence-a3/runtime            ABSENT
/home/user/.cache/agrisence-r3/runtime     ABSENT
```

The prior round's bounded rebuild failed and is preserved as a record, not retried:

* `uv python install 3.12.12` → python-build-standalone release download refused at connect
  (`invalid peer certificate: UnknownIssuer`; `tls handshake eof` with native TLS).
* Direct `curl` of the release asset → `SSL_ERROR_SYSCALL` to `release-assets.githubusercontent.com`.
* `python.org/ftp` unreachable (`status=000`).
* pypi reachable but hosts no CPython distribution (`cpython`, `python-standalone` → 404).

## Verification once a qualified runtime exists

1. Confirm the interpreter, then the four library identities:
   `python -c "import platform,sqlite3,ssl,zlib;print(platform.python_version(),sqlite3.sqlite_version,ssl.OPENSSL_VERSION,zlib.ZLIB_VERSION)"`
   must print `3.12.12 3.50.4 OpenSSL 3.0.20 ... 1.3.1`.
2. Confirm the 123-entry freeze and the three digests above.
3. Check out the exact candidate: `2326e76a8332b3924a4e334ca1b2346c79bf93df`
   (tree `3648fa97…` is the ENTRY tree; the candidate tree is recorded in `PUBLISHED_CANDIDATE.txt`).
4. Run the four F03 files plus the F02-C and domain populations. Expected node counts are
   40 / 17 / 68 / 49 = **174** F03 nodes, of which **173 pass and 1 passes or skips** —
   `test_A06_runtime_identity_is_the_qualified_one` must change from SKIP to PASS. If it does
   not, the runtime is not the qualified one and the run proves nothing new.
5. F02-C must be **192** and domain **161**, unchanged.
6. Publish the new JUnit beside this directory; do not overwrite this record.

## What this round's numbers are, and are not

They are real executions of the exact published source on `3.11.2 / 3.40.1`, sufficient to
establish the D01–D03 behaviors (which do not depend on SQLite 3.50 specifics). They are
**not** a qualified certification and must not be cited as one. The SQLite-version-sensitive
claim here is WAL behavior, which is stable across both versions but is only *certified* by
the qualified run.
