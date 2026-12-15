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
| Existing vs proposed | **Proposed**: a bounded "notice/yellow" indicator may fire only after a durable upload receipt (P4 CAMERA_CAPTURE_STATE_MACHINE / P4-CAM-01): master-plan contract = nonblocking 2-second pulse after the backend durable upload receipt (pulse duration, not a delay). It is **never** inference completion and never from a contradiction/expired yellow. |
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

---

# CP02 additions (Directive 02) — all PROPOSED / NONDEPLOYABLE

## IF-P6-CP02-01 — Owner-provided capture admission context (`p6_capture_admission`)

| Field | Value |
|---|---|
| Source pin | P4 `CAMERA_IDENTITY_AND_CAPTURE_CONTRACT.md`, `FUTURE_G03_REQUIREMENTS.json`; F01 blob `33b3d633…` (unchanged) |
| Existing vs proposed | **Proposed** lane-local owner interface. `TrustedCaptureAdmission(context, scope, capture_id, expected_job_id, lease, capture_expires_at, authorization_expires_at, protocol_version, image_contract_version)`; `ResourceScope(tenant_id, farm_id, plot_id, crop)`; `LeaseState(lease_id, job_id, active, revoked, expires_at)`; `TrustedClock(utc_now)`. |
| Producer / consumer | Producer: future P5/G01 + G02 (owner). Consumer: `P6UploadIngestionService`. Fixture authority label `P6_FIXTURE_CAPTURE_AUTHORITY_NOT_DEPLOYED_G01_G02`. |
| Identity / scope / version / UTC | Scope/journal/expiry owned by owner; P6 compares claims and fails closed. Trusted UTC clock only; caller `sent_at` never authorization time. |
| Failure | Missing/unset/revoked/expired/mismatched → refusal codes (`NO_TRUSTED_ADMISSION_CONTEXT`, `MISSING_AUTHORITY_SOURCE`, `CAPTURE_EXPIRED`, …). |
| Authority boundary | P6 is not the auth authority; no G01/G02 fields added to F01 wire. |
| Required Central adoption | Publish canonical trusted-context/admission contract (P5/G01 + G02). |

## IF-P6-CP02-02 — Upload ingestion DTO/flow (`p6_upload_service`)

| Field | Value |
|---|---|
| Source pin | P2 `G03-IMAGE-UPLOAD-V1` (PROPOSED_MOCK_ONLY); F01 `ImageUpload`/`ImageReceipt`; P4 matrix |
| Existing vs proposed | **Proposed** lane-local isolated candidate: `P6UploadIngestionService.ingest(raw_envelope, raw_bytes, admission=…) → UploadResult`. |
| Identity / scope / version / UTC | Binds scope/device/capture/job/lease/versions; receipt includes UTC receipt time. |
| Idempotency | Same content retry → same receipt (`idempotent=True`); conflicting content → `CAPTURE_CONFLICT` + scoped `receipt_conflicts` audit. |
| Failure | Explicit reason codes; never false success; post-commit stored-byte readback check. |
| Authority boundary | Receipt stops at `DURABLE_UPLOAD_RECEIPT`; `inference_state=NOT_STARTED`; never `INFERENCE_JOB_COMPLETION`. |
| Required Central adoption | Approve DTO mapping to P2 response; adopt protected storage authority (P5/G01). |

## IF-P6-CP02-03 — CP03 inference handoff seam (PROPOSED, NOT EXECUTED)

| Field | Value |
|---|---|
| Source pin | model_registry active versions; P4 separate-transaction requirement |
| Shape | `handoff_version="p6-cp03-handoff/1.0"`, `classification="PROPOSED_NOT_EXECUTED"`, capture_id, receipt_id, protected_object_key, bytes_sha256, byte_length, media_type, scope, `expected_model_version`, job_id, lease_id, versions, `inference_state="NOT_STARTED"`, `requires_worker_revalidation` (worker must revalidate provenance/digest/identity/model qualification). |
| Failure | No labels/confidence/predictions produced by CP02; CP03 not authorized. |
| Required Central adoption | CP03 owner must adopt and revalidate provenance before any model execution. |

