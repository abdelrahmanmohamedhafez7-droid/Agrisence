# Proposed future contracts (CP02B-R1B) — PROPOSED_MOCK_ONLY

Checkpoint `P2_CP02B_R1B_PROPOSED_SCHEMA_PACKAGE`. Contract version `1.0.0`. Schema namespace `urn:agrisense:p2:proposed`.

These 27 contracts are **proposals**. None of them is implemented in the pinned backend, none is approved for production, and no runtime verification of any kind was performed for this package. The package exists so that General Central can review typed shapes, failure behaviour and safety boundaries before any implementation is authorized.

## What this package is not

- Not a live OpenAPI document and not a replacement for `contracts/openapi-current.json`.
- Not an authorization, tenancy, session or security claim. The mock tokens and identifiers are synthetic strings that carry no authority.
- Not a claim that the pinned backend exposes any `/api/v2/` path.
- Not observed data. Every fixture under `fixtures/proposed/` is synthetic and is segregated from `fixtures/current/`.

## Layout

| Path | Content |
|---|---|
| `schemas/proposed/common/` | 14 shared schemas (identity, scope, timestamps, unknown/unavailable, correlation, version block, error envelope, pagination, localized text, crop reference, measurement, control lifecycle, alert item, fixture envelope) |
| `schemas/proposed/<CONTRACT_ID>/` | 114 contract schemas: `request` or `no-body`, `success`, `pending` (asynchronous contracts only), `failure`, `unavailable` |
| `fixtures/proposed/` | 263 synthetic fixtures across 27 contracts |
| `contracts/proposed/contract-index.json` | Machine-readable index: contracts, schemas, fixtures, field ownership |
| `contracts/proposed/FIELD_REQUIREMENTS.{json,md}` | The 61 proposed field requirements, now typed and owned |

Every `$id` is a URN and every `$ref` resolves inside this package through a local registry; no network resolution is required.

## Contract summary

| Contract | Method | Path | Scope | Auth | Idempotent | Success | Pending | Screens |
|---|---|---|---|---|---|---|---|---|
| `G01-AUTH-LOGIN-V1` | POST | `/api/v2/auth/login` | USER | no | yes | 200 | — | SCR-A04 |
| `G01-AUTH-LOGOUT-V1` | POST | `/api/v2/auth/logout` | USER | yes | yes | 200 | — | SCR-A04 |
| `G01-AUTH-REFRESH-V1` | POST | `/api/v2/auth/refresh` | USER | no | yes | 200 | — | SCR-A04 |
| `G01-MEMBERSHIPS-V1` | GET | `/api/v2/auth/memberships` | USER | yes | no | 200 | — | SCR-A05 |
| `G01-FARMS-LIST-V1` | GET | `/api/v2/farms` | USER | yes | no | 200 | — | SCR-B01 |
| `G01-UNITS-LIST-V1` | GET | `/api/v2/farms/{farm_id}/units` | FARM | yes | no | 200 | — | SCR-B02 |
| `G01-DEVICES-LIST-V1` | GET | `/api/v2/units/{unit_id}/devices` | UNIT | yes | no | 200 | — | SCR-B03 |
| `G01-SESSIONS-LIST-V1` | GET | `/api/v2/units/{unit_id}/crop-sessions` | UNIT | yes | no | 200 | — | SCR-B04, SCR-D01, SCR-D02 |
| `G01-IMAGE-HISTORY-V1` | GET | `/api/v2/units/{unit_id}/disease-images` | UNIT | yes | no | 200 | — | SCR-G04 |
| `G01-REPORTS-EXPORT-V1` | GET | `/api/v2/units/{unit_id}/reports` | UNIT | yes | no | 200 | 202 | SCR-I01 |
| `G02-AUTOMATION-STATUS-V1` | GET | `/api/v2/units/{unit_id}/automation/status` | UNIT | yes | no | 200 | — | SCR-H01 |
| `G02-SCHEDULER-JOBS-V1` | GET | `/api/v2/units/{unit_id}/scheduler/jobs` | UNIT | yes | no | 200 | — | SCR-H01 |
| `G02-AUTOMATION-PAUSE-V1` | POST | `/api/v2/units/{unit_id}/automation/pause` | UNIT | yes | yes | 200 | — | SCR-H01 |
| `G02-PUMP-INTENT-V1` | POST | `/api/v2/units/{unit_id}/irrigation/intent` | UNIT | yes | yes | 200 | 202 | SCR-E04 |
| `G02-PUMP-STOP-V1` | POST | `/api/v2/units/{unit_id}/irrigation/stop` | UNIT | yes | yes | 200 | — | SCR-E04 |
| `G02-VENT-INTENT-V1` | POST | `/api/v2/units/{unit_id}/ventilation/{window_id}/intent` | WINDOW | yes | yes | 200 | 202 | SCR-F02, SCR-F03 |
| `G02-TELEMETRY-HISTORY-V1` | GET | `/api/v2/units/{unit_id}/readings/history` | UNIT | yes | no | 200 | — | SCR-D04 |
| `G03-CAMERA-CAPTURE-V1` | POST | `/api/v2/units/{unit_id}/camera/capture` | UNIT | yes | yes | 200 | 202 | SCR-G01 |
| `G03-CAMERA-CAPTURE-STATUS-V1` | GET | `/api/v2/units/{unit_id}/camera/captures/{capture_id}` | UNIT | yes | no | 200 | 200 | SCR-G01 |
| `G03-IMAGE-UPLOAD-V1` | POST | `/api/v2/units/{unit_id}/disease/uploads` | UNIT | yes | yes | 201 | — | SCR-G02 |
| `G03-DISEASE-JOB-V1` | GET | `/api/v2/units/{unit_id}/disease/jobs/{job_id}` | UNIT | yes | no | 200 | 200 | SCR-G03 |
| `G04-ALERTS-LIST-V1` | GET | `/api/v2/units/{unit_id}/alerts` | UNIT | yes | no | 200 | — | SCR-H02, SCR-D01, SCR-D02 |
| `G04-ALERTS-ACK-V1` | POST | `/api/v2/alerts/{alert_id}/acknowledge` | UNIT | yes | yes | 200 | — | SCR-H02 |
| `G04-ALERTS-RESOLVE-V1` | POST | `/api/v2/alerts/{alert_id}/resolve` | UNIT | yes | yes | 200 | — | SCR-H02 |
| `G04-NOTIF-PREFS-V1` | PUT | `/api/v2/users/me/notification-preferences` | USER | yes | yes | 200 | — | SCR-H03 |
| `G05-COMPONENTS-ROLLOUT-V1` | GET | `/api/v2/admin/components/versions` | ADMIN | yes | no | 200 | — | SCR-I06 |
| `G06-PREPLANT-PERSIST-V1` | POST | `/api/v2/units/{unit_id}/pre-planting/records` | UNIT | yes | yes | 201 | — | SCR-C01, SCR-C02 |

