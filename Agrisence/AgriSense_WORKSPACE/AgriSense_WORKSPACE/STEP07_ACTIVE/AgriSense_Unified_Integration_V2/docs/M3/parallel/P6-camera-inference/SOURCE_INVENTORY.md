# P6 CP01 — Authoritative Source Inventory

ACTIVE_ROOT = `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/`
All blob SHAs are Git blob OIDs at the stated subject. SHA-256 is over the working file at the current base unless noted.

## A. Frozen F01 contract (reused directly, unmodified)

| Path | Blob | SHA-256 | What it provides | Existing tests | Status |
|---|---|---|---|---|---|
| `iot/f01_contracts.py` | `33b3d6330de56f6df14e97790a25e30c21a0f45f` | `2798037d…a58452` | `CaptureRequest`, `CaptureStatus`, `ImageUpload`, `ImageReceipt`, `correlate_capture_claims`, `correlate_image_claims`, `MAX_IMAGE_BYTES_V2 = 15*1024*1024`, strict JSON/JCS validation, v1/v2/v3 selection | `tests/test_f01_d1_contracts.py`, `test_f01_d2_contracts.py`, `test_f01_e2a_contracts.py`, `test_f01_e2b_artifacts.py`, `test_f01_e2r1_contracts.py` (601 tests, all pass) | Accepted/frozen; identical blob at base and General Central `9113d3a` |
| `tests/fixtures/f01_d2/positive.json` | `f72c7ce794d1a4dcc998c8583a3b80e8672643c2` | `0ce3aa0f…` | Accepted synthetic v1 vectors incl. capture_request/status/upload/receipt | used by `test_f01_d2_contracts.py` | Accepted |
| `tests/fixtures/f01_e2a/positive.json` | `8c903654e574c65b556e6290684cea2f622e4ec1` | `aa28b483…` | Accepted synthetic v2 vectors | used by `test_f01_e2a_contracts.py` | Accepted |
| `tests/fixtures/f01_e2r1/positive.json` | `c77b0b094095ad71a545cfb891a10e108b5fd076` | `116edfbb…` | Accepted synthetic v3 vectors | used by `test_f01_e2r1_contracts.py` | Accepted |
| `requirements-contract-tests.txt` | `c027638c0965dd09549b096b8299859568c10913` | `cf622f25…` | Contract-test pins | — | Read-only reference (venv built from it; file not modified) |

### F01 boundary semantics verified from source (not assumed)
- `MAX_IMAGE_BYTES_V2 = 15 * 1024 * 1024 = 15728640`.
- v2 and v3 reject `image_upload`/`image_receipt` with `byte_length > MAX_IMAGE_BYTES_V2`; **v1 does not apply this cap** (verified: v1 accepts 15728641).
- `media_type` is `image/jpeg` only in all versions; `byte_length` must be a positive integer (`0` rejected; `bool` rejected); `bytes_sha256` must be lowercase 64-hex.
- `image_receipt.status` vocabulary is closed to `durable`; `capture_status.status` ∈ {capturing, captured, failed, unknown}.
- `validate_message` requires an explicitly selected `protocol_version`; an unsupported expected version is rejected. Wrapper `sha256` is `sha256(rfc8785(content))`. The validator is explicitly "a structurally valid claim; not a verified identity or authorization".
- Correlation helpers compare claims only; `correlate_capture_claims(request, status|upload)` and `correlate_image_claims(upload, receipt)` do not prove bytes, durability, or inference.

## B. Existing camera/inference implementation (read-only reuse inventory)

