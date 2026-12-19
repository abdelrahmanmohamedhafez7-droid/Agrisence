"""G06-S02-R1 CP03 — the trusted internal adapter boundary, qualified instead of assumed.

S02 left fifteen model/climate controls blocked with `403 a trusted internal adapter credential
is required for this route`. The boundary itself is correct and stays exactly as it is: scope is
a partition key, and a genuinely internal adapter proves itself with a deployment-configured
shared secret in `x-agrisence-trusted-adapter-token`. What S02 could not do was *provision* one,
so the climate path was never exercised.

These controls provision an allocation-local credential (never a production one, never printed),
drive the real six-reading telemetry cycle through the real application, and prove the refusals
on both sides of it:

* no token at all                → 403, and no reading is accepted;
* a human session alone          → 403 (a session is not an internal adapter);
* a wrong token                  → 403 (constant-time comparison, no near-miss);
* the provisioned token          → the six readings land and the cycle completes.

Nothing here relaxes the boundary, and nothing here fabricates telemetry: the readings are
generated values, labelled as such, and the cycle's own checks decide what they mean.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import pytest

from tests import trusted_adapter_support
from tests.g01_test_support import anonymous_client, authenticated_client

LANE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _app(tmp_path, monkeypatch):
    import api.app as api_module
    from services.persistence import GreenhouseStore

    monkeypatch.setattr(api_module, "predictor", None)
    monkeypatch.setattr(api_module, "crop_router", None)
    monkeypatch.setattr(api_module, "models_loaded", False)
    monkeypatch.setattr(api_module, "store",
                        GreenhouseStore(os.path.join(str(tmp_path), "adapter.sqlite3")))
    return api_module


def _readings(n: int = 6, *, farm: str | None = None, plot: str | None = None) -> list[dict]:
    """Generated (not measured) telemetry at a five-minute cadence, as the adapter would send."""
    start = datetime.now(timezone.utc) - timedelta(minutes=5 * (n - 1))
    payloads = []
    for index in range(n):
        payload = {
            "Tair": 23.5 + 0.1 * index, "Rhair": 78.0 + 0.1 * index, "CO2air": 435,
            "VentLee": 0, "Ventwind": 0,
            "timestamp": (start + timedelta(minutes=5 * index)).isoformat(),
            "external": {"Tout": 18.5, "Rhout": 82.0, "Windsp": 2.5, "Rain": 0, "Iglob": 100},
        }
        if farm is not None:
            payload["farm"], payload["plot"] = farm, plot
        payloads.append(payload)
    return payloads


def _buffered(api_module) -> int:
    """How many readings the application actually admitted, across every scope buffer."""
    api_module.buffer.clear() if False else None
    total = len(api_module.buffer)
    for buffered in getattr(api_module, "_buffers", {}).values():
        total += len(buffered)
    return total


def test_an_anonymous_caller_cannot_ingest_telemetry(tmp_path, monkeypatch):
    api_module = _app(tmp_path, monkeypatch)
    trusted_adapter_support.adapter_headers(monkeypatch)      # configured, but not presented
    client = anonymous_client(api_module.app)
    response = client.post("/api/v1/readings", json=_readings(1)[0])
    assert response.status_code == 403, response.text
    assert "trusted internal adapter credential" in response.text
    assert _buffered(api_module) == 0


def test_a_human_session_is_not_an_internal_adapter(tmp_path, monkeypatch):
    """The decisive separation: a real, authorized session still cannot replace telemetry."""
    api_module = _app(tmp_path, monkeypatch)
    trusted_adapter_support.adapter_headers(monkeypatch)
    client = authenticated_client(api_module.app)
    response = client.post("/api/v1/readings", json=_readings(1)[0])
    assert response.status_code == 403, response.text
    assert "trusted internal adapter credential" in response.text
    assert _buffered(api_module) == 0


def test_a_wrong_adapter_token_is_refused(tmp_path, monkeypatch):
    api_module = _app(tmp_path, monkeypatch)
    trusted_adapter_support.adapter_headers(monkeypatch)
    client = anonymous_client(
        api_module.app,
        headers={trusted_adapter_support.HEADER: trusted_adapter_support.new_token()})
    response = client.post("/api/v1/readings", json=_readings(1)[0])
    assert response.status_code == 403, response.text
    assert _buffered(api_module) == 0


def test_an_unconfigured_deployment_refuses_every_external_caller(tmp_path, monkeypatch):
    """No configured secret means no door — fail closed, not open."""
    api_module = _app(tmp_path, monkeypatch)
    monkeypatch.delenv(trusted_adapter_support.ENVIRONMENT, raising=False)
    client = anonymous_client(
        api_module.app,
        headers={trusted_adapter_support.HEADER: trusted_adapter_support.new_token()})
    response = client.post("/api/v1/readings", json=_readings(1)[0])
    assert response.status_code == 403, response.text
    assert _buffered(api_module) == 0


def test_the_six_reading_simulated_telemetry_cycle_completes_for_the_trusted_adapter(tmp_path,
                                                                                   monkeypatch):
    api_module = _app(tmp_path, monkeypatch)
    headers = trusted_adapter_support.adapter_headers(monkeypatch)
    # Two different credentials for two different boundaries: the adapter proves ingestion,
    # the human session proves the evaluation that consumes it.
    client = authenticated_client(api_module.app, headers=headers)

    for payload in _readings(6, farm="r1-adapter-farm", plot="r1-adapter-plot"):
        response = client.post("/api/v1/readings", json=payload)
        assert response.status_code == 200, response.text
    assert _buffered(api_module) == 6

    cycle = client.post("/api/v1/cycle",
                        json={"crop": "tomato", "stage": "vegetative",
                              "farm": "r1-adapter-farm", "plot": "r1-adapter-plot"})
    assert cycle.status_code == 200, cycle.text
    body = cycle.json()
    assert body.get("status") == "completed", body
    # The credential must never come back out of the application.
    assert headers[trusted_adapter_support.HEADER] not in cycle.text
