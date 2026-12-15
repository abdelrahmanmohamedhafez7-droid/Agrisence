# Scientific, model and rule inventory — source-derived, bounded claims

**Baseline:** source identities and blobs are in `ARCHITECTURE_SOURCE_REGISTER.json`; the exact CP03-accepted baseline is `629ea02f6af32b5ebeeaf288c84c258a7fed4a95`. Registry presence and software tests do not establish scientific validity, local agronomic suitability, regulatory approval or field performance. No real-model inference, field trial or physical sensor measurement was performed for CP04.

## Rule and component registry

`config/core_component_registry.json` declares `rule1`, `rule2`, `rule3`, and `rule4` active entries. Local artifacts and entrypoints:

| ID | Source artifact / entrypoint | Registry status and limit |
|---|---|---|
| Rule 1 | `rules/rule1_soil_analysis.py` · `analyze_soil` | `team_handoff_research_not_approved`; source/software status only |
| Rule 2 | `rules/rule2_crop_suitability.py` · `evaluate_crops` | `team_handoff_research_not_approved`; coverage/missing-evidence outputs are not success probability |
| Rule 3 | `rules/rule3_dynamic.py` · `assess_greenhouse` | `team_handoff_research_not_approved`; only in applicable greenhouse monitoring graph branch |
| Rule 4 | `rules/rule4_dynamic.py` · `greenhouse_irrigation_decision` | `team_handoff_research_not_approved`; advisory/software simulation only; not confirmation of water delivery |
| Rule 5 | `agrisense/rule5_guidance.py`, invoked by image disease route | Advisory evidence-guidance path. Model prediction is not a clinical/agronomic disease diagnosis, chemical recommendation, treatment prescription or physical effect. |

`agrisense/component_registry.py` provides registry/evaluation logic and `agrisense/component_lifecycle.py` lifecycle transition checks. The component manifest contains candidate versions and SHA-256 metadata (see source file and `ARCHITECTURE_SOURCE_REGISTER.json`). It does not turn a `team_handoff_research_not_approved` component into an approved release. P8 CP04 did not replace or activate a component.

## Model inventory

Two distinct registries must not be conflated:

1. **Climate prediction routing:** `config/crop_models.json` currently enables tomato (`models.prediction_pipeline:PredictionPipeline`, `catboost_gru`) and cucumber (`models.cucumber_prediction_pipeline:CucumberPredictionPipeline`, `lightgbm_xgboost_extra_trees`), with ten-minute forecast horizon in configuration. These are explicit source/config claims. CP04 did not instantiate either pipeline, verify weight artifacts or produce an inference result. Unknown crop and missing pipeline reject; no fallback is claimed.
2. **Disease classifiers:** root `model_registry.json` declares active `v1` for cucumber and tomato. `agrisense/registry.py` validates declared classes, confidence unit, artifact path/checksum metadata and active version. `agrisense/adapters.py` resolves adapter type; runtime real inference and installed artifact availability were not executed here. The HTTP image endpoint has image size/pixel/type validation; there is no claim that upload equals a durable independent camera capture receipt.

The climate model outputs and disease class scores have different contracts. A configured horizon, class label or confidence score is not a calibrated yield, probability of crop success or ground-truth diagnosis. Preprocessing, feature compatibility, missingness, class order, scaler and weights must be pinned and tested with the actual artifact before release.

## Sensor, method and unit guardrails

`iot/f04_main_node.py`, `iot/f01_contracts.py`, `config/sensors_registry.json`, and the Dec 11 Central handoff provide the bounded source basis. Preserve the actual feature/method metadata; do not synthesize scientific quantities:

| Input/source | Honest representation | Explicitly not supported by raw field alone |
|---|---|---|
| MQ135 | raw gas-response/ADC field; require approved calibration and quality evidence | calibrated CO₂ ppm |
| BH1750 | illuminance in lux | PPFD or solar irradiance; conversion requires an approved exact method/source label |
| Two tank float switches | discrete states at two heights, plus unknown/contradictory states | continuous tank percentage or interpolated volume |
| YF-S401 pulse counter | flow pulse count | delivered water volume or pump-flow confirmation without calibration, time interval and independent validated measurement |
| Pump transport ACK | command acknowledgment at a protocol boundary | water flowing or dose delivered |
| Window requested angle | intent/requested setpoint | measured window position or confirmed movement |
| Offline, missing heartbeat or stale status | last known evidence with age; current state unknown | confirmed stopped, safe, closed or healthy |
| Camera capture/upload | bounded image bytes and capture/upload metadata | evidence that the physical scene is calibrated, a durable capture receipt exists, or diagnosis is correct |

F01 parsing remains strict: raw UTF-8 JSON, canonical identity and content-digest rules; reject duplicate JSON object keys, non-finite numbers, unsafe integers and invalid UTF-8 rather than coercing. Preserve the accepted protocol-specific JPEG limits: F01 v2 image content ≤15 MiB; `agrisense/images.py` upload guard ≤15 MiB, ≤20,000,000 pixels and minimum side ≥96 pixels. These are contract/engineering limits, not camera inference guarantees. Never force the source image to 224×224 merely because a classifier tensor is 224×224.

## Workflow availability boundaries

Six source graph plans are `open_field` × (`plant_selected_crop`, `recommend_crop`, `monitor_existing_crop`) and `greenhouse` × the same three. Rule 1/2 support the pre-planting decision paths. Greenhouse monitoring includes the climate/Rule 3 branch and a separate optional Rule 4 branch; uploaded-image disease guidance is optional. Unsupported crop/model, missing/invalid readings, stale/unavailable inputs and optional-branch failures must be represented as unavailable/degraded rather than fabricated zeros or hidden fallback. This is source-level workflow design, not evidence that all six journeys have been integrated with the clients or tested end-to-end.

## Evidence status

- Registry/source static review: `SOURCE_INSPECTED`.
- Historical P2/P3/P4 acceptance: `HISTORICALLY_DEMONSTRATED`, bounded per `INTERFACE_REGISTER.md` and pinned inventory.
- Synthetic-only test claims: cite the corresponding test result and fixture scope; none are asserted as new execution in this inventory.
- Real model weights, exact dependency runtime, field calibration, clinical/agronomic validation and hardware inference: `NOT_EXECUTED` / `NOT_QUALIFIED` for CP04.
