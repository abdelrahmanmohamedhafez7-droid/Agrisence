"""Cross-endpoint integration: confirmed-dose -> scoped store -> independent Rule 4.

Covers farm/plot scoping, daily rollover, reinitialization, duplicate-event
semantics, concurrency, and strict simulation opt-in type validation.
"""
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
import api.app as api_module
from api.app import app
from services.persistence import GreenhouseStore, PersistenceError

NOW = datetime.now(timezone.utc)
FRESH = (NOW - timedelta(seconds=5)).isoformat()


def _payload(farm=None, plot=None, event_id="evt-1", timestamp=None,
             delivered_ml=120.0, moisture_vwc_pct=30.0, **extra):
    p = {
        "crop": "tomato",
        "medium": "peat_perlite",
        "moisture_method": "capacitive_calibrated",
        "event_id": event_id,
        "timestamp": (timestamp or NOW).isoformat(),
        "delivered_ml": delivered_ml,
        "moisture_vwc_pct": moisture_vwc_pct,
    }
    if farm is not None: p["farm"] = farm
    if plot is not None: p["plot"] = plot
    p.update(extra)
    return p


def _patch_store(monkeypatch, tmp_path):
    # Confirmed delivery is a trusted-adapter path: configure + present the token.
    monkeypatch.setenv("AGRISENCE_TRUSTED_ADAPTER_TOKEN", "test-trust-token")
    store = GreenhouseStore(tmp_path / "integration.sqlite3")
    monkeypatch.setattr(api_module, "store", store)
    return store


ADAPTER = {"x-agrisence-trusted-adapter-token": "test-trust-token"}


@pytest.fixture()
def isolated(monkeypatch, tmp_path):
    store = _patch_store(monkeypatch, tmp_path)
    return TestClient(api_module.app), store


# ---------- confirmed-dose -> GET -> scope echo ----------

def test_confirmed_dose_recorded_and_readable_for_same_scope(isolated):
    client, store = isolated
    res = client.post("/api/v1/irrigation/confirmed-dose", json=_payload(farm="al_zahra", plot="A-7"), headers=ADAPTER)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["actuation_enabled"] is False
    assert body["scope"] == {"farm": "al_zahra", "plot": "A-7"}
    assert body["state"]["daily_used_ml"] == 120.0

    state = client.get("/api/v1/irrigation/state", params={
        "crop": "tomato", "medium": "peat_perlite",
        "moisture_method": "capacitive_calibrated",
        "farm": "al_zahra", "plot": "A-7",
        "local_datetime": NOW.isoformat(),
    })
    assert state.status_code == 200, state.text
    assert state.json()["persisted"] is True
    assert state.json()["state"]["daily_used_ml"] == 120.0
    assert state.json()["scope"] == {"farm": "al_zahra", "plot": "A-7"}


def test_confirmed_dose_does_not_leak_across_farms_and_plots(isolated):
    client, store = isolated
    client.post("/api/v1/irrigation/confirmed-dose", json=_payload(farm="al_zahra", plot="A-7", event_id="evt-farm-a"), headers=ADAPTER)
    res = client.get("/api/v1/irrigation/state", params={
        "crop": "tomato", "medium": "peat_perlite",
        "moisture_method": "capacitive_calibrated",
        "farm": "other_farm", "plot": "B-2",
        "local_datetime": NOW.isoformat(),
    })
    assert res.json()["persisted"] is False
    res = client.get("/api/v1/irrigation/state", params={
        "crop": "tomato", "medium": "peat_perlite",
        "moisture_method": "capacitive_calibrated",
        "farm": "al_zahra", "plot": "B-2",
        "local_datetime": NOW.isoformat(),
    })
    assert res.json()["persisted"] is False


def test_duplicate_event_is_idempotent_within_same_scope(isolated):
    client, store = isolated
    res = client.post("/api/v1/irrigation/confirmed-dose", json=_payload(farm="al_zahra", plot="A-7", event_id="dup-1"), headers=ADAPTER)
    first = res.json()
    res = client.post("/api/v1/irrigation/confirmed-dose", json=_payload(farm="al_zahra", plot="A-7", event_id="dup-1"), headers=ADAPTER)
    second = res.json()
    assert first["state"]["duplicate"] is False
    assert second["state"]["duplicate"] is True
    assert second["state"]["daily_used_ml"] == 120.0  # counted once


def test_duplicate_event_across_scopes_is_deterministic_not_silent_dup(isolated):
    client, store = isolated
    client.post("/api/v1/irrigation/confirmed-dose", json=_payload(farm="al_zahra", plot="A-7", event_id="shared-evt"), headers=ADAPTER)
    res = client.post("/api/v1/irrigation/confirmed-dose", json=_payload(farm="other_farm", plot="B-2", event_id="shared-evt"), headers=ADAPTER)
    assert res.status_code == 422
    assert "different" in res.json()["detail"] or "scope" in res.json()["detail"]


