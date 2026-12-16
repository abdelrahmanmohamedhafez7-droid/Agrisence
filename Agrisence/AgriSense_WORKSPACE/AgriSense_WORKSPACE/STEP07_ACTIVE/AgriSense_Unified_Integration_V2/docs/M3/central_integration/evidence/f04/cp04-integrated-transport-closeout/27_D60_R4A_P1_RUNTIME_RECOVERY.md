# Directive 60-R4A — Qualified P1 Cold Runtime Recovery Report (`CP01-A`)

- **Decision ID:** `F05_D60_R4A_CONTINUOUS_RECOVERY_01`
- **Conditional Rebind Authorization ID:** `F05_D60_R4A_CONDITIONAL_EXACT_REBIND_01`
- **Execution Branch:** `arena/803721a2-agrisence`
- **Entry Head:** `dfdc8d0d6ecb38d3f1078713469bea9bc5ae5c7f` (`tree 09a5235bdbbf3611668802e62c0f7ea8daed8de8`, `parent 5a6fbd9418a4bd8761c747d12c9c6abe0cde2586`)
- **Historical Workspace Preserved:** `/home/user/Agrisence` (`a3d19838a21d3171170545d561fcf727a41a894f`, `146` dirty paths untouched)
- **P1 Official Head:** `ad830a796473485dc0ca9c15db4dd8ba842e5fb4`
- **P1 Executable Entry:** `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` (`tree 00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7`, `C01` ancestor `0f04da11ac2de0dd74ea87dc9fcfd8ea07b7361f`)
- **P1 Contract SHA-256:** `52ac9491aa1e709b891ce701b1f5580450216942e6fc74d306a0109f6d6cc84a`

## 1. Persistence Capability & Host Resource Readiness

- `PERSISTENT_EXECUTION_AVAILABLE=FALSE` (`/dev/vda` ext4 root; Arena turn snapshots persist `/home/user/Agrisence` only, not `/home/user/p1-*` or `/tmp/*`). Continuous-turn execution authorized by §2/§4 used.
- `RUNTIME_SURVIVAL=ABSENT_AT_ENTRY` -> recovered fresh into `/home/user/p1-runtime-d60r4a` (`0700`)
- `BROKER_SURVIVAL=ABSENT_AT_ENTRY` -> recovered fresh into `/home/user/p1-broker-d60r4a` (`0700`)
- `EVIDENCE_SURVIVAL=ABSENT_AT_ENTRY` -> recovered fresh into `/home/user/p1-evidence-d60r4a` (`0700`)
- `GIT_OBJECT_SURVIVAL`: `fee52a1a05e843d0cc0a2ca8c5ab42dcc5941d13` and `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` fetched cleanly from `origin` into `/tmp/d60r4a-exec-wt` and `/tmp/d60r4a-p1-entry`.
- Host readiness (Debian GNU/Linux 12 `bookworm` `x86_64`): `2` CPUs, `MemTotal=4,034,452 kB`, `MemAvailable=3,725,452 kB`, `19G` disk free (`5,676,000` free inodes).

## 2. Staged C01–C13 Recovery & Idempotent Resume

| Step | Command | Exit | Disposition |
|---|---|---:|---|
| 1 | `recover /home/user/p1-runtime-d60r4a --cold ... --stop-after C03` | `10` | `PARTIAL_STOPPED_AFTER_C03` |
| 2 | `resume ... --cold --stop-after C07` | `10` | `PARTIAL_STOPPED_AFTER_C07` |
| 3 | `resume ... --cold --stop-after C08` | `10` | `PARTIAL_STOPPED_AFTER_C08` |
| 4 | `resume ... --cold --stop-after C10` | `10` | `PARTIAL_STOPPED_AFTER_C10` |
| 5 | `resume ... --cold --stop-after C13` | `0` | `COLD_RUNTIME_QUALIFIED` (`C01..C13`) |
| 6 | `resume ... --cold` | `0` | `COLD_RUNTIME_QUALIFIED` (same-target idempotent resume verified) |

## 3. Exact Recovered Replacement Tuple & Independent Verification

- **Export Directory:** `d60r4a-p1-r7f-export/` (`run_id=r7-export-20261216T165426Z-d60r4a`, `FULL_COLD_RUNTIME_QUALIFIED`, `ACTUAL_RUNTIME_EVIDENCE`, `full_qualification_claimed=true`)
- **Fresh-Process Verification:** `1052/1052` manifest payloads, byte lengths, and SHA-256 digests verified (`0` extra files outside manifest)
- **`export-manifest.json`:** `373,626` bytes, SHA-256 `574a07f8a7b76301b411aff4bc8b0c867a8d43b8a665faa9ac5001594f7d0f3c`
- **`export-verification.json`:** `171` bytes, SHA-256 `34364789de0d03ae04e5bd1fe30fb9b1bf5eb26e0673da96914848686df8b06c` (`PASS`)
- **`campaign-summary.json`:** `220,566` bytes, SHA-256 `446ba2f8aa562ac31244145ced8d735f181e2ca0cbaa006228677a4de6a5829f`
- **`target.json`:** `228` bytes, SHA-256 `2d92ad0b07cd82f04bf17179ce4fe0e0eccd4cf225ff2bc622cf34d0b7f4a183`
- **`stages/C09.json`:** `PASS`, SHA-256 `7568340ee976db8b26b435e1ea9d8aebce9b81a1f244ba8cf8a33aaf70839b71`
- **`stages/C10.json`:** `PASS`, SHA-256 `fe61f39064b70914d8db5db9e6cdf3bd8547e3212802e2b6678cc352d5e2d489`
- **`stages/C13.json`:** `PASS`, SHA-256 `90dc203662ba847ab072a6cbddf20a08eea6ccace803255e367754c852bbfa09`
- **Recomputed `C13` Fingerprint (Exact Match):** `1d3207178a95280b40c31096c029d9d68eb3dd9364a0b302509d5b66e659d2a0`
- **Verified Versions:** `Python 3.12.12`, `SQLite 3.50.4`, `OpenSSL 3.0.20`, `zlib 1.3.1`, `Mosquitto 2.0.23`, `Paho MQTT 2.1.0`
- **Record Tuple:** `28_D60_R4A_EXACT_REPLACEMENT_TUPLE.json`
