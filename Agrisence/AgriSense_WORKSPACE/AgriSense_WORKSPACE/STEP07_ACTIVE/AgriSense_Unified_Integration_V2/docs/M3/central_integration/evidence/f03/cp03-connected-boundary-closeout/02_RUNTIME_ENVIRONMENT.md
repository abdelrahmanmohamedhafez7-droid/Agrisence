# Runtime environment for this verification round

## What happened

The qualified runtime (`CPython 3.12.12`, `SQLite 3.50.4`) did not survive into this sandbox.
`/home/user/agrisence-a3/runtime` is absent, and the session memory records that the prior
round's runtime lived there.

One bounded recovery was attempted, per the standing instruction. It failed, and the failure
is environmental rather than a matter of effort:

* `uv python install 3.12.12` → the python-build-standalone release download is refused at
  connect (`invalid peer certificate: UnknownIssuer`, then `tls handshake eof` with native
  TLS).
* Direct `curl` of the release asset → `SSL_ERROR_SYSCALL` to
  `release-assets.githubusercontent.com`.
* `python.org/ftp` → unreachable (`status=000`).
* pypi is reachable; there is no CPython distribution on it (`cpython`, `python-standalone`
  are 404).

So the pinned runtime could not be restored, and this round ran on the sandbox interpreter.

## What ran, and what that means

| Property | Qualified runtime | This round |
|---|---|---|
| CPython | 3.12.12 | **3.11.2** |
| SQLite | 3.50.4 | **3.40.1** |
| OpenSSL | 3.0.20 | 3.0.20 (match) |
| zlib | 1.3.1 | 1.2.13 |
| pytest | 9.2.0 | 9.2.0 (match) |

`test_A06_runtime_identity_is_the_qualified_one` **skips** in this environment, and that skip
is correct behaviour rather than a suppressed failure: the control asserts that the runtime
executing the controls is the qualified one, and in this sandbox it is not. It did not pass
by being weakened.

## How to read the counts

The measured results below are real executions on CPython 3.11.2 / SQLite 3.40.1:

* F03 160 passed, 1 skipped (the A06 runtime-identity skip above)
* F02-C 192 passed
* domain services 161 passed

The counts stand on their own: they are executions of the same source, and the four
F03 test files collect 40 / 17 / 68 / 36 nodes exactly as at ENTRY plus the new controls.

They are **not** a re-certification on the qualified runtime. The prior accepted runs on
3.12.12 / 3.50.4 remain the qualified-runtime evidence and are not superseded by this round.
Any claim in this packet that depends on SQLite version-specific behaviour (notably WAL
durability and the read-only open) is supported by the earlier qualified runs, not by these.

This is recorded so nobody later cites a 3.11.2 run as if it were the qualified runtime.