def test_confirmed_dose_rejects_blank_farm_and_plot(isolated):
    client, store = isolated
    res = client.post("/api/v1/irrigation/confirmed-dose", json=_payload(farm="   ", event_id="evt-blank"), headers=ADAPTER)
    assert res.status_code == 422
    res = client.get("/api/v1/irrigation/state", params={
        "crop": "tomato", "farm": " ",
    })
    assert res.status_code == 422


# ---------- persistence across reinitialization + rollover ----------

def test_state_persists_across_store_reinitialization(tmp_path):
    db = tmp_path / "restart.sqlite3"
    store1 = GreenhouseStore(db)
    store1.record_confirmed_irrigation(
        "tomato", "peat_perlite", "capacitive_calibrated", "evt-restart",
        NOW, 150.0, 32.0, farm="al_zahra", plot="A-7")
    store2 = GreenhouseStore(db)  # fresh instance = process restart
    state = store2.get_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated",
                                         NOW.date(), farm="al_zahra", plot="A-7")
    assert state["daily_used_ml"] == 150.0
    assert state["last_dose_ml"] == 150.0


def test_daily_rollover_resets_usage(tmp_path):
    store = GreenhouseStore(tmp_path / "rollover.sqlite3")
    day_before = NOW - timedelta(days=1)
    store.record_confirmed_irrigation(
        "tomato", "peat_perlite", "capacitive_calibrated", "evt-old",
        day_before, 150.0, 32.0, farm="al_zahra", plot="A-7")
    state = store.get_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated",
                                        NOW.date(), farm="al_zahra", plot="A-7")
    assert state["daily_used_ml"] == 0.0
    assert state["daily_date"] == NOW.date().isoformat()


def test_unscoped_legacy_key_preserved(tmp_path):
    store = GreenhouseStore(tmp_path / "legacy.sqlite3")
    store.record_confirmed_irrigation(
        "tomato", "peat_perlite", "capacitive_calibrated", "legacy-evt",
        NOW, 100.0, 28.0)
    state = store.get_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated", NOW.date())
    assert state["daily_used_ml"] == 100.0


# ---------- concurrency ----------

def test_concurrent_duplicate_events_apply_once(tmp_path):
    store = GreenhouseStore(tmp_path / "race.sqlite3")
    results = []
    errors = []

    def worker():
        try:
            state = store.record_confirmed_irrigation(
                "tomato", "peat_perlite", "capacitive_calibrated", "race-evt",
                NOW, 100.0, 30.0, farm="al_zahra", plot="A-7")
            results.append(state)
        except Exception as exc:  # a race loser is expected
            errors.append(str(exc))

    threads = [threading.Thread(target=worker) for _ in range(12)]
    for t in threads: t.start()
    for t in threads: t.join()
    assert results, errors
    # Exactly one non-duplicate record
    counted = [r for r in results if r.get("duplicate") is False]
    duplicates = [r for r in results if r.get("duplicate") is True]
    assert len(counted) == 1
    assert len(duplicates) >= 1
    final = store.get_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated",
                                        NOW.date(), farm="al_zahra", plot="A-7")
    assert final["daily_used_ml"] == 100.0


def test_concurrent_distinct_events_accumulate_correctly(tmp_path):
    store = GreenhouseStore(tmp_path / "race2.sqlite3")

    def worker(n):
        store.record_confirmed_irrigation(
            "tomato", "peat_perlite", "capacitive_calibrated", f"race-evt-{n}",
            NOW, 10.0, 30.0, farm="al_zahra", plot="A-7")

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    for t in threads: t.start()
    for t in threads: t.join()
    final = store.get_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated",
                                        NOW.date(), farm="al_zahra", plot="A-7")
    assert final["daily_used_ml"] == 80.0


# ---------- simulation opt-in type validation ----------

def _monitor_payload(irrigation_block, **overrides):
    payload = {
        "environment": "greenhouse",
        "scenario": "monitor_existing_crop",
        "crop": "tomato",
        "stage": "vegetative",
        "irrigation": irrigation_block,
    }
    payload.update(overrides)
    return payload


def _base_block(**overrides):
    block = {
        "medium": "peat_perlite",
        "moisture_method": "capacitive_calibrated",
        "moisture": {"value": 30.0, "unit": "%VWC", "timestamp": FRESH,
                     "method": "capacitive_calibrated"},
        "water_level": {"value": 80.0, "unit": "%", "timestamp": FRESH},
        "dose": {"dose_ml": 150, "wait_s": 300, "max_cycle_ml": 300,
                 "max_daily_ml": 500, "max_run_s": 600, "flow_ml_per_min": 20},
    }
    block.update(overrides)
    return block


