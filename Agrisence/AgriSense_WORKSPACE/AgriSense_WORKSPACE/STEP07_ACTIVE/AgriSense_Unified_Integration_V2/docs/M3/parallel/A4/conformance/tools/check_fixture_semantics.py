#!/usr/bin/env python3
"""A4-R1 static fixture-semantic verification (R04).

Separates the six evidence categories the handoff requires and verifies what
CAN be verified statically, against the actual R12 source — never pretending
to execute server-side validation:

  (1) JSON syntax and schema validity      -> enforced subset only, audited
  (2) static source-derived constraints    -> journey literals, vocabularies,
      crop set, error-mapping envelope, bool-coercion anchors
  (3) source-derived server validation     -> per-route handler raise codes
      re-extracted from source (not fixture self-agreement)
  (4) existing historical backend tests    -> recorded by A4-01 test references
      (not re-run here; no runtime)
  (5) illustrative fixture response values -> provenance-checked mocks; never
      labeled as captured backend output
  (6) actual runtime behavior              -> NOT exercised by A4 (explicit)

Checks (causal signatures):
  F1 JOURNEY_LITERALS_MISMATCH      journey-map J1-J6 vs config/workflow_graph.json plan keys
  F2 SCENARIO_VOCAB_MISMATCH        environment/scenario vocabularies vs graph keys
  F3 CROP_SET_VIOLATION             fixture crop literals vs models/ directory set
  F4 BOOL_COERCION_ANCHOR_MISSING   R12 bool(...) coercion anchors must exist in source
     BOOL_STRICTNESS_CLAIM          no artifact may claim R12 rejects invalid booleans
  F5 UNSUPPORTED_ERROR_MAPPING      negative-fixture expected statuses must map to a
                                    source anchor (handler codes, router defaults,
                                    app-wide 422, trusted-adapter 403/401, 500, 503)
  F6 MOCK_PROVENANCE_VIOLATION / FORBIDDEN_MOCK_CLAIM / UNIVERSAL_SCHEMA_CLAIM
  F7 SCHEMA_KEYWORD_AUDIT           probe-based empirical support determination of
                                    MiniSchemaValidator; unsupported ENFORCED keywords
                                    fail; annotation keywords (format, ...) are
                                    explicitly reported, never silently ignored
  F8 PLANNED_MISLABELED_AS_IMPLEMENTED  PLANNED/BLOCKED matrix rows must not claim
                                    implemented routes or execution
  F9 (F04) MOCK_ENVELOPE_KEYS_VIOLATION / MOCK_ENVELOPE_LITERAL_MISMATCH /
     MOCK_EXPECT_STATUS_MISMATCH — every RESPONSE_MOCK verified against its
     HANDLER-DERIVED envelope spec (ENVELOPE_SPEC, derived by reading the
     READ-ONLY canonical backend handlers at baseline d57dfd05). Classifications
     are honest and separated: FULL mocks must match the handler key set
     exactly; PARTIAL (illustrative-subset) workflow mocks must only show keys
     the handler can produce (x-* annotations allowed) and must carry every
     handler-derived literal verbatim for shown keys. A mock without a spec
     entry is itself a violation (spec/fixture drift).

Semantic negative controls (in-memory mutation; real files never modified):
  Y01 schema-validity non-vacuity: {} must violate every required-bearing schema
  Y02 source-constraint violation: mutated journey literal must be flagged
  Y03 planned-as-implemented: mutated BLOCKED row must be flagged
  Y04 unsupported error mapping: mutated expected status (418) must be flagged
  Y05 forbidden mock claim: injected "captured live" phrase must be flagged
  Y06 unsupported enforced keyword: injected maxLength must be flagged
  Y07 mock expect-status regression (readings-batch restart 202->200, the
      exact pre-correction F04 defect) must be flagged
  Y08 handler status literal mutation (with-disease monitor) must be flagged
  Y09 FULL envelope key omission (mock-health 'version' dropped) must be flagged
  Y10 disease_monitoring null regression (no-image monitor, the exact
      pre-correction F04 defect) must be flagged
  Y11 invented key on a PARTIAL mock must be flagged

Run: python3 check_fixture_semantics.py <a4_dir> <backend_root>
Exit: 0 = all checks pass and all controls behave; 1 = any failure.
"""
from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from check_route_registration import run_extraction  # noqa: E402
from check_flutter_fixtures import MiniSchemaValidator  # noqa: E402

SIG_JOURNEY = "JOURNEY_LITERALS_MISMATCH"
SIG_VOCAB = "SCENARIO_VOCAB_MISMATCH"
SIG_CROP = "CROP_SET_VIOLATION"
SIG_BOOL_ANCHOR = "BOOL_COERCION_ANCHOR_MISSING"
SIG_BOOL_STRICT = "BOOL_STRICTNESS_CLAIM"
SIG_ERROR_MAP = "UNSUPPORTED_ERROR_MAPPING"
SIG_MOCK_PROV = "MOCK_PROVENANCE_VIOLATION"
SIG_MOCK_CLAIM = "FORBIDDEN_MOCK_CLAIM"
SIG_UNIVERSAL = "UNIVERSAL_SCHEMA_CLAIM"
SIG_UNSUPPORTED_KW = "SCHEMA_UNSUPPORTED_ENFORCED_KEYWORD"
SIG_PLANNED_MISLABELED = "PLANNED_MISLABELED_AS_IMPLEMENTED"

EXPECTED_JOURNEYS = {
    "J1": ("open_field", "plant_selected_crop"), "J2": ("open_field", "recommend_crop"),
    "J3": ("open_field", "monitor_existing_crop"), "J4": ("greenhouse", "plant_selected_crop"),
    "J5": ("greenhouse", "recommend_crop"), "J6": ("greenhouse", "monitor_existing_crop"),
}
FORBIDDEN_MOCK_CLAIMS = ("captured live", "actual backend response", "real backend output",
                         "live server capture", "captured from backend")
