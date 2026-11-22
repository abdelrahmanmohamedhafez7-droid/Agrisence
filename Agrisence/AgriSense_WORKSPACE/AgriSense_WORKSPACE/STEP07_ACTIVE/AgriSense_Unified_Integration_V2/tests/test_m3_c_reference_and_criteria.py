"""M3-C reference fixtures and evidence for the independent review (§3–§7).

These tests lock in the corrected reference values documented in the M3-C
independent review:

  §3  — USDA/NRCS boundary classification (Soil Survey Manual / NRCS Handbook
        No. 18, 2017, ch. 3, pp. 122–125). Twelve-class reference fixtures +
        boundary/transition cases. Self-referential expected values are
        FORBIDDEN — each expected class comes from the official boundary
        conditions, never from whatever the function returns.
  §3  — the three defect reproductions: Case A (sand=55, silt=15, clay=30),
        Case B (sand=55, silt=5, clay=40), Case C (sand=50, silt=45, clay=5).
  §5  — nutrient-validation defects A–H reproduced against the corrected
        implementation: (A) missing unit, (B) missing timestamp, (C)
        nutrient-specific method recognition, (D) unit conversion before
        range check, (E) lab freshness, (F) structured vs bare conflict,
        (G) caller-declared verified without supporting evidence,
        (H) malformed metadata.
  §6  — synthetic test-only criterion mechanism tests.
"""
import math
from datetime import datetime, timezone, timedelta

from rules.nutrition_assessment import assess_nutrition, validate_nutrient
from rules.rule1_soil_analysis import analyze_soil
from rules.soil_texture import USDA_PREDICATES, analyze_texture, classify_texture_from_particles

NOW = datetime.now(timezone.utc)


def now_iso():
    return NOW.isoformat()


# ---------------------------------------------------------------------------
# §3 — USDA reference fixtures (official boundary conditions, 12 classes)
# ---------------------------------------------------------------------------
# One expected class per USDA class, derived from the official boundary
# conditions (not from the implementation's output):
REFFIXTURES = [
    # sand zone: sand > 85; silt + 1.5*clay < 15
    (90, 5, 5, "sand"),                # silt + 1.5*clay = 12.5 < 15 ✓
    # loamy sand: 70<=sand<=90; silt + 1.5*clay >= 15; silt + 2*clay < 30
    (85, 12, 3, "loamy_sand"),         # sand=85 NOT > 85 (not sand); 16.5 >= 15; 18 < 30 ✓
    # sandy loam branch 1: 7<=clay<20; sand>52; silt + 2*clay >= 30
    (65, 25, 10, "sandy_loam"),        # clay=10 in [7,20); sand=65>52; 45>=30 ✓
    # loam: 7<=clay<27; 28<=silt<50; sand<=52
    (40, 40, 20, "loam"),              # 20 in [7,27); 40 in [28,50); 40<=52 ✓
    # silt loam branch 1: silt>=50; 12<=clay<27
    (30, 50, 20, "silt_loam"),        # silt=50; clay=20 in [12,27) ✓
    # silt: silt>=80; clay<12
    (15, 85, 0, "silt"),              # silt=85; clay=0<12 ✓
    # sandy clay loam: 20<=clay<35; silt<28; sand>45
    (50, 25, 25, "sandy_clay_loam"),  # clay=25 in [20,35); silt=25<28; sand=50>45 ✓
    # clay loam: 27<=clay<40; 20<sand<=45
    (40, 25, 35, "clay_loam"),        # clay=35 in [27,40); sand=40 in (20,45] ✓
    # silty clay loam: 27<=clay<40; sand<=20
    (15, 55, 30, "silty_clay_loam"),  # clay=30 in [27,40); sand=15<=20 ✓
    # sandy clay: clay>=35; sand>45
    (50, 15, 35, "sandy_clay"),       # clay=35; sand=50>45 ✓
    # silty clay: clay>=40; silt>=40
    (15, 45, 40, "silty_clay"),       # clay=40; silt=45>=40 ✓
    # clay: clay>=40; sand<=45; silt<40
    (30, 30, 40, "clay"),            # clay=40; sand=30<=45; silt=30<40 ✓
]


class TestUSDAReferences:
    def test_reference_fixtures_classify_correctly(self):
        for sand, silt, clay, expected in REFFIXTURES:
            out = classify_texture_from_particles(sand, silt, clay)
            assert out["recognized"], f"expected recognized for sand={sand} silt={silt} clay={clay}: {out}"
            assert out["class"] == expected, f"sand={sand} silt={silt} clay={clay} → {out['class']} (expected {expected})"

    def test_reference_covers_twelve_classes(self):
        used = {expected for _s, _si, _c, expected in REFFIXTURES}
        expected_classes = {
            "sand", "loamy_sand", "sandy_loam", "loam", "silt_loam", "silt",
            "sandy_clay_loam", "clay_loam", "silty_clay_loam",
            "sandy_clay", "silty_clay", "clay",
        }
        assert used == expected_classes

    def test_boundary_transition_cases(self):
        # Explicit boundary and transition cases (official SSM boundary values).
        cases = [
            # sand / loamy-sand boundary: sand=85 is NOT > 85 (not sand)
            (85, 12, 3, "loamy_sand"),
            # sand / loamy-sand: sand=86 with silt+1.5*clay=18 >= 15 → loamy sand, not sand
            (86, 6, 8, "loamy_sand"),
            # sandy loam branch 2 silt wedge: clay<7; silt<50; silt+2*clay>=30
            (51, 49, 0, "sandy_loam"),
            # loam / sandy-loam boundary: sand=52 is <= 52 (not sand>52), clay in [7,27), silt in [28,50)
            (52, 28, 20, "loam"),
            # sandy loam branch 1 boundary: sand=53 > 52, silt+2*clay >= 30
            (53, 30, 17, "sandy_loam"),
            # clay-loam radius boundary: sand=45 inclusive (not > 45), clay 35 in [27,40)
            (45, 20, 35, "clay_loam"),
            # sandy-clay-loam upper silt boundary: silt<28 (27 < 28 ✓)
            (50, 27, 23, "sandy_clay_loam"),
            # silty-clay-loam sand boundary: sand=20 inclusive
            (20, 45, 35, "silty_clay_loam"),
        ]
        for sand, silt, clay, expected in cases:
            out = classify_texture_from_particles(sand, silt, clay)
            assert out["recognized"] and out["class"] == expected, (
                f"boundary case sand={sand} silt={silt} clay={clay} → {out.get('class')} (expected {expected})")

    def test_Case_A_sand_55_silt_15_clay_30(self):
        # Defect reproduction Case A: was sandy_loam; expected sandy_clay_loam.
        out = classify_texture_from_particles(55, 15, 30)
        assert out["recognized"] and out["class"] == "sandy_clay_loam"

    def test_Case_B_sand_55_silt_5_clay_40(self):
        # Defect reproduction Case B: was sandy_loam; expected sandy_clay.
        out = classify_texture_from_particles(55, 5, 40)
        assert out["recognized"] and out["class"] == "sandy_clay"

    def test_Case_C_sand_50_silt_45_clay_5(self):
        # Defect reproduction Case C: was unrecognized; expected sandy_loam.
        out = classify_texture_from_particles(50, 45, 5)
        assert out["recognized"] and out["class"] == "sandy_loam"

    def test_particle_size_must_total_100(self):
        # total tolerance policy: ±3.0%
        out = classify_texture_from_particles(50, 30, 30)   # 90 < 97
        assert not out["recognized"]
        out = classify_texture_from_particles(49, 31, 30)   # 110 > 103
        assert not out["recognized"]
        out = classify_texture_from_particles(50, 30, 20)   # 100 exactly
        assert out["recognized"]


