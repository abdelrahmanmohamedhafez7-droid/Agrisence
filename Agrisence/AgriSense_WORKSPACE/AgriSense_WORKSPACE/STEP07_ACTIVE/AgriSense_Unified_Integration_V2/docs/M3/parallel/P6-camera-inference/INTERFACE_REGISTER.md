# P6 CP01 — Versioned Interface Register (PROPOSED; not approved production contracts)

All entries are **PROPOSED / NONDEPLOYABLE**. No other lane is modified. Central adoption work is required before any becomes a contract. Source pins refer to immutable commits/blobs.

Common rules across every proposal:
- Identity: trusted principal/scope owned by P5/G01; device identity per F01/F04; P6 never infers authorization from caller-controlled fields.
- Version: explicit protocol/version selection (F01 `f01-msg/1.0|2.0|3.0`); no negotiation or silent fallback.
- UTC: explicit-offset timestamps; `-00:00` unknown offset rejected by F01 validator.
- Idempotency/dedup: owned by the durable G03 owner (future G02/P6 CP02), never inferred from metadata.
- Failure/degradation: unavailable optional camera must not block unrelated irrigation or ventilation.
- Authority boundary: metadata claim ≠ authenticated device ≠ actual bytes ≠ durable receipt ≠ inference completion.

---

## IF-P5/G01-01 — Trusted principal, scope context, auth ownership

| Field | Value |
|---|---|
| Source pin | F01 blob `33b3d633…`; P4 `CAMERA_IDENTITY_AND_CAPTURE_CONTRACT.md`; P2 `G01-AUTH-LOGIN-V1` (proposed) |
| Existing vs proposed | **Proposed**: owner-supplied `TrustedPrincipalContext` semantics (deployment, node_id, boot_id, binding_revision, session_id, capture_id, authority_source). P6 CP01 uses an opaque frozen object; it is NOT a certificate or live-session proof. |
| Producer / consumer | Producer: P5/G01 + F04 trusted transport. Consumer: P6 upload/gateway. |
| Identity / scope / version / UTC | Owner establishes current session/credentials/recipient/scope; P6 compares claims only. Expiry owned by G01/G02 (not parsed by P6 in CP01). |
| Idempotency / dedup | N/A here; session binding is one input. |
| Failure / degradation | Missing/expired scope => reject upload; camera unavailability must not block irrigation/ventilation. |
| Authority boundary | P6 must NOT be the auth authority; must not mint sessions/credentials. |
| Required Central adoption | Define canonical trusted-context object and authoritative protected storage access policy (P5/G01). |

## IF-P5/G01-02 — Authoritative protected storage and scoped retrieval

| Field | Value |
|---|---|
| Source pin | P4 `FUTURE_G03_REQUIREMENTS.json` (durable scoped storage), `IMAGE_TRANSFER_AND_RECEIPT_MATRIX.json` |
| Existing vs proposed | **Proposed**: scoped protected byte store keyed by capture_id + content digest; no path traversal/symlink escape/public raw path; access-controlled retrieval. |
| Producer / consumer | Producer: P6 CP02 storage candidate (lane-local). Owner/authority: P5/G01. |
| Identity / scope / version / UTC | Must bind store object to trusted scope + capture identity. |
| Idempotency / dedup | Same valid content retry returns same receipt; conflicting content rejected. |
| Failure / degradation | Storage failure => no durable receipt; no inference for rejected bytes. |
| Authority boundary | P6 implements candidate; P5/G01 owns auth and authoritative storage boundary. |
| Required Central adoption | Confirm protected storage owner and retrieval API authority; define path/symlink policy. |

## IF-G02-01 — Scheduled/on-demand capture job interface

| Field | Value |
|---|---|
| Source pin | P4 `FUTURE_G03_REQUIREMENTS.json` (capture identity+authorization+expiry); P4 `CAMERA_CAPTURE_STATE_MACHINE.md` |
| Existing vs proposed | **Proposed**: `CaptureBinding` (capture_id, resource_scope, job_id, lease_id, expires_at). F01 `CaptureRequest` only has capture_id/expires_at; no crop/resource fields invented. |
| Producer / consumer | Producer: G02 scheduler. Consumer: P6 capture/upload, P4 camera node. |
| Identity / scope / version / UTC | Job identity, lease and retry semantics owned by G02; absolute expiry mandatory; immutable operation correlation. |
| Idempotency / dedup | One durable capture id, expiry, one-time transition; duplicate identical capture returns no new output; changed identity under same capture_id conflicts. |
| Failure / degradation | Expired capture rejects upload; unknown capture rejects. |
| Authority boundary | P6 does not own scheduler; G02 owns job lease/retry. |
| Required Central adoption | Publish capture job contract (identity, lease, retry, expiry). |

## IF-P2-01 — Image upload receipt semantics

| Field | Value |
|---|---|
| Source pin | P2 `G03-IMAGE-UPLOAD-V1` (PROPOSED_MOCK_ONLY, `POST /api/v2/units/{unit_id}/disease/uploads`, 201); F01 `ImageUpload`/`ImageReceipt` |
| Existing vs proposed | **Proposed**: receipt is receipt-only; never implies inference. Response maps to F01 `ImageReceipt.status=durable` + receipt_id. |
| Producer / consumer | Producer: P6 G03 upload owner. Consumer: P2 Flutter (SCR-G02). |
| Identity / scope / version / UTC | Scope UNIT; authenticated; receipt carries capture_id/media_type/byte_length/bytes_sha256/receipt_id. |
| Idempotency / dedup | Idempotent per contract; same content retry returns same receipt; conflict => explicit error. |
| Failure / degradation | failure/unavailable envelopes; receipt absent until durable. |
| Authority boundary | Client never runs inference locally; receipt ≠ diagnosis. |
| Required Central adoption | Approve DTO fields and map F01 metadata to P2 response. |

