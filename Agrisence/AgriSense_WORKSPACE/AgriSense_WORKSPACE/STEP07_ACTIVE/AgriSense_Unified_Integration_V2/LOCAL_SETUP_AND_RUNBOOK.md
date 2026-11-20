# AgriSense AI — Local Setup and Runbook (Gate05)

Date: 2026-11-20 · Path: V2 unified integration

## 1. Requirements

- Python 3.11.2 (or newer 3.11+)
- Linux or Windows (use `.venv` with `uv` / `venv`)
- ~2 GB disk (models are small, no large ML weights required for non-disease
  workflows; cucumber/tomato disease model weights are already in-tree)

## 2. First-time setup

```bash
cd /home/user/Agrisence
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt    # if present; otherwise latest FastAPI/uvicorn/pydantic/onnx/numpy
```

Expected top-level repo files: `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/`

## 3. Start the API (development)

```bash
cd /home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
/home/user/Agrisence/.venv/bin/python -m uvicorn api.app:app --host 0.0.0.0 --port 8000
```

- `http://127.0.0.1:8000/docs` — interactive Swagger UI
- `http://127.0.0.1:8000/api/v1/health` — liveness

## 4. Run the tests

```bash
cd /home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
/home/user/Agrisence/.venv/bin/python -m pytest tests tests_disease -q
```

Expected: **394 passed, 1 warning (~9s).**

## 5. Example: open-field recommend_crop

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/workflow/evaluate \
  -H 'Content-Type: application/json' \
  -d '{
    "environment":"open_field",
    "scenario":"recommend_crop",
    "soil":{"measurements":{"ph":6.2,"ec":1200,"soil_moisture":30,"soil_temperature":20},"npk_mode":"device_reported_unverified"},
    "measurement_methods":{"ph":"soil_water_1:2","ec":"saturated_paste"},
    "weather":{"air_temperature_c":28}
  }' | python3 -m json.tool
```

Look at: `weather_scored` (true for open_field with weather),
`actual_crop_recommendations` (top 5 advisory picks),
`planting_clearance.authorized` (always false).

## 6. Example: greenhouse plant_selected_crop (advisory)

Include `greenhouse_observations` with explicit `stage`/`period` plus
`air_temperature`/`air_humidity`/`co2_ppm`/`dli_mol`. External weather is
advisory only for greenhouse; internal readings remain authoritative.

## 7. Rule 2 administration

```bash
# Status (active component per rule)
/home/user/Agrisence/.venv/bin/python -m services.core_component_registry status

# Preflight / register / activate (requires review; never silently)
/home/user/Agrisence/.venv/bin/python -m services.core_component_registry preflight --component rule2 --key team_v1_2_4
/home/user/Agrisence/.venv/bin/python -m services.core_component_registry preflight --component rule2 --key rule2_comprehensive_v2
```

Rollback available: `python -m services.core_component_registry rollback --component rule2`
(restores the team builtin; requires an API restart).

## 8. Irrigation note

The peat_perlite/capacitive_calibrated threshold is `provisional_unverified`.
Rule 4 returns `blocked_unverified_threshold` by design; this is intentional.
No irrigation is executed until a local agronomist-verified threshold is recorded.
Do not treat the current output as permission to water.

## 9. Troubleshooting

- 422 on unknown crop: expected; the crop is not in the catalog.
- `Needs adjustment` (status) in ranked_crops: criteria out of target band;
  rule2 does not authorize planting.
- `Weather scored: False` for greenhouse: expected; external weather is advisory
  and is not substituted for internal readings.
- `partial_assessment`: some applicable criteria are missing; the complete score
  is intentionally null.