FORBIDDEN_STRICTNESS = ("rejects invalid boolean", "boolean coercion is rejected",
                        "non-boolean rejected by R12", "strict boolean validation at R12")
UNIVERSAL_SCHEMA_PHRASES = ("all response bodies share", "universal response schema",
                            "single response schema for all")


def probe_supported_keywords(validator: MiniSchemaValidator) -> tuple[set, set]:
    """Empirically determine which JSON Schema keywords the validator enforces.
    Returns (enforced_supported, annotation_keywords)."""
    probes = {  # keyword -> (schema, violating instance)
        "type": ({"type": "string"}, 5),
        "required": ({"type": "object", "required": ["a"]}, {}),
        "properties": ({"type": "object", "properties": {"a": {"type": "string"}}}, {"a": 5}),
        "additionalProperties": ({"type": "object", "properties": {}, "additionalProperties": False}, {"x": 1}),
        "enum": ({"enum": ["a"]}, "b"),
        "const": ({"const": "a"}, "b"),
        "pattern": ({"type": "string", "pattern": "^a"}, "b"),
        "minLength": ({"type": "string", "minLength": 5}, "ab"),
        "minimum": ({"type": "number", "minimum": 10}, 5),
        "maximum": ({"type": "number", "maximum": 1}, 5),
        "exclusiveMinimum": ({"type": "number", "exclusiveMinimum": 10}, 5),
        "exclusiveMaximum": ({"type": "number", "exclusiveMaximum": 1}, 5),
        "minItems": ({"type": "array", "minItems": 3}, [1]),
        "maxItems": ({"type": "array", "maxItems": 0}, [1]),
        "items": ({"type": "array", "items": {"type": "string"}}, [5]),
        "anyOf": ({"anyOf": [{"type": "string"}, {"type": "number"}]}, True),
        "oneOf": ({"oneOf": [{"type": "string"}, {"type": "boolean"}]}, 5),
        "format": ({"type": "string", "format": "date-time"}, "not-a-date"),
    }
    enforced, annotations = set(), set()
    for kw, (schema, bad) in probes.items():
        errs = validator.validate(bad, schema)
        (enforced if errs else annotations).add(kw)
    # $ref needs a real schema file: probe it in a scratch schemas dir
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        tdir = Path(td)
        (tdir / "probe-ref.json").write_text(json.dumps({"type": "string"}))
        v2 = MiniSchemaValidator(tdir)
        errs = v2.validate(5, {"$ref": "probe-ref.json"})
        if errs:
            enforced.add("$ref")
        else:
            annotations.add("$ref")
    return enforced, annotations


SCHEMA_KEYWORD_UNIVERSE = {
    "type", "properties", "required", "items", "enum", "const", "pattern", "format",
    "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "minItems", "maxItems",
    "minLength", "maxLength", "multipleOf", "uniqueItems", "additionalProperties",
    "anyOf", "oneOf", "allOf", "not", "if", "then", "else", "contains", "dependencies",
    "patternProperties", "propertyNames", "$ref", "$schema", "$id", "$defs", "$comment",
    "definitions", "title", "description", "default", "examples", "example",
    "readOnly", "writeOnly", "deprecated",
}


def schema_keyword_census(schemas_dir: Path) -> dict[str, int]:
    """Schema-AWARE census: counts keys in JSON Schema keyword position only.
    Keys inside 'properties' are property NAMES, not keywords, and are not
    counted (they are walked into as subschemas)."""
    counts: dict[str, int] = {}

    def walk_schema(s):
        if not isinstance(s, dict):
            return
        for k, v in s.items():
            if k.startswith("x-") or k in SCHEMA_KEYWORD_UNIVERSE:
                counts[k] = counts.get(k, 0) + 1
            if k == "properties" and isinstance(v, dict):
                for pv in v.values():
                    walk_schema(pv)
            elif k in ("items", "additionalProperties") and isinstance(v, dict):
                walk_schema(v)
            elif k in ("anyOf", "oneOf", "allOf") and isinstance(v, list):
                for sub in v:
                    walk_schema(sub)

    for p in sorted(schemas_dir.glob("*.json")):
        walk_schema(json.loads(p.read_text()))
    return counts


def journey_literals_check(journey_map: dict, graph: dict) -> list[str]:
    fails = []
    plans = graph.get("plans", {})
    jm = journey_map.get("journeys", journey_map)
    for j, (env, scen) in EXPECTED_JOURNEYS.items():
        got = jm.get(j)
        if not got or (got.get("environment"), got.get("scenario")) != (env, scen):
            fails.append(f"{SIG_JOURNEY}: {j}={got} expected ({env},{scen})")
        if f"{env}:{scen}" not in plans:
            fails.append(f"{SIG_JOURNEY}: graph plan key {env}:{scen} missing from workflow_graph.json")
    return fails


def vocab_check(graph: dict) -> list[str]:
    fails = []
    keys = set(graph.get("plans", {}).keys())
    envs = {k.split(":", 1)[0] for k in keys}
    scens = {k.split(":", 1)[1] for k in keys}
    if envs != {"open_field", "greenhouse"}:
        fails.append(f"{SIG_VOCAB}: environment vocabulary {sorted(envs)} != [greenhouse, open_field]")
    if scens != {"plant_selected_crop", "recommend_crop", "monitor_existing_crop"}:
        fails.append(f"{SIG_VOCAB}: scenario vocabulary {sorted(scens)} unexpected")
    return fails


def crop_set(backend: Path) -> set[str]:
    return {p.name for p in (backend / "models").iterdir()
            if p.is_dir() and not p.name.startswith(".")}


