"""M3-C HTTP API entry-point integration tests.

These tests exercise the public HTTP API entry points directly —
`POST /api/v1/workflow/evaluate` and `POST /api/v1/workflow/monitor` — rather
than the internal `_result(WorkflowRequest(...))` helper only. They lock in:

  * all four pre-planting journeys (recommend_crop/plant_selected_crop ×
    open_field/greenhouse)
  * both monitoring journeys (open_field + greenhouse)
  * absent optional data, valid structured nutrients, invalid optional
    nutrients, conflicting nutrient values, corrected particle classification
    (USDA boundary cases), substrate-inapplicable texture, missing climate
    history, Rule 4 independence + simulation double opt-in, and safety flags
"""
import json
from datetime import datetime, timezone, timedelta

from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
import api.app as api_module
from api.app import app
from services.persistence import GreenhouseStore

NOW = datetime.now(timezone.utc)
FRESH = (NOW - timedelta(seconds=5)).isoformat()

client = TestClient(app)


def _soil(**extra):
    return {"timestamp": FRESH,
            "measurements": {"ph": 6.2, "ec": 1200, "soil_moisture": 40, "soil_temperature": 23},
            **extra}


def _structured_soil():
    return _soil(
        npk_mode="lab_tested",
        measurements=dict(ph=6.2, ec=1200, soil_moisture=40, soil_temperature=23, nitrogen=240.0),
        nutrients={"nitrogen": {"value": 240.0, "unit": "mg/kg", "method": "nitrate_extraction",
                                "reported_as": "nitrate_n",
                                "verification_status": "verified", "timestamp": FRESH,
                                "sample_reference": "LAB-001", "sample_depth": "0-20cm"}},
        particle_size={"sand_pct": 40, "silt_pct": 40, "clay_pct": 20},
    )


def _evaluate(payload):
    return client.post("/api/v1/workflow/evaluate", json=payload)


def _monitor(payload):
    return client.post("/api/v1/workflow/monitor",
                       data={"request_json": json.dumps(payload)})


# ---------------------------------------------------------------------------
# Pre-planting journeys (4) — HTTP entry points
# ---------------------------------------------------------------------------
class TestPrePlantingJourneysHTTP:
    def test_recommend_crop_open_field_baseline(self):
        r = _evaluate({"environment": "open_field", "scenario": "recommend_crop",
                       "soil": _soil(), "soil_type": "sandy loam",
                       "growing_medium": "mineral_soil"})
        assert r.status_code == 200, r.text
        data = r.json()
        assert "nutrition_assessment" in data and data["nutrition_assessment"] is not None
        assert "soil_texture" in data and data["soil_texture"] is not None
        assert data["nutrition_assessment"]["status"] == "not_applicable"
        assert data["soil_texture"]["status"] == "recognized"
        assert data["pre_planting"]["results"]["rule3"]["evaluated"] is False
        assert data["pre_planting"]["results"]["rule4"]["evaluated"] is False
        assert data["safety"]["pump_command_sent"] is False

    def test_plant_selected_crop_open_field_structured_nutrients(self):
        r = _evaluate({"environment": "open_field", "scenario": "plant_selected_crop",
                       "crop": "cucumber", "soil": _structured_soil(),
                       "soil_type": "sandy loam", "growing_medium": "mineral_soil"})
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["nutrition_assessment"]["status"] == "assessment_available_bounded"
        assert data["nutrition_assessment"]["eligible"][0]["value"] == 240.0
        assert data["soil_texture"]["status"] == "classified"
        assert data["soil_texture"]["classification"]["value"] == "loam"
        assert data["soil_texture"]["classification"]["provenance"] == "user_supplied_not_verified"

    def test_recommend_crop_greenhouse_with_structured_nutrients(self):
        r = _evaluate({"environment": "greenhouse", "scenario": "recommend_crop",
                       "soil": _structured_soil(),
                       "soil_type": "sandy loam", "growing_medium": "mineral_soil"})
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["nutrition_assessment"]["status"] == "assessment_available_bounded"
        assert data["safety"]["pump_command_sent"] is False

    def test_plant_selected_crop_greenhouse_structured_nutrients(self):
        r = _evaluate({"environment": "greenhouse", "scenario": "plant_selected_crop",
                       "crop": "cucumber", "soil": _structured_soil(),
                       "soil_type": "sandy loam", "growing_medium": "mineral_soil"})
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["nutrition_assessment"]["eligible"][0]["value"] == 240.0
        # Greenhouse pre-planting never executes Rule 3/4.
        assert data["pre_planting"]["results"]["rule3"]["evaluated"] is False
        assert data["pre_planting"]["results"]["rule4"]["evaluated"] is False


