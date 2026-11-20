import json
import zipfile
import numpy as np
from catboost import CatBoost

from config.settings import MODEL_DIR, SELECTED_FEATURES
from models.model_manager import ModelManager
from preprocessing.scaler_manager import ScalerManager


def test_model_metadata_and_catboost_artifact_contract():
    manager = ModelManager()
    metadata = manager._validate_metadata()
    assert metadata["selected_features"] == SELECTED_FEATURES
    model = CatBoost()
    model.load_model(str(MODEL_DIR / "catboost_tair.cbm"))
    assert model.get_feature_importance().shape == (120,)
    prediction = model.predict(np.zeros((1, 120), dtype=np.float64))
    assert prediction.shape == (1,)
    assert np.isfinite(prediction).all()


def test_scaler_contract_and_out_of_range_diagnostics():
    manager = ScalerManager()
    manager.load_scalers()
    scaler = manager.feature_scaler
    sample = ((scaler.data_min_ + scaler.data_max_) / 2).reshape(1, -1)
    matrix = np.repeat(sample, 6, axis=0)
    diagnostics = manager.range_diagnostics(matrix)
    assert diagnostics["has_distribution_shift_warning"] is False

    ventwind_index = SELECTED_FEATURES.index("Ventwind")
    matrix[:, ventwind_index] = scaler.data_max_[ventwind_index] + 1.0
    diagnostics = manager.range_diagnostics(matrix)
    assert diagnostics["has_distribution_shift_warning"] is True
    assert "Ventwind" in diagnostics["out_of_training_range"]
    assert diagnostics["out_of_training_range"]["Ventwind"]["action"] == "input_preserved_no_clipping"



def test_gru_archive_declares_expected_six_by_ten_input_and_two_outputs():
    with zipfile.ZipFile(MODEL_DIR / "gru_model.keras") as archive:
        config = json.loads(archive.read("config.json"))
        metadata = json.loads(archive.read("metadata.json"))
    layers = config["config"]["layers"]
    input_shape = layers[0]["config"]["batch_shape"]
    dense_units = [
        layer["config"].get("units")
        for layer in layers
        if layer.get("class_name") == "Dense"
    ]
    assert input_shape == [None, 6, 10]
    assert dense_units[-1] == 2
    assert metadata.get("keras_version") == "3.13.2"


def test_model_manager_uses_configured_model_roles_and_contract():
    manager = ModelManager()
    metadata = manager._validate_metadata()
    assert manager.model_config["models"]["temperature"]["type"] == "catboost"
    assert manager.model_config["models"]["humidity"]["type"] == "gru"
    assert metadata["input_shape"] == [6, 10]


def test_catboost_tair_uses_persistence_fallback_until_test_generalization_is_proven():
    from models.prediction_pipeline import PredictionPipeline
    forecast, method = PredictionPipeline.select_temperature_forecast(
        current_tair=27.4,
        catboost_prediction=28.1,
        policy="persistence_fallback",
    )
    assert forecast == 27.4
    assert method == "persistence_fallback"


def test_catboost_policy_can_be_enabled_only_by_explicit_config_change():
    from models.prediction_pipeline import PredictionPipeline
    forecast, method = PredictionPipeline.select_temperature_forecast(
        current_tair=27.4,
        catboost_prediction=28.1,
        policy="catboost",
    )
    assert forecast == 28.1
    assert method == "catboost"


def test_portable_scaler_artifacts_match_frozen_ten_by_two_contract():
    from preprocessing.portable_scaler import PortableMinMaxScaler
    from config.settings import FEATURE_SCALER, TARGET_SCALER
    feature = PortableMinMaxScaler(MODEL_DIR / FEATURE_SCALER)
    target = PortableMinMaxScaler(MODEL_DIR / TARGET_SCALER)
    assert feature.n_features_in_ == 10
    assert target.n_features_in_ == 2
    assert list(feature.feature_names_in_) == SELECTED_FEATURES
    assert list(target.feature_names_in_) == ["Tair", "Rhair"]


def test_cucumber_artifacts_are_native_and_pickle_free():
    import json
    manifest = json.loads((MODEL_DIR / "cucumber_ensemble_manifest.json").read_text(encoding="utf-8"))
    assert manifest["format"] == "native_portable_ensemble"
    assert manifest["feature_count"] == 122
    for target in ("Tair", "RHair"):
        spec = manifest["targets"][target]
        assert (MODEL_DIR / "cucumber_models" / spec["lightgbm"]).is_file()
        assert (MODEL_DIR / "cucumber_models" / spec["xgboost"]).suffix == ".json"
        assert (MODEL_DIR / "cucumber_models" / spec["extratrees"]).suffix == ".npz"
    assert not (MODEL_DIR / "cucumber_greenhouse_model.joblib").exists()
    assert not (MODEL_DIR / "feature_scaler.pkl").exists()
    assert not (MODEL_DIR / "target_scaler.pkl").exists()
