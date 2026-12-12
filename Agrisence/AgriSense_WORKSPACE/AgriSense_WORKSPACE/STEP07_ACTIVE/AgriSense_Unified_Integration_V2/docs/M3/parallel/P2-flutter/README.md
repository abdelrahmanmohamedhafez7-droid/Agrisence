# P2 Flutter Integration — CP02B-R1B Proposed Schema Package

**Checkpoint:** `P2_CP02B_R1B_PROPOSED_SCHEMA_PACKAGE`  
**Entry (published on `refs/heads/parallel/p2-flutter-handoff`):** `82ea7df529cdcadc9f05894243866b8c24ead3f9` (tree `dd4330fa84a2d4435a60ebaf3869a6e0af14901d`, parent `fe8b222f6380639bd9d179203273b6d5aa5d47ed`)  
**Backend base (pinned):** `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` (tree `2857740bc8733b6db5336f855138c854a476c451`)  
**A4 read-only final ref:** `40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9`  
**Status:** `LOCAL_PROPOSED_SCHEMA_PACKAGE_PENDING_CENTRAL_REVIEW` (`lane_accepted=false`, `project_accepted=false`, `external_team_released=false`)

R1B adds the proposed mock-only contract package for the 27 `G01`–`G06` contracts. It contains no backend implementation, no runtime observation and no production approval, and it is not published. All original CP01 and R4 artifacts (`evidence/cp01/*`, `evidence/cp01-r4/*`, `contracts/openapi-current.json`, `schemas/current/*`, `fixtures/current/*`) remain preserved byte-for-byte.

## Deliverables added in CP02B-R1B

- **Proposed schemas (`schemas/proposed/`):** `128` JSON Schema 2020-12 files under the `urn:agrisense:p2:proposed` namespace (`14` common, `114` contract: request or no-body, success, pending for the six asynchronous contracts, failure, unavailable), each flagged `PROPOSED_MOCK_ONLY` with `production_approved=false` and `actual_backend_implementation_claim=false`.
- **Synthetic fixtures (`fixtures/proposed/`):** `263` fixtures (`54` success, `6` pending, `149` failure, `54` unavailable) with per-file integrity hashes. They are synthetic and never observed runtime responses; the nine observed fixtures stay exclusively under `fixtures/current/`.
- **Contract index (`contracts/proposed/contract-index.json`, `FUTURE_CONTRACTS.md`):** method, path, scope, roles, safety invariants, schema and fixture references for all `27` contracts, and `61` field-ownership rows.
- **Typed field ownership (`contracts/SCREEN_FIELD_BINDING_MATRIX.json`, `contracts/proposed/FIELD_REQUIREMENTS.{json,md}`):** every one of the `61` `FUTURE_PROPOSED` bindings now has an owner contract, a response pointer, a type, nullability, requiredness and an enum or unit derived from the proposed schema; `18` multi-candidate owners were resolved in R1B.
- **Unresolved-field resolution report (`evidence/cp02b-r1b/field-resolution-report.json`, `FIELD_RESOLUTION_REPORT.md`):** the `36` `UNRESOLVED_FAIL_CLOSED` bindings are classified `A`–`F` against the pinned backend source (`A 4`, `B 9`, `C 1`, `D 11`, `E 4`, `F 7`; `92` source references verified across `17` files). The matrix was not changed and every binding stays fail-closed.
- **Entry evidence and qualification (`evidence/cp02b-r1b/`):** entry integrity record, remote-ref snapshot, transfer inventory relative to `82ea7df529cdcadc9f05894243866b8c24ead3f9` and `r1b-package-qualification.md`.
- **Conformance (`conformance/validate_cp02b_r1b.py`, `conformance/test_cp02b_r1b.py`):** `14` independent verification items and `13` isolated semantic negatives.

## CP02A deliverables (unchanged)

