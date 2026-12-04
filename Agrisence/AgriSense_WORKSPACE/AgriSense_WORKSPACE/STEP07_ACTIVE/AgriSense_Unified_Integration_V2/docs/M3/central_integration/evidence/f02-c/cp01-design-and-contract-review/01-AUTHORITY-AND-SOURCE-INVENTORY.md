# D01 — actual source and contract inventory

Entry: `16fce6c1f32d179175bfce4a14b14b22e91a6900` / tree `edd0323ce665beeaf35138fbcc47877e90f076c4`.
Every row below was read from the committed tree at that identity. Nothing is
inferred from a similar name.

Classification vocabulary:
`EXISTS_AND_ACCEPTED` · `EXISTS_BUT_NOT_APPLICABLE` · `REQUIRES_NEW_IMPLEMENTATION` ·
`REQUIRES_POLICY_DECISION` · `DEFERRED_TO_DOWNSTREAM_MILESTONE`

## 1. Accepted telemetry event records

| Item | Actual location | Classification |
|---|---|---|
| `iot_event` table (immutable history) | `iot/f02_schema.py:127` | EXISTS_AND_ACCEPTED |
| `INSERT INTO iot_event` (single transaction with observations + cursor) | `iot/f02_ingest.py:543` `_persist_event` | EXISTS_AND_ACCEPTED |
| `iot_observation` table | `iot/f02_schema.py:159` | EXISTS_AND_ACCEPTED |
| Event identity `event_id` + unique `(node_id, event_id)` | `iot/f02_schema.py:127` | EXISTS_AND_ACCEPTED |
| Replay identity `(node_id, boot_id, stream, sequence)` | `iot/f02_schema.py:127` `EV` PK | EXISTS_AND_ACCEPTED |
| `content_sha256` sealed raw-byte digest | `iot/f02_schema.py:129` | EXISTS_AND_ACCEPTED |

## 2. Accepted heartbeat records

| Item | Actual location | Classification |
|---|---|---|
| `iot_heartbeat` table | `iot/f02_schema.py:170` | EXISTS_AND_ACCEPTED |
| `iot_heartbeat.status` = `online`/`degraded`/`offline`/`unknown` | `iot/f02_schema.py:170` (status on 171) | EXISTS_AND_ACCEPTED — **this is a DEVICE CLAIM, not server liveness** |
| `iot_heartbeat.received_at_utc` (server receipt) | `iot/f02_schema.py:170` (status on 171) | EXISTS_AND_ACCEPTED |
| `HEARTBEAT_NODE` grant requirement | `iot/f02_registry.py` `iot_node_grant` `heartbeat_node` | EXISTS_AND_ACCEPTED |

**Decisive distinction.** The four words F02-C must produce already exist as a
*device-claimed* column. `iot_heartbeat.status` must never be projected as server
liveness. The server-liveness state is a **new, separately named** projection that
derives from receipt evidence, not from this column. Reusing the column would
silently convert a claim into an authority.

## 3. Durable receipts

| Item | Actual location | Classification |
|---|---|---|
| `DurableReceipt` frozen dataclass (9 fields, semantic not wire) | `iot/f02_ingest.py:91` | EXISTS_AND_ACCEPTED |
| `IngressOutcome` (`disposition`, `reason`, `receipt`, `attempt_id`, `gap_recorded`) | `iot/f02_ingest.py:124` | EXISTS_AND_ACCEPTED |
| `iot_ingest_attempt` with `disposition` ∈ `accepted,duplicate,conflict,gap_quarantined,out_of_order,rejected` | `iot/f02_schema.py:141` | EXISTS_AND_ACCEPTED |
| `accepted_event_key` / `accepted_*` correlation columns | `iot/f02_schema.py:141` | EXISTS_AND_ACCEPTED |

## 4. Trusted receipt timestamps

