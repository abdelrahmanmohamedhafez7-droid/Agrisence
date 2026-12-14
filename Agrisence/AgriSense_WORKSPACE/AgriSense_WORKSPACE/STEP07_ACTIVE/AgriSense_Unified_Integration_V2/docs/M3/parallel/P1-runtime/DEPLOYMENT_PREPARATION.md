# AgriSense P1 Deployment Preparation and Operations Guide (`P1-05-CP08`)

**Status:** `P1_05_COMPLETE_PENDING_INDEPENDENT_FINAL_ACCEPTANCE` candidate deliverable  
**Authorized Execution Branch:** `arena/f4ef7b58-agrisence`  
**Official P1 Reference at Entry:** `refs/heads/parallel/p1-runtime-recovery` (`2df3a056fa09b2c91a0ad437ab1b492c401cecc9`, tree `bd05202e525c580214cfe69fa6e879ed2ae876c5`)  
**Qualified Cold Execution Subject:** `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` (tree `00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7`, campaign `r7-20261214T044845Z`)  
**P1-04 Adjudication Incorporated:** `P1_REFERENCE_ADJUDICATION_01` (`REFERENCE_ADJUDICATION=ACCEPTED`, `P1_04_FINAL_DISPOSITION=ACCEPTED`, prospective current-state approval only; historical promotion actor/authorization/owner approval remains `UNESTABLISHED`, `HISTORICAL_AUTHORIZATION_RETROACTIVELY_ASSERTED=false`).

> **Non-Production & Non-Live-Deployment Boundary:** This document is a bounded deployment-preparation and operational handoff guide grounded in committed source code and exported `r7-20261214T044845Z` evidence. It does **not** authorize production deployment (`PRODUCTION_DEPLOYMENT_AUTHORIZED=FALSE`), live physical actuation (`DisabledESP32Adapter`, `actuation_enabled=false`), repeat cold recovery (`REPEAT_COLD_RECOVERY_AUTHORIZED=FALSE`), or independent final acceptance. External `/home/user/p1-r7-*` runtime, broker, evidence, and execution directories from the `R7` run did **not** survive sandbox rehydration; only repository-committed receipts under `docs/M3/parallel/P1-runtime/evidence/R7-CAMPAIGN/r7-20261214T044845Z/` are present in this workspace.

---

## A. Host, OS, Kernel, ABI, and Hardware/Resource Prerequisites

### A.1 Verified Platform vs. Unestablished Platforms
- **Verified Linux Host Profile** (measured in `evidence/R7-CAMPAIGN/r7-20261214T044845Z/resource-preflight.json`, `2026-12-14T04:48:09Z`):
  - **Architecture & OS:** `Linux` `x86_64`, `glibc 2.36` (Debian 12 bookworm userland in measured host), kernel `6.1.158+`.
  - **CPU & Memory:** `cpu_affinity_slots = 2`, `mem_total_kib = 4034452`, `available_ram_kib = 3723436` (~`3.55 GiB`), cgroup `memory.max = 3997061120` (~`3.72 GiB`).
  - **Filesystem:** `ext4` supporting POSIX `0700`/`0600` ownership/mode enforcement, `os.lstat`, real non-symlink directory checks, and `/tmp` on the same filesystem (or sufficient independent scratch capacity).
- **Explicitly Unestablished Platforms:**
  - **Windows:** Cold runtime recovery, native builds (`runtime.sh`, `build-native.sh`, `native_stage.sh`), CPython/GLVND/Mosquitto builds, and `a3_launch.py` POSIX checks are **not qualified** on Windows. Any Windows references in legacy `LOCAL_SETUP_AND_RUNBOOK.md` (2026-11-20) do **not** apply to P1 cold-recovered runtimes.
  - **Clean-Host / Cross-Host Targets (`RT02`) and Consuming Allocations:** Independent clean-host qualification (`RT02`) and consuming-allocation cold qualification remain **open / unestablished**.

### A.2 Host System Toolchain & Shared Libraries
Verified by `cold_recovery.py` stage `C02` and `resource-preflight.json`:
- **Host CLI tools:** `gcc`, `cc`, `make`, `git`, `tar`, `curl`, `perl`, `readelf`, `ldd`, `bash`, `dpkg-query`, and host `python3.11` (`3.11.2` measured) with working `ensurepip` (`pip 23.0.1`) and `venv` module.
- **Host shared libraries (and Debian package origins measured):**
  - `libffi.so.8` (`libffi8` `3.4.4-1`)
  - `liblzma.so.5` (`liblzma5` `5.4.1-1`)
  - `libssl.so.3` (`libssl3` `3.0.20-1~deb12u2` — note C05 builds pinned `openssl 3.0.20` privately under `$R/deps/lib64`)
  - `zlib1g` (`1:1.2.13.dfsg-1` — note C05 builds pinned `zlib 1.3.1` privately under `$R/deps/lib`)
  - `libX11.so.6` (`libx11-6` `2:1.8.4-2+deb12u2`) and `libXext.so.6` (`libxext6` `2:1.3.4-1+b1`)

