# CP01 Safe Runtime / OpenAPI Verification Record

## Result and scope

**Source:** backend base `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`; source tree `2857740bc8733b6db5336f855138c854a476c451`.  
**Execution:** import pinned `api.app` and call it in-process through FastAPI TestClient; no live HTTP server, port, browser, or external network.  
**Classification:** `IMPLEMENTED_VERIFIED` for the exact eight read-only GET statuses, generated OpenAPI extraction, and one negative request-model validation case only. Other routes are not verified by this run.

## Isolation and environment

A fresh temporary SQLite database was assigned to `AGRISENSE_DB_PATH` at `/tmp/agrisense-p2-cp01-runtime-final.4WcOMh/isolation.sqlite3`; the run asserted its path was inside the newly created scratch directory. The import set UTC irrigation timezone, empty CORS origins, and one Torch thread. The ASGI calls did not access a broker, network/device transport, actuator, notification provider, or deployed service. Source reports IoT mode disabled, disconnected, and actuation disabled.

Temporary toolchain:

- Python 3.11.2
- FastAPI 0.168.0
- Starlette 1.10.0
- Pydantic 2.14.4
- httpx 0.29.0
- python-multipart 0.0.34
- Pillow 13.0.0
- NumPy, Torch, Uvicorn: `NOT_INSTALLED`

Starlette emitted a deprecation warning about using httpx with `starlette.testclient`; the calls completed. This temporary environment does not match the repository's Python target, and absent model dependencies make the run unsuitable as model inference verification.

## Read-only requests

| Method/path | Status | Narrow result |
|---|---:|---|
| `GET /api/v1/health` | 200 | Health payload reported API 1.2.4, `models_loaded=false`, 0 buffered readings, 6 required, `actuation_enabled=false`, `esp32_connected=false`. |
| `GET /api/v1/iot/status` | 200 | Reported `mode=disabled`, `connected=false`, `actuation_enabled=false`; no hardware connection attempt. |
| `GET /api/v1/iot/contracts` | 200 | Returned an explicitly example-only telemetry contract, not live data. |
| `GET /api/v1/providers` | 200 | Returned an empty provider list in this temporary configuration. |
| `GET /api/v1/profiles/crops` | 200 | Returned profile catalog; 20 records, 18 enabled, archived wheat and maize disabled. Catalog does not prove model availability. |
| `GET /api/v1/models/registry` | 200 | Returned configured contracts; no model load/inference was triggered. |
| `GET /api/v1/workflow/plan` | 200 | Returned six environment/scenario plans; no workflow executed. |
| `GET /api/v1/integration/status` | 200 | Returned integration status; reports climate models not loaded, hardware actuation disabled, scientific diagnosis not certified. |

## Negative request-validation control

Sent `POST /api/v1/workflow/evaluate` with JSON:

```json
{"environment":"open_field","scenario":"recommend_crop","not_a_workflow_field":true}
```

Observed **HTTP 422** with `detail[0].type = "extra_forbidden"`, location `body.not_a_workflow_field`, message `Extra inputs are not permitted`. The strict `WorkflowRequest` rejected the extra property before handler execution. Climate buffer length was **0 before and 0 after**. Assertion passed. This is not a positive journey test, workflow output contract, or general 422 behavior test.

## OpenAPI extraction

The imported app's `app.openapi()` returned OpenAPI 3.1.0 for API 1.2.4: **48 paths, 56 method/path operations, 22 component schemas**. Expanding the main app plus included workflow router found **57 registered method/path routes**: 56 have `include_in_schema=true` and match the OpenAPI operation set exactly; one legacy disease liveness `GET /health` (`legacy_disease_health`) has `include_in_schema=false`. This fully reconciles the route count.

The raw generated document was first written to temporary scratch, then copied byte-for-byte into the P2 root as `../contracts/openapi-current.json`. The P2 file is 106,799 bytes including a trailing newline, SHA-256 `8c86923bf41a9c2d5d220ca948dafe1fb1dc46c963aa5a8faeda5089df431cf8`; the extraction's serialized JSON count before its newline was 106,798 bytes. The complete OpenAPI and derived inventory/snapshot are all present for review.

## Safety scope — explicitly not executed

No route that writes/deletes/clears readings, evaluates a positive workflow, runs cycle prediction, records irrigation, reloads configuration/models, creates or transitions pump/vent operations, initializes simulation, activates/releases overrides, or actuates hardware was called. No disease image, model inference, broker, live notification, device, or production API call occurred. No security was disabled. The only POST was schema-rejected before handler side effects.

## Limits

- In-process ASGI TestClient is not a live server or a client/browser interoperability test.
- The temporary dependency set differs from the repository target and lacks numerical/model packages.
- No Dart/Flutter toolchain or app was run.
- Generated response schemas are mostly generic; status/error documentation is incomplete.
- Static route existence and a health response do not establish production availability or scientific/physical validation.
