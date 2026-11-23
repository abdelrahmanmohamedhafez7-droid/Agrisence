# M3-C — Owner Software Acceptance Record

**Recorded:** 2026-11-22 (UTC)
**Milestone:** M3-D (this document is created on the M3-D branch; it does NOT modify the accepted M3-C branch)
**Accepted foundation branch:** `arena/m3-c-soil-nutrition`
**Accepted foundation HEAD:** `687912b4789d5a66ea2ead97ef4d45e2d22942fe`
**Latest tested M3-C source:** `cafae74f9047a9d747c9b09f283f83a26f37e8bb`
**Existing M3-C DRAFT PR:** https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence/pull/4

> **Note on historical M3-C evidence:** This document records the owner's approval of M3-C
> software acceptance and does NOT re-label, rewrite or modify the historical M3-C
> evidence, manifest, reports, tests or artifact hashes. All M3-C evidence remains as
> recorded on the `arena/m3-c-soil-nutrition` branch. M3-C accepted software results
> are stated as HISTORICAL RECORDED results. They are not permission to claim a new test
> run without executing it.

---

## 1. Owner decision — M3-C software acceptance

The project owner has explicitly approved **software** acceptance of M3-C and authorized
implementation of M3-D.

The independent reviewer inspected the actual GitHub history, source code, previous raw
verification logs, final-patch tests and evidence-only commit.

**Accepted foundation HEAD:** `687912b4789d5a66ea2ead97ef4d45e2d22942fe`

**M3-C recorded verification results (historical, recorded, NOT re-executed by M3-D):**

- 965 passed, 1 skipped, 1 warning — full regression.
- 157 focused M3-C tests passed.
- 74 inherited M3-B focused tests passed.
- 5,151 valid integer soil texture compositions covered.
- Frozen Rule 1 and Rule 2 artifacts preserved.
- Existing model artifacts preserved.
- Owner hardware inventory preserved.
- No production nutrient criteria introduced.
- No physical actuation.

These are **historical recorded verification results** as recorded in the M3-C final-patch
evidence. They are not permission to claim a new test run without executing it.

**Fresh baseline (captured on the M3-D branch, 2026-11-22, before implementation):**
`python -m pytest tests tests_disease -q` → **965 passed, 1 skipped, 1 warning** (49.13s).
This matches the recorded M3-C reference (965/1/1). No unexpected baseline regression.

## 2. What M3-C acceptance does NOT establish

M3-C software acceptance does NOT establish:

- Scientifically validated production nutrient criteria.
- Physical soil sensor calibration.
- Production irrigation thresholds.
- Physical actuator readiness.
- Production deployment readiness.

## 3. M3-B runtime exception — preserved

The M3-B runtime exception remains OPEN and is NOT silently closed or expanded.
See `docs/M3/M3_B_OWNER_CONDITIONAL_ACCEPTANCE.md` (M3-B-RUNTIME-EXCEPTION-001).

**M3-B exception known limitation:** Clean-environment installation not demonstrated;
the working verification environment uses `opencv-python-headless`; `pip check` does not
pass there (ultralytics expects opencv-python). The exception permits software development,
software-only simulation and regression testing. It does NOT authorize production
deployment, physical hardware commissioning, real pump operation, real ventilation
operation, or declaring dependency reproducibility complete.
