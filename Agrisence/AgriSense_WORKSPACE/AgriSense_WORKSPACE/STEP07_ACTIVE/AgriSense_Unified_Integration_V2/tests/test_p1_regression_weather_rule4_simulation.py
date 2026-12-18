"""P1 regression tests: weather provenance/freshness, Rule 4 simulation mode,
persistent irrigation-state isolation, and no-duplicate-Rule-4 guards.

These tests are written against the *current* (corrected) contracts and never
re-pin the production registry. Provisional irrigation thresholds are never
treated as verified here.
"""
import copy
import io
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
from rules.common import Reading
from rules.rule4_dynamic import greenhouse_irrigation_decision
import api.app as api_module
import api.unified_workflow as workflow_module
from api.app import app
from services.persistence import GreenhouseStore
from services.weather_provider import (
    HttpWeatherProvider, FixtureWeatherProvider,
    normalize_injected_weather, resolve_weather,
)
from services.rule4_simulation import (
    Rule4SimulationError, load_simulation_thresholds,
    simulation_irrigation_decision, simulation_profile_for,
    DEFAULT_SIMULATION_CONFIG,
)

client = TestClient(app)
NOW = datetime.now(timezone.utc)
FRESH = (NOW - timedelta(seconds=5)).isoformat()


# ============ Weather provider: injected normalization ============

def test_injected_weather_without_timestamp_is_unverified_not_fresh():
    res = normalize_injected_weather({"air_temperature_c": 28.5})
    assert res["status"] == "unverified"
    assert res["provenance_note"] == "request_payload_timestamp_unverified"
    assert res.get("fetched_at") is None
    assert res.get("freshness_s") is None


def test_injected_weather_with_fresh_timestamp_is_fresh():
    res = normalize_injected_weather({"air_temperature_c": 28.5, "timestamp": FRESH})
    assert res["status"] == "fresh"
    assert res["air_temperature_c"] == 28.5
    assert res["fetched_at"] is not None


def test_injected_weather_future_timestamp_is_future_dated_not_zero_age():
    future = (NOW + timedelta(hours=2)).isoformat()
    res = normalize_injected_weather({"air_temperature_c": 30.0, "timestamp": future})
    assert res["status"] == "future_dated"
    assert res["freshness_s"] < 0  # not clamped to zero


def test_injected_weather_future_within_60s_grace_is_fresh():
    nearly_now = (NOW + timedelta(seconds=30)).isoformat()
    res = normalize_injected_weather({"air_temperature_c": 27.0, "timestamp": nearly_now})
    assert res["status"] == "fresh"


def test_injected_weather_stale_timestamp_is_stale():
    stale = (NOW - timedelta(hours=36)).isoformat()
    res = normalize_injected_weather({"air_temperature_c": 30.0, "timestamp": stale})
    assert res["status"] == "stale"


def test_injected_weather_unparseable_timestamp_is_invalid_not_now():
    res = normalize_injected_weather({"air_temperature_c": 30.0, "timestamp": "not-a-date"})
    assert res["status"] == "invalid"


def test_injected_weather_unsupported_unit_is_invalid():
    res = normalize_injected_weather({"air_temperature_c": 30.0, "unit": "F", "timestamp": FRESH})
    assert res["status"] == "invalid"


def test_injected_weather_out_of_range_is_invalid():
    res = normalize_injected_weather({"air_temperature_c": 120.0, "timestamp": FRESH})
    assert res["status"] == "invalid"


def test_injected_weather_missing_temperature_is_missing():
    res = normalize_injected_weather({"timestamp": FRESH})
    assert res["status"] == "missing"


def test_injected_weather_non_object_is_invalid():
    assert normalize_injected_weather("hot")["status"] == "invalid"


def test_injected_weather_unwraps_current_dict():
    res = normalize_injected_weather({"current": {"temperature_2m": 26.5}, "timestamp": FRESH})
    assert res["status"] == "fresh"
    assert res["air_temperature_c"] == 26.5


def test_injected_weather_farm_and_plot_provenance_merged():
    res = resolve_weather({"air_temperature_c": 28.0, "timestamp": FRESH},
                          farm="Al-Zahra", plot="A-7")
    assert res["provenance"]["farm"] == "Al-Zahra"
    assert res["provenance"]["plot"] == "A-7"
    assert res["status"] == "fresh"


# ============ Weather provider: fixture vs HTTP ============

def test_fixture_provider_giza_is_fresh_and_scoped_provenance():
    res = resolve_weather(None, source="fixture", region="giza", farm="Al-Zahra", plot="A-7")
    assert res["status"] == "fresh"
    assert res["source"] == "fixture:giza"
    assert res["provenance"]["farm"] == "Al-Zahra"
    assert res["provenance"]["plot"] == "A-7"