### A.3 Resource Floors & Measured `r7-20261214T044845Z` Consumption
- **Minimum Runtime/Recovery Floors in Code:**
  - `scripts/parallel/p1-runtime/recover_runtime.py`: `FLOOR = 12 * 1024**3` (`12 GiB` free), `MIN_RAM = 2_500_000` KiB (~`2.38 GiB`), `MIN_INODES = 100_000`.
  - `scripts/parallel/p1-runtime/cold_recovery.py`: stage `C02` requires `>= 15 GiB` initial free (`16,106,127,360` bytes), `cpu_affinity_slots >= 2`, `available_ram_kib >= 2,500,000`, `free_inodes >= 100,000`; stage `C08` requires `>= 11 GiB` free before starting and `>= 768 MiB` (`SCIENTIFIC_WHEEL_MIN_FREE`) before each sequential wheel install.
- **Measured Consumption in `r7-20261214T044845Z`:**
  - Initial free space: `20,022,624,256` bytes (`18.648 GiB`); post-`R7-B` (`C07`): `16.536 GiB`; post-`R7-C` (`C08`): `8.526 GiB`; post-`R7-F` (`C13`): `9,086,533,632` bytes (`8.462 GiB`).
  - Peak model smoke RSS (`C12` `model_smoke.py`): `1,265,548` KiB (~`1.21 GiB`) on `test_tomato_climate_real_pipeline_loads_and_predicts` (`max_rss_kib` across `10` isolated subprocesses ranged from `659,680` to `1,265,548` KiB). Peak cgroup memory during `R7-E` reached `3,811,323,904` bytes against `3,997,061,120` bytes `memory.max`.
  - **Operational Sizing Recommendation:** Provision at least `>= 20 GiB` free disk (minimum hard gate `15 GiB` for cold recovery), `>= 4 GiB` RAM/cgroup memory limit, and `>= 2` CPU cores for single-process CPU-masked inference (`CUDA_VISIBLE_DEVICES=-1`, threads pinned to `1`).

### A.4 Outbound Network Requirements (Cold Acquisition Only)
- When acquiring pinned inputs from upstream (`intake.py`, `verified_wheels.py`, `cold_recovery.py`), outbound HTTPS is required only to the pinned hosts present in `RECOVERY_INPUT_LOCK.json`:
  - `codeload.github.com` (native source tarballs + Mosquitto `v2.0.23` archive)
  - `files.pythonhosted.org` (6 build-tool wheels + 122 scientific wheels + `paho-mqtt==2.1.0`)
  - `github.com` (annotated tag/commit verification for `eclipse-mosquitto/mosquitto` `v2.0.23`)
- Offline/air-gapped consumers can seed verified source archives via `--input-cache <dir>` (exact SHA-256 verification still enforced at point of use). Runtime execution (`api.app:app`, `model_smoke.py`, `a3_launch.py`) requires **zero** external network access (`AGRISENSE_WEATHER_PROVIDER=none` by default).

---

## B. Exact Cold and Resume Recovery Syntax

All commands below run from `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2` inside a clean, verified Git checkout with full commit ancestry down to `0f04da11ac2de0dd74ea87dc9fcfd8ea07b7361f` (required by stage `C01`).

### B.1 Critical CLI Syntax Guardrail (`prefix` Is Positional, NEVER `--prefix`)
In `scripts/parallel/p1-runtime/recover_runtime.py`, `operation` and `prefix` are **positional** `argparse` arguments:
```
usage: recover_runtime.py [-h] [--broker BROKER] [--seed-from SEED_FROM]
                          [--evidence EVIDENCE] [--zlib-subset] [--fail-build]
                          [--cold] [--entry ENTRY] [--input-cache INPUT_CACHE]
                          [--stop-after STOP_AFTER]
                          {inventory,verify-inputs,plan,recover,qualify,resume}
                          prefix
```
- **INVALID (exits `2`):** `python3 -B scripts/parallel/p1-runtime/recover_runtime.py recover --cold --prefix /path/to/runtime ...` (this caused the historical `R7-A` initial `exit 2` before retry).
- **VALID:** `python3 -B scripts/parallel/p1-runtime/recover_runtime.py recover /path/to/runtime --cold --broker /path/to/broker --evidence /path/to/evidence --entry <commit_sha>`

