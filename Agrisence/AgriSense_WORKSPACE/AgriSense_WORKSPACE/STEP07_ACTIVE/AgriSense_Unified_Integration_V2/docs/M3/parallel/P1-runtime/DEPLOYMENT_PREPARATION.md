# AgriSense P1 Deployment Preparation and Operations Guide (`P1-05-CP09`)

**Status:** `P1_FINAL_CANDIDATE_READY_FOR_INDEPENDENT_ACCEPTANCE`  
**Authorized Execution Branch:** `arena/f4ef7b58-agrisence`  
**Accepted P1-04 Reference Entry:** `refs/heads/parallel/p1-runtime-recovery` (`2df3a056fa09b2c91a0ad437ab1b492c401cecc9`, tree `bd05202e525c580214cfe69fa6e879ed2ae876c5`)  
**Qualified Executable Subject:** `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` (tree `00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7`, campaign `r7-20261214T044845Z`)  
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
  - `libssl.so.3` (`libssl3` `3.0.20-1~deb12u2` — note `C05` builds pinned `openssl 3.0.20` privately under `$R/deps/lib64`)
  - `zlib1g` (`1:1.2.13.dfsg-1` — note `C05` builds pinned `zlib 1.3.1` privately under `$R/deps/lib`)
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
- Offline/air-gapped consumers can seed verified source archives via `--input-cache <dir>` (exact SHA-256 verification still enforced at point of use). Runtime execution (`api.app:app`, `model_smoke.py`, `a3_launch.py`) requires **zero** external network access (`AGRISENCE_WEATHER_PROVIDER=none` by default).

---

## B. Exact Checkout, Execution Identity, and Cold/Resume Recovery Syntax

### B.1 Four Distinct Commit Identities (Never Conflate)
1. **Qualified Executable Commit (`f2b79f4580686f2c9b71614b335bb06bd35d9e1f`, tree `00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7`):** Exact executable source tree tested and qualified across `C01`–`C13` in campaign `r7-20261214T044845Z`. Pass **this commit** to `recover_runtime.py --entry` when reproducing the accepted P1-04 qualification.
2. **Accepted P1-04 Evidence Commit (`2df3a056fa09b2c91a0ad437ab1b492c401cecc9`, tree `bd05202e525c580214cfe69fa6e879ed2ae876c5`):** Commit on `refs/heads/parallel/p1-runtime-recovery` holding the exported `r7-20261214T044845Z` receipts (`R7-A`..`R7-F`), `4,149`-entry manifest (`4f1b2781...`), and `P1_REFERENCE_ADJUDICATION_01` prospective baseline.
3. **Final P1-05 Documentation Commit (`CP09` on `arena/f4ef7b58-agrisence`, descending from `ce4864d0b7b10a98d0245ec24b17d6194c6a4716`):** Documentation-only closure (`DEPLOYMENT_PREPARATION.md`, `P1_FINAL_HANDOFF.md`, `CENTRAL_REVIEW_PACKET.md`, inventory/evidence updates). **Never** pass a documentation-only commit as the historical `--entry` execution subject.
4. **Future General Central Executable Candidate:** Any post-P1 integration branch/commit combining cross-lane changes (`F04`/`F05`, `G01`/`G02`, `A6_INT_01`). Requires its own independent Central qualification (`RT02`, integrated regression) and is outside P1 closure.

### B.2 Copy-Ready Linux Checkout and Recovery Setup Sequence
The following complete sequence clones the repository into a detached execution directory outside the publication repo, obtains required `C01` ancestry (`0f04da11ac2de0dd74ea87dc9fcfd8ea07b7361f`), checks out the exact qualified execution subject `f2b79f4580686f2c9b71614b335bb06bd35d9e1f`, verifies `HEAD`, tree, ancestry, and cleanliness, prepares disjoint owner-private `0700` target directories, and shows the exact `recover_runtime.py` invocation (**do not execute cold recovery in P1-05 without separate Central authorization; `REPEAT_COLD_RECOVERY_AUTHORIZED=FALSE`**):

