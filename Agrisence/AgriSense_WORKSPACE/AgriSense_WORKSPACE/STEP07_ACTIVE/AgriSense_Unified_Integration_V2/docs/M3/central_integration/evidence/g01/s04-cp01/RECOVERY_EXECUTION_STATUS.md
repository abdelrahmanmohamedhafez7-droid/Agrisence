# S04-CP01 — actual qualified-runtime recovery execution

Authorization reused (not a new one): `GC_S02_SINGLE_CONSUMING_RUNTIME_RECOVERY_01`.
Targets previously started: 0. This checkpoint started **one** cold target and
did not create a replacement.

| item | value |
|---|---|
| controller | `scripts/parallel/p1-runtime/recover_runtime.py` from the immutable detached P1 checkout `f2b79f45…` (tree `00fbfa90…`) |
| entry subject | `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` |
| input contract | `52ac9491aa1e709b891ce701b1f5580450216942e6fc74d306a0109f6d6cc84a` |
| runtime root | `/home/user/p1s04-runtime` (empty, 0700, outside Git) |
| broker root | `/home/user/p1s04-broker` (empty, 0700, outside Git) |
| evidence root | `/home/user/p1s04-evidence` (empty, 0700, outside Git) |
| resource gate | 19,298,357,248 B available vs 15 GiB cold floor → PASS |

## Stage receipts (verbatim status)

| receipt | status | first failure |
|---|---|---|
| C01_attempt | PASS | — |
| C01 | PASS | — |
| C02_attempt | PASS | — |
| C02 | PASS | — |
| C03_attempt | PASS | — |
| C03 | PASS | — |
| C04_attempt | PASS | — |
| C04 | PASS | — |
| C05_attempt | RUNNING | — |

## First failure and its bounded resolution

`C03` acquired 7 of 11 locked archives and then stopped with a real receipt:

```
src/sqlite-header.tar.gz  BLOCKED  acquisition_exit=22
curl: (22) The requested URL returned error: 429
```

That is a codeload rate limit, not a missing or substituted input. It was
resolved within existing authority by resuming **the same target** (allowed:
`SAME_TARGET_RESUME_AUTHORIZED=TRUE`) after the throttle window; no digest was
changed, no source was substituted and no cache was fabricated. The resume
re-verified the seven already-acquired archives and completed C03:

| archive | bytes |
|---|---|
| chromium-net.tar.gz | 323,070,038 |
| cpython-3.12.12.tar.gz | 27,742,753 |
| openssl.tar.gz | 15,432,105 |
| sqlite.tar.gz | 4,450,968 |
| zlib.tar.gz | 1,572,744 |
| xz.tar.gz | 1,231,671 |
| sqlite-header.tar.gz | 122,998,606 |
| xorgproto.tar.gz | 981,361 |
| glvnd.tar.gz | 832,902 |
| ffi.tar.gz | 574,196 |
| bzip.tar.gz | 365,300 |

All eleven are on `codeload.github.com`; the earlier S02 assumption that the
C12 artifacts were LFS/unreachable did not apply here and is not reused.

## Status at publication of this checkpoint

The campaign is **running**, not finished. C01, C02, C03 and C04 have passed
with real receipts and are preserved in `receipts/`. Native build stages
(C05 onward) were still executing when this checkpoint was published, which is
why the checkpoint is published rather than held. `RECOVERY_QUALIFIED=FALSE`,
`C13_FINGERPRINT` is not established, and `C13_EXPORT_VERIFIED=FALSE`.

No second cold target was created. A partial stage stop is not qualification.