# ---------------------------------------------------------------------------
# Optional-data edge cases (HTTP)
# ---------------------------------------------------------------------------
class TestOptionalDataHTTP:
    def test_invalid_optional_nutrient_never_promoted(self):
        soil = _structured_soil()
        soil["nutrients"] = {"nitrogen": {"value": 240.0, "unit": "mg/L", "method": "nitrate_extraction",
                                          "reported_as": "nitrate_n",
                                          "verification_status": "verified", "timestamp": FRESH,
                                          "sample_reference": "LAB-001"}}
        r = _evaluate({"environment": "open_field", "scenario": "plant_selected_crop",
                       "crop": "cucumber", "soil": soil, "growing_medium": "mineral_soil"})
        assert r.status_code == 200, r.text
        data = r.json()
        ns = data["nutrition_assessment"]
        assert ns["eligible"] == []
        assert ns["ineligible"][0]["eligibility"] == "unsupported_unit_method"

    def test_conflicting_nutrient_values_no_promotion(self):
        # Structured value 100 vs bare Rule 1 reading 240 → conflict, no promotion.
        soil = _structured_soil()
        soil["measurements"] = dict(soil["measurements"], nitrogen=240.0)
        soil["nutrients"] = {"nitrogen": {"value": 100.0, "unit": "mg/kg",
                                          "method": "nitrate_extraction", "reported_as": "nitrate_n",
                                          "verification_status": "verified", "timestamp": FRESH,
                                          "sample_reference": "LAB-001"}}
        r = _evaluate({"environment": "open_field", "scenario": "plant_selected_crop",
                       "crop": "cucumber", "soil": soil, "growing_medium": "mineral_soil"})
        assert r.status_code == 200, r.text
        data = r.json()
        ns = data["nutrition_assessment"]
        assert ns["eligible"] == []
        assert ns["ineligible"][0]["eligibility"] == "declared_independent_with_incomplete_verification"
        assert "conflict" in ns["ineligible"][0]

    def test_corrected_particle_classification_in_http_response(self):
        soil = _structured_soil()
        soil["particle_size"] = {"sand_pct": 55, "silt_pct": 15, "clay_pct": 30}   # Case A
        r = _evaluate({"environment": "open_field", "scenario": "plant_selected_crop",
                       "crop": "cucumber", "soil": soil, "growing_medium": "mineral_soil"})
        assert r.status_code == 200, r.text
        data = r.json()
        st = data["soil_texture"]
        assert st["classification"]["value"] == "sandy_clay_loam"

    def test_substrate_medium_blocks_advisory_in_http(self):
        r = _evaluate({"environment": "greenhouse", "scenario": "plant_selected_crop",
                       "crop": "cucumber", "soil": _soil(), "soil_type": "loam",
                       "growing_medium": "coco"})
        assert r.status_code == 200, r.text
        data = r.json()
        st = data["soil_texture"]
        assert st["separation"] == "not_applicable"
        assert st["advisory"] is None

    def test_unspecified_medium_no_advisory(self):
        # No growing_medium supplied: never a verified mineral-soil claim.
        r = _evaluate({"environment": "open_field", "scenario": "plant_selected_crop",
                       "crop": "cucumber", "soil": _soil(), "soil_type": "loam"})
        assert r.status_code == 200, r.text
        data = r.json()
        st = data["soil_texture"]
        assert st["separation"] == "unspecified"
        assert st["advisory"] is None