```bash
set -euo pipefail

# 1. Define exact qualified execution subject and required C01 ancestry commit
QUALIFIED_SUBJECT="f2b79f4580686f2c9b71614b335bb06bd35d9e1f"
QUALIFIED_TREE="00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7"
C01_ANCESTOR="0f04da11ac2de0dd74ea87dc9fcfd8ea07b7361f"

# 2. Allocate detached execution root and disjoint 0700 private target roots outside the repo
EXEC_REPO="/home/user/p1-exec-${QUALIFIED_SUBJECT:0:8}"
R="/home/user/p1-runtime-${QUALIFIED_SUBJECT:0:8}"
Q="/home/user/p1-broker-${QUALIFIED_SUBJECT:0:8}"
E="/home/user/p1-evidence-${QUALIFIED_SUBJECT:0:8}"
install -d -m 0700 "$EXEC_REPO" "$R" "$Q" "$E"

# 3. Clone authenticated repo and ensure full C01 ancestry is present locally
git clone --no-checkout https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git "$EXEC_REPO"
git -C "$EXEC_REPO" fetch origin "$QUALIFIED_SUBJECT"
git -C "$EXEC_REPO" fetch origin "$C01_ANCESTOR"

# 4. Checkout exact qualified execution subject in detached mode and verify HEAD + tree
git -C "$EXEC_REPO" checkout --detach "$QUALIFIED_SUBJECT"
test "$(git -C "$EXEC_REPO" rev-parse HEAD)" = "$QUALIFIED_SUBJECT"
test "$(git -C "$EXEC_REPO" rev-parse 'HEAD^{tree}')" = "$QUALIFIED_TREE"

# 5. Verify required C01 ancestry relation
test "$(git -C "$EXEC_REPO" cat-file -t "$C01_ANCESTOR")" = "commit"
git -C "$EXEC_REPO" merge-base --is-ancestor "$C01_ANCESTOR" HEAD

# 6. Enter the actual backend root and confirm the execution checkout is clean
cd "$EXEC_REPO/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2"
test -z "$(git status --porcelain -uall)"

# 7. Exact cold recovery command against the qualified execution subject
#    (Only invoke when separately authorized; prefix "$R" is POSITIONAL, never --prefix)
# python3 -B scripts/parallel/p1-runtime/recover_runtime.py recover "$R" \
#   --cold \
#   --broker "$Q" \
#   --evidence "$E" \
#   --entry "$QUALIFIED_SUBJECT"
```

### B.3 Critical CLI Syntax Guardrail (`prefix` Is Positional, NEVER `--prefix`)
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
- **VALID:** `python3 -B scripts/parallel/p1-runtime/recover_runtime.py recover "$R" --cold --broker "$Q" --evidence "$E" --entry "$QUALIFIED_SUBJECT"`

### B.4 Staged Boundary (`--stop-after`), Resume, and Utility Commands
Under `set -euo pipefail`, bounded `--stop-after C03|C07|C08|C10` runs return exit code **`10`** (`PARTIAL_STOPPED_AFTER_Cxx`), while `--stop-after C13` and full-prefix `resume` return exit code **`0`** (`COLD_RUNTIME_QUALIFIED`). Unexpected exit codes (such as `20` `BLOCKED` or `2` CLI error) **must** abort the sequence immediately without executing subsequent stages, preserving the same `$R`/`$Q`/`$E` roots and immutable `--entry`:

```bash
set -euo pipefail
S=scripts/parallel/p1-runtime
ENTRY="f2b79f4580686f2c9b71614b335bb06bd35d9e1f"

run_expect() {
  local expected_rc="$1"
  shift
  local rc=0
  "$@" || rc=$?
  if [ "$rc" -ne "$expected_rc" ]; then
    echo "ERROR: expected exit $expected_rc, got $rc for: $*" >&2
    return 1
  fi
}

# Bounded staged execution against qualified subject f2b79f4580686f2c9b71614b335bb06bd35d9e1f (R7-A..R7-E pattern):
run_expect 10 python3 -B "$S/recover_runtime.py" recover "$R" --cold --broker "$Q" --evidence "$E" --entry "$ENTRY" --stop-after C03
run_expect 10 python3 -B "$S/recover_runtime.py" resume  "$R" --cold --broker "$Q" --evidence "$E" --entry "$ENTRY" --stop-after C07
run_expect 10 python3 -B "$S/recover_runtime.py" resume  "$R" --cold --broker "$Q" --evidence "$E" --entry "$ENTRY" --stop-after C08
run_expect 10 python3 -B "$S/recover_runtime.py" resume  "$R" --cold --broker "$Q" --evidence "$E" --entry "$ENTRY" --stop-after C10
run_expect  0 python3 -B "$S/recover_runtime.py" resume  "$R" --cold --broker "$Q" --evidence "$E" --entry "$ENTRY" --stop-after C13

# Idempotent full-prefix reuse verification (R7-F pattern):
run_expect  0 python3 -B "$S/recover_runtime.py" resume  "$R" --cold --broker "$Q" --evidence "$E" --entry "$ENTRY"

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
  --entry "$ENTRY" \
  --exec-repo "$EXEC_REPO" \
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
| Qualified Executable Subject | `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` | Tree `00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7` |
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

Every variable name below is verified against committed source (`runtime.sh`, `api/app.py`, `agrisense/adapters.py`, `services/weather_config.py`, `a3_launch.py`, `a3_db_guard.py`, `a3_serve.py`, `broker_harness.py`, `iot/f04_tls.py`). Note the exact source spelling split between `AGRISENCE_*` (`C`) and `AGRISENSE_*` (`S`).

### D.1 Source-Verified Environment Variables

| Category | Variable | Required / Default | Source Reference |
|---|---|---|---|
| **Runtime & ML Isolation** | `AGRISENCE_RUNTIME_ROOT` | Absolute `$R` | `runtime.sh`, `a3_launch.py:58` |
| | `LD_LIBRARY_PATH` | `$R/deps/lib:$R/deps/lib64` | `runtime.sh`, `qualify_packages.py:39` |
| | `YOLO_AUTOINSTALL` | `False` | `runtime.sh`, `qualify_packages.py:39` |
| | `CUDA_VISIBLE_DEVICES` | `-1` (CPU-masked) | `runtime.sh`, `qualify_packages.py:40` |
| | `OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS`, `TF_NUM_INTRAOP_THREADS`, `TF_NUM_INTEROP_THREADS` | `1` | `runtime.sh`, `qualify_packages.py:40-41` |
| | `TF_CPP_MIN_LOG_LEVEL` | `2` | `runtime.sh`, `qualify_packages.py:41` |
| | `AGRISENSE_TORCH_THREADS` | Optional int `1..64` (default `2` when unset) | `agrisense/adapters.py:24-33` |
| **API & Persistence (`api/app.py`)** | `AGRISENSE_DB_PATH` | Required in A3; default `<BASE_DIR>/data/agrisense_state.sqlite3` | `api/app.py:416`, `a3_db_guard.py:43` |
| | `AGRISENSE_IRRIGATION_TZ` | Optional IANA zone (e.g. `Africa/Cairo`); default UTC | `api/app.py:420` |
| | `AGRISENCE_TRUSTED_ADAPTER_TOKEN` | Unset by default (fail-closed `403` on `PUT /api/v1/irrigation/state`); checked against `x-agrisence-trusted-adapter-token` header via `hmac.compare_digest` | `api/app.py:733-746`, `a3_serve.py:249` |
| | `AGRISENSE_CORS_ORIGINS` | Comma-separated explicit origins; unset = CORS middleware disabled | `api/app.py:73` |
| **Weather Provider (`services/weather_config.py`)** | `AGRISENCE_WEATHER_PROVIDER` | `none` (`none \| fixture \| http`) | `services/weather_config.py:17,91` |
| | `AGRISENCE_WEATHER_REGION`, `AGRISENCE_WEATHER_LATITUDE`, `AGRISENCE_WEATHER_LONGITUDE`, `AGRISENCE_WEATHER_TIMEOUT_S`, `AGRISENCE_WEATHER_FIXTURES`, `AGRISENCE_FARM_LOCATIONS` | Optional config overrides (lat/lon must appear together; timeout `0.1..120.0` s; `AGRISENCE_FARM_LOCATIONS` defaults to `config/farm_locations.json`) | `services/weather_config.py:18-23,97-116` |
| **Guarded A3 Server (`a3_launch.py`, `a3_db_guard.py`, `a3_serve.py`)** | `A3_ROOT` | Default `/home/user/agrisence-a3` (override to private `$A3_ROOT`) | `a3_launch.py:57` |
| | `A3_SERVER_BIND` | Must be `127.0.0.1` (`a3_launch.py` rejects any other value) | `a3_launch.py:648-650` |
| | `A3_DB_ASSIGNMENT_ROOT`, `A3_LANE_PROCESS_DIR`, `A3_RUN_ID`, `A3_POST_STATE_PATH`, `A3_TRIPWIRE_PATH`, `A3_SERVER_ATTESTATION_PATH`, `A3_REQUIRE_APP_ATTEST` | Required by `a3_serve.py` / `startup_probe.py` / `a3_db_guard.py` in guarded server mode | `startup_probe.py:40-42`, `a3_serve.py`, `a3_db_guard.py:45-48` |
| | `A3_CONTROLLED_RESTART` | `allow-existing-target` (only with authority-written single-use restart token) | `a3_launch.py:638-640`, `a3_serve.py:242` |
| | `A3_TRUSTED_ADAPTER_TOKEN` | Optional parent override forwarded into `AGRISENCE_TRUSTED_ADAPTER_TOKEN` by `a3_serve.py` | `a3_serve.py:338` |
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
AGRISENCE_TRUSTED_ADAPTER_TOKEN=<CHANGE_ME_STRONG_RANDOM_TOKEN>
AGRISENSE_CORS_ORIGINS=
AGRISENCE_WEATHER_PROVIDER=none

A3_ROOT=<OWNER_PRIVATE_A3_ROOT>
A3_SERVER_BIND=127.0.0.1
```

### D.3 TLS Policy vs. Actual Qualified `C11` Profile (`iot/f04_tls.py`, `C11.json`)
Distinguish strictly between the minimum enforced policy, the actual qualified campaign result, and future deployment configuration:
1. **Minimum Supported TLS Policy (`iot/f04_tls.py`, `tests/test_f04_mqtt_tls_acl.py`):**
   - `MINIMUM_TLS_VERSION = 'TLSv1.2'`, `PREFERRED_TLS_VERSION = 'TLSv1.3'`, `REFUSED_TLS_VERSIONS = {'TLSv1', 'TLSv1.0', 'TLSv1.1', 'SSLv2', 'SSLv3'}` (`TlsPolicyRefused` rejects weaker protocols).
   - Pinned deployment CA (`ca.crt`, `2048`-bit RSA minimum), `require_certificate true`, `use_identity_as_username true`, `allow_anonymous false`, `persistence false`, loopback `listener <port> 127.0.0.1`, `f04_identity_forward.so`, and ACL denying device/gateway write on `f04/trusted/#`.
   - Private keys (`ca.key`, `server.key`, `gateway.key`, `device-*.key`) must reside in an owner-private `0700` directory **outside** the repository (`iot/f04_tls.py` refuses repo paths).