# ---------------------------------------------------------------------------
# §5 — Nutrient validation defect reproductions
# ---------------------------------------------------------------------------
class TestTextureProvenanceAndApplicability:
    """§3–§5: texture provenance discipline and advisory applicability."""

    @staticmethod
    def _payload(**kwargs):
        base = {"soil_type": "loam",
                "particle_size": {"sand_pct": 40.0, "silt_pct": 40.0,
                                  "clay_pct": 20.0},
                "growing_medium": "mineral_soil"}
        base.update(kwargs)
        return base

    def test_user_supplied_particles_never_reported_as_verified_lab(self):
        out = analyze_texture(self._payload())
        cls = out["classification"]
        assert cls["provenance"] == "user_supplied_not_verified"
        assert cls["basis"] == "calculated_from_user_supplied_particle_size"
        joined = " ".join(out["notes"])
        assert "verified_lab" not in joined.lower()

    def test_caller_declared_verified_lab_is_reported_as_caller_declared(self):
        out = analyze_texture(self._payload(
            particle_size={"sand_pct": 40.0, "silt_pct": 40.0,
                          "clay_pct": 20.0, "provenance": "verified_lab"}))
        cls = out["classification"]
        assert cls["provenance"] == "caller_declared_verified_lab"
        joined = " ".join(out["notes"])
        assert "NOT system-verified" in joined

    def test_declared_label_kept_distinct_from_classification(self):
        out = analyze_texture(self._payload(
            soil_type="sandy_loam",
            particle_size={"sand_pct": 40.0, "silt_pct": 40.0, "clay_pct": 20.0}))
        assert out["declared_label"]["normalized"] == "sandy_loam"
        assert out["classification"]["value"] == "loam"
        assert out["declared_label"]["origin"] == "caller_declared_label"
        joined = " ".join(out["notes"])
        assert "differs" in joined

    def test_advisory_emitted_only_for_natural_mineral_context(self):
        out = analyze_texture(self._payload())
        assert out["separation"] == "applicable"
        assert out["advisory"] is not None
        assert out["advisory"]["basis"].startswith("qualitative FAO/NRCS")
        assert out["advisory"]["no_fabricated_thresholds"] is True

    def test_advisory_suppressed_for_substrate_medium(self):
        out = analyze_texture(self._payload(growing_medium="coco"))
        assert out["separation"] == "not_applicable"
        assert out["medium_context"]["kind"] == "substrate_not_natural_mineral_soil"
        assert out["advisory"] is None

    def test_advisory_suppressed_for_unknown_medium(self):
        out = analyze_texture(self._payload(growing_medium="made_up_medium"))
        assert out["separation"] == "unknown"
        assert out["medium_context"]["kind"] == "unknown_medium"
        assert out["advisory"] is None

    def test_advisory_suppressed_for_unspecified_medium(self):
        out = analyze_texture(self._payload(growing_medium=None))
        assert out["separation"] == "unspecified"
        assert out["medium_context"]["kind"] == "unspecified"
        assert out["advisory"] is None

    def test_substrate_classification_preserved_as_context_only(self):
        out = analyze_texture(self._payload(growing_medium="peat_perlite"))
        # Particle classification preserved as context even under a substrate medium.
        assert out["classification"]["value"] == "loam"
        assert out["advisory"] is None
        joined = " ".join(out["notes"])
        assert "preserved" in joined.lower()

    def test_no_fabricated_thresholds_or_scores_in_advisory(self):
        out = analyze_texture(self._payload())
        advisory = out["advisory"]
        # advisory never carries a numeric score, moisture %, or mm value
        for key, value in advisory.items():
            if key in ("class", "family", "basis", "water_retention",
                       "drainage", "aeration", "workability"):
                assert "%" not in str(value)
        assert advisory["no_fabricated_thresholds"] is True
        assert advisory["not_organic_matter_or_structure_claim"] is True

    def test_total_tolerance_boundary(self):
        # ±0.5 pp documented computational tolerance (narrow, honest — not
        # an arbitrary ±3 pp window). 99.5..100.5 accepted; outside rejected.
        assert classify_texture_from_particles(40, 40, 19.5)["recognized"] is True   # 99.5
        assert classify_texture_from_particles(40, 40, 20.0)["recognized"] is True   # 100.0
        assert classify_texture_from_particles(40, 40, 20.4)["recognized"] is True   # 100.4
        assert classify_texture_from_particles(40, 40, 18.4)["recognized"] is False  # 98.4 < 99.5
        assert classify_texture_from_particles(40, 40, 20.6)["recognized"] is False  # 100.6 > 100.5