| Path | Blob | SHA-256 | Role | Tests | Status / gaps |
|---|---|---|---|---|---|
| `iot/f04_camera_node.py` | `5dd07a894b0df2278c4438da5daa951b49d779db` | `7d2fc2e7…` | F04 CP03 **camera-node simulator**: independent node/boot/session/sequences, emits F01 frames, `CAPTURE_ADMISSION_BLOCKER` | `tests/test_f04_camera_node.py` (10 tests: 9 pass, 1 skip) | Simulator only. No real JPEG, no storage, no diagnosis. Records `CAPTURE_ADMISSION_BLOCKER`: `f04_transport.INBOUND_DELIVERY_KINDS` excludes `capture_status`; F02 has no capture path; F03 `INTENTS` has only pump/window. No accepted connected capture consumer. |
| `agrisense/images.py` | `c8f9461a1f1ee5f4217c3cfd761b1f13c8ba80ed` | `fdaf1aa3…` | Existing safe upload validation: JPEG/PNG Pillow decode, ≤15 MiB, ≤20 Mpx, side ≥96 px, EXIF transpose, RGB | used by API tests | Reusable validator **for JSON multipart path**, but NOT F01 `image/jpeg`-only wire semantics and not a protected-storage/durable-receipt/inference owner. P4 records backend PNG capability does not widen camera wire MIME. |
| `agrisense/adapters.py` | `b6fd0b882987e8e1d9912ad3c28a16f5e2ed8ef7` | `765b8f0e…` | Model registry adapter selection; `ModelUnavailable`, `PredictionContractError` | tests_disease / API tests | Actual inference requires torch/ultralytics (not installed here); no model executed in CP01. |
| `model_registry.json` | `0b002bfc617017c78a62a191ca0b6881887b97ac` | `293a9628…` | Active v1 for cucumber & tomato, class lists, preprocessing, weights SHA-256 | — | Registry present; artifacts verified below |
| `models/cucumber/v1/bestmodel.pt` | `7318acfb55f0987c24f28b33ef70949aa4afe6c9` | `22b80a15…` (matches registry) | Approved cucumber classifier weights (16,367,321 bytes) | — | In-tree blob (not LFS pointer); **not executed** |
| `models/cucumber/v1/lesion_detector_yolo11n.pt` | `712ea9fe51aa3c62c84ef50bd601729018afd0ed` | `15d4399e…` (matches) | Approved YOLO11n detector (5,505,178 bytes) | — | In-tree; not executed |
| `models/tomato/v1/best_finetuned_model.pth` | `1bce4e15284ded3113aa7de32f92f1651bbe740d` | `b5c498e2…` (matches) | Approved tomato classifier (16,384,581 bytes) | — | In-tree; not executed |
| `models/cucumber/v1/frozen_policy.json` | `f2d635bc13743f8de803296b793bea57e32f4c10` | `1e2df3ac…` | Classifier/detector/fusion/OOD policy, `evidence` block, `ood_gate_validation_failed: true`, not certified for unusable input | — | Accepted; honest limitations recorded |
| `models/cucumber/v1/package_manifest.json` | `6d84742c8572ce076800747729aea78cc5912b97` | `b9c8f8b0…` | Package SHA-256 map | — | Present |
| `models/cucumber/v1/inference.py` | `1897459e860a7e8bb5e4cc801455b20a3887674a` | `a78522ba…` | Original category inference | — | Requires ultralytics+torch; not executed |
| `models/tomato/v1/class_names.json` | `07b75ac85dae9a78a67a0f1de638f1152305a13b` | `ff1c1c86…` | 10 tomato classes | — | Present |
| `docs/M3/M3_B_MODEL_RUNTIME_MATRIX.md` | `0de23ab1a9aa4066b49e11e15dc66d0726335db6` | `3a3324d0…` | Historical real-inference runtime matrix | — | Historical evidence, not this environment |
| `docs/M3/M3_B_REAL_INFERENCE_EVIDENCE.md` | `2236dc628771335104a92facdc9887d8866e6bf8` | `6cd5226a…` | Real weights executed on synthetic inputs; explicit "no real leaf photographs in repo" | — | Historical evidence label `VERIFIED REAL INFERENCE (mechanism) / synthetic input` |
| `docs/M3/M3_F_F01_E2_R1_FINAL_CONTRACT_EVIDENCE.md` | `382b7061934969c14bd296bb988db4f8a73d36bc` | `6c68808b…` | F01 final contract evidence | — | Accepted |

## C. Immutable cross-lane anchors (read at pinned refs, not copied into P6)