2. **Actual Qualified Campaign Profile (`r7-20261214T044845Z`, `R7-E/stages/C11.json`):**
   - Live Mosquitto `2.0.23` (`127.0.0.1:45193`) negotiated **`TLSv1.3`** and **`MQTT protocol 5`** across all three mTLS principals (`d1`, `d2`, `gateway` — `peer_verified: true`, `connected: true`).
   - Passed `5/5` forwarding/ACL/TLS pytest controls (`test_the_negotiated_protocol_is_never_below_tls_1_2`, `test_a_device_cannot_subscribe_to_another_devices_down_topic`, `test_the_gateway_can_read_every_devices_up_topic`, `test_T1_each_device_resolves_from_the_broker_named_publisher`, `test_T5_exact_bytes_source_topic_and_publisher_arrive_together`, `pytest_exit=0`).
   - Passed live fixed-window delivery (`rightful_payload_match: true`, `unauthorized_count: 0`) and verified cleanup (`disposable_pki_removed: true`, `cleanup.pass_: true`).
3. **Future Deployment-Specific Configuration:**
   - Any non-loopback or production broker deployment requires operator-managed PKI outside the repo, CA/leaf rotation, host firewalling, and separate `RT02` / `F04` / `F05` / `A6_INT_01` qualification without downgrading the TLS `>= 1.2` / mTLS / pinned-CA baseline.

---

## E. Database, Persistence, and Migration Boundaries

### E.1 Authoritative SQLite Persistence Contract (`services/persistence.py`)
- **Engine & Store:** SQLite (`3.50.4` in P1 runtime) managed exclusively by `services/persistence.py` (`GreenhouseStore`). No secondary persistent store authority exists or is authorized.
- **PRAGMA Configuration (`services/persistence.py:177-189`):**
  - `PRAGMA foreign_keys=ON`
  - `PRAGMA busy_timeout=10000`
  - `PRAGMA synchronous=FULL`
  - `PRAGMA journal_mode=WAL`
  - `PRAGMA user_version` (`VENT_SCHEMA_VERSION = 2` for additive dual-window migration `vent_legacy_reconciliation`; pump simulation & CP04A override tables use additive `CREATE IF NOT EXISTS`).
- **Authoritative Persistent DB vs. Disposable A3 Verification DB:**
  - Direct `api/app.py` persistence defaults to `<BASE_DIR>/data/agrisense_state.sqlite3` when `AGRISENSE_DB_PATH` is unset (or operator-selected persistent path via `AGRISENSE_DB_PATH`).
  - Guarded A3 verification (`a3_launch.py` + `a3_db_guard.py`) creates an **ephemeral disposable** `state.sqlite3` under `$A3_DB_ASSIGNMENT_ROOT/proc-*/state.sqlite3` after the pre-import gate passes, and strictly **rejects** `AGRISENCE_DB_PATH`. **Never** treat the disposable A3 verification DB as a production persistent database.

### E.2 Backup, Restore, and Bounded Migration Rules (`docs/M3/M3_F_F02_B2_SUPPORTED_MIGRATION_POLICY.md`)
- **Quiescent / Online Backup Only:** Backups of a SQLite WAL database **must** use quiescent-source snapshots or the SQLite Online Backup API — **never** a raw file copy of an active `-wal`/`-shm` database.
- **No In-Place Fixture/DB Mutation:** Never alter frozen fixtures or production/application databases in place.
- **Fail-Closed Unsupported History (Path D):** Experimental B2.2 databases with missing payload/channel metadata or unverifiable origin fail closed and remain byte-unchanged; never repair, repin, reset, or fabricate origins.
- **Migration Policy Boundary:** `docs/M3/M3_F_F02_B2_SUPPORTED_MIGRATION_POLICY.md` authorizes isolated, private, synthetic simulation environments **only** and explicitly **does not authorize production migration or recovery**.

### E.3 Provisional / Unsettled Downstream Interfaces
The following interfaces are **provisional** at `P1-05-CP09` and remain subject to downstream/Central resolution:
- **`G01`/`G02` acceptance boundaries** (central integration proof gates referenced in `docs/M3/central_integration/`).
- **`F04`/`F05` connected persistence/broker-to-worker bridge** (including `a3_f04_probe.py`, connected authority, and F05 embedded/Flutter integration handoffs).
- **`A6` (`A6_INT_01_STRICT_RECONCILIATION_BEFORE_REUSE`)** — carried as `OPEN_BLOCKING_APPLICABLE_REUSE` in `docs/M3/central_integration/evidence/f04/cp02-r2-trusted-publisher/00_FINAL_DISPOSITION.md` (not closed by P1).

---

## F. Versioned Release Layout, Guarded Startup, and Process Lifecycle

### F.1 Operational Versioned Release-Directory Layout
Every runtime/operational component lives in a distinct owner-owned directory (`0700` for private dirs, `0600` for secrets/attestations); never co-locate secrets, writable DBs, or build artifacts inside the Git checkout:

```text
/srv/agrisence/                                  # (illustrative release hierarchy; paths passed explicitly via env/CLI)
├── releases/
│   └── r7-f2b79f45/
│       └── source/                              # 1. Immutable source checkout (detached at f2b79f45..., read-only)
├── runtime/
│   └── p1-r7-runtime/                           # 2. Version-specific runtime prefix ($R, mode 0700, python312/ + venv/ + deps/)
├── broker/
│   └── p1-r7-broker/                            # 3. Private broker prefix ($Q, mode 0700, mosquitto-2.0.23/ + f04_identity_forward.so + client/)
├── evidence/
│   └── p1-r7-evidence/                          # 4. Private evidence directory ($E, mode 0700, target.json + stages/ + history/ + progress/)
├── secrets/                                     # 5. Owner-managed secrets (mode 0700, outside repo; 0600 env file, ca.key, server.key, gateway.key)
├── data/
│   └── agrisense_state.sqlite3                  # 6. Authoritative persistent SQLite WAL database (AGRISENSE_DB_PATH for non-disposable app state)
└── verify-scratch/                              # 7. Disposable A3 verification roots ($A3_ROOT, mode 0700; assignments/proc-*/state.sqlite3)
```

> **Packaging Non-Implementation Notice:** As documented in `REMAINING_GAPS_AND_DEPENDENCIES.md` §C, **no `systemd` units, Dockerfiles, Kubernetes manifests, or external TLS reverse-proxy configs are implemented or shipped** in this release candidate. Do not assume an unimplemented service manager exists.

### F.2 Supported Guarded Startup Harness (`startup_probe.py`)
The **only** supported operational guarded-startup verification path is `scripts/parallel/p1-runtime/startup_probe.py`, invoked directly with the qualified `$R/venv/bin/python` against an owner-private `0700` non-symlink prefix outside the repository:
```bash
set -euo pipefail
test -d "$R" && test "$(stat -c %a "$R")" = "700"
test "$(readlink -f "$R/venv/bin/python")" = "$R/python312/bin/python3.12"
"$R/venv/bin/python" -B scripts/parallel/p1-runtime/startup_probe.py "$R"
```
This harness was executed live in `r7-20261214T044845Z` `C11` (`exit 0`, `health_status: 200`, `guard_pass: true`, `listener: true`, `database_descriptors_pass: true`, `cleanup.pass_: true`, `disposition: "PASS"`). It exits `0` on `PASS` and `16` on `FAIL` (supports `--fail` only as a negative listener control).

