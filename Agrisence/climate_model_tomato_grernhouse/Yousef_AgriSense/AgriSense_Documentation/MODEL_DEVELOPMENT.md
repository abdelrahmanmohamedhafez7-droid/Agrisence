# AgriSense AI — Model Development & Technical Handover

## 1. Purpose and scope

This is the technical handover for the greenhouse forecasting-model work completed so far. It records the data, preprocessing, sequence design, experiments, selected models, saved artifacts, inference contract, validation results, limitations, and next integration tasks.

This document does **not** claim that the full greenhouse control system or Rules engine has already been integrated or validated.

## 2. Forecasting objective

Input: six chronological greenhouse readings, sampled every five minutes, with ten variables per reading.

Outputs:
- `Tair`: indoor air temperature.
- `Rhair`: indoor relative humidity.

The target is ten minutes after the sixth/latest input reading. The sequence builder deliberately skips the observation at `t+5` and predicts the target at `t+10`.

| Position | Relative time |
|---|---:|
| Input 1 | t − 25 min |
| Input 2 | t − 20 min |
| Input 3 | t − 15 min |
| Input 4 | t − 10 min |
| Input 5 | t − 5 min |
| Input 6 | t |
| Skipped observation | t + 5 min |
| Prediction target | t + 10 min |

Expected input shape: `(6, 10)`. Rows are chronological readings and columns must use the exact order below.

## 3. Dataset and selected variables

The development source was `AGRIDATA.xlsx` with approximately 47,809 rows, covering 2019-12-16 through 2020-05-30. Retain the original dataset and its source ReadMe for provenance.

Exact input order:

```python
selected_features = [
    "Tair", "Rhair", "CO2air",
    "VentLee", "Ventwind",
    "Tout", "Rhout", "Windsp",
    "Rain", "Iglob"
]
target_columns = ["Tair", "Rhair"]
```

| Variable | Meaning / unit |
|---|---|
| `Tair` | Indoor air temperature, °C |
| `Rhair` | Indoor relative humidity, % |
| `CO2air` | Indoor CO₂ concentration, ppm |
| `VentLee` | Lee-side ventilation, % |
| `Ventwind` | Wind-side ventilation, % |
| `Tout` | Outdoor temperature, °C |
| `Rhout` | Outdoor relative humidity, % |
| `Windsp` | Wind speed (dataset unit) |
| `Rain` | Rain indicator, 0/1 |
| `Iglob` | Global solar radiation, W/m² |

## 4. Data cleaning

Recorded cleaning actions:

- Removed 71 rows where all measurements were empty.
- Converted negative `Rhair` values to missing.
- Converted negative `CO2air` values to missing.
- Marked suspicious `Tair` readings at original indices 13203, 13204, and 13205 (5.4, -1.0, 0.5) as missing.
- Marked `Rhair=7.7` at original index 13388 as missing.
- Retained negative `Tout` because below-zero outdoor temperature is plausible.
- Retained high `Iglob` readings after checking their coherence.
- Treated `Rain` as binary 0/1.
- Remaining missing values after cleaning: 3 in `Tair`, 4 in `Rhair`, 2 in `CO2air`.

Timestamp conversion used the Excel serial-date convention:

```python
df_clean["Timestamp"] = pd.to_datetime(
    df_clean["%time"], unit="D", origin="1899-12-30"
)
```

### Gap handling

Sequences were prevented from crossing timestamp gaps greater than 5.1 minutes by using `Segment_ID`. Adjacent inputs were checked for 4.9–5.1 minute spacing; the target offset and finite input/target values were also checked.

Reported segment sizes:

```text
20551, 8, 2, 11, 1, 17, 9344, 330, 17474
```

## 5. Chronological split and sequence shapes

The split was chronological by target timestamp, not random:

| Split | Target rows | Period |
|---|---:|---|
| Train | 33,417 | Through 2020-04-10 06:29:59.712 |
| Validation | 7,161 | 2020-04-10 06:35 through 2020-05-05 03:15 |
| Test | 7,160 | 2020-05-05 03:20 through 2020-05-29 23:55 |

`feature_scaler` and `target_scaler` were fitted on Training only. Validation and Test were transformed using those fitted scalers. Transformed values were not clipped to [0,1].

Sequence arrays:

| Array | Shape |
|---|---|
| `X_train` | `(33332, 6, 10)` |
| `y_train` | `(33332, 2)` |
| `X_val` | `(7161, 6, 10)` |
| `y_val` | `(7161, 2)` |
| `X_test` | `(7160, 6, 10)` |
| `y_test` | `(7160, 2)` |

For conventional ML, each `(6,10)` sequence was flattened in timestep-major order to 60 values:
`X_train_ml=(33332,60)`, `X_val_ml=(7161,60)`, `X_test_ml=(7160,60)`.

## 6. Scaling

Two fitted MinMaxScaler objects are required:

- `feature_scaler`: ten input features.
- `target_scaler`: target order `[Tair, Rhair]`.

Reported `feature_scaler.data_min_`:

```text
[5.7, 31.5, 283, 0, 0, -0.2, 10.100003, 0, 0, 0]
```