| Item | Actual location | Classification |
|---|---|---|
| `_now()` — the only trusted clock | `iot/f02_managed_database.py` (imported by ingest) | EXISTS_AND_ACCEPTED |
| `_CLOCK = _now` reviewed clock seam | `iot/f02_ingest.py:138` | EXISTS_AND_ACCEPTED |
| `_iso()` — rejects naive/non-UTC instants | `iot/f02_ingest.py:141` | EXISTS_AND_ACCEPTED |
| `received_at_utc` on event/observation/heartbeat/attempt | schema + ingest | EXISTS_AND_ACCEPTED |
| Tests substitute `ingest._CLOCK` | `tests/test_f02_b4_ingest.py:156` | EXISTS_AND_ACCEPTED (deterministic-time control already established) |

No production caller can supply a receipt time: the typed submission interface has
no timestamp parameter. This is the accepted authority F02-C inherits.

## 5. Source measurement timestamps

| Item | Actual location | Classification |
|---|---|---|
| `iot_observation.observed_at_wire` (original wire text) | `iot/f02_schema.py:159` | EXISTS_AND_ACCEPTED |
| `iot_observation.observed_at_utc` (normalized, `_wire_utc`) | `iot/f02_ingest.py:161` | EXISTS_AND_ACCEPTED |
| `iot_heartbeat.sent_at_wire` / `sent_at_utc` | `iot/f02_schema.py:171` | EXISTS_AND_ACCEPTED |

## 6. Device and deployment identities

| Item | Actual location | Classification |
|---|---|---|
| `iot_deployment` with `CHECK(mode='simulation')` | `iot/f02_schema.py:81` | EXISTS_AND_ACCEPTED — **structurally simulation-only** |
| `iot_node` (`node_role` main/camera, `lifecycle` pending/active/suspended/revoked/retired) | `iot/f02_schema.py:86` | EXISTS_AND_ACCEPTED |
| `iot_tenant`, `iot_plot` | `iot/f02_schema.py:82,84` | EXISTS_AND_ACCEPTED |
| `iot_binding_revision` (one active per node, partial unique index) | `iot/f02_schema.py:92,179` | EXISTS_AND_ACCEPTED |

## 7. Principal and credential authorities

| Item | Actual location | Classification |
|---|---|---|
| `iot_credential_ref` (`principal_ref`, `credential_version`) | `iot/f02_schema.py:89` | EXISTS_AND_ACCEPTED |
| `SyntheticPrincipal` / `SyntheticAdministrator` | `iot/f02_sessions.py:21`, `iot/f02_registry.py:23` | EXISTS_AND_ACCEPTED (synthetic, by design) |
| `_load_authority()` — revalidates 7 authority dimensions in one transaction | `iot/f02_ingest.py:227` | EXISTS_AND_ACCEPTED — **the reuse target for D04** |
| HTTP-layer authentication for IoT state | `api/app.py` | **DOES NOT EXIST** — `grep` for `api_key`/`Bearer`/`HTTPBearer`/`Security(` returns 0 |

## 8. Boot and session identities

| Item | Actual location | Classification |
|---|---|---|
| `iot_boot` (`state` active/superseded/blocked, one active per node) | `iot/f02_schema.py:119,180` | EXISTS_AND_ACCEPTED |
| `iot_session` (`state` active/superseded/revoked) | `iot/f02_schema.py:121,181` | EXISTS_AND_ACCEPTED |
| `Sessions.start_boot` / `reconnect` / `revoke_session` / `authorize_session` / `replay_state` | `iot/f02_sessions.py:138–203` | EXISTS_AND_ACCEPTED |
| `iot_stream_cursor` (`last_sequence` per boot per stream) | `iot/f02_schema.py:125` | EXISTS_AND_ACCEPTED |

Boot identity is the reboot authority: a new `boot_id` supersedes the previous boot
and starts new cursors. F02-C does not need to invent reboot detection.

## 9. Binding revisions