class TestExhaustiveIntegerCoverage:
    """§3 — deterministic exhaustive coverage over all 5,151 valid integer
    compositions (sand+silt+clay == 100, each in [0, 100]).

    Asserts (a) exactly one USDA predicate matches each composition and
    (b) classify_texture_from_particles agrees with that single match.
    Source-backed boundary conditions: USDA/NRCS SSM ch. 3 (2017), pp. 122-125.
    """

    def test_exhaustive_5151_compositions_exactly_one_predicate(self):
        total = 0
        per_class = {}
        conflicts = []
        for s in range(101):
            for si in range(101 - s):
                c = 100 - s - si
                if c < 0:
                    continue
                total += 1
                matches = [name for name, pred in USDA_PREDICATES if pred(s, si, c)]
                if len(matches) != 1:
                    conflicts.append((s, si, c, len(matches), matches))
                    continue
                cls = classify_texture_from_particles(s, si, c)
                assert cls["recognized"] is True, f"sand={s} silt={si} clay={c}: {cls}"
                assert cls["class"] == matches[0]
                per_class[matches[0]] = per_class.get(matches[0], 0) + 1
        assert total == 5151
        assert conflicts == [], f"compositions with != 1 matching predicates: {conflicts[:5]}"
        assert len(per_class) == 12
        assert sum(per_class.values()) == 5151

    def test_individual_values_over_100_rejected(self):
        # Physically impossible inputs must be rejected — never normalized.
        for s, si, c in [(101, 0, 0), (0, 101, 0), (0, 0, 101)]:
            out = classify_texture_from_particles(s, si, c)
            assert out["recognized"] is False
            assert out["status"] == "invalid"

    def test_total_outside_tolerance_rejected_honestly(self):
        # Total 98.0 (within the historical ±3 window) must be rejected under
        # the narrow documented tolerance — never silently rescaled.
        out = classify_texture_from_particles(85, 13, 0)
        assert out["recognized"] is False
        assert out["status"] == "invalid"

    def test_malformed_particle_size_distinguished_from_absent(self):
        out = analyze_texture({"soil_type": "loam", "particle_size": "sand"})
        assert out["particle_size_status"] == "malformed"
        assert out["classification"] is None
        assert out["errors"]
        out = analyze_texture({"soil_type": "loam", "particle_size": {"sand_pct": 50}})
        assert out["particle_size_status"] == "malformed"
        out = analyze_texture({"soil_type": "loam", "particle_size": {"sand_pct": 40, "silt_pct": 40, "clay_pct": 20}})
        assert out["particle_size_status"] == "valid"
        out = analyze_texture({"soil_type": "loam", "particle_size": {"sand_pct": 50, "silt_pct": 50, "clay_pct": -1}})
        assert out["particle_size_status"] == "invalid"