### B.2 Private Target Root Requirements
Before running cold recovery or resume, create three disjoint, real (non-symlink), owner-private `0700` directories **outside** `/home/user/Agrisence`:
```bash
R=/absolute/private/runtime-root
Q=/absolute/private/broker-root
E=/absolute/private/evidence-root
install -d -m 0700 "$R" "$Q" "$E"
```
- The target paths must satisfy `is_absolute()`, `resolve() == path`, `st_uid == os.getuid()`, `stat.S_IMODE(st_mode) == 0o700`, and must not equal or reside inside the Git repository root.
- For cold execution against a pinned commit, use a separate detached read-only execution clone (`--exec-repo`) so publication edits cannot mutate source files mid-run.

### B.3 Exact Cold Recovery, Staged Boundary (`--stop-after`), and Resume Commands
```bash
S=scripts/parallel/p1-runtime

# Full cold recovery from clean 0700 roots (C01..C13):
python3 -B "$S/recover_runtime.py" recover "$R" \
  --cold \
  --broker "$Q" \
  --evidence "$E" \
  --entry "<PUBLISHED_COMMIT_SHA>"

# Bounded staged execution (as executed in R7-A..R7-E):
python3 -B "$S/recover_runtime.py" recover "$R" --cold --broker "$Q" --evidence "$E" --entry "<PUBLISHED_COMMIT_SHA>" --stop-after C03
python3 -B "$S/recover_runtime.py" resume  "$R" --cold --broker "$Q" --evidence "$E" --entry "<PUBLISHED_COMMIT_SHA>" --stop-after C07
python3 -B "$S/recover_runtime.py" resume  "$R" --cold --broker "$Q" --evidence "$E" --entry "<PUBLISHED_COMMIT_SHA>" --stop-after C08
python3 -B "$S/recover_runtime.py" resume  "$R" --cold --broker "$Q" --evidence "$E" --entry "<PUBLISHED_COMMIT_SHA>" --stop-after C10
python3 -B "$S/recover_runtime.py" resume  "$R" --cold --broker "$Q" --evidence "$E" --entry "<PUBLISHED_COMMIT_SHA>" --stop-after C13

# Idempotent full-prefix reuse verification (as executed in R7-F):
python3 -B "$S/recover_runtime.py" resume "$R" --cold --broker "$Q" --evidence "$E" --entry "<PUBLISHED_COMMIT_SHA>"
```

### B.4 Supporting Utility & Qualification Commands
```bash
# Inspect inventory / verify locked inputs / plan:
python3 -B "$S/recover_runtime.py" inventory "$R"
python3 -B "$S/recover_runtime.py" verify-inputs "$R"
python3 -B "$S/recover_runtime.py" plan "$R" --broker "$Q"

# Standalone input archive acquisition into an existing 0700 prefix:
python3 -B "$S/intake.py" "$R" docs/M3/parallel/P1-runtime/RECOVERY_INPUT_LOCK.json

# Independent semantic + target-relative linkage qualification of a newly built runtime:
python3 -B "$S/qualify_packages.py" --new-runtime "$R" "<OUTPUT_EVIDENCE_DIR>"

# Fail-closed durable evidence export (post-run):
python3 -B "$S/export_cold_evidence.py" \
  --evidence "$E" \
  --dest "<DEST_DIR>" \
  --entry "<PUBLISHED_COMMIT_SHA>" \
  --exec-repo "<PINNED_EXEC_CLONE>" \
  --pub-repo "<PUBLICATION_REPO>" \
  --diagnostic-dest "<DIAG_DEST_DIR>" \
  --run-id "<RUN_ID>" \
  --batch-id "<BATCH_ID>"
```

### B.5 Exit Codes and Stage Map (`C01`–`C13`)
| Exit Code | Meaning / Disposition | Operational Action |
|---|---|---|
| `0` | `COLD_RUNTIME_QUALIFIED` (full `C01`–`C13` pass) | Proceed to safe evidence export (`export_cold_evidence.py`). |
| `10` | `PARTIAL_STOPPED_AFTER_Cxx` (bounded `--stop-after C01..C12` pass, or `--zlib-subset` partial) | Resume with `resume "$R" --cold ...` against the same `target.json`-bound roots. |
| `20` | `BLOCKED` (gate failure, hash/tag mismatch, disk/RAM floor, invalid `--entry` or `target.json` drift) | Inspect `<evidence>/stages/` and `<evidence>/history/`; export diagnostic packet via `--diagnostic-dest`; do **not** overwrite live prefixes. |
| `2` | `argparse` CLI syntax error (e.g., invalid `--prefix` flag) | Fix positional/flag CLI arguments and retry cleanly. |

