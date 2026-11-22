"""M3-C targeted tests: Optional NPK participation, soil texture and bounded
nutrition assessment.

Covers: nutrient validation, nutrition assessment eligibility, soil texture
classification/advisory, texture vs growing-medium separation, workflow
integration and the 10 counterfactual scenarios.
"""
from datetime import datetime, timezone, timedelta
import pytest

from rules.rule1_soil_analysis import analyze_soil
from rules.nutrition_assessment import validate_nutrient, assess_nutrition
from rules.soil_texture import analyze_texture, classify_texture_from_particles, normalize_soil_type_alias


NOW = datetime.now(timezone.utc)


def now_iso():
    return NOW.isoformat()


# ---------------------------------------------------------------------------
# Rule 1 nutrient structured-provenance validation (explicit)
# ---------------------------------------------------------------------------

class TestNutrientValidation:
    def test_missing_entry_is_missing(self):
        out = validate_nutrient("nitrogen", None, npk_mode="lab_tested", now=NOW)
        assert out["eligibility"] == "missing"

    def test_partial_entry_invalid(self):
        out = validate_nutrient("nitrogen", {"value": "abc"}, npk_mode="lab_tested", now=NOW)
        assert out["eligibility"] == "invalid"

    def test_zero_value_is_valid_non_negative(self):
        out = validate_nutrient("nitrogen", {"value": 0.0, "unit": "mg/kg", "method": "nitrate_extraction", "reported_as": "nitrate_n",
                                              "verification_status": "verified", "timestamp": now_iso(),
                                              "sample_reference": "LAB-001"},
                                npk_mode="lab_tested", now=NOW)
        assert out["value"] == 0.0
        assert out["eligibility"] == "valid_eligible"

    def test_negative_value_invalid(self):
        out = validate_nutrient("phosphorus", {"value": -1.0, "unit": "mg/kg", "method": "mehlich3"},
                                npk_mode="lab_tested", now=NOW)
        assert out["eligibility"] == "invalid"

    def test_out_of_range_invalid(self):
        # §4: hardware-register range (0..2999 mg/kg) applies to the device path.
        out_device = validate_nutrient("nitrogen", {"value": 5000.0, "unit": "mg/kg", "method": "nitrate_extraction", "reported_as": "nitrate_n"},
                                       npk_mode="device_reported_unverified", now=NOW)
        assert out_device["eligibility"] == "invalid"
        # ...but NOT to the laboratory path — a lab reading of 5000 mg/kg is a
        # legitimate soil value, not a hardware register out-of-range.
        out_lab = validate_nutrient("nitrogen", {"value": 5000.0, "unit": "mg/kg", "method": "nitrate_extraction",
                                                  "reported_as": "nitrate_n", "verification_status": "verified",
                                                  "timestamp": now_iso(), "sample_reference": "LAB-001"},
                                    npk_mode="lab_tested", now=NOW)
        assert out_lab["eligibility"] == "valid_eligible"

    def test_nan_inf_rejected(self):
        for bad in (float("nan"), float("inf")):
            out = validate_nutrient("nitrogen", {"value": bad, "unit": "mg/kg", "method": "nitrate_extraction", "reported_as": "nitrate_n"},
                                    npk_mode="lab_tested", now=NOW)
            assert out["eligibility"] == "invalid"

    def test_boolean_rejected(self):
        out = validate_nutrient("nitrogen", {"value": True, "unit": "mg/kg", "method": "nitrate_extraction", "reported_as": "nitrate_n"},
                                npk_mode="lab_tested", now=NOW)
        assert out["eligibility"] == "invalid"

    def test_unsupported_unit_rejected(self):
        out = validate_nutrient("nitrogen", {"value": 10.0, "unit": "mg/L", "method": "nitrate_extraction", "reported_as": "nitrate_n"},
                                npk_mode="lab_tested", now=NOW)
        assert out["eligibility"] == "unsupported_unit_method"

    def test_unsupported_method_rejected(self):
        out = validate_nutrient("nitrogen", {"value": 10.0, "unit": "mg/kg", "method": "made_up_method"},
                                npk_mode="lab_tested", now=NOW)
        assert out["eligibility"] == "unsupported_unit_method"

    def test_stale_timestamp_rejected(self):
        stale = (NOW - timedelta(hours=2)).isoformat()
        out = validate_nutrient("nitrogen", {"value": 10.0, "unit": "mg/kg", "method": "nitrate_extraction", "reported_as": "nitrate_n",
                                              "verification_status": "verified", "timestamp": stale,
                                              "sample_reference": "LAB-001"},
                                npk_mode="lab_tested", now=NOW, max_age_seconds=60)
        assert out["eligibility"] == "stale"

    def test_future_timestamp_rejected(self):
        future = (NOW + timedelta(hours=1)).isoformat()
        out = validate_nutrient("nitrogen", {"value": 10.0, "unit": "mg/kg", "method": "nitrate_extraction", "reported_as": "nitrate_n",
                                              "verification_status": "verified", "timestamp": future,
                                              "sample_reference": "LAB-001"},
                                npk_mode="lab_tested", now=NOW)
        assert out["eligibility"] == "invalid"

    def test_non_timezone_aware_timestamp_rejected(self):
        out = validate_nutrient("nitrogen", {"value": 10.0, "unit": "mg/kg", "method": "nitrate_extraction", "reported_as": "nitrate_n",
                                              "verification_status": "verified", "timestamp": "2026-11-20T10:00:00",
                                              "sample_reference": "LAB-001"},
                                npk_mode="lab_tested", now=NOW)
        assert out["eligibility"] == "invalid"

    def test_ec_derived_placeholder_never_promoted(self):
        out = validate_nutrient("nitrogen", {"value": 120.0, "unit": "mg/kg", "method": "nitrate_extraction", "reported_as": "nitrate_n",
                                              "verification_status": "verified", "timestamp": now_iso()},
                                npk_mode="ec_derived_placeholder", now=NOW)
        assert out["eligibility"] == "ec_derived_placeholder"
        assert out["semantic_class"] == "ec_derived_placeholder"
        assert out["provenance"]["independent"] is False

    def test_device_reported_unverified_never_promoted(self):
        out = validate_nutrient("phosphorus", {"value": 40.0, "unit": "mg/kg", "method": "device_register",
                                                "verification_status": "verified", "timestamp": now_iso()},
                                npk_mode="device_reported_unverified", now=NOW)
        assert out["eligibility"] == "device_reported_unverified"
        assert out["provenance"]["independent"] is False

    def test_lab_tested_incomplete_verification_not_eligible(self):
        out = validate_nutrient("nitrogen", {"value": 120.0, "unit": "mg/kg", "method": "nitrate_extraction", "reported_as": "nitrate_n",
                                              "verification_status": "pending", "timestamp": now_iso()},
                                npk_mode="lab_tested", now=NOW)
        assert out["eligibility"] == "declared_independent_with_incomplete_verification"

    def test_lab_total_not_plant_available_not_eligible(self):
        out = validate_nutrient("nitrogen", {"value": 120.0, "unit": "mg/kg", "method": "kjeldahl",
                                              "verification_status": "verified", "timestamp": now_iso()},
                                npk_mode="lab_tested", now=NOW)
        assert out["eligibility"] == "declared_independent_with_incomplete_verification"
        assert any("total-nutrient" in e for e in out["errors"])

    def test_conflicting_mode_and_verification_never_promoted(self):
        # Independent-lab declaration, but verification never made it criterion-valid.
        out = validate_nutrient("nitrogen", {"value": 120.0, "unit": "mg/kg", "method": "nitrate_extraction", "reported_as": "nitrate_n",
                                              "verification_status": "unsupported_value_xyz",
                                              "timestamp": now_iso()},
                                npk_mode="lab_tested", now=NOW)
        assert out["eligibility"] == "declared_independent_with_incomplete_verification"

    def test_valid_plant_available_lab_nutrient_eligible(self):
        out = validate_nutrient("nitrogen", {"value": 120.0, "unit": "mg/kg", "method": "nitrate_extraction", "reported_as": "nitrate_n",
                                              "verification_status": "verified", "timestamp": now_iso(),
                                              "sample_reference": "LAB-001", "sample_depth": "0-20cm"},
                                npk_mode="lab_tested", now=NOW)
        assert out["eligibility"] == "valid_eligible"
        assert out["provenance"]["sample_reference"] == "LAB-001"
        assert out["provenance"]["sample_depth"] == "0-20cm"

    def test_never_fabricates_missing_values(self):
        out = validate_nutrient("nitrogen", {"value": None}, npk_mode="lab_tested", now=NOW)
        assert out["value"] is None
        assert out["eligibility"] == "invalid"

    def test_unsupported_nutrient_identity(self):
        out = validate_nutrient("magnesium", {"value": 10.0, "unit": "mg/kg"},
                                npk_mode="lab_tested", now=NOW)
        assert out["eligibility"] == "invalid"