## G01 — Identity, scope and scoped records

### G01-AUTH-LOGIN-V1 — Sign in and establish a proposed session

POST `/api/v2/auth/login` · scope USER · unauthenticated · idempotent

Proposed sign-in. Establishes a session whose status and expiry are explicit; no current backend route implements it.

- Roles: none (no session required)
- Failure codes: INVALID_INPUT, INVALID_CREDENTIALS, UNSUPPORTED_CAPABILITY, DUPLICATE_OPERATION
- Dependency-unavailable codes: PROVIDER_DEGRADED, SERVICE_UNAVAILABLE
- Declared dependencies: none
- Capability explicitly not supported: `federated_sso_login`
- Safety invariants:
  - No current backend authentication exists; this proposal is not an authorization claim.
  - Mock tokens are synthetic strings and carry no authority.
- Schemas: `request`, `success`, `failure`, `unavailable`
- Fixtures: 8 (failure 4, success 2, unavailable 2)

### G01-AUTH-LOGOUT-V1 — Sign out of a proposed session

POST `/api/v2/auth/logout` · scope USER · authenticated · idempotent

Proposed sign-out. The session becomes SIGNED_OUT and has no expiry afterwards.

- Roles: OWNER, MANAGER, OPERATOR, VIEWER
- Failure codes: INVALID_INPUT, UNAUTHENTICATED, UNAUTHORIZED_SCOPE, RESOURCE_NOT_FOUND, UNSUPPORTED_CAPABILITY, DUPLICATE_OPERATION
- Dependency-unavailable codes: PROVIDER_DEGRADED, SERVICE_UNAVAILABLE
- Declared dependencies: none
- Capability explicitly not supported: `device_wide_session_revocation`
- Safety invariants:
  - Sign-out never deletes scoped farm data on the device; the client clears its scoped cache separately.
- Schemas: `request`, `success`, `failure`, `unavailable`
- Fixtures: 10 (failure 6, success 2, unavailable 2)

### G01-AUTH-REFRESH-V1 — Refresh a proposed session

POST `/api/v2/auth/refresh` · scope USER · unauthenticated · idempotent

Proposed token refresh. Returns the same session block as sign-in with a new expiry.

- Roles: none (no session required)
- Failure codes: INVALID_INPUT, SESSION_EXPIRED, UNSUPPORTED_CAPABILITY, CONFLICT, DUPLICATE_OPERATION
- Dependency-unavailable codes: PROVIDER_DEGRADED, SERVICE_UNAVAILABLE
- Declared dependencies: none
- Capability explicitly not supported: `silent_session_extension`
- Safety invariants:
  - A refresh never silently extends a session that the backend has already expired.
- Schemas: `request`, `success`, `failure`, `unavailable`
- Fixtures: 9 (failure 5, success 2, unavailable 2)

### G01-MEMBERSHIPS-V1 — List proposed farm memberships

GET `/api/v2/auth/memberships` · scope USER · authenticated

Proposed memberships of the signed-in user. Roles are wire enums and are never translated.

- Roles: OWNER, MANAGER, OPERATOR, VIEWER
- Failure codes: INVALID_INPUT, UNAUTHENTICATED, UNAUTHORIZED_SCOPE, UNSUPPORTED_CAPABILITY
- Dependency-unavailable codes: PROVIDER_DEGRADED, SERVICE_UNAVAILABLE
- Declared dependencies: none
- Capability explicitly not supported: `cross_organization_membership_search`
- Safety invariants:
  - Membership is a proposed authorization input; the pinned backend has no membership enforcement.
