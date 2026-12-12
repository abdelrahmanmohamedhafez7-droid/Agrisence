# P2 CP02B-R3 Recovery / Continuation

## Resume point

- **Checkpoint:** `P2_CP02B_R3_INTEGRATION_QUALIFICATION` on working branch `arena/39c0fe61-agrisence` (local, uncommitted, not published).
- **Entry:** `5c46450ba0bf8eeb2be87c9fb216b6837c97928c` (tree `77faef3e1e833290aa2f4903079ce35e4382cec2`, parent `c04f15199d686a84aeee0f3156414254b35afdcf`).
- **Pinned backend base:** `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` (tree `2857740bc8733b6db5336f855138c854a476c451`).
- **Entry evidence:** `evidence/cp02b-r3/integration-examples.json`, `evidence/cp02b-r3/qualification.json`, `evidence/cp02b-r3/historical-campaigns.json`.
- **Delta since entry:** `evidence/cp02b-r3/transfer-inventory.json`; package integrity `manifests/artifact-manifest.json`.

## Reproducible commands (run from this directory)

Environment: Python 3.10+ with `jsonschema` 4.25.1 and `pytest` 8.4.2. The measurements in this checkpoint were taken with a virtualenv interpreter that has both installed; a bare system `python3` without `jsonschema` cannot run the validator. No Dart or Flutter toolchain is needed or used — every Dart snippet is illustrative and is labelled as not compiled. No network egress is required; the mock binds loopback only.

```bash
python3 conformance/validate_cp02b_r3.py                 # 20 controls + 12 negative controls -> R3_QUALIFIED
python3 conformance/validate_cp02b_r3.py --json evidence/cp02b-r3/qualification.json
python3 -m pytest conformance/test_cp02b_r3.py -q        # 6 tests, drives the validator's CLI
python3 conformance/export_integration_examples.py       # re-executes the mock and rewrites the example pack
python3 conformance/run_historical_campaigns.py          # evidence integrity + the two off-tree re-executions
python3 conformance/package_cp02b_r3.py                  # rebuilds the transfer inventory and the manifest
python3 conformance/package_cp02b_r3.py --check          # verifies both records are current
```

If the example pack is regenerated, `package_cp02b_r3.py` must run afterwards: the manifest covers the pack bytes. The mock is started for manual work with `python3 mock/server.py --port 8765` (loopback only; `--mode {both,replay,scenario}`).

## Facts to preserve

- All `57` current routes stay `ui_exposure_eligible_for_production=false` (`0/57`); `25` are consumer-eligible for Flutter (`17` read, `8` mutation), `32` are excluded. No administrative or engineering route may reach a farmer surface.
- `G02-PUMP-INTENT-V1` carries `authorized_volume` as a measurement and **no** delivered-water quantity. `reserved_ml`/`delivered_ml`/`uncertain_ml` exist only on the mock's scenario-only operation record. Window operations carry `water.state = NOT_APPLICABLE`.
- The `18` unresolved bindings stay `UNRESOLVED_FAIL_CLOSED` and render `UNAVAILABLE`; the `27` contracts, `128` proposed schemas, `263` proposed fixtures and `112` bindings were not edited in R3.
- The mock scope correction (`addressed_scope`) is the only source change R3 made outside the documents, and it post-dates the R2B evidence tag; R2B evidence was not rewritten.
- Five historical validators fail against the working tree by design of their own assertions (whole-package artifact set, repository-wide git provenance). That is recorded in `evidence/cp02b-r3/historical-campaigns.json`; do not "fix" history to make them pass.
- There is no live→mock fallback, no staging host, no credential in the package, and no production approval. Hardware remains uncommissioned.

## Acceptance & next gate

- Keep `lane_accepted=false`, `project_accepted=false`, `external_team_released=false`, `merge_performed=false`.
- Next action: `INDEPENDENT_P2_CENTRAL_CP02B_R3_REVIEW`. Nothing in R3 is accepted until Central reviews it; CP03 handoff and CP04 acceptance are explicitly not declared.

## Earlier recovery points (historical, unchanged)

- CP01: `89832b6a0c685fc0198ac3f81f751c877b470bd2`; CP01-R4: `28b9fabcc47a5a9cc627799a7107b39a89ba6f87`.
- CP02A: `28b9fabcc47a5a9cc627799a7107b39a89ba6f87`, execution branch `arena/3d1e2a32-agrisence`.
- CP02B partial: `fe8b222f6380639bd9d179203273b6d5aa5d47ed`; R1A field qualification: `82ea7df529cdcadc9f05894243866b8c24ead3f9`; R1B package: `82ea7df529cdcadc9f05894243866b8c24ead3f9`.
- R2 conformance: `bf6bd0807774c9263e3a6aa161b09cc89897ede7`; R2A fixture reproduction: `c6c0a45a31bf609d3f670be6f29b6f134c14d1f1`; R2B journeys and lifecycles: `c04f15199d686a84aeee0f3156414254b35afdcf`.
- Their evidence directories remain byte-identical to their own entries and are verified by `conformance/run_historical_campaigns.py`.
