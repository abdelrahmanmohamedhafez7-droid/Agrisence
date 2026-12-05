# F02-C CP02-R4 — runtime qualification

The sandbox was reset before this checkpoint: both the worktree and the runtime were
gone. One bounded runtime recovery was authorized and performed. Everything below is
measured on the rebuilt interpreter, not copied from R3.

```
CPYTHON       = 3.12.12
SQLITE        = 3.50.4
ZLIB          = 1.3.1
OPENSSL       = OpenSSL 3.0.20 7 Apr 2026
PLATFORM      = Linux-6.1.158+-x86_64-with-glibc2.36
PYTEST        = 9.2.0
GLVND         = NOT_EXERCISED_BY_THIS_CLOSURE
```


## The two blockers that had to be resolved, and how

Both were silent. Neither would have been visible from a passing build alone, and both
would have produced a runtime that *claimed* the required identities while failing at the
first real query. They are recorded because the recovery was authorized once and an
undetected defect here would have invalidated every measurement downstream.

### 1. `_sqlite3` was skipped, not failed

The first build reported success. `make install` finished, and
`python3.12 -m venv` was created. The interpreter then could not import `sqlite3`:

```
ModuleNotFoundError: No module named '_sqlite3'
```

`configure` had logged:

```
checking for sqlite3 >= 3.7.15... no
checking for sqlite3.h... no
checking for stdlib extension module _sqlite3... disabled
```

The cause was that **`pkg-config` is not installed in this sandbox at all** (`apt` did
not provide it, and the canonical recovery archive set contains no `pkg-config`). With no
`pkg-config` present, `configure` never finds a `sqlite3.pc`, so the extension is
classified `disabled` rather than `missing` — a distinction that matters, because
`disabled` produces no error and no warning at build time.

The fix is to state the paths directly rather than to pretend `pkg-config` exists:

```
LIBSQLITE3_CFLAGS="-I$PREFIX/include" LIBSQLITE3_LIBS="-L$PREFIX/lib -lsqlite3 -lm -ldl -lpthread"
```

after which `configure` logs `checking for sqlite3 >= 3.7.15... yes` and
`checking for stdlib extension module _sqlite3... yes`.

### 2. The header in the archive set is truncated, and the first library was built against it

`sqlite.tar.gz` unpacks to a repository (`nature-sqlite-main`) whose `lib/sqlite3.h` is
**73,343 bytes and ends inside an unterminated `#ifndef SQLITE3_H`**. It is a fragment of a
header, not a header. The second verified archive, `sqlite-header.tar.gz`, contains a
complete 661,968-byte `sqlite3.h` at the same version (`SQLITE_VERSION "3.50.4"`,
`SQLITE_VERSION_NUMBER 3050004`).

Building the static library against the truncated header first *succeeded* — the compiler
only needs the declarations it actually references — and produced a 1,684,932-byte
`libsqlite3.a` that linked and answered `sqlite3_libversion() = 3.50.4`. It was still
wrong. The header was replaced with the complete one and the amalgamation recompiled
before any Python build used it.

This is exactly the class of failure Central's standing instruction targets: a matching
version string is not proof. The check that actually settles it is compiling a translation
unit that includes `<sqlite3.h>` and evaluates `SQLITE_VERSION_NUMBER`, which fails
loudly on a truncated header:

```
sqlite3.h:1: error: unterminated #ifndef
```

### 3. zlib and OpenSSL were built from the same verified archive set

`_bz2`, `zlib` and `_ssl` were all `missing` initially. `zlib.tar.gz` (1.3.1) and
`openssl.tar.gz` (3.0.20) were built into the same prefix and `configure` then reported
`zlib... yes` and `_ssl... yes`. `_ssl` matters even though F02-C performs no network
I/O: without it `pip` cannot reach a TLS index and the venv cannot be populated at all.

## What this qualification does *not* establish

- It does not re-qualify the R3 runtime. It is a **new** runtime, and the pre-correction
  measurement (170 passed) is the evidence that it reproduces R3 behaviour.
- It does not claim the 123-entry package freeze, `PACKAGE_FREEZE_SHA256`,
  `BUILD_TOOLS_FREEZE_SHA256` or `PTH_SHA256` identities. Those describe the R3 host
  freeze, whose build-tools set (`pkg-config` among them) differs from what the archive
  set can reproduce. The package set installed here is measured directly instead:

```
# 7 distributions
iniconfig==2.3.1
packaging==26.4
pip==26.3
pluggy==1.7.0
Pygments==2.21.0
pytest==9.2.0
rfc8785==0.1.4
```
