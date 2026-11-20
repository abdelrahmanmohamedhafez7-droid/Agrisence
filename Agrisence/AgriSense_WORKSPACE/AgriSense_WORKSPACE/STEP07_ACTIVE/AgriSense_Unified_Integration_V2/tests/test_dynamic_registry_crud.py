import json
from pathlib import Path
import pytest
from data_collection.sensors_manager import SensorsManager
from models.crop_model_router import CropModelRouter

BASE = Path(__file__).resolve().parents[1]


def test_sensor_registry_add_update_delete_is_atomic_and_preserves_model_contract(tmp_path):
    registry = tmp_path / "sensors.json"
    mapping = tmp_path / "mapping.json"
    registry.write_text((BASE / "config/sensors_registry.json").read_text(encoding="utf-8"), encoding="utf-8")
    mapping.write_text((BASE / "config/feature_mapping.json").read_text(encoding="utf-8"), encoding="utf-8")
    manager = SensorsManager(registry, mapping)
    manager.upsert_sensor("soil_probe_test", {"enabled": True, "source_type": "optional_sensor", "features": ["ph", "ec"]})
    assert "soil_probe_test" in manager.registry["sensors"]
    manager.delete_sensor("soil_probe_test")
    assert "soil_probe_test" not in manager.registry["sensors"]
    before = registry.read_text(encoding="utf-8")
    with pytest.raises(ValueError):
        manager.upsert_sensor("bad", {"enabled": True, "source_type": "optional_sensor", "features": []})
    assert registry.read_text(encoding="utf-8") == before


def test_model_registry_add_disable_delete_and_default_safety(tmp_path):
    registry = tmp_path / "models.json"
    registry.write_text((BASE / "config/crop_models.json").read_text(encoding="utf-8"), encoding="utf-8")
    router = CropModelRouter(registry)
    router.upsert_crop_model("test_crop", {"enabled": False, "pipeline": "models.prediction_pipeline:PredictionPipeline", "artifact_family": "test", "forecast_horizon_minutes": 10})
    assert "test_crop" in {x["id"] for x in router.list_crops()}
    router.delete_crop_model("test_crop")
    assert "test_crop" not in {x["id"] for x in router.list_crops()}
    before = registry.read_text(encoding="utf-8")
    with pytest.raises(ValueError):
        router.upsert_crop_model("bad", {"enabled": True, "pipeline": "not-a-pipeline", "forecast_horizon_minutes": 0})
    assert registry.read_text(encoding="utf-8") == before