- Schemas: `no-body`, `success`, `failure`, `unavailable`
- Fixtures: 8 (failure 4, success 2, unavailable 2)

### G01-FARMS-LIST-V1 — List proposed farms

GET `/api/v2/farms` · scope USER · authenticated

Proposed farm list with the timezone used for local rendering of UTC timestamps.

- Roles: OWNER, MANAGER, OPERATOR, VIEWER
- Failure codes: INVALID_INPUT, UNAUTHENTICATED, UNAUTHORIZED_SCOPE, UNSUPPORTED_CAPABILITY
- Dependency-unavailable codes: PROVIDER_DEGRADED, SERVICE_UNAVAILABLE
- Declared dependencies: none
- Capability explicitly not supported: `unscoped_farm_directory`
- Safety invariants:
  - Farm scope is a partition, never a tenant authorization claim.
- Schemas: `no-body`, `success`, `failure`, `unavailable`
- Fixtures: 8 (failure 4, success 2, unavailable 2)

### G01-UNITS-LIST-V1 — List proposed units of a farm

GET `/api/v2/farms/{farm_id}/units` · scope FARM · authenticated

Proposed plot and greenhouse units of one farm. The environment is explicit and drives journey boundaries.

- Roles: OWNER, MANAGER, OPERATOR, VIEWER
- Failure codes: INVALID_INPUT, UNAUTHENTICATED, UNAUTHORIZED_SCOPE, RESOURCE_NOT_FOUND, UNSUPPORTED_CAPABILITY
- Dependency-unavailable codes: PROVIDER_DEGRADED, SERVICE_UNAVAILABLE
- Declared dependencies: none
- Capability explicitly not supported: `unit_geometry_export`
- Safety invariants:
  - Open-field units never expose greenhouse ventilation in any downstream contract.
- Schemas: `no-body`, `success`, `failure`, `unavailable`
- Fixtures: 9 (failure 5, success 2, unavailable 2)

### G01-DEVICES-LIST-V1 — List proposed device and sensor context of a unit

GET `/api/v2/units/{unit_id}/devices` · scope UNIT · authenticated

Proposed sensor registry and unit-to-sensor mapping. Roles are proposed classifications, not hardware models.

- Roles: OWNER, MANAGER, OPERATOR, VIEWER
- Failure codes: INVALID_INPUT, UNAUTHENTICATED, UNAUTHORIZED_SCOPE, RESOURCE_NOT_FOUND, UNSUPPORTED_CAPABILITY
- Dependency-unavailable codes: PROVIDER_DEGRADED, SERVICE_UNAVAILABLE
- Declared dependencies: none
- Capability explicitly not supported: `direct_device_diagnostics`
- Safety invariants:
  - The client never talks to devices directly; this contract is a read-only context view.
- Schemas: `no-body`, `success`, `failure`, `unavailable`
- Fixtures: 9 (failure 5, success 2, unavailable 2)

### G01-SESSIONS-LIST-V1 — List proposed crop sessions with their latest monitoring snapshot

GET `/api/v2/units/{unit_id}/crop-sessions` · scope UNIT · authenticated

Proposed crop-session list. Each session embeds the latest read-only snapshot (weather, indoor sensors, climate forecast and independent Rule 3/4/5 cards) so a dashboard needs one scoped read. The snapshot never authorizes actuation.

- Roles: OWNER, MANAGER, OPERATOR, VIEWER
- Failure codes: INVALID_INPUT, UNAUTHENTICATED, UNAUTHORIZED_SCOPE, RESOURCE_NOT_FOUND, UNSUPPORTED_CAPABILITY
- Dependency-unavailable codes: PROVIDER_DEGRADED, SERVICE_UNAVAILABLE
- Declared dependencies: weather_provider, climate_model, rule_engine
- Capability explicitly not supported: `live_stream_subscription`
- Safety invariants:
  - Rule 3, Rule 4 and Rule 5 are independent cards; one unavailable branch never hides another.
  - Open-field sessions never expose greenhouse ventilation, indoor sensors or the climate forecast.
  - The snapshot is advisory; it never authorizes a pump or vent command.
- Schemas: `no-body`, `success`, `failure`, `unavailable`
- Fixtures: 9 (failure 5, success 2, unavailable 2)

### G01-IMAGE-HISTORY-V1 — List proposed disease image history

GET `/api/v2/units/{unit_id}/disease-images` · scope UNIT · authenticated

Proposed access-controlled image history. Receipt and inference are distinct states and never collapse.

- Roles: OWNER, MANAGER, OPERATOR, VIEWER
- Failure codes: INVALID_INPUT, UNAUTHENTICATED, UNAUTHORIZED_SCOPE, RESOURCE_NOT_FOUND, UNSUPPORTED_CAPABILITY
- Dependency-unavailable codes: PROVIDER_DEGRADED, SERVICE_UNAVAILABLE
- Declared dependencies: none
- Capability explicitly not supported: `bulk_image_download`
- Safety invariants:
  - Image history is access-controlled and scoped; an image receipt is never presented as a diagnosis.