## IF-P2-02 — Image and inference status DTOs (unavailable/pending/failed/inconclusive)

| Field | Value |
|---|---|
| Source pin | P2 `G03-DISEASE-JOB-V1`, `G03-CAMERA-CAPTURE-STATUS-V1`, `G01-IMAGE-HISTORY-V1` (PROPOSED_MOCK_ONLY) |
| Existing vs proposed | **Proposed**: distinct states requested/pending/captured/failed/blocked; inconclusive prediction has no label/confidence. |
| Producer / consumer | Producer: P6/G03 + model owner. Consumer: P2 Flutter (SCR-G01, SCR-G03). |
| Identity / scope / version / UTC | Scope UNIT; job_id/capture_id correlation; UTC timestamps. |
| Idempotency / dedup | Reads are not idempotent-mutating; job dedup owned by G02/P6. |
| Failure / degradation | unavailable/pending/failed/inconclusive explicit; never collapse receipt into diagnosis. |
| Authority boundary | Client never duplicates inference; confidence from real model only. |
| Required Central adoption | Approve status enum mapping and inconclusive semantics. |

## IF-P4-01 — ESP32-CAM capture command, status, authenticated JPEG upload, correlation

| Field | Value |
|---|---|
| Source pin | P4 `CAMERA_IDENTITY_AND_CAPTURE_CONTRACT.md`, `IMAGE_VALIDATION_AND_TRANSFER_REQUIREMENTS.md`, `WIRE_MESSAGE_CONTRACT_REFERENCE.md`; F01 v1/v2/v3 kinds |
| Existing vs proposed | **Existing (F01)**: capture_request/capture_status/image_upload/image_receipt structural kinds. **Proposed**: authenticated HTTPS raw-JPEG upload separate from MQTT; MQTT image_upload is metadata, never bytes. |
| Producer / consumer | Producer: P4 ESP32-CAM node. Consumer: P6 G03 upload/storage. |
| Identity / scope / version / UTC | Independent camera node/boot/session/sequences; exact capture_id correlation; absolute expiry mandatory. |
| Idempotency / dedup | Duplicate identical capture returns no new output; changed identity conflicts; no blind replay after restart (P4 R2). |
| Failure / degradation | definite refusal vs indeterminate; contradiction requires reconciliation, never yellow. |
| Authority boundary | No physical capture claimed; no GPIO; no endpoints invented. |
| Required Central adoption | Approve HTTPS upload endpoint/auth/transport and device provisioning; resolve UNRESOLVED_CAMERA_CONFIGURATION. |

## IF-P4-02 — Upload receipt indication semantics (proposed two-second yellow)

| Field | Value |
|---|---|
| Source pin | P4 `CAMERA_CAPTURE_STATE_MACHINE.md`, `CAMERA_RECOVERY_MATRIX.json`, `CS-…` indicator rows; CAMERA_IDENTITY contract |
| Existing vs proposed | **Proposed**: a bounded "notice/yellow" indicator may fire only after a durable upload receipt (P4 CAMERA_CAPTURE_STATE_MACHINE / P4-CAM-01). It is **never** inference completion and never from a contradiction/expired yellow. |
| Producer / consumer | Producer: P6 durable receipt owner (future). Consumer: P4 indicator HAL (device) and P7/G04 events. |
| Identity / scope / version / UTC | Bound to exact receipt_id + capture_id; monotonic qualified time required (P4-CAM-02). |
| Idempotency / dedup | Repeated receipt does not re-fire indicator; contradiction does not produce yellow. |
| Failure / degradation | Expired/unqualified time => no yellow; failure preserved. |
| Authority boundary | Recommendation to P7/P4; P6 only proposes the event, not the hardware action. |
| Required Central adoption | Reconcile exact P4 contract wording before any proposal to P7. |

## IF-P7/G04-01 — Event proposals (capture request, durable receipt, inference status, camera failure/degraded)

| Event (PROPOSED) | Source pin | Producer | Trigger | Must NOT imply |
|---|---|---|---|---|
| `camera.capture_requested` | F01 capture_request; P4 camera contract | G02/P6 (future) | Durable capture job created | that capture occurred or bytes exist |
| `camera.upload_receipt_durable` | F01 image_receipt durable; P4 matrix | P6 CP02 owner (future) | Durable protected receipt recorded | inferenc e completion or diagnosis |
| `camera.inference_status` | P2 G03-DISEASE-JOB-V1; R5 advisory | P6 CP03 owner (future) | Real model run completed/failed/inconclusive | actuator/chemical permission |
| `camera.failure_or_degraded` | P4 CAMERA_RECOVERY_MATRIX; P4 degraded camera | P6/P4 (future) | Camera missing/unavailable/failed | that irrigation/ventilation is blocked |

- Each event must carry identity/scope/version/UTC, be idempotent by unique event id, and fail closed.
- P6 does not emit these in CP01.
- Required Central adoption: event schema, severity/dedup/ack/mute/resolution ownership in G04 (P7).
