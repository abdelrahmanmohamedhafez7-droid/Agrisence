# CP01 R2 semantic source review — recoverable partial checkpoint

Immutable subject: `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`. Exact source paths/blobs/symbols and qualifications are repeated in the companion JSON. Selected implementation ranges were read; unreviewed portions are not promoted to verified.

## New execution, separate from history

- Required F01 suite: 518 collected, 518 executed/passed, 0 failed/skipped.
- F04 transport/verifier unit suites: 58 executed/passed, 0 failed/skipped.
- F02-B4 managed ingress suite: 41 executed/passed, 0 failed/skipped; isolated stores.
- Total new pytest execution: 617 passed. No broker or physical execution.
- Exact immutable A4 reference driver reused against base: 108/108 vector expectations, 69/69 digest and exact canonical string matches, 9/9 negative probes; no full campaign rerun.

## Reviewed findings

### F01-envelope

`Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/iot/f01_contracts.py` @ `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`, blob `33b3d6330de56f6df14e97790a25e30c21a0f45f`.

Symbols: `parse_strict_json`, `validate_message`.

Raw UTF-8 JSON <=65536 bytes; duplicate keys, invalid Unicode, nonfinite/unsafe numbers refused. Explicit trusted expected deployment and version; default is v1, no negotiation. Wrapper has session_id/content/sha256; SHA-256 is over RFC8785(content), excluding session_id.

Consumer: F02 ingress selects v3; F03 connected wire selects v3.

Tests/evidence: `tests/test_f01_d1_contracts.py`, `tests/test_f01_e2r1_contracts.py`.

Qualification: Structural integrity does not authenticate identity, establish freshness, replay state, permission or physical truth.

### F01-kinds

`Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/iot/f01_contracts.py` @ `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`, blob `33b3d6330de56f6df14e97790a25e30c21a0f45f`.

Symbols: `_extended_body`, `_body_v2`, `_body_v3`, `validate_message`.

Nine kinds exist in all three structural versions, including capture_request/capture_status/image_upload/image_receipt. v3 adds standalone operation_evidence. v2 adds bounded command parameters, explicit resource scope and richer completed-result evidence; v3 separates pump state result from operation delivery candidate.

Consumer: F04 does not admit every structurally defined upstream kind.

Tests/evidence: `tests/test_f01_d2_contracts.py`, `tests/test_f01_e2a_contracts.py`, `tests/test_f01_e2r1_contracts.py`.

Qualification: Image wire kinds carry metadata only, not JPEG bytes or a working HTTPS endpoint.

### F01-correlation

`Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/iot/f01_contracts.py` @ `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`, blob `33b3d6330de56f6df14e97790a25e30c21a0f45f`.

Symbols: `_matching_target`, `correlate_command_claims`, `correlate_operation_evidence_with_run`, `correlate_capture_claims`, `correlate_image_claims`.

Checks protocol, deployment, node, boot and binding revision; command id and content digest; result resource and v3 result_kind; capture id; image metadata. Operation candidate matches run operation/resource but deliberately does not require equal lifecycle snapshot version.

Consumer: F03 connected receipt boundary adds durable expected authority and current device checks.

Tests/evidence: `tests/test_f01_e2r1_contracts.py::test_operation_does_not_need_invented_stop_command`.

Qualification: F01 target correlation alone is not current session authority or durable receipt.

### F02-sessions

`Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/iot/f02_sessions.py` @ `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`, blob `bcead1bf72989914e2ec3cb73ac03e0d02223b6f`.

Symbols: `validate_replay`, `Sessions.start_boot`, `Sessions.reconnect`, `Sessions.authorize_session`.

Trusted in-process SyntheticPrincipal, not device credentials. Boot/cursor manifest contains exactly telemetry and heartbeat. Cursor must equal maximum accepted sequence. New boot requires administrator authorization, rejects reused boot identity and supersedes prior session/boot; reconnect keeps same boot and cursors but creates a new session.

Consumer: F02 managed ingress rechecks mutable authority in its own transaction.

Tests/evidence: `iot/f02_ingest.py::_load_authority`.

Qualification: Lifecycle source reviewed; corresponding full session regression was not executed in R2.

### F02-binding

`Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/iot/f02_registry.py` @ `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`, blob `844c43acc52f9a2eabd18f9e79a4b569f92e823a`.

Symbols: `ChannelBinding`, `_inventory_ref`, `_scope_key`, `_register_binding`, `_invalidate_sessions`.

Server-owned channel metadata includes measurement type, native/canonical units, method and paired profile id/version. Inventory HW references are fingerprint-checked; synthetic-* references are separate. Resources use scoped pump/window keys; windows require a/b. Camera cannot bind main channels/resources; main cannot receive camera_capture. Binding change invalidates active session.

Consumer: F02 _channel_scope and _heartbeat_scope.

Tests/evidence: `iot/f02_ingest.py::_channel_scope`.

Qualification: Grant existence does not implement a capture lifecycle. No verified physical pin or source mapping follows from a binding.

### F02-replay

`Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/iot/f02_ingest.py` @ `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`, blob `8d42790ced6b202bf4705d02aaa2d951c66239d1`.