def test_fixture_provider_unknown_region_is_honest_failure():
    res = resolve_weather(None, source="fixture", region="atlantis")
    assert res["status"] == "provider_failure"


def test_http_provider_requires_a_farm_plot_location_never_a_default_city():
    res = resolve_weather(None, source="http", region="atlantis")
    assert res["status"] == "provider_failure"
    res = resolve_weather(None, source="http")  # no region, no coordinates
    assert res["status"] == "missing_location"


def test_http_provider_parses_open_meteo_local_time_with_its_timezone():
    provider = HttpWeatherProvider()
    payload = {
        "timezone": "Africa/Cairo",
        "current": {"time": "2026-11-20T12:00", "temperature_2m": 30.4},
    }
    reading = provider._parse_open_meteo(payload, NOW)
    # Africa/Cairo is UTC+2 (no DST), so 12:00 local == 10:00 UTC
    assert reading["fetched_at"] == "2026-11-20T10:00:00+00:00"
    assert reading["air_temperature_c"] == 30.4


def test_http_provider_rejects_payload_without_timezone():
    provider = HttpWeatherProvider()
    with pytest.raises(Exception):
        provider._parse_open_meteo({"current": {"time": "2026-11-20T12:00", "temperature_2m": 30.0}}, NOW)


def test_http_provider_full_fetch_path_with_mocked_network():
    import urllib.request
    import json as _json

    class _FakeResponse:
        def __init__(self, data): self.data = data
        def read(self): return self.data
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def fake_urlopen(url, timeout=None):
        assert "latitude=" in url and "longitude=" in url
        assert "timezone=auto" in url
        now = NOW
        local = now.astimezone(__import__("zoneinfo", fromlist=["ZoneInfo"]).ZoneInfo("Africa/Cairo"))
        payload = {
            "timezone": "Africa/Cairo",
            "current": {"time": local.strftime("%Y-%m-%dT%H:%M"), "temperature_2m": 31.2},
        }
        return _FakeResponse(_json.dumps(payload).encode("utf-8"))

    real_urlopen = urllib.request.urlopen
    urllib.request.urlopen = fake_urlopen
    try:
        res = resolve_weather(None, source="http", latitude=29.98, longitude=31.13,
                              farm="Al-Zahra", plot="A-7")
    finally:
        urllib.request.urlopen = real_urlopen
    assert res["status"] == "fresh"
    assert res["air_temperature_c"] == 31.2
    assert res["provenance"]["farm"] == "Al-Zahra"


# ============ Simulation threshold config ============

def test_simulation_config_loads_and_is_provisional_only():
    profiles = load_simulation_thresholds()
    assert set(profiles) == {"peat_perlite_capacitive_calibrated",
                             "mineral_soil_capacitive_calibrated"}
    for key, item in profiles.items():
        assert item["status"] == "provisional_unverified"
        assert item["verified"] is False
        assert item["unit"] == "%VWC"
        assert 0 <= item["start"] < item["target"] < item["stop"] <= 100
        assert item["source"]


def test_simulation_config_rejects_verified_claim(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({
        "mode": "software_only_simulation", "verified": True, "status": "verified",
        "threshold_profiles": {"x": {"media": "m", "method": "x", "unit": "%VWC",
                                    "start": 1, "target": 2, "stop": 3, "verified": True,
                                    "source": "x"}}
    }))
    with pytest.raises(Rule4SimulationError):
        load_simulation_thresholds(bad)


def test_simulation_config_rejects_out_of_order_thresholds(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({
        "mode": "software_only_simulation", "verified": False,
        "threshold_profiles": {"x": {"media": "m", "method": "x", "unit": "%VWC",
                                    "start": 60, "target": 40, "stop": 50, "source": "x"}}
    }))
    with pytest.raises(Rule4SimulationError):
        load_simulation_thresholds(bad)


# ============ Rule 4 simulation decisions ============

PROF = load_simulation_thresholds()
DOSE = {"dose_ml": 150, "wait_s": 300, "max_cycle_ml": 300,
        "max_daily_ml": 500, "max_run_s": 600, "flow_ml_per_min": 20}


def _sim(medium="peat_perlite", method="capacitive_calibrated",
         moisture_value=30.0, tank_value=80.0, state=None, **kwargs):
    state = state if state is not None else {"daily_used_ml": 0.0, "cycle_used_ml": 0.0,
                                              "irrigating": False}
    moisture = Reading(value=moisture_value, unit="%VWC", timestamp=NOW, method=method)
    tank = Reading(value=tank_value, unit="%", timestamp=NOW)
    return simulation_irrigation_decision(
        "tomato", "vegetative", medium, moisture, tank, DOSE, state,
        method=method, now=NOW, tank_unit="%",
        simulation_profiles=PROF, **kwargs)


