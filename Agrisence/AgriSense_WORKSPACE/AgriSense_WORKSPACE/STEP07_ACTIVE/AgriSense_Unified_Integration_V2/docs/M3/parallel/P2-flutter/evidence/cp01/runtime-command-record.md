# CP01 Runtime Command and Request Record

## Execution form

Recorded invocation shape (not a verbatim shell transcript): the runtime probe used an inline Python heredoc and no live server. The exact inline body was not saved as a standalone file during the original run; the snippet below records the known entrypoint and environment only, not a reconstructed body:

```sh
set +e
ROOT="/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2"
SCRATCH="$(mktemp -d /tmp/agrisense-p2-cp01-runtime-final.XXXXXX)"
cd "$ROOT" || exit 90
export AGRISENSE_DB_PATH="$SCRATCH/isolation.sqlite3" AGRISENSE_IRRIGATION_TZ=UTC AGRISENSE_CORS_ORIGINS= AGRISENSE_TORCH_THREADS=1 P2_CP01_SCRATCH="$SCRATCH"
/tmp/agrisense-p2-cp01-venv/bin/python - <<'PY'
# Inline body imported api.app from the pinned checkout, called app.openapi(),
# instantiated fastapi.testclient.TestClient(app), recorded the 8 GET probes
# and one validation-only POST below, then wrote runtime-extraction.json.
PY
STATUS=$?
printf 'runtime_process_exit=%s\n' "$STATUS"
printf '%s\n' "$SCRATCH" > /tmp/agrisense-p2-cp01-runtime-final-scratch
exit 0
```

The exact inline body was not saved as a standalone script during the original run; it is not reconstructed here. Raw sanitized result, runtime environment, registered routes, OpenAPI metadata, response payloads and assertions are preserved in `runtime-extraction.json`. The observed shell result was `runtime_process_exit=0`; import and TestClient statuses were `SUCCESS`.

## Actual ASGI/TestClient requests

Read-only requests (each returned HTTP 200):

```text
GET /api/v1/health
GET /api/v1/iot/status
GET /api/v1/iot/contracts
GET /api/v1/providers
GET /api/v1/profiles/crops
GET /api/v1/models/registry
GET /api/v1/workflow/plan
GET /api/v1/integration/status
```

Negative validation-only request (HTTP 422 before handler; climate buffer 0 before/after):

```http
POST /api/v1/workflow/evaluate
Content-Type: application/json

{"environment":"open_field","scenario":"recommend_crop","not_a_workflow_field":true}
```

No network URL, live HTTP server, Flutter request, model inference, mutation, broker, notification, device or actuator call was part of this evidence. Runtime identity and dependency versions are in `runtime-extraction.json` and `runtime-verification.md`.