Symbols: `INGRESS_KINDS`, `_consume`, `_duplicate_or_conflict`, `_event_id_elsewhere`, `_persist_event`.

Only exact bytes carrier; explicit v3 telemetry/heartbeat. Authorization before duplicate disclosure; one BEGIN IMMEDIATE transaction. Same replay key + event id + content digest returns original receipt without refreshing time. Reused event id anywhere else under same environment/node is conflict, including another boot. First sequence may be nonzero with recorded gap from zero; higher gaps accepted atomically. Event, observations/heartbeat, gap, audit and cursor commit before durable receipt.

Consumer: Gateway.ingest -> managed ingress executor.

Tests/evidence: `docs/M3/central_integration/evidence/f02-b4/cp01-isolated-ingress/`.

Qualification: Exact original bytes are persisted; duplicate equality is canonical content identity, not comparison of raw serialization. DurableReceipt has no approved response-wire encoding. No power-loss guarantee established by these host checks.

### F02-normalization

`Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/iot/f02_ingest.py` @ `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`, blob `8d42790ced6b202bf4705d02aaa2d951c66239d1`.

Symbols: `PROFILE_AUTHORITY_PINS`, `_channel_scope`, `_normalization`.

Every telemetry channel needs current enabled binding and active grant; mixed-plot frame refused whole. Profile identity comes from registry, not payload. Pinned profile history must resolve active compatible measurement type/input unit. Only exact_units identity with matching declared/input/output units writes normalized value; other transforms remain raw_only or unsupported. Profile authority internal failure propagates.

Consumer: iot_observation persisted raw and normalized columns.

Tests/evidence: `iot/f02_ingest.py::_persist_event`.

Qualification: Scientific reference conversion support does not imply automatic generic numeric ingress conversion or physical/model eligibility.

### F03-intents

`Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/iot/f03_contracts.py` @ `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`, blob `ab9d924024ef977c4ec722ce3d1b76685e2aa7dd`.

Symbols: `INTENTS`, `RECEIPT_KINDS`, `_require_parameters`.

F03 intents are pump_run, pump_stop, window_state; receipts ack/result only. Pump runtime positive, window desired_state open/closed. Stop correlation may include stop_operation_id/version and original run command/event identities; these are F03 ledger fields, not new F01 fields.

Consumer: f03_wire maps to pump/run, pump/stop, window/set_state.

Tests/evidence: `iot/f03_wire.py`, `iot/f03_connected.py`.

Qualification: No camera intent or generic indicator intent. Full durable stop serialization/consumption audit still required.

### F03-wire-authority

`Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/iot/f03_connected.py` @ `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`, blob `5142eea4fbe6e0f22930fa40a75f48bc0f054faa`.

Symbols: `build_connected_command`, `expected_authority`, `verify_receipt_against_authority`.

Wire frame built from durable command; expected receipt digest comes from issued wire_sha256, not local F03 submission digest. An unbound command has no admissible receipt. Current trusted device identity adds checks beyond self-consistent sender claims.

Consumer: Gateway.admit_receipt.

Tests/evidence: `iot/f03_wire.py::WireBinding`.

Qualification: Only selected connected receipt implementation read; full receipt reconciliation/effect transaction review remains open.

### F03-outbox

`Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/iot/f03_outbox.py` @ `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`, blob `4b8340b90d7ecc807705814898e46f4e46e46a02`.

Symbols: `claim_next`, `SimulationDispatchAdapter`, `DispatchInterrupted`.

Conditional PENDING->CLAIMED update in transaction excludes competing claims; attempt and owner are durable. SENT means handed to transport, not execution. Interruption after send may leave CLAIMED/possibly sent; never infer exactly-once physical effects.

Consumer: Gateway dispatch and ContinuousRuntime drain.

Tests/evidence: `iot/f03_outbox.py::dispatch`.

Qualification: Full dispatch/retry/reservation source review remains open; module introduction describes historical CP02 simulation scope, not all later capabilities.

### F04-transport

`Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/iot/f04_transport.py` @ `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`, blob `b5697b7f196574902c817e9132558c091d704958`.

Symbols: `DELIVERY_KINDS`, `INBOUND_DELIVERY_KINDS`, `TransportDelivery`, `AuthenticatedPrincipalContext`.

Delivery kinds telemetry/heartbeat/ack/result/command; inbound excludes command and all capture/image/operation_evidence kinds. Trusted principal_context is separate from payload, observed topic, client id and properties.

Consumer: Gateway and ContinuousRuntime.

Tests/evidence: `tests/test_f04_transport.py`.

Qualification: 58 combined transport/verifier unit tests pass in R2, not broker integration qualification.

### F04-publisher

`Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/iot/f04_mqtt_adapter.py` @ `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`, blob `aafa8f1a1ddae00dd6e5f9ffbb58ac46ccd8443e`.

Symbols: `_read_trusted_envelope`, `_convert_trusted`, `dispatch`.

