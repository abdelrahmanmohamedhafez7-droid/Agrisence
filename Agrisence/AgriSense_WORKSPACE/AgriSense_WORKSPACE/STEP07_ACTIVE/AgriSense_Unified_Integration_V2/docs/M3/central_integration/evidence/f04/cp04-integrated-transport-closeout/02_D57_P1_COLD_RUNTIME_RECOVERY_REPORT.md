# Directive 57 — Qualified P1 Cold Runtime Recovery Report (`F04_D57_P1_COLD_RUNTIME_RECOVERY_01`)

`RECOVERY_DECISION_ID=F04_D57_P1_COLD_RUNTIME_RECOVERY_01`  
`P1_ACCEPTED_HEAD=ad830a796473485dc0ca9c15db4dd8ba842e5fb4` (`tree 3fa9e9d8cda1ca6e8653d6fff027cf82a23987e6`)  
`P1_EXECUTABLE_ENTRY=f2b79f4580686f2c9b71614b335bb06bd35d9e1f` (`tree 00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7`)  
`P1_BASE_ANCESTOR=0f04da11ac2de0dd74ea87dc9fcfd8ea07b7361f` (verified ancestor)  
`INPUT_CONTRACT_SHA256=52ac9491aa1e709b891ce701b1f5580450216942e6fc74d306a0109f6d6cc84a` (`RECOVERY_INPUT_LOCK.json` + `RECOVERY_WHEELS.requirements.txt`)  
`A06_BINDING_MODIFIED=NO` (`tests/f04_a06_binding.py` untouched; `A06_OLD_BINDING_REFUSAL=VERIFIED`)

---

## 1. Entry Condition Verification

- Prior D53 runtime and broker prefixes (`/home/user/p1-runtime-d53`, `/home/user/p1-broker-d53`) were verified **ABSENT** (`RUNTIME_SURVIVAL=ABSENT`, `BROKER_SURVIVAL=ABSENT`, `P1_RECOVERY_REQUIRED=TRUE`).
- Host C02 prerequisites verified on Debian 12 `x86_64` (`glibc >= 2.36`, `2` CPUs, `3,707,640` KiB available RAM, `17.589 GiB` free disk on `/dev/root`, `5,663,156` free inodes, `libffi8 3.4.4-`, `liblzma5 5.4.1-`, `libX11.so.6`, `libXext.so.6`, `python3.11` venv/ensurepip, `gcc`/`cc`/`make`/`git`/`tar`/`curl`/`perl`/`readelf`/`ldd`).
- Detached immutable execution worktree mounted at `/tmp/d57-p1-entry` at `f2b79f4580686f2c9b71614b335bb06bd35d9e1f`.
- Three fresh, unused `0700` targets created outside the repository:
  - `RUNTIME_PREFIX=/home/user/p1-runtime-d57`
  - `BROKER_PREFIX=/home/user/p1-broker-d57`
  - `EVIDENCE_PREFIX=/home/user/p1-evidence-d57`

---

## 2. Staged C01–C13 Cold Recovery & Idempotent Resume

| Step | Command | Exit | Disposition / Stages |
|---|---|---:|---|
| 1 | `recover_runtime.py recover /home/user/p1-runtime-d57 --cold --broker /home/user/p1-broker-d57 --evidence /home/user/p1-evidence-d57 --entry f2b79f45... --stop-after C03` | `10` | `PARTIAL_STOPPED_AFTER_C03` (`C01..C03`, all 11 locked archives SHA-256 & byte-verified) |
| 2 | `recover_runtime.py resume ... --stop-after C07` | `10` | `PARTIAL_STOPPED_AFTER_C07` (`C01..C07`, private build-tools, native deps, CPython 3.12.12 + `_ctypes`, GLVND) |
| 3 | `recover_runtime.py resume ... --stop-after C08` | `10` | `PARTIAL_STOPPED_AFTER_C08` (`C01..C08`, 122 locked wheels sequentially verified & installed, `123` freeze entries) |
| 4 | `recover_runtime.py resume ... --stop-after C10` | `10` | `PARTIAL_STOPPED_AFTER_C10` (`C01..C10`, C09 new-runtime qualification + C10 Mosquitto 2.0.23 + `f04_identity_forward.so` + Paho 2.1.0) |
| 5 | `recover_runtime.py resume ... --stop-after C13` | `0` | `COLD_RUNTIME_QUALIFIED` (`C01..C13`, C11 5 forwarding/TLS + MQTT + A3 startup `PASS`, C12 10/10 real-model/control cases exit `0`, C13 preservation `PASS`) |
| 6 | `recover_runtime.py resume ...` (full idempotent resume, no `--stop-after`) | `0` | `COLD_RUNTIME_QUALIFIED` (`C01..C13`, C13 fingerprint preserved verbatim) |

---

## 3. Verified Live Component Identities

