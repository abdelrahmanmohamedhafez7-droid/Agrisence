# M3-D — Owner Software Acceptance Record

**Recorded:** 2026-11-23 (UTC)
**Milestone:** M3-E (this document is created on the M3-E branch; it does NOT modify the accepted M3-D branch `arena/m3-d-irrigation-simulation` or PR #5)
**Accepted foundation branch:** `arena/m3-d-irrigation-simulation`
**Accepted foundation HEAD:** `29defeb7d6d02a73d2b13d209cbf4ec9e5de364f`
**Latest tested M3-D source:** `ea5e55f7b623fe5ff58418927680814a78c81d22`
**Accepted M3-D DRAFT PR:** https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence/pull/5

> **Note on historical M3-D evidence:** This document records the owner's acceptance of
> M3-D software and does NOT re-label, rewrite or modify the historical M3-D evidence,
> manifest, reports, tests or artifact hashes. All M3-D evidence remains as recorded on
> the `arena/m3-d-irrigation-simulation` branch. Accepted M3-D verification results are
> stated as HISTORICAL RECORDS. They are not permission to claim a new test run without
> executing it.

---

## 1. Owner decision — M3-D software acceptance

The project owner has explicitly approved M3-D **software** acceptance and authorized
progression to M3-E without merging any previous pull request.

The independent reviewer inspected the actual GitHub history, source code, corrected
cycle/policy logic, tests, scientific artifact identities and published verification
evidence.

**Accepted foundation:** `29defeb7d6d02a73d2b13d209cbf4ec9e5de364f`

**M3-D recorded verification results (historical, recorded):**
- Full regression: 1136 passed, 1 skipped, 1 warning.
- Focused M3-D: 167 passed.
- Inherited M3-C: 157 passed.
- Inherited M3-B: 74 passed.
- Common irrigation architecture for both open field and greenhouse.
- Persistent pump simulation lifecycle.
- Immutable authorized dose and runtime.
- Stable irrigation resource accounting.
- Water-source identity and safety binding.
- Current-cycle and lifetime separation.
- Unresolved uncertainty carried across cycle completion and midnight rollover.
- Shared effective simulation policy (recommendation and lifecycle recompute).
- No physical actuation; `TRUSTED_PRODUCTION_CRITERIA` remains EMPTY.

These are **historical recorded verification results** as recorded in the M3-D evidence
pack and PR #5. They are not permission to claim a new test run without executing it.

## 2. M3-B runtime exception — REMAINS OPEN

**Exception ID:** `M3-B-RUNTIME-EXCEPTION-001`
**Status (unchanged):** **OPEN — OWNER-APPROVED TEMPORARY DEVELOPMENT EXCEPTION**

The accepted M3-B conditional acceptance record remains in place:
`docs/M3/M3_B_OWNER_CONDITIONAL_ACCEPTANCE.md`. This record does NOT close, expand or
re-interpret it. The authoritative record of the exception remains that document.

**Known limitations (unchanged):**
- Clean-environment installation not demonstrated.
- Ultralytics dependency metadata expects `opencv-python`.
- Existing working verification environment uses `opencv-python-headless`.
- `pip check` does not pass in that environment.

**The exception permits** further software development, software-only simulation and
regression testing. It does **NOT** authorize production deployment, physical hardware
commissioning, real pump operation, real window operation, real servo operation, or
declaring runtime reproducibility complete.

**This exception remains OPEN.** M3-E does not close it.

## 3. Acceptance scope

M3-D software acceptance covers:
- Common irrigation decision architecture (open field + greenhouse).
- Persistent, simulated-only irrigation lifecycle (create → ack → start → stop → confirm).
- Immutable authorized dose/runtime; water-source identity binding; stable farm/plot
  resource identity; current-cycle vs lifetime accounting; unresolved-uncertainty
  carried across closure; one shared effective simulation policy.

M3-D acceptance does NOT cover:
- Any physical actuation or commissioning.
- Any production threshold or calibration approval.
- Any deployment authorization.
- Any M3-E/M3-F/M3-G/M4 scope.

## 4. Preservation notes

- The accepted M3-D branch (`arena/m3-d-irrigation-simulation`) and PR #5 are NOT
  modified by this record.
- Frozen Rule 1/2/3/4 artifacts are preserved byte-identical (artifact hashes in M3-B
  and M3-D evidence packs remain the references).
- 18 open-field + 9 greenhouse crop profiles, owner hardware inventory, M3-C nutrition/
  texture behavior, M3-D invariants (stable resource identity, immutable runtime/
  volume caps, unresolved uncertainty, water-source identity) are preserved.
- This record is a documentation decision, not a code change.