def crop_check(fixtures: list[dict], crops: set[str]) -> list[str]:
    """POSITIVE fixtures must use crops inside the source-supported set;
    NEGATIVE fixtures exercising unsupported-crop rejection legitimately use
    values OUTSIDE the set (and at least one such negative must exist)."""
    fails = []
    unsupported_negatives = 0
    for f in fixtures:
        body = json.dumps(f.get("request", {}))
        kind = f.get("fixture_kind")
        ep = f.get("endpoint", {}).get("path", "")
        registry_route = "/models/" in ep or "/profiles/" in ep
        for m in re.finditer(r'"(?:crop_id|crop|crop_type)"\s*:\s*"([^"]+)"', body):
            val = m.group(1)
            if not val or registry_route:
                continue
            if kind == "REQUEST_POSITIVE" and val not in crops:
                fails.append(f"{SIG_CROP}: {f.get('fixture_id')}: POSITIVE fixture crop {val!r} not in source set {sorted(crops)}")
            if kind == "REQUEST_NEGATIVE" and val not in crops:
                unsupported_negatives += 1
    if unsupported_negatives == 0:
        fails.append(f"{SIG_CROP}: no REQUEST_NEGATIVE fixture exercises an unsupported crop "
                     f"(source set {sorted(crops)}) — rejection coverage missing")
    return fails


def bool_anchor_check(backend: Path) -> list[str]:
    fails = []
    uw = (backend / "api" / "unified_workflow.py").read_text()
    ps = (backend / "services" / "pump_simulation.py").read_text()
    app = (backend / "api" / "app.py").read_text()
    if uw.count("require_flow_feedback=bool(require_flow_feedback)") < 2:
        fails.append(f"{SIG_BOOL_ANCHOR}: api/unified_workflow.py bool(require_flow_feedback) anchors missing")
    if "require_flow_feedback = bool(irrigation.get(" not in ps:
        fails.append(f"{SIG_BOOL_ANCHOR}: services/pump_simulation.py bool() coercion anchor missing")
    if "bool(item.require_flow_feedback)" not in app:
        fails.append(f"{SIG_BOOL_ANCHOR}: api/app.py bool(item.require_flow_feedback) anchor missing")
    return fails


def strictness_claim_check(texts: dict[str, str]) -> list[str]:
    fails = _forbidden_scan_texts(texts, FORBIDDEN_STRICTNESS, SIG_BOOL_STRICT,
                                  " — R12 source COERCES (bool(...)); R13+ strictness is outside the pinned R12 inventory")
    return fails


def _forbidden_scan_texts(texts: dict[str, str], phrases: tuple, sig: str, suffix: str) -> list[str]:
    fails = []
    for name, text in texts.items():
        for f in _forbidden_scan(text, phrases, sig, name):
            fails.append(f + suffix)
    return fails


def error_mapping_check(fixtures: list[dict], extraction: dict, backend: Path) -> list[str]:
    fails = []
    route_codes: dict[tuple, set] = {}
    for f in extraction["files"]:
        for r in f["routes"]:
            lookup = r.get("full_path_static") or r.get("path_literal")
            route_codes.setdefault((r["method"], lookup), set()).update(r.get("raises_http_status_codes") or [])
    app_src = (backend / "api" / "app.py").read_text()
    adapter_403 = "HTTPException(status_code=403" in app_src
    for f in fixtures:
        if f.get("fixture_kind") != "REQUEST_NEGATIVE":
            continue
        expect = f.get("expect", {})
        status = expect.get("http_status")
        if status is None:
            continue
        ep = f.get("endpoint", {})
        codes = set(route_codes.get((ep.get("method"), ep.get("path")), set()))
        allowed = codes | {404, 405, 422, 500}
        if adapter_403:
            allowed |= {401, 403}
        if status not in allowed:
            fails.append(f"{SIG_ERROR_MAP}: {f.get('fixture_id')}: expected {status} has no source anchor "
                         f"(handler codes {sorted(codes)}, router defaults, app-wide 422, trusted-adapter, 500)")
    return fails


def _negated_line(text: str, idx: int) -> bool:
    """True when the phrase occurrence sits in a negating/qualifying line
    (e.g. 'NOT a captured live response')."""
    line_start = text.rfind("\n", 0, idx) + 1
    line_end = text.find("\n", idx)
    line = (text[line_start:line_end if line_end != -1 else len(text)]).lower()
    return any(w in line for w in ("not", "never", "no ", "illustrative", "mock", "synthetic",
                                   "offline", "fixture", "isn't", "cannot", "must not"))


def _forbidden_scan(text: str, phrases: tuple, sig: str, name: str) -> list[str]:
    fails = []
    low = text.lower()
    for phrase in phrases:
        start = 0
        while True:
            idx = low.find(phrase, start)
            if idx == -1:
                break
            if not _negated_line(text, idx):
                fails.append(f"{sig}: {name}: claims '{phrase}' outside a negating/qualifying context")
            start = idx + len(phrase)
    return fails


def mock_check(fixtures: list[dict]) -> list[str]:
    fails = []
    for f in fixtures:
        if f.get("fixture_kind") != "RESPONSE_MOCK":
            continue
        fid = f.get("fixture_id")
        if f.get("fixture_only") is not True:
            fails.append(f"{SIG_MOCK_PROV}: {fid}: RESPONSE_MOCK must carry fixture_only=true")
        prov = f.get("provenance") or f.get("note") or ""
        if not prov:
            fails.append(f"{SIG_MOCK_PROV}: {fid}: mock lacks provenance/note (illustrative values must be labeled)")
        # scan the human-facing text fields only (structural JSON keys like
        # "RESPONSE_MOCK"/"fixture_only" would poison negation detection)
        text_fields = " ".join(str(f.get(k, "")) for k in ("provenance", "note", "summary"))
        fails += _forbidden_scan(text_fields, FORBIDDEN_MOCK_CLAIMS, SIG_MOCK_CLAIM, str(fid))
    return fails