class TestDefectReproductions:
    """One test per defect letter; each reproduces the described failure mode
    against the CORRECTED implementation."""

    def test_A_missing_unit_not_eligible(self):
        # Defect A: missing unit must not be promoted to valid_eligible.
        out = validate_nutrient("nitrogen", {"value": 10.0, "method": "nitrate_extraction",
                                             "reported_as": "nitrate_n",
                                             "verification_status": "verified", "timestamp": now_iso(),
                                             "sample_reference": "LAB-001"},
                                npk_mode="lab_tested", now=NOW)
        assert out["eligibility"] != "valid_eligible"
        assert out["eligibility"] == "declared_independent_with_incomplete_verification"

    def test_B_missing_timestamp_not_eligible(self):
        # Defect B: missing timestamp must not be promoted to valid_eligible.
        out = validate_nutrient("nitrogen", {"value": 10.0, "unit": "mg/kg", "method": "nitrate_extraction",
                                             "reported_as": "nitrate_n",
                                             "verification_status": "verified",
                                             "sample_reference": "LAB-001"},
                                npk_mode="lab_tested", now=NOW)
        assert out["eligibility"] != "valid_eligible"
        assert out["eligibility"] == "declared_independent_with_incomplete_verification"

    def test_C_method_not_nutrient_specific(self):
        # Defect C: Olsen P must NOT be accepted for potassium or nitrogen.
        out_k = validate_nutrient("potassium", {"value": 10.0, "unit": "mg/kg", "method": "olsen_p",
                                                "verification_status": "verified", "timestamp": now_iso(),
                                                "sample_reference": "LAB-001"},
                                   npk_mode="lab_tested", now=NOW)
        assert out_k["eligibility"] == "unsupported_unit_method"
        out_n = validate_nutrient("nitrogen", {"value": 10.0, "unit": "mg/kg", "method": "olsen_p",
                                               "verification_status": "verified", "timestamp": now_iso(),
                                               "sample_reference": "LAB-001"},
                                  npk_mode="lab_tested", now=NOW)
        assert out_n["eligibility"] == "unsupported_unit_method"

    def test_D_unit_conversion_before_range_check(self):
        # Defect D: 5 g/kg must be converted to 5000 mg/kg (canonical basis
        # preserved for the record and for all downstream comparisons).
        out = validate_nutrient("nitrogen", {"value": 5.0, "unit": "g/kg", "method": "nitrate_extraction",
                                             "reported_as": "nitrate_n",
                                             "verification_status": "verified", "timestamp": now_iso(),
                                             "sample_reference": "LAB-001"},
                                npk_mode="lab_tested", now=NOW)
        assert out["value"] == 5000.0               # canonical basis recorded (converted)
        assert out["original_value"] == 5.0          # original measurement preserved
        assert out["original_unit"] == "g/kg"
        out_ppm = validate_nutrient("nitrogen", {"value": 500.0, "unit": "ppm", "method": "nitrate_extraction",
                                                 "reported_as": "nitrate_n",
                                                 "measurement_basis": "mass_mass",
                                                 "verification_status": "verified", "timestamp": now_iso(),
                                                 "sample_reference": "LAB-001"},
                                    npk_mode="lab_tested", now=NOW)
        assert out_ppm["eligibility"] == "valid_eligible"
        assert out_ppm["value"] == 500.0

    def test_lab_value_not_rejected_solely_for_hardware_register_limit(self):
        # §4: a laboratory result exceeding the ZTS hardware sensor register
        # maximum must NOT be rejected solely because of it (no ZTS limit for
        # lab results). The same value IS rejected on the hardware-register path.
        out = validate_nutrient("nitrogen", {"value": 5000.0, "unit": "mg/kg", "method": "nitrate_extraction",
                                             "reported_as": "nitrate_n",
                                             "verification_status": "verified", "timestamp": now_iso(),
                                             "sample_reference": "LAB-001"},
                                npk_mode="lab_tested", now=NOW)
        assert out["eligibility"] == "valid_eligible"
        assert out["value"] == 5000.0
        out_dev = validate_nutrient("nitrogen", {"value": 5000.0, "unit": "mg/kg", "method": "nitrate_extraction",
                                                 "reported_as": "nitrate_n",
                                                 "verification_status": "verified", "timestamp": now_iso(),
                                                 "sample_reference": "LAB-001"},
                                    npk_mode="device_reported_unverified", now=NOW)
        assert out_dev["eligibility"] == "invalid"
        assert any("range" in e for e in out_dev["errors"])

    def test_E_lab_samples_not_freshness_gated(self):
        # Defect E: laboratory sample is NOT freshness-gated by default.
        stale = (NOW - timedelta(days=30)).isoformat()
        out = validate_nutrient("nitrogen", {"value": 10.0, "unit": "mg/kg", "method": "nitrate_extraction",
                                             "reported_as": "nitrate_n",
                                             "verification_status": "verified", "timestamp": stale,
                                             "sample_reference": "LAB-001"},
                                npk_mode="lab_tested", now=NOW)
        assert out["eligibility"] == "valid_eligible"   # no implicit lab freshness window
        # Live sensor mode IS freshness-gated with the default 1800 s window:
        live_stale = (NOW - timedelta(seconds=2000)).isoformat()
        out_live = validate_nutrient("nitrogen", {"value": 10.0, "unit": "mg/kg", "method": "nitrate_extraction",
                                                  "reported_as": "nitrate_n",
                                                  "verification_status": "verified", "timestamp": live_stale,
                                                  "sample_reference": "LAB-001"},
                                     npk_mode="independent_sensor", now=NOW)
        assert out_live["eligibility"] == "stale"

    def test_F_structured_vs_bare_conflict_detected(self):
        # Defect F: structured value conflicting with the bare Rule 1 reading is
        # NOT promoted; both are preserved and reported.
        entry = {"value": 100.0, "unit": "mg/kg", "method": "nitrate_extraction",
                 "reported_as": "nitrate_n",
                 "verification_status": "verified", "timestamp": now_iso(),
                 "sample_reference": "LAB-001"}
        rule1 = analyze_soil({"timestamp": now_iso(), "npk_mode": "lab_tested",
                              "measurements": {"ph": 6.2, "ec": 1200, "soil_moisture": 40,
                                               "soil_temperature": 23, "nitrogen": 240.0}})
        out = assess_nutrition(rule1, structured_nutrients={"nitrogen": entry})
        ns = out["nutrition_assessment"]
        assert ns["eligible"] == []
        assert ns["ineligible"][0]["eligibility"] == "declared_independent_with_incomplete_verification"
        assert "conflict" in ns["ineligible"][0]
        assert ns["bare_unverified"][0]["value"] == 240.0

    def test_G_caller_declared_verified_without_evidence_not_eligible(self):
        # Defect G: a caller-declared "verified" status alone is NOT sufficient.
        out = validate_nutrient("nitrogen", {"value": 10.0, "unit": "mg/kg", "method": "nitrate_extraction",
                                             "reported_as": "nitrate_n",
                                             "verification_status": "verified", "timestamp": now_iso()},
                                npk_mode="lab_tested", now=NOW)
        assert out["eligibility"] == "declared_independent_with_incomplete_verification"
        # With supporting evidence, it becomes eligible.
        out2 = validate_nutrient("nitrogen", {"value": 10.0, "unit": "mg/kg", "method": "nitrate_extraction",
                                              "reported_as": "nitrate_n",
                                              "verification_status": "verified", "timestamp": now_iso(),
                                              "sample_reference": "LAB-001"},
                                 npk_mode="lab_tested", now=NOW)
        assert out2["eligibility"] == "valid_eligible"

    def test_H_malformed_metadata_no_exceptions(self):
        # Defect H: malformed/extreme inputs must not raise or fabricate.
        out = validate_nutrient("nitrogen", {"value": None, "unit": 42, "method": ["nitrate_extraction"]},
                                npk_mode="lab_tested", now=NOW)
        assert out["eligibility"] == "invalid"
        # Non-string metadata must not crash and must not silently count as evidence.
        out2 = validate_nutrient("nitrogen", {"value": 10.0, "unit": "mg/kg", "method": "nitrate_extraction",
                                              "reported_as": "nitrate_n",
                                              "verification_status": "verified", "timestamp": now_iso(),
                                              "sample_reference": 12345, "sample_depth": ["0-20cm"]},
                                 npk_mode="lab_tested", now=NOW)
        assert out2["eligibility"] == "declared_independent_with_incomplete_verification"
        # Extreme but finite value: reportable (lab not the ZTS hardware range);
        # finite + non-negative must not invalidate.
        out3 = validate_nutrient("nitrogen", {"value": 1e300, "unit": "mg/kg", "method": "nitrate_extraction",
                                              "reported_as": "nitrate_n",
                                              "verification_status": "verified", "timestamp": now_iso(),
                                              "sample_reference": "LAB-001"},
                                 npk_mode="lab_tested", now=NOW)
        assert out3["eligibility"] == "valid_eligible"
        assert math.isfinite(out3["value"])