# ---------------------------------------------------------------------------
# Monitoring journeys (2) — HTTP entry points
# ---------------------------------------------------------------------------
class TestMonitoringJourneysHTTP:
    def test_open_field_monitoring_with_soil(self):
        r = _monitor({"environment": "open_field", "scenario": "monitor_existing_crop",
                       "crop": "cucumber", "stage": "vegetative",
                       "soil": _structured_soil(), "soil_type": "sandy loam",
                       "growing_medium": "mineral_soil"})
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["soil_monitoring"]["status"] == "partial_assessment"
        assert data["nutrition_assessment"]["status"] == "assessment_available_bounded"
        assert data["soil_texture"]["status"] in ("classified", "recognized")
        assert data["environment_monitoring"]["status"] == "weather_context_only_not_scored"
        assert "pre_planting" not in data
        assert "rule2" not in data

    def test_greenhouse_monitoring_no_soil(self):
        r = _monitor({"environment": "greenhouse", "scenario": "monitor_existing_crop",
                       "crop": "cucumber", "stage": "vegetative"})
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["soil_monitoring"]["status"] == "awaiting_7in1_soil_sensor_data"
        assert "nutrition_assessment" not in data
        assert "soil_texture" not in data
        assert data["environment_monitoring"]["status"] == "climate_cycle_not_requested"
        assert data["rule4_independent"]["evaluated"] is False
        assert data["rule4_independent"]["independent_of_climate_model"] is True

    def test_greenhouse_monitoring_climate_not_requested(self):
        r = _monitor({"environment": "greenhouse", "scenario": "monitor_existing_crop",
                       "crop": "cucumber", "stage": "vegetative",
                       "soil": _soil(), "growing_medium": "mineral_soil"})
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["environment_monitoring"]["status"] == "climate_cycle_not_requested"


# ---------------------------------------------------------------------------
# Rule 4 independence + simulation double opt-in (HTTP)
# ---------------------------------------------------------------------------
class TestRule4IndependenceHTTP:
    def test_irrigation_block_without_simulation_opt_in(self):
        payload = {"environment": "greenhouse", "scenario": "monitor_existing_crop",
                   "crop": "cucumber", "stage": "vegetative",
                   "soil": _soil(), "growing_medium": "mineral_soil",
                   "irrigation": {
                       "medium": "peat_perlite",
                       "moisture_method": "capacitive_calibrated",
                       "moisture": {"value": 30.0, "unit": "%VWC", "timestamp": FRESH,
                                     "method": "capacitive_calibrated"},
                       "water_level": {"value": 80.0, "unit": "%", "timestamp": FRESH},
                       "dose": {"measured_dose_ml": 200.0, "threshold_method": "rule4_structural_v1"},
                       "low_tank_pct": 5.0,
                   }}
        r = _monitor(payload)
        assert r.status_code == 200, r.text
        data = r.json()
        rule4 = data["rule4_independent"]
        assert rule4.get("pump_command_sent") is False
        assert rule4.get("simulated") is False or rule4.get("simulation_requested") is False
        assert rule4.get("independent_of_climate_model") is True

    def test_simulation_requires_double_opt_in(self):
        # simulation=true without simulation_confirmed=true is REJECTED.
        payload = {"environment": "greenhouse", "scenario": "monitor_existing_crop",
                   "crop": "cucumber", "stage": "vegetative",
                   "soil": _soil(), "growing_medium": "mineral_soil",
                   "irrigation": {"moisture_percent": 30, "threshold_percent": 40,
                                   "unit": "%VWC", "simulation": True}}
        r = _monitor(payload)
        assert r.status_code == 422, r.text
        assert "double opt-in" in (r.json().get("detail") or "") or "simulation_confirmed" in (r.json().get("detail") or "")

    def test_simulation_confirmed_without_simulation_rejected(self):
        payload = {"environment": "greenhouse", "scenario": "monitor_existing_crop",
                   "crop": "cucumber", "stage": "vegetative",
                   "soil": _soil(), "growing_medium": "mineral_soil",
                   "irrigation": {"moisture_percent": 30, "threshold_percent": 40,
                                   "unit": "%VWC", "simulation_confirmed": True}}
        r = _monitor(payload)
        assert r.status_code == 422, r.text