def test_simulation_below_start_recommends_dose():
    res = _sim()
    assert res.status == "needs_adjustment"
    assert res.details["decision"] == "irrigate_recommended"
    assert res.details["dose_ml"] == 150.0
    assert res.details["estimated_run_s"] > 0
    assert res.details["simulated"] is True
    assert res.details["approval_status"] == "provisional_unverified_not_for_production"
    assert res.details["threshold_status"] == "provisional_simulation"
    assert res.details["pump_on"] is False
    assert res.details["threshold_profile_id"] == "peat_perlite_capacitive_calibrated"


def test_simulation_above_start_no_action():
    res = _sim(moisture_value=40.0)
    assert res.details["decision"] == "no_action"
    assert res.details["irrigating_next"] is False


def test_simulation_stop_reached_no_irrigation():
    res = _sim(moisture_value=58.0)
    assert res.details["decision"] == "stop_target_reached"


def test_simulation_daily_limit_reached_blocks():
    res = _sim(state={"daily_used_ml": 500.0, "cycle_used_ml": 0.0,
                      "irrigating": False})
    assert res.details["decision"] == "limit_reached"


def test_simulation_tank_low_blocks():
    res = _sim(tank_value=3.0)
    assert res.details["decision"] == "blocked_tank"


def test_simulation_stale_moisture_blocks_sensor():
    moisture = Reading(value=30.0, unit="%VWC",
                       timestamp=NOW - timedelta(minutes=20), method="capacitive_calibrated")
    res = simulation_irrigation_decision(
        "tomato", "vegetative", "peat_perlite", moisture,
        Reading(value=80.0, unit="%", timestamp=NOW), DOSE,
        {"daily_used_ml": 0.0, "cycle_used_ml": 0.0, "irrigating": False},
        method="capacitive_calibrated", now=NOW, tank_unit="%",
        simulation_profiles=PROF)
    assert res.details["decision"] == "blocked_sensor"


def test_simulation_invalid_state_rejected():
    res = _sim(state={"daily_used_ml": -5.0, "cycle_used_ml": 0.0,
                      "irrigating": False})
    assert res.status == "insufficient_data"
    assert res.details["decision"] == "state_invalid"


def test_simulation_waiting_after_recent_dose():
    state = {"daily_used_ml": 100.0, "cycle_used_ml": 100.0,
             "irrigating": True,
             "last_dose_time": NOW - timedelta(seconds=60),
             "last_dose_ml": 100.0,
             "prev_moisture_vwc_pct": 25.0}
    # moisture reading must be newer than the dose (timestamp after dose)
    res = simulation_irrigation_decision(
        "tomato", "vegetative", "peat_perlite",
        Reading(value=30.0, unit="%VWC", timestamp=NOW, method="capacitive_calibrated"),
        Reading(value=80.0, unit="%", timestamp=NOW),
        DOSE, state, method="capacitive_calibrated", now=NOW, tank_unit="%",
        simulation_profiles=PROF)
    assert res.details["decision"] == "waiting"
    assert res.details["wait_remaining_s"] > 0


def test_simulation_flow_fault_detected():
    state = {"daily_used_ml": 100.0, "cycle_used_ml": 100.0,
             "irrigating": True,
             "last_dose_time": NOW - timedelta(seconds=400),
             "last_dose_ml": 100.0,
             "prev_moisture_vwc_pct": 30.0}
    moisture = Reading(value=35.0, unit="%VWC", timestamp=NOW, method="capacitive_calibrated")
    res = simulation_irrigation_decision(
        "tomato", "vegetative", "peat_perlite", moisture,
        Reading(value=80.0, unit="%", timestamp=NOW),
        DOSE, state, method="capacitive_calibrated", now=NOW, tank_unit="%",
        actual_flow_ml=40.0, simulation_profiles=PROF)
    assert res.details["decision"] == "flow_fault"


def test_simulation_mineral_soil_profile_exists():
    key, profile = simulation_profile_for(PROF, "mineral_soil", "capacitive_calibrated")
    assert key is not None
    assert profile["unit"] == "%VWC"


