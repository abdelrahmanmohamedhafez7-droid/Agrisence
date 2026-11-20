# AgriSense STEP07 — GATE04 M09D

**Type:** Controlled integration preview / Windows-first acceptance. **No agronomic release.**

## What this patch actually does

- Uses the current real `services.preplanting_service.evaluate_preplanting` Rule1→Rule2 path for **only** existing provisionally active `cucumber` and `tomato` profiles; supported scenarios: `recommend_crop` and `plant_selected_crop` in `open_field` and `greenhouse`.
- Reports M09A/M09B/M09C research candidates **separately** as blocked (`score: null`, `can_recommend: false`). Open field currently has eight research candidates; greenhouse has only three tagged candidates, not eight.
- Resolves external weather independently if *both* coordinates are provided. With no coordinates, reports `location_required`. No synthetic values, crop weather scoring, or planting authorization.
- Preserves V1 API and all existing Rule1/2 implementation, climate models, original profiles, safety guards, and hardware-off state.
- Adds **development-only**, default-OFF and loopback-only `POST /api/v2/catalog/research/preplant-candidate-preview` under the existing guarded M09A catalog router.
- No image handling, ML inference, persistence, virtual commands, or physical actuation in M09D route.

**Not done by M09D:** Egypt-region/cultivar/season/source validation, eight new crop activation, certified soil/weather suitability, all six final journey integration, production multi-crop ranking, real Flutter/ESP32 integration.

## Windows (PowerShell 5.1): exactly two standalone commands

1. Put `AgriSense_STEP07_GATE04_M09D_PREPLANT_PREVIEW_PATCH.zip` in `STEP07_ACTIVE\_GATES`. Close the API server, then open PowerShell **inside** `_GATES`.
2. Paste this **single line**, press Enter; do not paste the second line until a fresh `PS ...>` prompt appears:

```powershell
Expand-Archive -LiteralPath '.\AgriSense_STEP07_GATE04_M09D_PREPLANT_PREVIEW_PATCH.zip' -DestinationPath '.\GATE04_IMPLEMENTATION\M09D_PREPLANT_PREVIEW' -ErrorAction Stop
```

3. Paste this **second standalone line**, then press Enter:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\GATE04_IMPLEMENTATION\M09D_PREPLANT_PREVIEW\RUN_M09D_WINDOWS.ps1'
```

The runner performs: prior M09C evidence + SHA-256 source review / dry-run, backed-up installation, full regression, and real-model smoke reusing the already accepted M09C→M09B→M09A→M08 chain.

Expected if the Windows baseline is unchanged: **574 passed, 1 skipped** (this is an expectation, not acceptance evidence); model smoke is only accepted if cucumber and tomato again pass and never send commands. The single existing StarletteDeprecationWarning can persist.

**If installation passes but testing fails, do NOT rerun the installer or the entire runner.** Send the error and evidence. Explicit rollback script is provided for reviewed recovery, not automatic execution.

## Evidence to return

Both generated under `_GATES\GATE04_IMPLEMENTATION\M09D_PREPLANT_PREVIEW`:
- `GATE04_M09D_WINDOWS_EVIDENCE.json`
- `GATE04_M09D_REAL_MODELS_WINDOWS_EVIDENCE.json`

Include the last PowerShell lines.

## Example (development-only, no network request if coordinates omitted)

Endpoint `POST /api/v2/catalog/research/preplant-candidate-preview`, with `AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW=1` only in a **local** development session:

```json
{
  "environment": "open_field",
  "scenario": "recommend_crop",
  "soil": {"measurements": {"ph": 6.3, "ec": 1250, "soil_moisture": 42}},
  "growing_medium": "mineral_soil"
}
```

Returned legacy Rule2 evaluation results are **provisional**, research candidates are **blocked**, `combined_suitability_score` is `null`, and `planting_clearance.authorized` remains `false`.

## Next phase

Review Egyptian region/season/cultivar and measurement-specific sources; implement testable evidence review + safe lifecycle promotion without silently importing EcoCrop global/annual values. Then continue unified multi-rule history, simulation feedback, component lifecycle, Gate05–Gate07/Step08 acceptance.