@pytest.mark.parametrize("flag_value", ["yes", "true", "false", "1", 1, 0, None, [], {}])
def test_simulation_flag_must_be_literal_bool(isolated, flag_value):
    client, _ = isolated
    block = _base_block(simulation=flag_value, simulation_confirmed=True)
    res = client.post("/api/v1/workflow/evaluate", json=_monitor_payload(block))
    assert res.status_code == 422


@pytest.mark.parametrize("flag_value", ["yes", "true", "false", "1", 1, 0, None, [], {}])
def test_simulation_confirmed_must_be_literal_bool(isolated, flag_value):
    client, _ = isolated
    block = _base_block(simulation=True, simulation_confirmed=flag_value)
    res = client.post("/api/v1/workflow/evaluate", json=_monitor_payload(block))
    assert res.status_code == 422


def test_simulation_confirmed_without_simulation_is_ambiguous(isolated):
    client, _ = isolated
    block = _base_block(simulation=False, simulation_confirmed=True)
    res = client.post("/api/v1/workflow/evaluate", json=_monitor_payload(block))
    assert res.status_code == 422


def test_explicit_false_is_accepted_not_a_simulation_request(isolated):
    client, _ = isolated
    block = _base_block(simulation=False, simulation_confirmed=False)
    res = client.post("/api/v1/workflow/evaluate", json=_monitor_payload(block))
    assert res.status_code == 200
    data = res.json()
    assert data["rule4_independent"]["simulated"] is False


def test_literal_true_pair_enables_simulation(isolated):
    client, _ = isolated
    block = _base_block(simulation=True, simulation_confirmed=True)
    res = client.post("/api/v1/workflow/evaluate", json=_monitor_payload(block))
    assert res.status_code == 200
    data = res.json()
    assert data["rule4_independent"]["simulated"] is True


# ---------- confirmed-dose -> persisted -> independent Rule 4 integration ----------

def test_confirmed_dose_flows_into_shared_scope_state(monkeypatch, tmp_path):
    # Reproduce the cross-endpoint integration:
    # 1) trusted control layer confirms a production delivery for farm/plot;
    # 2) independent Rule 4 for the same scope reads its OWN authority — the
    #    simulation ledger — never the production ledger. Production confirmations
    #    never leak into a software-only simulation decision (P0-9).
    store = _patch_store(monkeypatch, tmp_path)
    client = TestClient(api_module.app)

    dose_time = NOW - timedelta(seconds=20)
    moisture_time = NOW - timedelta(seconds=5)
    rec = client.post("/api/v1/irrigation/confirmed-dose", json=_payload(
        farm="al_zahra", plot="A-7", event_id="integration-evt",
        timestamp=dose_time, delivered_ml=420.0, moisture_vwc_pct=30.0), headers=ADAPTER)
    assert rec.status_code == 200, rec.text

    # The confirmed delivery is recorded in the PRODUCTION ledger.
    production_state = store.get_irrigation_state(
        "tomato", "peat_perlite", "capacitive_calibrated", NOW.date(),
        farm="al_zahra", plot="A-7")
    assert production_state is not None
    assert float(production_state["daily_used_ml"]) == 420.0

    block = _base_block(
        farm="al_zahra", plot="A-7",
        simulation=True, simulation_confirmed=True,
        moisture={"value": 31.0, "unit": "%VWC", "timestamp": moisture_time.isoformat(),
                  "method": "capacitive_calibrated"},
        dose={"dose_ml": 150, "wait_s": 10, "max_cycle_ml": 500,
              "max_daily_ml": 500, "max_run_s": 600, "flow_ml_per_min": 20},
    )
    res = client.post("/api/v1/workflow/evaluate",
                      json=_monitor_payload(block))
    assert res.status_code == 200, res.text
    data = res.json()
    rule4 = data["rule4_independent"]
    assert rule4["evaluated"] is True
    assert rule4["farm"] == "al_zahra"
    assert rule4["plot"] == "A-7"
    # Simulation authority: empty simulation ledger — never the production ledger.
    assert rule4["state_source"] == "simulation_ledger"
    assert rule4["client_state_claim"]["authoritative_state_used"] == "simulation_ledger"
    assert rule4["simulation_projection"]["delivered_lifetime_ml"] == 0.0
    # The simulation ledger is empty, so the full 150 ml dose is recommended —
    # the production-confirmed 420 ml does NOT reduce it.
    assert rule4["details"]["decision"] == "irrigate_recommended"
    assert rule4["details"]["dose_ml"] == pytest.approx(150.0)
    assert rule4["details"]["simulated"] is True


def test_simulation_recommendation_is_never_recorded_as_delivery(monkeypatch, tmp_path):
    store = _patch_store(monkeypatch, tmp_path)
    client = TestClient(api_module.app)

    payload = _monitor_payload(_base_block(
        simulation=True, simulation_confirmed=True))
    res = client.post("/api/v1/workflow/evaluate", json=payload)
    assert res.status_code == 200
    # No delivery recording happened as a side effect.
    assert store.get_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated",
                                      NOW.date()) is None
