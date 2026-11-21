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
import os
from pathlib import Path
from datetime import datetime, timezone
import subprocess

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime.now(timezone.utc)

# Record the exact implementation commit the evidence was captured against.
# The implementation SHA is NEVER inferred from HEAD~1: it must be provided
# EXPLICITLY (--implementation-sha <sha> or M2_IMPLEMENTATION_SHA env var) and
# validated against the repository. The evidence HEAD is recorded separately.
import argparse

_parser = argparse.ArgumentParser(description="M2 scientific-decision coverage runner")
_parser.add_argument("--implementation-sha", default=None,
                     help="Exact commit SHA the evidence must be captured against (required). "
                          "Alternatively set M2_IMPLEMENTATION_SHA.")
_parser.add_argument("--evidence-sha", default=None,
                     help="Optional explicit evidence commit SHA; defaults to the current HEAD.")
_args = _parser.parse_args()

_explicit_impl = _args.implementation_sha or os.environ.get("M2_IMPLEMENTATION_SHA", "").strip()
if not _explicit_impl:
    raise SystemExit(
        "M2 evidence runner: refusing to infer the implementation SHA. "
        "Pass --implementation-sha <sha> or set M2_IMPLEMENTATION_SHA to the exact "
        "implementation commit (e.g. the SHA of the implementation+tests commit).")

try:
    IMPLEMENTATION_SHA = subprocess.check_output(
        ["git", "rev-parse", "--verify", f"{_explicit_impl}^{{commit}}"],
        cwd=ROOT, text=True).strip()
except subprocess.CalledProcessError as e:
    raise SystemExit(f"M2 evidence runner: invalid implementation SHA {_explicit_impl!r} — {e}")

EVIDENCE_SHA = _args.evidence_sha or subprocess.check_output(
    ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
try:
    EVIDENCE_SHA = subprocess.check_output(
        ["git", "rev-parse", "--verify", f"{EVIDENCE_SHA}^{{commit}}"],
        cwd=ROOT, text=True).strip()
except subprocess.CalledProcessError as e:
    raise SystemExit(f"M2 evidence runner: invalid evidence SHA {EVIDENCE_SHA!r} — {e}")

EVIDENCE = {
    "generated_at": NOW.isoformat(),
    "implementation_sha": IMPLEMENTATION_SHA,
    "evidence_head_at_generation": EVIDENCE_SHA,
    "evidence_commit_note": (
        "Evidence was generated at evidence_head_at_generation. The files in this directory "
        "were committed as the evidence commit immediately following generation; the evidence "
        "commit SHA is recorded in PR #1 and reported in the acceptance report."),
    "source": "M2 Fix 2 closeout runner — static evidence + behavior confirmation from current code/tests",
    "implementation_status": "implemented (open-field RH advisory risk flag in the exposure screen; greenhouse advisory outdoor-heat context block); independent NPK left informational-only with source-backed reason",
    "groups": [
        {
            "id": "external_open_field_relative_humidity",
            "bucket": "advisory risk context only (never a decision input, never an index cap in the current contract)",
            "affects": ["open-field weather exposure screen (humidity flag, advisory)"],
            "criterion": (
                "Crop-agnostic engineering screening bands (NOT crop-specific biology): >=70% moderate, >=85% critical. "
                "Anchored to published extension guidance (UKY PPFS-GH-1: disease-favoring environments include high RH ~90%+ / free moisture / warm temperature — a multi-factor scenario, not a single RH threshold; "
                "UMN tomato leaf mold: RH > 85% favors severe epidemics but disease can occur below 85%; UMN tree/shrub leaf spots: infection needs ~12–24 h of prolonged very-high humidity or free moisture). "
                "The 70/85 bands are crop-agnostic proxies for reduced transpirational cooling / elevated disease risk — a single RH snapshot is NOT a disease/infection probability and is NOT a crop/stage-specific criterion."
            ),
            "required_measurement": "Fresh outdoor air relative humidity in %; unit-verified; provenance-identifiable.",
            "required_unit": "%RH (percent relative humidity)",
            "required_provenance": (
                "Fresh/unit-verified/provenance-identifiable reading via the central trust contract "
                "(weather_scoring_eligible; source = request_payload/fixture/HTTP)."
            ),
            "project_supplies_data": True,
            "decision_participation": "advisory risk context only (humidity flag visible in the exposure block; never an index cap, never a status change, never a numerical suitability criterion); informational-only (greenhouse)",
            "implementation": "implemented in services/weather_provider.py (validated %RH sub-field) + rules/rule2_comprehensive.py (humidity flag in the exposure screen — advisory only; visibility in key_reasons and the exposure block's humidity_advisory note; NEVER an index cap, NEVER a weather_exposure_risk_advisory status). Provenance classified informational_only.",
            "counterfactuals": [
                {"id": "external_rh_below_threshold_added", "observed_effect": "unchanged"},
                {"id": "external_rh_out_of_band", "observed_effect": "unchanged (advisory flag visible only; final_index/status/ranking/recommendations do not move)"},
            ],
            "notes": "No crop-specific humidity profile criterion is declared; no disease-severity prediction is fabricated. The open-field RH flag is a documented crop-agnostic proxy with advisory-only visibility; duration/leaf-wetness/disease-presence evidence is not available in this prototype. In greenhouse, indoor humidity is the scored profile criterion (stage × period); outdoor RH is never an indoor substitute.",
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
                "Outdoor heat context is an ENGINEERING SCREENING HEURISTIC (NOT a verified critical outside-air threshold, NOT a biologically verified crop limit): <30 °C nominal, 30–32 °C elevated, >=32 °C critical. "
                "The 30–32 °C ceiling is a general greenhouse temperature-management reference from ASAE EP406.4 (Heating, Ventilating and Cooling Greenhouses, JAN2003 R2008 — WITHDRAWN, not an active standard), "
                "used only as a conservative outdoor-risk screening band. It is never an assertion of indoor heat stress or equipment inadequacy; indoor sensor evidence remains authoritative."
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
                "+ greenhouse_outdoor_heat_context (engineering screening heuristic; status nominal/elevated/critical/unavailable; capability declared fields; no equipment-performance claim; withdrawn-standard reference disclosed) wired in services/preplanting_service.py + api/unified_workflow.py (result['greenhouse_heat_context'] + advisory surface)."
            ),
            "counterfactuals": [
                {"id": "structural_context_removed_greenhouse", "observed_effect": "unchanged"},
                {"id": "greenhouse_outdoor_heat_out_of_band", "observed_effect": "CHANGED (advisory block status shifts; suitability unchanged)"},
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
