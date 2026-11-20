# Release Notes — AgriSense AI V1.2.3_FINAL

## Fixes
- Physical/sanity boundaries added for the ten model inputs.
- Portable JSON scalers replace scikit-learn pickle scalers.
- Cucumber models moved from joblib/pickle to native LightGBM text, XGBoost JSON and portable ExtraTrees NPZ.
- Removed LightGBM feature-name warnings and legacy XGBoost pickle loading.
- Added controlled XGBoost Booster cleanup at process shutdown.
- Rebuilt the SHA256 manifest for the final release tree.

## Model decision
CatBoost Tair failed to beat persistence on the historical Test split (CatBoost MAE/RMSE 0.39094/0.59282; Persistence 0.32383/0.48311). Tomato `Predicted_Tair` therefore uses persistence fallback by default. The CatBoost output remains available as `Predicted_Tair_CatBoost` for diagnostics. Do not switch the policy back without a new chronological evaluation.

## Not marked as solved by assumption
- Crop Profiles and irrigation thresholds remain unverified; Rule 3 is advisory and Rule 4 blocks unverified irrigation.
- TensorFlow GRU runtime could not be run in the offline build environment.
- Hardware, sensor calibration and field tests remain outside this software release.
