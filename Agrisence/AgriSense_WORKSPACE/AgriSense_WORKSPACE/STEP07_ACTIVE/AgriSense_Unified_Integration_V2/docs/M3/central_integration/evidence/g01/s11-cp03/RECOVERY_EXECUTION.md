# S11-CP03 — the authorized replacement recovery, actually started

Central was right that S10's excuse was wrong: the locked inputs are fetched from
`codeload.github.com`, `github.com` and `files.pythonhosted.org`, the host CPython
3.11.2 is the documented measured build host, and no preinstalled CPython 3.12.12 is
required. The prerequisites were measured, they pass, and the recovery was started.

## Execution identity

* controller: `scripts/parallel/p1-runtime/recover_runtime.py`
* execution checkout: detached worktree of the P1 official head
  `ad830a796473485dc0ca9c15db4dd8ba842e5fb4`, executable subject
  **`f2b79f4580686f2c9b71614b335bb06bd35d9e1f`**, tree
  **`00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7`** (verified in the worktree)
* exact syntax: `recover_runtime.py recover <prefix> --cold --entry <executable>`
  (never `--prefix`, never the documentation head), `resume` for the same target
* roots: `/home/user/p1s10-runtime`, `/home/user/p1s10-broker`,
  `/home/user/p1s10-evidence`, cache `/home/user/p1s10-cache` — all new, private 0700

## Measured prerequisites

architecture/OS `Linux x86_64`, kernel `6.1.158+`; CPU affinity slots `2`; available
RAM `3.67 GiB` (floor `2,500,000` KiB); free disk `18 GiB` initial (C02 floor `15 GiB`,
C08 floor `11 GiB`); free inodes `5,653,304` (floor `100,000`); toolchain `gcc`, `make`,
`tar`, `git`, `curl`, `perl`, `readelf`, `dpkg-query` all present; host venv/ensurepip
present; outbound HTTPS to `codeload.github.com` (`200`) and `github.com` (`200`).

## Attempt receipts (owner-private, `/home/user/p1s10-evidence`)

| stage | result |
|---|---|
| C01 | **PASS** |
| C02 | **PASS** — the accepted host/resource floors |
| C03 | attempt 1 **BLOCKED**: `src/sqlite-header.tar.gz` unreachable in that attempt |
| C03 | attempt 2 **PASS** after seeding `--input-cache` with the exact locked bytes (node tarball, `122,998,606` bytes, SHA-256 `6791cbe6…` = lock) |
| C04 | **PASS** — build tools provisioned |
| C05 | **RUNNING** at the time of this return (native dependency build) |

The first C03 failure was an acquisition failure, not a prerequisite failure, and it
was resolved with the exact locked bytes rather than with a substitute. The same
target is resumed; no second replacement was allocated and the authorization is
consumed exactly once (`REPLACEMENT_TARGETS_STARTED=1`).

`C13` has not been reached, so **no replacement fingerprint exists and no native
qualification is claimed** in this checkpoint.