Trusted forwarding requires broker namespace, authenticated mapped publisher, prefix+source correspondence, strict base64 and length checks. Verifier binds exact payload/source topic; subscriber TLS identity is not publisher. Outbound QoS1 retain=false; PUBACK timeout indeterminate. MQTT3.1.1 refuses an expiry-bearing frame.

Consumer: BrokerVerifier and Gateway ingress/receipts.

Tests/evidence: `docs/M3/central_integration/evidence/f04/cp02-r2-trusted-publisher/01_TRUSTED_PUBLISHER_MECHANISM.md`.

Qualification: Loopback feasibility adapter, not approved deployment settings. Non-required legacy path exists and must not be mistaken for integrated trusted forwarding. Complete adapter/config audit pending.

### F04-broker

`Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/scripts/f04_broker/f04_identity_forward.c` @ `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`, blob `ece1136fb3cf18ca468fbe3227d6de5956810995`.

Symbols: `f04_cb_message`, `mosquitto_client_username`.

CP02-owned adapter reads broker publishing connection username; client id labelled caller-selected; forwards exact application bytes in base64. A7 primitive referenced read-only, not A7 authority imported.

Consumer: f04_mqtt_adapter trusted envelope.

Tests/evidence: `scripts/f04_broker/broker_harness.py`.

Qualification: Only header/mechanism and harness ACL ranges reviewed; full C allocation/property handling audit remains open. No plugin build or A7 campaign executed.

### F04-camera-gap

`Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/iot/f04_camera_node.py` @ `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`, blob `5dd07a894b0df2278c4438da5daa951b49d779db`.

Symbols: `CAPTURE_ADMISSION_BLOCKER`, `CameraNodeSimulator`.

Camera has independent node/boot/session/sequences. F01 capture_status builds/validates but no accepted connected durable admission owner; no F02 capture path/F03 capture intent. Synthetic bytes deliberately not JPEG, not stored, no diagnosis. Minimal amendment is G03 work.

Consumer: G03 dependency, not a P4 production amendment.

Tests/evidence: `tests/test_f04_camera_node.py`, `docs/M3/central_integration/evidence/f04/cp03-continuous-device-lifecycle/10_G7_PUMP_AND_WINDOWS.md`.

Qualification: Round-trip fallback checks kind and capture id only after standalone F01 validation, not the full public correlate_capture_claims target tuple. It must not become production authorization.

### F04-runtime-routing

`Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/iot/f04_runtime.py` @ `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`, blob `fc587b3d8435e917df64d41528c64356e211a083`.

Symbols: `_INGEST_KINDS`, `_RECEIPT_KINDS`, `_route_delivery`, `_receipt_source_id`.

Routes telemetry/heartbeat to Gateway.ingest and ack/result to Gateway.admit_receipt; other kinds refused. Receipt origin derives from server-recorded forwarding provenance and verified principal, not topic suffix. Gateway exception is a runtime failure, not a normal refusal.

Consumer: ContinuousRuntime.

Tests/evidence: `tests/test_f04_continuous_runtime.py`.

Qualification: Comment near _route_delivery mentioning capture_status camera path contradicts executable kind sets; executable sets and CAPTURE_ADMISSION_BLOCKER control. No complete runtime supervisor audit or rerun yet.

### Plan-G03-G04

`Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md` @ `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`, blob `dd0b05dd8c8dafb9057603d67d5ed5d7bf791ae3`.

Symbols: `sections 5, 6.7, 7.2, 8, 11, 12`.

G03 owns authenticated capture scheduling, protected actual JPEG storage/hash/durable receipt and independent inference jobs. G04 owns incidents, dedup, ack vs resolution, notification outbox and LED/buzzer intents. Yellow nonblocking 2s means durable upload receipt, never inference accuracy. Red fault/unsafe, green required healthy/fresh, buzzer critical/mute not resolution.

Consumer: Future embedded integration and G03/G04 services.

Tests/evidence: `iot/f04_camera_node.py::CAPTURE_ADMISSION_BLOCKER`.

Qualification: Plan obligations are not implemented connected command kinds. Full plan sections 4.2, 9 and historical M3-A–F review remain open; no package or production acceptance.

## Evidence categories

Connected broker tests in historical G7 are not this turn's execution and not ESP32 interoperability. G7 pump publication/ACK traverses broker/F02/F03; dual-window controls exercise actual domain simulation. G8 remains PARTIALLY_QUALIFIED: historical exact package/PTH/build-tool identities do not resolve GLVND 1.6.0 X11/XCB header debt. No canonical/native runtime qualification is claimed by this small Python 3.11 contract environment.

Historical G7/G8 exact paths are indexed with source blobs in CP01_R2_EVIDENCE_PINS.json. G7 simulated volume accounting does not turn raw pulses into measured litres; its thresholds are historical domain-profile examples, not proposed deployment safety thresholds.

## Explicit unfinished obligations

Complete full F03/F04 implementation and consumer/effect audit, scientific/profile/freshness vocabulary, actual workflow/model journey routing, full V3/V4 mandatory sections, A4 inventory/fixture reconciliation and applicable historical M3-A–F evidence. This is substantive progress, NOT CP01 completion. CP02 remains prohibited.
