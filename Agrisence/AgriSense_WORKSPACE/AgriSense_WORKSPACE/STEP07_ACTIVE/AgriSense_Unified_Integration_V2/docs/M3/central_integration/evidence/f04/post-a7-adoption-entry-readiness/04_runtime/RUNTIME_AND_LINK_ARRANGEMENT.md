# 05 — qualified runtime: relocation, canonical root, RUNPATH, launcher policy

## Current state — re-verified in R1, nothing rebuilt

| Item | Value | Verified |
|---|---|---|
| canonical runtime root | `/home/user/agrisence-a3/runtime` (real directory, not a link) | `ls -ld` |
| interpreter | CPython **3.12.12** | `sys.version` |
| SQLite | **3.50.4** | `sqlite3.sqlite_version` |
| OpenSSL | **3.0.20** | `ssl.OPENSSL_VERSION` |
| zlib | **1.3.1** | `zlib.ZLIB_RUNTIME_VERSION` |
| PTH digest | `2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224` | `sha256sum` |
| dependency freeze | 123 entries, sha256 `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597` | `pip freeze --all` |
| `pip check` | `No broken requirements found.` | |
| interpreter prefix | `sys.prefix = .../venv`, `sys.base_prefix = .../runtime/python312` | |

**Freeze note (a correction to a mid-run observation).** A mid-run comparison appeared to show 122
entries and did not match. The cause was the verb: the canonical script records
`pip freeze --all`, which includes `pip==25.0.1` itself; a plain `pip freeze` omits it. Re-running
with `--all` reproduces **123 entries, byte-identical, same SHA-256** (`75d305cf…`). The runtime was
never altered; a wrongly-shaped command nearly produced a false "environment drift" finding.

## The relocation, and why the layout is what it is

The runtime was built once, by the canonical procedure, at the build root. It was then **moved**
(not rebuilt) to the canonical A3 root. A move breaks three things, all repaired without rebuilding:

1. **Absolute paths in the venv.** `pyvenv.cfg` (`home=`, `executable=`), the
   `venv/bin/python{,.3,3.12}` symlinks, and the console-script shebangs all encode the old root.
   Repaired by rewriting `pyvenv.cfg`, re-pointing the interpreter links at
   `$A3/runtime/python312/bin/python3.12`, and rewriting shebangs. (Note for future agents: `sed`
   with `#` as the delimiter fails in this shell — use `|`.)
2. **The launcher refuses a symlinked root.** `a3_launch.py:108-121` does
   `os.lstat(path)` and refuses if `S_ISLNK`, refuses if `os.path.realpath(path) != path`, and
   refuses if the uid differs — raising `LAUNCH_RUNTIME_UNSAFE`. This is correct fail-closed
   behaviour and is why the runtime **must** live at its real path, not behind a convenient link.
   EP-01's first A06 attempt hit exactly this and was recorded as `a06_attempt1.log`
   (`LAUNCH_RUNTIME_UNSAFE`, overall status 3).
3. **Baked absolute `RUNPATH`.** The interpreter and the native extension modules were linked with

   ```
   RUNPATH = /home/user/central-f04-entry/a3-runtime/deps/lib:/home/user/central-f04-entry/a3-runtime/deps/lib64
   ```

   (confirmed by `readelf -d` on `python3.12`, `_ssl*.so`, `_sqlite3*.so`). After the move, that
   path no longer resolves, so `_ssl`, `_sqlite3` and `zlib` fail to load. A **compatibility
   symlink** restores it:

   ```
   /home/user/central-f04-entry/a3-runtime -> /home/user/agrisence-a3/runtime
   ```

## The compatibility link does not bypass any predicate

This is the property Central asked to be documented explicitly.

* The link exists **only** to satisfy the dynamic loader's `RUNPATH`. It is never passed to the
  launcher and never becomes a runtime root.
* The launcher resolves the runtime from `AGRISENCE_RUNTIME_ROOT`, which is set to the **real**
  directory `/home/user/agrisence-a3/runtime`. The launcher's own `lstat` / `realpath` / uid
  checks therefore run against the real path and pass.
* The A06 run, the 100-node connected run and both 225-node runs all show
  `"launch": {"verdict": "SUPPRESSED_OK"}` and `post_state: "PASS"` in the wrapper's final record,
  with `db_path` inside the private assignment — i.e. the private-root and runtime-authority
  predicates were satisfied on every run.
* If the real directory is ever replaced by a link to itself, the launcher fails closed
  (`LAUNCH_RUNTIME_UNSAFE`). The link cannot be used to smuggle a different runtime root past it.

## Native linkage (no system fallback)

```
libssl.so.3      => /home/user/central-f04-entry/a3-runtime/deps/lib64/libssl.so.3
libcrypto.so.3   => /home/user/central-f04-entry/a3-runtime/deps/lib64/libcrypto.so.3
libsqlite3.so.0  => /home/user/central-f04-entry/a3-runtime/deps/lib/libsqlite3.so.0
```

The three extension modules themselves resolve inside the runtime
(`<R>/python312/lib/python3.12/lib-dynload/`). No host OpenSSL, SQLite or zlib is used.

## Resume manifest

A rebuild is **not** required to resume. To resume on a fresh allocation, in order:

1. `git checkout <branch> && git rev-parse HEAD` — confirm against `14_refs/ENTRY_IDENTITY.txt`.
2. Confirm `/home/user/agrisence-a3/runtime` exists as a **real directory**, not a link.
3. Confirm the four versions and the PTH digest above; then
   `…/venv/bin/python -m pip freeze --all | sha256sum` must equal `75d305cf…`.
4. Re-create `…/central-f04-entry/a3-runtime` as a symlink to the real root if absent, otherwise
   native imports fail.
5. Re-create `/tmp/a3-tmp` as mode 0700 and export
   `A3_ROOT=/home/user/agrisence-a3`, `AGRISENCE_RUNTIME_ROOT=/home/user/agrisence-a3/runtime`.
6. Run one A06 control through `a3_run.py` as a readiness probe before any population run.

Only if step 2 or 3 fails is a rebuild needed; the canonical procedure is
`docs/M3/central_integration/evidence/f02-b4/cp01-r3-final-verification/recovery/` plus
`scripts/f02_b3_2_runtime/runtime.sh --build` (~12 min, ~10 GB on a 2-vCPU/4 GB host).
