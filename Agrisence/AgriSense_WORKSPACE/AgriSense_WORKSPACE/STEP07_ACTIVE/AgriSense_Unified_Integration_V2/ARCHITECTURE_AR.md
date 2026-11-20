# AgriSense AI — Architecture & Extension Guide

## Runtime pipeline

1. Sensor/API payload ingestion.
2. Sensor Registry and Feature Mapping.
3. Canonical feature merge and source/timestamp checks.
4. Six-reading rolling buffer.
5. Data validation and training-compatible scaling.
6. Feature engineering (60 scaled raw values + 60 engineered statistics).
7. CatBoost temperature prediction and GRU humidity prediction.
8. Rule 3 greenhouse assessment and optional Rule 4 irrigation recommendation.
9. Recommendation-only controllers; no actuator execution.

## Immutable model contract

- Features and order: `Tair, Rhair, CO2air, VentLee, Ventwind, Tout, Rhout, Windsp, Rain, Iglob`.
- Six readings at five-minute intervals.
- Forecast horizon: ten minutes after the latest input reading.
- Temperature: Combined CatBoost, 120 engineered inputs.
- Humidity: GRU, input `(batch, 6, 10)`, two outputs in target-scaler order; humidity is output index 1.
- Targets: `Tair`, `Rhair`.
- Feature and target scalers must remain paired with these model artifacts.

Adding a physical sensor does not automatically add a model feature. To add a new model feature, retraining and full artifact/metadata update are required.

## Sensor modularity

- `config/sensors_registry.json`: registered sources, enabled state, source type and provided features.
- `config/feature_mapping.json`: canonical model feature to source/key/unit mapping.
- Add or replace a sensor by editing both files, then call `POST /api/v1/sensors/reload`.
- Disabling a source is allowed only while every required model feature still has at least one enabled source.
- If two active sources provide conflicting values for the same feature, ingestion is rejected rather than silently choosing one.
- Optional Rule-only sources (soil moisture, tank level, flow, PPFD) do not change the ML model's ten inputs. Rule 4/Rule 3 payloads currently arrive in the `/cycle` context.

## Data quality

- Numeric model features must be finite.
- Timestamps must be timezone-aware.
- Sampling cadence is five minutes with ±6 seconds tolerance, matching the notebook's accepted 4.9–5.1 minute sequence construction.
- A large cadence gap resets the rolling buffer, keeps the current reading as the first item of a new sequence, and returns a validation error so the client knows to restart its sequence.
- API provider timestamps, when supplied, must align with the sensor reading timestamp within 120 seconds.
- Out-of-training-range inputs are reported in prediction diagnostics and are not clipped.

## Model and source limitations

- The supplied metadata does not document training units/encoding for `VentLee`, `Ventwind`, `Windsp`, and `Rain`; verify these against the original dataset dictionary before hardware/API conversion.
- `Iglob` is expected in W/m². Lux and PPFD are not interchangeable.
- Scaler files were saved with scikit-learn 1.6.1; requirements pins that version.
- The provided GRU `.keras` archive declares Keras 3.13.2 and input `(None, 6, 10)` with two outputs. TensorFlow/Keras must be installed to execute it.
- The project archive does not include the original `AGRIDATA.xlsx` or an independent test dataset; this release does not claim a new independent evaluation.

## Safety boundary

- Rule 4 is pure decision logic and returns `pump_on=False`.
- Controllers are recommendation-only.
- No ESP32 firmware, network transport, GPIO driver, pump/window driver, persistent irrigation state, emergency stop, or physical feedback integration is included.
- Do not enable physical actuation until wiring, sensor calibration, electrical protection, flow/tank/pressure feedback, runtime limits, manual override, emergency stop, and fail-safe behavior are tested independently.

## Tests

Run `python -m pytest -q`. Tests cover API compatibility, model metadata/CatBoost/scaler artifact contract, sensor registration/mapping, source conflicts, cadence, freshness alignment, rule safety scenarios, and controller routing. GRU inference requires TensorFlow/Keras.
