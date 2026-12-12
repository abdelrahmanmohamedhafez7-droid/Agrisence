# P2 CP02A Recovery / Continuation

## Resume point

- **Published CP01-R4 entry on `refs/heads/parallel/p2-flutter-handoff`:** `28b9fabcc47a5a9cc627799a7107b39a89ba6f87` (tree `8c7f1b325b70daea41f97ee0cd56acf8e950b557`, parent `89832b6a0c685fc0198ac3f81f751c877b470bd2`).
- **Pinned backend base:** `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` (tree `2857740bc8733b6db5336f855138c854a476c451`).
- **A4 reference (read-only):** `40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9`.
- **CP02A execution branch:** `arena/3d1e2a32-agrisence`; patch and `evidence/cp02a/transfer-inventory.json` target `28b9fabcc47a5a9cc627799a7107b39a89ba6f87`.

## Facts to preserve

- All `57` current routes in `contracts/endpoint-inventory.json` have `ui_exposure_eligible_for_production=false` (`0/57` production-eligible); `ep_v1_workflow_evaluate_post` is verified ONLY for negative `extra_forbidden` HTTP 422 rejection.
- All `40` screens (`SCR-A01`..`SCR-I06`) across `6` journeys (`J1`–`J6`) enforce `production_exposure_approved=false`, pre-plant non-actuation, open-field ventilation exclusion, Window A/B independence, upload-receipt vs Rule 5 inference separation, and no silent fallback from live to mock.
- Hardware remains uncommissioned (`mode="disabled"`); no Flutter SDK build or CP02B mock server has been executed yet.

## Reproducible conformance commands

- CP01-R4 + CP01 final correction validation:
  - `python3 conformance/validate_cp01_r4.py`
  - `/tmp/agrisense-p2-cp01-r4-venv/bin/pytest conformance/test_cp01_r4_conformance.py -v`
- CP02A architecture, design, contrast, l10n & screen contract validation:
  - `python3 conformance/validate_cp02a.py`
  - `/tmp/agrisense-p2-cp01-r4-venv/bin/pytest conformance/test_cp02a_conformance.py -v`

## Acceptance & next gate

- Keep `lane_accepted=false`, `project_accepted=false`, `external_team_released=false`.
- Next action: `INDEPENDENT_P2_CENTRAL_CP02A_REVIEW`. Do not start `CP02B` until Central reviews and publishes `CP02A`.

R1A recovery: baseline is fe8b222f6380639bd9d179203273b6d5aa5d47ed. Earlier CP02B partial evidence remains historical. Do not reinterpret unresolved fields as backend DTOs. Next: R1B proposed schema package after Central review.
