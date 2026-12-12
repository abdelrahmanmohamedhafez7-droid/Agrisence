# P2 CP01-R4 Recovery / Continuation

## Resume point

- **Published CP01 entry on `refs/heads/parallel/p2-flutter-handoff`:** `89832b6a0c685fc0198ac3f81f751c877b470bd2` (parent `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`, tree `a9908afe9ba9d231e8e1aa1e240b98e36ac9a269`).
- **Pinned backend base:** `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` (tree `2857740bc8733b6db5336f855138c854a476c451`).
- **A4 reference (read-only):** `40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9`.
- **CP01-R4 execution branch:** `arena/3d1e2a32-agrisence` (branched from `89832b6a0c685fc0198ac3f81f751c877b470bd2`). This allocation does not push directly to `refs/heads/parallel/p2-flutter-handoff` or create another remote ref; changes are delivered via the Arena Diff patch and `evidence/cp01-r4/transfer-inventory.json`.

## Facts to preserve

- Current crop catalog: 20 profile records, 18 enabled, two archived/disabled (`wheat`, `maize`); 9 enabled entries support greenhouse. Catalog eligibility is distinct from model pipeline availability.
- Climate pipelines are enabled for `tomato` and `cucumber` only. Unknown crops or missing artifacts fail closed. Climate needs 6 timestamped samples at 5-minute cadence, 10 model features, and a 10-minute horizon.
- Disease registry has `cucumber v1` and `tomato v1` (both development/research only; `cucumber` awaits external validation, `tomato` is validation-blocked). Rule 5 is optional, bounded advisory guidance — not diagnosis, treatment, or actuation.
- Pre-planting Rule 1/2 journeys do not actuate. Rule 3 (greenhouse ventilation) and Rule 4 (irrigation) are independent branches when applicable. Open-field journeys never expose greenhouse ventilation.
- Ventilation Window A and Window B remain independent resources. A requested position is not physical confirmation. Hardware is uncommissioned (`mode="disabled"`); simulation lifecycle routes are not farmer controls.
- BH1750 lux is not `Iglob` or verified PPFD. One indoor BME280 does not supply simultaneous outdoor data. Flow counts require calibration; float switches provide discrete states only.
- Internal trusted-adapter token (`X-Agrisence-Trusted-Adapter-Token` / `AGRISENSE_TRUSTED_ADAPTER_TOKEN`, fail-closed `403`) is not a public G01/JWT authentication lifecycle. `farm`/`plot` select scope partitions only, not tenant authorization.
- A4 Flutter remains `STATIC_INVENTORY_ONLY`.

## Reproducible runtime & conformance commands

- Re-run bounded runtime probe: see `conformance/CP01_RUNTIME_REPRODUCTION.md` (`conformance/cp01_runtime_probe.py`).
- Re-run static & negative conformance validation:
  - `python3 conformance/validate_cp01_r4.py`
  - `/tmp/agrisense-p2-cp01-r4-venv/bin/pytest conformance/test_cp01_r4_conformance.py -v`

## Acceptance & next gate

- Keep `lane_accepted=false` and `project_accepted=false`.
- Next action: `INDEPENDENT_P2_CENTRAL_CP01_FINAL_REVIEW` after Central publishes the CP01-R4 patch onto `refs/heads/parallel/p2-flutter-handoff`. Do not begin CP02 until Central completes final review.
