# Directive 60-R2 — Qualified P1 Cold Runtime Recovery Report (`F05_D60_R2_P1_COLD_RECOVERY_01`)

**Decision ID:** `F05_D60_R2_P1_COLD_RECOVERY_01` (`ENTRY=F05_D60_R2_RECOVERY_ENTRY_01`)  
**Execution Branch:** `arena/803721a2-agrisence`  
**Parent Execution Head at Entry:** `f5cb06b238c66437e085cf0f3aed6d04830bae5b` (`tree 8d029f82b8009105be54598a95b14638c8b383c0`, parent `81fce1886fc73c4629e69cec38c3201e34beb76f`)  
**P1 Official Reference Head:** `ad830a796473485dc0ca9c15db4dd8ba842e5fb4`  
**P1 Executable Entry:** `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` (`tree 00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7`, C01 ancestor `0f04da11ac2de0dd74ea87dc9fcfd8ea07b7361f`)  
**P1 Contract SHA-256 (`RECOVERY_INPUT_LOCK.json` + `RECOVERY_WHEELS.requirements.txt`):** `52ac9491aa1e709b891ce701b1f5580450216942e6fc74d306a0109f6d6cc84a`  
**Current A06 Binding (`tests/f04_a06_binding.py`):** **UNTOUCHED** (`blob a0ddc6071c9699fd7a40af7a65571ca4c92dc2f8`, `sha256: 2dda10a5c18887b4ceef5d5c26d46e09ecee8ed57a02e708805025b1b73b2045`)  
**Replacement A06 Authorization:** **`PENDING_GENERAL_CENTRAL_DECISION`** (connected qualification remains gated until Central issues the rebind decision against this export).

---

## 1. Entry Survival Audit & Host Resource Readiness

- **Historical Workspace Preserved:** `/home/user/Agrisence` untouched at `a3d19838a21d3171170545d561fcf727a41a894f` (`146` historical dirty paths).
- **Prior Prefixes:** `/home/user/p1-*` verified absent; `0` surviving `mosquitto` or `pytest` processes.
- **Host & Cgroup Readiness (Debian GNU/Linux 12 `bookworm` `x86_64`):**
  - CPUs: `2` (`cgroup /user cpu.max`: `max 100000`)
  - RAM: `4,034,452 KiB` total, `3,706,244 KiB` available (`cgroup /user memory.max`: `3,997,061,120` bytes, `pids.max`: `max`)
  - Disk & Inodes at entry: `18,849,392 KiB` (`17.98 GiB`) free on `/dev/root`, `5,660,701` free inodes (`>= 15 GiB` and `>= 100,000` inodes met)
  - Disk at C08 entry: `16,877,096 KiB` (`16.09 GiB`) free (`>= 11 GiB` met)
  - Build & system tools: `Python 3.11.2` (`venv` + `ensurepip` OK), `gcc`, `g++`, `make`, `git`, `tar`, `curl`, `perl`, `readelf`, `ldd`, `libffi.so.8`, `liblzma.so.5`, `libX11.so.6`, `libXext.so.6`.
- **Fresh `0700` Target Prefixes Created:**
  - `RUNTIME=/home/user/p1-runtime-d60r2`
  - `BROKER=/home/user/p1-broker-d60r2`
  - `EVIDENCE=/home/user/p1-evidence-d60r2`

---

## 2. Staged C01–C13 Cold Recovery & Idempotent Resume

Executed strictly from immutable detached worktree `/tmp/d60r2-p1-entry` (`f2b79f4580686f2c9b71614b335bb06bd35d9e1f`) with `PYTHONDONTWRITEBYTECODE=1`:

| Step | Command | Exit | Disposition / Result |
|---|---|---:|---|
| 1 | `recover /home/user/p1-runtime-d60r2 --cold --broker /home/user/p1-broker-d60r2 --evidence /home/user/p1-evidence-d60r2 --entry f2b79f45... --stop-after C03` | `10` | `PARTIAL_STOPPED_AFTER_C03` (`C01..C03`) |
| 2 | `resume ... --cold --stop-after C07` | `10` | `PARTIAL_STOPPED_AFTER_C07` (`C01..C07`) |
| 3 | `resume ... --cold --stop-after C08` | `10` | `PARTIAL_STOPPED_AFTER_C08` (`C01..C08`) |
| 4 | `resume ... --cold --stop-after C10` | `10` | `PARTIAL_STOPPED_AFTER_C10` (`C01..C10`) |
| 5 | `resume ... --cold --stop-after C13` | `0` | `COLD_RUNTIME_QUALIFIED` (`C01..C13`) |
| 6 | `resume ... --cold` (no `--stop-after`) | `0` | `COLD_RUNTIME_QUALIFIED` (`C01..C13`, same-target idempotent resume verified) |

---

## 3. Proposed Replacement Binding Identity & Live Binary SHA-256s

| Component | Path / Version | Exact SHA-256 / Identity |
|---|---|---|
| **Runtime Prefix** | `/home/user/p1-runtime-d60r2` | `0700` private prefix |
| **Broker Prefix** | `/home/user/p1-broker-d60r2` | `0700` private prefix |
| **Evidence Prefix** | `/home/user/p1-evidence-d60r2` | `0700` private prefix |
| **New C13 Fingerprint** | `C13-01797425447381947827-6601347be246e4a4` | `776c08005688841cf93d44dd8f023c27db8e0e01abf171eac6e1743ff35564ec` |
| **Python 3.12.12** | `/home/user/p1-runtime-d60r2/python312/bin/python3.12` | `d0035a3b6dc22e1637c2f50d8d8c67f4ba7041b34afc4b08a1f205396a815983` |
| **Venv Interpreter** | `/home/user/p1-runtime-d60r2/venv/bin/python` | `pip check`: `No broken requirements found.` (`paho` absent from scientific venv) |
| **SQLite 3.50.4** | `deps/lib/libsqlite3.so.0` | `6d6b691c138bd431f748fcfc76fc40a22ccd57c463aa24978d0dcb9833f56d86` |
| **OpenSSL 3.0.20 (SSL)** | `deps/lib64/libssl.so.3` | `d5ec6e5e8e8bf4f5c21145ed673af42e9c3873c288f2edbe50abd15ce99eef0e` |
| **OpenSSL 3.0.20 (Crypto)** | `deps/lib64/libcrypto.so.3` | `8943dd1d5402547a1941e3ae238fd12c2a0662297038d515ffbf21669151f3d6` |
| **zlib 1.3.1** | `deps/lib/libz.so.1.3.1` | `bc19eb69a6c27e3c1f8cdbbaf5d006e407f5953f5520c81c09bff548a0781eb4` |
| **libGL 1.7.0** | `deps/lib/libGL.so.1.7.0` | `519cd0831b6c7d66bd03111c6c5d9d4d766d1bbbab967f59e2222f856acb35ef` |
| **libGLX 0.0.0** | `deps/lib/libGLX.so.0.0.0` | `67542efdc5a2f5aa7cd05c48b72541eedabde7b4c10f2e22c6d21c21d39af0fb` |
| **libGLdispatch 0.0.0** | `deps/lib/libGLdispatch.so.0.0.0` | `78cf49633d1bc9793e19751a3cba1361dde77643c289afcd11419b804eaa3578` |
| **libOpenGL 0.0.0** | `deps/lib/libOpenGL.so.0.0.0` | `7c5316a4fe4fd7913c8a0fd6aec3df2f75bc98dc0be42fe1bf9ed4b50b3746f6` |
| **Mosquitto 2.0.23** | `/home/user/p1-broker-d60r2/mosquitto-2.0.23/src/mosquitto` | `2aa24a76f5d7089c4969ef8a895b9830cb472fbe3c510f6569c2a8a53ba40032` |
| **libmosquitto.so.1** | `/home/user/p1-broker-d60r2/mosquitto-2.0.23/lib/libmosquitto.so.1` | `9acce70f23d811028250a0f8081dc1911131e1f2ea6f8bc4d267b980d2d70486` |
| **F04 Forwarding Plugin** | `/home/user/p1-broker-d60r2/f04_identity_forward.so` | `a045d491372adf163c917c6b6fb93ae2239c8e374f64fe9e886bee3ed924a1b6` |
| **Paho MQTT 2.1.0** | `/home/user/p1-broker-d60r2/client/lib/python3.12/site-packages/paho/mqtt/client.py` | `5a3f0f73b344541828586a90f79a6beecb8e4396d8b81064bc2920c1a853618a` |