def universal_schema_check(docs: dict[str, str]) -> list[str]:
    fails = []
    for name, text in docs.items():
        fails += _forbidden_scan(text, UNIVERSAL_SCHEMA_PHRASES, SIG_UNIVERSAL, name)
    return fails


# ---------------------------------------------------------------------------
# F04 — handler-derived RESPONSE_MOCK envelope verification (R04 extension).
#
# Every envelope fact below was derived by reading the READ-ONLY canonical
# backend handlers (api/app.py, api/unified_workflow.py,
# services/workflow_graph.py, config/workflow_graph.json) at baseline
# d57dfd05. Classifications are HONEST and separated:
#   FULL     — the mock's response top-level key set equals the handler's
#              key set exactly; every listed equality literal is handler
#              verbatim.
#   PARTIAL  — the mock illustrates a scenario-relevant SUBSET of the
#              handler envelope (the workflow mocks intentionally omit the
#              _result() base keys; their provenance says so). For PARTIAL
#              mocks: every shown key must be a key the handler can produce
#              (x-* keys are annotations), and every handler-derived literal
#              for a SHOWN key must match verbatim.
# The check never claims a PARTIAL mock is the complete handler response,
# and never requires a PARTIAL mock to carry base keys it does not show.
# ---------------------------------------------------------------------------

SIG_ENVELOPE_KEYS = "MOCK_ENVELOPE_KEYS_VIOLATION"
SIG_ENVELOPE_LITERAL = "MOCK_ENVELOPE_LITERAL_MISMATCH"
SIG_EXPECT_STATUS = "MOCK_EXPECT_STATUS_MISMATCH"

# _result() base envelope (api/unified_workflow.py:962) — present in EVERY
# workflow response; workflow mocks are PARTIAL and may omit these.
_WF_BASE_KEYS = {"workflow_version", "scenario_id", "environment", "scenario",
                 "input_compatibility", "declared_execution_plan", "crop",
                 "data_sources", "safety", "executed_components",
                 "skipped_components"}
# keys the handler can add for the monitor_existing_crop scenario
_WF_MONITOR_KEYS = _WF_BASE_KEYS | {
    "status", "disease_monitoring", "supplementary_observations",
    "soil_monitoring", "soil_texture", "nutrition_assessment",
    "rule4_independent", "ventilation", "environment_monitoring",
    "disease_environment_advisory", "scope"}
# keys the handler can add for the pre-planting (recommend/plant) scenario
_WF_PREPLANT_KEYS = _WF_BASE_KEYS | {
    "status", "ventilation", "pre_planting", "planting_clearance",
    "combined_advisory_ranking", "recommendation_contract",
    "recommendation_policy", "scope", "environment_monitoring"}

# readings/batch cadence-restart 202 acknowledgment: _restart_acknowledgment
# body (api/app.py) merged with the batch handler's update() fields.
_READINGS_RESTART_KEYS = {"status", "reason", "message", "current_reading_stored",
                          "previous_buffer_discarded", "readings_collected",
                          "readings_required", "scope", "index",
                          "accepted_before_restart",
                          "remaining_items_not_processed"}

ENVELOPE_SPEC = {
    "mock-health": {
        "endpoint": ("GET", "/api/v1/health"), "expect_status": 200,
        "classification": "FULL",
        "keys": {"status", "service", "version", "models_loaded",
                 "loaded_crop_models", "buffered_readings",
                 "readings_required", "actuation_enabled", "esp32_connected"},
        "eq": {"status": "ok", "actuation_enabled": False,
               "esp32_connected": False},
        "special": None,
    },
    "mock-irrigation-state-get": {
        "endpoint": ("GET", "/api/v1/irrigation/state"), "expect_status": 200,
        "classification": "FULL",
        "keys": {"state", "persisted", "scope"},
        "eq": {},
        "special": "scope_farm_plot",
    },
    "mock-components": {
        "endpoint": ("GET", "/api/v1/components"), "expect_status": 200,
        "classification": "FULL",
        "keys": {"authoritative_core_rules", "disease_rule5_and_guidance",
                 "disease_models", "team_climate_models_registry",
                 "legacy_rules_1_4", "specialist_approved",
                 "live_hardware_actuation_enabled"},
        "eq": {"specialist_approved": False,
               "live_hardware_actuation_enabled": False,
               "legacy_rules_1_4":
                   "archived_compatibility_only_not_used_by_unified_workflow"},
        "special": None,
    },
    "mock-integration-status": {
        "endpoint": ("GET", "/api/v1/integration/status"), "expect_status": 200,
        "classification": "FULL",
        "keys": {"workflow_version", "canonical_core", "disease_source",
                 "rules_1_to_4_authority", "component_registry",
                 "disease_models", "climate_models_loaded",
                 "hardware_actuation_enabled",
                 "scientific_diagnosis_certified"},
        "eq": {"workflow_version": "unified_v1", "canonical_core": "team_v1.2.4",
               "disease_source": "v1.5", "rules_1_to_4_authority": "team_core",
               "hardware_actuation_enabled": False,
               "scientific_diagnosis_certified": False},
        "special": None,
    },
    "mock-pump-create-created-envelope": {
        "endpoint": ("POST", "/api/v1/pump-simulation/operations"),
        "expect_status": 200,
        "classification": "FULL",
        "keys": {"status", "operation", "simulated", "physical_pump_command",
                 "actuation_enabled"},
        "eq": {"status": "created", "simulated": True,
               "physical_pump_command": False, "actuation_enabled": False},
        "special": None,
    },
    "mock-readings-batch-202-restart": {
        "endpoint": ("POST", "/api/v1/readings/batch"),
        # handler: JSONResponse(status_code=202) on the cadence-restart path
        "expect_status": 202,
        "classification": "PARTIAL",
        "keys": _READINGS_RESTART_KEYS,
        "eq": {"status": "buffer_restarted"},
        "special": None,
    },
    "mock-workflow-plan": {
        "endpoint": ("GET", "/api/v1/workflow/plan"), "expect_status": 200,
        "classification": "FULL",
        "keys": {"plans", "schema_version"},
        "eq": {},
        "special": "plan_graph_verbatim",
    },
    "mock-workflow-monitor-no-image": {
        "endpoint": ("POST", "/api/v1/workflow/monitor"), "expect_status": 200,
        "classification": "PARTIAL",
        "keys": _WF_MONITOR_KEYS,
        "eq": {"status": "monitoring_partial_without_image"},
        "superset": {"skipped_components": ["disease_model_no_image",
                                            "rule5_no_prediction"]},
        "special": "disease_awaiting_leaf_image",
    },
    "mock-workflow-monitor-with-disease": {
        "endpoint": ("POST", "/api/v1/workflow/monitor"), "expect_status": 200,
        "classification": "PARTIAL",
        "keys": _WF_MONITOR_KEYS | {"disease_environment_advisory"},
        "eq": {"status": "monitoring_with_disease_result"},
        "superset": {"executed_components": ["disease_model", "rule5_disease"]},
        "special": "disease_monitoring_object",
    },
    "mock-workflow-monitor-disease-unavailable": {
        "endpoint": ("POST", "/api/v1/workflow/monitor"), "expect_status": 200,
        "classification": "PARTIAL",
        "keys": _WF_MONITOR_KEYS,
        "eq": {"status": "monitoring_partial_disease_unavailable"},
        "superset": {"skipped_components": ["disease_model_unavailable",
                                            "rule5_no_prediction"]},
        "special": "disease_unavailable_shape",
    },
    "mock-workflow-evaluate-j2-rank": {
        "endpoint": ("POST", "/api/v1/workflow/evaluate"), "expect_status": 200,
        "classification": "PARTIAL",
        "keys": _WF_PREPLANT_KEYS,
        "eq": {},
        "special": None,
    },
}