## IF-P6-CP02-04 — Retention interface proposal (`p6_retention_proposal`)

| Field | Value |
|---|---|
| Status | `PROPOSED_NOT_IMPLEMENTED_NOT_AUTHORIZED` (`p6-retention-proposal/1.0`). `retention_execution_is_not_available()` refuses; no deletion/scheduling. Orphan scan is read-only report. |
| Required Central adoption | Define retention ownership, approval, and deletion authority before any enforcement. |

## IF-P6-CP02-05 — P7 durable-receipt event proposal (`p6_p7_event_proposal`)

| Field | Value |
|---|---|
| Guarded ref | `event_name="G03.IMAGE_UPLOAD.DURABLE_RECEIPT"`, `status="PROPOSED_NOT_EMITTED_NOT_DELIVERED"`, requires durable receipt; `delivery_claimed=false`, `physical_actuation_claimed=false`, `yellow_led_claimed=false`, `inference_state="NOT_STARTED"`. |
| Boundary | Proposal only; no event publication, no delivery claim, no physical yellow LED/GPIO. P4 two-second yellow indication remains a proposal gated on durable receipt, never inference completion. |
| Required Central adoption | P7/G04 adopts event schema/wiring; P4 resolves indicator contract wording. |

## IF-P6-CP02-06 — Protected storage candidate (`p6_protected_storage`)

| Field | Value |
|---|---|
| Shape | `ProtectedByteStore` (private 0700 root; objects 0600; `objects/<tenant>/<farm>/<plot>/<crop>/<sha[:2]>/<sha>.jpg`; dir_fd+O_NOFOLLOW traversal; atomic write+fsync+replace; verify-existing; explicit corrupt/missing errors); `ReceiptStore` (SQLite `receipts` + `receipt_conflicts`; `synchronous=FULL`; idempotent/conflict). |
| Boundary | Disposable fixture adapter; no production DB/migrations committed. Authoritative protected storage owner remains P5/G01. |
| Required Central adoption | Confirm storage owner, path/symlink policy, retention lifecycle. |

---

# CP02-corrective additions (Directive 03) — all PROPOSED / NONDEPLOYABLE

## IF-P6-CP02-01 (REVISED) — Owner authority fixture + capture binding + lease renewal (`p6_capture_admission`)

| Field | Value |
|---|---|
| Source pin | P4 `CAMERA_IDENTITY_AND_CAPTURE_CONTRACT.md`, `FUTURE_G03_REQUIREMENTS.json`; F01 blob `33b3d633…` (unchanged) |
| Existing vs proposed | **Proposed** lane-local owner interface. `TrustedCaptureAdmission` now carries an independent `CaptureBinding(capture_id, resource_scope, job_id, lease_id, expires_at)` and MUST be verified against an `OwnerCaptureAuthorityFixture` (`DeviceEnrollment`, `CaptureRecord`, `LeaseRecord` with `superseded_by`, `deployments`) via `verify(admission, clock)`; `check_admission(admission, clock=, message=, authority=)` refuses `NO_TRUSTED_AUTHORITY` when no authority is supplied. |
| Lease renewal / reconnect semantics (PROPOSED, not invented production semantics) | `LeaseRecord.superseded_by` models a lease renewal for the same job+capture; the chain is followed and the effective lease decides active/revoked/expiry (a renewal does not invalidate an in-flight admission; a revoked/inactive/expired chain tail refuses). `lease_id` and `session_id` are NOT receipt identity fields so renewal + owner-supplied reconnect stay idempotent. **Recorded as a proposal pending G02/P5/G01 owner contracts.** |
| Clocks | `TrustedClock` (fixed), `ManualClock(utc_now)` with `.advance(seconds)` (deterministic expiry-between-admission-and-commit), `SystemUTCClock` (operational). No wall clock read elsewhere. |
| Read authorization | `check_read_authorization(admission, clock=, authority=) → AuthorizedScope(capture_id, scope, job_id, lease_id)` derives the scope from the authority's capture record (never the caller). |
| Commit boundary | `validate_admission_at_commit_boundary(admission, clock=, authority=)` runs inside the ReceiptStore transaction before INSERT. |
| Existing vs changed (direct) | The Directive 02 `TrustedCaptureAdmission` (without `binding`/`authority`) is **superseded**: R08 requires authority-backed verification. Fixture authority label unchanged (`P6_FIXTURE_CAPTURE_AUTHORITY_NOT_DEPLOYED_G01_G02`). |
| Required Central adoption | Publish canonical trusted-context/admission contract + authoritative enrollment/capture/lease records (P5/G01 + G02). |

