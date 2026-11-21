"""Blocker 2: confirmed delivery requires a trusted adapter.

Contract (never weaken):
  * POST /api/v1/irrigation/confirmed-dose is a genuinely-trusted path.
    A caller that cannot present the configured trusted adapter token gets
    403 and no authoritative delivery event is written.
  * Farm/plot scope is NOT authentication: a scoped caller with no token
    is still untrusted.
  * When the token is configured and presented correctly, the existing
    authoritative recording path is retained: event idempotency, scope
    isolation, timezone handling, out-of-order handling, duplicate replay.
  * Missing/wrong auth rejects without modifying SQLite events or state.
  * The endpoint never accepts simulation recommendations as confirmed delivery.
  * Hardware actuation remains disabled.
"""
import json
from datetime import datetime, timezone, timedelta

import pytest
from fastapi.testclient import TestClient

import api.app as api_module
from services.persistence import GreenhouseStore

NOW = datetime.now(timezone.utc)
FRESH = (NOW - timedelta(seconds=5)).isoformat()
ADAPTER = {"x-agrisence-trusted-adapter-token": "test-trust-token"}


def _client(monkeypatch, tmp_path, token="test-trust-token"):
    monkeypatch.setenv("AGRISENCE_TRUSTED_ADAPTER_TOKEN", token)
    store = GreenhouseStore(tmp_path / "confirmed_dose_trust.sqlite3")
    monkeypatch.setattr(api_module, "store", store)
    return TestClient(api_module.app), store


def _payload(event_id="evt-1", farm=None, plot=None, delivered_ml=120.0, timestamp=None):
    p = {
        "crop": "tomato",
        "medium": "peat_perlite",
        "moisture_method": "capacitive_calibrated",
        "event_id": event_id,
        "timestamp": (timestamp or NOW).isoformat(),
        "delivered_ml": delivered_ml,
        "moisture_vwc_pct": 30.0,
    }
    if farm is not None: p["farm"] = farm
    if plot is not None: p["plot"] = plot
    return p


def _event_count(store):
    conn = store._connect()
    try:
        return conn.execute("SELECT count(*) AS c FROM irrigation_events").fetchone()["c"]
    finally:
        conn.close()


# ---------- untrusted rejection, no mutation ----------

def test_missing_token_rejected_without_writing_event(tmp_path, monkeypatch):
    client, store = _client(monkeypatch, tmp_path)
    res = client.post("/api/v1/irrigation/confirmed-dose", json=_payload())
    assert res.status_code == 403
    assert _event_count(store) == 0
    assert store.get_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated",
                                      NOW.date()) is None


def test_wrong_token_rejected_without_writing_event(tmp_path, monkeypatch):
    client, store = _client(monkeypatch, tmp_path)
    res = client.post("/api/v1/irrigation/confirmed-dose",
                      json=_payload(),
                      headers={"x-agrisence-trusted-adapter-token": "wrong-token"})
    assert res.status_code == 403
    assert _event_count(store) == 0
    assert store.get_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated",
                                      NOW.date()) is None


def test_fail_closed_when_no_token_is_configured(tmp_path, monkeypatch):
    monkeypatch.delenv("AGRISENCE_TRUSTED_ADAPTER_TOKEN", raising=False)
    store = GreenhouseStore(tmp_path / "closed.sqlite3")
    monkeypatch.setattr(api_module, "store", store)
    client = TestClient(api_module.app)
    res = client.post("/api/v1/irrigation/confirmed-dose",
                      json=_payload(),
                      headers=ADAPTER)
    assert res.status_code == 403
    assert _event_count(store) == 0


def test_scoped_caller_without_token_is_still_untrusted(tmp_path, monkeypatch):
    client, store = _client(monkeypatch, tmp_path)
    res = client.post("/api/v1/irrigation/confirmed-dose",
                      json=_payload(farm="farm-a", plot="plot-1"))
    assert res.status_code == 403
    assert _event_count(store) == 0
    assert store.get_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated",
                                      NOW.date(), farm="farm-a", plot="plot-1") is None


# ---------- trusted path retained ----------