def _special_disease_awaiting(fid: str, resp: dict) -> list[str]:
    """Handler literal (api/unified_workflow.py monitor tail): the no-image
    monitor response carries disease_monitoring = awaiting_leaf_image object
    — NEVER null (image receipt is reported; only prediction is absent)."""
    fails = []
    dm = resp.get("disease_monitoring", "<missing>")
    if dm is None:
        fails.append(f"{SIG_ENVELOPE_LITERAL}: {fid}: disease_monitoring=null contradicts the "
                     "handler — the no-image monitor response carries the awaiting_leaf_image object "
                     "(image receipt IS reported; only the prediction is absent)")
        return fails
    if not isinstance(dm, dict):
        fails.append(f"{SIG_ENVELOPE_LITERAL}: {fid}: disease_monitoring must be an object")
        return fails
    for k, want in (("status", "awaiting_leaf_image"),
                    ("image_endpoint", "/api/v1/disease/predict"),
                    ("combined_monitor_endpoint", "/api/v1/workflow/monitor")):
        if dm.get(k) != want:
            fails.append(f"{SIG_ENVELOPE_LITERAL}: {fid}: disease_monitoring.{k}={dm.get(k)!r} "
                         f"!= handler literal {want!r}")
    return fails


def _special_disease_unavailable(fid: str, resp: dict) -> list[str]:
    """Handler literal (disease_unavailable() degradation shape, verbatim)."""
    fails = []
    dm = resp.get("disease_monitoring")
    if not isinstance(dm, dict):
        return [f"{SIG_ENVELOPE_LITERAL}: {fid}: disease_monitoring must be the degradation object"]
    for k, want in (("status", "disease_inference_unavailable"),
                    ("image_received", True),
                    ("image_validation", "not_established"),
                    ("prediction", None),
                    ("rule5_guidance", None)):
        if dm.get(k) != want:
            fails.append(f"{SIG_ENVELOPE_LITERAL}: {fid}: disease_monitoring.{k}={dm.get(k)!r} "
                         f"!= handler literal {want!r}")
    reason = dm.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        fails.append(f"{SIG_ENVELOPE_LITERAL}: {fid}: disease_monitoring.reason must be a "
                     "non-empty string (handler passes the concrete reason)")
    return fails


def _special_disease_monitoring_object(fid: str, resp: dict) -> list[str]:
    """With-disease success: disease_monitoring is the disease_predict result
    object (content illustrative, presence + object-ness handler-derived)."""
    dm = resp.get("disease_monitoring", "<missing>")
    if dm == "<missing>":
        return [f"{SIG_ENVELOPE_LITERAL}: {fid}: disease_monitoring missing — the with-disease "
                "success path always carries the disease_predict result"]
    if not isinstance(dm, dict):
        return [f"{SIG_ENVELOPE_LITERAL}: {fid}: disease_monitoring must be an object"]
    return []


def _special_scope_farm_plot(fid: str, resp: dict) -> list[str]:
    scope = resp.get("scope")
    if not isinstance(scope, dict) or set(scope.keys()) != {"farm", "plot"}:
        return [f"{SIG_ENVELOPE_KEYS}: {fid}: scope must be an object with exactly "
                f"(farm, plot) — handler literal — got {scope!r}"]
    return []


def _special_plan_graph_verbatim(fid: str, resp: dict, backend: Path) -> list[str]:
    """GET /workflow/plan returns load_graph() verbatim (services/workflow_graph.py):
    the mock's schema_version must equal the graph document's."""
    graph = json.loads((backend / "config" / "workflow_graph.json").read_text())
    if resp.get("schema_version") != graph.get("schema_version"):
        return [f"{SIG_ENVELOPE_LITERAL}: {fid}: schema_version={resp.get('schema_version')!r} != "
                f"workflow graph document {graph.get('schema_version')!r} (handler returns load_graph() verbatim)"]
    return []


SPECIALS_WITH_BACKEND = {"plan_graph_verbatim"}