## IF-P6-CP02-02 (REVISED) — Upload ingestion DTO/flow (`p6_upload_service`)

| Field | Value |
|---|---|
| Source pin | P2 `G03-UPLOAD-V1` (PROPOSED_MOCK_ONLY); F01 `ImageUpload`/`ImageReceipt`; P4 matrix |
| Shape | `P6UploadIngestionService(byte_store, receipt_store, clock, authority=…)`; `ingest(raw_envelope, raw_bytes, admission=…, authority=…) → UploadResult(async accepted, reason_code, receipt, stored, jpeg, inference_state, receipt_tier, idempotent, conflict_recorded, conflict_field, handoff)`. |
| Receipt identity policy | ONE policy `p6-receipt-identity/1.0` over 12 fields (`scope, capture_id, job_id, node_id, boot_id, binding_revision, protocol_version, image_contract_version, media_type, byte_length, bytes_sha256, storage_object_key`) shared by pre-check, transaction, retry result, scoped read and handoff; conflict audit row names `mismatch_field`. |
| Idempotency | Identical identity retry → same receipt (`idempotent=True`); any identity-field divergence → `CAPTURE_CONFLICT` (pre-check) or `CONFLICT` (transaction) + scoped audit; retry-result divergence → `RECEIPT_IDENTITY_MISMATCH`. |
| Read API | `read_scoped_bytes(*, admission, receipt_id=None, capture_id=None, authority=None) → bytes` — NO caller scope or receipt object; authority-derived scope; bounded ref; trusted receipt lookup; durable + correspondence + object-key + digest/length checks before bytes. |
| Commit boundary | `ReceiptStore.commit_or_get(..., precommit_check=…)` runs the final admission revalidation INSIDE `BEGIN IMMEDIATE`; refusal rolls back (`ReceiptPrecommitRefused`). |
| Authority boundary | Receipt stops at `DURABLE_UPLOAD_RECEIPT`; `inference_state=NOT_STARTED`; never `INFERENCE_JOB_COMPLETION`. |
| Required Central adoption | Approve DTO mapping to P2 response; adopt protected storage authority (P5/G01). |

## IF-P6-CP02-03 (REVISED) — CP03 inference handoff seam (PROPOSED, NOT EXECUTED)

| Field | Value |
|---|---|
| Shape | `handoff_version="p6-cp03-handoff/1.0"`, `classification="PROPOSED_NOT_EXECUTED"`, capture_id, receipt_id, protected_object_key, bytes_sha256, byte_length, media_type, scope, `expected_model_version`, job_id, lease_id, node_id, boot_id, binding_revision, protocol_version, image_contract_version, `receipt_identity_policy`, `receipt_identity_fields`, `receipt_status`, `authority_id`, `inference_state="NOT_STARTED"`, `requires_worker_revalidation` (now includes "durable receipt identity" and "owner authority scope correspondence"). |
| Readiness probe (read-only) | `evidence/CP02_CORRECTIVE/06_CP03_READINESS_PROBE.txt` — artifacts match registry; runtime (torch/ultralytics/numpy) absent; decision needed on runtime scope + qualified environment + inference-worker authority. |
| Failure | No labels/confidence/predictions produced; CP03 not authorized. |
| Required Central adoption | CP03 owner must adopt and revalidate provenance/digest/identity/authority/model qualification before any model execution. |

