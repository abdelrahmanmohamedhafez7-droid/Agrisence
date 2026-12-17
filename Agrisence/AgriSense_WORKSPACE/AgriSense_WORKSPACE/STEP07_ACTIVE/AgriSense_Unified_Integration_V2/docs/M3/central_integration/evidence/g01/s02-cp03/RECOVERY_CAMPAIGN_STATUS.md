# S02-CP03 — Authorized Native Recovery Campaign: Measured Status

**Checkpoint:** `S02-CP03_ONE_AUTHORIZED_NATIVE_RECOVERY_CAMPAIGN`
**Authorization:** `GC_S02_SINGLE_CONSUMING_RUNTIME_RECOVERY_01` (one cold target, `SAME_TARGET_RESUME_AUTHORIZED=TRUE`)
**Date:** 2026-12-17
**Execution ref:** `arena/92fe256e-agrisence` @ entry `9b374469c247debd7b99bd2e544d27b9d8534091`

```text
RECOVERY_TARGETS_STARTED=0
RECOVERY_TARGET_ID=NONE
RECOVERY_LAST_COMPLETED_STAGE=NONE (preflight measurement only; no controller stage executed)
RECOVERY_QUALIFIED=FALSE
C13_FINGERPRINT=NOT_PRODUCED
```

**Decision made:** the single authorized cold target was **deliberately not started**, because a measured, hard prerequisite for the terminal stage C13 is unobtainable in this allocation. Starting would have consumed the only authorized target on an attempt that provably cannot reach `COLD_RUNTIME_QUALIFIED`, and would have produced no C13, no A06 rebind and no A6_INT_01 qualification. The evidence below is the measurement that establishes this, not an assertion of inconvenience.

---

## 1. Survival recheck (directive §3 first step)

| Probe | Result |
|---|---|
| `/home/user/p1-runtime-d60r4a` | **ABSENT** |
| `/home/user/p1-broker-d60r4a` | **ABSENT** |
| `/home/user/p1-evidence-d60r4a` | **ABSENT** |
| `python3.12` | **ABSENT** (host `python3` is 3.11.2) |
| `mosquitto` / `mosquitto_pub` | **ABSENT** |
| `git-lfs` | **ABSENT** |

No reusable qualified or authorised partial target exists → a fresh cold target would have been the only option.

## 2. Live resource measurement vs the actual code floors

Floors read from the accepted runbook (`DEPLOYMENT_PREPARATION.md` §A.3): `recover_runtime.py` `FLOOR = 12 GiB`, `MIN_RAM = 2_500_000 KiB`, `MIN_INODES = 100_000`; `cold_recovery.py` C02 requires `>= 15 GiB` free, `cpu_affinity_slots >= 2`, `available_ram_kib >= 2_500_000`, `free_inodes >= 100_000`; C08 requires `>= 11 GiB` free.

| Floor | Required | Measured here | Verdict |
|---|---|---|---|
| Free disk (C02) | ≥ 15 GiB | **19,759,685,632 B ≈ 18.40 GiB** | **PASS** |
| Free disk (C08) | ≥ 11 GiB | 18.40 GiB | **PASS** |
| CPU affinity slots | ≥ 2 | **2** | **PASS** |
| Available RAM | ≥ 2,500,000 KiB | ≈ 3.6 GiB available | **PASS** |
| Free inodes | ≥ 100,000 | **4,893,774** | **PASS** |
| OS/ABI | Linux x86_64 glibc 2.36 | Linux 6.1 x86_64, Debian 12 (glibc 2.36) | **PASS** |
| Build tools | gcc/make/perl + more | gcc, make, perl, tar, xz, bzip2, patch present; **autoconf and pkg-config ABSENT** | **PARTIAL** |

