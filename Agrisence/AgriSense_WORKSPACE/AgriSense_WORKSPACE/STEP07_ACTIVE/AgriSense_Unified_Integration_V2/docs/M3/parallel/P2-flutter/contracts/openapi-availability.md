# OpenAPI Availability and Extraction Record

## Result

**Status:** `EXTRACTED` from the pinned source imported in an isolated temporary Python environment; **not** fetched from a deployed backend.  
**Backend source:** commit `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`, tree `2857740bc8733b6db5336f855138c854a476c451`.  
**OpenAPI:** 3.1.0  
**API:** AgriSense AI API 1.2.4  
**Paths:** 48  
**Method/path operations:** 56 (27 GET, 21 POST, 4 PUT, 4 DELETE)  
**Component schemas:** 22  
**Expanded runtime route registrations:** 57 total: 56 schema-visible method/path operations plus one legacy `GET /health` route with `include_in_schema=false`. Every schema-visible route method/path matches the generated OpenAPI operation set exactly.

The app was imported directly from the pinned checkout with a fresh temporary SQLite database. `app.openapi()` returned a JSON object; no server was exposed and no live-network call was made. The original generated file was written to `/tmp/agrisense-p2-cp01-runtime-final.4WcOMh/OPENAPI_CURRENT.json`, then copied byte-for-byte into this P2 root as `contracts/openapi-current.json`. The P2 copy is **106,799 bytes** with SHA-256 `8c86923bf41a9c2d5d220ca948dafe1fb1dc46c963aa5a8faeda5089df431cf8`. The `/tmp` source remains temporary; the owned-root copy is the durable raw extraction artifact.

## Environment and isolation

- Python 3.11.2 (`/tmp/agrisense-p2-cp01-venv/bin/python`)
- FastAPI 0.168.0; Starlette 1.10.0; Pydantic 2.14.4; httpx 0.29.0; python-multipart 0.0.34; Pillow 13.0.0
- NumPy, Torch and Uvicorn were not installed in this temporary venv; model weights/inference were not initialized or run.
- `AGRISENSE_DB_PATH` set to a fresh SQLite file beneath the same scratch directory; isolation assertion passed.
- Irrigation timezone set to UTC; CORS origins empty; Torch threads limited to 1.
- Source reports IoT mode disabled, disconnected and actuation disabled. No broker, notification service, live device, or external service was contacted.
- TestClient produced a Starlette deprecation warning for use of httpx; it did not prevent the ASGI calls.

## Safe request evidence

Eight GET requests returned HTTP 200: `/api/v1/health`, `/api/v1/iot/status`, `/api/v1/iot/contracts`, `/api/v1/providers`, `/api/v1/profiles/crops`, `/api/v1/models/registry`, `/api/v1/workflow/plan`, and `/api/v1/integration/status`.

One deliberate negative-control request to `POST /api/v1/workflow/evaluate` used `{"environment":"open_field","scenario":"recommend_crop","not_a_workflow_field":true}`. It returned HTTP 422 (`extra_forbidden`) during request-model validation. The handler was not reached and the climate buffer length remained 0 before and after. It was not a positive workflow execution.

No unsafe write/delete/reset/reload/override/transition/actuator route was called. No live Uvicorn process or production server was started. See `../evidence/CP01-runtime-verification.md` and `../evidence/CP01-evidence.json`.

## CP01-R4 Reproducibility Verification

In CP01-R4, the standalone probe `../conformance/cp01_runtime_probe.py` reproduced the isolated `api.app` import, route expansion, OpenAPI extraction, 8 safe `GET` probes (`200`), and 1 negative `POST /api/v1/workflow/evaluate` (`422`) without modifying this preserved `contracts/openapi-current.json` file. Fresh `app.openapi()` output matched `contracts/openapi-current.json` structurally and byte-for-byte in canonical serialized form (`106,799` bytes, SHA-256 `8c86923bf41a9c2d5d220ca948dafe1fb1dc46c963aa5a8faeda5089df431cf8`); see `../evidence/cp01-r4/openapi-comparison.json`.

## Limitations and follow-up

- This is an import-time schema extraction against one source checkout and temporary dependency set, not an internet-accessible service, release deployment, production OpenAPI URL, or dependency-parity test.
- The repository's declared Python target differs from Python 3.11.2; missing numerical/model packages prevent a model-runtime acceptance claim.
- Most response schemas are emitted as generic objects. The generated OpenAPI status responses include validation 422 and success 200 for many operations, but do not enumerate all source-level `HTTPException` paths or authentication failures.
- The 57 runtime registrations reconcile to 56 OpenAPI operations plus hidden legacy `GET /health` (`legacy_disease_health`, `include_in_schema=false`). The schema-visible method/path sets match exactly. A4's 57-entry inventory also matches the 57 pinned runtime source route registrations; apparent decorator-only workflow path differences came from omitting the router's `/api/v1` mount prefix.
- Preserve the raw file as an exact output of the pinned imported app. Do not regenerate it from this summary or replace it with a deployed/Central document.
- For complete per-endpoint parameter, status-code, authorization, scope, side-effect, and response-field contracts across all 57 registered routes, see `endpoint-inventory.json`.
