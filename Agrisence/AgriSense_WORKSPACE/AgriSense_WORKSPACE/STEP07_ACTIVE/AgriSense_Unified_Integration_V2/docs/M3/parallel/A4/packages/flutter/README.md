# AgriSense A4 — Flutter Backend Integration Package

**Package:** `agrisense-flutter-integration-package` | **Version:** `0.1.0-a4.draft` | **Status:** DRAFT for central integration
**Baseline:** R12 `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` (approved source branch `parallel/integration-preparation`, executed on `arena/ab4efc72-agrisence`)
**Lane:** A4 (integration preparation) — this package contains NO Dart code, NO Flutter screens, and NO competing backend. It is a versioned, offline, backend-contract handoff for the external Flutter team.

> **Truthfulness labels used throughout this package**
> - `IMPLEMENTED_AT_R12` — route/model exists in R12 source (statically verified; **not** runtime-tested by A4).
> - `REFERENCE_OFFLINE_ONLY` — accepted/draft offline reference asset (e.g. F01 REST mock v2 is a **proposed projection**, not a live endpoint).
> - `PLANNED` — future milestone with no R12 surface (B4, F02-C, F03, F04/F05, M3-G01..G06, M5). B4 is a proposed trusted in-process isolated-simulation ingestion service; it authorizes no HTTP/network ingress surface (F04 owns later transport).
> - `BLOCKED` — capability that must not be claimed (physical actuation, production auth/tenancy, durable IoT ingress, broker, async camera storage).
> - `FIXTURE_ONLY` — every fixture/mock in this package. Mock responses are **offline fixtures**, never captured live traffic, never proof of external-client interoperability.

## 1. What the Flutter team integrates against at R12

Canonical backend: `api/app.py` — FastAPI app **"AgriSense AI API" v1.2.4** (run command in the module
docstring: `python -m uvicorn api.app:app --host 127.0.0.1 --port 8000` — **not executed by A4**).
Unified workflow router: `api/unified_workflow.py` (`APIRouter(prefix="/api/v1/workflow")`, mounted at
`api/app.py:2669`). Four disease routes are dynamically copied from `agrisense/api.py` into the canonical
app (`api/app.py:2672-2678`, `_DISEASE_ROUTES`): `/api/v1/models`, `/api/v1/guidance/coverage`,
`/api/v1/image-guidance/{crop_type}`, `/api/v1/disease/predict`. The standalone disease app itself is
**not mounted**; its legacy `/api/v1/rules/{rule_number}/evaluate` (Rule 1–4) and
`/api/v1/simulation/evaluate` routes are **not** Flutter targets — team rule authority is
`/api/v1/workflow/evaluate` + `/api/v1/cycle` (greenhouse) + `/api/v1/rules/5/evaluate`.

Full route-level detail (57 canonical routes, registration mechanism, handler symbols, error codes,
auth, scope, authority, test references, blob identities): see `../../interface-inventory.json` and
`../../interface-inventory.md` (A4-01), plus the Flutter subset in `endpoints/flutter-endpoint-inventory.json`.

## 2. Six product journeys (J1–J6)

All six journeys run through `POST /api/v1/workflow/evaluate` (and `POST /api/v1/workflow/monitor`
for J3/J6 monitoring with optional image). Mapping (`journey-map.json`, source: `WorkflowRequest`
literals + `config/workflow_graph.json` six plans):

| Journey | environment | scenario | Notes |
|---|---|---|---|
| J1 open field, selected crop | `open_field` | `plant_selected_crop` | Rule1+Rule2 pre-planting assessment; advisory only |
| J2 open field, recommendation | `open_field` | `recommend_crop` | Must NOT supply `crop`; ranking is advisory |
| J3 open field, existing crop | `open_field` | `monitor_existing_crop` | No greenhouse climate/vent; optional R4/disease/R5 degrade independently |
| J4 greenhouse, selected crop | `greenhouse` | `plant_selected_crop` | No auto commands before planting |
| J5 greenhouse, recommendation | `greenhouse` | `recommend_crop` | No planting clearance from incomplete evidence |
| J6 greenhouse, existing crop | `greenhouse` | `monitor_existing_crop` | climate→R3→vent, independent R4→pump, optional disease→R5 |

Legacy team cycle `POST /api/v1/cycle` is **greenhouse-only at R12** (open_field → 422). It remains the
team-rule surface for J6-style monitoring with the six-reading climate buffer.

**Model coverage (verified in source, not assumed):** climate crop models registered for `tomato` and
`cucumber` only (`config/crop_models.json`); disease models `CROPS=('cucumber','tomato')`
(`agrisense/registry.py:9`). An unsupported crop must NEVER receive another crop's model — the API
rejects or degrades explicitly; clients must not substitute.