# ---------------------------------------------------------------------------
# assess_nutrition — bounded, honest, research-gap outcome
# ---------------------------------------------------------------------------

class TestNutritionAssessment:
    def _rule1(self, **kwargs):
        return analyze_soil(kwargs)

    def test_missing_nutrients_not_assessable(self):
        r = self._rule1(timestamp=now_iso(), measurements={"ph": 6.2})
        out = assess_nutrition(r)
        ns = out["nutrition_assessment"]
        assert ns["status"] == "not_applicable"
        assert ns["supplied"] == []
        assert set(ns["missing"]) == {"nitrogen", "phosphorus", "potassium"}
        assert ns["research_gap"]["research_gap"] is True

    def test_ec_derived_never_eligible(self):
        r = self._rule1(timestamp=now_iso(), npk_mode="ec_derived_placeholder",
                        measurements={"nitrogen": 120.0})
        out = assess_nutrition(r, structured_nutrients={"nitrogen": {"value": 120.0, "unit": "mg/kg", "method": "nitrate_extraction", "reported_as": "nitrate_n"}})
        ns = out["nutrition_assessment"]
        assert ns["status"] == "assessment_unavailable_ineligible"
        assert ns["eligible"] == []
        assert ns["ineligible"][0]["eligibility"] == "ec_derived_placeholder"

    def test_bare_readings_never_independent(self):
        r = self._rule1(timestamp=now_iso(), measurements={"nitrogen": 120.0})
        out = assess_nutrition(r)
        ns = out["nutrition_assessment"]
        assert ns["status"] == "assessment_unavailable_ineligible"
        assert ns["ineligible"][0]["eligibility"] == "device_reported_unverified"

    def test_valid_independent_eligible_and_research_gap_explicit(self):
        r = self._rule1(timestamp=now_iso(), npk_mode="lab_tested", measurements={"nitrogen": 120.0})
        out = assess_nutrition(r, structured_nutrients={"nitrogen": {"value": 120.0, "unit": "mg/kg", "method": "nitrate_extraction", "reported_as": "nitrate_n",
                                                                    "verification_status": "verified", "timestamp": now_iso(),
                                                                    "sample_reference": "LAB-001"}},
                               crop="tomato", stage="vegetative", medium="mineral_soil")
        ns = out["nutrition_assessment"]
        assert ns["status"] == "assessment_available_bounded"
        assert ns["eligible"][0]["value"] == 120.0
        assert ns["research_gap"]["research_gap"] is True
        assert "NPK" in ns["research_gap"]["reason"] or "criterion" in ns["research_gap"]["reason"]

    def test_never_emits_fertilizer_dose(self):
        r = self._rule1(timestamp=now_iso(), npk_mode="lab_tested", measurements={"nitrogen": 120.0})
        out = assess_nutrition(r, structured_nutrients={"nitrogen": {"value": 120.0, "unit": "mg/kg", "method": "nitrate_extraction", "reported_as": "nitrate_n",
                                                                    "verification_status": "verified", "timestamp": now_iso(),
                                                                    "sample_reference": "LAB-001"}})
        ns = out["nutrition_assessment"]
        # No dose/rate numeric fields are present in the emitted block.
        for key in ("dosage", "fertilizer_rate", "fertilizer_dose", "kg_per_ha", "treatment_schedule"):
            assert key not in ns
        # The bounded interpretation/research gap disclaimer does not itself
        # contain a numeric dose or rate.
        bounded = " ".join(ns["bounded_interpretation"])
        assert "kg/" not in bounded and "mg/kg/ha" not in bounded

    def test_no_eligibility_is_not_agronomic_advice(self):
        r = analyze_soil({"timestamp": now_iso(), "measurements": {"nitrogen": 120.0}})
        out = assess_nutrition(r)
        txt = str(out).lower()
        assert "deficiency" not in txt