## IF-P6-CP02-06 (REVISED) — Protected storage candidate (`p6_protected_storage`)

| Field | Value |
|---|---|
| Shape | `ProtectedByteStore` — pre-existing root must be real 0700 owned by user (never silently chmodded; absent root created+verified; hostile umask fails closed); root `(dev,ino)` identity bound (`STORE_ROOT_REPLACED`); every descendant dir fstat-validated after `O_NOFOLLOW` (`SYMLINK_OR_NONDIR_ESCAPE`, `UNSAFE_DIRECTORY_*`); objects 0600 regular owned (`OBJECT_NOT_REGULAR`, `UNSAFE_OBJECT_*`); `_open_dir_chain` returns leaf-only fd and closes intermediates; confined read-only orphan scan. `ReceiptStore` — DB 0600 + `-journal/-wal/-shm` sidecars refused when symlink/non-regular/foreign/loose; DB `(dev,ino)` bound; `lookup_by_receipt_id`, `list_conflicts` (with `mismatch_field`), commit hooks `after_insert`/`precommit_check`; `RECEIPT_IDENTITY_FIELDS`/`identities_match` policy. |
| Boundary | Disposable fixture adapter; no production DB/migrations committed. Authoritative protected storage owner remains P5/G01. |
| Required Central adoption | Confirm storage owner, path/symlink/root-permission policy, retention lifecycle. |

---

# CP03 additions (Directive 04) — all PROPOSED / NONDEPLOYABLE

Every entry below is a **PROPOSED lane-local interface**. No other lane is modified and no entry is a
production contract. Source pins: F01 blob `33b3d633…` (unchanged); model_registry.json active v1;
`scripts/parallel/p6_camera_inference/p6_inference_worker.py` (candidate).

## IF-P6-CP03-01 — CP03 inference worker + handoff revalidation (`p6_inference_worker`, PROPOSED)

| Field | Value |
|---|---|
| Source pin | `p6-cp03-handoff/1.0` (CP02 seam); P4 `FUTURE_G03_REQUIREMENTS.json`; model_registry.json |
| Existing vs proposed | **Proposed** lane-local isolated candidate: `P6InferenceWorker(byte_store, receipt_store, job_store, clock, authority, predictor, service, worker_id, lease_ttl_seconds, max_attempts)`. `process(handoff, admission=…) → WorkerRun`; `accept_handoff(handoff, admission=…) → HandoffAcceptance`. |
| Handoff trust boundary | Handoff is a hint only. Authoritative receipt/bytes are re-read via CP02 `read_scoped_bytes` (authority-derived scope); 15 handoff fields compared against the receipt (`HANDOFF_RECEIPT_MISMATCH` names all differences); reread bytes length+digest re-verified; bytes re-validated via `JPEG.inspect_jpeg_bytes` (strict native ABI binding); model pin re-read from the active registry (`HANDOFF_MODEL_VERSION_MISMATCH` / `MODEL_VERSION_NOT_REGISTRY_ACTIVE`); handoff carrying any inference-result key refused (`HANDOFF_CARRIES_INFERENCE_RESULT`). |
| Identity / scope / version / UTC | Deterministic `job_id = "infjob-" + sha256(rfc8785({worker_protocol_version, handoff_version, receipt_id, capture_id, scope, bytes_sha256, byte_length, expected_model_version, receipt_identity_policy}))` — independent of clock/worker/process. Scope comes from the authoritative receipt/authority. UTC from the trusted clock only. |
| Durable job states | `PENDING, CLAIMED_OR_RUNNING, RETRY_PENDING, SUCCEEDED, INCONCLUSIVE, UNAVAILABLE_OR_DEGRADED, TERMINAL_FAILURE`; terminal = {SUCCEEDED, INCONCLUSIVE, TERMINAL_FAILURE}; claimable = {PENDING, RETRY_PENDING, UNAVAILABLE_OR_DEGRADED}. |
| Lease / fencing | `claim()` increments monotonic `fencing_token` + `attempt`, records `lease_id`/`worker_id`/`lease_expires_at_utc`; `complete()` re-checks state, token (`FENCED_OUT`), lease (`LEASE_EXPIRED_FENCED_OUT`) and payload correspondence inside `BEGIN IMMEDIATE`; `recover_expired(now)` → RETRY_PENDING. |
| Exactly-once | **Terminal publication** is exactly-once (`inference_results` PK `job_id`, same transaction as terminal flip → `ALREADY_TERMINAL`/`ALREADY_PUBLISHED`). **Exactly-once computation is NOT claimed**: a lease takeover can run the predictor twice; only the first fenced terminal publication is accepted. |
| Result provenance | Immutable payload + `result_digest = sha256(rfc8785(payload minus result_digest))`: job/capture/receipt ids, scope, crop, JPEG sha+len+media_type+key, registry pin (registry file sha, key, version, weights/detector sha), artifacts shas (weights, detector, class_names, implementation, frozen_policy, portable_preprocessing), class_map sha, preprocessing spec sha, policy (release_status + frozen_policy sha), runtime identity (python/platform/packages/decoder/decoder_abi/cpu_policy/torch flags), attempt(number, fencing_token, worker_id, lease_id, UTC start/complete), verbatim `prediction` (or null) + `decode`, `failure`, explicit `execution_class` (`ACTUAL_APPROVED_MODEL_EXECUTION` or `SYNTHETIC_FIXTURE_CONTROL`). |
| Failure / degradation | `UNAVAILABLE_OR_DEGRADED` for missing runtime/model (re-claimable, no result); `TERMINAL_FAILURE` for contract violations / exhausted attempts (prediction null); `INCONCLUSIVE` for model abstention (null label, 0.0 confidence); no fabricated labels/confidences; no actuation. |
| Authority boundary | Candidate only; P6 is not the authority; no production claim; predictions are development-stage and authorise nothing. |
| Required Central adoption | Approve CP03 worker contract, job-state/fencing semantics, result schema, and handoff revalidation list. |

