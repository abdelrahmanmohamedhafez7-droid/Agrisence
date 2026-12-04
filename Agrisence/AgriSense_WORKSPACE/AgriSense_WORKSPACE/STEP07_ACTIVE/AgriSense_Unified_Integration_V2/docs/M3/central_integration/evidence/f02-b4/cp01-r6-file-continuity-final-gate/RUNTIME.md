# Runtime survival and qualification

## Survival

| Path | State |
| --- | --- |
| `/home/user/agrisence-a3/runtime` | PRESENT |
| `/home/user/.cache/agrisence-r3/runtime` | PRESENT |
| `/home/user/r2-worktree` | PRESENT, clean at entry `66c0c6f` |
| `/home/user/Agrisence` | PRESENT |
| `/home/user/agrisence-incident-store` | PRESENT |

`RUNTIME_RECOVERY_COUNT = 0`. Nothing was rebuilt; the bounded recovery allowance
was not used.

## Native qualification

| Property | Value | Required |
| --- | --- | --- |
| CPython | 3.12.12 | 3.12.12 |
| SQLite | 3.50.4 | 3.50.4 |
| OpenSSL | 3.0.20 | 3.0.20 |
| zlib | 1.3.1 | 1.3.1 |
| GLVND | libGLX.so.0 (1.6.0) | 1.6.0 |

`pip check`: no broken requirements.

## Live package freeze, before and after execution

| | Entries | sha256 |
| --- | --- | --- |
| PRE | 123 | `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597` |
| POST | 123 | `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597` |
| Required | 123 | `75d305cf…` |

Byte-identical. `pytest-timeout` count is **0** before and after; the package was
not reintroduced at any point in this checkpoint.

## Aliasing boundary

Unchanged from R5 and re-verified: the a3 runtime is a `cp -al` farm sharing inodes
with the cache runtime, maximum link count 2, so no third lane can be reached
through a shared inode. The single content divergence remains `venv/pyvenv.cfg`,
which is intended — the a3 copy names the a3 prefix so that stdlib resolution works
under `-E -s -S`.

No runtime material was modified in this checkpoint; only the four launcher overlay
files and the evidence tree changed.

## Verification discipline for the handshake

The identity handshake adds a bounded wait between a parent and its child. Its
cost and cleanliness were measured rather than assumed:

| Property | Measured |
| --- | --- |
| Waited at handshake | 0.041 s (b4), 0.051 s (script) |
| Timeout bound | 30 s |
| Descriptors leaked | `fd_leaked: false` on every execution |
| Orphaned children | none — the child is reaped on success, failure and timeout |

The wait is a sleep/poll loop, not a busy spin, and the rendezvous files are removed
on every path.