# ---------------------------------------------------------------------------
# §6 — Synthetic test-only criterion mechanism
# ---------------------------------------------------------------------------
class TestCriterionMechanism:
    def _criterion(self, **overrides):
        base = {
            "criterion_id": "synthetic-nitrogen-band-v1",
            "approval_status": "test_only",
            "source_reference": "synthetic-criterion-source-v1",
            "nutrient": "nitrogen",
            "semantics": "plant_available",
            "unit": "mg/kg",
            "method": "nitrate_extraction",
            "crop": "tomato",
            "stage": "vegetative",
            "medium": "mineral_soil",
            "verification_required": True,
            "provenance_required": True,
            "declared_band": {"operator": ">=", "threshold": 150.0, "unit": "mg/kg"},
        }
        base.update(overrides)
        return base

    def _rule1(self, nitrogen=200.0):
        return analyze_soil({"timestamp": now_iso(), "npk_mode": "lab_tested",
                             "measurements": {"ph": 6.2, "ec": 1200, "soil_moisture": 40,
                                              "soil_temperature": 23, "nitrogen": nitrogen}})

    def _structured(self, nitrogen=200.0):
        return {"nitrogen": {"value": nitrogen, "unit": "mg/kg", "method": "nitrate_extraction",
                             "reported_as": "nitrate_n",
                             "verification_status": "verified", "timestamp": now_iso(),
                             "sample_reference": "LAB-001"}}

    def _assess(self, **kwargs):
        nitrogen = kwargs.pop("nitrogen", 200.0)
        criterion = kwargs.pop("criterion", self._criterion())
        return assess_nutrition(
            self._rule1(nitrogen),
            structured_nutrients=self._structured(nitrogen),
            crop="tomato", stage="vegetative", medium="mineral_soil",
            criteria=[criterion] if criterion else None,
            **kwargs,
        )

    def test_compatible_criterion_bounded_assessment(self):
        out = self._assess()
        ns = out["nutrition_assessment"]
        assert ns["status"] == "bounded_interpretation_available"
        assert ns["criteria"]["compatible_count"] == 1
        assert ns["criteria"]["test_only_compatible_count"] == 1
        assert ns["criteria"]["production_default_collection_empty"] is True
        joined = " ".join(ns["bounded_interpretation"])
        assert "test" in joined.lower()

    def test_different_values_different_interpretation(self):
        out_low = self._assess(nitrogen=80.0)
        out_high = self._assess(nitrogen=220.0)
        low_lines = " ".join(out_low["nutrition_assessment"]["bounded_interpretation"])
        high_lines = " ".join(out_high["nutrition_assessment"]["bounded_interpretation"])
        assert "OUTSIDE" in low_lines
        assert "within" in high_lines.lower()

    def test_incompatible_method_no_use(self):
        out = self._assess(criterion=self._criterion(method="olsen_p"))
        ns = out["nutrition_assessment"]
        assert ns["eligible"]  # record remains eligible as a record
        assert ns["criteria"]["compatible_count"] == 0
        assert ns["status"] == "no_compatible_criterion"

    def test_incompatible_unit_no_use(self):
        out = self._assess(criterion=self._criterion(unit="mg/L"))
        ns = out["nutrition_assessment"]
        assert ns["criteria"]["compatible_count"] == 0

    def test_same_canonical_unit_basis_compatible(self):
        # ppm and mg/kg are documented as the same canonical basis; a
        # criterion declaring ppm against a record in mg/kg matches — provided
        # the explicit mass/mass measurement basis is declared.
        out = self._assess(criterion=self._criterion(unit="ppm", measurement_basis="mass_mass"))
        ns = out["nutrition_assessment"]
        assert ns["criteria"]["compatible_count"] == 1

    def test_incompatible_crop_no_use(self):
        out = self._assess(criterion=self._criterion(crop="cucumber"))
        assert out["nutrition_assessment"]["criteria"]["compatible_count"] == 0

    def test_incompatible_stage_no_use(self):
        out = self._assess(criterion=self._criterion(stage="flowering"))
        assert out["nutrition_assessment"]["criteria"]["compatible_count"] == 0

    def test_incompatible_medium_no_use(self):
        out = self._assess(criterion=self._criterion(medium="coco"))
        assert out["nutrition_assessment"]["criteria"]["compatible_count"] == 0

    def test_incomplete_provenance_no_use(self):
        entry_no_ref = {"nitrogen": {"value": 200.0, "unit": "mg/kg", "method": "nitrate_extraction",
                                     "reported_as": "nitrate_n",
                                     "verification_status": "verified", "timestamp": now_iso()}}
        out = assess_nutrition(
            self._rule1(200.0), structured_nutrients=entry_no_ref,
            crop="tomato", stage="vegetative", medium="mineral_soil",
            criteria=[self._criterion()])
        ns = out["nutrition_assessment"]
        # No supporting reference → not eligible; criteria cannot match.
        assert ns["criteria"]["compatible_count"] == 0

    def test_absent_criterion_documented_research_gap(self):
        out = self._assess(criterion=None)
        ns = out["nutrition_assessment"]
        assert ns["status"] == "assessment_available_bounded"
        assert ns["criteria"]["incall_count"] == 0
        assert ns["criteria"]["production_default_collection_empty"] is True
        assert ns["research_gap"]["research_gap"] is True

    def test_synthetic_criterion_never_production_approved(self):
        out = self._assess()
        ns = out["nutrition_assessment"]
        assert ns["criteria"]["production_approved"] == []
        for outcome in ns["criteria"]["evaluation"]:
            assert outcome["approval_status"] != "production_approved"

    def test_wrong_nutrient_criterion_no_use(self):
        out = self._assess(criterion=self._criterion(nutrient="phosphorus"))
        assert out["nutrition_assessment"]["criteria"]["compatible_count"] == 0

    # ---- §6: criterion-unit comparison ----

    def test_criterion_unit_conversion_g_kg_to_mg_kg_normalized(self):
        # 200 mg/kg vs >= 0.5 g/kg: 0.5 g/kg == 500 mg/kg; 200 >= 500 is False —
        # not the raw 200 >= 0.5 comparison.
        criterion = self._criterion(
            unit="g/kg",
            declared_band={"operator": ">=", "threshold": 0.5, "unit": "g/kg"},
        )
        out = self._assess(criterion=criterion)
        ns = out["nutrition_assessment"]
        evaluation = ns["criteria"]["evaluation"][0]
        assert evaluation["compatible"] is True
        joined = " ".join(ns["bounded_interpretation"])
        assert "OUTSIDE" in joined
        # Normalized evidence preserved for the record.
        out2 = self._assess(nitrogen=600.0, criterion=criterion)
        joined2 = " ".join(out2["nutrition_assessment"]["bounded_interpretation"])
        assert "within" in joined2.lower()

    def test_criterion_ppm_same_mass_mass_basis_compatible(self):
        # ppm is exactly mg/kg (mass/mass): 200 mg/kg vs >= 150 ppm matches.
        criterion = self._criterion(
            unit="ppm",
            measurement_basis="mass_mass",
            declared_band={"operator": ">=", "threshold": 150.0, "unit": "ppm"},
        )
        out = self._assess(criterion=criterion)
        ns = out["nutrition_assessment"]
        assert ns["criteria"]["compatible_count"] == 1
        joined = " ".join(ns["bounded_interpretation"])
        assert "within" in joined.lower()

    def test_criterion_band_unit_mg_L_rejected_as_incompatible_basis(self):
        # mg/L is a solution-concentration unit, not a mass/mass soil unit.
        criterion = self._criterion(
            unit="mg/kg",
            declared_band={"operator": ">=", "threshold": 150.0, "unit": "mg/L"},
        )
        out = self._assess(criterion=criterion)
        ns = out["nutrition_assessment"]
        assert ns["criteria"]["compatible_count"] == 0

    def test_criterion_band_unit_mg_L_criterion_unit_rejected(self):
        out = self._assess(criterion=self._criterion(unit="mg/L"))
        assert out["nutrition_assessment"]["criteria"]["compatible_count"] == 0

    def test_criterion_missing_band_fails_closed(self):
        criterion = self._criterion(declared_band=None)
        out = self._assess(criterion=criterion)
        ns = out["nutrition_assessment"]
        evaluation = ns["criteria"]["evaluation"][0]
        # Absent band is a documented research-gap path, not a crash or an
        # invented threshold.
        assert evaluation["compatible"] is True  # criterion shape itself is valid

    def test_criterion_malformed_band_threshold_fails_closed(self):
        criterion = self._criterion(
            declared_band={"operator": ">=", "threshold": "not-a-number", "unit": "mg/kg"},
        )
        out = self._assess(criterion=criterion)
        ns = out["nutrition_assessment"]
        evaluation = ns["criteria"]["evaluation"][0]
        assert evaluation["compatible"] is False
        assert any("threshold" in r for r in evaluation["reasons"])

    def test_criterion_band_nonfinite_threshold_fails_closed(self):
        criterion = self._criterion(
            declared_band={"operator": ">=", "threshold": math.inf, "unit": "mg/kg"},
        )
        out = self._assess(criterion=criterion)
        evaluation = out["nutrition_assessment"]["criteria"]["evaluation"][0]
        assert evaluation["compatible"] is False

    def test_criterion_bad_operator_fails_closed(self):
        criterion = self._criterion(
            declared_band={"operator": "<>", "threshold": 150.0, "unit": "mg/kg"},
        )
        out = self._assess(criterion=criterion)
        evaluation = out["nutrition_assessment"]["criteria"]["evaluation"][0]
        assert evaluation["compatible"] is False

    def test_criterion_band_original_and_normalized_values_preserved(self):
        criterion = self._criterion(
            unit="g/kg",
            declared_band={"operator": ">=", "threshold": 0.5, "unit": "g/kg"},
        )
        out = self._assess(criterion=criterion)
        ns = out["nutrition_assessment"]
        evaluation = ns["criteria"]["evaluation"][0]
        assert evaluation["compatible"] is True
        # The bounded interpretation statement carries both the declared
        # threshold and its normalized mg/kg value.
        joined = " ".join(ns["bounded_interpretation"])
        assert "0.50 g/kg" in joined
        assert "500.00 mg/kg" in joined

    # ---- §7: criterion authority boundary ----

    def test_in_call_production_approved_never_trusted_by_string_alone(self):
        # A caller declaring approval_status="production_approved" must NOT
        # become production-usable: the trusted production collection is EMPTY
        # in this milestone.
        criterion = self._criterion(approval_status="production_approved")
        out = self._assess(criterion=criterion)
        ns = out["nutrition_assessment"]
        evaluation = ns["criteria"]["evaluation"][0]
        assert evaluation["approval_status"] == "production_approved"
        assert evaluation["use_allowed"] is False
        assert evaluation["outcome"] == "not_production_usable"
        assert ns["criteria"]["production_approved"] == []
        assert ns["criteria"]["production_default_collection_empty"] is True

    def test_test_only_criterion_compatible_never_production_usable(self):
        out = self._assess()
        evaluation = out["nutrition_assessment"]["criteria"]["evaluation"][0]
        assert evaluation["approval_status"] == "test_only"
        assert evaluation["use_allowed"] is False
        assert evaluation["outcome"] == "test_only"

    def test_environment_propagation_to_criterion_context(self):
        # The criterion declares an environment; the service/workflow must
        # propagate it for the match.
        criterion = self._criterion(environment="open_field")
        out = self._assess(criterion=criterion, environment="open_field")
        assert out["nutrition_assessment"]["criteria"]["compatible_count"] == 1
        out_other = self._assess(criterion=criterion, environment="greenhouse")
        assert out_other["nutrition_assessment"]["criteria"]["compatible_count"] == 0

    def test_missing_environment_in_context_fails_closed(self):
        criterion = self._criterion(environment="open_field")
        # No environment propagated; criterion-declared environment cannot match.
        out = self._assess(criterion=criterion)
        assert out["nutrition_assessment"]["criteria"]["compatible_count"] == 0

    def test_missing_source_reference_fails_closed(self):
        criterion = self._criterion(source_reference=None)
        out = self._assess(criterion=criterion)
        evaluation = out["nutrition_assessment"]["criteria"]["evaluation"][0]
        assert evaluation["compatible"] is False
        assert any("source_reference" in r for r in evaluation["reasons"])