def envelope_check(fixtures: list[dict], backend: Path) -> list[str]:
    """F04: verify every RESPONSE_MOCK against its handler-derived envelope
    spec. Mocks without a spec entry are reported (the spec table must stay
    complete — a new mock without handler derivation is a gap, not a pass)."""
    fails = []
    seen = set()
    for f in fixtures:
        if f.get("fixture_kind") != "RESPONSE_MOCK":
            continue
        fid = f.get("fixture_id")
        seen.add(fid)
        spec = ENVELOPE_SPEC.get(fid)
        if spec is None:
            fails.append(f"{SIG_ENVELOPE_KEYS}: {fid}: RESPONSE_MOCK has no handler-derived "
                         "envelope spec — derive it from the READ-ONLY handler before adding the mock")
            continue
        ep = f.get("endpoint", {})
        want_ep = (ep.get("method"), ep.get("path"))
        if want_ep != spec["endpoint"]:
            fails.append(f"{SIG_ENVELOPE_KEYS}: {fid}: endpoint {want_ep} != handler-derived "
                         f"{spec['endpoint']}")
            continue
        got_status = (f.get("expect") or {}).get("http_status")
        if got_status != spec["expect_status"]:
            fails.append(f"{SIG_EXPECT_STATUS}: {fid}: expect.http_status={got_status} != "
                         f"handler-derived {spec['expect_status']}")
        resp = f.get("response")
        if not isinstance(resp, dict):
            fails.append(f"{SIG_ENVELOPE_KEYS}: {fid}: response must be an object")
            continue
        shown = set(resp.keys())
        allowed = set(spec["keys"])
        if spec["classification"] == "FULL":
            if shown != allowed:
                missing = sorted(allowed - shown)
                extra = sorted(k for k in shown - allowed if not k.startswith("x-"))
                detail = []
                if missing:
                    detail.append(f"missing handler-required keys {missing}")
                if extra:
                    detail.append(f"keys the handler never produces {extra}")
                fails.append(f"{SIG_ENVELOPE_KEYS}: {fid}: FULL envelope violation — " + "; ".join(detail))
        else:
            unknown = sorted(k for k in shown - allowed if not k.startswith("x-"))
            if unknown:
                fails.append(f"{SIG_ENVELOPE_KEYS}: {fid}: PARTIAL mock shows key(s) the handler "
                             f"never produces for this endpoint: {unknown}")
        for k, want in (spec.get("eq") or {}).items():
            if k in resp and resp[k] != want:
                fails.append(f"{SIG_ENVELOPE_LITERAL}: {fid}: {k}={resp[k]!r} != handler literal {want!r}")
        for k, want_items in (spec.get("superset") or {}).items():
            if k in resp:
                val = resp[k]
                if not isinstance(val, list) or not set(want_items) <= set(val):
                    fails.append(f"{SIG_ENVELOPE_LITERAL}: {fid}: {k}={val!r} must be a list containing "
                                 f"handler literals {want_items}")
        special = spec.get("special")
        if special:
            if special in SPECIALS_WITH_BACKEND:
                fails += _special_plan_graph_verbatim(fid, resp, backend)
            elif special == "disease_awaiting_leaf_image":
                fails += _special_disease_awaiting(fid, resp)
            elif special == "disease_unavailable_shape":
                fails += _special_disease_unavailable(fid, resp)
            elif special == "disease_monitoring_object":
                fails += _special_disease_monitoring_object(fid, resp)
            elif special == "scope_farm_plot":
                fails += _special_scope_farm_plot(fid, resp)
            else:
                fails.append(f"{SIG_ENVELOPE_LITERAL}: {fid}: unknown special check {special!r}")
    for fid in sorted(set(ENVELOPE_SPEC) - seen):
        fails.append(f"{SIG_ENVELOPE_KEYS}: {fid}: in ENVELOPE_SPEC but no such RESPONSE_MOCK "
                     "fixture was loaded (spec/fixture drift)")
    return fails


def keyword_audit(schemas_dir: Path) -> tuple[list[str], dict]:
    """Returns (failures, report). Unsupported ENFORCED keywords fail;
    annotation keywords are explicitly reported (never silently ignored)."""
    validator = MiniSchemaValidator(schemas_dir)
    enforced, annotations = probe_supported_keywords(validator)
    census = schema_keyword_census(schemas_dir)
    fails = []
    annotation_only = {"$schema", "title", "description", "definitions", "examples", "default",
                       "readOnly", "writeOnly", "deprecated", "$comment", "$id", "$defs"}
    used_enforced = {k: v for k, v in census.items() if k in enforced or k in {"$ref"}}
    used_unsupported = {k: v for k, v in census.items()
                        if k not in enforced and k not in annotations and k not in annotation_only
                        and not k.startswith("x-")}
    for k, v in used_unsupported.items():
        fails.append(f"{SIG_UNSUPPORTED_KW}: '{k}' used {v}x but not enforced by the lightweight validator "
                     "and not an annotation keyword — extend the validator or remove the keyword")
    report = {
        "enforced_supported": sorted(enforced | {"$ref", "required", "properties"}),
        "annotation_keywords_reported_not_enforced": sorted(k for k in census if k in annotations),
        "annotation_keyword_usage": {k: census[k] for k in census if k in annotations},
        "x_annotations_present": sorted(k for k in census if k.startswith("x-")),
        "note": ("'schema conformance' claims apply ONLY to the enforced subset above. "
                 "'format' (draft-07 annotation) is detected and explicitly reported as NOT enforced "
                 "by the lightweight validator; real datetime constraints live in R12 source parsing, "
                 "which A4 does not execute offline."),
    }
    return fails, report