- Schemas: `no-body`, `success`, `failure`, `unavailable`
- Fixtures: 9 (failure 5, success 2, unavailable 2)

### G01-REPORTS-EXPORT-V1 — Read a proposed scoped report

GET `/api/v2/units/{unit_id}/reports` · scope UNIT · authenticated · asynchronous

Proposed scoped report. A report may be pending; a pending report has no generation timestamp and no sections.

- Roles: OWNER, MANAGER, OPERATOR, VIEWER
- Failure codes: INVALID_INPUT, UNAUTHENTICATED, UNAUTHORIZED_SCOPE, RESOURCE_NOT_FOUND, UNSUPPORTED_CAPABILITY
- Dependency-unavailable codes: PROVIDER_DEGRADED, SERVICE_UNAVAILABLE
- Declared dependencies: report_generator
- Capability explicitly not supported: `unscoped_report_export`
- Safety invariants:
  - A report is scoped to one unit and period; it never aggregates across farms.
- Schemas: `no-body`, `success`, `pending`, `failure`, `unavailable`
- Fixtures: 10 (failure 5, pending 1, success 2, unavailable 2)

## G02 — Automation, control intents and telemetry

### G02-AUTOMATION-STATUS-V1 — Read proposed automation and scheduler status

GET `/api/v2/units/{unit_id}/automation/status` · scope UNIT · authenticated

Proposed scheduler state for one unit. The state is explicit; an unavailable scheduler is never shown as running.

- Roles: OWNER, MANAGER, OPERATOR, VIEWER
- Failure codes: INVALID_INPUT, UNAUTHENTICATED, UNAUTHORIZED_SCOPE, RESOURCE_NOT_FOUND, UNSUPPORTED_CAPABILITY
- Dependency-unavailable codes: PROVIDER_DEGRADED, SERVICE_UNAVAILABLE
- Declared dependencies: scheduler
- Capability explicitly not supported: `scheduler_job_mutation`
- Safety invariants:
  - Status is read-only; the client never starts, pauses or resumes a scheduler directly.
- Schemas: `no-body`, `success`, `failure`, `unavailable`
- Fixtures: 9 (failure 5, success 2, unavailable 2)

### G02-SCHEDULER-JOBS-V1 — List proposed scheduler jobs

GET `/api/v2/units/{unit_id}/scheduler/jobs` · scope UNIT · authenticated

Proposed job timeline for one unit. Job states are distinct; an unknown outcome is never shown as success.

- Roles: OWNER, MANAGER, OPERATOR, VIEWER
- Failure codes: INVALID_INPUT, UNAUTHENTICATED, UNAUTHORIZED_SCOPE, RESOURCE_NOT_FOUND, UNSUPPORTED_CAPABILITY
- Dependency-unavailable codes: PROVIDER_DEGRADED, SERVICE_UNAVAILABLE
- Declared dependencies: scheduler
- Capability explicitly not supported: `job_retry_trigger`
- Safety invariants:
  - A job timeline is read-only; the client never retries or reschedules a job.
- Schemas: `no-body`, `success`, `failure`, `unavailable`
- Fixtures: 9 (failure 5, success 2, unavailable 2)

### G02-AUTOMATION-PAUSE-V1 — Request a proposed scheduler pause

POST `/api/v2/units/{unit_id}/automation/pause` · scope UNIT · authenticated · idempotent

Proposed pause request. The response states whether the pause became effective; a request is never reported as an applied pause.

- Roles: OWNER, MANAGER, OPERATOR
- Failure codes: INVALID_INPUT, UNAUTHENTICATED, UNAUTHORIZED_SCOPE, RESOURCE_NOT_FOUND, UNSUPPORTED_CAPABILITY, CONFLICT, DUPLICATE_OPERATION
- Dependency-unavailable codes: PROVIDER_DEGRADED, SERVICE_UNAVAILABLE
- Declared dependencies: scheduler
- Capability explicitly not supported: `permanent_scheduler_shutdown`
- Safety invariants:
  - A pause request never bypasses backend safety holds; the backend remains the only authority.
- Schemas: `request`, `success`, `failure`, `unavailable`
- Fixtures: 11 (failure 7, success 2, unavailable 2)

### G02-PUMP-INTENT-V1 — Create a proposed irrigation intent

POST `/api/v2/units/{unit_id}/irrigation/intent` · scope UNIT · authenticated · idempotent · asynchronous

Proposed irrigation intent. An intent is a request with an explicit lifecycle; it never implies that water was delivered.

- Roles: OWNER, MANAGER, OPERATOR
- Failure codes: INVALID_INPUT, UNAUTHENTICATED, UNAUTHORIZED_SCOPE, RESOURCE_NOT_FOUND, UNSUPPORTED_CAPABILITY, CONFLICT, DUPLICATE_OPERATION
- Dependency-unavailable codes: PROVIDER_DEGRADED, SERVICE_UNAVAILABLE
- Declared dependencies: irrigation_controller
- Capability explicitly not supported: `direct_pump_actuation`
- Safety invariants:
  - An intent is a request; requested, authorized, dispatched, acknowledged, confirmed, failed and unknown never collapse into success.
  - The client never computes a dose; the backend authorizes the volume and may cap or refuse it.
  - No direct device authority: the client cannot actuate a pump.