def test_simulation_coco_tensiometer_profile_is_disabled():
    # A tensiometer reports kPa/centibar tension, not %VWC; the coco profile is
    # deliberately disabled rather than mis-compared against a %VWC threshold.
    key, profile = simulation_profile_for(PROF, "coco", "tensiometer")
    assert key is None and profile is None

    res = simulation_irrigation_decision(
        "tomato", "vegetative", "coco",
        Reading(value=30.0, unit="kPa", timestamp=NOW, method="tensiometer"),
        Reading(value=80.0, unit="%", timestamp=NOW),
        DOSE, {"daily_used_ml": 0.0, "cycle_used_ml": 0.0, "irrigating": False},
        method="tensiometer", now=NOW, tank_unit="%", simulation_profiles=PROF)
    assert res.status == "insufficient_data"
    assert res.details["decision"] == "insufficient_data"
    assert "simulation_threshold" in (res.missing or [])


def test_production_rule4_still_blocks_on_unverified_threshold():
    """Production Rule 4 is strict: draft profiles never score real decisions."""
    moisture = Reading(value=30.0, unit="%VWC", timestamp=NOW, method="capacitive_calibrated")
    tank = Reading(value=80.0, unit="%", timestamp=NOW)
    res = greenhouse_irrigation_decision(
        "tomato", "vegetative", "peat_perlite", moisture, tank, DOSE,
        {"daily_used_ml": 0.0, "cycle_used_ml": 0.0, "irrigating": False},
        method="capacitive_calibrated", now=NOW, tank_unit="%")
    assert res.details["decision"] == "blocked_unverified_threshold"


# ============ Persistence: farm/plot scoping ============

def test_persistence_farm_and_plot_scoping_isolated(tmp_path):
    store = GreenhouseStore(tmp_path / "state.sqlite3")
    local_day = NOW.date()
    store.save_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated",
                                {"daily_used_ml": 120.0, "cycle_used_ml": 30.0,
                                 "irrigating": False, "daily_date": local_day.isoformat()},
                                farm="al_zahra", plot="A-7")
    store.save_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated",
                                {"daily_used_ml": 10.0, "cycle_used_ml": 0.0,
                                 "irrigating": False, "daily_date": local_day.isoformat()},
                                farm="other_farm", plot="A-7")
    al_zahra = store.get_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated",
                                          local_day, farm="al_zahra", plot="A-7")
    other = store.get_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated",
                                       local_day, farm="other_farm", plot="A-7")
    assert al_zahra["daily_used_ml"] == 120.0
    assert other["daily_used_ml"] == 10.0


def test_persistence_rejects_invalid_farm_and_plot(tmp_path):
    store = GreenhouseStore(tmp_path / "state.sqlite3")
    with pytest.raises(ValueError):
        store.irrigation_key("tomato", "peat_perlite", "capacitive_calibrated",
                             farm="   ")
    with pytest.raises(ValueError):
        store.irrigation_key("tomato", "peat_perlite", "capacitive_calibrated",
                             plot=123)


def test_persistence_ignores_legacy_unscoped_when_scoped_saved(tmp_path):
    store = GreenhouseStore(tmp_path / "state.sqlite3")
    local_day = NOW.date()
    store.save_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated",
                                {"daily_used_ml": 50.0, "cycle_used_ml": 10.0,
                                 "irrigating": False, "daily_date": local_day.isoformat()},
                                farm="al_zahra", plot="A-7")
    # An unscoped read must NOT see the scoped record (and vice versa).
    unscoped = store.get_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated", local_day)
    assert unscoped is None


def test_record_confirmed_irrigation_is_scoped_and_idempotent(tmp_path):
    store = GreenhouseStore(tmp_path / "state.sqlite3")
    ts = NOW
    first = store.record_confirmed_irrigation(
        "tomato", "peat_perlite", "capacitive_calibrated", "evt-1", ts,
        delivered_ml=120.0, moisture_vwc_pct=33.0, farm="al_zahra", plot="A-7")
    second = store.record_confirmed_irrigation(
        "tomato", "peat_perlite", "capacitive_calibrated", "evt-1", ts,
        delivered_ml=120.0, moisture_vwc_pct=33.0, farm="al_zahra", plot="A-7")
    assert second["duplicate"] is True
    assert first["daily_used_ml"] == 120.0


def test_persistence_daily_reset(tmp_path):
    store = GreenhouseStore(tmp_path / "state.sqlite3")
    local_day = NOW.date() - timedelta(days=1)
    store.save_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated",
                                {"daily_used_ml": 100.0, "cycle_used_ml": 100.0,
                                 "irrigating": False, "daily_date": local_day.isoformat()})
    fresh = store.get_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated", NOW.date())
    assert fresh["daily_used_ml"] == 0.0
    assert fresh["daily_date"] == NOW.date().isoformat()


# ============ Independent Rule 4 workflow behavior ============