Stages executed in order: `C01` (Git entry & ancestry check) -> `C02` (ABI, tools, disk `>=15 GiB`, RAM, CPU, inode preflight) -> `C03` (11 native archives SHA-256) -> `C04` (6 build-tool wheels in `$R/build-tools`, raw freeze `96` B) -> `C05` (private native `zlib`, `openssl`, `sqlite`, `bzip2`, `xz`, `libffi` headers) -> `C06` (`CPython 3.12.12` + `$R/venv` + `ensurepip` `pip==25.0.1`) -> `C07` (`xorgproto` + `libglvnd 1.6.0` + GLX probe) -> `C08` (`>=11 GiB` floor + sequential 122 external wheel archive/install records + full `venv` content hash) -> `C09` (`qualify_packages.py --new-runtime` + `runtime.sh --preflight`) -> `C10` (Mosquitto `v2.0.23` + `f04_identity_forward.so` + separate `$Q/client` venv with `paho-mqtt==2.1.0`) -> `C11` (plugin forwarding, broker mTLS/ACL controls, `startup_probe.py` guarded loopback API) -> `C12` (10 isolated `model_smoke.py` cases) -> `C13` (final canonical fingerprint).

---

## C. Runtime, Native Dependency, and Package Identities

Pinned contract values (`CANONICAL_IDENTITY.json`, `RECOVERY_INPUT_LOCK.json`) and measured `r7-20261214T044845Z` (`R7-E`/`R7-F`) identities:

| Component | Pinned Identity / Version | SHA-256 / Exact Contract |
|---|---|---|
| Base Source Commit | `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` | `CANONICAL_IDENTITY.json#source_commit` |
| Qualified Cold Execution Subject | `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` | Tree `00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7` |
| Final `C13` Fingerprint (`R7-E` / `R7-F`) | `r7-20261214T044845Z` | `7bf42743bab50d3e659bf7bd063dee952b4765ad58171f583291763e54453cfb` |
| CPython | `3.12.12` (`$R/python312` -> `$R/venv`) | Measured `R7-E` bin `fe1573a6472dedeaea527584849167c5605ca8647bd99c9f84ccbb6262de7391` |
| SQLite | `3.50.4` | `sqlite_source_id`: `2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3` |
| OpenSSL | `3.0.20` (`$R/deps/lib64`) | `libssl.so.3` (`R7-E`): `d5ec6e5e8e8bf4f5c21145ed673af42e9c3873c288f2edbe50abd15ce99eef0e`; `libcrypto.so.3`: `34fc897d1a5f2e77585327784e17ba2fa8ed72ed84077502ef945f7036a46bba` |
| zlib | `1.3.1` (compile & runtime) | `libz.so.1.3.1` (`R7-E`): `bc19eb69a6c27e3c1f8cdbbaf5d006e407f5953f5520c81c09bff548a0781eb4` |
| libglvnd | `1.6.0` (`$R/deps/lib`) | `libGL.so.1.7.0`: `f10c5a9e...`, `libGLX.so.0.0.0`: `0d16b3e5...`, `libGLdispatch.so.0.0.0`: `65bedb2c...` |
| Build-Tools Freeze (`C04`) | 6 pins (`meson==1.9.2`, `ninja==1.13.0`, `pip==23.0.1`, `pkgconf==3.0.7.post0`, `pkgconfig==1.5.5`, `setuptools==66.1.1`) | `96` bytes, SHA-256 `60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2` |
| Scientific Environment Freeze (`C08`) | `123` pins (`pip==25.0.1` via `ensurepip` + `122` external wheels, incl. `torch`, `torchvision`, `tensorflow`, `keras`, `cv2`, `catboost`, `lightgbm==4.6.0`, `xgboost`, `pandas`, `numpy`, `ultralytics`, `pi_heif`, `pytest==9.2.0`) | SHA-256 `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597` |
| `.pth` Baseline (`$R/venv/lib/python3.12/site-packages`) | Single file `distutils-precedence.pth` | SHA-256 `2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224` (plus `a3_pth_baseline.json` check in `a3_launch.py`) |
| Mosquitto Broker (`C10`) | `v2.0.23` (tag `aa1797e4103765c2c854aaa4248ff06820d7818d`, commit `4a757270c88123d2ea24614e6aea49ed993cca84`) | Archive SHA-256 `891a7002b8b42c3509f0005005bcc2232152cbd1208b1d95199abe3912269b21` (`2,175,181` B); `mosquitto` (`R7-E`): `43a64c30336994ce4f658a975756e8aa29538369a438f6f3b9426da6eab3b722` |
| F04 Identity Plugin (`C10`) | Built by `scripts/f04_broker/build_f04_plugin.sh` from `f04_identity_forward.c` | `f04_identity_forward.so` (`R7-E`): `d3c5c9d5b5010ef2042f8c490eafebda79b8b0a9d1ba5fc314340b0a4224ee2f` (`21,136` B) |
| Broker Client Venv (`C10`) | Separate `$Q/client` venv (`paho-mqtt==2.1.0`; excluded from scientific venv) | `client_content` (`R7-E`): `1d8dbd31c3cb8497311f33b8c46015f2e583f6a26becbe069d5a039435f050ad` (`888` files, `4` symlinks) |

