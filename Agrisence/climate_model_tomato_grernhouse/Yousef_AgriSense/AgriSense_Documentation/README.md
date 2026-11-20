# AgriSense AI — Greenhouse Forecasting Models

AgriSense AI currently forecasts indoor greenhouse temperature (`Tair`) and relative humidity (`Rhair`) from six recent sensor readings.

## Selected models

| Output | Model | Validation MAE | Validation RMSE | Validation R² |
|---|---|---:|---:|---:|
| Tair | Combined CatBoost (120 features) | 0.2713 °C | 0.3725 °C | 0.98700 |
| Rhair | GRU (output index 1) | 1.20039 percentage points | 1.80052 | 0.98120 |

These are development/validation metrics. The validation set was used for model selection and is not an untouched final test set.

## Input contract

The model requires six chronological readings sampled every five minutes. Each row must contain these ten variables in exactly this order:

```text
Tair, Rhair, CO2air, VentLee, Ventwind,
Tout, Rhout, Windsp, Rain, Iglob
```

Input shape: `(6, 10)`.

The target is ten minutes after the sixth/latest reading. The sequence builder skips the `t+5` observation and predicts `t+10`.

Pass raw values in original units. Do not normalize the readings yourself; the saved feature scaler is applied by the inference pipeline.

## Package contents

Keep all five files together:

```text
AgriSense_Models/
├── catboost_tair.cbm
├── gru_model.keras
├── feature_scaler.pkl
├── target_scaler.pkl
└── metadata.json
```

- `catboost_tair.cbm`: selected Combined CatBoost temperature model.
- `gru_model.keras`: GRU model; selected humidity forecast is output index 1.
- `feature_scaler.pkl`: fitted MinMaxScaler for the ten input features.
- `target_scaler.pkl`: fitted MinMaxScaler for target order `[Tair, Rhair]`.
- `metadata.json`: feature order, engineered feature order, target order, input window and forecast horizon.

See `MODEL_DEVELOPMENT.md` for the complete technical handover, preprocessing details, experiments, results, inference contract and limitations.

## Setup

A practical deployment baseline is Python 3.11. TensorFlow wheel availability depends on OS and Python version. The development notebook used TensorFlow 2.21.0 in Colab; exact versions for every training dependency were not recorded.

### Windows CMD

```bat
py -3.11 -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### macOS / Linux

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## Load the saved artifacts

Run from the directory containing the five model files:

```python
import json
import joblib
from catboost import CatBoostRegressor
from tensorflow import keras

tair_model = CatBoostRegressor()
tair_model.load_model("catboost_tair.cbm")

gru_model = keras.models.load_model("gru_model.keras")

feature_scaler = joblib.load("feature_scaler.pkl")
target_scaler = joblib.load("target_scaler.pkl")

with open("metadata.json", "r", encoding="utf-8") as f:
    metadata = json.load(f)

print(metadata["selected_features"])
print(metadata["target_columns"])
print(gru_model.input_shape, gru_model.output_shape)
```

This is an artifact-loading example, not a complete prediction function. Correct inference must recreate CatBoost's 120 inputs exactly: 60 flattened scaled readings followed by 60 engineered statistics in `metadata["engineered_features"]` order. The GRU receives the scaled `(1,6,10)` sequence; select output index 1 for Rhair. Refer to Section 10 of `MODEL_DEVELOPMENT.md`.

## Required inference behavior

1. Validate `(6,10)` shape and finite values.
2. Verify readings are chronological and five minutes apart.
3. Apply the saved `feature_scaler`.
4. Predict Tair with Combined CatBoost using the exact 120-feature representation.
5. Predict Rhair with GRU and select output index 1.
6. Inverse-transform outputs into physical units.
7. Provide current readings, predictions, timestamps and validity status to the Rules layer.

Expected result keys:

```python
{
    "Current_Tair": ...,
    "Current_Rhair": ...,
    "Predicted_Tair": ...,
    "Predicted_Rhair": ...
}
```

## Integration cautions

- Do not change feature order or engineered-feature calculations.
- Do not refit scalers on live data.
- Do not pass already-scaled values to an inference function that scales internally.
- Do not invoke prediction with fewer/more than six readings.
- Treat predictions as forecasts, not measured sensor values.
- Handle missing, stale, invalid and irregular sensor readings before inference.
- Keep actuator safety limits, interlocks and manual override independent of model predictions.
- Regression-test standalone inference against notebook outputs before connecting the Rules engine.

## Current status

**Completed:** data preparation, sequence construction, model experiments, model selection, artifact saving and initial inference consistency checks.

**Remaining:** clean-environment package verification, standalone inference regression tests, live sensor-window handling, Rules integration, hardware safety validation and evaluation on new unseen greenhouse data.