### F.3 Enforced Guarded Startup, Identity, Attestation, and Diagnostic Preservation Controls
`startup_probe.py` (backed by `observe_owned.py`, `a3_launch.py --mode server`, `a3_db_guard.py`, and `a3_serve.py`) enforces all of the following controls atomically and must **never** be replaced with an ad-hoc shell wrapper using `kill -0` PID checks:
- **Runtime & Prefix Validation:** Verifies `$R` is a real non-symlink `0700` directory owned by `os.getuid()` outside the Git repository, and `$R/venv/bin/python` resolves strictly to `$R/python312/bin/python3.12`.
- **Isolated Environment & Interpreter Flags:** Launches `a3_launch.py --mode server --port <ephemeral_loopback>` with `umask 0077`, `-E -s -S -B`, `PATH=/usr/bin:/bin`, `AGRISENCE_RUNTIME_ROOT=$R`, `LD_LIBRARY_PATH=$R/deps/lib:$R/deps/lib64`, `AGRISENSE_DB_PATH=<assigned>/state.sqlite3` (absent before start; forbidden `AGRISENCE_DB_PATH` absent), private `0700` `HOME`/`XDG_CACHE_HOME`/`TMPDIR`/`A3_ROOT`/`A3_DB_ASSIGNMENT_ROOT`/`A3_LANE_PROCESS_DIR`, `A3_POST_STATE_PATH`, `A3_TRIPWIRE_PATH`, `A3_SERVER_ATTESTATION_PATH`, `A3_REQUIRE_APP_ATTEST=1`, `A3_SERVER_BIND=127.0.0.1`, and CPU-masked single-thread variables (`YOLO_AUTOINSTALL=False`, `CUDA_VISIBLE_DEVICES=-1`, `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `TF_NUM_INTRAOP_THREADS=1`, `TF_NUM_INTEROP_THREADS=1`).
- **Process Identity & Process-Group Ownership:** Spawns the controller in its own process group (`start_new_session=True`) and records `observe_owned.identity(child.pid)` (`pid`, kernel `start_ticks`, `exe`, `cmdline`) before polling — avoiding PID-reuse ambiguity inherent in bare `kill -0`.
- **Loopback Readiness, Listener, and FD Verification:** Polls `GET http://127.0.0.1:<port>/api/v1/health` with `urllib.request.ProxyHandler({})` (`HTTP 200`), validates `server.json` (`schema == "a3-server-db-attestation-v1"`, `SERVER_PID == child.pid`, `MANDATORY_SERVER_SAFETY.verdict == "PASS"`, `DB_ENV_VALUE == APP_DB_PATH == STORE_DB_PATH == EXPECTED_DISPOSABLE_DB`, `SQLITE_PRAGMA_MAIN`, `(st_dev, st_ino)`), verifies `/proc` socket-inode listener binding (`observe_owned.listener`), and verifies `/proc/<pid>/fd` database descriptor confinement (`observe_owned.database_guard`).
- **Diagnostic Preservation & Process-Group Cleanup:** On either success or failure (`first_failure`), `startup_probe.py` terminates the entire owned process group (`os.killpg(child.pid, SIGTERM)` -> `8s` wait -> `SIGKILL`), captures `startup_log_tail` (up to `4,500` chars) and `exit` into the JSON output **before** scratch teardown, verifies zero surviving PIDs/listeners/descriptors (`observe_owned.cleanup`), and verifies all repository database `(dev, ino, mode, size, mtime_ns, ctime_ns)` tuples remain unchanged.

### F.4 Non-Root Startup Order, Logs, Ownership, Restart, and Failure Stop Conditions
- **Non-Root Startup Order:** (1) Verify `$R`/`$Q`/secrets ownership (`uid == service_uid`, mode `0700`); (2) if MQTT transport is used, start Mosquitto `2.0.23` on `127.0.0.1` and confirm listener socket/TLS; (3) run `startup_probe.py "$R"` (or Stage `C11`) to verify guarded server readiness, `a3-server-db-attestation-v1`, `/proc` socket/FD confinement, and cleanup; (4) verify `/api/v1/health` HTTP `200` (`actuation_enabled: false`).
- **Log Handling:** Capture stdout/stderr (`startup.log` / `startup_log_tail`, `mosquitto.log`) inside private `0700` dirs **before** any scratch teardown so failure diagnostics are preserved; never emit secrets/tokens in logs (`cold_recovery.py` redacts secret CLI args).
- **Process Ownership & Shutdown:** Single non-root UID owns controller, uvicorn worker, and Mosquitto processes in dedicated process groups (`start_new_session=True`); verify process identity via `(pid, start_ticks, exe)` and shut down via `killpg(..., SIGTERM)` with bounded wait (`8`–`30` s) before `SIGKILL`, confirming zero surviving listeners/descriptors.
- **Restart Conditions:** A3 guarded processes fail closed if `AGRISENSE_DB_PATH` already exists unless an authority-written single-use restart token (`$A3_ROOT/tmp/restart-tokens/<assignment_id>`) matches `A3_CONTROLLED_RESTART=allow-existing-target`.
- **Stop / Failure Conditions:** Abort immediately if `.pth` baseline check exits `3`, `FORBIDDEN_ENV_PRESENT` (`AGRISENCE_DB_PATH` set), `A3_SERVER_BIND != 127.0.0.1`, `a3-server-db-attestation-v1` is absent/mismatched, `/proc` listener or FD guard fails, or `tripwire_hits` is non-empty.
- **Unguarded Dev Note:** `api/app.py` docstring mentions `python -m uvicorn api.app:app --host 127.0.0.1 --port 8000` for unguarded local dev; it lacks `-E -s -S -B` suppression, `.pth` verification, and `a3_db_guard` attestation.

---

## G. Post-Deployment / Post-Recovery Smoke Checks (Read-Only & Loopback Bounded)

Run these checks sequentially against an authorized, qualified `$R` / `$Q` installation (not executable in this `P1-05-CP09` documentation-only checkpoint; do **not** run model tests again during P1-05):

1. **New-Runtime Qualification (`qualify_packages.py`):**
   ```bash
   python3 -B scripts/parallel/p1-runtime/qualify_packages.py --new-runtime "$R" "<OUT_EVIDENCE_DIR>"
   ```
   Verifies CPython `3.12.12`, SQLite `3.50.4`, OpenSSL `3.0.20`, zlib `1.3.1`, ELF `RUNPATH` linkage into `$R/deps/lib{,64}`, headless GLX, `123`-entry canonical freeze (`75d305cf...`), `build-tools` freeze (`60a5bf7f...`), `.pth` SHA-256 (`2638ce9e...`), `pip check`, all 12 ML imports (CPU-only `cuda.is_available() == False`, `ultralytics.utils.AUTOINSTALL == False`), and `runtime.sh --preflight` (`LOCAL_RUNTIME_PREFLIGHT=PASS`).
2. **10-Case Isolated Model Smoke (`C12` `model_smoke.py` Orchestration):**
   Prerequisites: qualified `$R` interpreter (`$R/venv/bin/python` -> `$R/python312/bin/python3.12`), unmodified committed model artifacts (`evidence/CP06-E/artifacts.json`), `>= 1.3 GiB` available RAM (measured peak RSS `1,265,548` KiB), and private per-case scratch `$T`. Each process installs a Python `sys.addaudithook` denying `socket.*`, `subprocess.Popen`, and `os.system`, and sets `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`, `CUDA_VISIBLE_DEVICES=-1`. Failure of any case handles `errexit` explicitly, preserves the first failure case/exit code and its scratch directory `$T` for diagnostics, and exits nonzero:
   ```bash
   set -euo pipefail
   S=scripts/parallel/p1-runtime
   failed_case=0
   failed_rc=0
   for n in $(seq 1 10); do
     T=$(mktemp -d /tmp/p1-model.XXXXXXXX)
     rc=0
     env -i PATH=/usr/bin:/bin HOME="$T" TMPDIR="$T" XDG_CACHE_HOME="$T" \
        XDG_CONFIG_HOME="$T" TORCH_HOME="$T" KERAS_HOME="$T" YOLO_CONFIG_DIR="$T" \
        AGRISENSE_DB_PATH="$T/smoke.sqlite3" LD_LIBRARY_PATH="$R/deps/lib:$R/deps/lib64" \
        YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
        TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2 \
        PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 timeout -k 5 100 "$R/venv/bin/python" -IB "$S/model_smoke.py" "$n" || rc=$?
     if [ "$rc" -ne 0 ]; then
       failed_case="$n"
       failed_rc="$rc"
       echo "FAIL: model_smoke.py case=$n exit=$rc diagnostics_preserved=$T" >&2
       break
     fi
     rm -rf -- "$T"
   done
   if [ "$failed_rc" -ne 0 ]; then
     exit "$failed_rc"
   fi
   ```
   Expected: `10/10` cases exit `0` (`4` positive real-model cases `1`–`4` + `6` fail-closed/boundary/endpoint cases `5`–`10`).
3. **Guarded Loopback Startup & Read-Only API Probes (`startup_probe.py` / Section F.2–F.3):**
   Run `"$R/venv/bin/python" -B scripts/parallel/p1-runtime/startup_probe.py "$R"` (expected `exit 0`, `disposition: "PASS"`), verifying:
   - `GET /api/v1/health` -> `HTTP 200` (`status: "ok"`, `actuation_enabled: false`, `esp32_connected: false`).
   - `/proc` socket-inode listener binding (`127.0.0.1`), `a3-server-db-attestation-v1` (`PASS`), `/proc/<pid>/fd` database descriptor confinement, and zero surviving listeners/PIDs after `SIGTERM`->`SIGKILL` process-group cleanup.
   - Read-only API surface boundaries (`GET /health` -> `real_device_commands_enabled: false`, `GET /api/v1/iot/status` -> `DisabledESP32Adapter`, `GET /api/v1/components` -> `rule2` registry).
4. **Loopback mTLS/ACL Broker Controls (`transport_controls.sh`):**
   ```bash
   bash scripts/parallel/p1-runtime/transport_controls.sh "$R" "$Q"
   ```
   Requires both owner-private `0700` non-symlink directories (`$R` runtime prefix and `$Q` broker prefix, both outside the Git repo). Verifies TLS `>= 1.2` (`TLSv1.3` negotiated in `C11`), `allow_anonymous false`, `f04/trusted/#` device/gateway write denial, and clean process/socket/PKI cleanup in disposable scratch.

---

## H. Consuming-Allocation Transfer Contract Summary

Per `RUNTIME_TRANSFER_CONTRACT.md`:
1. **Transfer Source, Not Venvs:** Deliver the reviewed Git commits (`f2b79f45...` / `2df3a056...` / `CP09` final head), `RECOVERY_INPUT_LOCK.json`, and `CANONICAL_IDENTITY.json`. **Never** copy `$R/venv` or `$R/python312` across prefixes or hosts because `venv` symlinks, console-script shebangs, and ELF `RUNPATH` entries bind to absolute `$R`.
2. **Fresh Private Prefix Build & Independent Qualification:** Any consuming allocation must allocate disjoint `0700` runtime/broker/evidence directories, run resource preflight (`C02` `>= 15 GiB` disk), run `recover_runtime.py recover "$R" --cold ...` against `f2b79f4580686f2c9b71614b335bb06bd35d9e1f`, and pass `qualify_packages.py --new-runtime`.
3. **Open Transfer Obligations:** `RT02` (clean-host/cross-host verification), `A6_INT_01`, and actual consuming-allocation cold qualification remain **open / unestablished** pending General Central execution.

---

## I. Release-Readiness, Non-Production Boundaries, Rollback, and Requirement Checklist

### I.1 Explicit Non-Production Boundaries (`REMAINING_GAPS_AND_DEPENDENCIES.md`)
- `PRODUCTION_DEPLOYMENT_AUTHORIZED = FALSE`; `actuation_enabled = false`; `DisabledESP32Adapter` active (`SimulatedESP32Adapter` never wired to actuators).
- `0` of `18` crops agronomically verified; Rule 4 irrigation returns `blocked_unverified_threshold` by design (`peat_perlite` / `capacitive_calibrated` marked `provisional_unverified`).
- `AGRISENCE_WEATHER_PROVIDER` defaults to `none` (offline); open-field weather is a single-reading advisory screen, not a forecast.
- `G01`/`G02`, `F04`/`F05`, and `A6_INT_01` remain provisional/open downstream contracts.

### I.2 Verified Rollback Procedures
| Failure / Rollback Target | Source-Verified Procedure | Notes |
|---|---|---|
| **Rule 2 Component Regression** | `"$R/venv/bin/python" -m services.core_component_registry rollback --component rule2` | Restores builtin `team_v1_2_4` (`previous_active.rule2`); requires API process restart (`LOCAL_SETUP_AND_RUNBOOK.md` §7). |
| **Failed Cold Stage / Corrupted Prefix** | Retain failed `<evidence>` + `history/` for audit; allocate **new** disjoint `0700` `$R_new`/`$Q_new`/`$E_new` and run from pinned `--entry f2b79f4580686f2c9b71614b335bb06bd35d9e1f`; never overwrite working prefixes or manually edit `target.json`. | Guaranteed by `receipt_history.py` and `cold_recovery.py` fail-closed guards. |
| **Database Schema / Migration Issue** | Restore from verified quiescent/SQLite Online Backup snapshot into a clean path; **never** copy active `-wal`/`-shm` files or bypass Path D fail-closed checks. | `M3_F_F02_B2_SUPPORTED_MIGRATION_POLICY.md`. |
| **Source Code / Handoff Rollback** | Pin/checkout `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` (qualified executable subject) or `2df3a056fa09b2c91a0ad437ab1b492c401cecc9` (accepted P1-04 entry). | All `P1-05-CP08`/`CP09` changes are docs/evidence only under `docs/M3/parallel/P1-runtime/**`; runtime code is byte-identical. |

### I.3 Requirement-Level Operational Acceptance Checklist (`P1-05-REQ-01` .. `P1-05-REQ-11`)
| Req ID | Operational Requirement | Grounding Section / Artifact | Status |
|---|---|---|---|
| `P1-05-REQ-01` | Installation prerequisites (Linux `x86_64` `glibc 2.36`, tools, shared libs, `>=15 GiB` disk / `>=11 GiB` C08, RAM/CPU, Windows unestablished) | Section A (`resource-preflight.json`, `recover_runtime.py`, `cold_recovery.py`) | **MET** (static doc) |
| `P1-05-REQ-02` | Exact checkout & recovery identity (4 commit classes, copy-ready detached checkout & `C01` ancestry sequence, positional `prefix` guardrail) | Section B.1–B.5 (`recover_runtime.py`, `cold_recovery.py`) | **MET** (static doc) |
| `P1-05-REQ-03` | Native & package verification (`C04` 6 pins, `C05`–`C07` native/GLVND, `C08` 123 pins, `C09` `qualify_packages.py --new-runtime`, `runtime.sh --preflight`) | Section C & G.1 (`CANONICAL_IDENTITY.json`, `qualify_packages.py`) | **MET** (static doc) |
| `P1-05-REQ-04` | Guarded startup & attestation (`startup_probe.py`, `observe_owned.py`, `a3_launch.py --mode server`, `a3-server-db-attestation-v1`, diagnostic preservation) | Section F.2–F.4 (`startup_probe.py`, `observe_owned.py`, `a3_launch.py`, `a3_db_guard.py`, `a3_serve.py`) | **MET** (static doc) |
| `P1-05-REQ-05` | Broker transport & identity forwarding (Mosquitto `2.0.23`, `f04_identity_forward.so`, TLS >= 1.2 policy vs. actual `C11` TLS 1.3 MQTT 5 mTLS/ACL proof) | Section D.3 & G.4 (`iot/f04_tls.py`, `broker_harness.py`, `C11.json`) | **MET** (static doc) |
| `P1-05-REQ-06` | Model smoke & artifact integrity (`C12` `model_smoke.py` 1..10 exit propagation, diagnostic preservation, CPU-masked, peak RSS `1,265,548` KiB, audit hook) | Section G.2 (`model_smoke.py`, `R7-E/stages/C12.json`) | **MET** (static doc) |
| `P1-05-REQ-07` | Database, persistence & backup/restore boundaries (`GreenhouseStore` SQLite WAL, Online Backup only, `AGRISENSE_DB_PATH` vs disposable A3 DB, Path D fail-closed) | Section E.1–E.3 (`services/persistence.py`, `M3_F_F02_B2_SUPPORTED_MIGRATION_POLICY.md`) | **MET** (static doc) |
| `P1-05-REQ-08` | Owned process cleanup & release layout (7 separated directories, non-root startup/shutdown, `cleanup.pass_`, service-manager packaging labeled unimplemented) | Section F.1–F.4 (`startup_probe.py`, `REMAINING_GAPS_AND_DEPENDENCIES.md`) | **MET** (static doc) |
| `P1-05-REQ-09` | Release rollback (`rule2` registry rollback, disjoint new prefix allocation, DB snapshot restore, Git commit rollback) | Section I.2 (`services/core_component_registry.py`, `receipt_history.py`) | **MET** (static doc) |
| `P1-05-REQ-10` | Consuming-allocation transfer & `RT02` (transfer source commits + lock, never copied venvs; `RT02` & consuming-allocation cold qualification open) | Section H (`RUNTIME_TRANSFER_CONTRACT.md`) | **MET** (static doc; execution open) |
| `P1-05-REQ-11` | Remaining General Central & owner obligations (`RT02`, `A6_INT_01`, `F04`/`F05`, final integrated regression, `G01`/`G02`, production deploy auth, agronomic & hardware commissioning) | Section E.3 & I.1 + `P1_FINAL_HANDOFF.md` §5 | **MET** (static doc; closure open) |