## IF-P6-CP03-02 — Inference-job storage + lease proposal to G02 (`CaptureBinding`/lease owner)

| Field | Value |
|---|---|
| Source pin | P4 `CAMERA_CAPTURE_STATE_MACHINE.md`; F01 `capture_request`; CP02 `IF-G02-01` |
| Existing vs proposed | **Proposed to G02**: inference-job lease/fencing semantics (monotonic fencing token, attempt increment, lease TTL, takeover on expiry, recovery to RETRY_PENDING) as a candidate model for G02's capture-job lease/retry owner. `InferenceJobStore` (`inference_jobs`, `inference_job_attempts`, `inference_results`, `inference_job_events`) is lane-local and NOT a G02 store. |
| Identity / scope / version / UTC | Job identity derived from the durable receipt (deterministic), never from wall clock or worker id; attempts/events carry UTC from the trusted clock. |
| Idempotency / dedup | Same job id from any process; second claim while a lease is live → `LEASE_HELD`; stale fence → `FENCED_OUT`; terminal job never re-claimed/re-published. |
| Failure / degradation | Model/runtime unavailable → `UNAVAILABLE_OR_DEGRADED` (re-claimable); lease expiry → recoverable; attempts exhausted → `TERMINAL_FAILURE`. |
| Authority boundary | G02 owns capture-job leases/retry; P6 CP03 proposes an inference-job lease shape only. |
| Required Central adoption | G02 to publish canonical lease/fencing/retry contract; P6 worker to consume owner lease fields instead of its lane-local claims. |

## IF-P6-CP03-03 — Inference job status DTO proposal to P2 (pending/available/inconclusive/failed)