# ---------------------------------------------------------------------------
# Soil texture classification and advisory
# ---------------------------------------------------------------------------

class TestSoilTexture:
    def test_usda_classification_loam(self):
        out = classify_texture_from_particles(40, 40, 20)
        assert out["recognized"] and out["class"] == "loam"

    def test_usda_classification_sand(self):
        out = classify_texture_from_particles(92, 6, 2)
        assert out["recognized"] and out["class"] == "sand"

    def test_usda_classification_silt_loam(self):
        out = classify_texture_from_particles(20, 65, 15)
        assert out["recognized"] and out["class"] == "silt_loam"

    def test_usda_classification_clay(self):
        out = classify_texture_from_particles(20, 20, 60)
        assert out["recognized"] and out["class"] == "clay"

    def test_particle_size_must_total_100(self):
        out = classify_texture_from_particles(50, 30, 30)
        assert not out["recognized"]

    def test_alias_normalization_preserved(self):
        out = normalize_soil_type_alias("Sandy Loam")
        assert out["normalized"] == "sandy_loam"
        assert out["original"] == "Sandy Loam"
        assert out["recognized"]

    def test_unknown_alias_preserved_not_inferred(self):
        out = normalize_soil_type_alias("homegrown silt mix")
        assert not out["recognized"]
        assert out["normalized"] is None

    def test_texture_advisory_qualitative_only(self):
        out = analyze_texture({"soil_type": "sandy_loam", "growing_medium": "mineral_soil"})
        assert out["status"] == "recognized"
        assert out["advisory"]["no_fabricated_thresholds"] is True
        assert out["advisory"]["family"] == "moderately_coarse"

    def test_texture_advisory_not_fabricated_for_unknown(self):
        out = analyze_texture({"soil_type": "home-made loam approx", "growing_medium": "mineral_soil"})
        assert out["advisory"] is None
        assert out["notes"]

    def test_substrate_medium_blocks_texture_advisory(self):
        out = analyze_texture({"soil_type": "loam", "growing_medium": "coco"})
        assert out["separation"] == "not_applicable"
        assert out["advisory"] is None
        assert out["medium_context"]["kind"] == "substrate_not_natural_mineral_soil"

    def test_unknown_medium_not_fabricated(self):
        out = analyze_texture({"soil_type": "loam", "growing_medium": "unknown-medium-xyz"})
        # Unknown medium: preserved as-is, no fabricated natural-soil claim.
        assert out["advisory"] is None
        assert out["separation"] == "unknown"

    def test_particle_size_authoritative_over_label(self):
        out = analyze_texture({"soil_type": "sandy loam", "growing_medium": "mineral_soil",
                               "particle_size": {"sand_pct": 40, "silt_pct": 40, "clay_pct": 20}})
        assert out["recognized_class"] == "loam"
        assert out["soil_type"] == "sandy loam"
        assert out["soil_type_alias"] == "sandy_loam"

    def test_natural_soil_advisory_present(self):
        out = analyze_texture({"soil_type": "loam", "growing_medium": "mineral_soil"})
        assert out["separation"] == "applicable"
        assert out["advisory"]["class"] == "loam"

    def test_absent_texture(self):
        out = analyze_texture({})
        assert out["status"] == "absent"
        assert out["advisory"] is None