Independent P2 Central published CP01-R4 (`28b9fabcc47a5a9cc627799a7107b39a89ba6f87`) onto `refs/heads/parallel/p2-flutter-handoff` and authorized CP02A subject to correcting the 25 candidate `ui_exposure_eligible_for_production` flags.

- **CP01 Final Metadata Correction (`evidence/cp01-final-review/`, `contracts/endpoint-inventory.json`):** Corrected all `57` routes to `ui_exposure_eligible_for_production=false` (`0/57`), added development exposure classifications + approval dependencies, clarified `POST /api/v1/workflow/evaluate` as verified strictly for negative 422 validation, and added a conformance guard + negative control.
- **Flutter Application Architecture (`architecture/FLUTTER_APPLICATION_ARCHITECTURE.md`):** Complete feature-first project structure, 17 module boundaries, mock-vs-live adapter isolation (no silent fallback), scoped read-only cache, error normalization, log redaction, and external team SDK/lockfile obligations.
- **Bilingual Agricultural Design System (`DESIGN_SYSTEM_AR_EN.md`, `design/design-tokens.json`, `design/localization-contract.json`):** Light/Dark semantic tokens (`44` tokens/theme), `28` exact calculated WCAG 2.1 contrast pairs, non-color-only state encoding, `17` reusable components, `l10n.yaml` + `37` synchronized `EN`/`AR` keys, independent language/theme preferences, and `2x2` test matrix.
- **Navigation & Six Journeys (`design/NAVIGATION_AND_USER_FLOWS.md`, `design/journey-screen-map.json`):** Verified `J1`–`J6` flows, route guards, pre-plant non-actuation, open-field ventilation exclusion, and R3/R4/R5 + Window A/B independence.
- **Screen-by-Screen Contracts (`SCREEN_FLOW_AND_CONFORMANCE_MATRIX.md`, `design/screen-contracts.json`, `screens/`):** Full specifications for `40` screens across Families `A–I`, all `9` edge/failure states, and `27` versioned `G01`–`G06` `PROPOSED_MOCK_ONLY` contracts (`0/40` production-approved).
- **Main Implementation Guide (`FLUTTER_TEAM_IMPLEMENTATION_AND_INTEGRATION_GUIDE.md`):** Complete CP02A team-facing chapters (`Arabic RTL Quick-Start`, glossary, scientific boundaries, J1–J6, setup, design system, 40 screens, current-vs-proposed boundaries), with `CP02B`/`CP03` sections explicitly reserved and incomplete.
- **Conformance Tooling & Transfer Evidence (`conformance/`, `evidence/cp02a/`):** `validate_cp02a.py` + `test_cp02a_conformance.py` (`8` isolated negative controls) + updated `validate_cp01_r4.py` (`5` isolated negative controls) + `transfer-inventory.json` relative to `28b9fabcc47a5a9cc627799a7107b39a89ba6f87`.

## Next action

`INDEPENDENT_P2_CENTRAL_CP02B_R1B_REVIEW` — the R1B package is a local qualification only. Do not treat proposed schemas as backend contracts, do not treat unresolved fields as backend DTOs, and do not release the guide to the external team until Central completes its review.

## CP02B-R2 partial checkpoint

R1B published entry: `bf6bd0807774c9263e3a6aa161b09cc89897ede7`. Strict UTC timestamp validation and a local mock fixture adapter are present; 27 proposed happy contracts and nine historical replays were exercised over loopback. Six journey entries are read-only **prefixes, incomplete**, not qualified scenarios. The 263 baseline proposed fixtures were statically schema-validated, not all exercised via HTTP. Current field categories: observed 13, source-derived 5, presentation-derived 6, local 9, proposed 61, fail-closed 18. R2 is **partial, not qualified**; baseline fixture inconsistencies are failed closed and full lifecycle/scenario/error/negative-control qualification remains. See `evidence/cp02b-r2/execution-results.json`, `mock/README.md` and `mock/SCENARIO_MATRIX.md`. No backend deployment, production approval, lane/project acceptance, release, or merge occurred. Do not begin R3 until R2 is completed and qualified.