## 3. Package contents

| Path | Content |
|---|---|
| `PACKAGE_MANIFEST.json` | Versioned manifest with artifact hashes, baseline identity, limitations |
| `endpoints/flutter-endpoint-inventory.json` | Canonical-mounted endpoint subset with status/journeys/auth/authority |
| `schemas/*.json` | 14 JSON Schemas **derived from actual R12 Pydantic source models** (each carries `x-source` file/symbol/lines/policy). Responses have no declared schema in R12 source (handler-constructed dicts) — response *envelopes* are documented via mocks with line-level provenance |
| `fixtures/positive/*.json` | 13 valid requests (J1–J6, readings batch, pre-planting, pump create/transition, confirmed dose, vent initialize) |
| `fixtures/negative/*.json` | 25 negative fixtures: missing required, invalid data, blank/stale/scope-mismatch, unsupported crop/model, unavailable capability, degraded branches, auth denial, boolean-coercion boundaries |
| `fixtures/documented/*.json` | 3 documented internal-failure contracts (500/503) that must not be disguised as success or ordinary unavailability |
| `fixtures/mocks/*.json` | 11 offline response mocks, each `fixture_only: true` with provenance (verbatim envelope keys vs illustrative values) |
| `fixtures/EXPECTED_OUTCOMES.json` | Independent hand-authored expectations (status, rejection level, assertions, source lines) — not derived from fixture payloads |
| `state-mapping.json` / `state-mapping.md` | required/desired/authorized/acknowledged/running_or_moving/confirmed/failed/unknown → actual R12 domain terminology + non-equivalences |
| `error-retry-guidance.md` | Per-endpoint-class retry/idempotency guidance based on actual R12 support |
| `versioning-compatibility.md` | Version identities, freeze status, migration notes |
| `auth-tenant-limitations.md` | What R12 auth actually is (and is not) |
| `flutter-interop-checklist.md` | External checklist the Flutter team must complete with real builds/devices |

## 4. Setup instructions (backend side, for integration testing)

1. The backend runs from the active backend root with the retained supported runtime (Python 3.12.12
   per `docs/M3/M3_F_F02_B3_2_RUNTIME_BUILD_COMMAND_MANIFEST.md`); A4 did **not** start it.
2. Isolated DB per process: `AGRISENCE_DB_PATH=<tmpdir>/app.sqlite`; trusted irrigation calendar:
   `AGRISENCE_IRRIGATION_TZ=<IANA name>` (absent → UTC, never silently).
3. Trusted-adapter endpoints (`PUT /api/v1/irrigation/state`, `POST /api/v1/irrigation/confirmed-dose`)
   require `AGRISENCE_TRUSTED_ADAPTER_TOKEN` set on the server **and** the caller header
   `x-agrisence-trusted-adapter-token`. Unconfigured ⇒ fail closed 403. Secrets are provisioned
   outside the repo — never hardcode them in the app.
4. CORS is opt-in via `AGRISENSE_CORS_ORIGINS` (explicit trusted Flutter Web origins; no wildcard,
   no credentials). Route merging from the disease app does not transfer its middleware.
5. Base URL in clients must be a configuration placeholder (e.g. `https://<approved-staging-host>`),
   never a hardcoded production URL. No fixtures in this package point at a live service.

## 5. Offline contract checks (runnable now, no backend)

Primary command (from the A4 lane directory):

```bash
python3 conformance/run_all_checks.py        # full A4 offline conformance (A4-06)
python3 conformance/check_flutter_fixtures.py # Flutter package checks only
```

These validate fixture/s schema syntax, positive/negative schema behavior, endpoint cross-references
against the A4-01 inventory, classification labels, manifest hashes, and the absence of live-API
dependencies. **An offline conformance pass is NOT a backend end-to-end pass, Flutter interoperability,
or ESP32 interoperability.** Actual Dart-target tests are pending the external team (see
`flutter-interop-checklist.md`).

## 6. Hard limitations (do not paper over these)

- No R12 user/tenant authentication exists; `farm`/`plot` are scope partition keys, **not** auth.
  Production auth/tenancy is M3-G01 (`PLANNED`/`BLOCKED` until then).
- No durable IoT ingress, no MQTT broker, no async camera storage, no physical actuation
  (`actuation_enabled=false`, `DisabledESP32Adapter`, hardware uncommissioned).
- The F01 REST mock v2 (`contracts/f01/rest/v2/`) is a **proposed projection reference**; its paths are
  not live endpoints. Do not target them.
- R13 boolean-coercion corrections (pending on A1) are **not** part of the R12 contract described here.
- Scientific values in fixtures are synthetic and labeled; no client-side unit conversion or rule
  recomputation is permitted.