> **Portability Note:** Native ELF binary SHA-256 hashes embed prefix-specific `RUNPATH` (`$R/deps/lib:$R/deps/lib64`) and build timestamps; on a new target prefix or clean host, require `qualify_packages.py --new-runtime` semantic/linkage verification rather than cross-host binary hash equality.

---

## D. Secure Configuration, Environment Variables, and Secrets Placeholders

Every variable below is directly verified in committed source (`runtime.sh`, `api/app.py`, `services/weather_config.py`, `a3_launch.py`, `a3_db_guard.py`, `a3_serve.py`, `broker_harness.py`, `iot/f04_tls.py`).

### D.1 Source-Verified Environment Variables

| Category | Variable | Required / Default | Source Reference |
|---|---|---|---|
| **Runtime & ML Isolation** | `AGRISENCE_RUNTIME_ROOT` | Absolute `$R` | `runtime.sh`, `a3_launch.py` |
| | `LD_LIBRARY_PATH` | `$R/deps/lib:$R/deps/lib64` | `runtime.sh`, `qualify_packages.py` |
| | `YOLO_AUTOINSTALL` | `False` | `runtime.sh`, `qualify_packages.py` |
| | `CUDA_VISIBLE_DEVICES` | `-1` (CPU-masked) | `runtime.sh`, `qualify_packages.py` |
| | `OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS`, `TF_NUM_INTRAOP_THREADS`, `TF_NUM_INTEROP_THREADS` | `1` | `runtime.sh`, `qualify_packages.py` |
| | `TF_CPP_MIN_LOG_LEVEL` | `2` | `runtime.sh`, `qualify_packages.py` |
| **API & Persistence (`api/app.py`)** | `AGRISENSE_DB_PATH` | Required in A3; default `<BASE_DIR>/data/agrisense_state.sqlite3` | `api/app.py:416`, `a3_db_guard.py:43` |
| | `AGRISENSE_IRRIGATION_TZ` | Optional IANA zone (e.g. `Africa/Cairo`); default UTC | `api/app.py:420` |
| | `AGRISENSE_TRUSTED_ADAPTER_TOKEN` | Unset by default (fail-closed `403` on `PUT /api/v1/irrigation/state`); checked against `x-agrisence-trusted-adapter-token` header via `hmac.compare_digest` | `api/app.py:735-746` |
| | `AGRISENSE_CORS_ORIGINS` | Comma-separated explicit origins; unset = CORS middleware disabled | `api/app.py:73` |
| **Weather Provider (`services/weather_config.py`)** | `AGRISENCE_WEATHER_PROVIDER` | `none` (`none \| fixture \| http`) | `services/weather_config.py:18,91` |
| | `AGRISENCE_WEATHER_REGION`, `AGRISENCE_WEATHER_LATITUDE`, `AGRISENCE_WEATHER_LONGITUDE`, `AGRISENCE_WEATHER_TIMEOUT_S`, `AGRISENCE_WEATHER_FIXTURES`, `AGRISENCE_FARM_LOCATIONS` | Optional config overrides (lat/lon must appear together; timeout `0.1..120.0` s) | `services/weather_config.py:19-24` |
| **Guarded A3 Server (`a3_launch.py`, `a3_db_guard.py`, `a3_serve.py`)** | `A3_ROOT` | Default `/home/user/agrisence-a3` (override to private `$A3_ROOT`) | `a3_launch.py:57` |
| | `A3_SERVER_BIND` | Must be `127.0.0.1` (`a3_launch.py` rejects any other value) | `a3_launch.py:648-650` |
| | `A3_DB_ASSIGNMENT_ROOT`, `A3_LANE_PROCESS_DIR`, `A3_RUN_ID`, `A3_POST_STATE_PATH`, `A3_TRIPWIRE_PATH`, `A3_SERVER_ATTESTATION_PATH`, `A3_REQUIRE_APP_ATTEST` | Required by `a3_serve.py` / `a3_db_guard.py` in guarded server mode | `a3_serve.py`, `a3_db_guard.py` |
| | `A3_CONTROLLED_RESTART` | `allow-existing-target` (only with authority-written single-use restart token) | `a3_launch.py:638-640` |
| | **`AGRISENCE_DB_PATH` (FORBIDDEN)** | **MUST BE UNSET** (`C` vs `S` typo; `a3_db_guard.py` rejects with `FORBIDDEN_ENV_PRESENT`) | `a3_db_guard.py:44,402` |
| **Broker Harness (`broker_harness.py`)** | `F04_MOSQUITTO`, `F04_PLUGIN_DIR`, `OPENSSL_CONF` | Set to `$Q/mosquitto-2.0.23/src/mosquitto`, `$Q`, and TLS config in private broker runs | `broker_harness.py`, `transport_controls.sh` |

