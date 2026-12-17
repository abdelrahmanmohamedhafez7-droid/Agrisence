# S01-CP01 — Versioned Hardware V3.1 Import Receipt

**Checkpoint:** `S01-CP01_VERSIONED_HARDWARE_V3_1_IMPORT`
**Date:** 2026-12-17
**Execution ref:** `arena/92fe256e-agrisence`
**Entry head:** `cf6ec59634987594c0a07ade0611f405cc4826ee` (tree `2727536525311f11099ab219df8b12476f3cbcb0`)
**Nature:** bounded **additive documentation import**. Not a new P4 lane. No executable path changed.

---

## 1. Authorization and path fence compliance

| Authorized path (directive §7) | Used | Written |
|---|---|---|
| `R/docs/M3/owner…` → `R/docs/M3/OWNER_HARDWARE_INVENTORY_V3_1.json` | yes | new file only |
| `R/docs/M3/central_integration/hardware_v3_1/` | yes | new namespace |
| `R/docs/M3/central_integration/evidence/g01/` | yes | new namespace |

No file outside the fence was created or modified. No existing file was overwritten.

## 2. Exact attachment byte import

Verified **before** import against the directive's expected SHA-256, and re-verified **after** copy.

| Artifact | Expected SHA-256 | Actual after import | Bytes | Git blob | Verdict |
|---|---|---|---|---|---|
| `docs/M3/OWNER_HARDWARE_INVENTORY_V3_1.json` | `7ffc73d92e31624515e5f67a97283cece81a4860e05b866bcfadc2690ce7a7de` | identical | 7350 | `be84746753292297ae1decd55396af91efa7febb` | **BYTE-IDENTICAL** |
| `hardware_v3_1/AgriSense_Hardware_V3_1_Backend_Alignment.md` | `cbc0ebc33860414e7d9cf2921855d034e8748a19c6ff65e2a64ec9ce381388c7` | identical | 14279 | `40fdeb7cce90030edc5d2bb79c20ee75da7f52a7` | **BYTE-IDENTICAL** |
| `hardware_v3_1/AgriSense_Embedded_Practical_Coding_Guide_V2_1.md` | `8f312b97e2f1f1d8c24defef5fe9446c13fe8e273416e698c06da326860ca052` | identical | 58959 | `f4979af20a57b42e5c7895747b9d4ef05406d618` | **BYTE-IDENTICAL** |

The master handoff V7 was verified (`31804653…4771602`, 378701 bytes) but is **not** imported as an evidence artifact — it is the governing directive input, not a project deliverable.

## 3. Inventory membership and explicit quantities

18 component groups imported exactly. Explicit quantities are **only**:

| Component | Quantity |
|---|---|
| SG90 | **2** |
| LM2596 adjustable buck converter | **3** |
| Float switches (one lower, one upper) | **2** |

All 15 remaining groups carry `quantity: null` = *not explicitly supplied*. **No quantity was inferred, copied from V2, or defaulted.**

## 4. Historical preservation

| Artifact | Verified state |
|---|---|
| `docs/M3/OWNER_HARDWARE_INVENTORY_V1.json` | present, unmodified (M3-B record) |
| `docs/M3/OWNER_HARDWARE_INVENTORY_V2.json` | present, blob `fcd4ba2314a0c6f4c7cea2cb14d1d98d820bb1a3` **unchanged** |
| V2`engineering_additions_not_confirmed_purchased`, `deferred_requirements`, `feature_compatibility_gate`, `safety_constraints` | unchanged; not rewritten to reflect V3.1 |
| P4 acceptance, F05 tested executable `9e1b164f`, accepted F03/F04/F05 evidence | untouched |

**Namespace collision check:** `OWNER_HARDWARE_INVENTORY_V3_1.json` and `central_integration/hardware_v3_1/` did not exist. Collision: **NONE**. Overwritten bytes: **NONE**.

**Historical status fields not manipulated.** The supplied catalog's own `backend_imported: false` and `physical_actuation_authorized: false` were left exactly as supplied. Active-import evidence is carried by `PROVENANCE.json` and `ALIGNMENT_AND_IMPACT_REGISTER.md`, not by editing the owner's source bytes.

## 5. Executable-path verification

`git status --porcelain` for this checkpoint contains **only** `docs/M3/...` additions. Verified:

```text
ADDED_EXECUTABLE_PATHS=0
MODIFIED_EXECUTABLE_PATHS=0
MODIFIED_TRACKED_FILES=0
F01_CONTRACT_BLOB=33b3d6330de56f6df14e97790a25e30c21a0f45f (unchanged)
```

## 6. Evidence produced

| File | Content |
|---|---|
| `PROVENANCE.json` (in `hardware_v3_1/`) | source SHA-256, Git blobs, bytes, date, scope, supersession metadata |
| `ALIGNMENT_AND_IMPACT_REGISTER.md` (in `hardware_v3_1/`) | versioned register: 9/9 source-pin reconciliation, 18-group membership, V2→V3.1 supersession, semantic boundaries, dual-float truth table verification, white-LED vs yellow separation, OV3660 status, G01–G06/M4 impact schedule, residuals |
| `SHA256_MANIFEST.json` (here) | scoped manifest of this checkpoint's additive bytes |
| `DUAL_FLOAT_TRUTH_TABLE_VERIFICATION.json` (here) | executed read-only truth-table/invariant/fail-closed evidence |
| `F02_FLOAT_SUITE_EXECUTION.txt` (here) | actual collection and result: **254 passed**, exit 0 |
| `HOST_RUNTIME_FINGERPRINT.txt` (here) | actual host environment, explicitly **not** the qualified native target |

## 7. Honest limits of this checkpoint

- This is a **documentation import**. It does not prove executable alignment with V3.1, and it does not qualify any hardware.
- Every component remains `OWNER_REPORTED_TEAM_SCOPE_NOT_AS_BUILT_VERIFIED`.
- The dual-float **semantics** are implemented and verified in F02, but the **adapter into the structured water-source authority does not exist** (`PENDING_G02`).
- The truth-table execution ran on **host CPython 3.11.2 / SQLite 3.40.1** — not the qualified C13 runtime. It is attributed to its actual environment and is **not** represented as native qualification.
- `PHYSICAL_ENABLEMENT=FALSE`. No hardware was enabled, configured, flashed or commissioned.

## 8. Status ledger

```text
CATALOG_IMPORTED=PASS
BACKEND_BINDING_VERIFIED=PASS (pinned F05 audit 9/9 matched actual source)
DUAL_FLOAT_ADAPTER_VERIFIED=PENDING_G02
OV3660_TARGET_QUALIFIED=NOT_RUN
WHITE_LED_ROLE=OWNER_CONFIRMED_NIGHT_CAMERA_ILLUMINATION
WHITE_LIGHT_INTEGRATION_VERIFIED=PENDING_G03_G04
PHYSICAL_ENABLEMENT=FALSE
```