def test_trusted_adapter_records_delivery_with_idempotency(tmp_path, monkeypatch):
    client, store = _client(monkeypatch, tmp_path)
    first = client.post("/api/v1/irrigation/confirmed-dose", json=_payload(event_id="evt-dup"),
                        headers=ADAPTER)
    assert first.status_code == 200, first.text
    assert first.json()["actuation_enabled"] is False
    second = client.post("/api/v1/irrigation/confirmed-dose", json=_payload(event_id="evt-dup"),
                         headers=ADAPTER)
    assert second.status_code == 200, second.text
    assert second.json()["state"]["duplicate"] is True
    assert second.json()["state"]["daily_used_ml"] == 120.0  # counted once


def test_trusted_adapter_scope_isolation_and_duplicate_across_scopes(tmp_path, monkeypatch):
    client, store = _client(monkeypatch, tmp_path)
    r = client.post("/api/v1/irrigation/confirmed-dose",
                    json=_payload(event_id="shared-evt", farm="farm-a", plot="plot-1"),
                    headers=ADAPTER)
    assert r.status_code == 200, r.text
    # same event_id in another scope is a conflict, not a silent duplicate
    r2 = client.post("/api/v1/irrigation/confirmed-dose",
                     json=_payload(event_id="shared-evt", farm="farm-b", plot="plot-1"),
                     headers=ADAPTER)
    assert r2.status_code == 422
    # farm-a scope read-back is intact
    state = store.get_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated",
                                       NOW.date(), farm="farm-a", plot="plot-1")
    assert state["daily_used_ml"] == 120.0


def test_trusted_adapter_out_of_order_event_does_not_roll_back(tmp_path, monkeypatch):
    client, store = _client(monkeypatch, tmp_path)
    # today's delivery recorded first (newest)
    res = client.post("/api/v1/irrigation/confirmed-dose",
                      json=_payload(event_id="evt-new", delivered_ml=200.0,
                                    timestamp=NOW - timedelta(minutes=5)),
                      headers=ADAPTER)
    assert res.status_code == 200, res.text
    # a yesterday event arrives afterwards: recorded, never rolled back
    res = client.post("/api/v1/irrigation/confirmed-dose",
                      json=_payload(event_id="evt-old", delivered_ml=150.0,
                                    timestamp=NOW - timedelta(days=1)),
                      headers=ADAPTER)
    assert res.status_code == 200, res.text
    state = res.json()["state"]
    assert state["event_recorded"]["out_of_order"] is True
    assert state["daily_date"] == NOW.date().isoformat()
    assert state["daily_used_ml"] == 200.0  # never reduced
    assert state["cycle_used_ml"] == 350.0  # conservative cumulative total
    assert state["last_dose_time"] is not None


def test_trusted_adapter_response_marks_actuation_disabled(tmp_path, monkeypatch):
    client, store = _client(monkeypatch, tmp_path)
    res = client.post("/api/v1/irrigation/confirmed-dose", json=_payload(), headers=ADAPTER)
    assert res.status_code == 200
    assert res.json()["actuation_enabled"] is False


def test_simulation_recommendation_still_never_becomes_confirmed_delivery(tmp_path, monkeypatch):
    # A simulation recommendation from the workflow endpoint is never recorded
    # as a confirmed delivery, no matter what route is exercised.
    client, store = _client(monkeypatch, tmp_path)
    res = client.post("/api/v1/workflow/evaluate", json={
        "environment": "greenhouse",
        "scenario": "monitor_existing_crop",
        "crop": "tomato",
        "irrigation": {
            "medium": "peat_perlite", "moisture_method": "capacitive_calibrated",
            "farm": "al_zahra", "plot": "A-7",
            "moisture": {"value": 31.0, "unit": "%VWC", "timestamp": FRESH,
                         "method": "capacitive_calibrated"},
            "water_level": {"value": 80.0, "unit": "%", "timestamp": FRESH},
            "dose": {"dose_ml": 150, "wait_s": 10, "max_cycle_ml": 500,
                     "max_daily_ml": 500, "max_run_s": 600, "flow_ml_per_min": 20},
            "simulation": True, "simulation_confirmed": True,
        },
    })
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["rule4_independent"]["simulated"] is True
    # and the trusted confirmed-dose endpoint is still never alarmed by it
    assert _event_count(store) == 0
    assert store.get_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated",
                                      NOW.date(), farm="al_zahra", plot="A-7") is None