---

## 4. Exported Cold Evidence (`d60r2-p1-r7f-export/`)

Exported via `export_cold_evidence.py`:
- **`run_id`:** `r7-export-20261216T125158Z-bd7553b0`
- **`campaign_disposition`:** `FULL_COLD_RUNTIME_QUALIFIED` (`full_qualification_claimed=true`, `evidence_origin=ACTUAL_RUNTIME_EVIDENCE`)
- **`exported_file_count`:** `1052` (verified independently: `1052/1052` file existence, byte length, and SHA-256 match `export-manifest.json`)
- **`export-manifest.json`:** `373,628` bytes, SHA-256 `f0a92b79755715618919e8cb0f191fd0ab7b5d72756d561e2ec15fc8567003b5`
- **`export-verification.json`:** `171` bytes, SHA-256 `0da23d8de11b02f41da0ea578e898650b21d181527f89f42c07cea48ec32a253`
- **`campaign-summary.json`:** `220,345` bytes, SHA-256 `58238ae6d2da47f60508d45e48f5e36e6126966ec278f704275c302993e5c551`
- **`target.json`:** `226` bytes, SHA-256 `c09eabad9b774f94cdef06400f12a4355017549d3e41778e620971161419de5b`
- **`stages/C09.json`:** `PASS`, SHA-256 `ef700d7c217c9418b93ec52bc2169a9fc58271957d28c192bb4781422f548f5c`
- **`stages/C10.json`:** `PASS`, SHA-256 `abdc7cb571fda981178d6103bdd6b236dfd321242d2e565d06a438a216e93e20`
- **`stages/C11.json`:** `PASS` (MQTTv5 + TLSv1.3 forwarding + A3 server startup `200`, `0` surviving PIDs/listeners)
- **`stages/C12.json`:** `PASS` (`10/10` real-model & endpoint cases exit `0`)
- **`stages/C13.json`:** `PASS`, SHA-256 `a1cce04ddc6c2efe513fe1f4a47fa5950db19b1cca02edb2c37dd07f2d76a142`

---

## 5. Old A06 Authority Refusal Verification

Verified directly against untouched `tests/f04_a06_binding.py` (`a0ddc6071c9699fd7a40af7a65571ca4c92dc2f8`):

- `require_target('/home/user/p1-runtime-d60r2', '/home/user/p1-broker-d60r2')` -> `AssertionError: unapproved runtime target`
- `require_binding(target_json)` -> `AssertionError: unapproved replacement binding`
- `verified_export(d60r2_export_dir)` -> `AssertionError: export manifest identity mismatch`
- `verify_live(wt)` -> `AssertionError: mandatory runtime absent`
- `require_fingerprint('776c08005688841cf93d44dd8f023c27db8e0e01abf171eac6e1743ff35564ec')` -> `AssertionError: C13 fingerprint identity mismatch`

No connected F05 qualification or A06 rebind has been executed or self-authorized. Awaiting General Central rebind decision (`REPLACEMENT_A06_AUTHORIZATION=PENDING_GENERAL_CENTRAL_DECISION`).