- Schemas: `request`, `success`, `pending`, `failure`, `unavailable`
- Fixtures: 12 (failure 7, pending 1, success 2, unavailable 2)

### G02-PUMP-STOP-V1 — Request a proposed irrigation stop

POST `/api/v2/units/{unit_id}/irrigation/stop` · scope UNIT · authenticated · idempotent

Proposed stop request for an irrigation intent. A stop is not proof of a physical stop; the lifecycle stage stays explicit.

- Roles: OWNER, MANAGER, OPERATOR
- Failure codes: INVALID_INPUT, UNAUTHENTICATED, UNAUTHORIZED_SCOPE, RESOURCE_NOT_FOUND, UNSUPPORTED_CAPABILITY, CONFLICT, DUPLICATE_OPERATION
- Dependency-unavailable codes: PROVIDER_DEGRADED, SERVICE_UNAVAILABLE
- Declared dependencies: irrigation_controller
- Capability explicitly not supported: `emergency_hardware_cutoff`
- Safety invariants:
  - A stop request is not proof of a physical stop; the lifecycle stage stays explicit.
  - No direct device authority: the client cannot cut power or close a valve.
- Schemas: `request`, `success`, `failure`, `unavailable`
- Fixtures: 11 (failure 7, success 2, unavailable 2)

### G02-VENT-INTENT-V1 — Create a proposed ventilation intent for one window

POST `/api/v2/units/{unit_id}/ventilation/{window_id}/intent` · scope WINDOW · authenticated · idempotent · asynchronous

Proposed ventilation intent for exactly one window lane. Window A and Window B are independent; a confirmed position requires independent evidence and is otherwise unknown.

- Roles: OWNER, MANAGER, OPERATOR
- Failure codes: INVALID_INPUT, UNAUTHENTICATED, UNAUTHORIZED_SCOPE, RESOURCE_NOT_FOUND, UNSUPPORTED_CAPABILITY, CONFLICT, DUPLICATE_OPERATION
- Dependency-unavailable codes: PROVIDER_DEGRADED, SERVICE_UNAVAILABLE
- Declared dependencies: ventilation_controller
- Capability explicitly not supported: `coupled_window_motion`
- Safety invariants:
  - Window A and Window B are independent; an intent addresses exactly one window.
  - A confirmed position requires independent position evidence; a requested target or a PWM duty is never shown as a confirmed position.
  - No direct device authority: the client cannot move a window.
- Schemas: `request`, `success`, `pending`, `failure`, `unavailable`
- Fixtures: 12 (failure 7, pending 1, success 2, unavailable 2)

### G02-TELEMETRY-HISTORY-V1 — Read proposed telemetry history

GET `/api/v2/units/{unit_id}/readings/history` · scope UNIT · authenticated

Proposed time series for one sensor feature. A gap is an explicit null with a non-OK quality and is never plotted as zero.

- Roles: OWNER, MANAGER, OPERATOR, VIEWER
- Failure codes: INVALID_INPUT, UNAUTHENTICATED, UNAUTHORIZED_SCOPE, RESOURCE_NOT_FOUND, UNSUPPORTED_CAPABILITY
- Dependency-unavailable codes: PROVIDER_DEGRADED, SERVICE_UNAVAILABLE
- Declared dependencies: telemetry_store
- Capability explicitly not supported: `raw_sensor_stream_export`
- Safety invariants:
  - A missing point is a gap, never zero.
  - Units are never converted between lux, PPFD and global irradiance.
- Schemas: `no-body`, `success`, `failure`, `unavailable`
- Fixtures: 9 (failure 5, success 2, unavailable 2)

## G03 — Camera, upload and disease inference

### G03-CAMERA-CAPTURE-V1 — Request a proposed camera capture

POST `/api/v2/units/{unit_id}/camera/capture` · scope UNIT · authenticated · idempotent · asynchronous

Proposed capture request. The response carries the request status and the crop photography guidance; it never carries an image or a diagnosis.

- Roles: OWNER, MANAGER, OPERATOR
- Failure codes: INVALID_INPUT, UNAUTHENTICATED, UNAUTHORIZED_SCOPE, RESOURCE_NOT_FOUND, UNSUPPORTED_CAPABILITY, CONFLICT, DUPLICATE_OPERATION
- Dependency-unavailable codes: PROVIDER_DEGRADED, SERVICE_UNAVAILABLE
- Declared dependencies: camera_gateway
- Capability explicitly not supported: `background_burst_capture`
- Safety invariants:
  - A capture request is not an image and not a diagnosis.
  - Photography guidance is a recommendation, never a validated quality threshold.
- Schemas: `request`, `success`, `pending`, `failure`, `unavailable`
- Fixtures: 12 (failure 7, pending 1, success 2, unavailable 2)

### G03-CAMERA-CAPTURE-STATUS-V1 — Read a proposed camera capture status

GET `/api/v2/units/{unit_id}/camera/captures/{capture_id}` · scope UNIT · authenticated · asynchronous