| Item | Actual location | Classification |
|---|---|---|
| `binding_revision` pinned on session, event, observation, heartbeat | schema | EXISTS_AND_ACCEPTED |
| Superseded-revision refusal at ingress | `iot/f02_ingest.py:283` `'binding revision superseded'` | EXISTS_AND_ACCEPTED |

## 10. Per-channel capability and grant authority

| Item | Actual location | Classification |
|---|---|---|
| `iot_channel` / `iot_channel_revision` (`measurement_type`, `declared_unit`, `method`, `calibration_ref`, `verification_status`) | `iot/f02_schema.py:95,97` | EXISTS_AND_ACCEPTED |
| `iot_channel_grant` (`telemetry_channel`, active/revoked) | `iot/f02_schema.py:109` | EXISTS_AND_ACCEPTED |
| `iot_node_grant` (`heartbeat_node`, `camera_capture`) | `iot/f02_schema.py:112` | EXISTS_AND_ACCEPTED |
| `iot_resource_grant` (pump/window/operation evidence) | `iot/f02_schema.py:114` | EXISTS_BUT_NOT_APPLICABLE (F03/F04 surface) |
| `_channel_scope()` — resolves each reading through current binding + grant | `iot/f02_ingest.py:286` | EXISTS_AND_ACCEPTED |

## 11. Observation normalization and profile metadata

| Item | Actual location | Classification |
|---|---|---|
| `normalization_status` ∈ `raw_only,supported,unsupported,unknown` | `iot/f02_schema.py:159` | EXISTS_AND_ACCEPTED |
| `normalized_value` / `normalized_unit` (only when `supported`) | `iot/f02_schema.py:159` CHECK | EXISTS_AND_ACCEPTED |
| `calibration_profile_id` / `_version` | `iot/f02_schema.py:159` | EXISTS_AND_ACCEPTED |
| `PROFILE_AUTHORITY_PINS` | `iot/f02_ingest.py:355` | EXISTS_AND_ACCEPTED |
| `iot_observation.quality` ∈ `ok,good,fault,stale,unknown` | `iot/f02_schema.py:159` | **EXISTS_BUT_NOT_APPLICABLE as freshness** — device claim, same trap as heartbeat status |

## 12. Existing status and freshness fields

| Item | Actual location | Classification |
|---|---|---|
| Server-measured device liveness projection | — | **REQUIRES_NEW_IMPLEMENTATION** |
| Per-channel freshness projection | — | **REQUIRES_NEW_IMPLEMENTATION** |
| Any offline/stale/freshness threshold constant | — | **REQUIRES_POLICY_DECISION** (none exists; see D08) |
| Weather freshness pattern: `DEFAULT_FRESHNESS_SECONDS`, `FUTURE_GRACE_SECONDS`, `_freshness_s`, `eligible`/`reason`/`checks` | `services/weather_provider.py:32,37,313,400` | EXISTS_AND_ACCEPTED — **reusable pattern, different domain** |

`grep -c` for `online|offline|degraded|freshness|stale|liveness` in
`services/persistence.py` returns **0**. The production store has no status concept.

## 13. Existing recovery or worker infrastructure

| Item | Actual location | Classification |
|---|---|---|
| `SimulationExecutor` background thread (`threading.Thread`, `daemon=False`) | `iot/f02_b23_executor.py:208` | EXISTS_BUT_NOT_APPLICABLE — part of the **frozen** B4 surface; cannot be modified and is not a general worker |
| Restart/replay primitives (`validate_replay`, cursor manifest) | `iot/f02_sessions.py:46` | EXISTS_AND_ACCEPTED — reusable for recovery detection |
| Any general scheduler / worker / outbox | — | **DEFERRED_TO_DOWNSTREAM_MILESTONE** (G02 scheduler, F03 outbox) |