| Source | Commit | Tree | Relevant content |
|---|---|---|---|
| P1_FINAL | `ad830a796473485dc0ca9c15db4dd8ba842e5fb4` | `3fa9e9d8…` | `docs/M3/parallel/P1-runtime/**`; qualified runtime identity (CPython 3.12.12 custom build) — historical, absent in this sandbox |
| P1_EXECUTABLE_ENTRY | `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` | `00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7` | Pinned executable subject of P1 runtime campaign |
| P2_FINAL | `671ed4c3ef2ec709da2245917de54b82f2332293` | `ad2072fb…` | `P2-flutter/FUTURE_CONTRACTS.md`: proposed `G03-CAMERA-CAPTURE-V1`, `G03-CAMERA-CAPTURE-STATUS-V1`, `G03-IMAGE-UPLOAD-V1`, `G03-DISEASE-JOB-V1`, `G01-IMAGE-HISTORY-V1`; PROPOSED_MOCK_ONLY |
| P3_FINAL | `e155d5a2b575226762674164532890c95c225ed9` | `35c087b5…` | Engineering GUI mock acceptance; read-only adapter allowlist |
| P4_FINAL | `916d80ad08307e345d620b7474284710567bb830` | `757563ce…` | `P4-embedded/camera/**`: `FUTURE_G03_REQUIREMENTS.json`, `IMAGE_TRANSFER_AND_RECEIPT_MATRIX.json`, `IMAGE_VALIDATION_AND_TRANSFER_REQUIREMENTS.md`, `CAMERA_IDENTITY_AND_CAPTURE_CONTRACT.md`, `FUTURE_CAMERA_ALERT_CONTRACTS.md`, `CAMERA_CAPTURE_STATE_MACHINE.md`, `UNRESOLVED_CAMERA_CONFIGURATION_TEMPLATE.json` |

### P4 camera requirements summary (verbatim facts, not invented)
- `FUTURE_G03_REQUIREMENTS.json`: namespace `PROPOSED_NONDEPLOYABLE`, owner `GENERAL_CENTRAL`, status `PENDING_NOT_IMPLEMENTED_NOT_ACCEPTED`; requirements: durable scoped capture identity+authorization+expiry; bounded streamed JPEG bytes validation+hash+storage; identity-correlated idempotent durable receipt; separate inference job and crop/model eligibility; bounded retry/restart/retention/access policy.
- `IMAGE_TRANSFER_AND_RECEIPT_MATRIX.json`: layered facts vs non-proofs (capture_buffer, JPEG_metadata, actual_bytes, upload_request, durable_receipt, inference_eligibility, prediction); backend limits `max_file_bytes=15728640`, `max_pixels=20000000`, `min_side_pixels=96`, `F01_media=["image/jpeg"]`, backend formats JPEG+PNG (backend PNG ≠ wire MIME).
- `IMAGE_VALIDATION_AND_TRANSFER_REQUIREMENTS.md`: F01 v2/v3 metadata JPEG ONLY; MQTT `image_upload` is metadata, NEVER an image blob channel; receipt is a separate transaction from inference job; no endpoint/hostname/authheader invented; `agrisense/images.py::read_upload` bounds recorded statically (not a reproduced campaign here).
- `CAMERA_IDENTITY_AND_CAPTURE_CONTRACT.md`: `CaptureRequest` has only `capture_id`/`expires_at`; no crop/resource/auth fields invented; matching-target compares version/deployment/node/boot/binding, NOT session; authority must separately establish current session/credentials/recipient/scope; full wrapper validation never grants permission.
- P4 R2 corrections (PROPOSED internal concepts, not new F01 enums): causal attempt history, trusted time floor, post-reservation final gate, contradiction reconciliation, no yellow from contradiction.
- Proposed indicator: a "notice/yellow" is an event after a durable upload receipt — **never** inference completion; exact P4 contract = `CAMERA_CAPTURE_STATE_MACHINE.md` / `CAMERA_RECOVERY_MATRIX.json`.

## D. Model/asset availability facts
- All three selected model blobs are present in-tree (not Git LFS pointers) and match registry SHA-256.
- No torch/ultralytics/Pillow/numpy in this sandbox; **no model loaded or executed** in CP01. This is truthfully labelled `QUALIFIED_REAL_MODEL_EXECUTION = NOT RUN`.
- Repo ships no real leaf photographs (documented in `M3_B_REAL_INFERENCE_EVIDENCE.md`); real JPEG decode is CP02 work and will use synthetic-but-real JPEG bytes, labelled as such.