Reported `feature_scaler.data_max_`:

```text
[34.3, 99.2, 1224, 100, 96, 24.1, 99.7, 21.8999999, 1, 764]
```

Reported target ranges:
- `target_scaler.data_min_ = [5.7, 31.5]`
- `target_scaler.data_max_ = [34.3, 99.2]`

Never fit new scalers at inference time. Load the saved scalers. The public inference interface must receive raw values in original units, not pre-scaled values.

## 7. Model experiments

### 7.1 Deep learning

Architectures tested:

- LSTM: Input `(6,10)` → LSTM(64) → Dropout(0.2) → Dense(32, ReLU) → Dense(2).
- GRU: Input `(6,10)` → GRU(64) → Dropout(0.2) → Dense(32, ReLU) → Dense(2).
- CNN-LSTM: Conv1D(64, kernel 2, ReLU, same padding) → MaxPool1D(2) → LSTM(64) → Dropout(0.2) → Dense(32, ReLU) → Dense(2).

Recorded training setup: Adam learning rate 0.001, batch size 64, up to 50 epochs, early stopping patience 7, ReduceLROnPlateau and best-model checkpointing.

Validation metrics are inverse-transformed to physical units:

| Model | Target | MAE | RMSE | R² |
|---|---|---:|---:|---:|
| LSTM | Tair | 0.37056 | 0.49616 | 0.97693 |
| GRU | Tair | 0.31014 | 0.41934 | 0.98352 |
| CNN-LSTM | Tair | 0.38456 | 0.49825 | 0.97674 |
| LSTM | Rhair | 1.64389 | 2.18503 | 0.97232 |
| GRU | Rhair | 1.20039 | 1.80052 | 0.98120 |
| CNN-LSTM | Rhair | 1.30982 | 1.93757 | 0.97823 |

Saved GRU input shape: `(None, 6, 10)`. Output shape: `(None, 2)`, in target order `[Tair, Rhair]`.

### 7.2 Traditional ML

| Model | Target | MAE | RMSE | R² |
|---|---|---:|---:|---:|
| Random Forest | Tair | 0.3392 | 0.4647 | 0.97977 |
| Random Forest | Rhair | 1.4016 | 2.1488 | 0.97323 |
| XGBoost | Tair | 0.3260 | 0.4306 | 0.98263 |
| XGBoost | Rhair | 1.3549 | 2.0684 | 0.97519 |
| CatBoost, original inputs | Tair | 0.3174 | 0.4143 | 0.98392 |
| CatBoost, original inputs | Rhair | 1.3439 | 2.0201 | 0.97634 |
| SVR | Tair | 0.4039 | 0.5671 | 0.96987 |
| SVR | Rhair | 1.6518 | 2.7593 | 0.95585 |

Recorded configurations:
- Random Forest: 300 trees, `min_samples_leaf=2`, random state 42.
- XGBoost: 500 estimators, depth 5, learning rate 0.03, subsample 0.8, column subsample 0.8, squared-error objective, histogram tree method.
- CatBoost: 500 iterations, depth 6, learning rate 0.03, RMSE loss, random seed 42.
- SVR: RBF kernel, C=10, epsilon=0.01.

### 7.3 CatBoost feature engineering

For each of the ten scaled input variables, six statistics were calculated across the six readings:

1. mean
2. standard deviation
3. minimum
4. maximum
5. change = last reading − first reading
6. rate = change / 25 minutes

That creates 60 engineered features. The combined representation concatenates:
- 60 original flattened scaled readings, followed by
- 60 engineered features in the exact order used in `X_train_eng.columns`.

Validation results:

| Representation | Target | MAE | RMSE | R² |
|---|---|---:|---:|---:|
| Original 60 | Tair | 0.3174 | 0.4143 | 0.98392 |
| Engineered 60 | Tair | 0.2753 | 0.3768 | 0.98670 |
| Combined 120 | Tair | **0.2713** | **0.3725** | **0.98700** |
| Target-only 24 | Tair | 0.3117 | 0.4753 | 0.97883 |
| Original 60 | Rhair | 1.3439 | 2.0201 | 0.97634 |
| Engineered 60 | Rhair | 1.3083 | 1.9992 | 0.97683 |
| Combined 120 | Rhair | 1.2675 | 1.9277 | 0.97845 |
| Target-only 24 | Rhair | 1.2851 | 2.0128 | 0.97651 |

### 7.4 Current model selection

The current hybrid selection is:

| Output | Selected model | Validation MAE | Validation RMSE | Validation R² |
|---|---|---:|---:|---:|
| Tair | Combined CatBoost, 120 features | **0.2713 °C** | **0.3725 °C** | **0.98700** |
| Rhair | GRU, output index 1 | **1.20039 percentage points** | **1.80052** | **0.98120** |

The GRU predicts both targets, but the selected hybrid uses only its Rhair output (index 1). CatBoost is used for Tair.

## 8. Error analysis and feature importance

The validation error analysis indicated that large forecast errors tended to occur during larger short-term changes in Tair, Rhair, ventilation and solar radiation. This is an observed association, not proof of causation.

