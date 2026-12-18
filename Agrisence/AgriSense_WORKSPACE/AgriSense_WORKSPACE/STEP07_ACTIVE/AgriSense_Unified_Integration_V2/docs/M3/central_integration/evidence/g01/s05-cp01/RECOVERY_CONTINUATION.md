# S05-CP01 — same-target runtime continuation

Authorization unchanged: `GC_S02_SINGLE_CONSUMING_RUNTIME_RECOVERY_01`.
Targets already started: 1. Additional targets authorized: 0. No replacement
target was created and no completed stage was rebuilt.

## Survival inspection before any invocation

The authorized controller process was **still running** against the original
roots when this checkpoint began, so no competing controller was started and no
valid work was interrupted.

| item | observed |
|---|---|
| roots | `/home/user/p1s04-runtime`, `/home/user/p1s04-broker`, `/home/user/p1s04-evidence` (all survived, 0700, outside Git) |
| controller | `recover_runtime.py resume … --cold --entry f2b79f45…` alive |
| retained receipts | `C01`–`C07` PASS, `C08.attempt` RUNNING |
| free bytes at C08 | 16,014,290,944 (C08 floor 11 GiB) |

## Stage progression

| stage | S04 | S05 |
|---|---|---|
| C01 | PASS | PASS |
| C02 | PASS | PASS |
| C03 | PASS (after 429 resume) | PASS |
| C04 | PASS | PASS |
| C05 | RUNNING | **PASS** |
| C06 | not reached | **PASS** — CPython 3.12.12 configured and built |
| C07 | not reached | **PASS** — GL (glvnd, xorgproto, headers) |
| C08 | not reached | RUNNING — 122 locked wheels |

A `RUNNING` attempt receipt is never reported as a passed stage, and a partial
stop is not C13 qualification. `RECOVERY_QUALIFIED=FALSE`,
`C13_FINGERPRINT` not established, `C13_EXPORT_VERIFIED=FALSE`.
