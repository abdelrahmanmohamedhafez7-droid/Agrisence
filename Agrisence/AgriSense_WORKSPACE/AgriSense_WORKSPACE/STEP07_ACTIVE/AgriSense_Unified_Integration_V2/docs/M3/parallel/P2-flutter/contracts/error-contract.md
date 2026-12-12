# Error and Status Contract Notes (CP01)

## Evidence levels

The generated OpenAPI is a pinned-source import snapshot, not a deployed API response. For many operations it documents `200` and a generic FastAPI `422` validation response; this is not a complete error contract. The source-level status notes below came from handler inspection and are intentionally marked incomplete. Only the exact negative validation case below was exercised at runtime.

## Directly observed

| Request | Result | What this establishes |
|---|---:|---|
| `POST /api/v1/workflow/evaluate` with an extra forbidden property | `422` (`extra_forbidden`) | `WorkflowRequest` rejects the extra field before the handler. In-memory climate buffer remained 0. It does not validate successful workflow behavior. |
| Eight read-only GET probes listed in `openapi-availability.md` | `200` each | Exact temporary in-process TestClient requests only. No deployment, Flutter, auth, or model inference acceptance. |

## Source inspection: selected handler-level statuses

| Operation | Explicit source-level statuses found | Important limits |
|---|---|---|
| `POST /api/v1/cycle` | `409`, `422`, `500`, `503` | Requires a ready six-reading buffer for model work; may touch persisted irrigation/light state and decision branches. Not called. |
| `POST /api/v1/workflow/evaluate` | `422`, `500` | Static exception extraction only; request validation can reject before the handler. Only negative extra-field validation was tested. |
| `POST /api/v1/workflow/monitor` | `415`, `422`, `500` | Multipart and optional image route; no image or workflow execution was attempted. |
| `POST /api/v1/disease/predict` | `415`, `422`, `503` | Multipart image validation/model availability; no image or inference was attempted. |
| Vent simulation handler adapter `_vent_service_error` | `404`, `409`, `422`, `500`, `503` branches | Source maps simulation lifecycle service errors to these statuses. No mutation or safety observation route was called. Not every route necessarily returns all listed codes. |
| `POST /api/v1/readings` and `/batch` | `202` on cadence restart; `422` on invalid interval/input path | A 202 restart acknowledges a buffer restart/discard condition, not ordinary durable acceptance. Not called. Batch can stop after a restart and earlier samples may be discarded. |

## Client-facing interpretation requirements

- Treat `422` as validation/business-input rejection only where the response body and route contract support that interpretation; do not assume every 422 has the same user remedy.
- Treat `409` as a conflict/state-readiness condition only after route-specific review; do not automatically retry mutations.
- `415` indicates unsupported media handling in the relevant image routes; it does not mean the model ran.
- `503` may indicate unavailable model/service; do not convert it into a diagnosis, fallback crop, or an invented result.
- `500` is an unexpected failure; do not expose internal details or silently retry a decision-changing request.
- Keep request validation errors distinct from scientific inconclusiveness, low-confidence disease guidance, simulation state, and hardware availability.
- In future client work, parse error bodies defensively and preserve `status`, backend-provided safe detail/code when present, and correlation context only if a real public contract is later approved. CP01 does not define a new error envelope or public request ID.
- Do not invent global pagination, retry, auth refresh, role, tenant, or notification behavior.

## Not established

No exhaustive runtime-verified error-code execution across all 57 routes, public authentication error semantics, rate limiting, timeout behavior, retry policy, API problem-details envelope, or production error translation was established. For CP01-R4's source-derived handler-level status codes, trigger conditions, authorization (`_trusted_adapter` 403), and idempotency notes across all 57 registered routes, see `endpoint-inventory.json`. Source inspection does not replace route-specific tests or typed response models in a future contract review.