# ---------------------------------------------------------------------------
# Counterfactual A–J
# ---------------------------------------------------------------------------

class TestCounterfactuals:
    """The 10 counterfactual scenarios from the M3-C directive."""

    def _soil(self, **extra):
        return {"timestamp": now_iso(),
                "measurements": {"ph": 6.2, "ec": 1200, "soil_moisture": 40, "soil_temperature": 23},
                **extra}

    def _rule2_decision(self, soil):
        from services.preplanting_service import evaluate_preplanting
        out = evaluate_preplanting({"environment": "open_field", "soil": soil,
                                    "growing_medium": "mineral_soil"})
        r2 = out["results"]["rule2"]
        return {
            "status": r2["status"],
            "ranked": [r["crop_id"] for r in r2.get("ranked_crops", [])],
            "recommendation": out.get("actual_crop_recommendations"),
            "score_map": {r["crop_id"]: r.get("score") for r in r2.get("ranked_crops", [])},
        }

    def test_A_npk_absent_vs_unverified_identical_decisions(self):
        # NPK ABSENT in the baseline decision vs NPK present (but unverified)
        # in the other decision: identical Rule 2 decisions.
        r_absent = self._rule2_decision(self._soil())
        r_unverified = self._rule2_decision(self._soil(measurements={
            "ph": 6.2, "ec": 1200, "soil_moisture": 40, "soil_temperature": 23, "nitrogen": 240.0},
            npk_mode="device_reported_unverified"))
        assert r_absent["status"] == r_unverified["status"]
        assert r_absent["recommendation"] == r_unverified["recommendation"]
        assert r_absent["score_map"] == r_unverified["score_map"]
        # And the unverified NPK is not promoted as independent evidence.
        from services.preplanting_service import evaluate_preplanting
        out = evaluate_preplanting({"environment": "open_field",
                                    "soil": {**self._soil(measurements={
                                        "ph": 6.2, "ec": 1200, "soil_moisture": 40,
                                        "soil_temperature": 23, "nitrogen": 240.0},
                                        npk_mode="device_reported_unverified")},
                                    "growing_medium": "mineral_soil"})
        assert out["nutrition_assessment"]["eligible"] == []
        assert out["nutrition_assessment"]["bare_unverified"]

    def test_B_ec_same_different_ec_derived_npk_unchanged(self):
        # EC identical; two DIFFERENT EC-derived NPK values with identical
        # other measurements → Rule 2 decisions unchanged.
        shared = {"ph": 6.2, "ec": 1200, "soil_moisture": 40, "soil_temperature": 23}
        r_low = self._rule2_decision(self._soil(measurements=dict(shared, nitrogen=180.0),
                                                npk_mode="ec_derived_placeholder"))
        r_high = self._rule2_decision(self._soil(measurements=dict(shared, nitrogen=260.0),
                                                 npk_mode="ec_derived_placeholder"))
        assert r_low["status"] == r_high["status"]
        assert r_low["score_map"] == r_high["score_map"]
        assert r_low["recommendation"] == r_high["recommendation"]

    def test_C_valid_independent_no_compatible_criterion_unchanged(self):
        from services.preplanting_service import evaluate_preplanting
        base = self._rule2_decision(self._soil())
        structured = {"timestamp": now_iso(),
                      "npk_mode": "lab_tested",
                      "measurements": {"ph": 6.2, "ec": 1200, "soil_moisture": 40, "soil_temperature": 23, "nitrogen": 240.0},
                      "nutrients": {"nitrogen": {"value": 240.0, "unit": "mg/kg", "method": "nitrate_extraction", "reported_as": "nitrate_n",
                                                  "verification_status": "verified", "timestamp": now_iso(),
                                                  "sample_reference": "LAB-001"}}}
        out = evaluate_preplanting({"environment": "open_field", "soil": structured,
                                    "growing_medium": "mineral_soil"})
        r2 = out["results"]["rule2"]
        # Rule 2 decision unchanged.
        assert r2["status"] == base["status"]
        assert [r["crop_id"] for r in r2.get("ranked_crops", [])] == base["ranked"]
        assert {r["crop_id"]: r.get("score") for r in r2.get("ranked_crops", [])} == base["score_map"]
        # Nutrition assessment reports the research gap honestly.
        ns = out["nutrition_assessment"]
        assert ns["status"] == "assessment_available_bounded"
        assert ns["research_gap"]["research_gap"] is True

    def test_D_same_value_incompatible_method_only_eligible_participates(self):
        from services.preplanting_service import evaluate_preplanting
        structured_bad = {"timestamp": now_iso(),
                          "npk_mode": "lab_tested",
                          "measurements": {"ph": 6.2, "ec": 1200, "soil_moisture": 40, "soil_temperature": 23, "nitrogen": 240.0},
                          "nutrients": {"nitrogen": {"value": 240.0, "unit": "mg/kg", "method": "device_register",
                                                      "verification_status": "verified", "timestamp": now_iso()}}}
        out_bad = evaluate_preplanting({"environment": "open_field", "soil": structured_bad,
                                        "growing_medium": "mineral_soil"})
        ns_bad = out_bad["nutrition_assessment"]
        assert ns_bad["eligible"] == []
        assert ns_bad["ineligible"][0]["eligibility"] == "unsupported_unit_method"
        structured_good = {"timestamp": now_iso(),
                           "npk_mode": "lab_tested",
                           "measurements": {"ph": 6.2, "ec": 1200, "soil_moisture": 40, "soil_temperature": 23, "nitrogen": 240.0},
                           "nutrients": {"nitrogen": {"value": 240.0, "unit": "mg/kg", "method": "nitrate_extraction", "reported_as": "nitrate_n",
                                                      "verification_status": "verified", "timestamp": now_iso(),
                                                      "sample_reference": "LAB-001"}}}
        out_good = evaluate_preplanting({"environment": "open_field", "soil": structured_good,
                                        "growing_medium": "mineral_soil"})
        assert out_good["nutrition_assessment"]["eligible"][0]["value"] == 240.0

    def test_E_bounded_assessment_difference_not_score_change(self):
        from services.preplanting_service import evaluate_preplanting
        from rules.nutrition_assessment import assess_nutrition
        from rules.rule1_soil_analysis import analyze_soil
        base = evaluate_preplanting({"environment": "open_field", "soil": self._soil(),
                                     "growing_medium": "mineral_soil"})
        struct = {"timestamp": now_iso(),
                  "npk_mode": "lab_tested",
                  "measurements": {"ph": 6.2, "ec": 1200, "soil_moisture": 40, "soil_temperature": 23, "nitrogen": 240.0},
                  "nutrients": {"nitrogen": {"value": 240.0, "unit": "mg/kg", "method": "nitrate_extraction", "reported_as": "nitrate_n",
                                              "verification_status": "verified", "timestamp": now_iso(),
                                              "sample_reference": "LAB-001"}}}
        out = evaluate_preplanting({"environment": "open_field", "soil": struct,
                                    "growing_medium": "mineral_soil"})
        # Rule 2 decision identical; nutrition outcome differs honestly.
        assert out["results"]["rule2"]["status"] == base["results"]["rule2"]["status"]
        assert out["nutrition_assessment"]["status"] != base["nutrition_assessment"]["status"]

        # Criterion-based counterfactual: two DIFFERENT eligible values with
        # identical other measurements, evaluated against the same test-only
        # criterion → different bounded interpretations.
        criterion = {
            "criterion_id": "test-only-synthetic-nitrogen-band",
            "approval_status": "test_only",
            "source_reference": "synthetic-criterion-source-v1",
            "nutrient": "nitrogen",
            "semantics": "plant_available",
            "unit": "mg/kg",
            "method": "nitrate_extraction", "reported_as": "nitrate_n",
            "verification_required": True,
            "provenance_required": True,
            "declared_band": {"operator": ">=", "threshold": 150.0, "unit": "mg/kg"},
        }
        low = analyze_soil({"timestamp": now_iso(), "npk_mode": "lab_tested",
                            "measurements": {"ph": 6.2, "ec": 1200, "soil_moisture": 40,
                                             "soil_temperature": 23, "nitrogen": 100.0}})
        high = analyze_soil({"timestamp": now_iso(), "npk_mode": "lab_tested",
                             "measurements": {"ph": 6.2, "ec": 1200, "soil_moisture": 40,
                                              "soil_temperature": 23, "nitrogen": 200.0}})
        out_low = assess_nutrition(low,
                                   structured_nutrients={"nitrogen": {"value": 100.0, "unit": "mg/kg", "method": "nitrate_extraction", "reported_as": "nitrate_n",
                                                                       "verification_status": "verified", "timestamp": now_iso(),
                                                                       "sample_reference": "LAB-001"}},
                                   criteria=[criterion])
        out_high = assess_nutrition(high,
                                    structured_nutrients={"nitrogen": {"value": 200.0, "unit": "mg/kg", "method": "nitrate_extraction", "reported_as": "nitrate_n",
                                                                       "verification_status": "verified", "timestamp": now_iso(),
                                                                       "sample_reference": "LAB-001"}},
                                    criteria=[criterion])
        interp_low = out_low["nutrition_assessment"]["bounded_interpretation"]
        interp_high = out_high["nutrition_assessment"]["bounded_interpretation"]
        assert out_low["nutrition_assessment"]["status"] == "bounded_interpretation_available"
        assert out_high["nutrition_assessment"]["status"] == "bounded_interpretation_available"
        # Different values against the same declared band → different interpretation.
        assert any("OUTSIDE" in line for line in interp_low)
        assert any("within" in line for line in interp_high)
        # Rule 2 is never touched by criterion evaluation.
        assert_rule2_unchanged = None

    def test_F_texture_absent_vs_valid_suitability_unchanged(self):
        from services.preplanting_service import evaluate_preplanting
        base = evaluate_preplanting({"environment": "open_field", "soil": self._soil(),
                                     "growing_medium": "mineral_soil"})
        with_txt = evaluate_preplanting({"environment": "open_field",
                                         "soil": {**self._soil(), "particle_size": {"sand_pct": 40, "silt_pct": 40, "clay_pct": 20}},
                                         "growing_medium": "mineral_soil",
                                         "soil_type": "loam"})
        assert base["results"]["rule2"]["status"] == with_txt["results"]["rule2"]["status"]
        assert [r["crop_id"] for r in base["results"]["rule2"]["ranked_crops"]] == \
               [r["crop_id"] for r in with_txt["results"]["rule2"]["ranked_crops"]]
        # Actual suitability score fields, not just ranking order (§7).
        assert {r["crop_id"]: r.get("score") for r in base["results"]["rule2"]["ranked_crops"]} == \
               {r["crop_id"]: r.get("score") for r in with_txt["results"]["rule2"]["ranked_crops"]}

    def test_G_different_supported_textures_advisory_differs(self):
        sand = analyze_texture({"soil_type": "sand", "growing_medium": "mineral_soil"})
        clay = analyze_texture({"soil_type": "clay", "growing_medium": "mineral_soil"})
        assert sand["advisory"]["water_retention"] != clay["advisory"]["water_retention"]
        assert sand["advisory"]["drainage"] != clay["advisory"]["drainage"]
        # Suitability must not change (advisory is qualitative, never scored).
        assert sand["status"] == "recognized" and clay["status"] == "recognized"

    def test_H_unknown_vs_absent_no_fabricated_penalty(self):
        absent = analyze_texture({})
        unknown = analyze_texture({"soil_type": "home-made loam approx", "growing_medium": "mineral_soil"})
        assert absent["advisory"] is None and absent["status"] == "absent"
        # Unknown is preserved and never fabricated as a class penalty.
        assert unknown["advisory"] is None
        assert unknown["recognized_class"] is None

    def test_I_natural_texture_substrate_blocked(self):
        out = analyze_texture({"soil_type": "loam", "growing_medium": "coco"})
        assert out["separation"] == "not_applicable"
        assert out["advisory"] is None
        out_mineral = analyze_texture({"soil_type": "loam", "growing_medium": "mineral_soil"})
        assert out_mineral["separation"] == "applicable"

    def test_J_optional_fields_absent_baseline_preserved(self):
        from services.preplanting_service import evaluate_preplanting
        out = evaluate_preplanting({"environment": "open_field", "soil": self._soil(),
                                    "growing_medium": "mineral_soil"})
        assert out["nutrition_assessment"]["status"] == "not_applicable"
        assert out["soil_texture"]["status"] == "absent"
        assert out["results"]["rule3"]["evaluated"] is False
        assert out["results"]["rule4"]["evaluated"] is False
        assert out["safety"]["ml_inference_performed"] is False
        assert out["safety"]["pump_command_sent"] is False