## E. CP02 checkpoint sources & dependency facts (Directive 02)

| Source | Value | Role in CP02 |
|---|---|---|
| `models/cucumber/v1/requirements.txt` | `Pillow==13.0.0` | Governing pin for the approved decoder used for real JPEG validation |
| `models/cucumber/v1/environment.json` | `pillow 13.0.0` (python 3.13.15, torch 2.11.0+cu128, ultralytics 8.4.192, numpy 2.1.3) | Cross-confirms decoder version |
| `requirements-unified.txt` | `Pillow>=12,<14` | Compatible range |
| `requirements.txt` | no Pillow | Base contract-test runtime lacks decoder (decoder provisioned in disposable venv only; no repo pin changed) |
| `model_registry.json` active versions | cucumber → `cucumber-model-v1.0.0`; tomato → `tomato-model-v1.0.0-integration` | `expected_model_version` in CP03 handoff (proposal only) |
| Approved decoder wheel | `pillow-13.0.0-cp311-cp311-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl`, 7140667 bytes, SHA-256 `a625df9a2a5597fa5e5266e01aefc82604bb85d291e3547981e863560d75da6c` | Installed `--no-deps` in `/tmp/agrisense_p6_cp01_venv` only |
| stdlib `sqlite3` | 3.40.1 | Receipt store fixture adapter (no production DB/migration committed) |
| P4 backend limits | `max_file_bytes=15728640`, `max_pixels=20000000`, `min_side_pixels=96` | Preserved as policy constants; P4 proposed values keep proposal status |

### CP02 evidence & artifacts added (all inside P6 namespaces)
- `scripts/parallel/p6_camera_inference/{p6_capture_admission.py,p6_jpeg_validator.py,p6_protected_storage.py,p6_upload_service.py,p6_manifest_tool.py,p6_retention_proposal.py,p6_p7_event_proposal.py}`
- `tests/parallel/p6_camera_inference/{p6_cp02_support.py,test_p6_cp01_manifest_tool.py,test_p6_cp02_real_jpeg_validation.py,test_p6_cp02_admission_and_authority.py,test_p6_cp02_protected_storage.py,test_p6_cp02_idempotence_and_durability.py,test_p6_cp02_discriminator_and_mutants.py,test_p6_cp02_proposal_surfaces.py}`
- `docs/M3/parallel/P6-camera-inference/evidence/CP01_CORRECTIVE/**` (historical snapshots + R01 rejection)
- `docs/M3/parallel/P6-camera-inference/evidence/CP02/**` (frozen subject, runtime/commands, JUnit, stdout, collection, F01 recheck, decoder provenance, counts, summary)
- `evidence/CP01/**` preserved untouched.

---

## F. Directive 03 corrective sources & facts (P6-R05..R09 + CP03 readiness probe)

| Source | Value | Role in Directive 03 |
|---|---|---|
| `requirements-unified.txt` / `models/cucumber/v1/requirements.txt` / `environment.json` | `Pillow==13.0.0` (unchanged pins) | Approved decoder pin now ENFORCED (P6-R07) |
| Pillow 13.0.0 sdist `src/libImaging/JpegDecode.c` | `/* if (jerr.pub.num_warnings) return BROKEN; */` (commented out) | Root cause: Pillow discards libjpeg warnings; motivates the strict native probe |
| Approved wheel's bundled library | `pillow.libs/libjpeg-6dc8d115.so.62.4.0` (libjpeg-turbo 3.2.0), sha256 `cc04bc42…` | Strict probe target — part of the approved wheel; NO new dependency |
| libjpeg-turbo 3.2.0 headers (`jpeglib.h`,`jerror.h`,`jmorecfg.h`,`jconfig.h`) | `sizeof(jpeg_decompress_struct)=632`, `sizeof(jpeg_error_mgr)=168`, `num_warnings` at offset 128 (verified with gcc) | Native struct layout used by `p6_jpeg_strict_probe.py` |
| `model_registry.json` / `models/cucumber/v1/package_manifest.json` | cucumber `bestmodel.pt` `22b80a15…` (16,367,321 B), detector `15d4399e…` (5,505,178 B); tomato `best_finetuned_model.pth` `b5c498e2…` (16,384,581 B) | Read-only readiness probe: hashes match registry; in-tree (not LFS) |
| `models/cucumber/v1/environment.json` | python 3.13.15, torch 2.11.0+cu128, torchvision 0.26.0+cu128, ultralytics 8.4.192, pillow 13.0.0, numpy 2.1.3 | Expected CP03 runtime (absent in this environment; decision needed) |
| Loaders (read-only inspection, NOT executed) | `models/cucumber/v1/inference.py` (`torch.load(..., weights_only=True)`, `ultralytics` optional dep); `agrisense/adapters.py` (`CucumberAdapter`/`TomatoAdapter`/`PythonPluginAdapter`, `get_adapter`/`predict`); `models/model_manager.py`, `models/model_adapters.py`; `config/crop_models.json` (forecast pipelines separate from image classification) | CP03 readiness probe discovery |

