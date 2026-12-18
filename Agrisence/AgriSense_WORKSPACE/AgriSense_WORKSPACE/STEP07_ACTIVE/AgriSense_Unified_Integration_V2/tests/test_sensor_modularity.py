from datetime import datetime, timedelta, timezone
import json

import pytest
from fastapi.testclient import TestClient

from config.settings import SELECTED_FEATURES
from data_collection.sensors_manager import SensorsManager
from data_collection.data_merger import DataMerger
from data_collection.data_buffer import DataBuffer
from api.app import app

import os as _os

# DS-GC-S05 §2: sensor ingestion/reset are trusted internal-adapter routes. The
# suite presents that configured secret for its authorized cases; the anonymous
# and human-token refusal controls live in tests/g01/test_route_coverage.py.
_os.environ.setdefault("AGRISENCE_TRUSTED_ADAPTER_TOKEN", "sensor-suite-adapter-secret-01")
TRUSTED_HEADERS = {
    "X-Agrisence-Trusted-Adapter-Token":
        _os.environ["AGRISENCE_TRUSTED_ADAPTER_TOKEN"]}

from tests.g01_test_support import authenticated_client
client = authenticated_client(app, headers=TRUSTED_HEADERS)


def _full_payload(ts):
    return {
        "features": {
            "Tair": 25.0, "Rhair": 60.0, "CO2air": 500.0,
            "VentLee": 20.0, "Ventwind": 30.0,
            "Tout": 22.0, "Rhout": 55.0, "Windsp": 2.0,
            "Rain": 0.0, "Iglob": 300.0,
        },
        "timestamp": ts.isoformat(),
    }


def test_sensor_registry_and_mapping_endpoints():
    registry = client.get("/api/v1/sensors/registry")
    mapping = client.get("/api/v1/sensors/mapping")
    assert registry.status_code == 200
    assert mapping.status_code == 200
    assert "legacy_indoor_payload" in registry.json()["sensors"]
    assert mapping.json()["model_contract"]["features"] == SELECTED_FEATURES


def test_configured_sensor_payload_maps_all_ten_features():
    manager = SensorsManager()
    now = datetime.now(timezone.utc)
    result = manager.process_reading(_full_payload(now))
    assert [key for key in result if key in SELECTED_FEATURES] == SELECTED_FEATURES
    assert result["Tair"] == 25.0
    assert result["Iglob"] == 300.0


def test_legacy_api_payload_remains_backward_compatible():
    client.delete("/api/v1/readings")
    now = datetime.now(timezone.utc) - timedelta(minutes=25)
    payload = {
        "Tair": 25, "Rhair": 60, "CO2air": 500,
        "VentLee": 20, "Ventwind": 30,
        "timestamp": now.isoformat(),
        "external": {"Tout": 22, "Rhout": 55, "Windsp": 2, "Rain": 0, "Iglob": 300},
    }
    response = client.post("/api/v1/readings", json=payload)
    assert response.status_code == 200, response.text
    assert response.json()["readings_collected"] == 1
    client.delete("/api/v1/readings")


def test_missing_required_feature_is_rejected():
    manager = SensorsManager()
    now = datetime.now(timezone.utc)
    with pytest.raises(ValueError, match="Missing required model features"):
        DataMerger().merge(
            manager.process_reading({
                "Tair": 25, "Rhair": 60, "CO2air": 500,
                "VentLee": 20, "Ventwind": 30, "timestamp": now,
            }),
            {},
        )


def test_non_finite_feature_is_rejected():
    manager = SensorsManager()
    now = datetime.now(timezone.utc)
    payload = _full_payload(now)
    payload["features"]["Iglob"] = float("nan")
    with pytest.raises(ValueError, match="finite"):
        manager.process_reading(payload)


def test_conflicting_feature_sources_are_rejected():
    manager = SensorsManager()
    now = datetime.now(timezone.utc)
    payload = _full_payload(now)
    payload["sensors"] = {
        "legacy_indoor_payload": {
            "Tair": 99, "Rhair": 60, "CO2air": 500,
            "VentLee": 20, "Ventwind": 30,
        }
    }
    with pytest.raises(ValueError, match="Conflicting sources"):
        manager.process_reading(payload)


def test_sensor_can_be_added_and_disabled_without_changing_model_contract(tmp_path):
    registry_path = tmp_path / "registry.json"
    mapping_path = tmp_path / "mapping.json"
    registry = json.loads((__import__("pathlib").Path(__file__).resolve().parents[1] / "config/sensors_registry.json").read_text(encoding="utf-8"))
    mapping = json.loads((__import__("pathlib").Path(__file__).resolve().parents[1] / "config/feature_mapping.json").read_text(encoding="utf-8"))

    registry["sensors"]["replacement_temp"] = {
        "enabled": True, "source_type": "physical_sensor",
        "description": "Test replacement temperature source", "features": ["Tair"]
    }
    mapping["features"]["Tair"]["sources"].append({
        "sensor_id": "replacement_temp", "key": "Tair", "unit": "°C"
    })
    registry_path.write_text(json.dumps(registry), encoding="utf-8")
    mapping_path.write_text(json.dumps(mapping), encoding="utf-8")

    manager = SensorsManager(registry_path, mapping_path)
    result = manager.process_reading({
        "timestamp": datetime.now(timezone.utc),
        "sensors": {"replacement_temp": {"Tair": 24.5}},
    })
    assert result["Tair"] == 24.5
    assert mapping["model_contract"]["features"] == SELECTED_FEATURES

    registry["sensors"]["replacement_temp"]["enabled"] = False
    registry_path.write_text(json.dumps(registry), encoding="utf-8")
    manager.reload()
    with pytest.raises(ValueError, match="disabled"):
        manager.process_reading({
            "timestamp": datetime.now(timezone.utc),
            "sensors": {"replacement_temp": {"Tair": 24.5}},
        })