Proposed capture status. Requested, pending, captured, failed and blocked are distinct states.

- Roles: OWNER, MANAGER, OPERATOR, VIEWER
- Failure codes: INVALID_INPUT, UNAUTHENTICATED, UNAUTHORIZED_SCOPE, RESOURCE_NOT_FOUND, UNSUPPORTED_CAPABILITY
- Dependency-unavailable codes: PROVIDER_DEGRADED, SERVICE_UNAVAILABLE
- Declared dependencies: camera_gateway
- Capability explicitly not supported: `capture_retry_trigger`
- Safety invariants:
  - A captured image is not an upload receipt and not a diagnosis; the three states stay separate.
- Schemas: `no-body`, `success`, `pending`, `failure`, `unavailable`
- Fixtures: 10 (failure 5, pending 1, success 2, unavailable 2)

### G03-IMAGE-UPLOAD-V1 — Upload a proposed disease image and receive a receipt

POST `/api/v2/units/{unit_id}/disease/uploads` · scope UNIT · authenticated · idempotent

Proposed upload metadata contract. The response is a receipt only; inference is a separate resource and is never implied by a receipt. The binary transfer is outside JSON Schema; this contract validates its metadata.

- Roles: OWNER, MANAGER, OPERATOR
- Failure codes: INVALID_INPUT, UNAUTHENTICATED, UNAUTHORIZED_SCOPE, RESOURCE_NOT_FOUND, UNSUPPORTED_CAPABILITY, CONFLICT, DUPLICATE_OPERATION
- Dependency-unavailable codes: PROVIDER_DEGRADED, SERVICE_UNAVAILABLE
- Declared dependencies: object_storage
- Capability explicitly not supported: `client_side_image_transcoding`
- Safety invariants:
  - A receipt is not a diagnosis; R5 inference is a separate resource.
  - The client never runs inference locally.
- Schemas: `request`, `success`, `failure`, `unavailable`
- Fixtures: 11 (failure 7, success 2, unavailable 2)

### G03-DISEASE-JOB-V1 — Read a proposed disease inference job

GET `/api/v2/units/{unit_id}/disease/jobs/{job_id}` · scope UNIT · authenticated · asynchronous

Proposed inference job read model. Confidence is a probability in the unit interval; an inconclusive prediction has no label and no confidence value. Rule 5 guidance is bounded and never a prescription.

- Roles: OWNER, MANAGER, OPERATOR, VIEWER
- Failure codes: INVALID_INPUT, UNAUTHENTICATED, UNAUTHORIZED_SCOPE, RESOURCE_NOT_FOUND, UNSUPPORTED_CAPABILITY
- Dependency-unavailable codes: PROVIDER_DEGRADED, SERVICE_UNAVAILABLE
- Declared dependencies: disease_model
- Capability explicitly not supported: `client_side_inference`
- Safety invariants:
  - A prediction is experimental and is never a confirmed diagnosis.
  - Rule 5 guidance never contains a pesticide dose, a fertilizer dose or a device command.
  - The client never duplicates scientific inference.
- Schemas: `no-body`, `success`, `pending`, `failure`, `unavailable`
- Fixtures: 10 (failure 5, pending 1, success 2, unavailable 2)

## G04 — Alerts and notifications

### G04-ALERTS-LIST-V1 — List proposed alerts

GET `/api/v2/units/{unit_id}/alerts` · scope UNIT · authenticated

Proposed alert list for one unit. Severity and status are wire enums; open, acknowledged and resolved stay distinct.

- Roles: OWNER, MANAGER, OPERATOR, VIEWER
- Failure codes: INVALID_INPUT, UNAUTHENTICATED, UNAUTHORIZED_SCOPE, RESOURCE_NOT_FOUND, UNSUPPORTED_CAPABILITY
- Dependency-unavailable codes: PROVIDER_DEGRADED, SERVICE_UNAVAILABLE
- Declared dependencies: alert_provider
- Capability explicitly not supported: `cross_unit_alert_aggregation`
- Safety invariants:
  - An alert is scoped to one unit; the client never merges alerts across farms.
- Schemas: `no-body`, `success`, `failure`, `unavailable`
- Fixtures: 9 (failure 5, success 2, unavailable 2)

### G04-ALERTS-ACK-V1 — Acknowledge a proposed alert

POST `/api/v2/alerts/{alert_id}/acknowledge` · scope UNIT · authenticated · idempotent

Proposed acknowledgement. Acknowledgement records that an operator saw the alert; it does not resolve it.

- Roles: OWNER, MANAGER, OPERATOR
- Failure codes: INVALID_INPUT, UNAUTHENTICATED, UNAUTHORIZED_SCOPE, RESOURCE_NOT_FOUND, UNSUPPORTED_CAPABILITY, CONFLICT, DUPLICATE_OPERATION
- Dependency-unavailable codes: PROVIDER_DEGRADED, SERVICE_UNAVAILABLE
- Declared dependencies: alert_provider
- Capability explicitly not supported: `bulk_acknowledgement`
- Safety invariants:
  - Acknowledgement is not resolution; the two states stay distinct.
- Schemas: `request`, `success`, `failure`, `unavailable`
- Fixtures: 11 (failure 7, success 2, unavailable 2)

