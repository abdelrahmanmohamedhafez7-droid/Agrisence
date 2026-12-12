# API integration sequences — six journeys and fifteen practical flows (CP02B-R3)

**Status: NOT ACCEPTED.** R3 candidate document. Proposed exchanges are `MOCK_ONLY`; current-route payloads are `CURRENT_OBSERVED` or `CURRENT_SOURCE_DERIVED`; no production eligibility is claimed and no staging or production host was contacted.

Every request and response below was executed or observed; nothing is invented. Proposed sequences were executed against `mock/server.py` in stateful scenario mode over loopback and are recorded in `evidence/cp02b-r3/integration-examples.json` (208 journey/lifecycle exchanges plus 13 supplementary refusals, 0 failing). Current-route payloads come from the nine sanitized observations in `fixtures/current/`. Proposed responses are `PROPOSED_MOCK_ONLY`; current responses are `CURRENT_OBSERVED` (8 GETs) or `CURRENT_SOURCE_DERIVED` (everything else). No staging or production endpoint was contacted.

Two identifiers matter throughout:

- **Current** = one of the 57 pinned backend routes in `integration/CURRENT_API_CONSUMER_INDEX.md`. Only 8 GETs plus one 422 have runtime observations, and **0** routes are production eligible.
- **Proposed** = one of the 27 versioned `G01`–`G06` contracts in `contracts/proposed/contract-index.json`. None exists in the pinned backend; they exist as schemas, fixtures and a mock.

Several screens therefore need **both**: current reads for what the backend can answer today, proposed calls for what the product design needs. Where that is true, the sequence names the current call and then the proposed one, and says what to show while the proposed contract does not exist (an unavailable state, never a fabricated value).

## 1. Envelope anatomy

Two envelopes exist, and they never mix.

**Current (pinned backend, no envelope).** The body is the handler's own JSON. `GET /api/v1/health` observed:

```json
{"status": "ok", "service": "AgriSense AI", "version": "1.2.4", "models_loaded": false,
 "loaded_crop_models": [], "buffered_readings": 0, "readings_required": 6,
 "actuation_enabled": false, "esp32_connected": false}
```

Errors on current routes follow FastAPI's shape, for example `POST /api/v1/workflow/evaluate` with an unknown field:

```json
{"detail": [{"type": "extra_forbidden", "loc": ["body", "not_a_workflow_field"],
             "msg": "Extra inputs are not permitted", "input": true}]}
```

**Proposed (mock-only, enveloped).** `POST /api/v2/auth/login` executed against the mock:

```http
POST /api/v2/auth/login
X-Request-Id: req-r2b-000002
X-Idempotency-Key: idem-r2b-000002
X-Mock-Mode: scenario
Content-Type: application/json

{"identifier": "farmer@example.invalid", "credential": "synthetic-not-a-secret",
 "device_label": "synthetic-journey-client"}
```

```json
{"contract": {"contract_id": "G01-AUTH-LOGIN-V1", "contract_version": "1.0.0",
              "schema_version": "1.0.0", "classification": "PROPOSED_MOCK_ONLY",
              "production_approved": false, "actual_backend_implementation_claim": false,
              "generated_at_utc": "2026-12-12T09:00:00Z"},
 "request_id": "req-r2b-000002", "correlation_id": "cor-00000001",
 "scope": {"scope_level": "USER", "farm_id": null, "unit_id": null, "environment": null,
           "timezone": "Africa/Cairo", "window_id": null},
 "data": {"session": {"auth_session_id": "ses-0001", "status": "ACTIVE",
                      "issued_at_utc": "2026-12-12T09:00:00Z",
                      "expires_at_utc": "2026-12-12T10:00:00Z", "signed_out_at_utc": null},
          "tokens": {"access_token": "mock-access-token-0001", "token_type": "Bearer",
                     "expires_in_seconds": 3600},
          "user": {"user_id": "usr-farmer-01",
                   "display_name": {"en": "Synthetic Farmer", "ar": "مزارع افتراضي"}}}}
```

A refusal keeps the same envelope and replaces `scope`/`data` with `error`:

```json
{"contract": {"contract_id": "G02-PUMP-STOP-V1", "contract_version": "1.0.0",
              "schema_version": "1.0.0", "classification": "PROPOSED_MOCK_ONLY",
              "production_approved": false, "actual_backend_implementation_claim": false,
              "generated_at_utc": "2026-12-12T09:00:00Z"},
 "request_id": "req-r2b-000037", "correlation_id": null, "scope": null,
 "error": {"code": "CONFLICT", "http_status": 409, "category": "CONFLICT",
           "message": "the synthetic intent is already terminal and cannot be stopped",
           "retryable": false, "retry_after_seconds": null,
           "details": [{"pointer": "/body/intent_id", "issue": "terminal synthetic intent",
                        "field": null}],
           "capability": null, "related_resource_id": null}}
```

Rules that follow from the envelope:

1. `scope.unit_id` (or `farm_id`) must equal the addressed resource; the mock now recomputes it from the path or the addressed record (R3 correction, see `evidence/cp02b-r3/CHECKPOINT_REPORT.md` §6). A record's own identifiers inside `data` remain authoritative for that record.
2. `request_id`/`correlation_id` are echoed; log them, never the token.
3. `contract.contract_version` and `schema_version` are checked against the pinned versions before parsing.
4. `error.retryable` is advisory only; the retry policy in `integration/ERROR_AND_RETRY_POLICY.md` decides.

## 2. How to read the sequence tables