### D.2 Placeholder Configuration Template (Never Commit Real Secrets)
```dotenv
# Placeholder-only deployment template — replace <...> tokens in a private 0600 file outside Git.
AGRISENCE_RUNTIME_ROOT=<OWNER_PRIVATE_RUNTIME_ROOT>
LD_LIBRARY_PATH=<OWNER_PRIVATE_RUNTIME_ROOT>/deps/lib:<OWNER_PRIVATE_RUNTIME_ROOT>/deps/lib64
YOLO_AUTOINSTALL=False
CUDA_VISIBLE_DEVICES=-1
OMP_NUM_THREADS=1
OPENBLAS_NUM_THREADS=1
TF_NUM_INTRAOP_THREADS=1
TF_NUM_INTEROP_THREADS=1
TF_CPP_MIN_LOG_LEVEL=2

AGRISENSE_DB_PATH=<OWNER_PRIVATE_STATE_DIR>/agrisense_state.sqlite3
AGRISENSE_IRRIGATION_TZ=UTC
AGRISENSE_TRUSTED_ADAPTER_TOKEN=<CHANGE_ME_STRONG_RANDOM_TOKEN>
AGRISENSE_CORS_ORIGINS=
AGRISENCE_WEATHER_PROVIDER=none

A3_ROOT=<OWNER_PRIVATE_A3_ROOT>
A3_SERVER_BIND=127.0.0.1
```

### D.3 TLS & Broker Security Invariants (`iot/f04_tls.py`, `broker_harness.py`)
- Minimum TLS `TLSv1.2` (`TLSv1.3` preferred); `TLSv1.0`/`1.1`/`SSLv2`/`SSLv3` are refused by policy (`TlsPolicyRefused`).
- Pinned deployment CA (`ca.crt`, `2048`-bit RSA minimum), distinct `server`, `gateway`, and `device-<id>` certificates (`require_certificate true`, `use_identity_as_username true`, `allow_anonymous false`).
- All private keys (`ca.key`, `server.key`, `gateway.key`, `device-*.key`) must reside in an owner-private `0700` directory **outside** the repository tree (`iot/f04_tls.py` refuses repository paths).
- Mosquitto listener binds loopback `127.0.0.1` (`listener <port> 127.0.0.1`, `persistence false`), loads `f04_identity_forward.so` (`plugin_opt_f04_trusted_prefix`, `plugin_opt_f04_source_pattern`), and enforces `acl_file` denying device/gateway publish on `f04/trusted/#`.

---

## E. Database, Persistence, and Migration Boundaries

### E.1 Authoritative SQLite Persistence Contract (`services/persistence.py`)
- **Engine & Store:** SQLite (`3.50.4` in P1 runtime) managed exclusively by `services/persistence.py` (`GreenhouseStore`).
- **PRAGMA Configuration (`services/persistence.py:177-189`):**
  - `PRAGMA foreign_keys=ON`
  - `PRAGMA busy_timeout=10000`
  - `PRAGMA synchronous=FULL`
  - `PRAGMA journal_mode=WAL`
  - `PRAGMA user_version` (`VENT_SCHEMA_VERSION = 2` for additive dual-window migration `vent_legacy_reconciliation`; pump simulation & CP04A override tables use additive `CREATE IF NOT EXISTS`).
- **Default vs. Guarded DB Path:**
  - Direct `api/app.py` import defaults to `<BASE_DIR>/data/agrisense_state.sqlite3` when `AGRISENSE_DB_PATH` is unset.
  - Guarded A3 execution (`a3_launch.py` + `a3_db_guard.py`) **requires** `AGRISENSE_DB_PATH` to point to a fresh, non-repo, exclusive per-process `state.sqlite3` created after the pre-import gate passes, and strictly **rejects** `AGRISENCE_DB_PATH`.

### E.2 Backup, Restore, and Bounded Migration Rules (`docs/M3/M3_F_F02_B2_SUPPORTED_MIGRATION_POLICY.md`)
- **Quiescent / Online Backup Only:** Backups of a SQLite WAL database **must** use quiescent-source snapshots or the SQLite Online Backup API — **never** a raw file copy of an active `-wal`/`-shm` database.
- **No In-Place Fixture/DB Mutation:** Never alter frozen fixtures or production/application databases in place.
- **Fail-Closed Unsupported History (Path D):** Experimental B2.2 databases with missing payload/channel metadata or unverifiable origin fail closed and remain byte-unchanged; never repair, repin, reset, or fabricate origins.
- **Migration Policy Boundary:** `docs/M3/M3_F_F02_B2_SUPPORTED_MIGRATION_POLICY.md` authorizes isolated, private, synthetic simulation environments **only** and explicitly **does not authorize production migration or recovery**.