### G04-ALERTS-RESOLVE-V1 — Resolve a proposed alert

POST `/api/v2/alerts/{alert_id}/resolve` · scope UNIT · authenticated · idempotent

Proposed resolution of an acknowledged alert with an explicit resolution code.

- Roles: OWNER, MANAGER, OPERATOR
- Failure codes: INVALID_INPUT, UNAUTHENTICATED, UNAUTHORIZED_SCOPE, RESOURCE_NOT_FOUND, UNSUPPORTED_CAPABILITY, CONFLICT, DUPLICATE_OPERATION
- Dependency-unavailable codes: PROVIDER_DEGRADED, SERVICE_UNAVAILABLE
- Declared dependencies: alert_provider
- Capability explicitly not supported: `silent_alert_deletion`
- Safety invariants:
  - Resolution requires an explicit code; an alert is never silently removed.
- Schemas: `request`, `success`, `failure`, `unavailable`
- Fixtures: 11 (failure 7, success 2, unavailable 2)

### G04-NOTIF-PREFS-V1 — Replace proposed notification preferences

PUT `/api/v2/users/me/notification-preferences` · scope USER · authenticated · idempotent

Proposed full replacement of the signed-in user's notification preferences, with the delivery status of each channel.

- Roles: OWNER, MANAGER, OPERATOR, VIEWER
- Failure codes: INVALID_INPUT, UNAUTHENTICATED, UNSUPPORTED_CAPABILITY, DUPLICATE_OPERATION
- Dependency-unavailable codes: PROVIDER_DEGRADED, SERVICE_UNAVAILABLE
- Declared dependencies: notification_providers
- Capability explicitly not supported: `third_party_channel_onboarding`
- Safety invariants:
  - Preferences are a full replacement; the client never assumes a channel is available without checking provider_status.
- Schemas: `request`, `success`, `failure`, `unavailable`
- Fixtures: 8 (failure 4, success 2, unavailable 2)

## G05 — Component rollout administration

### G05-COMPONENTS-ROLLOUT-V1 — List proposed component versions

GET `/api/v2/admin/components/versions` · scope ADMIN · authenticated

Proposed administrative view of component versions and rollout status. It is diagnostics, not a feature authorization gate.

- Roles: OWNER, MANAGER
- Failure codes: INVALID_INPUT, UNAUTHENTICATED, UNAUTHORIZED_SCOPE, UNSUPPORTED_CAPABILITY
- Dependency-unavailable codes: PROVIDER_DEGRADED, SERVICE_UNAVAILABLE
- Declared dependencies: component_registry
- Capability explicitly not supported: `remote_component_activation`
- Safety invariants:
  - Component status is diagnostics only and never authorizes a feature.
  - The client never activates, rolls back or reloads a component.
- Schemas: `no-body`, `success`, `failure`, `unavailable`
- Fixtures: 8 (failure 4, success 2, unavailable 2)

## G06 — Pre-planting record persistence

### G06-PREPLANT-PERSIST-V1 — Persist a proposed pre-planting record

POST `/api/v2/units/{unit_id}/pre-planting/records` · scope UNIT · authenticated · idempotent

Proposed persistence of a pre-planting evaluation. The backend returns the authoritative suitability, limiting factors, safety note and ranked recommendations; the client never ranks or scores crops.

- Roles: OWNER, MANAGER, OPERATOR
- Failure codes: INVALID_INPUT, UNAUTHENTICATED, UNAUTHORIZED_SCOPE, RESOURCE_NOT_FOUND, UNSUPPORTED_CAPABILITY, CONFLICT, DUPLICATE_OPERATION
- Dependency-unavailable codes: PROVIDER_DEGRADED, SERVICE_UNAVAILABLE
- Declared dependencies: evaluation_engine, record_store
- Capability explicitly not supported: `preplant_actuation`
- Safety invariants:
  - Pre-plant journeys cannot actuate: actuation_permitted is always false.
  - A suitability verdict is advisory and is never a planting clearance.
  - The client never ranks or scores crops; ranking and scores come from the backend.
- Schemas: `request`, `success`, `failure`, `unavailable`
- Fixtures: 11 (failure 7, success 2, unavailable 2)

## Shared conventions

- **Success envelope:** `contract` (version block), `request_id`, optional `correlation_id`, `scope` and `data`. The version block always states `PROPOSED_MOCK_ONLY`, `production_approved=false` and `actual_backend_implementation_claim=false`.
- **Error envelope:** the same version block plus `error` with `code`, `http_status`, `category`, `message`, `retryable`, `retry_after_seconds`, `details`, `capability` and `related_resource_id`. The code fixes the category and the HTTP status; a failure is never encoded as a success or as an unknown value.
- **Unknown and unavailable:** a value that is not known is `null` with an explicit `state` (`KNOWN`, `UNKNOWN`, `UNAVAILABLE`, `NOT_APPLICABLE`) and a reason code. Unknown is never zero, never an empty string and never a success.
- **Control lifecycle:** `REQUESTED`, `AUTHORIZED`, `DISPATCHED`, `ACKNOWLEDGED`, `CONFIRMED`, `FAILED`, `UNKNOWN` and `CANCELLED` are distinct. A stage is never timestamped unless every earlier stage is timestamped too. `CANCELLED` is not proof of a physical stop.
- **Units:** every wire volume is millilitres and every wire timestamp is UTC with a `Z` suffix. Local rendering uses the scope timezone. Units are never converted between lux, PPFD and global irradiance.
- **Scope:** scope is a partition and display context (`USER`, `FARM`, `UNIT`, `WINDOW`, `ADMIN`); it is not a claim of tenant enforcement in the pinned backend.
- **Windows:** Window A and Window B are independent lanes; an intent addresses exactly one window and a confirmed position requires independent position evidence.