def _irrigation_block(**overrides):
    block = {
        "medium": "peat_perlite",
        "moisture_method": "capacitive_calibrated",
        "farm": "al_zahra",
        "plot": "A-7",
        "moisture": {"value": 30.0, "unit": "%VWC", "timestamp": NOW.isoformat(),
                     "method": "capacitive_calibrated"},
        "water_level": {"value": 80.0, "unit": "%", "timestamp": NOW.isoformat()},
        "dose": dict(DOSE),
        "low_tank_pct": 5.0,
    }
    block.update(overrides)
    return block


def _monitor_payload(**overrides):
    payload = {
        "environment": "greenhouse",
        "scenario": "monitor_existing_crop",
        "crop": "tomato",
        "stage": "vegetative",
        "soil": None,
        "weather": {"air_temperature_c": 25.0, "timestamp": NOW.isoformat()},
        "irrigation": _irrigation_block(),
    }
    payload.update(overrides)
    return payload


def _patch_store(monkeypatch, tmp_path):
    store = GreenhouseStore(tmp_path / "test.sqlite3")
    monkeypatch.setattr(api_module, "store", store)
    return store


def test_independent_rule4_strict_default_reports_unverified_threshold(monkeypatch, tmp_path):
    _patch_store(monkeypatch, tmp_path)
    res = client.post("/api/v1/workflow/evaluate", json=_monitor_payload())
    assert res.status_code == 200, res.text
    data = res.json()
    rule4 = data["rule4_independent"]
    assert rule4["evaluated"] is True
    assert rule4["simulated"] is False
    assert rule4["independent_of_climate_model"] is True
    assert rule4["pump_command_sent"] is False
    assert rule4["farm"] == "al_zahra"
    assert rule4["plot"] == "A-7"
    assert rule4["state_source"] == "empty_baseline"
    assert rule4["client_state_claim"]["provided"] is False
    assert rule4["details"]["decision"] == "blocked_unverified_threshold"


def test_independent_rule4_simulation_opt_in_produces_advisory_decision(monkeypatch, tmp_path):
    _patch_store(monkeypatch, tmp_path)
    payload = _monitor_payload(irrigation=_irrigation_block(
        simulation=True, simulation_confirmed=True))
    res = client.post("/api/v1/workflow/evaluate", json=payload)
    assert res.status_code == 200, res.text
    data = res.json()
    rule4 = data["rule4_independent"]
    assert rule4["evaluated"] is True
    assert rule4["simulated"] is True
    assert rule4["simulation_requested"] is True
    assert rule4["farm"] == "al_zahra"
    assert rule4["details"]["simulated"] is True
    assert rule4["details"]["threshold_status"] == "provisional_simulation"
    assert rule4["details"]["approval_status"] == "provisional_unverified_not_for_production"
    assert rule4["details"]["pump_on"] is False
    assert rule4["details"]["decision"] == "irrigate_recommended"
    # Simulation NEVER replaces the production verification gate.
    assert rule4["independent_of_climate_model"] is True


def test_independent_rule4_simulation_requires_double_opt_in(monkeypatch, tmp_path):
    _patch_store(monkeypatch, tmp_path)
    payload = _monitor_payload(irrigation=_irrigation_block(simulation=True))
    res = client.post("/api/v1/workflow/evaluate", json=payload)
    assert res.status_code == 422


def _install_clock(monkeypatch):
    """Deterministic test-boundary clock at the HTTP routes (see
    test_m3_d_e2e._install_clock). No real-time sleeps."""
    state = {"now": datetime.now(timezone.utc)}

    class FakeDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            now = state["now"]
            return now if tz is None else now.astimezone(tz)

    import api.unified_workflow as unified_workflow_module

    monkeypatch.setattr(api_module, "datetime", FakeDateTime)
    monkeypatch.setattr(unified_workflow_module, "datetime", FakeDateTime)

    def now():
        return state["now"]

    def advance(seconds):
        state["now"] = state["now"] + timedelta(seconds=seconds)

    return {"now": now, "advance": advance}