### E.3 Provisional / Unsettled Downstream Interfaces
The following interfaces are **provisional** at P1-05-CP08 and remain subject to downstream/Central resolution:
- **`G01`/`G02` acceptance boundaries** (central integration proof gates referenced in `docs/M3/central_integration/`).
- **`F04`/`F05` connected persistence/broker-to-worker bridge** (including `a3_f04_probe.py`, connected authority, and F05 embedded/Flutter integration handoffs).
- **`A6` (`A6_INT_01_STRICT_RECONCILIATION_BEFORE_REUSE`)** — carried as `OPEN_BLOCKING_APPLICABLE_REUSE` in `docs/M3/central_integration/evidence/f04/cp02-r2-trusted-publisher/00_FINAL_DISPOSITION.md` (not closed by P1).

---

## F. Process Supervision, Loopback Startup, and Lifecycle Controls

### F.1 Guarded A3 Server Supervision Contract (`a3_launch.py`, `startup_probe.py`, `a3_serve.py`)
The qualified server startup path uses startup-suppressed CPython and pre-import DB gating:
```bash
"$R/venv/bin/python" -E -s -S -B \
  scripts/f02_b3_2_runtime/parallel_a3/a3_launch.py \
  --mode server \
  --port <LOOPBACK_PORT>
```
Startup sequence enforced by `a3_launch.py`:
1. `assert_suppressed()` verifies `-E -s -S -B` (`site` not imported, `PYTHON*` env vars inert, CPython `3.12.12`).
2. `verify_venv()` validates `$R`, `$R/venv`, and `site-packages` as real owner-owned directories.
3. `verify_pth_baseline()` SHA-256 checks every `.pth` file against `a3_pth_baseline.json` before `site.addsitedir()`.
4. `a3_bootstrap.install_tripwire()` and `enter_guarded_context()` verify `AGRISENSE_DB_PATH` / absence of `AGRISENCE_DB_PATH` **before** exposing backend `sys.path`.
5. `dispatch('server', ...)` enforces `A3_SERVER_BIND == '127.0.0.1'`, writes `a3-server-db-attestation-v1`, and runs `uvicorn.run('api.app:app', host='127.0.0.1', port=port, log_level='warning', access_log=False)`.

> **Unguarded Dev Command Distinction:** `api/app.py` docstring lists `python -m uvicorn api.app:app --host 127.0.0.1 --port 8000` for unguarded local dev; it bypasses `-E -s -S -B` suppression, `.pth` baseline hashing, and `a3_db_guard` attestation. Use `a3_launch.py --mode server` (or `startup_probe.py` in bounded verification) for guarded supervision.

### F.2 Broker Lifecycle Supervision & Packaging Boundaries
- Broker supervision (`broker_harness.py`, `transport_controls.sh`): starts `$Q/mosquitto-2.0.23/src/mosquitto` with explicit generated `mosquitto.conf` (`127.0.0.1:<port>`), pinned CA/server certs, `f04_identity_forward.so`, and ACL file; correlates listener PID/socket and terminates cleanly via `SIGTERM`/process-group cleanup on exit or error.
- **No Production Daemon Packaging Shipped:** As documented in `REMAINING_GAPS_AND_DEPENDENCIES.md` §C, no `systemd` unit files, Dockerfiles, Kubernetes manifests, or external TLS reverse-proxy configs are included in this release candidate.

---

## G. Post-Deployment / Post-Recovery Smoke Checks (Read-Only & Loopback Bounded)

Run these checks sequentially against an authorized, qualified `$R` / `$Q` installation (not executable in this `P1-05-CP08` documentation-only checkpoint without separate authorization):

1. **New-Runtime Qualification (`qualify_packages.py`):**
   ```bash
   python3 -B scripts/parallel/p1-runtime/qualify_packages.py --new-runtime "$R" "<OUT_EVIDENCE_DIR>"
   ```
   Verifies CPython `3.12.12`, SQLite `3.50.4`, OpenSSL `3.0.20`, zlib `1.3.1`, ELF `RUNPATH` linkage into `$R/deps/lib{,64}`, headless GLX, `123`-entry canonical freeze (`75d305cf...`), `build-tools` freeze (`60a5bf7f...`), `.pth` SHA-256 (`2638ce9e...`), `pip check`, all 12 ML imports (CPU-only `cuda.is_available() == False`, `ultralytics.utils.AUTOINSTALL == False`), and `runtime.sh --preflight` (`LOCAL_RUNTIME_PREFLIGHT=PASS`).
