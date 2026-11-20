# AgriSense Backend — Stable API Contract v1

Base path: `/api/v1`. Swagger/OpenAPI: `/docs` and `/openapi.json`. All request/response examples are exploratory, **not crop measurements or validated disease predictions**.

## Global routing

`crop_type`: exactly `cucumber` or `tomato`. The server chooses active model version using `model_registry.json` (`active`), not based on image content. `model_version` can optionally pin a previously registered version in a disease request.

## Photo prediction: `POST /api/v1/disease/predict`

`multipart/form-data`:
- `crop_type`: required `cucumber` / `tomato`.
- `file`: required JPEG/PNG file.
- `stage`: optional string (`vegetative`, `fruiting`, etc.), passed as context.
- `setting`: `greenhouse` or `open_field`, default `greenhouse`.
- `model_version`: optional registered key (`v1`, later `v2`).

Returns:

```json
{
  "prediction": {
    "crop_type": "cucumber",
    "predicted_class": "Downy_Mildew",
    "raw_predicted_class": "Downy_Mildew",
    "rule_label": "downy_mildew",
    "confidence": 0.92,
    "status": "classified",
    "raw_status": "accepted",
    "model_version": "cucumber-model-v1.0.0"
  },
  "image_validation": {
    "valid": true,
    "original_width": 1400,
    "original_height": 900,
    "oriented_width": 1400,
    "oriented_height": 900,
    "format": "JPEG",
    "warnings": []
  },
  "rule_5": {
    "rule": "5_disease",
    "status": "suitable_per_available",
    "details": {
      "guidance_status": "provisional_unreviewed",
      "automatic_treatment": false
    }
  }
}
```

`confidence` unified **0..1**: cucumber original sends 0..100 → normalized once; tomato already sends probability. Class string remains original in `predicted_class`, so rule keys have separate `rule_label` without changing checkpoint meaning. `status` is `classified` or `inconclusive`. `rule_5.details.guidance_status` is one of: `provisional_unreviewed`, `not_mapped`, `inconclusive`, `no_classification`, `available` (only after actually reviewed), or `requires_expert_review`. `rule_5.status` is the **original Rule 5** status; don't interpret its `suitable_per_available` as professional sign-off.

HTTP statuses: 200 processed, including unmapped guidance; 422 unsupported crop/version or invalid/corrupted image; 415 unsupported media type; 503 missing model dependency/weights or model inference error. No fallback from YOLO to classifier-only.

## Photography: `GET /api/v1/image-guidance/{crop_type}`

Provides crop-specific internal tensor preprocessing plus proposed capture guidelines. The user should **not** pre-crop to 224x224 on their phone; original pixels go to the backend. Validation checks file decoding and minimal dimensions **not true disease validity**.

## Rules: `POST /api/v1/rules/{1..5}/evaluate`

Request is JSON:

```json
{
  "crop_type":"tomato", "setting":"greenhouse", "stage":"vegetative",
  "now":"2026-11-11T12:01:00Z",
  "readings":{
    "air_t":{"value":27,"unit":"°C","source":"simulation","timestamp":"2026-11-11T12:00:00Z"}
  },
  "context":{}
}
```

Reading keys (`readings`): value numeric/null, unit, `timestamp` ISO timezone aware, optional `method`, optional `quality` default `ok`, and `source` one of `recorded`/`sensor`/`simulation`. `now` is timezone-aware ISO UTC/relevant offset. Stale or missing readings are handled by original rule logic (no invented zeroes). `local_datetime` optional timezone-aware string for Rule 3; default uses Africa/Cairo local time from `now`.

Rule inputs:

| Rule | Inputs | Distinct outputs |
|---|---|---|
| 1 | crop, setting, stage, `context.medium`, ph + EC readings, optional weather | conditional suitability + reasons, references, data_sources |
| 2 | crop, setting, stage, medium, pH + EC, optional nutrient readings | soil/nutrition comments, missing tests; **NPK disabled** |
| 3 | crop, stage, air_t/air_rh, optional co2/outside_t/outside_rh, optional ppfd_series/forecast/devices/lamp hours | greenhouse factors and proposed commands, climate model 3/4 **not connected** |
| 4 | greenhouse: soil_moisture + tank + thresholds + dose + **caller-owned state**; open_field: area_m2, ETo, Kc, efficiency, rain | irrigation decision/dose or advisory only, no pump activation |
| 5 | crop, setting, stage, `prediction.predicted_class`, normalized confidence 0..1, `prediction.status`, optional `readings.air_rh` | disease guidance status + source refs + provisional caveat |

See `examples/rule*.json` for exact input shapes. The Rules `Result` object has `rule`, `status`, `reasons`, `missing`, `references`, `details`, `data_sources`. Rule 3/4 details may propose actions, but **the HTTP API never calls drivers**.

## Simulation interface: `POST /api/v1/simulation/evaluate`

Body: list of up to 100 `{ "rule_number": 3, "payload": { <same JSON as rules endpoint> } }` objects. Response: `results[]`, `device_actions_executed: false`, `state_management: caller_owned`. The team maintains state, steps, elapsed time, sensor values, and interprets the proposed actions through its own simulation safety layer. The interface is stateless and does not mutate original simulations.

## Discovery

- `/health`: API process alive only. Not proof that all models load.
- `/api/v1/models`: registered active versions and classes.
- `/api/v1/guidance/coverage`: exact class mappings and missing/unreviewed references.

## Versioning promise

Client integration depends on stable JSON keys and crop selection, not `torch`/`ultralytics` internals. Adding an improved model requires registering a new version, verifying mapping/preprocessing, running the tests and explicitly switching `active` after validation. Any added class can be exposed but **does not automatically acquire an approved guidance entry**.

## Flutter Web CORS

By default no CORS origin is enabled. Set the environment variable `AGRISENSE_CORS_ORIGINS` to a comma-separated **explicit** list before server startup for Flutter Web. Mobile requests are not browser CORS requests. The package deliberately does **not** enable a wildcard or public authentication.


## Model lifecycle in V1.3 (additive response fields)

`/api/v1/models` now includes `adapter_type` and `release_status` for each model. The disease prediction object includes `model_registry_key` (e.g. `v1`), and `model_release_status`. Rule 5 details carry the same context. Existing keys are preserved. **Do not** equate `classified` or high confidence with validation success; tomato V1 is marked `validation_blocked_development_only`.

The development CLI `python -m agrisense.model_lifecycle` has `status`, `register`, `preflight` and `activate` commands. `activate` requires successful technical smoke, performs an explicit registry change, and requires API restart. These commands do NOT certify accuracy. See `MODEL_SWAP_V1_3_GUIDE_AR.md`.
