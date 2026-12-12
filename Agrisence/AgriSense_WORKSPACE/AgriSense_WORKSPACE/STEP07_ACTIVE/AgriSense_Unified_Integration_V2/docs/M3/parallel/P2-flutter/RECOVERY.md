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

## CP02B-R2 partial checkpoint

R1B published entry: `bf6bd0807774c9263e3a6aa161b09cc89897ede7`. Strict UTC timestamp validation and a local mock fixture adapter are present; 27 proposed happy contracts and nine historical replays were exercised over loopback. Six journey entries are read-only **prefixes, incomplete**, not qualified scenarios. The 263 baseline proposed fixtures were statically schema-validated, not all exercised via HTTP. Current field categories: observed 13, source-derived 5, presentation-derived 6, local 9, proposed 61, fail-closed 18. R2 is **partial, not qualified**; baseline fixture inconsistencies are failed closed and full lifecycle/scenario/error/negative-control qualification remains. See `evidence/cp02b-r2/execution-results.json`, `mock/README.md` and `mock/SCENARIO_MATRIX.md`. No backend deployment, production approval, lane/project acceptance, release, or merge occurred. Do not begin R3 until R2 is completed and qualified.
