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
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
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


def _assert_out_of_order_contract(tmp_path, monkeypatch, *, newest, older, expected_daily):
    # Fixed historical times cannot violate the store's >now+60s future gate.
    # The default store timezone is trusted UTC, never the submitted offset.
    client, store = _client(monkeypatch, tmp_path)
    assert store.trusted_tz == timezone.utc
    latest = client.post("/api/v1/irrigation/confirmed-dose",
                         json=_payload(event_id="evt-new", delivered_ml=200.0, timestamp=newest),
                         headers=ADAPTER)
    assert latest.status_code == 200, latest.text
    assert latest.json()["actuation_enabled"] is False
    latest_time = latest.json()["state"]["last_dose_time"]
    assert datetime.fromisoformat(latest_time).astimezone(timezone.utc) == newest
    res = client.post("/api/v1/irrigation/confirmed-dose",
                      json=_payload(event_id="evt-old", delivered_ml=150.0, timestamp=older),
                      headers=ADAPTER)
    assert res.status_code == 200, res.text
    assert res.json()["actuation_enabled"] is False
    state = res.json()["state"]
    assert state["event_recorded"]["out_of_order"] is True
    assert state["daily_date"] == newest.astimezone(store.trusted_tz).date().isoformat()
    assert state["daily_used_ml"] == expected_daily
    assert state["cycle_used_ml"] == 350.0
    assert state["last_dose_time"] == latest_time
    assert _event_count(store) == 2
    # The same payload without the configured token never creates an event.
    denied = client.post("/api/v1/irrigation/confirmed-dose",
                         json=_payload(event_id="evt-untrusted", timestamp=older))
    assert denied.status_code == 403
    assert _event_count(store) == 2


def test_trusted_adapter_out_of_order_event_does_not_roll_back(tmp_path, monkeypatch):
    reference = datetime(2020, 1, 2, 12, 0, tzinfo=timezone.utc)
    _assert_out_of_order_contract(tmp_path, monkeypatch,
        newest=reference-timedelta(minutes=5), older=reference-timedelta(days=1), expected_daily=200.0)


def test_trusted_adapter_same_day_out_of_order_accumulates(tmp_path, monkeypatch):
    reference = datetime(2020, 1, 2, 12, 0, tzinfo=timezone.utc)
    _assert_out_of_order_contract(tmp_path, monkeypatch,
        newest=reference-timedelta(minutes=5), older=reference-timedelta(minutes=10), expected_daily=350.0)


def test_trusted_adapter_utc_midnight_out_of_order_uses_latest_delivery_day(tmp_path, monkeypatch):
    # At 00:03, the former NOW-5m newest event was on the previous UTC day.
    reference = datetime(2020, 1, 2, 0, 3, tzinfo=timezone.utc)
    # Both actual delivery timestamps fall on January 1, hence both count.
    _assert_out_of_order_contract(tmp_path, monkeypatch,
        newest=reference-timedelta(minutes=5), older=reference-timedelta(days=1), expected_daily=350.0)


def test_trusted_adapter_midnight_crossing_events_keep_latest_day(tmp_path, monkeypatch):
    reference = datetime(2020, 1, 2, 0, 3, tzinfo=timezone.utc)
    _assert_out_of_order_contract(tmp_path, monkeypatch,
        newest=reference-timedelta(minutes=1), older=reference-timedelta(minutes=5), expected_daily=200.0)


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
