# CP01-R4 Reproducible Runtime Command Record

## Environment setup

```sh
python3 -m venv /tmp/agrisense-p2-cp01-r4-venv
/tmp/agrisense-p2-cp01-r4-venv/bin/pip install fastapi httpx python-multipart Pillow pytest
```

Actual installed package versions recorded by the probe:

- `Python`: `3.11.2` (`/tmp/agrisense-p2-cp01-r4-venv/bin/python`)
- `fastapi`: `0.168.0`
- `starlette`: `1.10.0`
- `pydantic`: `2.14.4`
- `httpx`: `0.29.0`
- `python-multipart`: `0.0.34`
- `Pillow`: `13.0.0`
- `pytest`: `9.2.0`
- `numpy`, `torch`, `uvicorn`, `pandas`, `catboost`, `xgboost`, `lightgbm`, `tensorflow`: `NOT_INSTALLED`

This matches the historical supplementary CP01 runtime versions and is **not** dependency parity with `requirements.txt` / `requirements-unified.txt` (Python 3.12+ with numerical/ML runtime dependencies).

## Probe invocation

```sh
P2_ROOT="Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/parallel/P2-flutter"
/tmp/agrisense-p2-cp01-r4-venv/bin/python "$P2_ROOT/conformance/cp01_runtime_probe.py" \
  --p2-root "$P2_ROOT" \
  --output-dir "$P2_ROOT/evidence/cp01-r4"
```

- Exit status: `0`
- Process-time Git HEAD: `89832b6a0c685fc0198ac3f81f751c877b470bd2`
- Process-time Git tree: `a9908afe9ba9d231e8e1aa1e240b98e36ac9a269`
- Pinned backend base tree: `2857740bc8733b6db5336f855138c854a476c451` (`ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`)

## Requests executed (in-process ASGI TestClient)

Read-only `GET` probes (all returned `HTTP 200`):

- `GET /api/v1/health`
- `GET /api/v1/iot/status`
- `GET /api/v1/iot/contracts`
- `GET /api/v1/providers`
- `GET /api/v1/profiles/crops`
- `GET /api/v1/models/registry`
- `GET /api/v1/workflow/plan`
- `GET /api/v1/integration/status`

Validation-only negative `POST` probe (`HTTP 422`, `extra_forbidden`, climate buffer `0` before and `0` after):

- `POST /api/v1/workflow/evaluate` with `{"environment":"open_field","scenario":"recommend_crop","not_a_workflow_field":true}`