### Directive 03 evidence & artifacts added (all inside P6 namespaces)
- Scripts changed: `scripts/parallel/p6_camera_inference/{p6_capture_admission.py,p6_jpeg_validator.py,p6_protected_storage.py,p6_upload_service.py}`
- Script added: `scripts/parallel/p6_camera_inference/p6_jpeg_strict_probe.py`
- Tests changed: `tests/parallel/p6_camera_inference/{p6_cp02_support.py,test_p6_cp02_real_jpeg_validation.py,test_p6_cp02_admission_and_authority.py,test_p6_cp02_idempotence_and_durability.py,test_p6_cp02_discriminator_and_mutants.py}` (API/mutant-anchor updates only)
- Tests added: `tests/parallel/p6_camera_inference/{p6_cp02_worker.py,test_p6_cp02_corrective_receipt_identity.py,test_p6_cp02_corrective_storage_hardening.py,test_p6_cp02_corrective_decoder_gate.py,test_p6_cp02_corrective_authoritative_read.py,test_p6_cp02_corrective_process_crash_consistency.py,test_p6_cp02_corrective_mutants.py}`
- Evidence added: `docs/M3/parallel/P6-camera-inference/evidence/CP02_CORRECTIVE/**` (entry binding, original failure reproducers, post-fix transition, runtime/commands, decoder provenance, CP03 readiness probe, frozen subject, acceptance JUnit/stdout/collection, F01 recheck, F04 stdout, counts, closure summary)
- Preserved: `evidence/CP01/**`, `evidence/CP02/**`, `evidence/CP01_CORRECTIVE/**` untouched.

---

## G. Directive 04 sources & facts (CP03 inference worker + approved real execution)