# ---------------------------------------------------------------------------
# Simulation double opt-in (positive case, software-only research path)
# ---------------------------------------------------------------------------
class TestSimulationDoubleOptInHTTP:
    def test_simulation_double_opt_in_software_only(self, monkeypatch, tmp_path):
        store = GreenhouseStore(tmp_path / "sim.sqlite3")
        monkeypatch.setattr(api_module, "store", store)
        client = TestClient(api_module.app)
        block = {
            "medium": "peat_perlite",
            "moisture_method": "capacitive_calibrated",
            "moisture": {"value": 30.0, "unit": "%VWC", "timestamp": FRESH,
                          "method": "capacitive_calibrated"},
            "water_level": {"value": 80.0, "unit": "%", "timestamp": FRESH},
            "dose": {"dose_ml": 200.0, "wait_s": 300, "max_cycle_ml": 300,
                     "max_daily_ml": 400, "max_run_s": 120, "flow_ml_per_min": 105},
            "low_tank_pct": 5.0,
            "simulation": True,
            "simulation_confirmed": True,
        }
        payload = {"environment": "greenhouse", "scenario": "monitor_existing_crop",
                   "crop": "cucumber", "stage": "vegetative",
                   "soil": _soil(), "growing_medium": "mineral_soil",
                   "irrigation": block}
        r = client.post("/api/v1/workflow/evaluate", json=payload)
        assert r.status_code == 200, r.text
        rule4 = r.json()["rule4_independent"]
        assert rule4["evaluated"] is True
        assert rule4["simulated"] is True
        assert rule4["simulation_requested"] is True
        assert rule4["pump_command_sent"] is False
        # Simulation is software-only research; it never replaces the production
        # verification gate.
        assert rule4["independent_of_climate_model"] is True


# ---------------------------------------------------------------------------
# Missing climate history (HTTP) — honest reporting, no fabricated climate
# ---------------------------------------------------------------------------
class TestMissingClimateHistoryHTTP:
    def test_missing_climate_history_honestly_reported(self):
        # No climate_context / weather supplied: monitoring journeys report the
        # climate as unavailable, never fabricated.
        r = _monitor({"environment": "open_field", "scenario": "monitor_existing_crop",
                       "crop": "cucumber", "stage": "vegetative",
                       "soil": _soil(), "growing_medium": "mineral_soil"})
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["environment_monitoring"]["status"] == "weather_context_only_not_scored"
        assert "greenhouse_climate_model" in data["skipped_components"]