Recorded examples:
- Tair error analysis for the earlier CatBoost model: MAE 0.3174, bias +0.0855 °C, 95th percentile absolute error 0.8001 °C, maximum absolute error 2.6049 °C.
- Rhair GRU: MAE 1.2004 percentage points, bias −0.0907, 95th percentile absolute error 3.923, maximum absolute error 14.4058 percentage points.

Afternoon/evening transitions, especially around hour 18 in the examined validation period, were more difficult.

Combined CatBoost feature importance was dominated by recent target readings:
- Tair: `Tair_t6`, `Tair_min`, `Tair_t5`, `Tair_mean`.
- Rhair CatBoost experiment: `Rhair_t6`, `Rhair_t5`, `Rhair_min`.

Feature importance describes model usage, not causality.

## 9. Saved model package

The saved folder is:

```text
AgriSense_Models/
├── catboost_tair.cbm
├── gru_model.keras
├── feature_scaler.pkl
├── target_scaler.pkl
└── metadata.json
```

| File | Purpose |
|---|---|
| `catboost_tair.cbm` | Selected Combined CatBoost model for Tair |
| `gru_model.keras` | GRU model; selected Rhair forecast is output index 1 |
| `feature_scaler.pkl` | Fitted input MinMaxScaler |
| `target_scaler.pkl` | Fitted target MinMaxScaler |
| `metadata.json` | Feature order, engineered feature order, targets, window and horizon |

These files were packaged as `AgriSense_Models.zip`. Keep all five files together and preserve their names.

## 10. Inference contract

The final notebook function `predict_greenhouse(readings)` was updated to use the selected hybrid. Its expected input is a raw numeric array of shape `(6,10)`, with the exact feature order in Section 3.

Processing:
1. Validate shape and finite values.
2. Scale using the saved `feature_scaler`.
3. For Tair: flatten scaled readings to 60 values, compute the 60 engineered statistics in the saved training order, concatenate original 60 first and engineered 60 second, then predict with Combined CatBoost.
4. Inverse-transform the CatBoost Tair output using target index 0.
5. For Rhair: reshape scaled readings to `(1,6,10)`, predict with GRU, inverse-transform the two outputs using `target_scaler`, and select output index 1.
6. Return current and predicted values in original units.

Expected dictionary:

```python
{
    "Current_Tair": ...,
    "Current_Rhair": ...,
    "Predicted_Tair": ...,
    "Predicted_Rhair": ...
}
```

Predictions refer to ten minutes after the sixth input reading.

### Inference consistency test

A 100-sample comparison was performed between the function and direct model calls:

| Output | Mean absolute difference | Maximum absolute difference |
|---|---:|---:|
| Tair / CatBoost | 0.0062477 °C | 0.0599153 °C |
| Rhair / GRU | 0.00000233 | 0.00001526 |

GRU matched to floating-point precision. For CatBoost, the recreated raw and engineered feature arrays differed from stored validation features by only about `5.96e-08`, yet small prediction differences remained. Tree split-boundary sensitivity to tiny floating-point changes is a possible explanation. Regression-test this path in the standalone deployment environment; do not silently assume exact equality.

## 11. Limitations and deployment risks

1. Validation was repeatedly used for model comparison and selection. These metrics are development/validation results, not an independent final performance claim.
2. The historical Test split was examined earlier in the workflow; do not describe it as untouched without auditing its use.
3. Rapid climate changes are associated with larger errors. Rules must not treat predictions as perfect measurements.
4. The live acquisition layer must handle missing, stale, invalid and irregular sensor readings.
5. The model requires exactly six valid readings at five-minute intervals.
6. The model predicts Tair and Rhair only; it does not predict solar radiation or other variables.
7. Rules thresholds, actuator logic and hardware safety interlocks are outside this model handover and have not been validated here.
8. Do not reorder input or engineered features or change the feature calculations.
9. Exact versions for all original training dependencies were not recorded. Record and pin deployment versions after verifying the clean-environment load and prediction tests.

## 12. Next steps

1. Extract the ZIP and verify all five artifacts exist.
2. Install dependencies in a clean environment.
3. Load both models, both scalers and metadata from disk.
4. Implement standalone inference using the exact feature contract.
5. Regression-test against stored validation sequences.
6. Build a six-reading live buffer with timestamp and quality checks.
7. Connect `Predicted_Tair` and `Predicted_Rhair` to the Rules layer.
8. Keep actuator safety limits and manual override independent of model predictions.
9. Evaluate on new unseen greenhouse data and monitor drift.

## 13. Reproducibility checklist

- [ ] Keep the five artifacts together.
- [ ] Use the exact ten-feature order.
- [ ] Supply six chronological raw readings.
- [ ] Verify five-minute spacing.
- [ ] Reuse saved scalers; never fit them during inference.
- [ ] Recreate CatBoost's 120 features in the exact training order.
- [ ] Use CatBoost for Tair and GRU output index 1 for Rhair.
- [ ] Inverse-transform predictions to physical units.
- [ ] Test standalone inference against notebook outputs.
- [ ] Label existing metrics as validation/development results.
- [ ] Obtain new unseen data for independent final evaluation.