| Source | Value | Role in Directive 04 |
|---|---|---|
| `scripts/parallel/p6_camera_inference/p6_inference_worker.py` (NEW, 96,357 B, sha256 `d4b6ece1…`) | `HANDOFF_VERSION p6-cp03-handoff/1.0`, `WORKER_PROTOCOL_VERSION p6-cp03-worker/1.0`, `RESULT_CONTRACT_VERSION p6-cp03-result/1.0` | CP03 worker candidate: `P6InferenceWorker`, `InferenceJobStore`, `ApprovedModelPredictor` |
| `p6_jpeg_validator.py` / `p6_jpeg_strict_probe.py` | `_ldd_libjpeg` restored; ldd-first bundled libjpeg discovery; mapped-object membership; ABI profile | CP02 residual A2 |
| `model_registry.json` | cucumber v1 `cucumber-model-v1.0.0` (`bestmodel.pt` `22b80a15…` 16,367,321 B; detector `lesion_detector_yolo11n.pt` `15d4399e…` 5,505,178 B; 6 classes); tomato v1 `tomato-model-v1.0.0-integration` (`best_finetuned_model.pth` `b5c498e2…` 16,384,581 B; 10 classes; no detector) | Approved artifacts (verified read-only; 03 evidence) |
| Loader surfaces (read-only inventory, 04 evidence) | `agrisense/adapters.py` (sha `765b8f0e…`), `agrisense/registry.py` (`029d485e…`), `agrisense/images.py` (`fdaf1aa3…`), `models/cucumber/v1/inference.py` (`a78522ba…`), `models/model_adapters.py`, `models/crop_model_router.py` | ApprovedModelPredictor reuses them verbatim |
| `frozen_policy` / `portable_preprocessing` | `1e2df3ac…` / `f51de687…` | Policy + preprocessing sha in result provenance |
| P1 executable commit | `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` (tree `00fbfa90…`); P1_FINAL `ad830a79…` is documentation-only, never `--entry` | Bounded consuming-allocation recovery target |
| Qualified consuming runtime `/home/user/p1-d04-runtime` | CPython 3.12.12; torch 2.11.0+cu130, torchvision 0.26.0, ultralytics 8.4.192, numpy 2.1.3, Pillow 13.0.0, sqlite 3.50.4; COLD_RUNTIME_QUALIFIED `dc180f1b…`; freeze `75d305cf` | Real-model execution environment (not committed) |
| Pillow bundled libjpeg | `pillow.libs/libjpeg-6dc8d115.so.62.4.0` libjpeg-turbo 3.2.0 sha `cc04bc42…`, API 6.2 | Strict probe ABI binding |
| P1 R7 export | `evidence/CP03/P1_CONSUMING_RECOVERY/R7-EXP/**` (1054 files, 966 json + 82 raw JSON-text + 6 txt; manifest `ecad5d9e…`; no binaries) | Recovery campaign evidence |
| `tests/parallel/p6_camera_inference/p6_cp03_support.py` / `p6_cp03_worker.py` | Support + real child-process helper (`run|verify|recover`, failpoints `after_claim|before_publish`, SIGKILL) | Test harness (worker not collected) |
| CP03 evidence | `evidence/CP03/01..13` + `12a` + `14_AUTHENTICATED_READBACK.txt` | Directive 04 records |
| Preserved artifacts | `evidence/CP01/**`, `evidence/CP02/**`, `evidence/CP01_CORRECTIVE/**`, `evidence/CP02_CORRECTIVE/**` untouched; `iot/f01_contracts.py` blob `33b3d633…` unchanged | Immutability |

---

## H. Directive 05 Part A sources & facts (CP03 corrective closure R10–R13)

| Source | Value | Role in Directive 05A |
|---|---|---|
| `scripts/parallel/p6_camera_inference/p6_capture_admission.py` | `InferenceGrant` + `OwnerInferenceGrantAuthorityFixture`; `verify_inference_grant(..., bytes_sha256, byte_length)` → `INFERENCE_GRANT_RECEIPT_DIGEST_MISMATCH`/`LENGTH_MISMATCH`; `find_grant_for_job` (prefers active); `check_read_authorization_inference(grant_authority, *, grant_id, inference_job_id, receipt, clock, authorized_operation=GRANT_OPERATION_READ_IMAGE, model_version=None)`; `GRANT_OPERATIONS = (infer, read_result, read_image)`; `INFERENCE_GRANT_PROPOSAL_VERSION p6-inference-grant-proposal/1.0`; fixture source `P6_FIXTURE_INFERENCE_GRANT_AUTHORITY_NOT_DEPLOYED_G02`; `add_grant/revoke_grant/expire_grant` | R11/R12 inference grant authority |
| `scripts/parallel/p6_camera_inference/p6_upload_service.py` | `read_bytes_for_inference(*, grant_authority=None, grant_id=None, receipt_id, inference_job_id, authorized_operation=GRANT_OPERATION_INFER, model_version=None)` — separate inference-grant read seam (upload lease not consulted); `_cp03_handoff` `p6-cp03-handoff/1.0` | R11 |
| `scripts/parallel/p6_camera_inference/p6_inference_worker.py` | `read_terminal_result(job_id, *, grant_authority=None, grant_id=None, operation=GRANT_OPERATION_READ_RESULT)` → `ResultReadback(found, authorized, reason_code, …)`; `complete(..., clock, precommit_revalidate, stamp_commit_instant)`; ctor `inference_authority`, `execution_mode`, `permit_synthetic_fixture`, `before_commit_hook`; payload keys `execution` + `inference_grant`; `_execution_contract()`; `_loader_digests()`; modes `EXECUTION_MODE_APPROVED|SYNTHETIC`; paths `EXECUTION_PATH_APPROVED|SYNTHETIC` | R10/R12/R13 |
| Corrective tests | `test_p6_cp03_corrective_r10_result_read_authority.py` (26), `..._r11_inference_grant.py`, `..._r12_commit_boundary.py`, `..._r13_execution_provenance.py` = 84 tests | R10–R13 |
| Evidence | `evidence/CP03_CORRECTIVE/01_ENTRY_BINDING.txt`, `02_ORIGINAL_FINDINGS_R10_R13.txt`, `03_CORRECTIVE_VERIFICATION_R10_R13.txt` (script sha `76e02e87…`), `04_SECTION_2_5_CONFIDENCE_RECONCILIATION.txt` | Directive 05A |
| §2.5 binding | `6972ca4e…` (40,160,60) → tomato 0.415376 (CP03/05), cucumber 0.3979; `b3454008…` (90,200,90) → tomato 0.457444 (CP03/07), cucumber 0.3615 | §2.5 reconciliation |