| Component | Verified Value / Hash |
|---|---|
| CPython | `3.12.12` (`/home/user/p1-runtime-d57/python312/bin/python3.12`, SHA-256 `b97e7d787f7a2cfa307918be813b167847712a8d1d2331221791bb3193010335`) |
| SQLite | `3.50.4` (`deps/lib/libsqlite3.so.0`, SHA-256 `6d6b691c138bd431f748fcfc76fc40a22ccd57c463aa24978d0dcb9833f56d86`) |
| OpenSSL | `3.0.20` (`deps/lib64/libssl.so.3` `d5ec6e5e8e8bf4f5c21145ed673af42e9c3873c288f2edbe50abd15ce99eef0e`, `libcrypto.so.3` `2d65ded632a660e7827d1df16ddd5ff40265eff7e6bf33daec76456db9535119`) |
| zlib | `1.3.1` (`deps/lib/libz.so.1.3.1`, SHA-256 `bc19eb69a6c27e3c1f8cdbbaf5d006e407f5953f5520c81c09bff548a0781eb4`) |
| Mosquitto broker | `2.0.23` (`mosquitto-2.0.23/src/mosquitto`, SHA-256 `445c7a55c0024fc2db76cb81d38e83f6f879c1c103dfafb883d64395730d3c04`) |
| Mosquitto lib | `mosquitto-2.0.23/lib/libmosquitto.so.1`, SHA-256 `cf1bcae7cefab812dc8a4ab5437a44066e83f4900668922dc3f30398866ccaa1` |
| F04 forwarding plugin | `f04_identity_forward.so`, SHA-256 `71ea58d1d654970cf73733853a4306b63ecf9ef4c319d7f0a4a3163e4d052132` |
| Paho MQTT | `2.1.0` in isolated `/home/user/p1-broker-d57/client` venv; absent from scientific `/home/user/p1-runtime-d57/venv` |
| C13 Fingerprint | `f6b3cdf783e4d764e65c68bdb23c9d4f4c755d88cfd5f47492a5a1706c152ee6` |

---

## 4. Exported Cold Evidence (`export_cold_evidence.py`)

Exported cleanly via `scripts/parallel/p1-runtime/export_cold_evidence.py` and published under `d57-p1-r7f-export/`:

- **`run_id`:** `r7-export-20261215T195908Z-d7f8d094`
- **`campaign_disposition`:** `FULL_COLD_RUNTIME_QUALIFIED` (`full_qualification_claimed=true`, `evidence_origin=ACTUAL_RUNTIME_EVIDENCE`)
- **`exported_file_count`:** `1052` (verified `exact_byte_identity_verified=true`, `manifest_coverage_exact=true`)
- **`export-manifest.json`:** `373,628` bytes, SHA-256 `f26a8eda90e8073cf5b523a419a400b37c60815c9924fbe8575f4c4280d39f98`
- **`export-verification.json`:** `171` bytes, SHA-256 `c0f9557e58be7f77d779f5101fa60e2dea24fff57fb3586c6f8abe742f8b6758`
- **`campaign-summary.json`:** `219,932` bytes, SHA-256 `b6519905582edf7b504ab414e236d09f857a4dc013d25030a2d1d201f7854b36`
- **`target.json`:** `222` bytes, SHA-256 `02ec91f69488f3cdce39dea5efc27ee92e0f69fd455643fbebb245421c7cd3be`
- **`stages/C09.json`:** SHA-256 `a06e58887feee215ba384edf43c477e095686c20ed87d395d696156920e7564d`
- **`stages/C10.json`:** SHA-256 `b7b5f43ab8428d7b329dc5b34188b41729cb7102813ec3c2e7f6c6f0d1cfd25b`
- **`stages/C13.json`:** SHA-256 `e531bf3d7d6592c9250b525f5f27c011cb47af9ac0f57e15a35dd52e7a1aeb2f`
- Zero secrets, private keys, raw databases, or public broker endpoints present (enforced by `export_cold_evidence.py` safety screener).

---

## 5. A06 Old-Binding Authority Boundary Verification

`tests/f04_a06_binding.py` was **NOT modified** and no replacement binding was self-authorized. Read-only verification against the recovered D57 runtime and export confirmed exact fail-closed refusal:

- `require_target(Path('/home/user/p1-runtime-d57'), Path('/home/user/p1-broker-d57'))` -> refused (`AssertionError: unapproved runtime target`)
- `require_binding(d57_target_json)` -> refused (`AssertionError: unapproved replacement binding`)
- `verified_export(d57_export_dir)` -> refused (`AssertionError`)
- `verify_live(repo_root)` -> refused (`AssertionError: mandatory runtime absent`)
- `require_fingerprint(d57_c13_fingerprint)` -> refused (`AssertionError: C13 fingerprint identity mismatch`)

Connected integrated CP04 execution requiring `tests/f04_a06_binding.py` remains classified **`BLOCKED_BY_RUNTIME_AUTHORIZATION`** until Central explicitly authorizes replacement binding for this recovered D57 runtime tuple.
