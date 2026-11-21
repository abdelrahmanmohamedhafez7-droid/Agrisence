# AgriSense AI — Architecture and Component Replacement Guide (Gate05)

Date: 2026-11-20

## 1. Architecture overview

```
[FastAPI api/app.py]
    ├── api/unified_workflow.py       ← unified scenarios (6 journeys × 3 scenarios)
    ├── services/preplanting_service.py  ← Rule 1/2 orchestration (preplanting)
    ├── services/profile_service.py   ← atomic upserts/deletes against profiles
    ├── services/outdoor_weather_screening.py  ← qualitative heat/cold screen
    ├── services/workflow_graph.py    ← plan ordering validation
    ├── services/core_component_registry.py  ← Rules 1–4 versioned lifecycle
    └── controllers/, iot/             ← recommendation-only, simulation-only
```

### Components

| Component | Location | Responsibility |
|---|---|---|
| Rule 1 | `rules/rule1_soil_analysis.py` | ZTS-3002 ingest, normalization, validation |
| Rule 2 (comprehensive) | `rules/rule2_comprehensive.py` | All 18 crops, all criteria, weather + greenhouse |
| Rule 3 | `rules/rule3_dynamic.py` | Greenhouse env assessment (unchanged) |
| Rule 4 | `rules/rule4_dynamic.py` | Irrigation/irrigated watering decision (unchanged) |
| Rule 5 | `agrisense/api.py` (disease V1.5) | Leaf disease + Rule 5 management plan (unchanged) |
| Registry | `config/core_component_registry.json` | Versioned plugin activation |
| Profiles | `config/profiles_dynamic_draft.json` | 18 crop profiles, reference registry |
| Workflows | `config/workflow_graph.json` | Ordered plan for 6 journeys |

## 2. Rule 2 lifecycle (the key replacement)

The team builtin `rules/rule2_crop_suitability.py` is frozen and pinned via
SHA-256. The comprehensive engine is a NEW plugin:

```
components/team_rule2/rule2_comprehensive_v2/rule2_comprehensive_v2.py
```

Registered as `rule2_comprehensive_v2` (version `rule2-comprehensive-v2.0.0`)
via:

```bash
/home/user/Agrisence/.venv/bin/python -m services.core_component_registry register \
  --component rule2 --key rule2_comprehensive_v2 \
  --spec components/team_rule2/rule2_comprehensive_v2/spec.json
/home/user/Agrisence/.venv/bin/python -m services.core_component_registry preflight \
  --component rule2 --key rule2_comprehensive_v2
/home/user/Agrisence/.venv/bin/python -m services.core_component_registry activate \
  --component rule2 --key rule2_comprehensive_v2
```

Rollback: `python -m services.core_component_registry rollback --component rule2`
(restores team builtin `team_v1_2_4`).

Never edit the builtin artifact; always register a new reviewed plugin and
activate it through the lifecycle.

## 3. Component replacement contract

| Component | Where | How to replace |
|---|---|---|
| Rule 1 | `rules/rule1_soil_analysis.py` | Register new plugin (team_rule1/rule1_*), preflight, activate |
| Rule 2 | `rules/rule2_comprehensive.py` | Above |
| Rule 3 | `rules/rule3_dynamic.py` | Register new plugin (team_rule3/rule3_*) |
| Rule 4 | `rules/rule4_dynamic.py` | Register new plugin (team_rule4/rule4_*) |
| Disease models | `agrisense/` | `python -m agrisense.model_lifecycle` (see docs_disease/MODEL_UPGRADES.md) |
| Disease guidance | `components/rule5_guidance/` | `python -m agrisense.component_lifecycle` |
| Weather screening | `services/outdoor_weather_screening.py` | Review + re-register core (no plugin scaffold today) |
| Flutter/ESP32 | Not in scope | `iot/adapters.py` + `docs_disease/FLUTTER_HANDOFF.md` |

All four team rules carry `release_status: team_handoff_research_not_approved`;
nothing in this repo is an agronomic approval.

## 4. Data flow contracts

Preplanting (open_field & greenhouse):
```
request → services/preplanting_service.py
  → invoke('rule1') → Rule 1 soil analysis
  → invoke('rule2') → Comprehensive crop ranking (NEW)
  → actual_crop_recommendations (top-5 advisory)
  → results.rule2 + results.rule3 (observation-only) + results.rule4 (observation-only)
```

Monitoring (open_field & greenhouse):
```
request → api/unified_workflow.py
  → Rule 1 (if soil supplied)
  → Rule 5 (disease inference, image only)
  → greenhouse only: Rule 3 + Rule 4 (climate-cycle + irrigation)
  → open_field: advisory weather screen
```

## 5. Scoring & advisory semantics

- `score`: complete weighted mean over all applicable criteria (null if
  any applicable criterion is missing)
- `final_index`: coverage-adjusted weighted mean (0–100); the advisory ranking
  basis. NOT a probability
- `partial_score`: mean over evaluated criteria only; diagnostic, not complete
- `coverage_pct`: evaluated / applicable
- `status`: suitable_per_available | needs_adjustment | partial_assessment | insufficient_data
- `rank`: rank by final_index desc (tie: coverage desc, then crop_id)

## 6. What NOT to do

- Do not edit `rules/rule2_crop_suitability.py` (pinned builtin) — register
  new plugins instead.
- Do not extend Rule 4 verified thresholds by claiming local calibration —
  the current catalog is intentionally provisional.
- Do not feed disease guidance into string-matching or untested logic —
  Rule 5 is a governed component with its own registry.