# ---------------------------------------------------------------------------
# P0 — Non-finite values after normalization
# ---------------------------------------------------------------------------
class TestPostNormalizationNonFinite:
    """§2 (P0): a finite caller value must never reach eligibility as a
    non-finite normalized number. 1e308 g/kg → 1e311 mg/kg → Infinity."""

    def test_finite_value_overflow_after_conversion_rejected_not_valid_eligible(self):
        out = validate_nutrient("nitrogen", {"value": 1e308, "unit": "g/kg", "method": "nitrate_extraction",
                                               "reported_as": "nitrate_n",
                                               "verification_status": "verified", "timestamp": now_iso(),
                                               "sample_reference": "LAB-001"},
                                 npk_mode="lab_tested", now=NOW)
        assert out["eligibility"] != "valid_eligible"
        assert out["eligibility"] == "invalid"
        assert out["value"] is None
        assert out["original_value"] == 1e308          # original preserved
        assert out["original_unit"] == "g/kg"
        assert any("not finite" in e for e in out["errors"])
        # provenance must carry no non-finite number either
        assert out["provenance"].get("value") is None

    def test_finite_value_overflow_after_conversion_never_reaches_assessment(self):
        # Via assess_nutrition: the overflow entry must not become eligible
        # and nothing non-finite may appear in the assessment dict.
        rule1 = analyze_soil({"timestamp": now_iso(), "npk_mode": "lab_tested",
                              "measurements": {"ph": 6.2, "ec": 1200, "soil_moisture": 40,
                                               "soil_temperature": 23, "nitrogen": 1e308}})
        out = assess_nutrition(rule1, structured_nutrients={"nitrogen": {
            "value": 1e308, "unit": "g/kg", "method": "nitrate_extraction",
            "reported_as": "nitrate_n", "verification_status": "verified",
            "timestamp": now_iso(), "sample_reference": "LAB-001"}})
        ns = out["nutrition_assessment"]
        assert ns["eligible"] == []
        ineligible = ns["ineligible"][0]
        assert ineligible["eligibility"] == "invalid"
        assert ineligible["value"] is None
        # no non-finite numbers anywhere in the serialized bounded assessment
        import json
        text = json.dumps(ns, allow_nan=False)
        assert text is not None
        assert "Infinity" not in text and "NaN" not in text and "inf" not in text.lower()

    def test_normalize_bare_overflow_guarded(self):
        # Equivalent normalization operation in this module: no non-finite value
        # may be returned from bare normalization either.
        from rules.nutrition_assessment import _normalize_bare
        assert _normalize_bare(1e308, "g/kg") == {"value_mg_kg": None, "original_unit": "g/kg"}
        assert _normalize_bare(1e9, "g/kg") == {"value_mg_kg": 1e12, "original_unit": "g/kg"}
        assert _normalize_bare(100.0, "ppm") == {"value_mg_kg": 100.0, "original_unit": "ppm"}

    def test_normal_g_kg_value_not_rejected_by_overflow_guard(self):
        out = validate_nutrient("nitrogen", {"value": 5.0, "unit": "g/kg", "method": "nitrate_extraction",
                                               "reported_as": "nitrate_n",
                                               "verification_status": "verified", "timestamp": now_iso(),
                                               "sample_reference": "LAB-001"},
                                 npk_mode="lab_tested", now=NOW)
        assert out["eligibility"] == "valid_eligible"
        assert out["value"] == 5000.0