## I. Directive 05 Part B sources & facts (CP04 isolated camera lifecycle)

| Source | Value | Role in Directive 05B |
|---|---|---|
| `scripts/parallel/p6_camera_inference/p6_camera_lifecycle.py` (NEW) | `p6-cp04-camera-lifecycle/1.0`, `ISOLATED_IMPLEMENTATION_NOT_DEPLOYED_G03`; F01 builders; `CameraJobRecord`; `OwnerCameraFixtureInterface`; `CameraLifecycleOrchestrator.run_once/drain/poll_due`; `classify_capture_status`; 13 lifecycle states; `LifecycleRecord`/`LifecycleRun` | CP04 lifecycle seam |
| `scripts/parallel/p6_camera_inference/p6_cp04_events.py` (NEW) | `p6-cp04-lifecycle-event-proposal/1.0`, `PROPOSED_NOT_EMITTED_NOT_DELIVERED`; 4 events; `propose_*`; `yellow_led_eligibility`; `YELLOW_POLICY_PULSE_SECONDS=2.0` (nonblocking 2-second pulse duration after durable receipt; not a delay) | Event + yellow proposals |
| `scripts/parallel/p6_camera_inference/p6_cp04_retention.py` (NEW) | `p6-cp04-retention-proposal/1.0`, `PROPOSED_NOT_IMPLEMENTED_NOT_AUTHORIZED`; `Cp04LifecycleRetentionPolicyProposal`; `dry_run_evaluate`; `retention_is_not_implemented` | Retention proposal |
| `p6_inference_worker.py` `process_persisted_job(job_id, …)` | Independent consumer: persisted job id only; `JOB_NOT_FOUND`/`INVALID_JOB_ID`/`PERSISTED_JOB_IDENTITY_MISMATCH`/`INFERENCE_GRANT_MISSING`/`MODEL_VERSION_NOT_REGISTRY_ACTIVE`; `process()` refactored to share `_execute_job` | CP04 consumer seam |
| CP04 tests A–G | 66 tests: A 17, B 12, C 8, D 8, E 10, F 8, G 3; support `p6_cp04_support.py`, `p6_cp04_worker.py` | CP04 tests |
| Evidence | `evidence/CP04/01..10` (scope, modules, test groups, coverage, verification script sha `b30cf0e9…`, event/retention surfaces, scheduling/degraded-camera, obligations, frozen subject, acceptance JUnit) | Directive 05B |
| Interface proposals | IF-P6-CP04-01..03 (camera-job seam to G02; 4 events + yellow policy to P7/G04; retention usage to Central/P5/G01) | `INTERFACE_REGISTER.md` |
| Qualified runtime | `/home/user/p1-d04-runtime` (CPython 3.12.12, torch 2.11.0+cu130, ultralytics 8.4.192, Pillow 13.0.0, libjpeg-turbo 3.2.0 `cc04bc42…`) — real-model lifecycle group G; CP01 disposable venv `/tmp/agrisense_p6_cp01_venv` (skips real-model) | Runtime classes |
