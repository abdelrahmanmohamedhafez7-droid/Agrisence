"""Offline-only ESP32 foundation: messages, replay, heartbeat, no actuation."""
from datetime import datetime, timedelta, timezone

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
from api.app import app
from iot.adapters import DisabledESP32Adapter, HardwareNotCommissioned, SimulatedESP32Adapter
from iot.contracts import TelemetryRejected, validate_telemetry
from controllers.base import IrrigationController, VentilationController


def frame(now, *, seq=1, value=25.0, device_id="esp32-unit-test"):
    return {"schema_version": "1.0", "device_id": device_id, "sequence": seq,
            "timestamp": now.isoformat(),
            "readings": {"Tair": {"value": value, "unit": "°C", "quality": "ok"}}}


def test_uncommissioned_driver_refuses_commands_and_telemetry():
    device = DisabledESP32Adapter()
    assert device.status()["connected"] is False
    assert device.status()["actuation_enabled"] is False
    with pytest.raises(HardwareNotCommissioned):
        device.send_command({"device": "pump", "desired_state": "on"})
    with pytest.raises(HardwareNotCommissioned):
        device.ingest({})


def test_simulator_ingests_valid_frames_but_is_never_a_real_connection():
    now = datetime.now(timezone.utc)
    sim = SimulatedESP32Adapter(heartbeat_timeout_s=30)
    result = sim.ingest(frame(now), now=now)
    assert result["status"] == "simulated_telemetry_received"
    assert result["actuator_execution_performed"] is False
    assert sim.status(now=now)["simulated_heartbeat_alive"] is True
    assert sim.status(now=now)["connected"] is False
    assert sim.status(now=now + timedelta(seconds=31))["simulated_heartbeat_alive"] is False
    assert sim.status(now=now + timedelta(seconds=31))["actuation_enabled"] is False
    assert sim.ingest(frame(now + timedelta(seconds=10), seq=2), now=now + timedelta(seconds=10))["sequence"] == 2
    assert sim.simulate_ack("cmd-test") == {"command_id": "cmd-test", "ack": "simulated_only", "simulated": True, "executed": False}
    with pytest.raises(HardwareNotCommissioned):
        sim.send_command({"device": "vent", "desired_state": "open"})


def test_duplicate_replay_or_foreign_device_is_rejected():
    now = datetime.now(timezone.utc)
    sim = SimulatedESP32Adapter()
    sim.ingest(frame(now), now=now)
    with pytest.raises(TelemetryRejected, match="Replay"):
        sim.ingest(frame(now, seq=1), now=now)
    with pytest.raises(TelemetryRejected, match="different device_id"):
        sim.ingest(frame(now + timedelta(seconds=1), seq=2, device_id="other"), now=now + timedelta(seconds=1))
    assert sim.status(now=now)["last_sequence"] == 1


@pytest.mark.parametrize("change", [
    {"schema_version": "2.0"},
    {"sequence": -1},
    {"sequence": True},
    {"timestamp": "2026-11-16T00:00:00"},
    {"readings": {"Tair": {"value": float("nan"), "unit": "°C"}}},
    {"readings": {"Tair": {"value": 25, "unit": ""}}},
])
def test_invalid_telemetry_is_rejected(change):
    now = datetime.now(timezone.utc)
    data = frame(now)
    data.update(change)
    with pytest.raises(TelemetryRejected):
        validate_telemetry(data, now=now)


def test_stale_or_future_telemetry_is_rejected():
    now = datetime.now(timezone.utc)
    with pytest.raises(TelemetryRejected, match="freshness"):
        validate_telemetry(frame(now - timedelta(minutes=11)), now=now)
    with pytest.raises(TelemetryRejected, match="freshness"):
        validate_telemetry(frame(now + timedelta(minutes=1)), now=now)


def test_iot_status_and_contract_endpoints_are_read_only_offline():
    client = TestClient(app)
    r = client.get("/api/v1/iot/status")
    assert r.status_code == 200
    assert r.json()["connected"] is False
    assert r.json()["actuation_enabled"] is False
    r = client.get("/api/v1/iot/contracts")
    assert r.status_code == 200
    assert r.json()["telemetry_schema_version"] == "1.0"
    assert r.json()["example_only"] is True
    assert client.get("/api/v1/health").json()["esp32_connected"] is False
    for controller in (IrrigationController(), VentilationController()):
        outcome = controller.evaluate({"commands": [{"executable": True, "action": "on"}]})
        assert outcome["command"] is None
        assert outcome["executed"] is False