def test_independent_rule4_client_claim_cannot_reset_daily_usage(monkeypatch, tmp_path):
    clock = _install_clock(monkeypatch)
    # The simulation ledger is the authoritative state for the software-only
    # simulation path — not the production irrigation ledger. Record a REAL
    # simulation dose through the pump-simulation lifecycle, then pass a client
    # claim of 0 ml used (a bypass attempt). The decision must respect the
    # authoritative simulation ledger, never the client claim.
    store = _patch_store(monkeypatch, tmp_path)
    import services.pump_simulation as ps_mod
    pump_sim = ps_mod.PumpSimulation(store)
    # Deterministic injected clock (explicit now= injection — no real-time sleeps):
    # the stop is recorded one authorized runtime (84 s) after start so the
    # recorded duration agrees with the reported rate and delivered volume.
    now = clock["now"]()
    tank_now = {"type": "tank", "tank": {"level_pct": {
        "value": 80.0, "unit": "%",
        "timestamp": now.isoformat(), "quality": "ok"}}}

    def _tank_fresh(at):
        ts = at.isoformat() if isinstance(at, datetime) else at
        return {"type": "tank", "tank": {"level_pct": {
            "value": 80.0, "unit": "%",
            "timestamp": ts, "quality": "ok"}}}

    op = pump_sim.create_operation(
        event_id="evt-claim-create",
        farm="al_zahra", plot="A-7",
        crop="tomato", stage="vegetative", environment="greenhouse",
        irrigation={
            "medium": "peat_perlite",
            "moisture_method": "capacitive_calibrated",
            "moisture": {"value": 30.0, "unit": "%VWC", "method": "capacitive_calibrated",
                         "timestamp": now.isoformat(), "quality": "ok"},
            "water_source": tank_now,
            "dose": {"dose_ml": 150, "wait_s": 300, "max_cycle_ml": 300,
                     "max_daily_ml": 300, "max_run_s": 600, "flow_ml_per_min": 105},
        },
        simulation=True, simulation_confirmed=True, now=now)

    clock["advance"](1)
    op = pump_sim.transition(
        op["operation_id"], event_type="acknowledge", event_id="evt-claim-ack",
        expected_version=1, now=clock["now"](),
        farm="al_zahra", plot="A-7",
        simulation=True, simulation_confirmed=True)
    clock["advance"](1)
    op = pump_sim.transition(
        op["operation_id"], event_type="start", event_id="evt-claim-start",
        expected_version=2, now=clock["now"](),
        farm="al_zahra", plot="A-7",
        simulation=True, simulation_confirmed=True,
        evidence={"water_source": _tank_fresh(clock["now"]())})
    clock["advance"](84)
    op = pump_sim.transition(
        op["operation_id"], event_type="stop", event_id="evt-claim-stop",
        expected_version=3, now=clock["now"](),
        farm="al_zahra", plot="A-7",
        simulation=True, simulation_confirmed=True,
        evidence={"water_source": _tank_fresh(clock["now"]())})
    clock["advance"](1)
    op = pump_sim.transition(
        op["operation_id"], event_type="confirm", event_id="evt-claim-confirm",
        expected_version=4, now=clock["now"](),
        farm="al_zahra", plot="A-7",
        simulation=True, simulation_confirmed=True,
        evidence={"delivered_ml": 148.0, "flow_ml_per_min": 105.0,
                  "timestamp": clock["now"]().isoformat(),
                  "quality": "ok",
                  "calibration_provenance": "synthetic_fixture",
                  "synthetic": True})
    assert op["status"] == "confirmed"

    # Client claims 0 used (a bypass attempt) — never authoritative.
    clock["advance"](30)
    fresh_now = clock["now"]()
    payload = _monitor_payload(irrigation=_irrigation_block(
        simulation=True, simulation_confirmed=True,
        dose={"dose_ml": 150, "wait_s": 300, "max_cycle_ml": 300,
              "max_daily_ml": 300, "max_run_s": 600, "flow_ml_per_min": 105},
        moisture={"value": 35.0, "unit": "%VWC", "timestamp": fresh_now.isoformat(),
                  "method": "capacitive_calibrated"},
        water_level={"value": 80.0, "unit": "%", "timestamp": fresh_now.isoformat()},
        state={"daily_used_ml": 0.0, "cycle_used_ml": 0.0, "irrigating": False}))
    res = client.post("/api/v1/workflow/evaluate", json=payload)
    assert res.status_code == 200, res.text
    data = res.json()
    rule4 = data["rule4_independent"]
    assert rule4["client_state_claim"]["provided"] is True
    # Exactly the simulation ledger is authoritative; the production ledger is never read.
    assert rule4["client_state_claim"]["authoritative_state_used"] == "simulation_ledger"
    # The client claim of 0 is reported as a claim and does NOT reset the ledger.
    assert any("daily_used_ml" in note for note in rule4["client_state_claim"]["ignored_conflicts"])
    assert rule4["simulation_projection"]["daily_used_ml"] == pytest.approx(148.0)
    assert rule4["simulation_projection"]["delivered_lifetime_ml"] == pytest.approx(148.0)
    # The decision respects the recorded simulation usage through the
    # authoritative projection (the decision is post-dose `waiting` until the
    # 300 s cooldown elapses — NOT a client-claim-bypassed `irrigate_recommended`).
    assert rule4["details"]["decision"] == "waiting"
    assert rule4["details"].get("wait_remaining_s", 0) > 0