2. **10-Case Isolated Model Smoke (`model_smoke.py`):**
   Run `model_smoke.py 1` through `model_smoke.py 10` in isolated per-case `env -i` scratch with `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`, `CUDA_VISIBLE_DEVICES=-1`, socket/subprocess audit hook, and `AGRISENSE_DB_PATH="$T/smoke.sqlite3"`. Expected: `10/10` exit `0`, peak RSS `~1.21 GiB`.
3. **Guarded Loopback Startup & Read-Only API Probes (`startup_probe.py` / `api/app.py`):**
   - `GET /api/v1/health` -> `status: "ok"`, `actuation_enabled: false`, `esp32_connected: false`.
   - `GET /health` -> `status: "api_running"`, `real_device_commands_enabled: false`.
   - `GET /api/v1/iot/status` -> read-only `DisabledESP32Adapter` status (no device connection attempts).
   - `GET /api/v1/components` -> verifies active component lifecycle registry (`rule2`, rollback intact).
   - Verify `a3-server-db-attestation-v1` `MANDATORY_SERVER_SAFETY.verdict == "PASS"`.
4. **Loopback mTLS/ACL Broker Controls (`transport_controls.sh`):**
   Verify TLS `>= 1.2`, `allow_anonymous false`, `f04/trusted/#` device/gateway write denial, and rightful fixed-window MQTT 5 delivery in disposable scratch.

---

## H. Consuming-Allocation Transfer Contract Summary

Per `RUNTIME_TRANSFER_CONTRACT.md`:
1. **Transfer Source, Not Venvs:** Deliver the reviewed Git commits (`f2b79f45...` / `2df3a056...` / `CP08` head), `RECOVERY_INPUT_LOCK.json`, and `CANONICAL_IDENTITY.json`. **Never** copy `$R/venv` or `$R/python312` across prefixes or hosts because `venv` symlinks, console-script shebangs, and ELF `RUNPATH` entries bind to absolute `$R`.
2. **Fresh Private Prefix Build & Independent Qualification:** Any consuming allocation must allocate disjoint `0700` runtime/broker/evidence directories, run resource preflight (`C02` `>= 15 GiB` disk), run `recover_runtime.py recover "$R" --cold ...`, and pass `qualify_packages.py --new-runtime`.
3. **Open Transfer Obligations:** `RT02` (clean-host/cross-host verification), `A6_INT_01`, and actual consuming-allocation cold qualification remain **open / unestablished** pending Central execution.

---

## I. Release-Readiness, Non-Production Boundaries, and Rollback Checklist

### I.1 Explicit Non-Production Boundaries (`REMAINING_GAPS_AND_DEPENDENCIES.md`)
- `PRODUCTION_DEPLOYMENT_AUTHORIZED = FALSE`; `actuation_enabled = false`; `DisabledESP32Adapter` active (`SimulatedESP32Adapter` never wired to actuators).
- `0` of `18` crops agronomically verified; Rule 4 irrigation returns `blocked_unverified_threshold` by design (`peat_perlite` / `capacitive_calibrated` marked `provisional_unverified`).
- `AGRISENSE_WEATHER_PROVIDER` defaults to `none` (offline); open-field weather is a single-reading advisory screen, not a forecast.
- `G01`/`G02`, `F04`/`F05`, and `A6_INT_01` remain provisional/open downstream contracts.

### I.2 Verified Rollback Procedures
| Failure / Rollback Target | Source-Verified Procedure | Notes |
|---|---|---|
| **Rule 2 Component Regression** | `"$R/venv/bin/python" -m services.core_component_registry rollback --component rule2` | Restores builtin `team_v1_2_4` (`previous_active.rule2`); requires API process restart (`LOCAL_SETUP_AND_RUNBOOK.md` §7). |
| **Failed Cold Stage / Corrupted Prefix** | Retain failed `<evidence>` + `history/` for audit; allocate **new** disjoint `0700` `$R_new`/`$Q_new`/`$E_new` and run from pinned `--entry`; never overwrite working prefixes or manually edit `target.json`. | Guaranteed by `receipt_history.py` and `cold_recovery.py` fail-closed guards. |
| **Database Schema / Migration Issue** | Restore from verified quiescent/SQLite Online Backup snapshot into a clean path; **never** copy active `-wal`/`-shm` files or bypass Path D fail-closed checks. | `M3_F_F02_B2_SUPPORTED_MIGRATION_POLICY.md`. |
| **Source Code / Handoff Rollback** | Pin/checkout `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` (qualified cold execution subject) or `2df3a056fa09b2c91a0ad437ab1b492c401cecc9` (accepted P1-04 entry). | All P1-05-CP08 changes are docs/evidence only under `docs/M3/parallel/P1-runtime/**`; runtime code is byte-identical. |