| Field | Value |
|---|---|
| Source pin | P2 `G03-DISEASE-JOB-V1`, `G03-CAMERA-CAPTURE-STATUS-V1` (PROPOSED_MOCK_ONLY) |
| Existing vs proposed | **Proposed to P2**: map durable job states to a status DTO — `PENDING`/`CLAIMED_OR_RUNNING` → pending; `SUCCEEDED` → available (label + confidence from the verbatim model output); `INCONCLUSIVE` → inconclusive (null label, 0.0 confidence); `UNAVAILABLE_OR_DEGRADED` → unavailable (retryable); `TERMINAL_FAILURE` → failed (reason code, no label). |
| Identity / scope / version / UTC | `job_id` deterministic; `capture_id`/`receipt_id` correlation; `scope` UNIT mapping owned by P2; UTC start/complete instants; `result_digest` for integrity. |
| Idempotency / dedup | Read-only status; job/result dedup by `job_id` PK; second terminal publication refused. |
| Failure / degradation | Explicit unavailable/pending/failed/inconclusive; never collapse receipt into diagnosis; never fabricate a label/confidence; no automatic treatment (`automatic_treatment=false` semantics preserved by rules bridge). |
| Authority boundary | Client never duplicates inference; confidence from real model only; diagnosis remains unconfirmed (agronomist_approved false). |
| Required Central adoption | P2 to approve the status enum mapping and inconclusive/unavailable semantics. |

## IF-P6-CP03-04 — Inference-status event proposal to P7/G04 (extends CP01 `camera.inference_status`)

| Field | Value |
|---|---|
| Source pin | CP01 `IF-P7/G04-01` (`camera.inference_status`); P2 `G03-DISEASE-JOB-V1` |
| Existing vs proposed | **Proposed to P7/G04**: `camera.inference_status` event carrying `job_id`, `capture_id`, `receipt_id`, `state` (one of the terminal job states or `UNAVAILABLE_OR_DEGRADED`), `result_digest`, `attempt`, UTC; status `PROPOSED_NOT_EMITTED_NOT_DELIVERED`. |
| Identity / scope / version / UTC | Unique by `job_id` + `result_digest`; scope carried as in P2; UTC from trusted clock. |
| Idempotency / dedup | Repeated readback of the same terminal result does not re-emit; event id = hash(job_id, result_digest). |
| Failure / degradation | A degraded/unavailable camera must not imply irrigation/ventilation is blocked; no LED/actuator drive; event is advisory only. |
| Authority boundary | P6 proposes the event; P7/G04 owns delivery/ack/mute/resolution. No delivery/LED claim. |
| Required Central adoption | P7/G04 to approve event schema, severity/dedup/ack ownership, and whether inference status is emitted. |

---

# CP04 (Directive 05 Part B) — camera lifecycle interface proposals (all PROPOSED)

## IF-P6-CP04-01 — Camera-job interface / lifecycle seam proposal to G02

| Field | Value |
|---|---|
| Source pin | CP02 capture-job/lease fixture (`P6_FIXTURE_CAPTURE_AUTHORITY_NOT_DEPLOYED_G01_G02`); `FUTURE_G03_REQUIREMENTS.json` |
| Existing vs proposed | **Proposed to G02**: a reusable camera lifecycle seam (`run_once`/`drain`/`poll_due`) over owner-supplied `CameraJobRecord`s with `trigger` ∈ {scheduled, on_demand}. G02 owns the canonical capture scheduler/job source; P6 supplies the bounded seam and a lane-local fixture (`P6_FIXTURE_CAMERA_JOB_INTERFACE_NOT_DEPLOYED_G02_G03`). |
| Identity / scope / version / UTC | One record per (capture_id, capture_job_id, lease_id); scope + protocol version pinned; owner UTC `due_at_utc` for scheduled jobs; UTC from the trusted clock only. |
| Idempotency / dedup | Re-running a record reuses the committed durable receipt (one receipt per capture) and the deterministic inference job (one job per receipt); conflicts are refused, never overwritten. |
| Failure / degradation | Explicit lifecycle states (CAPTURE_REQUESTED / CAPTURE_IN_PROGRESS / CAPTURE_FAILED / CAMERA_DEGRADED / CAPTURE_STATUS_TIMEOUT / CAPTURE_REQUEST_EXPIRED / CAPTURED_NOT_STORED / UPLOAD_REJECTED / DURABLE_RECEIPT_STORED / INFERENCE_JOB_REGISTERED / INFERENCE_TERMINAL_RESULT_PERSISTED / INFERENCE_UNAVAILABLE_OR_DEGRADED / INFERENCE_TERMINAL_FAILURE); timeout fabricates nothing. |
| Authority boundary | G02/G01 own capture authority, device enrollment and capture job/lease; P6 lane-local fixtures stand in pending adoption. |
| Required Central adoption | G02 to publish the canonical camera-job interface; P6 replaces the fixture. |