# ---------------------------------------------------------------------------
# P1 — Explicit ppm measurement basis
# ---------------------------------------------------------------------------
class TestPpmMeasurementBasis:
    """ppm is dimensionally mg/kg, but a plain "ppm" unit is NOT sufficient
    evidence of soil mass/mass concentration. Independent/lab ppm eligibility
    requires explicit declared measurement_basis: mass_mass."""

    def _entry(self, **kw):
        base = {"value": 120.0, "unit": "ppm", "method": "nitrate_extraction",
                "reported_as": "nitrate_n", "verification_status": "verified",
                "timestamp": now_iso(), "sample_reference": "LAB-001"}
        base.update(kw)
        return base

    def test_ppm_absent_measurement_basis_not_eligible(self):
        out = validate_nutrient("nitrogen", self._entry(), npk_mode="lab_tested", now=NOW)
        assert out["eligibility"] != "valid_eligible"
        assert out["eligibility"] == "declared_independent_with_incomplete_verification"
        assert any("measurement_basis" in e for e in out["errors"])
        assert out["original_unit"] == "ppm"          # original unit preserved
        assert out["provenance"].get("measurement_basis") is None

    def test_ppm_solution_basis_not_eligible(self):
        out = validate_nutrient("nitrogen", self._entry(measurement_basis="solution"),
                                npk_mode="lab_tested", now=NOW)
        assert out["eligibility"] != "valid_eligible"
        assert any("measurement_basis" in e for e in out["errors"])

    def test_ppm_mass_mass_basis_eligible_and_preserved(self):
        out = validate_nutrient("nitrogen", self._entry(measurement_basis="mass_mass"),
                                npk_mode="lab_tested", now=NOW)
        assert out["eligibility"] == "valid_eligible"
        assert out["unit"] == "mg/kg"
        assert out["original_unit"] == "ppm"
        assert out["provenance"].get("measurement_basis") == "mass_mass"

    def test_ppm_independent_sensor_basis_required_as_well(self):
        out = validate_nutrient("nitrogen", self._entry(),
                                npk_mode="independent_sensor", now=NOW)
        assert out["eligibility"] != "valid_eligible"
        out = validate_nutrient("nitrogen", self._entry(measurement_basis="mass_mass"),
                                npk_mode="independent_sensor", now=NOW)
        assert out["eligibility"] == "valid_eligible"

    def test_mg_kg_unchanged_without_declaration(self):
        out = validate_nutrient("nitrogen", {"value": 120.0, "unit": "mg/kg", "method": "nitrate_extraction",
                                              "reported_as": "nitrate_n", "verification_status": "verified",
                                              "timestamp": now_iso(), "sample_reference": "LAB-001"},
                                npk_mode="lab_tested", now=NOW)
        assert out["eligibility"] == "valid_eligible"
        assert out["provenance"].get("measurement_basis") == "mass_mass"

    def test_g_kg_unchanged_without_declaration(self):
        out = validate_nutrient("nitrogen", {"value": 5.0, "unit": "g/kg", "method": "nitrate_extraction",
                                              "reported_as": "nitrate_n", "verification_status": "verified",
                                              "timestamp": now_iso(), "sample_reference": "LAB-001"},
                                npk_mode="lab_tested", now=NOW)
        assert out["eligibility"] == "valid_eligible"

    def test_ppm_criterion_requires_explicit_basis(self):
        from rules.nutrition_assessment import evaluate_criterion
        criterion = {"criterion_id": "ppm-criterion-v1", "approval_status": "test_only",
                     "source_reference": "synthetic-criterion-source-v1",
                     "nutrient": "nitrogen", "semantics": "plant_available",
                     "unit": "ppm", "verification_required": True, "provenance_required": True,
                     "declared_band": {"operator": ">=", "threshold": 150.0, "unit": "ppm"}}
        record = {"nutrient": "nitrogen", "value": 200.0, "unit": "mg/kg", "method": "nitrate_extraction",
                  "semantics": "plant_available", "verification_status": "verified",
                  "supporting_evidence": {"sample_reference": "LAB-001"}}
        outcome = evaluate_criterion(criterion, record, {"environment": "open_field"})
        assert outcome["compatible"] is False
        assert any("measurement_basis" in r for r in outcome["reasons"])
        criterion["measurement_basis"] = "mass_mass"
        outcome = evaluate_criterion(criterion, record, {"environment": "open_field"})
        assert outcome["compatible"] is True

    def test_ppm_criterion_solution_basis_rejected(self):
        from rules.nutrition_assessment import evaluate_criterion
        criterion = {"criterion_id": "ppm-criterion-v2", "approval_status": "test_only",
                     "source_reference": "synthetic-criterion-source-v1",
                     "nutrient": "nitrogen", "semantics": "plant_available",
                     "unit": "ppm", "measurement_basis": "solution",
                     "verification_required": True, "provenance_required": True,
                     "declared_band": {"operator": ">=", "threshold": 150.0, "unit": "ppm"}}
        record = {"nutrient": "nitrogen", "value": 200.0, "unit": "mg/kg", "method": "nitrate_extraction",
                  "semantics": "plant_available", "verification_status": "verified",
                  "supporting_evidence": {"sample_reference": "LAB-001"}}
        outcome = evaluate_criterion(criterion, record, {"environment": "open_field"})
        assert outcome["compatible"] is False