`grep -rlnE "threading\.Thread|BackgroundTasks|asyncio\.create_task|scheduler|lifespan"` over
non-test backend source (`iot/ api/ services/`) returns exactly one file:
`iot/f02_b23_executor.py` — frozen B4 code, not a general worker.

## 14. Existing lifecycle and scheduling facilities

| Item | Actual location | Classification |
|---|---|---|
| FastAPI lifespan / startup / shutdown hooks | `api/app.py` | **DOES NOT EXIST** — no `on_event`, no `lifespan` |
| Application entry point | `main.py`, `api/app.py` module scope | EXISTS_AND_ACCEPTED |
| Worker scheduling policy | — | **REQUIRES_POLICY_DECISION** |
| Health endpoint | `api/app.py:446` `/api/v1/health` | EXISTS_AND_ACCEPTED (process health, not worker health) |

## 15. Existing read API and scope-enforcement boundaries

| Item | Actual location | Classification |
|---|---|---|
| `/api/v1/iot/status` | `api/app.py:482` | EXISTS_BUT_NOT_APPLICABLE — returns `DisabledESP32Adapter.status()` = `{"mode":"disabled","connected":False}`; static adapter stub, no durability |
| `/api/v1/iot/contracts` | `api/app.py:488` | EXISTS_AND_ACCEPTED (version discovery only) |
| Trusted-adapter HMAC token (`x-agrisence-trusted-adapter-token`) | `api/app.py:732–744` | EXISTS_AND_ACCEPTED for its one route |
| Farm/plot scope as an **authorization** boundary | `api/app.py:391,730` | **EXISTS_BUT_NOT_APPLICABLE** — source states explicitly: *"Farm/plot scope is NOT authentication: it is an explicit partition key."* |
| Tenant-scoped HTTP read with a resolved principal | — | **REQUIRES_NEW_IMPLEMENTATION** or **REQUIRES_POLICY_DECISION** (see D08-D6) |

## 16. Two-store separation (constrains D04)

| Store | Owner | Tables | Mode |
|---|---|---|---|
| `f02-simulation.sqlite3` | `iot/` (B4 frozen) | `iot_*` (21 tables) | `CHECK(mode='simulation')` |
| `data/agrisense_state.sqlite3` | `services/persistence.py` `GreenhouseStore` | `light_samples`, `irrigation_*`, `vent_*`, `pump_*` | production |

`iot/f02_database.py:27` imports `GreenhouseStore` only to wrap it as
`_ClosingGreenhouseStore` for **fixture provenance** (synthetic pre-F02 source). The
two stores do not share a runtime connection, and the frozen B4 code asserts this.

Consequence: a status projection cannot be written to `agrisense_state.sqlite3` by
extending `iot_*` code, and cannot be written to `f02-simulation.sqlite3` unless the
mode constraint admits it. This is a genuine design fork and is raised as D08-D1.

## 17. What F02-C can reuse without new policy

1. `_load_authority()` authority chain (`iot/f02_ingest.py:227`) — seven-dimension
   revalidation in one transaction, with "caller cannot tell which" refusal semantics.
2. `DurableReceipt` / `IngestOutcome` / `iot_ingest_attempt` — receipt evidence with
   `duplicate` / `out_of_order` dispositions already recorded.
3. `received_at_utc` + `_CLOCK` seam — trusted server time, no client input.
4. Immutability triggers — append-only evidence cannot be rewritten, so a projection
   is the only place mutable status may live.
5. `iot_one_active_boot` / `iot_one_active_session` — reboot and session authority.
6. Weather's `eligible`/`reason`/`checks` freshness shape — same discipline, different domain.
7. `Sessions.validate_replay` / `replay_state` — restart/gap detection primitives.

## 18. What has no existing authority

- Any numerical freshness/offline threshold.
- Any server-liveness projection.
- Any tenant-scoped HTTP read principal.
- Any worker lifecycle.
- Any decision on which database hosts the projection.
