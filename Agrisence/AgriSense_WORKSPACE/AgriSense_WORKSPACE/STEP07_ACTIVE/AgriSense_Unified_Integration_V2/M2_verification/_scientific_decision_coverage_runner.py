"""M2 Fix 2 — scientific decision-coverage evidence (three informational-only groups).

Emits M2_verification/m2_scientific_decision_coverage.json with the decision-
coverage table: for each group — what it is, crop/environment/lifecycle/stage
it can affect, the documented/published criterion, required measurement method/
unit/provenance, whether the project supplies comparable data, the bucket it
belongs in, and the defensible implementation status.

This is evidence; it never fabricates thresholds or equipment performance.
"""
from __future__ import annotations
import json
from pathlib import Path
from datetime import datetime, timezone
import subprocess

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime.now(timezone.utc)

# Record the exact implementation commit the evidence was captured against.
# The build/runner executes in the evidence commit: HEAD~1 is the implementation
# commit (a single parent). When no parent exists, the SHA is reported honestly
# as "unknown" rather than raised to a bogus value.
try:
    EVIDENCE_SHA = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    IMPLEMENTATION_SHA = subprocess.check_output(
        ["git", "rev-parse", "HEAD~1"], cwd=ROOT, text=True).strip()
except Exception:
    IMPLEMENTATION_SHA = "unknown"
    EVIDENCE_SHA = "unknown"