def test_buffer_accepts_small_sampling_jitter_and_timezone_offsets():
    buffer = DataBuffer(interval_tolerance_seconds=30)
    start = datetime.now(timezone.utc) - timedelta(minutes=25)
    for i in range(6):
        reading = {feature: float(i + 1) for feature in SELECTED_FEATURES}
        reading["timestamp"] = start + timedelta(minutes=5*i, seconds=(5 if i else 0))
        buffer.add_reading(reading)
    assert buffer.is_ready()
    assert len(buffer.get_readings()) == 6


def test_buffer_rejects_non_finite_values():
    buffer = DataBuffer()
    reading = {feature: 1 for feature in SELECTED_FEATURES}
    reading["timestamp"] = datetime.now(timezone.utc)
    reading["Iglob"] = float("inf")
    with pytest.raises(ValueError, match="finite"):
        buffer.add_reading(reading)


def test_buffer_restarts_after_missing_interval():
    buffer = DataBuffer()
    start = datetime.now(timezone.utc) - timedelta(minutes=20)
    for i in range(2):
        reading = {feature: 1 for feature in SELECTED_FEATURES}
        reading["timestamp"] = start + timedelta(minutes=5*i)
        buffer.add_reading(reading)
    broken = {feature: 1 for feature in SELECTED_FEATURES}
    broken["timestamp"] = start + timedelta(minutes=15)
    with pytest.raises(ValueError, match="Buffer restarted"):
        buffer.add_reading(broken)
    assert len(buffer) == 1


def test_merger_rejects_stale_external_provider_data():
    timestamp = datetime.now(timezone.utc)
    sensor = {feature: 1 for feature in SELECTED_FEATURES[:5]}
    sensor["timestamp"] = timestamp
    external = {feature: 1 for feature in SELECTED_FEATURES[5:]}
    external["timestamp"] = timestamp - timedelta(minutes=10)
    with pytest.raises(ValueError, match="not time-aligned"):
        DataMerger().merge(sensor, {"weather": external})


def test_reload_sensor_configuration_clears_buffer():
    response = client.post("/api/v1/sensors/reload")
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "reloaded"
    assert response.json()["buffer_cleared"] is True


def test_batch_readings_endpoint_accepts_six_historical_samples():
    client.delete("/api/v1/readings")
    start = datetime.now(timezone.utc) - timedelta(minutes=25)
    payloads = []
    for index in range(6):
        payload = _full_payload(start + timedelta(minutes=5 * index))
        payloads.append(payload)
    response = client.post("/api/v1/readings/batch", json=payloads)
    assert response.status_code == 200, response.text
    assert response.json()["accepted"] == 6
    assert response.json()["status"] == "ready"
    client.delete("/api/v1/readings")


def test_sensor_registry_rejects_invalid_sensor_schema_without_mutating_live_config(tmp_path):
    from pathlib import Path
    registry_path = tmp_path / "registry.json"
    mapping_path = tmp_path / "mapping.json"
    root = Path(__file__).resolve().parents[1]
    registry = json.loads((root / "config/sensors_registry.json").read_text(encoding="utf-8"))
    mapping = json.loads((root / "config/feature_mapping.json").read_text(encoding="utf-8"))
    registry["sensors"]["broken_sensor"] = {
        "enabled": "yes", "source_type": "physical_sensor", "features": ["Tair"]
    }
    registry_path.write_text(json.dumps(registry), encoding="utf-8")
    mapping_path.write_text(json.dumps(mapping), encoding="utf-8")
    with pytest.raises(ValueError, match="enabled must be boolean"):
        SensorsManager(registry_path, mapping_path)


def test_sensor_reload_is_transactional_when_new_configuration_is_invalid(tmp_path):
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    registry_path = tmp_path / "registry.json"
    mapping_path = tmp_path / "mapping.json"
    registry_text = (root / "config/sensors_registry.json").read_text(encoding="utf-8")
    mapping_text = (root / "config/feature_mapping.json").read_text(encoding="utf-8")
    registry_path.write_text(registry_text, encoding="utf-8")
    mapping_path.write_text(mapping_text, encoding="utf-8")
    manager = SensorsManager(registry_path, mapping_path)
    original_registry = json.loads(json.dumps(manager.registry))
    broken = json.loads(registry_text)
    broken["sensors"]["legacy_indoor_payload"]["enabled"] = "false"
    registry_path.write_text(json.dumps(broken), encoding="utf-8")
    with pytest.raises(ValueError, match="enabled must be boolean"):
        manager.reload()
    assert manager.registry == original_registry
