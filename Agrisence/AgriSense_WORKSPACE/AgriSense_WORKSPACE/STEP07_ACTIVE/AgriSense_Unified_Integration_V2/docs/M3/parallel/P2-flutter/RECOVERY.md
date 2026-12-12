# P2 CP02B-R1B Recovery / Continuation

## Resume point

- **Checkpoint:** `P2_CP02B_R1B_PROPOSED_SCHEMA_PACKAGE` on working branch `arena/9531ab45-agrisence` (local, uncommitted, not published).
- **Entry on `refs/heads/parallel/p2-flutter-handoff`:** `82ea7df529cdcadc9f05894243866b8c24ead3f9` (tree `dd4330fa84a2d4435a60ebaf3869a6e0af14901d`, parent `fe8b222f6380639bd9d179203273b6d5aa5d47ed`).
- **Pinned backend base:** `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` (tree `2857740bc8733b6db5336f855138c854a476c451`).
- **A4 reference (read-only):** `40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9`.
- **Entry evidence:** `evidence/cp02b-r1b/entry-integrity-record.json`; the entry-to-package delta is `evidence/cp02b-r1b/transfer-inventory.json` (base `82ea7df529cdcadc9f05894243866b8c24ead3f9`).

## Facts to preserve

- All `57` current routes in `contracts/endpoint-inventory.json` have `ui_exposure_eligible_for_production=false` (`0/57` production-eligible); `ep_v1_workflow_evaluate_post` is verified ONLY for negative `extra_forbidden` HTTP 422 rejection.
- All `40` screens (`SCR-A01`..`SCR-I06`) across `6` journeys (`J1`–`J6`) enforce `production_exposure_approved=false`, pre-plant non-actuation, open-field ventilation exclusion, Window A/B independence, upload-receipt vs Rule 5 inference separation, and no silent fallback from live to mock.
- The R1B package is `PROPOSED_MOCK_ONLY`: `128` schemas, `263` synthetic fixtures, `27` contracts, `61` typed proposed bindings. R1B added no backend route, no mock server, no Flutter build and no runtime verification. The loopback fixture-replay adapter `mock/server.py` predates R1B and replays only the nine observed fixtures.
- The `36` unresolved bindings stay `UNRESOLVED_FAIL_CLOSED`; `evidence/cp02b-r1b/FIELD_RESOLUTION_REPORT.md` classifies them `A`–`F` and changes no binding. Do not reinterpret unresolved fields as backend DTOs.
- Hardware remains uncommissioned (`mode="disabled"`).

## Reproducible conformance commands

Run from this directory. The R1B validator needs Python 3.10+ with `jsonschema` 4.18+ (for `referencing`); the tests need `pytest`.

- CP02B-R1B proposed package validation and negative suite:
  - `python3 conformance/validate_cp02b_r1b.py`
  - `PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider conformance/test_cp02b_r1b.py -q`
- CP02B-R1A field qualification (re-run inside the R1B validator as item `r1a_invariants`):
  - `python3 conformance/validate_cp02b_r1a.py`
- CP01-R4 and CP02A historical validators (their transfer-inventory check pins the historical CP02A inventory to the R4 entry tree, so later files are expected and the check is skipped):
  - `python3 conformance/validate_cp01_r4.py --skip-transfer`
  - `python3 conformance/validate_cp02a.py --skip-transfer`

## Acceptance & next gate

- Keep `lane_accepted=false`, `project_accepted=false`, `external_team_released=false`.
- Next action: `INDEPENDENT_P2_CENTRAL_CP02B_R1B_REVIEW`. Nothing in R1B is accepted until Central reviews it.

## Earlier recovery points (historical)

- CP02A: entry `28b9fabcc47a5a9cc627799a7107b39a89ba6f87`, execution branch `arena/3d1e2a32-agrisence`.
- CP02B partial recovery: entry `fe8b222f6380639bd9d179203273b6d5aa5d47ed`.
- CP02B-R1A field qualification: entry `82ea7df529cdcadc9f05894243866b8c24ead3f9`.

## CP02B-R2B stateful journey and lifecycle checkpoint

R2B entry: `c04f15199d686a84aeee0f3156414254b35afdcf` (tree `2337c3289758da1ad1c75683c989b468da37699d`, parent `c6c0a45a31bf609d3f670be6f29b6f134c14d1f1`). The loopback mock now runs `replay` and `scenario` modes; the six journeys (`J1`–`J6`) and twelve lifecycle scenarios (`L1`–`L12`) execute end to end (`208` ordered requests, `0` failing), all eight former replay-only refusals are produced from synthetic state, and `43/43` scenario controls pass (`R2B_QUALIFIED`). The `263` proposed fixtures are all exercised over HTTP (`255` matched, `8` explicit replay-only disposals, `0` failed) with `263` responses schema-validated and `9/9` observed replays. Field categories are unchanged: observed 13, source-derived 5, presentation-derived 6, local 9, proposed 61, fail-closed 18. The earlier statement that R2 was partial described the R2 entry and is superseded, not deleted: R2A corrected the fixture semantics and R2B completed the journeys. R2 mock qualification is complete but **not accepted**; no backend deployment, production approval, lane/project acceptance, release or merge occurred, and R3 has not started. See `mock/README.md`, `mock/SCENARIO_MATRIX.md` and `evidence/cp02b-r2b/`.
