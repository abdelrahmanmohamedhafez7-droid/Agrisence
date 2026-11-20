
import numpy as np
import pandas as pd

from preprocessing.portable_scaler import PortableMinMaxScaler

from config.settings import (
    MODEL_DIR,
    FEATURE_SCALER,
    TARGET_SCALER,
    SELECTED_FEATURES,
    TARGET_COLUMNS, REQUIRED_READINGS
)


class ScalerManager:

    def __init__(self):
        self.feature_scaler = None
        self.target_scaler = None

    def load_scalers(self):

        feature_path = MODEL_DIR / FEATURE_SCALER
        target_path = MODEL_DIR / TARGET_SCALER

        if not feature_path.exists():
            raise FileNotFoundError(
                f"Feature scaler not found: {feature_path}"
            )

        if not target_path.exists():
            raise FileNotFoundError(
                f"Target scaler not found: {target_path}"
            )

        self.feature_scaler = PortableMinMaxScaler(feature_path)
        self.target_scaler = PortableMinMaxScaler(target_path)

        if self.feature_scaler.n_features_in_ != len(SELECTED_FEATURES):
            raise ValueError(
                f"Feature scaler must accept {len(SELECTED_FEATURES)} features."
            )

        if self.target_scaler.n_features_in_ != len(TARGET_COLUMNS):
            raise ValueError(
                f"Target scaler must accept {len(TARGET_COLUMNS)} targets."
            )

        if hasattr(self.feature_scaler, "feature_names_in_"):
            if list(self.feature_scaler.feature_names_in_) != SELECTED_FEATURES:
                raise ValueError("Feature scaler column order mismatch.")

        if hasattr(self.target_scaler, "feature_names_in_"):
            if list(self.target_scaler.feature_names_in_) != TARGET_COLUMNS:
                raise ValueError("Target scaler column order mismatch.")

    def _check_loaded(self):

        if self.feature_scaler is None or self.target_scaler is None:
            raise RuntimeError("Scalers have not been loaded.")

    def range_diagnostics(self, data):
        """Report inputs outside the training scaler range; never clip them."""
        self._check_loaded()
        values = np.asarray(data, dtype=np.float64)
        if values.shape != (REQUIRED_READINGS, len(SELECTED_FEATURES)):
            raise ValueError(
                f"Expected shape ({REQUIRED_READINGS}, {len(SELECTED_FEATURES)}), got {values.shape}"
            )
        if not np.isfinite(values).all():
            raise ValueError("Input contains NaN or Infinity.")
        minima = np.asarray(self.feature_scaler.data_min_, dtype=np.float64)
        maxima = np.asarray(self.feature_scaler.data_max_, dtype=np.float64)
        warnings = {}
        for index, feature in enumerate(SELECTED_FEATURES):
            observed_min = float(np.min(values[:, index]))
            observed_max = float(np.max(values[:, index]))
            if observed_min < minima[index] or observed_max > maxima[index]:
                warnings[feature] = {
                    "training_min": float(minima[index]),
                    "training_max": float(maxima[index]),
                    "observed_min": observed_min,
                    "observed_max": observed_max,
                    "action": "input_preserved_no_clipping",
                }
        return {
            "out_of_training_range": warnings,
            "has_distribution_shift_warning": bool(warnings),
        }

    def transform_features(self, data):

        self._check_loaded()

        data = np.asarray(data, dtype=np.float64)

        if data.shape != (REQUIRED_READINGS, len(SELECTED_FEATURES)):
            raise ValueError(
                f"Expected input shape ({REQUIRED_READINGS}, {len(SELECTED_FEATURES)}), got {data.shape}"
            )

        if not np.isfinite(data).all():
            raise ValueError("Input contains NaN or Infinity.")

        data_frame = pd.DataFrame(
            data,
            columns=SELECTED_FEATURES
        )

        return self.feature_scaler.transform(data_frame)

    def inverse_temperature(self, predictions):

        self._check_loaded()

        values = np.asarray(predictions, dtype=np.float64).reshape(-1)

        if not np.isfinite(values).all():
            raise ValueError("Temperature predictions are invalid.")

        # Same inverse_one_target logic used in the original Notebook.
        temp = np.zeros((len(values), 2))
        temp[:, 0] = values

        if hasattr(self.target_scaler, "feature_names_in_"):
            temp = pd.DataFrame(
                temp,
                columns=TARGET_COLUMNS
            )

        return self.target_scaler.inverse_transform(temp)[:, 0]

    def inverse_humidity(self, gru_predictions):

        self._check_loaded()

        predictions = np.asarray(
            gru_predictions,
            dtype=np.float64
        )

        if predictions.ndim == 1:
            predictions = predictions.reshape(1, -1)

        if predictions.ndim != 2 or predictions.shape[1] != 2:
            raise ValueError(
                "GRU predictions must have shape (batch_size, 2)."
            )

        if not np.isfinite(predictions).all():
            raise ValueError("GRU predictions contain invalid values.")

        if hasattr(self.target_scaler, "feature_names_in_"):
            predictions = pd.DataFrame(
                predictions,
                columns=TARGET_COLUMNS
            )

        real_predictions = self.target_scaler.inverse_transform(
            predictions
        )

        # Use humidity output only (index 1).
        return real_predictions[:, 1]