def test_independent_rule4_repeated_calls_are_idempotent_and_do_not_write(monkeypatch, tmp_path):
    store = _patch_store(monkeypatch, tmp_path)
    payload = _monitor_payload(irrigation=_irrigation_block(
        simulation=True, simulation_confirmed=True))
    r1 = client.post("/api/v1/workflow/evaluate", json=payload).json()["rule4_independent"]
    r2 = client.post("/api/v1/workflow/evaluate", json=payload).json()["rule4_independent"]
    assert r1["evaluated"] is True and r2["evaluated"] is True
    assert r1["state_source"] == r2["state_source"] == "simulation_ledger"
    assert r1["details"]["decision"] == r2["details"]["decision"]
    assert r1["details"]["dose_ml"] == r2["details"]["dose_ml"]
    # No delivery/usage write occurred on evaluate-only calls.
    assert store.get_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated",
                                      NOW.date(), farm="al_zahra", plot="A-7") is None


def test_independent_rule4_farm_plot_isolation_in_workflow(monkeypatch, tmp_path):
    store = _patch_store(monkeypatch, tmp_path)
    store.save_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated",
                                {"daily_used_ml": 480.0, "cycle_used_ml": 0.0,
                                 "irrigating": False, "daily_date": NOW.date().isoformat()},
                                farm="al_zahra", plot="A-7")
    payload = _monitor_payload(irrigation=_irrigation_block(
        simulation=True, simulation_confirmed=True,
        farm="other_farm", plot="B-2",
        state={"daily_used_ml": 0.0, "cycle_used_ml": 0.0, "irrigating": False}))
    res = client.post("/api/v1/workflow/evaluate", json=payload)
    assert res.status_code == 200, res.text
    data = res.json()
    rule4 = data["rule4_independent"]
    assert rule4["farm"] == "other_farm"
    assert rule4["state_source"] == "simulation_ledger"
    # other_farm has no simulation ledger state -> empty baseline, not limit_reached
    assert rule4["details"]["decision"] == "irrigate_recommended"
    # al_zahra's production state must not leak into the other_farm simulation scope
    assert rule4["simulation_projection"]["daily_used_ml"] == 0.0


def test_independent_rule4_rejects_climate_context_plus_standalone_irrigation(monkeypatch, tmp_path):
    _patch_store(monkeypatch, tmp_path)
    payload = _monitor_payload(
        irrigation=_irrigation_block(simulation=True, simulation_confirmed=True),
        climate_context={"crop": "tomato", "stage": "vegetative",
                         "environment": "greenhouse",
                         "irrigation": {"medium": "coco", "moisture_method": "tensiometer"}})
    res = client.post("/api/v1/workflow/evaluate", json=payload)
    assert res.status_code == 422


def test_independent_rule4_rejects_irrigation_outside_monitoring(monkeypatch, tmp_path):
    # M3-D: the pre-planting rejection remains mandatory and unchanged. The
    # open-field rejection that this test originally asserted is no longer the
    # accepted behavior — M3-D provides the common irrigation decision path for
    # open-field monitoring. The test is replaced with stronger positive
    # assertions instead.
    _patch_store(monkeypatch, tmp_path)
    payload = _monitor_payload(
        scenario="plant_selected_crop",
        irrigation=_irrigation_block(
            simulation=True, simulation_confirmed=True))
    res = client.post("/api/v1/workflow/evaluate", json=payload)
    assert res.status_code == 422


def test_independent_rule4_open_field_requires_simulation_opt_in(monkeypatch, tmp_path):
    # M3-D: open-field independent evaluation without the software-only
    # simulation opt-in refuses honestly — it never fabricates a production
    # decision for open field. The response is 200 with an evaluated=False
    # result, not a 422, and never a fabricated production decision.
    _patch_store(monkeypatch, tmp_path)
    payload = _monitor_payload(environment="open_field",
                               irrigation=_irrigation_block(medium="mineral_soil"))
    res = client.post("/api/v1/workflow/evaluate", json=payload)
    assert res.status_code == 200, res.text
    rule4 = res.json()["rule4_independent"]
    assert rule4["evaluated"] is False
    assert rule4["status"] == "insufficient_data"
    assert rule4["simulation_requested"] is False
    assert rule4["simulated"] is False
    assert rule4["pump_command_sent"] is False
    assert "software-only simulation" in rule4["reason"]


