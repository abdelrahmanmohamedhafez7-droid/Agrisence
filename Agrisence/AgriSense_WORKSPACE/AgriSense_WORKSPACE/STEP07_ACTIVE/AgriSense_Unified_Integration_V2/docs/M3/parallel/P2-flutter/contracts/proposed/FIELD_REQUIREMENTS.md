# Proposed field requirements (CP02B-R1B) — typed proposals, not live schemas

61 bindings are mock-only requirements. Each one now has exactly one owning proposed contract, a JSON pointer into that contract's success schema, and a wire type, nullability, requiredness and enum or unit derived from that schema. The 18 bindings that had several candidate contracts in R1A are owned by the contract that defines the property; the other candidates remain readers, not owners. `TO_BE_SPECIFIED_IN_R1B` no longer appears.

No field is implemented in the pinned backend, none is approved for production, and no runtime verification was performed. No public JWT, tenant, scheduler, durable camera or alert implementation is claimed. General Central must approve all proposed contracts and safety boundaries before implementation. The evidence file named for each field is a synthetic proposed fixture, never an observed response.

| Owner contract | Fields |
|---|---|
| `G01-AUTH-LOGIN-V1` | 2 |
| `G01-DEVICES-LIST-V1` | 2 |
| `G01-FARMS-LIST-V1` | 2 |
| `G01-IMAGE-HISTORY-V1` | 3 |
| `G01-MEMBERSHIPS-V1` | 2 |
| `G01-REPORTS-EXPORT-V1` | 3 |
| `G01-SESSIONS-LIST-V1` | 11 |
| `G01-UNITS-LIST-V1` | 2 |
| `G02-AUTOMATION-STATUS-V1` | 1 |
| `G02-PUMP-INTENT-V1` | 1 |
| `G02-SCHEDULER-JOBS-V1` | 1 |
| `G02-TELEMETRY-HISTORY-V1` | 3 |
| `G02-VENT-INTENT-V1` | 6 |
| `G03-CAMERA-CAPTURE-STATUS-V1` | 1 |
| `G03-CAMERA-CAPTURE-V1` | 1 |
| `G03-DISEASE-JOB-V1` | 4 |
| `G03-IMAGE-UPLOAD-V1` | 3 |
| `G04-ALERTS-LIST-V1` | 3 |
| `G04-NOTIF-PREFS-V1` | 2 |
| `G05-COMPONENTS-ROLLOUT-V1` | 2 |
| `G06-PREPLANT-PERSIST-V1` | 6 |

