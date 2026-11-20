
import numpy as np

from config.settings import SELECTED_FEATURES, REQUIRED_READINGS, READING_INTERVAL_MINUTES


class FeatureEngineering:

    STATISTICS = [
        "mean",
        "std",
        "min",
        "max",
        "change",
        "rate"
    ]

    def transform(self, scaled_matrix: np.ndarray) -> np.ndarray:

        data = np.asarray(scaled_matrix, dtype=np.float64)

        expected_shape = (REQUIRED_READINGS, len(SELECTED_FEATURES))

        if data.shape != expected_shape:
            raise ValueError(
                f"Expected shape {expected_shape}, got {data.shape}"
            )

        if not np.isfinite(data).all():
            raise ValueError("Input contains NaN or Infinity.")

        engineered_features = []

        for feature_index in range(len(SELECTED_FEATURES)):

            values = data[:, feature_index]

            mean = np.mean(values)
            std = np.std(values)
            minimum = np.min(values)
            maximum = np.max(values)

            change = values[-1] - values[0]
            rate = change / ((REQUIRED_READINGS - 1) * READING_INTERVAL_MINUTES)

            engineered_features.extend([
                mean,
                std,
                minimum,
                maximum,
                change,
                rate
            ])

        return np.array(engineered_features, dtype=np.float64)