def matrix_check(matrix: dict) -> list[str]:
    """PLANNED/BLOCKED capability rows must never claim a route surface or
    implemented status; route-surface IMPLEMENTED rows must carry method+path.
    REF-* reference-asset rows (application=reference_asset) are assets that
    exist at R12, not routes — exempt from the route-surface requirement."""
    fails = []
    rows = matrix.get("matrix", [])
    for row in rows:
        rid = row.get("route_id", "?")
        status = row.get("status")
        app = row.get("application")
        if status in ("PLANNED", "BLOCKED"):
            if row.get("method") is not None or row.get("path") is not None or row.get("canonical_mounted") is not None:
                fails.append(f"{SIG_PLANNED_MISLABELED}: {rid}: {status} row claims route surface "
                             "(method/path/canonical_mounted must be null)")
        elif status == "IMPLEMENTED_AT_R12":
            # every implemented row must carry a route surface, EXCEPT reference
            # assets (files that exist at R12, not routes). A flipped
            # PLANNED/BLOCKED capability row (method/path None) is exactly the
            # mislabeling this control exists to catch.
            if app != "reference_asset" and (row.get("method") is None or row.get("path") is None):
                fails.append(f"{SIG_PLANNED_MISLABELED}: {rid}: IMPLEMENTED_AT_R12 row lacks a route surface "
                             "(planned/blocked records cannot masquerade as implemented)")
    return fails


def load_fixtures(a4: Path) -> list[dict]:
    out = []
    fx = a4 / "packages" / "flutter" / "fixtures"
    for p in sorted(fx.rglob("*.json")):
        if p.name == "EXPECTED_OUTCOMES.json":
            continue
        try:
            out.append(json.loads(p.read_text()))
        except Exception:
            pass  # syntax is the flutter checker's job
    return out


def run_checks(a4: Path, backend: Path) -> tuple[list[str], dict]:
    """Returns (failures, info). Pure functions over loaded inputs — controls
    mutate in-memory copies and re-call these."""
    fails: list[str] = []
    graph = json.loads((backend / "config" / "workflow_graph.json").read_text())
    jm = json.loads((a4 / "packages" / "flutter" / "journey-map.json").read_text())
    fixtures = load_fixtures(a4)
    extraction = run_extraction(backend)
    crops = crop_set(backend)

    fails += journey_literals_check(jm, graph)
    fails += vocab_check(graph)
    fails += crop_check(fixtures, crops)
    fails += bool_anchor_check(backend)
    fails += error_mapping_check(fixtures, extraction, backend)
    fails += mock_check(fixtures)
    fails += envelope_check(fixtures, backend)
    docs = {}
    for rel in ("packages/flutter/README.md", "packages/flutter/error-retry-guidance.md",
                "packages/flutter/auth-tenant-limitations.md", "packages/flutter/flutter-interop-checklist.md",
                "gui-prototype/README.md", "INTEGRATION_PREPARATION_REPORT.md"):
        p = a4 / rel
        if p.is_file():
            docs[rel] = p.read_text()
    fails += strictness_claim_check(docs)
    fails += universal_schema_check(docs)
    kw_fails, kw_report = keyword_audit(a4 / "packages" / "flutter" / "schemas")
    fails += kw_fails
    mtx = json.loads((a4 / "interface-status-matrix.json").read_text())
    fails += matrix_check(mtx)

    info = {"fixtures": len(fixtures), "crops": sorted(crops), "journey_map": len(jm.get("journeys", {})),
            "keyword_report": kw_report}
    return fails, info