| Screen | Field | Owner | Pointer | Type | Nullable | Required | Enum or unit |
|---|---|---|---|---|---|---|---|
| SCR-A04 | `session.expires_at_utc` | `G01-AUTH-LOGIN-V1` | `/data/session/expires_at_utc` | string | yes | yes | UTC timestamp (RFC 3339 with Z suffix) |
| SCR-A04 | `session.status` | `G01-AUTH-LOGIN-V1` | `/data/session/status` | string | no | yes | ACTIVE | EXPIRED | SIGNED_OUT |
| SCR-A05 | `memberships[].farm_name` | `G01-MEMBERSHIPS-V1` | `/data/memberships/*/farm_name` | string | no | yes | none |
| SCR-A05 | `memberships[].role` | `G01-MEMBERSHIPS-V1` | `/data/memberships/*/role` | string | no | yes | OWNER | MANAGER | OPERATOR | VIEWER |
| SCR-B01 | `farms[].farm_id` | `G01-FARMS-LIST-V1` | `/data/farms/*/farm_id` | string | no | yes | pattern: ^farm-[a-z0-9][a-z0-9-]{2,60}$ |
| SCR-B01 | `farms[].timezone` | `G01-FARMS-LIST-V1` | `/data/farms/*/timezone` | string | no | yes | pattern: ^[A-Za-z_]+(/[A-Za-z0-9_+.-]+)*$ |
| SCR-B02 | `units[].environment` | `G01-UNITS-LIST-V1` | `/data/units/*/environment` | string | no | yes | open_field | greenhouse |
| SCR-B02 | `units[].plot_id` | `G01-UNITS-LIST-V1` | `/data/units/*/plot_id` | string | no | yes | pattern: ^plot-[a-z0-9][a-z0-9-]{2,60}$ |
| SCR-B03 | `sensors_mapping` | `G01-DEVICES-LIST-V1` | `/data/sensors_mapping` | array<object> | no | yes | none |
| SCR-B03 | `sensors_registry` | `G01-DEVICES-LIST-V1` | `/data/sensors_registry` | array<object> | no | yes | none |
| SCR-B04 | `sessions[].crop` | `G01-SESSIONS-LIST-V1` | `/data/sessions/*/crop` | object | no | yes | none |
| SCR-B04 | `sessions[].journey` | `G01-SESSIONS-LIST-V1` | `/data/sessions/*/journey` | string | no | yes | J1 | J2 | J3 | J4 | J5 | J6 |
| SCR-B04 | `sessions[].stage` | `G01-SESSIONS-LIST-V1` | `/data/sessions/*/stage` | string | no | yes | SEEDLING | VEGETATIVE | FLOWERING | FRUIT_SET | RIPENING | HARVEST | DORMANT |
| SCR-C01 | `limiting_factors` | `G06-PREPLANT-PERSIST-V1` | `/data/limiting_factors` | array<object> | no | yes | none |
| SCR-C01 | `safety` | `G06-PREPLANT-PERSIST-V1` | `/data/safety` | object | no | yes | none |
| SCR-C01 | `suitability` | `G06-PREPLANT-PERSIST-V1` | `/data/suitability` | object | no | yes | none |
| SCR-C02 | `recommendations[]` | `G06-PREPLANT-PERSIST-V1` | `/data/recommendations` | array<object> | no | yes | none |
| SCR-C02 | `recommendations[].crop` | `G06-PREPLANT-PERSIST-V1` | `/data/recommendations/*/crop` | object | no | yes | none |
| SCR-C02 | `recommendations[].score` | `G06-PREPLANT-PERSIST-V1` | `/data/recommendations/*/score` | number | yes | yes | unit: points_0_to_100 |
| SCR-D01 | `disease` | `G01-SESSIONS-LIST-V1` | `/data/sessions/*/snapshot/disease` | object | no | yes | none |
| SCR-D01 | `rule4` | `G01-SESSIONS-LIST-V1` | `/data/sessions/*/snapshot/rule4` | object | no | yes | none |
| SCR-D01 | `weather` | `G01-SESSIONS-LIST-V1` | `/data/sessions/*/snapshot/weather` | object | no | yes | none |
| SCR-D02 | `climate_forecast` | `G01-SESSIONS-LIST-V1` | `/data/sessions/*/snapshot/climate_forecast` | object | no | yes | none |
| SCR-D02 | `indoor_sensors` | `G01-SESSIONS-LIST-V1` | `/data/sessions/*/snapshot/indoor_sensors` | object | no | yes | none |
| SCR-D02 | `rule3` | `G01-SESSIONS-LIST-V1` | `/data/sessions/*/snapshot/rule3` | object | no | yes | none |
| SCR-D02 | `rule4` | `G01-SESSIONS-LIST-V1` | `/data/sessions/*/snapshot/rule4` | object | no | yes | none |
| SCR-D02 | `rule5` | `G01-SESSIONS-LIST-V1` | `/data/sessions/*/snapshot/rule5` | object | no | yes | none |
| SCR-D04 | `series[].quality` | `G02-TELEMETRY-HISTORY-V1` | `/data/series/*/quality` | string | no | yes | OK | UNCERTAIN | UNKNOWN | MISSING |
| SCR-D04 | `series[].timestamp_utc` | `G02-TELEMETRY-HISTORY-V1` | `/data/series/*/timestamp_utc` | string | no | yes | UTC timestamp (RFC 3339 with Z suffix) |
| SCR-D04 | `series[].value` | `G02-TELEMETRY-HISTORY-V1` | `/data/series/*/value` | number | yes | yes | none |
| SCR-E04 | `intent.expiry` | `G02-PUMP-INTENT-V1` | `/data/intent/expires_at_utc` | string | no | yes | UTC timestamp (RFC 3339 with Z suffix) |
| SCR-F02 | `window_a.confirmed_position` | `G02-VENT-INTENT-V1` | `/data/window/confirmed_position` | object | no | yes | none |
| SCR-F02 | `window_a.history[]` | `G02-VENT-INTENT-V1` | `/data/window/history` | array<object> | no | yes | none |
| SCR-F02 | `window_a.requested_target` | `G02-VENT-INTENT-V1` | `/data/window/requested_target` | string | no | yes | OPEN | CLOSED |
| SCR-F03 | `window_b.confirmed_position` | `G02-VENT-INTENT-V1` | `/data/window/confirmed_position` | object | no | yes | none |
| SCR-F03 | `window_b.history[]` | `G02-VENT-INTENT-V1` | `/data/window/history` | array<object> | no | yes | none |
| SCR-F03 | `window_b.requested_target` | `G02-VENT-INTENT-V1` | `/data/window/requested_target` | string | no | yes | OPEN | CLOSED |
| SCR-G01 | `capture.status` | `G03-CAMERA-CAPTURE-STATUS-V1` | `/data/capture/status` | string | no | yes | REQUESTED | PENDING | CAPTURED | FAILED | BLOCKED |
| SCR-G01 | `guidance` | `G03-CAMERA-CAPTURE-V1` | `/data/guidance` | object | no | yes | none |
| SCR-G02 | `upload.diagnosis_status` | `G03-IMAGE-UPLOAD-V1` | `/data/upload/diagnosis_status` | string | no | yes | const: NOT_DIAGNOSED_RECEIPT_ONLY |
| SCR-G02 | `upload.receipt_id` | `G03-IMAGE-UPLOAD-V1` | `/data/upload/receipt_id` | string | no | yes | pattern: ^rcp-[a-z0-9][a-z0-9-]{2,60}$ |
| SCR-G02 | `upload.received_at_utc` | `G03-IMAGE-UPLOAD-V1` | `/data/upload/received_at_utc` | string | no | yes | UTC timestamp (RFC 3339 with Z suffix) |
| SCR-G03 | `prediction.confidence` | `G03-DISEASE-JOB-V1` | `/data/prediction/confidence` | number | yes | yes | unit: probability_0_to_1 |
| SCR-G03 | `prediction.label` | `G03-DISEASE-JOB-V1` | `/data/prediction/label` | object | no | yes | none |
| SCR-G03 | `prediction.model_status` | `G03-DISEASE-JOB-V1` | `/data/prediction/model_status` | string | no | yes | DEVELOPMENT_ONLY_EXTERNAL_VALIDATION_PENDING | VALIDATION_BLOCKED_DEVELOPMENT_ONLY | DEVELOPMENT_ONLY |
| SCR-G03 | `rule5.advisory` | `G03-DISEASE-JOB-V1` | `/data/rule5/advisory` | object | no | yes | none |
| SCR-G04 | `items[].captured_at_utc` | `G01-IMAGE-HISTORY-V1` | `/data/items/*/captured_at_utc` | string | no | yes | UTC timestamp (RFC 3339 with Z suffix) |
| SCR-G04 | `items[].model_version` | `G01-IMAGE-HISTORY-V1` | `/data/items/*/model_version` | string | yes | yes | none |
| SCR-G04 | `items[].receipt_vs_inference` | `G01-IMAGE-HISTORY-V1` | `/data/items/*/receipt_vs_inference` | string | no | yes | RECEIPT_ONLY | INFERENCE_AVAILABLE | INFERENCE_FAILED | NOT_INFERRED |
| SCR-H01 | `jobs[]` | `G02-SCHEDULER-JOBS-V1` | `/data/jobs` | array<object> | no | yes | none |
| SCR-H01 | `scheduler.state` | `G02-AUTOMATION-STATUS-V1` | `/data/scheduler/state` | string | no | yes | RUNNING | PAUSED | UNAVAILABLE |
| SCR-H02 | `alerts[].created_at_utc` | `G04-ALERTS-LIST-V1` | `/data/alerts/*/created_at_utc` | string | no | yes | UTC timestamp (RFC 3339 with Z suffix) |
| SCR-H02 | `alerts[].severity` | `G04-ALERTS-LIST-V1` | `/data/alerts/*/severity` | string | no | yes | CRITICAL | HIGH | MEDIUM | LOW |
| SCR-H02 | `alerts[].status` | `G04-ALERTS-LIST-V1` | `/data/alerts/*/status` | string | no | yes | OPEN | ACKNOWLEDGED | RESOLVED |
| SCR-H03 | `channels[].provider_status` | `G04-NOTIF-PREFS-V1` | `/data/channels/*/provider_status` | string | no | yes | AVAILABLE | UNAVAILABLE | DELIVERY_FAILED |
| SCR-H03 | `preferences` | `G04-NOTIF-PREFS-V1` | `/data/preferences` | array<object> | no | yes | none |
| SCR-I01 | `report.generated_at_utc` | `G01-REPORTS-EXPORT-V1` | `/data/report/generated_at_utc` | string | yes | yes | UTC timestamp (RFC 3339 with Z suffix) |
| SCR-I01 | `report.scope` | `G01-REPORTS-EXPORT-V1` | `/data/report/scope` | object | no | yes | none |
| SCR-I01 | `report.sections[]` | `G01-REPORTS-EXPORT-V1` | `/data/report/sections` | array<object> | no | yes | none |
| SCR-I06 | `components[].status` | `G05-COMPONENTS-ROLLOUT-V1` | `/data/components/*/status` | string | no | yes | LOADED | UNLOADED | BLOCKED |
| SCR-I06 | `components[].version` | `G05-COMPONENTS-ROLLOUT-V1` | `/data/components/*/version` | string | no | yes | pattern: ^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$ |

Window A and Window B fields on SCR-F02 and SCR-F03 bind to the same wire property and are separated by the request constraint `path_params.window_id` (`a` or `b`); the two windows are never coupled.