# ---------------------------------------------------------------------------
# P1 — Criterion band evaluation status (applicability vs completed evaluation)
# ---------------------------------------------------------------------------
class TestCriterionBandStatus:
    """Absent/malformed/non-finite bands must NOT be reported as completed
    bounded interpretations."""

    def _assess(self, **kwargs):
        from tests.test_m3_c_reference_and_criteria import TestCriterionMechanism
        # Reuse the full harness through the same class helper.
        helper = TestCriterionMechanism()
        return helper._assess(**kwargs)

    def test_absent_band_not_counted_as_completed_interpretation(self):
        from rules.nutrition_assessment import assess_nutrition
        helper = TestCriterionMechanism()
        criterion = helper._criterion(declared_band=None)
        out = helper._assess(criterion=criterion)
        ns = out["nutrition_assessment"]
        evaluation = ns["criteria"]["evaluation"][0]
        assert evaluation["compatible"] is True          # applicable, but not evaluated
        assert evaluation["band_status"] == "no_band"
        assert evaluation["evaluation_status"] == "not_completed"
        assert ns["criteria"]["completed_count"] == 0
        assert ns["criteria"]["test_only_compatible_count"] == 0
        # Absence of band must never claim a bounded interpretation.
        assert ns["status"] == "assessment_available_bounded"
        assert ns["status"] != "bounded_interpretation_available"

    def test_malformed_band_not_counted_as_completed_interpretation(self):
        helper = TestCriterionMechanism()
        criterion = helper._criterion(
            declared_band={"operator": ">=", "threshold": "nope", "unit": "mg/kg"})
        out = helper._assess(criterion=criterion)
        ns = out["nutrition_assessment"]
        evaluation = ns["criteria"]["evaluation"][0]
        assert evaluation["compatible"] is False
        assert evaluation["band_status"] == "malformed_band"
        assert evaluation["evaluation_status"] == "not_completed"
        assert ns["criteria"]["completed_count"] == 0

    def test_non_finite_band_not_counted_as_completed_interpretation(self):
        helper = TestCriterionMechanism()
        criterion = helper._criterion(
            declared_band={"operator": ">=", "threshold": float("inf"), "unit": "mg/kg"})
        out = helper._assess(criterion=criterion)
        ns = out["nutrition_assessment"]
        evaluation = ns["criteria"]["evaluation"][0]
        assert evaluation["compatible"] is False
        assert evaluation["band_status"] == "malformed_band"
        assert ns["criteria"]["completed_count"] == 0

    def test_completed_band_is_counted(self):
        from tests.test_m3_c_reference_and_criteria import TestCriterionMechanism
        helper = TestCriterionMechanism()
        out = helper._assess()
        ns = out["nutrition_assessment"]
        evaluation = ns["criteria"]["evaluation"][0]
        assert evaluation["band_status"] == "evaluated"
        assert evaluation["evaluation_status"] == "completed"
        assert evaluation["within_band"] is True
        assert ns["criteria"]["completed_count"] == 1
        assert ns["criteria"]["test_only_compatible_count"] == 1
        assert ns["status"] == "bounded_interpretation_available"
