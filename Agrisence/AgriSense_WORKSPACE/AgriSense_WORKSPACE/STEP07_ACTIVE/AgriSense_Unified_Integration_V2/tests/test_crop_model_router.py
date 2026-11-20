import json

from models.crop_model_router import CropModelRouter


def test_registry_reload_invalidates_cached_pipeline(tmp_path):
    path = tmp_path / "crop_models.json"
    data = {
        "schema_version": "1.0.0",
        "default_crop": "cucumber",
        "crops": {
            "cucumber": {
                "enabled": True,
                "pipeline": "models.cucumber_prediction_pipeline:CucumberPredictionPipeline",
                "artifact_family": "ensemble",
                "forecast_horizon_minutes": 10,
            }
        },
    }
    path.write_text(json.dumps(data), encoding="utf-8")
    router = CropModelRouter(path)
    first = router.get_pipeline("cucumber")
    assert router.loaded_crops() == ["cucumber"]
    router.reload()
    second = router.get_pipeline("cucumber")
    assert first is not second


def test_registry_rejects_unregistered_crop():
    router = CropModelRouter()
    try:
        router.get_pipeline("not_registered")
    except KeyError as exc:
        assert "not_registered" in str(exc)
    else:
        raise AssertionError("Unknown crop should be rejected")