def test_independent_rule4_open_field_simulation_path_evaluates(monkeypatch, tmp_path):
    # M3-D: open-field simulation evaluation — the common architecture —
    # evaluates against the open-field crop profile with a structured
    # water_source, returns an honestly-evaluated result, and records nothing.
    _patch_store(monkeypatch, tmp_path)
    moisture = {"value": 25.0, "unit": "%VWC", "timestamp": NOW.isoformat(),
                "method": "capacitive_calibrated"}
    water_source = {
        "type": "tank",
        "tank": {"float_switch": {"state": "open", "polarity": "closed_when_low",
                                 "timestamp": NOW.isoformat(), "quality": "ok",
                                 "source": "owner_switch"}},
    }
    block = {
        "medium": "mineral_soil",
        "moisture_method": "capacitive_calibrated",
        "farm": "al_zahra",
        "plot": "A-7",
        "moisture": moisture,
        "water_source": water_source,
        "dose": dict(DOSE),
        "low_tank_pct": 5.0,
        "simulation": True,
        "simulation_confirmed": True,
    }
    payload = _monitor_payload(environment="open_field",
                               crop="tomato",
                               irrigation=block)
    res = client.post("/api/v1/workflow/evaluate", json=payload)
    assert res.status_code == 200, res.text
    rule4 = res.json()["rule4_independent"]
    assert rule4["evaluated"] is True
    assert rule4["simulated"] is True
    assert rule4["simulation_requested"] is True
    assert rule4["independent_of_climate_model"] is True
    assert rule4["pump_command_sent"] is False
    assert rule4["environment"] == "open_field"
    assert rule4["details"]["decision"] == "irrigate_recommended"
    assert rule4["details"]["water_source_status"] == "available"
    assert rule4["state_source"] == "simulation_ledger"
    assert rule4["farm"] == "al_zahra"
    assert rule4["plot"] == "A-7"
    # No climate model required for this evaluation path.
    assert res.json()["skipped_components"].count("greenhouse_climate_model") >= 1


def test_independent_rule4_open_field_network_source_blocks_closed(monkeypatch, tmp_path):
    # M3-D: open-field with an unavailable network supply blocks the decision.
    _patch_store(monkeypatch, tmp_path)
    block = _irrigation_block(
        medium="mineral_soil",
        water_level=None,
        moisture={"value": 25.0, "unit": "%VWC", "timestamp": NOW.isoformat(),
                   "method": "capacitive_calibrated"},
        water_source={"type": "network", "network": {"availability": "unavailable",
                                                    "timestamp": NOW.isoformat(),
                                                    "quality": "ok",
                                                    "source": "supply_meter"}},
        simulation=True, simulation_confirmed=True)
    block.pop("water_level", None)
    payload = _monitor_payload(environment="open_field", crop="tomato",
                               irrigation=block)
    res = client.post("/api/v1/workflow/evaluate", json=payload)
    assert res.status_code == 200, res.text
    rule4 = res.json()["rule4_independent"]
    assert rule4["evaluated"] is True
    assert rule4["details"]["decision"] == "blocked_tank"
    assert rule4["details"]["water_source_status"] == "unavailable"


def test_independent_rule4_open_field_unknown_water_source_fails_closed(monkeypatch, tmp_path):
    # M3-D: an unknown water source fails closed — never assumed sufficient.
    _patch_store(monkeypatch, tmp_path)
    block = _irrigation_block(
        medium="mineral_soil",
        moisture={"value": 25.0, "unit": "%VWC", "timestamp": NOW.isoformat(),
                   "method": "capacitive_calibrated"},
        water_source={"type": "alternative", "alternative": {"name": "unknown_supply",
                                                           "availability": "available",
                                                           "timestamp": NOW.isoformat()}},
        simulation=True, simulation_confirmed=True)
    block.pop("water_level", None)
    payload = _monitor_payload(environment="open_field", crop="tomato",
                               irrigation=block)
    res = client.post("/api/v1/workflow/evaluate", json=payload)
    assert res.status_code == 200, res.text
    rule4 = res.json()["rule4_independent"]
    assert rule4["evaluated"] is True
    assert rule4["details"]["decision"] == "blocked_tank"
    assert rule4["details"]["water_source_status"] == "unknown"


def test_weather_provenance_present_in_monitor_payload(monkeypatch, tmp_path):
    _patch_store(monkeypatch, tmp_path)
    res = client.post("/api/v1/workflow/evaluate", json=_monitor_payload())
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["weather_provider_status"] in ("fresh", "unverified")
    assert data["weather_provenance"] is not None
    assert data["weather_location"]["farm"] == "al_zahra"
    assert data["weather_location"]["plot"] == "A-7"