## Field ownership resolved in R1B

61 proposed fields have exactly one owning contract. 18 of them had no owner in R1A because several candidate contracts applied; each is now owned by the contract that defines the property. The other candidates remain readers, not owners.

| Screen | Field | Owner | Pointer in owner success schema |
|---|---|---|---|
| SCR-A04 | `session.status` | `G01-AUTH-LOGIN-V1` | `/data/session/status` |
| SCR-A04 | `session.expires_at_utc` | `G01-AUTH-LOGIN-V1` | `/data/session/expires_at_utc` |
| SCR-E04 | `intent.expiry` | `G02-PUMP-INTENT-V1` | `/data/intent/expires_at_utc` |
| SCR-H01 | `scheduler.state` | `G02-AUTOMATION-STATUS-V1` | `/data/scheduler/state` |
| SCR-H01 | `jobs[]` | `G02-SCHEDULER-JOBS-V1` | `/data/jobs` |
| SCR-G01 | `guidance` | `G03-CAMERA-CAPTURE-V1` | `/data/guidance` |
| SCR-G01 | `capture.status` | `G03-CAMERA-CAPTURE-STATUS-V1` | `/data/capture/status` |
| SCR-H02 | `alerts[].severity` | `G04-ALERTS-LIST-V1` | `/data/alerts/*/severity` |
| SCR-H02 | `alerts[].status` | `G04-ALERTS-LIST-V1` | `/data/alerts/*/status` |
| SCR-H02 | `alerts[].created_at_utc` | `G04-ALERTS-LIST-V1` | `/data/alerts/*/created_at_utc` |
| SCR-D01 | `weather` | `G01-SESSIONS-LIST-V1` | `/data/sessions/*/snapshot/weather` |
| SCR-D01 | `rule4` | `G01-SESSIONS-LIST-V1` | `/data/sessions/*/snapshot/rule4` |
| SCR-D01 | `disease` | `G01-SESSIONS-LIST-V1` | `/data/sessions/*/snapshot/disease` |
| SCR-D02 | `indoor_sensors` | `G01-SESSIONS-LIST-V1` | `/data/sessions/*/snapshot/indoor_sensors` |
| SCR-D02 | `climate_forecast` | `G01-SESSIONS-LIST-V1` | `/data/sessions/*/snapshot/climate_forecast` |
| SCR-D02 | `rule3` | `G01-SESSIONS-LIST-V1` | `/data/sessions/*/snapshot/rule3` |
| SCR-D02 | `rule4` | `G01-SESSIONS-LIST-V1` | `/data/sessions/*/snapshot/rule4` |
| SCR-D02 | `rule5` | `G01-SESSIONS-LIST-V1` | `/data/sessions/*/snapshot/rule5` |

No current endpoint is claimed for any of these fields and no runtime verification was performed. The dashboard screens keep their existing `current_endpoint_ids`; the proposed bindings stay `FUTURE_PROPOSED` with `endpoint_id=null`.

## Fixture scenarios

| Scenario | Fixtures |
|---|---|
| `CONFLICT` | 10 |
| `DUPLICATE_OPERATION` | 13 |
| `HAPPY_PATH` | 27 |
| `INVALID_INPUT` | 27 |
| `PENDING_OPERATION` | 6 |
| `PROVIDER_DEGRADED` | 27 |
| `RESOURCE_NOT_FOUND` | 21 |
| `SERVICE_UNAVAILABLE` | 27 |
| `UNAUTHENTICATED` | 27 |
| `UNAUTHORIZED_SCOPE` | 24 |
| `UNKNOWN_OR_UNAVAILABLE_VALUE` | 27 |
| `UNSUPPORTED_CAPABILITY` | 27 |

| Variant | Fixtures |
|---|---|
| `failure` | 149 |
| `pending` | 6 |
| `success` | 54 |
| `unavailable` | 54 |

Each fixture carries its own content hash (`integrity.sha256` over the fixture without its `integrity` member, canonicalized as compact UTF-8 JSON with sorted keys). A fixture whose `request_validation` is `INTENTIONALLY_INVALID` must fail its request schema; every other fixture request must validate.

## Approval gates

- General Central must approve scope, API shape, authorization and safety boundaries before any implementation.
- No silent fallback from a live profile to the mock profile is permitted.
- No client scientific inference, pre-plant actuation, open-field ventilation, coupled windows, diagnosis from an upload receipt, or direct device authority is permitted.
- `lane_accepted`, `project_accepted` and `external_team_released` remain `false`.
