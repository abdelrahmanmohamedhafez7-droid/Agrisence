# CP01-R4 Safe Runtime Reproduction & Verification Record

## Result

- **Execution script:** `conformance/cp01_runtime_probe.py`
- **Execution kind:** In-process FastAPI `TestClient` (ASGI), no live HTTP server, no public port, no external network.
- **Process-time Git HEAD:** `89832b6a0c685fc0198ac3f81f751c877b470bd2`
- **Pinned backend base:** `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` (tree `2857740bc8733b6db5336f855138c854a476c451`)
- **Pinned source blobs verified:** `api/app.py`, `api/unified_workflow.py`, `agrisense/api.py` all matched `manifests/source-manifest.json`.
- **Database isolation:** `AGRISENSE_DB_PATH` pointed to a fresh temporary SQLite file under `/tmp/agrisense-p2-cp01-r4-*/isolation.sqlite3` before importing `api.app`.
- **Trusted adapter guard:** `AGRISENSE_TRUSTED_ADAPTER_TOKEN` unset (fail-closed).
- **Actuation/hardware guard:** `iot_adapter.status()` reported `mode="disabled"`, `connected=False`, `actuation_enabled=False`; `models_loaded=False`.

## OpenAPI and route reconciliation

- Fresh `app.openapi()`: OpenAPI `3.1.0`, API `1.2.4`, **48 paths**, **56 operations** (`27 GET`, `21 POST`, `4 PUT`, `4 DELETE`), **22 component schemas**.
- Comparison against preserved `contracts/openapi-current.json`:
  - `parsed_object_equal`: `true`
  - `byte_identical_canonical_json`: `true`
  - Preserved & fresh SHA-256: `8c86923bf41a9c2d5d220ca948dafe1fb1dc46c963aa5a8faeda5089df431cf8` (106,799 bytes)
- Expanded runtime route registrations: **57** total (`55` main `APIRoute` objects + `2` included `unified_workflow` router routes = `56` schema-visible operations + `1` hidden legacy `GET /health` with `include_in_schema=false`).

## Probe payloads vs historical CP01 extraction

All 8 read-only `GET` responses (`HTTP 200`) and the negative `POST /api/v1/workflow/evaluate` (`HTTP 422`, `extra_forbidden`, climate buffer `0 -> 0`) matched the preserved historical `evidence/cp01/runtime-extraction.json` payloads. Starlette emitted the expected `StarletteDeprecationWarning` (`httpx` with `starlette.testclient`); all requests completed without error.

## Remaining runtime limitations

- Supplementary Python `3.11.2` environment lacks `numpy`, `torch`, `uvicorn`, `pandas`, `catboost`, `xgboost`, `lightgbm`, `tensorflow`; **not** dependency parity with repository target `requirements.txt` / `requirements-unified.txt`.
- Only the 8 read-only `GET` endpoints and 1 negative `POST` validation rejection are `IMPLEMENTED_VERIFIED` in this scope. Positive workflow execution, climate/disease inference, database mutations, simulation lifecycles, and Flutter interoperability remain unverified at runtime.
