# Gate04 M11A — Scope and limits

- Change set: ONLY `api/app.py` plus THREE new files: `api/scoped_journey_m11a.py`, `services/scoped_journey_bundle_m11a.py`, `tests/test_gate04_journey_bundle_m11a.py`.
- Reads actual legacy unified workflow and weather service in all six journeys; optionally integrates actual same-five-part-scope M07 climate/R3/R4 (only 6 complete cadenced readings; Rule4 simulated observations with guards).
- Reuses M04 decision summary and M08 structural/safety reconciliation; never claims to validate agronomic conflicts or weather calibration.
- JSON route does not call the disease image model; separate existing multipart route must be integrated later.
- API: `POST /api/v2/workflow/scoped/decision-bundle`; default OFF; requires `AGRISENSE_ENABLE_DEV_SCOPED_V2=1` **AND** `AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE=1`; loopback-only.
- No DB/History writes; no simulator or IoT commands; no modifications to models, profiles, rules, existing endpoints, existing M10A/M10E DB.
- New research crops unactivated; no field agricultural clearance.
- Windows gate must pass full regression (expected 790 passed, 2 skipped), HTTP 6-journey mock weather tests, and accepted real model + M10E smoke chain.