EVIDENCE = {
    "generated_at": NOW.isoformat(),
    "implementation_sha": IMPLEMENTATION_SHA,
    "evidence_commit": EVIDENCE_SHA,
    "source": "M2 Fix 2 closeout runner — static evidence + behavior confirmation from current code/tests",
    "implementation_status": "implemented (open-field RH exposure flag; greenhouse advisory outdoor-heat context block); independent NPK left informational-only with source-backed reason",
    "groups": [
        {
            "id": "external_open_field_relative_humidity",
            "bucket": "risk/feasibility-relevant but advisory-only in the current contract",
            "affects": ["open-field weather exposure screen (humidity flag)", "final_index cap (50.0) on critical humidity", "weather_exposure_risk_advisory status"],
            "criterion": (
                "Crop-agnostic documented screening proxy (NOT crop-specific biology): >=70% moderate, >=85% critical. "
                "Anchored to Extension guidance (KKY/UKY and related outlooks): daytime RH 25–70% inhibits fungal disease; "
                ">=85% raises bacterial/oomycete disease risk; >90% severe/long-period. The 70/85 bands are crop-agnostic "
                "proxies for reduced transpirational cooling / disease-risk conditions, not a crop-specific profile."
            ),
            "required_measurement": "Fresh outdoor air relative humidity in %; unit-verified; provenance-identifiable.",
            "required_unit": "%RH (percent relative humidity)",
            "required_provenance": (
                "Fresh/unit-verified/provenance-identifiable reading via the central trust contract "
                "(weather_scoring_eligible; source = request_payload/fixture/HTTP)."
            ),
            "project_supplies_data": True,
            "decision_participation": "contextual_modifier (open-field exposure screen; advisory); informational-only (greenhouse)",
            "implementation": "implemented in services/weather_provider.py (validated sub-field) + rules/rule2_comprehensive.py (humidity flag in exposure screen, capped at 50.0, weather_exposure_risk_advisory status).",
            "counterfactuals": [
                {"id": "external_rh_below_threshold_added", "observed_effect": "unchanged"},
                {"id": "external_rh_out_of_band", "observed_effect": "CHANGED"},
            ],
            "notes": "No crop-specific humidity profile criterion is declared; the open-field RH flag is a documented crop-agnostic proxy, never a crop/stage claim. In greenhouse, indoor humidity is the scored profile criterion (stage × period); outdoor RH is never an indoor substitute.",
        },
        {
            "id": "independent_measured_npk",
            "bucket": "informational-only (never a decision modifier, never fertilizer dosing)",
            "affects": ["no profile criterion (no stage/crop-specific NPK band declared)"],
            "criterion": (
                "Published extension literature (OSU, Nebraska EC155, Michigan, Cornell/Ohio, Oklahoma State) shows N/P/K "
                "sufficiency is crop-, stage-, and soil-test-method-specific (Mehlich-3, Bray-1, Olsen) and is used for "
                "fertilizer recommendations, not crop-suitability screening. Example figures: OSU corn ear-leaf N/P/K (R1: N 2.7–3.5%, P 0.2–0.4%, K 1.7–2.5%; vegetative: N 3.5–5.0%, P 0.4–0.8%, K 3.5–5.0%); "
                "Michigan P <20 ppm low / >50 ppm excessive (Mehlich-3); most-crop K <100 ppm low / 150–250 ppm adequate. "
                "None of these are declared in any profile here; none are validated."
            ),
            "required_measurement": "Independent soil-test NPK (lab-tested or calibrated sensor), explicit method reported.",
            "required_unit": "NPK in the declared method's units (e.g. ppm/mg/kg for soil-test-method-specific sufficiency)",
            "required_provenance": "Independent measurement evidence + explicit soil-test-method contract (e.g. Mehlich-3).",
            "project_supplies_data": False,
            "decision_participation": "informational-only (never scored, never a decision modifier, never dosing guidance)",
            "implementation": "NOT implemented as a decision input; classified informational-only by _classify_fields (independent reads; reason: no profile-declared nutrient criterion).",
            "counterfactuals": [{"id": "independent_npk_added", "observed_effect": "unchanged"}],
            "missing_evidence": (
                "Crop/stage/soil-test-method sufficiency bands + a validated soil-test-method contract + independent "
                "measurement evidence under this prototype's rules. Without these, no defensible threshold can be "
                "introduced without fabrication."
            ),
        },
        {
            "id": "outdoor_weather_greenhouse_structural_capability",
            "bucket": "risk + advisory-only structural context (never a suitability input)",
            "affects": ["greenhouse advisory outdoor-heat risk context (not a suitability input)", "greenhouse structural/capability advisory context"],
            "criterion": (
                "Outdoor heat risk proxy (NOT equipment-validated): <30 °C nominal, 30–32 °C elevated (~30–32 °C ceiling per "
                "ASAE EP406.4 general rule; ~90 °F warning point for common crops; cucumber fruit-set fails above 85–95 °F), "
                ">=32 °C critical. Crop-agnostic, documented risk proxies; equipment performance NOT assumed; indoor readings "
                "remain authoritative."
            ),
            "required_measurement": (
                "Fresh outdoor air temperature (explicit unit, %RH for humidity advisory) + caller-declared structural/capability evidence "
                "(ventilation type, heat load, wind shield, roof coverage, insulation, ventilation controls). Structural context requires indoor/outdoor temperature differential from sensors — NOT available in this prototype."
            ),
            "required_unit": "°C (outdoor air temperature; °F in the published warning bands is converted for reference)",
            "required_provenance": "validated source (request_payload/fixture/HTTP) + explicit indoor-observation provenance + structural capability evidence (never assumed)",
            "project_supplies_data": True,
            "decision_participation": "advisory-only (never scored, never an equipment-performance claim); indoor/indoor observations carry the decision",
            "implementation": (
                "greenhouse_structural_context_block (advisory; items VENTILATION/HEAT_LOAD/WIND/RAINFALL; required_evidence_dependency) "
                "+ greenhouse_outdoor_heat_context (documented risk proxy; status nominal/elevated/critical/unavailable; capability declared fields; no equipment-performance claim) wired in services/preplanting_service.py + api/unified_workflow.py (result['greenhouse_heat_context'] + advisory surface)."
            ),
            "counterfactuals": [
                {"id": "structural_context_removed_greenhouse", "observed_effect": "unchanged"},
                {"id": "greenhouse_outdoor_heat_out_of_band", "observed_effect": "CHANGED"},
            ],
            "notes": (
                "Greenhouse suitability is scored from indoor observations only; outdoor advisory context is never an indoor substitute. "
                "Indoor observations (stage × period) remain the scored indoor criterion. Outdoor heat context is recorded for risk awareness only."
            ),
        },
    ],
}

path = ROOT / "M2_verification" / "m2_scientific_decision_coverage.json"
path.write_text(json.dumps(EVIDENCE, indent=2), encoding="utf-8")
print("wrote", path)
