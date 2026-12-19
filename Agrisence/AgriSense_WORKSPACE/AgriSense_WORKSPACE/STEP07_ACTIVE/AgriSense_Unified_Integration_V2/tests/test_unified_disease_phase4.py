"""Step 04 — contract, disease routing, abstention, and safe climate advisory handoff.

Only the expensive neural network prediction is mocked. The real upload
validator, active model registry, class-to-Rule5 bridge and guidance are used.
All tests are non-actuating and use synthetic images (not diagnostic evidence).
"""
from __future__ import annotations

import io
import json

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
from PIL import Image

from api.app import app
from agrisense.adapters import normalize_rule_class

CLIENT = TestClient(app)


def _image_bytes(fmt: str = "PNG") -> bytes:
    # A contentful stand-in for a capture: a uniform frame is refused by the reviewed
    # input-safety guard before inference (G06-S02-R1 CP04).
    img = Image.new("RGB", (320, 256), (55, 130, 46))
    img.putdata([(55 + (x * 90) // 319, 130 + (x * 40) // 319, 46 + ((x + y) % 40))
                 for y in range(256) for x in range(320)])
    buff = io.BytesIO()
    img.save(buff, format=fmt)
    return buff.getvalue()


def _request(environment: str, crop: str, **kw) -> dict:
    return {
        "environment": environment,
        "scenario": "monitor_existing_crop",
        "crop": crop,
        "stage": "vegetative",
        **kw,
    }


def _post(req: dict, *, image: bytes | None = None, mimetype: str = "image/png"):
    files = {"file": ("single_leaf.png", image, mimetype)} if image is not None else None
    return CLIENT.post(
        "/api/v1/workflow/monitor",
        data={"request_json": json.dumps(req)},
        files=files,
    )


def _stub(monkeypatch, *, crop: str, cls: str, conf: float, status: str = "classified"):
    import agrisense.api as disease_api

    called = []

    def predict_model(selected_crop, image, model_version=None):
        called.append((selected_crop, model_version, image.size))
        assert selected_crop == crop
        return {
            "crop_type": selected_crop,
            "predicted_class": cls if status == "classified" else None,
            "raw_predicted_class": cls,
            "rule_label": normalize_rule_class(crop, cls) if status == "classified" else None,
            "confidence": conf if status == "classified" else 0.0,
            "status": status,
            "raw_status": "accepted" if status == "classified" else "inconclusive",
            "model_version": "test-only-model",
            "model_registry_key": "v1",
            "model_release_status": "development_only_test",
        }

    monkeypatch.setattr(disease_api, "predict", predict_model)
    return called


@pytest.mark.parametrize("environment", ["open_field", "greenhouse"])
@pytest.mark.parametrize("crop,cls", [
    ("cucumber", "Anthracnose"),
    ("tomato", "Tomato___Early_blight"),
])
def test_both_crops_both_environments_use_rule5_and_respect_isolation(
    monkeypatch, environment, crop, cls,
):
    import api.app as core

    def forbidden_cycle(*args, **kwargs):
        pytest.fail("Unrequested climate cycle ran during image monitoring")

    monkeypatch.setattr(core, "run_cycle", forbidden_cycle)
    calls = _stub(monkeypatch, crop=crop, cls=cls, conf=.97)
    result = _post(_request(environment, crop), image=_image_bytes())
    assert result.status_code == 200, result.text
    data = result.json()
    assert len(calls) == 1 and calls[0][0] == crop
    assert data["scenario_id"] == f"{environment}:monitor_existing_crop:{crop}"
    assert data["disease_monitoring"]["prediction"]["rule_label"] == normalize_rule_class(crop, cls)
    assert data["disease_monitoring"]["prediction"]["model_registry_key"] == "v1"
    rule5 = data["disease_monitoring"]["rule_5"]
    assert rule5["status"] == "suitable_per_available"
    assert rule5["details"]["guidance_registry_key"] == "integrated_v1_6"
    assert rule5["details"]["management_plan"]["management_and_treatment_options"]
    assert rule5["details"]["management_plan"]["pesticide_use_authorized"] is False
    assert rule5["details"]["automatic_treatment"] is False
    assert rule5["details"]["agronomist_approved"] is False
    assert rule5["details"]["diagnosis_confirmed"] is False
    assert data["executed_components"] == ["disease_model", "rule5_disease"]
    assert "rule2_team_crop_suitability" not in data["executed_components"]
    assert data["safety"]["actuator_execution_performed"] is False
    assert data["safety"]["pump_command_sent"] is False
    assert data["safety"]["automatic_treatment"] is False
    if environment == "open_field":
        assert "rule3_greenhouse" in data["skipped_components"]
        assert "rule4_irrigation_not_requested" in data["skipped_components"]
    else:
        assert data["environment_monitoring"]["status"] == "climate_cycle_not_requested"


@pytest.mark.parametrize("environment,crop,cls", [
    ("open_field", "cucumber", "Powdery_Mildew"),
    ("open_field", "tomato", "Tomato___Early_blight"),
    ("greenhouse", "cucumber", "Powdery_Mildew"),
    ("greenhouse", "tomato", "Tomato___Early_blight"),
])
def test_low_confidence_never_returns_disease_specific_management(
    monkeypatch, environment, crop, cls,
):
    _stub(monkeypatch, crop=crop, cls=cls, conf=.51)
    resp = _post(_request(environment, crop), image=_image_bytes())
    assert resp.status_code == 200, resp.text
    d = resp.json()
    rule5 = d["disease_monitoring"]["rule_5"]
    assert rule5["status"] == "insufficient_data"
    assert rule5["details"]["guidance_status"] == "inconclusive"
    assert rule5["details"].get("management_plan") is None
    assert rule5["details"].get("actions") is None
    assert "disease_environment_advisory" not in d
    assert "rule5_disease" in d["executed_components"]


def test_explicit_inconclusive_model_output_also_abstains(monkeypatch):
    _stub(monkeypatch, crop="tomato", cls="Tomato___Early_blight", conf=0.0, status="inconclusive")
    res = _post(_request("greenhouse", "tomato"), image=_image_bytes("PNG"))
    assert res.status_code == 200, res.text
    details = res.json()["disease_monitoring"]["rule_5"]["details"]
    assert details.get("management_plan") is None
    assert details["automatic_treatment"] is False
    assert details["guidance_status"] == "no_classification"


def test_model_version_override_is_passed_to_existing_disease_adapter(monkeypatch):
    calls = _stub(monkeypatch, crop="tomato", cls="Tomato___healthy", conf=.92)
    res = _post(_request("open_field", "tomato", disease_model_version="v1"), image=_image_bytes())
    assert res.status_code == 200, res.text
    assert calls[0][1] == "v1"
    assert res.json()["disease_monitoring"]["rule_5"]["details"]["result_type"] == "healthy"


@pytest.mark.parametrize("value", ["", "   "])
def test_empty_model_version_is_rejected(value):
    res = _post(_request("open_field", "tomato", disease_model_version=value), image=_image_bytes())
    assert res.status_code == 422


def test_model_version_rejected_for_preplanting():
    resp = CLIENT.post("/api/v1/workflow/evaluate", json={
        "environment": "open_field", "scenario": "recommend_crop", "soil": {},
        "disease_model_version": "v1",
    })
    assert resp.status_code == 422


def test_unregistered_model_version_returns_422_without_fallback(monkeypatch):
    import agrisense.api as disease_api
    monkeypatch.setattr(disease_api, "predict", lambda *args, **kwargs: pytest.fail("model should not be called"))
    res = _post(_request("greenhouse", "tomato", disease_model_version="nonexistent"), image=_image_bytes())
    assert res.status_code == 422


def test_advisory_handoff_is_never_a_ventilation_or_irrigation_command(monkeypatch):
    _stub(monkeypatch, crop="cucumber", cls="Anthracnose", conf=.98)
    res = _post(_request("greenhouse", "cucumber"), image=_image_bytes())
    assert res.status_code == 200, res.text
    d = res.json()
    note = d["disease_environment_advisory"]
    assert note["signal"] == "check_humidity_ventilation"
    assert note["source"] == "unconfirmed_disease_image_hypothesis"
    assert note["status"] == "advisory_review_only"
    assert note["environment_status"] == "climate_cycle_not_requested"
    assert note["actuator_request_generated"] is False
    assert note["single_rh_reading_is_not_diagnostic"] is True
    assert "rule3_team_greenhouse" not in d["executed_components"]
    assert "rule4_team_irrigation" not in d["executed_components"]


def test_no_environment_advisory_for_healthy_prediction(monkeypatch):
    _stub(monkeypatch, crop="tomato", cls="Tomato___healthy", conf=.95)
    resp = _post(_request("greenhouse", "tomato"), image=_image_bytes())
    assert resp.status_code == 200
    assert "disease_environment_advisory" not in resp.json()


def test_disease_version_visible_without_image_but_no_inference(monkeypatch):
    from agrisense import api as disease_api
    monkeypatch.setattr(disease_api, "predict", lambda *a, **kw: pytest.fail("no image must not infer"))
    result = _post(_request("greenhouse", "cucumber", disease_model_version="v1"))
    assert result.status_code == 200, result.text
    d = result.json()
    assert d["disease_monitoring"]["status"] == "awaiting_leaf_image"
    assert d["disease_monitoring"]["requested_model_version"] == "v1"
    assert "disease_model" not in d["executed_components"]


@pytest.mark.parametrize("body,mimetype", [
    (b"not-an-image", "image/png"),
    (_image_bytes("PNG"), "text/plain"),
])
def test_bad_image_does_not_call_model(monkeypatch, body, mimetype):
    import agrisense.api as disease_api
    monkeypatch.setattr(disease_api, "predict", lambda *a, **kw: pytest.fail("invalid image should not infer"))
    res = _post(_request("open_field", "tomato"), image=body, mimetype=mimetype)
    assert res.status_code in (415, 422), res.text


def test_image_with_unacceptable_dimensions_rejected_before_inference(monkeypatch):
    from agrisense import api as disease_api
    monkeypatch.setattr(disease_api, "predict", lambda *a, **kw: pytest.fail("invalid image should not infer"))
    small = Image.new("RGB", (50, 50), (0, 0, 0))
    bio = io.BytesIO()
    small.save(bio, "PNG")
    res = _post(_request("open_field", "tomato"), image=bio.getvalue())
    assert res.status_code == 422


def test_invalid_json_or_nonmonitor_scenario_cannot_run_disease(monkeypatch):
    from agrisense import api as disease_api
    monkeypatch.setattr(disease_api, "predict", lambda *a, **kw: pytest.fail("invalid workflow cannot infer"))
    r = CLIENT.post("/api/v1/workflow/monitor", data={"request_json": "{invalid"},
                    files={"file": ("leaf.png", _image_bytes(), "image/png")})
    assert r.status_code == 422
    r = _post({"environment":"open_field", "scenario":"recommend_crop", "soil":{}}, image=_image_bytes())
    assert r.status_code == 422


def test_direct_disease_endpoint_regression_preserved(monkeypatch):
    _stub(monkeypatch, crop="tomato", cls="Tomato___Early_blight", conf=.98)
    res = CLIENT.post("/api/v1/disease/predict", data={
        "crop_type":"tomato", "stage":"vegetative", "setting":"open_field",
    }, files={"file":("leaf.png",_image_bytes(),"image/png")})
    assert res.status_code == 200, res.text
    r = res.json()
    assert r["prediction"]["rule_label"] == "early_blight"
    assert r["rule_5"]["details"]["guidance_registry_key"] == "integrated_v1_6"
    assert r["rule_5"]["details"]["management_plan"]["pesticide_use_authorized"] is False

@pytest.mark.parametrize("crop,cls", [
    ("cucumber", "Downy_Mildew"),
    ("tomato", "Tomato___Early_blight"),
])
def test_one_greenhouse_monitor_request_can_include_climate_and_disease_without_actuation(
    monkeypatch, crop, cls,
):
    """A requested climate cycle and image analysis coexist without rule rewrites."""
    import api.app as core

    class Ready:
        def is_ready(self):
            return True

        def __len__(self):
            return 6

    cycles = []

    def fake_cycle(context):
        cycles.append(context.crop)
        return {
            "status": "completed", "prediction": {"Predicted_Tair": 28.0, "Predicted_Rhair": 71.0},
            "safety": {"actuator_execution_performed": False, "pump_command_sent": False},
        }

    monkeypatch.setattr(core, "buffer", Ready())
    monkeypatch.setattr(core, "run_cycle", fake_cycle)
    calls = _stub(monkeypatch, crop=crop, cls=cls, conf=.94)
    req = _request("greenhouse", crop, run_climate_cycle=True)
    response = _post(req, image=_image_bytes())
    assert response.status_code == 200, response.text
    output = response.json()
    assert cycles == [crop]
    assert len(calls) == 1
    assert output["environment_monitoring"]["status"] == "completed"
    assert output["executed_components"] == [
        "team_climate_model", "rule3_team_greenhouse", "disease_model", "rule5_disease"
    ]
    assert "rule4_irrigation_not_requested" in output["skipped_components"]
    assert output["disease_environment_advisory"]["environment_status"] == "completed"
    assert output["disease_environment_advisory"]["actuator_request_generated"] is False
    assert output["safety"]["automatic_treatment"] is False
    assert output["safety"]["actuator_execution_performed"] is False