def controls(a4: Path, backend: Path, info: dict) -> list[tuple[str, bool, str]]:
    results = []
    graph = json.loads((backend / "config" / "workflow_graph.json").read_text())
    jm = json.loads((a4 / "packages" / "flutter" / "journey-map.json").read_text())
    fixtures = load_fixtures(a4)
    mtx = json.loads((a4 / "interface-status-matrix.json").read_text())
    schemas_dir = a4 / "packages" / "flutter" / "schemas"

    # Y01 non-vacuity: {} must violate every required-bearing schema
    validator = MiniSchemaValidator(schemas_dir)
    vacuous = []
    for p in sorted(schemas_dir.glob("*.json")):
        s = json.loads(p.read_text())
        if isinstance(s, dict) and s.get("required") and s.get("type") in ("object", ["object"]):
            if validator.validate({}, s) == []:
                vacuous.append(p.name)
    results.append(("Y01 schema-validity non-vacuity", not vacuous,
                    f"{{}} violates all required-bearing schemas" if not vacuous else f"VACUOUS: {vacuous}"))

    # Y02 source-constraint violation via mutated journey map
    m = copy.deepcopy(jm)
    m["journeys"]["J1"]["environment"] = "indoor"
    fails = journey_literals_check(m, graph)
    results.append(("Y02 journey literal violation detected", any(SIG_JOURNEY in f for f in fails),
                    f"{SIG_JOURNEY} {'raised' if any(SIG_JOURNEY in f for f in fails) else 'NOT raised'}"))

    # Y03 planned-as-implemented via mutated matrix row
    m = copy.deepcopy(mtx)
    victim = next(r for r in m["matrix"] if r.get("status") == "BLOCKED")
    victim["status"] = "IMPLEMENTED_AT_R12"
    fails = matrix_check(m)
    results.append(("Y03 planned-as-implemented detected", any(SIG_PLANNED_MISLABELED in f for f in fails),
                    f"{SIG_PLANNED_MISLABELED} {'raised' if any(SIG_PLANNED_MISLABELED in f for f in fails) else 'NOT raised'}"))

    # Y04 unsupported error mapping via mutated fixture expectation
    m = copy.deepcopy(fixtures)
    victim = next(f for f in m if f.get("fixture_kind") == "REQUEST_NEGATIVE" and f.get("expect", {}).get("http_status"))
    victim["expect"]["http_status"] = 418
    extraction = run_extraction(backend)
    fails = error_mapping_check(m, extraction, backend)
    results.append(("Y04 unsupported error mapping detected", any(SIG_ERROR_MAP in f for f in fails),
                    f"{SIG_ERROR_MAP} {'raised' if any(SIG_ERROR_MAP in f for f in fails) else 'NOT raised'}"))

    # Y05 forbidden mock claim injection
    m = copy.deepcopy(fixtures)
    victim = next(f for f in m if f.get("fixture_kind") == "RESPONSE_MOCK")
    victim["provenance"] = "This response was captured live from the backend."
    victim["note"] = victim.get("note", "")
    fails = mock_check(m)
    results.append(("Y05 forbidden mock claim detected", any(SIG_MOCK_CLAIM in f for f in fails),
                    f"{SIG_MOCK_CLAIM} {'raised' if any(SIG_MOCK_CLAIM in f for f in fails) else 'NOT raised'}"))

    # Y06 unsupported enforced keyword injection (in-memory schema dir copy)
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        sd = Path(td)
        for p in schemas_dir.glob("*.json"):
            s = json.loads(p.read_text())
            if isinstance(s, dict) and s.get("type") == "string":
                (sd / p.name).write_text(json.dumps(s))
                break
        extra = dict(s)
        extra["maxLength"] = 5
        (sd / "tampered-string.schema.json").write_text(json.dumps(extra))
        fails, _ = keyword_audit(sd)
        results.append(("Y06 unsupported enforced keyword detected", any(SIG_UNSUPPORTED_KW in f for f in fails),
                        f"{SIG_UNSUPPORTED_KW} {'raised' if any(SIG_UNSUPPORTED_KW in f for f in fails) else 'NOT raised'}"))

    # ---- F04 envelope rejection controls (non-vacuity) ----
    def _mutate(fid: str, fn) -> list[dict]:
        m = copy.deepcopy(fixtures)
        victim = next(f for f in m if f.get("fixture_id") == fid)
        fn(victim)
        return m

    # Y07 expect-status regression: the readings-batch restart mock reverts
    # to 200 (the exact pre-correction defect F04 found) -> must be flagged
    m = _mutate("mock-readings-batch-202-restart",
                lambda v: v["expect"].__setitem__("http_status", 200))
    fails = envelope_check(m, backend)
    results.append(("Y07 mock expect-status regression detected (202->200)",
                    any(SIG_EXPECT_STATUS in f for f in fails),
                    f"{SIG_EXPECT_STATUS} {'raised' if any(SIG_EXPECT_STATUS in f for f in fails) else 'NOT raised'}"))

    # Y08 handler-literal status mutation on the with-disease monitor mock
    m = _mutate("mock-workflow-monitor-with-disease",
                lambda v: v["response"].__setitem__("status", "monitoring_completed"))
    fails = envelope_check(m, backend)
    results.append(("Y08 handler status literal mutation detected",
                    any(SIG_ENVELOPE_LITERAL in f and "monitoring_completed" in f for f in fails),
                    f"{SIG_ENVELOPE_LITERAL} {'raised' if any(SIG_ENVELOPE_LITERAL in f for f in fails) else 'NOT raised'}"))

    # Y09 FULL-envelope key omission on mock-health (handler-required key dropped)
    m = _mutate("mock-health", lambda v: v["response"].pop("version", None))
    fails = envelope_check(m, backend)
    results.append(("Y09 FULL envelope key omission detected",
                    any(SIG_ENVELOPE_KEYS in f and "version" in f for f in fails),
                    f"{SIG_ENVELOPE_KEYS} {'raised' if any(SIG_ENVELOPE_KEYS in f for f in fails) else 'NOT raised'}"))

    # Y10 disease_monitoring null regression on the no-image monitor mock
    # (the exact pre-correction defect F04 found: handler carries the
    #  awaiting_leaf_image object, never null)
    m = _mutate("mock-workflow-monitor-no-image",
                lambda v: v["response"].__setitem__("disease_monitoring", None))
    fails = envelope_check(m, backend)
    results.append(("Y10 disease_monitoring null regression detected",
                    any(SIG_ENVELOPE_LITERAL in f and "disease_monitoring=null" in f for f in fails),
                    f"{SIG_ENVELOPE_LITERAL} {'raised' if any(SIG_ENVELOPE_LITERAL in f for f in fails) else 'NOT raised'}"))

    # Y11 invented key on a PARTIAL mock (handler never produces it)
    m = _mutate("mock-workflow-evaluate-j2-rank",
                lambda v: v["response"].__setitem__("hardware_command_ack", True))
    fails = envelope_check(m, backend)
    results.append(("Y11 invented PARTIAL-mock key detected",
                    any(SIG_ENVELOPE_KEYS in f and "hardware_command_ack" in f for f in fails),
                    f"{SIG_ENVELOPE_KEYS} {'raised' if any(SIG_ENVELOPE_KEYS in f for f in fails) else 'NOT raised'}"))
    return results


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    a4 = Path(argv[1]).resolve()
    backend = Path(argv[2]).resolve()
    fails, info = run_checks(a4, backend)
    ctl = controls(a4, backend, info)
    ctl_fail = [c for c in ctl if not c[1]]

    print(f"fixture semantics: fixtures={info['fixtures']} crops={info['crops']} journeys={info['journey_map']}")
    kr = info["keyword_report"]
    print(f"schema subset enforced: {kr['enforced_supported']}")
    print(f"annotation keywords detected+reported (NOT enforced): {kr['annotation_keywords_reported_not_enforced']} "
          f"usage={kr['annotation_keyword_usage']}")
    print(f"reconciliation failures: {len(fails)}")
    for f in fails[:20]:
        print(f"  FAIL: {f}")
    print(f"semantic controls: {sum(1 for c in ctl if c[1])}/{len(ctl)} passed")
    for name, ok, detail in ctl:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name} — {detail}")
    total = len(fails) + len(ctl_fail)
    print(f"fixture semantics: failures={len(fails)} control_failures={len(ctl_fail)}")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
