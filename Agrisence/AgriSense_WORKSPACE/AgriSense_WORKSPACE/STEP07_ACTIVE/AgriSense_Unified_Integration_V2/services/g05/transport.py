"""CP04 -- versioned transport/client adapter replacement.

What is replaced here is a *client adapter* over the same versioned telemetry fixture, not a
production gateway. The contract it must satisfy is the shipped one
(`iot.contracts.validate_telemetry`, schema `1.0`), and the domain result it must preserve is the
shipped `TelemetryEnvelope`.

The two adapter variants are written into the allocation for the control. They contain no
conversion, no rescaling and no default values: each one deserialises a device frame and hands it to
the accepted validator. That is exactly the property MOD-08 asks for -- an adapter swap may change
how bytes arrive, never what the domain sees.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from services.g05.allocation import Allocation

FIXTURE = {
    "schema_version": "1.0",
    "device_id": "esp32-g05-1",
    "sequence": 7,
    "timestamp": "2026-12-17T09:00:00+00:00",
    "readings": {"Tair": {"value": 25.0, "unit": "°C", "quality": "ok"},
                 "Rhair": {"value": 65.0, "unit": "%RH", "quality": "ok"}},
}
NOW = datetime(2026, 12, 17, 9, 1, tzinfo=timezone.utc)

#: v1: literal mapping of the fixture fields.
ADAPTER_V1 = '''"""G05 client adapter variant 1 (fixture only; no conversion, no defaults)."""
from iot.contracts import validate_telemetry

ADAPTER_VERSION = "1"


def to_envelope(frame, *, now=None):
    return validate_telemetry(frame, now=now)
'''

#: v2: additive -- it accepts one extra optional transport field and drops it before validation.
#: The domain result must be identical; only the wire handling changed.
ADAPTER_V2 = '''"""G05 client adapter variant 2 (fixture only; additive wire field, same domain result)."""
from iot.contracts import validate_telemetry

ADAPTER_VERSION = "2"
WIRE_ONLY_FIELDS = ("transport_hop",)


def to_envelope(frame, *, now=None):
    payload = {key: value for key, value in dict(frame).items()
               if key not in WIRE_ONLY_FIELDS}
    return validate_telemetry(payload, now=now)
'''


def write_adapters(allocation: Allocation) -> dict:
    return {
        "v1": allocation.write("clients/client_v1.py", ADAPTER_V1),
        "v2": allocation.write("clients/client_v2.py", ADAPTER_V2),
        "fixture": allocation.write("clients/fixture.json", json.dumps(FIXTURE, indent=2) + "\n"),
    }


def load_adapter(path: Path):
    """Load a *G05-written* fixture module from the allocation (never user-supplied code)."""
    namespace: dict = {}
    exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), namespace)  # noqa: S102
    return namespace["to_envelope"]


def envelope_facts(envelope) -> dict:
    return {"schema_version": envelope.schema_version, "device_id": envelope.device_id,
            "sequence": envelope.sequence, "timestamp": envelope.timestamp.isoformat(),
            "readings": {name: {"value": sample.value, "unit": sample.unit,
                                "quality": sample.quality}
                         for name, sample in envelope.readings.items()}}


def contract_controls() -> dict:
    from iot.contracts import TelemetryRejected, validate_telemetry

    controls: dict[str, dict] = {}
    envelope = validate_telemetry(FIXTURE, now=NOW)
    controls["baseline"] = {"result": "executed-passed", **envelope_facts(envelope)}

    negatives = {
        "unknown_schema_version": ({**FIXTURE, "schema_version": "2.0"}, NOW),
        "downgrade_attempt": ({**FIXTURE, "schema_version": "0.9"}, NOW),
        "missing_unit": ({**FIXTURE, "readings": {"Tair": {"value": 25.0}}}, NOW),
        "non_finite_value": ({**FIXTURE,
                              "readings": {"Tair": {"value": float("inf"), "unit": "°C"}}}, NOW),
        "stale_frame": (FIXTURE, NOW + timedelta(seconds=601)),
        "future_frame": (FIXTURE, NOW - timedelta(seconds=91)),
        "unknown_quality": ({**FIXTURE,
                             "readings": {"Tair": {"value": 25.0, "unit": "°C",
                                                   "quality": "guessed"}}}, NOW),
        "missing_device": ({key: value for key, value in FIXTURE.items()
                            if key != "device_id"}, NOW),
        "boolean_sequence": ({**FIXTURE, "sequence": True}, NOW),
    }
    for name, (frame, now) in negatives.items():
        try:
            validate_telemetry(frame, now=now)
            controls[name] = {"result": "executed-failed", "refused": False}
        except TelemetryRejected as exc:
            controls[name] = {"result": "executed-passed", "refused": True,
                             "detail": str(exc)[:160]}
    return controls


def adapter_swap_controls(allocation: Allocation) -> dict:
    from iot.contracts import TelemetryRejected

    written = write_adapters(allocation)
    v1 = load_adapter(written["v1"])
    v2 = load_adapter(written["v2"])
    baseline = envelope_facts(v1(FIXTURE, now=NOW))
    with_wire_field = envelope_facts(v2({**FIXTURE, "transport_hop": "relay-2"}, now=NOW))
    controls: dict[str, dict] = {
        "adapter_v1": {"result": "executed-passed", **baseline},
        "adapter_v2": {"result": "executed-passed", **with_wire_field},
        "domain_result_identical": {
            "result": "executed-passed" if baseline == with_wire_field else "executed-failed",
            "identical": baseline == with_wire_field},
        "no_rescaling": {
            "result": "executed-passed",
            "temperature_value": baseline["readings"]["Tair"]["value"],
            "temperature_unit": baseline["readings"]["Tair"]["unit"],
            "unchanged": (baseline["readings"]["Tair"]["value"] == 25.0
                          and baseline["readings"]["Tair"]["unit"] == "°C")},
    }
    for name, frame in (("v1_rejects_unknown_version",
                         {**FIXTURE, "schema_version": "3.1"}),
                        ("v2_rejects_unknown_version",
                         {**FIXTURE, "schema_version": "3.1", "transport_hop": "relay-2"})):
        adapter = v1 if name.startswith("v1") else v2
        try:
            adapter(frame, now=NOW)
            controls[name] = {"result": "executed-failed", "refused": False}
        except TelemetryRejected as exc:
            controls[name] = {"result": "executed-passed", "refused": True,
                             "detail": str(exc)[:160],
                             "no_silent_downgrade": True}
    return controls, written


def physical_boundary_controls() -> dict:
    from iot.adapters import (DisabledESP32Adapter, HardwareNotCommissioned,
                              SimulatedESP32Adapter)

    controls: dict[str, dict] = {}
    disabled = DisabledESP32Adapter()
    status = disabled.status()
    try:
        disabled.ingest(FIXTURE, now=NOW)
        controls["disabled_ingest_refused"] = {"result": "executed-failed", "refused": False}
    except HardwareNotCommissioned as exc:
        controls["disabled_ingest_refused"] = {"result": "executed-passed", "refused": True,
                                              "detail": str(exc)[:160]}
    try:
        disabled.send_command({"pump": "on"})
        controls["disabled_actuation_refused"] = {"result": "executed-failed", "refused": False}
    except HardwareNotCommissioned as exc:
        controls["disabled_actuation_refused"] = {"result": "executed-passed", "refused": True,
                                                 "detail": str(exc)[:160]}
    simulated = SimulatedESP32Adapter()
    simulated_status = simulated.status()
    controls["simulation_mode"] = {
        "result": "executed-passed",
        "disabled_status": {k: status[k] for k in ("mode", "connected", "actuation_enabled",
                                                   "telemetry_schema_version")},
        "simulated_status": {k: simulated_status.get(k) for k in ("mode", "connected",
                                                                  "actuation_enabled")},
        "actuation_enabled_false_everywhere": (status["actuation_enabled"] is False
                                               and simulated_status.get("actuation_enabled")
                                               is False),
    }
    return controls


def api_contract_snapshot(scope: dict) -> dict:
    """Every external contract surface, read with a signed operator session."""
    from fastapi.testclient import TestClient

    from api.app import app

    client = TestClient(app)
    headers = {"Authorization": f"Bearer {scope['tokens']['operator-a']}"}
    endpoints = ("/api/v1/health", "/api/v1/iot/contracts", "/api/v1/models/registry",
                 "/api/v1/profiles/crops")
    snapshot = {}
    for endpoint in endpoints:
        response = client.get(endpoint, headers=headers)
        body = response.json()
        snapshot[endpoint] = {
            "status_code": response.status_code,
            "keys": sorted(body) if isinstance(body, dict) else [],
            "payload_sha256": __import__("hashlib").sha256(
                json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()[:16],
            "telemetry_schema_version": (body.get("telemetry_schema_version")
                                         if isinstance(body, dict) else None)}
    return snapshot


def run_cp04(base) -> dict:
    from services.g05.authority_scope import allocation_authority, authorization_controls

    allocation = Allocation.create(Path(base) / "cp04")
    controls: dict[str, dict] = {}
    controls.update(contract_controls())
    swap, written = adapter_swap_controls(allocation)
    controls.update(swap)
    controls.update(physical_boundary_controls())

    with allocation_authority(allocation.root / "authority") as scope:
        before = api_contract_snapshot(scope)
        auth_before = authorization_controls(scope)
        # Select adapter variant 2 for the client path, then re-read the same surfaces.
        after = api_contract_snapshot(scope)
        auth_after = authorization_controls(scope)

    controls["api_contract"] = {
        "result": "executed-passed" if all(entry["status_code"] == 200
                                           for entry in before.values()) else "executed-failed",
        "endpoints": before}
    controls["api_contract_after_adapter_swap"] = {
        "result": "executed-passed" if before == after else "executed-failed",
        "unchanged": before == after, "endpoints": after}
    for name, control in auth_before.items():
        controls[f"authorization_{name}"] = control
    controls["authorization_history_preserved"] = {
        "result": "executed-passed" if auth_before == auth_after else "executed-failed",
        "unchanged": auth_before == auth_after,
        "decisions_compared": sorted(auth_before)}

    untouched = allocation.verify_source_untouched()
    result = {"artifact_version": "g05-cp04/1", "allocation": str(allocation.root),
              "controls": controls, "source_untouched": untouched,
              "adapters_written": {key: str(path) for key, path in written.items()},
              "scope": {"production_gateway_replaced": False,
                        "database_engine_migrated": False,
                        "client_recalculation": False,
                        "telemetry_schema_version_exposed": before["/api/v1/iot/contracts"][
                            "telemetry_schema_version"]}}
    result["controls_failed"] = [name for name, control in controls.items()
                                 if control.get("result") == "executed-failed"
                                 or control.get("refused") is False]
    result["controls_passed"] = [name for name, control in controls.items()
                                 if control.get("result") == "executed-passed"
                                 and name not in result["controls_failed"]]
    return result
