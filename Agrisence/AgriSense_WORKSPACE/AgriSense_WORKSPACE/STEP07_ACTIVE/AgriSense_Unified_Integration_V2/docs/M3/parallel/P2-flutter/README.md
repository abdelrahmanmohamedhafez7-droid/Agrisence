# P2 Flutter Integration — CP02A Architecture, Design System & Screen Contracts

**Checkpoint:** `P2_CP02A_FLUTTER_ARCHITECTURE_AND_DESIGN`  
**Published CP01-R4 entry:** `28b9fabcc47a5a9cc627799a7107b39a89ba6f87` on `refs/heads/parallel/p2-flutter-handoff`  
**Backend base (pinned):** `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` (tree `2857740bc8733b6db5336f855138c854a476c451`)  
**A4 read-only final ref:** `40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9`  
**Status:** `VALIDATED_LOCAL_CHECKPOINT_PATCH_READY` (`lane_accepted=false`, `project_accepted=false`, `external_team_released=false`)

Independent P2 Central published CP01-R4 (`28b9fabcc47a5a9cc627799a7107b39a89ba6f87`) onto `refs/heads/parallel/p2-flutter-handoff` and authorized CP02A subject to correcting the 25 candidate `ui_exposure_eligible_for_production` flags. All original CP01 and R4 artifacts (`evidence/cp01/*`, `evidence/cp01-r4/*`, `contracts/openapi-current.json`, `schemas/current/*`, `fixtures/current/*`) remain preserved byte-for-byte.

## Deliverables added/updated in CP02A

- **CP01 Final Metadata Correction (`evidence/cp01-final-review/`, `contracts/endpoint-inventory.json`):** Corrected all `57` routes to `ui_exposure_eligible_for_production=false` (`0/57`), added development exposure classifications + approval dependencies, clarified `POST /api/v1/workflow/evaluate` as verified strictly for negative 422 validation, and added a conformance guard + negative control.
- **Flutter Application Architecture (`architecture/FLUTTER_APPLICATION_ARCHITECTURE.md`):** Complete feature-first project structure, 17 module boundaries, mock-vs-live adapter isolation (no silent fallback), scoped read-only cache, error normalization, log redaction, and external team SDK/lockfile obligations.
- **Bilingual Agricultural Design System (`DESIGN_SYSTEM_AR_EN.md`, `design/design-tokens.json`, `design/localization-contract.json`):** Light/Dark semantic tokens (`44` tokens/theme), `28` exact calculated WCAG 2.1 contrast pairs, non-color-only state encoding, `17` reusable components, `l10n.yaml` + `37` synchronized `EN`/`AR` keys, independent language/theme preferences, and `2x2` test matrix.
- **Navigation & Six Journeys (`design/NAVIGATION_AND_USER_FLOWS.md`, `design/journey-screen-map.json`):** Verified `J1`–`J6` flows, route guards, pre-plant non-actuation, open-field ventilation exclusion, and R3/R4/R5 + Window A/B independence.
- **Screen-by-Screen Contracts (`SCREEN_FLOW_AND_CONFORMANCE_MATRIX.md`, `design/screen-contracts.json`, `screens/`):** Full specifications for `40` screens across Families `A–I`, all `9` edge/failure states, and `27` versioned `G01`–`G06` `PROPOSED_MOCK_ONLY` contracts (`0/40` production-approved).
- **Main Implementation Guide (`FLUTTER_TEAM_IMPLEMENTATION_AND_INTEGRATION_GUIDE.md`):** Complete CP02A team-facing chapters (`Arabic RTL Quick-Start`, glossary, scientific boundaries, J1–J6, setup, design system, 40 screens, current-vs-proposed boundaries), with `CP02B`/`CP03` sections explicitly reserved and incomplete.
- **Conformance Tooling & Transfer Evidence (`conformance/`, `evidence/cp02a/`):** `validate_cp02a.py` + `test_cp02a_conformance.py` (`8` isolated negative controls) + updated `validate_cp01_r4.py` (`5` isolated negative controls) + `transfer-inventory.json` relative to `28b9fabcc47a5a9cc627799a7107b39a89ba6f87`.

## Next action

`INDEPENDENT_P2_CENTRAL_CP02A_REVIEW` — do not start CP02B or release the guide to the external team until Central completes review.

R1A field qualification: `contracts/SCREEN_FIELD_BINDING_MATRIX.json` identifies verified fixture pointers separately from proposed and unresolved mappings. This is not R1B schema delivery or Flutter interop approval.