Resource floors **pass**. (An earlier reading in this session compared against a *previous allocation's measurements*, not the floors; that comparison was corrected before being recorded.)

## 3. Input acquisition reachability (measured)

| Required input | Source | Reachable |
|---|---|---|
| CPython 3.12.12 | `codeload.github.com/python/cpython` tag `v3.12.12` | **HTTP 200** |
| SQLite 3.50.4 | `codeload.github.com/sqlite/sqlite` tag `version-3.50.4` | **HTTP 200** (sqlite.org itself is blocked) |
| OpenSSL 3.0.20 | `codeload.github.com/openssl/openssl` tag `openssl-3.0.20` | **HTTP 200** |
| zlib 1.3.1 | `codeload.github.com/madler/zlib` tag `v1.3.1` | **HTTP 200** |
| Mosquitto 2.0.23 | `codeload.github.com/eclipse-mosquitto/mosquitto` tag `v2.0.23` | **HTTP 200** |
| Paho 2.1.0 | PyPI | reachable |

Native source acquisition is feasible.

## 4. The disqualifying blocker: model artifacts are unavailable

C12 (`10` isolated `model_smoke.py` cases) requires the committed model artifacts. In this allocation:

| Probe | Result |
|---|---|
| Committed model artifact content | **Git LFS pointer only** — e.g. `climate_model_cucmber_grernhouse/greenhouse_model.joblib` is **133 bytes** and its bytes are the pointer text `version https://git-lfs.github.com/spec/v1` |
| `git-lfs` binary | **ABSENT**, so pointers cannot be hydrated |
| LFS object CDN `objects.githubusercontent.com` | **unreachable (curl 000)** |
| LFS object CDN `media.githubusercontent.com` | **unreachable (curl 000)** |
| LFS object CDN `github-cloud.githubusercontent.com` | **unreachable (curl 000)** |
| LFS batch API on `github.com` | responds 200, but the batch response only redirects to the blocked CDN hosts above |

C08 also depends on the exact 122-wheel population plus the 6 build-tool wheels; wheels are reachable via PyPI, but C12 cannot pass without real model bytes.

**Consequence under the controller's own contract:** the stage order is `C01 → … → C11 → C12 → C13`. Without model bytes the campaign can at best stop at `C11` and exit `10` with `PARTIAL_STOPPED_AFTER_C11`. Per the accepted exit-code contract, **a permitted partial stage stop is not qualification**; `COLD_RUNTIME_QUALIFIED` and the C13 canonical fingerprint are unreachable. Therefore no A06 exact rebind and no native A6_INT_01 qualification is possible from this allocation, regardless of how much build time is spent.

## 5. Why the target was not started

- `MAX_NEW_COLD_RECOVERY_TARGETS=1` and `AUTOMATIC_REPLACEMENT_TARGETS=FALSE`: the single authorised target is a scarce resource.
- An attempt would consume it and could not reach C13 (§4), so it would produce **no** qualification artifact and would burn the authorization.
- Starting a campaign that is known-invalid would also risk leaving partial roots whose existence could later be mistaken for progress.

This is the "preserve the implemented source and all valid host evidence with the precise open boundary" branch of directive §4, applied *before* the point of no return rather than after.

## 6. Precise dependency required to unblock

1. **Hydrate model artifacts** (either `git-lfs` plus reachable LFS CDN, or an authorised pre-populated artifact bundle supplied to the allocation) so `C12` can execute.
2. **Build tools**: provide `autoconf`/`pkg-config` (or confirm the controller's C04/C05 stages do not require them for this toolchain).
3. Then, and only then, start the single authorised cold target against the immutable P1 executable `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` (tree `00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7`) with input contract `52ac9491aa1e709b891ce701b1f5580450216942e6fc74d306a0109f6d6cc84a`, in a detached checkout, and run `recover_runtime.py recover <prefix> --cold …` with the accepted staged syntax.

No command-line option was invented, no C13 was forged, no pin was repinned, and the existing guard was not relaxed.

## 7. Campaign budget accounting

| Item | Value |
|---|---|
| Cold targets authorised | 1 |
| Cold targets started | **0** |
| Cold targets consumed | **0** |
| Remaining authorisation | **1** (unspent) |
| Resume of same target | not applicable (no target) |
| Stage receipts produced | 0 |
| C13 produced | no |
| Long-running native processes started | none |
| Real production broker / external service / device connection | none |

## 8. Ledger

```text
RECOVERY_AUTHORIZATION=GC_S02_SINGLE_CONSUMING_RUNTIME_RECOVERY_01
QUALIFIED_OR_PARTIAL_TARGET_REUSABLE=FALSE
RESOURCE_FLOORS=PASS
NATIVE_SOURCE_ACQUISITION=REACHABLE
MODEL_ARTIFACT_AVAILABILITY=BLOCKED (LFS pointers, no git-lfs, LFS CDN unreachable)
C13_REACHABLE=FALSE
RECOVERY_TARGETS_STARTED=0
AUTHORIZATION_REMAINING=1
A06_EXACT_REBIND=NOT_PERFORMED (not authorised to proceed without C13)
A6_INT_01_NATIVE_QUALIFICATION=BLOCKED_SAME_DEPENDENCY
```
