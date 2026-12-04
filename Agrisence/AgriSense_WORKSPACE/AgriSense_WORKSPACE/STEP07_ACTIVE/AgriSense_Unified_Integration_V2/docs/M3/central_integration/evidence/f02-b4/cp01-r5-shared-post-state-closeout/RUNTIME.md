# Runtime survival, aliasing and qualification

## Survival

All five material paths survived the interval between R4 and R5:

| Path | State |
| --- | --- |
| `/home/user/agrisence-a3/runtime` | PRESENT, 9.7 G |
| `/home/user/.cache/agrisence-r3/runtime` | PRESENT, 9.7 G |
| `/home/user/r2-worktree` | PRESENT, clean at entry `30b2625` |
| `/home/user/Agrisence` | PRESENT |
| `/home/user/agrisence-incident-store` | PRESENT |

`RUNTIME_RECOVERY_COUNT = 0`. Nothing was rebuilt; the bounded recovery allowance
was not used.

## Aliasing, measured rather than assumed

R4 bound the runtime with `cp -al` and rewrote the venv prefix. Central correctly
required that the actual aliasing be verified, because hardlinks share mutable
content.

| Property | Measured |
| --- | --- |
| Files compared | 90 442 |
| Sharing an inode | 90 441 |
| Content divergences | 1 |
| Max link count | 2 |
| Files with >2 links | 0 |

The single divergence is `venv/pyvenv.cfg`, which is **expected**: R4 rewrote the
a3 copy's prefix lines, and that write broke the link instead of propagating. The
cache copy still names its own prefix.

```
R  home = /home/user/.cache/agrisence-r3/runtime/python312/bin
a3 home = /home/user/agrisence-a3/runtime/python312/bin
```

Exactly two links on every shared file means the farm is a3 ↔ cache only: no third
lane participates, so no other lane's runtime can be modified through a shared
inode. Every affected file is Central-owned; the ownership of the material is
`user`/`1001`, the same identity that owns the a3 root and all assignments.

## Identity through the fixed path

| Property | Value | Required |
| --- | --- | --- |
| CPython | 3.12.12 | 3.12.12 |
| SQLite | 3.50.4 | 3.50.4 |
| OpenSSL | 3.0.20 | 3.0.20 |
| zlib | 1.3.1 | 1.3.1 |
| GLVND | libGLX.so.0 (1.6.0) | 1.6.0 |

## Live package freeze, before and after execution

| | Entries | sha256 |
| --- | --- | --- |
| PRE | 123 | `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597` |
| POST | 123 | `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597` |
| Required | 123 | `75d305cf…` |

Byte-identical. `pytest-timeout` count is **0** before and after; the package was
not reintroduced. `pip check`: no broken requirements.

## Why the prefix could not simply be a symlink

The accepted launcher rejects a symlinked runtime
(`LAUNCH_RUNTIME_UNSAFE: not a real directory`) and suppresses the environment, so
neither a link nor an env override can redirect it. A real directory is required.
`cp -al` produces one while sharing inodes, which is why the aliasing question
matters at all rather than being a formality.

The `pyvenv.cfg` rewrite is not a gate workaround. Under `-E -s -S` the usual
`site` prefix fix-up never runs, so without matching prefix lines stdlib
resolution fails outright —
`ModuleNotFoundError: No module named 'dataclasses'`. The rewrite makes the venv
internally consistent with the directory it now lives in; it does not weaken any
safety gate, and the cache copy is untouched.
