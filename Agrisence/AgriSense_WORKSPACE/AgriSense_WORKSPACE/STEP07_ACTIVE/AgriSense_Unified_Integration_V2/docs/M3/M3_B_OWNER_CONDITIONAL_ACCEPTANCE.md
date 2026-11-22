# M3-B — Owner Conditional Acceptance Record

**Recorded:** 2026-11-22 (UTC)
**Milestone:** M3-C (this document is created on the M3-C branch; it does NOT modify the accepted M3-B branch)
**Accepted foundation branch:** `arena/m3-b-ai-integration`
**Accepted foundation HEAD:** `ce12feb1718cd3b3f0ff87d8527be7682545a18c`
**Accepted M3-B DRAFT PR:** https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence/pull/3

> **Note on historical M3-B evidence:** This document records the owner's conditional
> acceptance of M3-B and does NOT re-label, rewrite or modify the historical M3-B
> evidence, manifest, reports, tests or artifact hashes. All M3-B evidence remains
> as recorded on the `arena/m3-b-ai-integration` branch. Accepted M3-B recorded
> verification results are stated as HISTORICAL RECORD. They are not permission to
> claim a new test run without executing it.

---

## 1. Owner decision — M3-B conditional acceptance

The project owner has explicitly approved the conditional **software** acceptance of
M3-B and authorized progression to M3-C without merging any previous pull request.

The independent reviewer inspected the actual GitHub history, production changes,
tests, artifact identities, hardware inventory and committed verification evidence.

**Accepted foundation:** `ce12feb1718cd3b3f0ff87d8527be7682545a18c`

**M3-B recorded verification results (historical, recorded, not re-executed by M3-C):**
- 808 passed, 1 skipped, 1 warning — full regression.
- 74 focused M3-B tests passed.
- All 15 scientific artifact files preserved (SHA-256 verified in M3-B closure).
- All 13 owner hardware components documented.
- Rule 3 and Rule 5 real-model integration evidenced.
- Rule 4 independence preserved.
- No hardware actuation.

These are **historical recorded verification results** as recorded in the M3-B closure
evidence. They are not permission to claim a new test run without executing it.

## 2. Owner exception — runtime / reproducibility

**Exception ID:** `M3-B-RUNTIME-EXCEPTION-001`
**Status:** **OPEN — OWNER-APPROVED TEMPORARY DEVELOPMENT EXCEPTION**

### Known issues (recorded at owner decision time)

1. Clean-shell fresh-environment installation has not been independently demonstrated.
2. The working isolated verification environment uses `opencv-python-headless`.
3. `pip check` reports: `ultralytics 8.4.192 requires opencv-python, which is not installed.`
4. The current tested environment supports real inference, but portable deployment
   reproducibility is not proven.

### Authorized exception scope

- Further software development.
- Rule development.
- Software-only simulation.
- Existing working-environment integration tests.

### Not authorized

- Production deployment approval.
- Declaring runtime reproducibility complete.
- Physical hardware commissioning.
- Real pump or window actuation.

### Mandatory closure gate before deployment and physical commissioning

- Resolve the dependency conflict.
- Establish the supported exact dependency environment.
- Verify fresh installation from a clean environment.
- Obtain successful `pip check`.
- Verify actual backend startup.
- Re-run real-model inference tests.
- Re-run the complete integration/regression suite.
- Record the exact tested source and environment.
- Obtain independent reviewer and owner approval.

**This exception remains OPEN.** M3-C does not close it. M3-C does not resolve the
dependency conflict. The exception is recorded here so it is not silently closed by
the M3-C work.

## 3. Explicit scope statement for the exception

- The exception does NOT authorize ignoring unrelated runtime failures discovered
  during M3-C work.
- No production deployment approval is granted by this record.
- No physical hardware commissioning is authorized.
- No runtime reproducibility completion is claimed.

## 4. Record

- Owner-approved development milestone: **M3-C**
- New branch: `arena/m3-c-soil-nutrition`
- Base: `arena/m3-b-ai-integration` @ `ce12feb1718cd3b3f0ff87d8527be7682545a18c`