# ---------------------------------------------------------------------------
# P0 — Non-finite post-normalization values never reach the public API
# ---------------------------------------------------------------------------
class TestNonFinitePostNormalizationHTTP:
    """1e308 g/kg must not reach eligibility, the response body, or an
    unhandled error; crop suitability decisions are unaffected."""

    def _payload(self, nutrients):
        soil = _structured_soil()
        soil["measurements"] = dict(soil["measurements"], nitrogen=nutrients["nitrogen"]["value"])
        soil["nutrients"] = nutrients
        return {"environment": "open_field", "scenario": "plant_selected_crop",
                "crop": "cucumber", "soil": soil, "growing_medium": "mineral_soil"}

    def test_overflow_value_never_eligible_and_never_serialized(self):
        payload = self._payload({"nitrogen": {"value": 1e308, "unit": "g/kg", "method": "nitrate_extraction",
                                               "reported_as": "nitrate_n",
                                               "verification_status": "verified", "timestamp": FRESH,
                                               "sample_reference": "LAB-001", "sample_depth": "0-20cm"}})
        r = _evaluate(payload)
        # Never an unhandled API failure: response is 200 with honest evidence.
        assert r.status_code == 200, r.text
        # Never emit Infinity/NaN in the response body.
        text = r.text
        assert "Infinity" not in text and "NaN" not in text
        data = r.json()
        ns = data["nutrition_assessment"]
        assert ns["eligible"] == []
        ineligible = [i for i in ns["ineligible"] if i.get("nutrient") == "nitrogen"]
        assert ineligible, "overflow entry must be reported honestly as ineligible"
        assert ineligible[0]["eligibility"] == "invalid"
        assert ineligible[0].get("value") is None
        # Crop suitability decisions are unaffected: Rule 2 still reports ranking.
        pre = data.get("pre_planting") or {}
        rule2 = pre.get("results", {}).get("rule2")
        assert rule2 is not None
        assert any(c.get("crop_id") == "cucumber" for c in (rule2.get("ranked_crops") or []))
        # The ordinary valid-structured journey is unchanged by this fix.

    def test_ordinary_valid_structured_evaluation_unchanged(self):
        soil = _structured_soil()
        r = _evaluate({"environment": "open_field", "scenario": "plant_selected_crop",
                       "crop": "cucumber", "soil": soil, "growing_medium": "mineral_soil"})
        assert r.status_code == 200, r.text
        data = r.json()
        ns = data["nutrition_assessment"]
        assert len(ns["eligible"]) == 1
        assert ns["eligible"][0]["value"] == 240.0
        assert ns["eligible"][0]["unit"] == "mg/kg"


# ---------------------------------------------------------------------------
# P1 — ppm measurement-basis evidence via the public API
# ---------------------------------------------------------------------------
class TestPpmMeasurementBasisHTTP:
    def _payload(self, nutrients):
        soil = _structured_soil()
        soil["nutrients"] = nutrients
        soil["measurements"] = dict(soil["measurements"], nitrogen=nutrients["nitrogen"]["value"])
        return {"environment": "open_field", "scenario": "plant_selected_crop",
                "crop": "cucumber", "soil": soil, "growing_medium": "mineral_soil"}

    def test_ppm_without_basis_not_eligible_via_api(self):
        payload = self._payload({"nitrogen": {"value": 120.0, "unit": "ppm", "method": "nitrate_extraction",
                                               "reported_as": "nitrate_n",
                                               "verification_status": "verified", "timestamp": FRESH,
                                               "sample_reference": "LAB-001", "sample_depth": "0-20cm"}})
        r = _evaluate(payload)
        assert r.status_code == 200, r.text
        ns = r.json()["nutrition_assessment"]
        assert ns["eligible"] == []
        ineligible = [i for i in ns["ineligible"] if i.get("nutrient") == "nitrogen"]
        assert ineligible[0]["eligibility"] == "declared_independent_with_incomplete_verification"

    def test_ppm_mass_mass_basis_eligible_via_api(self):
        payload = self._payload({"nitrogen": {"value": 120.0, "unit": "ppm", "method": "nitrate_extraction",
                                               "reported_as": "nitrate_n", "measurement_basis": "mass_mass",
                                               "verification_status": "verified", "timestamp": FRESH,
                                               "sample_reference": "LAB-001", "sample_depth": "0-20cm"}})
        r = _evaluate(payload)
        assert r.status_code == 200, r.text
        ns = r.json()["nutrition_assessment"]
        assert len(ns["eligible"]) == 1
        assert ns["eligible"][0]["unit"] == "mg/kg"
        assert ns["eligible"][0]["original_unit"] == "ppm"
        assert ns["eligible"][0]["measurement_basis"] == "mass_mass"