## IF-P6-CP04-02 — Lifecycle event proposal to P7/G04 (4 events) + yellow-LED policy proposal

| Field | Value |
|---|---|
| Source pin | CP01 `IF-P7/G04-01` (`camera.inference_status`); CP02 `p6_p7_event_proposal` (`G03.IMAGE_UPLOAD.DURABLE_RECEIPT`); CP03 `IF-P6-CP03-04` |
| Existing vs proposed | **Proposed to P7/G04**: four lifecycle events — `G03.CAMERA.CAPTURE_REQUESTED`, `G03.CAMERA.DURABLE_UPLOAD_RECEIPT`, `G03.CAMERA.INFERENCE_STATUS_OR_RESULT`, `G03.CAMERA.CAMERA_FAILURE_OR_DEGRADED`; status `PROPOSED_NOT_EMITTED_NOT_DELIVERED`. Yellow-LED policy proposal: verified durable receipt only; approved contract wording = nonblocking 2-second PULSE after backend durable upload receipt (pulse DURATION, not a delay — Directive 05-R1 reconciliation, `YELLOW_POLICY_PULSE_SECONDS=2.0`, `pulse_seconds` + `nonblocking`); never metadata-only/uncommitted/conflicting/inference-derived; a trusted clock before the commit instant fails closed (`YELLOW_TIME_BEFORE_COMMIT`); never GPIO. |
| Identity / scope / version / UTC | `dedup_key = sha256(rfc8785(trusted identity fields))` — no wall clock, no random value, no untrusted input; scope carried as in P2. |
| Idempotency / dedup | Re-observing the same durable fact yields the same dedup key; adopting consumer deduplicates exactly. |
| Failure / degradation | A durable receipt is NOT inference completion; a degraded camera is advisory only and must not block irrigation/ventilation; no LED/actuator drive from P6. |
| Authority boundary | P7/G04 owns event schema/delivery/ack/mute/resolution and any physical LED owner decision; P6 proposes shapes only. |
| Required Central adoption | P7/G04 to approve the four event shapes, dedup ownership and yellow policy; P6 emits nothing. |

## IF-P6-CP04-03 — Retention proposal usage to Central/P5/G01

| Field | Value |
|---|---|
| Source pin | CP01 `p6_retention_proposal` (`RETENTION_NOT_IMPLEMENTED_PROPOSAL_ONLY`) |
| Existing vs proposed | **Proposed**: `Cp04LifecycleRetentionPolicyProposal` (owner-supplied durations per subject class: lifecycle_observation, inference_result_payload, durable_receipt, protected_byte_object, inference_job_row) + `dry_run_evaluate` (report-only; `deletions_performed=0`, `mutated_anything=False`); status `PROPOSED_NOT_IMPLEMENTED_NOT_AUTHORIZED`. |
| Identity / scope / version / UTC | Policy keyed by scope + subject_class; ages computed from owner-verified subject timestamps and the trusted clock; a missing timestamp is never guessed. |
| Idempotency / dedup | Report-only; no state mutation; re-running yields the same eligibility report for the same inputs. |
| Failure / degradation | A missing/None owner duration stays unconfigured; CP04 invents no retention duration; no deletion ever occurs. |
| Authority boundary | Central/P5/G01 own any retention executor and policy approval; P6 supplies a proposal + dry-run only. |
| Required Central adoption | Central/P5/G01 to decide retention policy, durations and executor ownership. |
