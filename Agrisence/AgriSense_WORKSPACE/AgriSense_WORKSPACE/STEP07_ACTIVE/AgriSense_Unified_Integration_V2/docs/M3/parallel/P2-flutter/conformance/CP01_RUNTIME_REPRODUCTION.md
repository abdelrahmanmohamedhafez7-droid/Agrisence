# CP01-R4 Reproducible Bounded Runtime Probe

This procedure reproduces the bounded in-process ASGI/TestClient contract probe for the pinned AgriSense backend (`ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`) using the standalone script `conformance/cp01_runtime_probe.py`.

## Scope and safety invariants

- **In-process only:** Uses `fastapi.testclient.TestClient(app)`; never binds a network port, starts Uvicorn, or exposes a server.
- **Database isolation:** Creates a fresh temporary directory via `tempfile.mkdtemp()` and sets `AGRISENSE_DB_PATH` before importing `api.app`, then asserts `store.db_path` resolves inside that scratch directory.
- **Fail-closed adapter boundary:** Unsets `AGRISENSE_TRUSTED_ADAPTER_TOKEN` in the probe environment.
- **No physical actuation or model loading:** Verifies `iot_adapter.status().mode == "disabled"`, `actuation_enabled == False`, and `models_loaded == False`.
- **Safe requests only:** Executes the 8 read-only `GET` probes and 1 validation-only negative `POST /api/v1/workflow/evaluate` probe (rejected at request validation with `HTTP 422`, `extra_forbidden`, buffer unchanged at `0`).
- **Preservation rule:** Never overwrites `contracts/openapi-current.json` or `evidence/cp01/`. Compares fresh `app.openapi()` structurally and byte-for-byte against `contracts/openapi-current.json`.

## Isolated supplementary environment setup

The bounded probe requires only the lightweight ASGI/validation subset (no NumPy, PyTorch, Uvicorn, or tree/neural model packages). Because this subset omits model runtime dependencies and runs on Python 3.11.2, it is **not** dependency parity with `requirements.txt` / `requirements-unified.txt` (Python 3.12+ with numerical/ML runtime dependencies).

Create an isolated virtual environment outside the repository:

```sh
python3 -m venv /tmp/agrisense-p2-cp01-r4-venv
/tmp/agrisense-p2-cp01-r4-venv/bin/pip install fastapi httpx python-multipart Pillow pytest
```

## Execution

Run the probe from the repository or P2 directory:

```sh
P2_ROOT="Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/parallel/P2-flutter"
/tmp/agrisense-p2-cp01-r4-venv/bin/python "$P2_ROOT/conformance/cp01_runtime_probe.py" \
  --p2-root "$P2_ROOT" \
  --output-dir "$P2_ROOT/evidence/cp01-r4"
```

Omitting `--output-dir` executes all assertions against the temporary scratch database without writing files into the repository.

## Expected assertions

1. `source_blobs_verified`: Git blob SHAs for `api/app.py`, `api/unified_workflow.py`, and `agrisense/api.py` match `manifests/source-manifest.json`.
2. `db_path_isolated`: `store.db_path` resides under the temporary scratch directory.
3. `openapi_parsed_equal_preserved` and `openapi_byte_identical_canonical`: Fresh `app.openapi()` matches `contracts/openapi-current.json` (48 paths, 56 operations, 22 component schemas, SHA-256 `8c86923bf41a9c2d5d220ca948dafe1fb1dc46c963aa5a8faeda5089df431cf8`).
4. `route_reconciliation_57_56_1`: 57 registered `APIRoute` method/path pairs = 56 schema-visible OpenAPI operations + 1 hidden legacy `GET /health`.
5. `read_only_gets_all_200`: All 8 read-only GET probes return HTTP 200.
6. `negative_extra_field_422` and `buffer_unchanged`: `POST /api/v1/workflow/evaluate` with `not_a_workflow_field: true` returns HTTP 422 (`extra_forbidden`) and leaves climate buffers empty (`0` before and `0` after).
