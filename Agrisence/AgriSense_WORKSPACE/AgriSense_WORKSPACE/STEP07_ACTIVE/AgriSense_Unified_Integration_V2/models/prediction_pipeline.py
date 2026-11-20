
import numpy as np

from preprocessing.data_validator import DataValidator
from preprocessing.scaler_manager import ScalerManager
from preprocessing.feature_engineering import FeatureEngineering

from models.model_manager import ModelManager
from config.settings import REQUIRED_READINGS, SELECTED_FEATURES


class PredictionPipeline:
    """
    Complete greenhouse prediction pipeline.

    Input:
        Configured number of chronological readings, each containing the
        ordered features declared in model_config.json.

    Output:
        Current temperature and humidity.
        Predicted temperature and humidity.
    """

    def __init__(self):
        self.validator = DataValidator()
        self.scaler_manager = ScalerManager()
        self.feature_engineering = FeatureEngineering()
        self.model_manager = ModelManager()

        self.is_loaded = False

    def load_components(self):
        """Load all required models and scalers."""

        if self.is_loaded:
            return

        self.scaler_manager.load_scalers()
        self.model_manager.load_models()

        self.is_loaded = True

        print("Prediction pipeline loaded successfully.")

    def _check_loaded(self):
        if not self.is_loaded:
            raise RuntimeError(
                "Prediction pipeline is not loaded. "
                "Call load_components() first."
            )

    @staticmethod
    def select_temperature_forecast(current_tair, catboost_prediction, policy):
        if policy == "persistence_fallback":
            return float(current_tair), "persistence_fallback"
        if policy == "catboost":
            return float(catboost_prediction), "catboost"
        raise ValueError(f"Unsupported temperature deployment policy: {policy!r}")

    def predict(self, readings):
        """
        Generate temperature and humidity predictions.

        Args:
            readings: List of exactly REQUIRED_READINGS dictionaries.
                      Each dictionary must contain every configured feature.

        Returns:
            Dictionary containing current and predicted values.
        """

        self._check_loaded()

        # 1. Validate the configured reading sequence
        validated_readings = np.asarray(
            self.validator.validate(readings),
            dtype=np.float64
        )

        if validated_readings.shape != (REQUIRED_READINGS, len(SELECTED_FEATURES)):
            raise ValueError(
                f"Expected validated shape ({REQUIRED_READINGS}, {len(SELECTED_FEATURES)}), "
                f"got {validated_readings.shape}"
            )

        # Report out-of-training-range inputs without clipping or altering them.
        input_diagnostics = self.scaler_manager.range_diagnostics(validated_readings)

        # 2. Get current readings from the latest measurement
        current_tair = float(validated_readings[-1, 0])
        current_rhair = float(validated_readings[-1, 1])

        # 3. Scale the input features
        scaled_readings = self.scaler_manager.transform_features(
            validated_readings
        )

        # 4. Generate engineered features
        engineered_features = self.feature_engineering.transform(
            scaled_readings
        )

        # 5. Prepare Combined CatBoost input
        combined_features = np.concatenate([
            scaled_readings.flatten(),
            engineered_features
        ]).reshape(1, -1)

        expected_engineered = len(SELECTED_FEATURES) * len(self.feature_engineering.STATISTICS)
        expected_combined = REQUIRED_READINGS * len(SELECTED_FEATURES) + expected_engineered
        if combined_features.shape != (1, expected_combined):
            raise ValueError(
                "Invalid Combined CatBoost input shape."
            )

        # 6. Predict temperature using CatBoost
        temperature_scaled = self.model_manager.predict_temperature(
            combined_features
        )

        catboost_tair_prediction = float(self.scaler_manager.inverse_temperature(
            temperature_scaled
        )[0])
        temperature_spec = self.model_manager.model_config["models"]["temperature"]
        temperature_policy = temperature_spec.get("deployment_policy", "catboost")
        predicted_tair, temperature_method = self.select_temperature_forecast(
            current_tair, catboost_tair_prediction, temperature_policy
        )

        # 7. Predict using GRU
        gru_predictions = self.model_manager.predict_humidity(
            scaled_readings
        )

        # 8. Extract and inverse-transform humidity only
        predicted_rhair = self.scaler_manager.inverse_humidity(
            gru_predictions
        )[0]

        # 9. Prepare final results
        results = {
            "Current_Tair": current_tair,
            "Current_Rhair": current_rhair,
            "Predicted_Tair": float(predicted_tair),
            "Predicted_Tair_CatBoost": catboost_tair_prediction,
            "Predicted_Rhair": float(predicted_rhair),
            "temperature_forecast_method": temperature_method,
            "input_diagnostics": input_diagnostics,
        }

        # 10. Validate final predictions
        numeric_outputs = [
            results["Current_Tair"], results["Current_Rhair"],
            results["Predicted_Tair"], results["Predicted_Rhair"],
        ]
        if not np.isfinite(numeric_outputs).all():
            raise ValueError("Prediction pipeline returned invalid values.")
        if not -50.0 <= results["Predicted_Tair"] <= 60.0:
            raise ValueError("Temperature prediction is outside the accepted output sanity envelope [-50, 60] °C.")
        if not 0.0 <= results["Predicted_Rhair"] <= 100.0:
            raise ValueError("Humidity prediction is outside the physical range 0..100 %RH.")

        return results