| Column | Meaning |
|---|---|
| `#` | execution order within the journey (the mock's own step number) |
| Screen | the screen from `design/screen-contracts.json` that consumes the result |
| Call | exact method and mounted path |
| Contract | proposed contract id, or `current:<endpoint_id>` |
| Status | expected HTTP status; `202` is pending, `201` created, `409` conflict |
| Presentation | what the screen may show afterwards |
| On failure | the UI outcome mandated by the error policy |

`X-Request-Id` is required on every proposed call; `X-Idempotency-Key` is required on every proposed mutation and is the *same key* for the same logical operation across retries. `X-Mock-Mode: scenario` and `X-Mock-Journey: Jn` are mock-profile selectors only and are stripped by any approved transport.

## 3. Journey J1 — open field, pre-planting, selected crop

Screens: `SCR-A01` → `SCR-B01` → `SCR-B02` → `SCR-B05` → `SCR-B06` → `SCR-C01` → `SCR-C03`. Context: `unit-open-field-01`, crop session `cs-lettuce-2026a`, open field, pre-planting, actuation forbidden.

| # | Screen | Call | Contract | Status | Presentation | On failure |
|---|---|---|---|---|---|---|
| 1 | — | `POST /mock/scenario/state` | mock control | 200 | mock state reset | stop the run |
| 2 | `SCR-A04` | `POST /api/v2/auth/login` | `G01-AUTH-LOGIN-V1` | 200 | session established, token in secure storage | `INVALID_CREDENTIALS` → stay on sign-in |
| 3 | `SCR-B01` | `GET /api/v2/auth/memberships` | `G01-MEMBERSHIPS-V1` | 200 | memberships listed; inactive hidden | `UNAUTHORIZED_SCOPE` → scope error screen |
| 4 | `SCR-B01` | `GET /api/v2/farms` | `G01-FARMS-LIST-V1` | 200 | farm list with role and unit count | refusals as above |
| 5 | `SCR-B02` | `GET /api/v2/farms/farm-nile-delta-01/units` | `G01-UNITS-LIST-V1` | 200 | units with `environment` (open field / greenhouse) | empty list + "no units in scope" |
| 6 | `SCR-B05` | `GET /api/v2/units/unit-open-field-01/crop-sessions` | `G01-SESSIONS-LIST-V1` | 200 | active sessions with stage and journey | empty session state, no fabricated crop |
| 7 | `SCR-C01` | `POST /api/v2/units/unit-open-field-01/pre-planting/records` | `G06-PREPLANT-PERSIST-V1` | 201 | one persisted record + suitability verdict | `422` → field pointers; `409` → duplicate record |
| 8 | `SCR-C03` | `POST /api/v2/units/unit-open-field-01/irrigation/intent` | `G02-PUMP-INTENT-V1` | **403** | control shown disabled with the refusal reason | never retried; no intent id |
| 9 | `SCR-C03` | `POST /api/v2/units/unit-open-field-01/ventilation/a/intent` | `G02-VENT-INTENT-V1` | **403** | ventilation absent for open field | not offered at all in the UI |
| 10 | — | `GET /mock/scenario/state` | mock control | 200 | final synthetic state | — |

Persist request (executed):

```json
{"crop_session_id": "cs-lettuce-2026a", "selected_crop_id": "lettuce",
 "evaluation": {"evaluated_at_utc": "2026-12-12T08:55:00Z", "evaluation_reference": "eval-0001"},
 "soil": {"ph": 6.1, "nitrogen_mg_kg": 42.0, "phosphorus_mg_kg": 18.5, "potassium_mg_kg": 210.0,
          "moisture_pct": 22.0, "temperature_c": 24.0},
 "site": {"latitude": 30.1, "longitude": 31.2, "altitude_m": 20.0},
 "season": {"season_id": "winter-2026", "started_at_utc": "2026-12-01T00:00:00Z"}}
```

Response `201` (`data` excerpt): `record.record_id = "rec-0001"`, `suitability.verdict = "CONDITIONALLY_SUITABLE"`, `suitability.advisory_only = true`, `limiting_factors[]` with `factor_code`/`severity`.

Sequence rules: persistence is the only side effect. The evaluation is advisory (`advisory_only: true`) and must be labelled that way. The refusal at step 8 is a **product rule**, not a transient error: pre-planting never actuates.

Current-route counterpart: none for persistence; the current equivalents are the advisory reads `ep_v1_pre_planting_evaluate_post`, `ep_v1_workflow_plan_get`, `ep_v1_profiles_crops_get`.

## 4. Journey J2 — open field, pre-planting, ranked alternatives

Screens: `SCR-A01` → `SCR-B01` → `SCR-B02` → `SCR-B06` → `SCR-C02` → `SCR-C03`. Same calls as J1 except step 6 stays on `SCR-C02` (ranked list) and no crop-specific profile read is needed. The persist request carries ≥2 ranked alternatives and the UI asserts deterministic ranks and 0–100 coverage-adjusted scores.

| # | Screen | Call | Contract | Status |
|---|---|---|---|---|
| 1–6 | `SCR-A01`,`SCR-B01`,`SCR-B02`,`SCR-B06` | as J1 steps 1–6 | `G01-*` | 200 |
| 7 | `SCR-C02` | `POST /api/v2/units/unit-open-field-01/pre-planting/records` | `G06-PREPLANT-PERSIST-V1` | 201 |
| 8 | `SCR-C03` | `POST /api/v2/units/unit-open-field-01/irrigation/intent` | `G02-PUMP-INTENT-V1` | **403** |
| 9 | — | `GET /mock/scenario/state` | mock control | 200 |

Ranking is a backend responsibility: `client_side_crop_ranking` is explicitly listed as unavailable. The client renders the order it received, with the score's unit (`0…100`) and the coverage caveat, and never re-sorts.

## 5. Journey J3 — open field, existing cultivation

Screens: `SCR-A01` → `SCR-B01` → `SCR-B02` → `SCR-B04` → `SCR-D01` → `SCR-D03` → `SCR-D04` → `SCR-E01` → `SCR-G01` → `SCR-G02` → `SCR-G03` → `SCR-H02`. This is the R3 monitoring journey: telemetry, scheduler, alerts, an irrigation intent that progresses through five stages, a refused stop, a refused ventilation and final scheduler status.

| # | Screen | Call | Contract | Status | Presentation |
|---|---|---|---|---|---|
| 1–6 | bootstrap/scope | as J1 steps 1–6 | `G01-*` | 200 | session, farm, unit, session context |
| 7 | `SCR-D03` | `GET /api/v2/units/unit-open-field-01/readings/history?feature_key=Tair&sensor_id=sen-bme280-01` | `G02-TELEMETRY-HISTORY-V1` | 200 | series with per-point `quality` (`OK`/`MISSING`/`UNCERTAIN`), `null` values kept as gaps |
| 8 | `SCR-D04` | `GET /api/v2/units/unit-open-field-01/scheduler/jobs` | `G02-SCHEDULER-JOBS-V1` | 200 | jobs and states |
| 9 | `SCR-H02` | `GET /api/v2/units/unit-open-field-01/alerts` | `G04-ALERTS-LIST-V1` | 200 | alerts with severity/status |
| 10 | `SCR-E01` | `POST /api/v2/units/unit-open-field-01/irrigation/intent` | `G02-PUMP-INTENT-V1` | **202** | intent `int-0001`, stage `REQUESTED`, `authorized_volume` measurement only |
| 11–16 | `SCR-E02` | mock lifecycle advance ×4 + two reads | mock control | 200 | stage moves `AUTHORIZED`→`DISPATCHED`→`ACKNOWLEDGED`→`CONFIRMED`; the contract never reports a delivered quantity, only the stage and the authorization |
| 17 | `SCR-E03` | `GET /api/v2/units/unit-open-field-01/readings/history` | `G02-TELEMETRY-HISTORY-V1` | 200 | post-irrigation readings |
| 18 | `SCR-E02` | `POST /api/v2/units/unit-open-field-01/irrigation/stop` | `G02-PUMP-STOP-V1` | **409** | stop refused because the intent is terminal; nothing is cancelled |
| 19 | `SCR-F01` | `POST /api/v2/units/unit-open-field-01/ventilation/a/intent` | `G02-VENT-INTENT-V1` | **403** | open field has no windows |
| 20 | `SCR-H01` | `GET /api/v2/units/unit-open-field-01/automation/status` | `G02-AUTOMATION-STATUS-V1` | 200 | `scheduler.state = RUNNING`, `execution_authority = BACKEND_ONLY`, `client_direct_actuation_permitted = false` |

Intent request (executed):

```json
{"crop_session_id": "cs-lettuce-2026a", "trigger": "MANUAL", "requested_volume_ml": 1500,
 "reason_code": "OPERATOR_REQUEST", "note": null}
```

`202` response, `data.intent` in full:

```json
{"intent_id": "int-0001", "crop_session_id": "cs-lettuce-2026a",
 "lifecycle": {"stage": "REQUESTED",
               "timestamps": {"requested_at_utc": "2026-12-12T09:00:00Z",
                              "authorized_at_utc": null, "dispatched_at_utc": null,
                              "acknowledged_at_utc": null, "confirmed_at_utc": null,
                              "failed_at_utc": null, "cancelled_at_utc": null}},
 "expires_at_utc": "2026-12-12T09:15:00Z", "trigger": "MANUAL",
 "authorized_volume": {"value": 1500.0, "unit": "mL", "unit_status": "DOCUMENTED",
                       "state": "KNOWN", "reason_code": null,
                       "observed_at_utc": "2026-12-12T09:01:00Z"},
 "failure_code": null, "execution_authority": "BACKEND_ONLY",
 "client_direct_actuation_permitted": false}
```

Three hard rules for this journey: a `202` is not a delivery; `authorized_volume` is an authorization, not a measurement of water that reached the soil, and the contract exposes **no** delivered quantity at any stage; the mock's scenario-only operation record (`/mock/scenario/operations/int-0001`) is the only place that carries `reserved_ml`/`delivered_ml`/`uncertain_ml`, and those are diagnostics, not contract fields. The stop refusal is a *correct* outcome and must be shown as "already finished", not as a network error. Requested but unpersisted quantities stay `null` with `state: UNKNOWN` — never `0`.

## 6. Journey J4 — greenhouse, pre-planting, selected crop

Screens: `SCR-A01` → `SCR-B01` → `SCR-B02` → `SCR-B05` → `SCR-B06` → `SCR-C01` → `SCR-C03`. Context: `unit-greenhouse-01`, `cs-tomato-2026a`.

| # | Screen | Call | Contract | Status | Presentation |
|---|---|---|---|---|---|
| 1–6 | bootstrap | as J1 steps 1–6 against the greenhouse unit | `G01-*` | 200 | greenhouse unit selected |
| 7 | `SCR-C01` | `POST /api/v2/units/unit-greenhouse-01/pre-planting/records` | `G06-PREPLANT-PERSIST-V1` | 201 | persisted record, verdict, limiting factors |
| 8 | `SCR-G01` | `POST /api/v2/units/unit-greenhouse-01/camera/capture` | `G03-CAMERA-CAPTURE-V1` | 200 | capture `cap-0001`, `status: REQUESTED`, framing guidance |
| 9 | `SCR-G02` | mock lifecycle advance (`cap-0001`) | mock control | 200 | `CAPTURED` |
| 10 | `SCR-C03` | `POST /api/v2/units/unit-greenhouse-01/irrigation/intent` | `G02-PUMP-INTENT-V1` | **403** | no control before an active cultivation |
| 11 | `SCR-C03` | `POST /api/v2/units/unit-greenhouse-01/ventilation/a/intent` | `G02-VENT-INTENT-V1` | **403** | same |
| 12 | — | `GET /mock/scenario/state` | mock control | 200 | no operation records were created |

Capture request/response (executed):

```json
{"crop_session_id": "cs-tomato-2026a", "crop_id": "tomato", "device_id": "dev-esp32-01"}
```

```json
{"capture": {"capture_id": "cap-0001", "crop_session_id": "cs-tomato-2026a",
             "crop_id": "tomato", "status": "REQUESTED",
             "requested_at_utc": "2026-12-12T09:00:00Z", "captured_at_utc": null,
             "expires_at_utc": "2026-12-12T09:15:00Z", "failure_code": null,
             "blocked_reason_code": null, "receipt_id": null},
 "guidance": {"crop_id": "tomato", "recommended_short_side_px": 1024,
              "recommendation_only": true, "formats": ["jpg", "jpeg", "png"]}}
```

`recommendation_only: true` is part of the payload: framing guidance is a hint, not a validation rule enforced by the client.

## 7. Journey J5 — greenhouse, pre-planting, ranked alternatives

Screens: `SCR-A01` → `SCR-B01` → `SCR-B02` → `SCR-B06` → `SCR-C02` → `SCR-C03`.

| # | Screen | Call | Contract | Status | Presentation |
|---|---|---|---|---|---|
| 1–6 | bootstrap | greenhouse unit | `G01-*` | 200 | ranked stage |
| 7 | `SCR-C02` | `POST …/pre-planting/records` | `G06-PREPLANT-PERSIST-V1` | 201 | ranked alternatives persisted |
| 8 | `SCR-G01` | `POST …/camera/capture` | `G03-CAMERA-CAPTURE-V1` | 200 | capture requested |
| 9 | `SCR-G02` | mock advance (`cap-0001`) | mock control | 200 | `CAPTURED` |
| 10 | `SCR-G03` | `POST …/disease/uploads` | `G03-IMAGE-UPLOAD-V1` | 201 | receipt `rcp-0001`, `diagnosis_status: NOT_DIAGNOSED_RECEIPT_ONLY`, `inference_job_id: null` |
| 11–12 | `SCR-G03` | mock advance ×2 (`job-0001`) | mock control | 200 | job `SUCCEEDED`, prediction `INCONCLUSIVE` |
| 13 | `SCR-G04` | `GET …/disease/jobs/job-0001` | `G03-DISEASE-JOB-V1` | 200 | abstained diagnosis: no label, no confidence, no prescription |
| 14 | `SCR-C03` | `POST …/irrigation/intent` | `G02-PUMP-INTENT-V1` | **403** | refused |
| 15 | — | `GET /mock/scenario/state` | mock control | 200 | final state |

Upload request/response (executed):

```json
{"capture_id": "cap-0001", "crop_session_id": "cs-tomato-2026a", "crop_id": "tomato",
 "content_type": "image/jpeg", "content_length_bytes": 245760,
 "sha256": "3a7bd3e2360a3d29eea436fcfb7e44c735d117c42d1c1835420b6b9942dd4f1b"}
```

```json
{"upload": {"receipt_id": "rcp-0001", "capture_id": "cap-0001",
            "crop_session_id": "cs-tomato-2026a", "crop_id": "tomato",
            "received_at_utc": "2026-12-12T09:00:00Z", "content_type": "image/jpeg",
            "content_length_bytes": 245760,
            "sha256": "3a7bd3e2360a3d29eea436fcfb7e44c735d117c42d1c1835420b6b9942dd4f1b",
            "diagnosis_status": "NOT_DIAGNOSED_RECEIPT_ONLY", "inference_job_id": null,
            "integrity": {"state": "KNOWN", "reason_code": null}}}
```

The receipt has **no** job id by contract. A client must not wait for one, must not read a diagnosis from the receipt, and must not treat `NOT_DIAGNOSED_RECEIPT_ONLY` as an error.

## 8. Journey J6 — greenhouse, existing cultivation

Screens: the full greenhouse flow, 25 screens from `SCR-A01` to `SCR-I01`, including irrigation accounting, independent window A/B, capture→receipt→inference, alerts, pause/recovery and reporting. 41 steps, the longest journey.

| # | Screen | Call | Contract | Status | Presentation |
|---|---|---|---|---|---|
| 1–6 | bootstrap | greenhouse unit, `cs-tomato-2026a` | `G01-*` | 200 | context |
| 7 | `SCR-H01` | `GET …/automation/status` | `G02-AUTOMATION-STATUS-V1` | 200 | scheduler RUNNING, backend authority |
| 8 | `SCR-D04` | `GET …/scheduler/jobs` | `G02-SCHEDULER-JOBS-V1` | 200 | scheduled jobs |
| 9–13 | `SCR-E01`,`SCR-E02` | `POST …/irrigation/intent` then four advances | `G02-PUMP-INTENT-V1` | 202 | five distinct stages; the contract reports the authorization, never a delivered volume |
| 14 | `SCR-F01` | `POST …/ventilation/a/intent` `{"target":"OPEN",…}` | `G02-VENT-INTENT-V1` | 200 | window A intent `int-win-a` |
| 15 | `SCR-F02` | `POST …/ventilation/b/intent` `{"target":"CLOSED",…}` | `G02-VENT-INTENT-V1` | 200 | window B intent `int-win-b` |
| 16–19 | `SCR-F01` | four advances on `int-win-a` | mock control | 200 | A reaches `CONFIRMED` |
| 20–22 | `SCR-F02` | three advances on `int-win-b` | mock control | 200 | B reaches `FAILED` |
| 23–24 | `SCR-F01`,`SCR-F02` | reads of each window record | mock control | 200 | A `CONFIRMED`, B `FAILED`, water `NOT_APPLICABLE` for both — independent |
| 25–26 | `SCR-G01` | capture + advance | `G03-CAMERA-CAPTURE-V1` | 200 | `cap-0001` captured |
| 27–30 | `SCR-G03`,`SCR-G04` | upload, two advances, job read | `G03-IMAGE-UPLOAD-V1`, `G03-DISEASE-JOB-V1` | 201/200 | receipt then a classified job with `model_status = DEVELOPMENT_ONLY_EXTERNAL_VALIDATION_PENDING`, no prescription |
| 31 | `SCR-H02` | `GET …/alerts` | `G04-ALERTS-LIST-V1` | 200 | alert list |
| 32 | `SCR-H02` | `POST /api/v2/alerts/alt-0002/acknowledge` `{"note": null}` | `G04-ALERTS-ACK-V1` | 200 | `ACKNOWLEDGED` |
| 33 | `SCR-H02` | `POST /api/v2/alerts/alt-0002/resolve` `{"resolution_code":"FIXED","note":null}` | `G04-ALERTS-RESOLVE-V1` | 200 | `RESOLVED` |
| 34 | `SCR-H02` | second resolve | `G04-ALERTS-RESOLVE-V1` | **409** | conflict shown as "already resolved" |
| 35 | `SCR-H01` | `POST …/automation/pause` `{"reason_code":"MAINTENANCE","duration_seconds":3600,"note":null}` | `G02-AUTOMATION-PAUSE-V1` | 200 | scheduler `PAUSED`, `paused_until_utc` |
| 36 | `SCR-H01` | `GET …/automation/status` | `G02-AUTOMATION-STATUS-V1` | 200 | still paused |
| 37 | `SCR-H01` | mock resume event (`int-pause-0001`) | mock control | 200 | recovery is observed, not assumed |
| 38 | `SCR-H01` | `GET …/automation/status` | `G02-AUTOMATION-STATUS-V1` | 200 | `RUNNING` again |
| 39 | `SCR-I01` | `PUT /api/v2/users/me/notification-preferences` | `G04-NOTIF-PREFS-V1` | 200 | preferences echoed |
| 40 | `SCR-I02` | `GET …/reports?period_start_utc=…&period_end_utc=…` | `G01-REPORTS-EXPORT-V1` | 200 | report sections; readiness only |
| 41 | — | `GET /mock/scenario/state` | mock control | 200 | final state |

Window intent body and authority (executed):

```json
{"target": "OPEN", "reason_code": "OPERATOR_REQUEST",
 "crop_session_id": "cs-tomato-2026a", "note": null}
```

Automation status (executed, full body):

```json
{"scheduler": {"state": "RUNNING", "reason_code": null,
               "updated_at_utc": "2026-12-12T09:00:00Z", "paused_until_utc": null},
 "execution_authority": "BACKEND_ONLY", "client_direct_actuation_permitted": false}
```

`client_direct_actuation_permitted: false` is not optional decoration: no Flutter code path may open a valve, pump or window directly, ever.

## 9. Fifteen practical integration sequences

Each is a set of calls the application performs outside a single journey. Same rules apply: reads may be retried, mutations carry idempotency keys, and nothing is queued offline.

| # | Flow | Ordered calls | Notes |
|---|---|---|---|
| S1 | Bootstrap and capability presentation | `GET /mock/health` (mock only) → `current:ep_v1_health_get` → `current:ep_v1_integration_status_get` → `G01-AUTH-LOGIN-V1` (if a session exists, `G01-AUTH-REFRESH-V1`) | Show the active profile banner first; `actuation_enabled:false` and `esp32_connected:false` are current facts and must be displayed as such |
| S2 | Authentication and session state | `G01-AUTH-LOGIN-V1` → `G01-MEMBERSHIPS-V1` → on expiry `G01-AUTH-REFRESH-V1` → on sign-out `G01-AUTH-LOGOUT-V1` (`{"auth_session_id": "ses-0001", "revoke_all_sessions": false}`) | One in-flight refresh; tokens only in secure storage |
| S3 | Farm, unit and crop-session context | `G01-FARMS-LIST-V1` → `G01-UNITS-LIST-V1` (`?environment=`) → `G01-SESSIONS-LIST-V1` → `G01-DEVICES-LIST-V1` | Scope switch clears the read cache; open field and greenhouse never share a session list |
| S4 | Crop catalogue and compatibility | `current:ep_v1_profiles_crops_get` → `current:ep_v1_profiles_crops_by_id_get` → `GET /api/v1/guidance/coverage` | Current reads only; `crops[].enabled` is a backend flag, not a client preference |
| S5 | Pre-planting evaluation | `current:ep_v1_workflow_plan_get` → `current:ep_v1_pre_planting_evaluate_post` → `current:ep_v1_workflow_evaluate_post` | Advisory only; 422 `extra_forbidden` is the only observed current failure and must not be interpreted as success |
| S6 | Pre-planting persistence | `G06-PREPLANT-PERSIST-V1` (201) | Proposed only; the current backend has no persistence route |
| S7 | Existing-cultivation monitoring | `G02-TELEMETRY-HISTORY-V1` → `G02-SCHEDULER-JOBS-V1` → `G04-ALERTS-LIST-V1` → `G02-AUTOMATION-STATUS-V1` → `current:ep_v1_workflow_monitor_post` | Current monitoring advisory plus proposed reads; missing sensors render gaps, not zeros |
| S8 | Irrigation intent and accounting | `G02-PUMP-INTENT-V1` (202) → poll `G02-AUTOMATION-STATUS-V1`/operation read → `G02-PUMP-STOP-V1` only while non-terminal | `authorized_volume` is an authorization, not delivery; `UNKNOWN` after failure/expiry; no optimistic confirmation |
| S9 | Independent greenhouse windows A/B | `G02-VENT-INTENT-V1` twice (window `a`, window `b`) → two independent read/poll loops | One controller per window; a confirmed A never renders B as confirmed |
| S10 | Camera capture | `G03-CAMERA-CAPTURE-V1` (200, `REQUESTED`) → `G03-CAMERA-CAPTURE-STATUS-V1` until `CAPTURED`/`FAILED`/expired | `recommended_short_side_px` and framing are recommendations |
| S11 | Image receipt and upload | `G03-IMAGE-UPLOAD-V1` (201) → show `NOT_DIAGNOSED_RECEIPT_ONLY` | No job id in the receipt; integrity block states known/unknown |
| S12 | Independent disease inference | `G03-DISEASE-JOB-V1` polling → `SUCCEEDED` with label or `INCONCLUSIVE` | Classified results carry `model_status`; never show a prescription or a confidence the payload omits |
| S13 | Alerts and notifications | `G04-ALERTS-LIST-V1` → `G04-ALERTS-ACK-V1` → `G04-ALERTS-RESOLVE-V1` (409 when terminal) → `G04-NOTIF-PREFS-V1` | Acknowledge and resolve are separate transitions with separate bodies |
| S14 | Scheduling and automation | `G02-SCHEDULER-JOBS-V1` → `G02-AUTOMATION-PAUSE-V1` → `G02-AUTOMATION-STATUS-V1` → resume observed → status again | Pause reports only `PAUSED`; recovery is confirmed by a later status read |
| S15 | History, reporting, settings, diagnostics | `G02-TELEMETRY-HISTORY-V1` → `G01-IMAGE-HISTORY-V1` → `G01-REPORTS-EXPORT-V1` (required period) → `G04-NOTIF-PREFS-V1` → `G05-COMPONENTS-ROLLOUT-V1` (authorized operators only, 403 otherwise) | Telemetry requires `feature_key` and `sensor_id`; reports require `period_start_utc`/`period_end_utc`; locale/theme live in local preferences, not the backend |

Refusal evidence for the flows above (`evidence/cp02b-r3/integration-examples.json`, `supplementary_examples`): `SUP-01` unauthenticated read → `401 UNAUTHENTICATED`; `SUP-02` rotated credential → `401 INVALID_CREDENTIALS`; `SUP-10` farmer role on rollout → `403 UNAUTHORIZED_SCOPE`; `SUP-11` unknown capture → `404 RESOURCE_NOT_FOUND`; `SUP-12` incomplete pre-planting body → `422 INVALID_INPUT` with `/body/season` pointers.

## 10. Current-versus-proposed availability, per sequence

| Sequence | Today (pinned backend) | Proposed (mock only) | What the screen shows without the proposal |
|---|---|---|---|
| S1 | health, integration status | — | full |
| S2 | none | login/logout/refresh/memberships | dedicated "session unavailable" state; no anonymous mode beyond bootstrap reads |
| S3 | `profiles/crops`, `workflow/plan` | farms, units, sessions, devices | farm/unit selectors disabled with reason |
| S4 | crops, guidance coverage | — | full |
| S5 | plan, pre-planting evaluate, workflow evaluate | — | full (advisory) |
| S6 | — | pre-planting persistence | persist button hidden, "not available yet" |
| S7 | workflow monitor, readings ingest | telemetry history, scheduler, alerts, automation status | partial: advisory panel only |
| S8 | — | irrigation intent/stop | control disabled, explained |
| S9 | — | ventilation A/B intents | controls hidden |
| S10 | — | camera capture | capture unavailable |
| S11 | `disease/predict` (advisory) | receipt/upload | unavailable |
| S12 | `disease/predict` | inference job | unavailable |
| S13 | — | alerts | unavailable |
| S14 | — | scheduler jobs, pause, status | unavailable |
| S15 | — | telemetry history, image history, reports, preferences, rollout | unavailable, except diagnostics for authorized operators in the mock |

## 11. Rules that apply to every sequence

1. Never issue a mutation to populate a read-only screen. Reads are reads; `POST /api/v1/workflow/evaluate` is an evaluation, not a data fetch, and it is advisory.
2. Never invent a missing current API. If the pinned backend has no route for a need, the need appears as a proposed contract or as an unavailable state.
3. Never convert `202` into success, `null` into zero, `NOT_DIAGNOSED_RECEIPT_ONLY` into a diagnosis, or a `403` product rule into a retry.
4. Never hide a refusal: every refusal in this document is a required observable outcome that the UI must express.
5. Scenario-only mock surfaces (`/mock/scenario/*`) never appear in the application's transport layer except behind the mock profile, and are never described to users as backend features.
6. Never bind the mock's scenario-only `reserved_ml`/`delivered_ml`/`uncertain_ml` as if a backend returned them; they exist to exercise the lifecycle, not to define a DTO.
7. Live dependency: an approved endpoint, contract version, auth scheme and scope must arrive together from General Central before any sequence above leaves the mock.
