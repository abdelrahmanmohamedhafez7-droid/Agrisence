"""P0-2: untrusted state replacement is closed.

These tests prove that a normal untrusted API caller cannot reset authoritative
irrigation consumption, lower counters, change cooldown history, or forge
last-dose information through PUT /api/v1/irrigation/state:

  * without a trusted adapter header -> 403 and the authoritative record is
    unchanged;
  * with a wrong/missing trusted adapter header -> 403 and the authoritative
    record is unchanged;
  * with the trusted token configured but not presented -> 403;
  * with the trusted token configured and presented correctly -> 200/422 (the
    expected trusted path).

Farm/plot scope is NOT authentication: a scoped caller with no trusted token
is still untrusted.
"""
from datetime import datetime, timezone, timedelta

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
import api.app as api_module
from services.persistence import GreenhouseStore


def _fresh_client(tmp_path, monkeypatch):
    monkeypatch.setattr(api_module, "store", GreenhouseStore(tmp_path / "p0_2.sqlite3"))
    return TestClient(api_module.app)


def _put_payload(state):
    return {
        "crop": "tomato", "medium": "peat_perlite", "moisture_method": "capacitive_calibrated",
        "state": state,
    }


def _persist_trusted(client, monkeypatch, token="test-trust-token"):
    """Persist a non-trivial authoritative state via the trusted adapter PUT."""
    monkeypatch.setenv("AGRISENCE_TRUSTED_ADAPTER_TOKEN", token)
    headers = {"x-agrisence-trusted-adapter-token": token}
    response = client.put("/api/v1/irrigation/state",
                          json=_put_payload({"daily_used_ml": 300.0, "cycle_used_ml": 600.0,
                                             "irrigating": False}),
                          headers=headers)
    assert response.status_code == 200, response.text
    return response


def test_untrusted_put_cannot_reset_authoritative_consumption(tmp_path, monkeypatch):
    client = _fresh_client(tmp_path, monkeypatch)
    _persist_trusted(client, monkeypatch)

    # Untrusted attempt: no header at all.
    hungry = client.put("/api/v1/irrigation/state", json=_put_payload(
        {"daily_used_ml": 5.0, "cycle_used_ml": 5.0, "irrigating": False}))
    assert hungry.status_code == 403, hungry.text
    state = api_module.store.get_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated",
                                                datetime.now(timezone.utc).date())
    assert state["daily_used_ml"] == 300.0
    assert state["cycle_used_ml"] == 600.0


def test_wrong_token_is_rejected_and_authoritative_state_is_unchanged(tmp_path, monkeypatch):
    client = _fresh_client(tmp_path, monkeypatch)
    _persist_trusted(client, monkeypatch)

    # A scoped caller with a wrong token is still untrusted (scope != auth).
    response = client.put("/api/v1/irrigation/state",
                         json=_put_payload({"daily_used_ml": 1.0, "cycle_used_ml": 1.0,
                                             "irrigating": False}),
                         headers={"x-agrisence-trusted-adapter-token": "wrong-token"})
    assert response.status_code == 403, response.text
    state = api_module.store.get_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated",
                                                datetime.now(timezone.utc).date())
    assert state["daily_used_ml"] == 300.0


def test_fail_closed_when_no_token_is_configured(tmp_path, monkeypatch):
    client = _fresh_client(tmp_path, monkeypatch)
    monkeypatch.delenv("AGRISENCE_TRUSTED_ADAPTER_TOKEN", raising=False)

    response = client.put("/api/v1/irrigation/state",
                         json=_put_payload({"daily_used_ml": 1.0, "cycle_used_ml": 1.0,
                                             "irrigating": False}),
                         headers={"x-agrisence-trusted-adapter-token": "anything"})
    assert response.status_code == 403, response.text
    assert "not configured" in response.json()["detail"]


def test_untrusted_caller_cannot_forge_last_dose_or_cooldown_history(tmp_path, monkeypatch):
    client = _fresh_client(tmp_path, monkeypatch)
    monkeypatch.setenv("AGRISENCE_TRUSTED_ADAPTER_TOKEN", "test-trust-token")
    adapter = {"x-agrisence-trusted-adapter-token": "test-trust-token"}
    # Seed an authoritative record that carries genuine last-dose history.
    seed = client.put("/api/v1/irrigation/state",
                      json=_put_payload({"daily_used_ml": 120.0, "cycle_used_ml": 500.0,
                                         "irrigating": False, "last_dose_ml": 120.0,
                                         "last_dose_time": "2026-11-19T10:00:00+00:00"}),
                      headers=adapter)
    assert seed.status_code == 200, seed.text

    # Untrusted attempt to forge last-dose/cooldown history: no header.
    forged = client.put("/api/v1/irrigation/state",
                        json=_put_payload({"daily_used_ml": 0.0, "cycle_used_ml": 0.0,
                                             "irrigating": False, "last_dose_ml": 99999.0,
                                             "last_dose_time": "2026-11-20T12:00:00+00:00"}))
    assert forged.status_code == 403, forged.text
    stored = api_module.store.get_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated",
                                                  datetime.now(timezone.utc).date())
    assert stored["daily_used_ml"] == 120.0
    assert stored["cycle_used_ml"] == 500.0
    assert stored["last_dose_ml"] == 120.0


def test_get_endpoint_rejects_future_dated_selector(tmp_path, monkeypatch):
    client = _fresh_client(tmp_path, monkeypatch)
    # Seed a state trusted-side so we can compare before/after.
    _persist_trusted(client, monkeypatch)
    future = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()

    response = client.get("/api/v1/irrigation/state", params={
        "crop": "tomato", "medium": "peat_perlite", "moisture_method": "capacitive_calibrated",
        "local_datetime": future,
    })
    assert response.status_code == 422, response.text
    # A read can never rewrite the authoritative record.
    stored = api_module.store.get_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated",
                                                  datetime.now(timezone.utc).date())
    assert stored["daily_used_ml"] == 300.0


def test_get_endpoint_read_does_not_rewrite_authoritative_state(tmp_path, monkeypatch):
    client = _fresh_client(tmp_path, monkeypatch)
    _persist_trusted(client, monkeypatch)

    # Read the state for a newer (not-yet-persisted) day via the trusted-clock
    # selector: a read must not rewrite history.
    response = client.get("/api/v1/irrigation/state", params={
        "crop": "tomato", "medium": "peat_perlite", "moisture_method": "capacitive_calibrated",
        "local_datetime": datetime.now(timezone.utc).isoformat(),
    })
    assert response.status_code == 200, response.text
    # No persisted rollover: the stored record is unchanged and the read-only
    # derived view is not persisted.
    stored = api_module.store.get_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated",
                                                  datetime.now(timezone.utc).date())
    assert stored["daily_used_ml"] == 300.0
    assert "rollover_pending" not in stored
    assert "state_basis" not in stored
