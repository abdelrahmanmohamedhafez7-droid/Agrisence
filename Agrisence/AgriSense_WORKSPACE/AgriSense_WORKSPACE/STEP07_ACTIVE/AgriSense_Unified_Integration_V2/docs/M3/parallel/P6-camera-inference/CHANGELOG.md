# P6 CP01 Changelog

## CP01 — `P6_CP01_SOURCE_AND_CONTRACT_INVENTORY` (2026-12-14)

### Source discovery
- Verified session/execution binding to `arena/05177125-agrisence` from base `3649cc69…` (tree `f41eca13…`), official P6 `parallel/p6-g03-camera-inference` identical to base; deepened history by 60 to recover base parent `e9f8ada7…`; confirmed base is ancestor of official P6.
- Verified accepted F01 source blob `33b3d6330de56f6df14e97790a25e30c21a0f45f` identical at base and General Central `9113d3a…`.
- Recorded source gap: `AGRISENSE_NEW_CENTRAL_MASTER_HANDOFF_20261211.md` (SHA256 `3013e429…`) not found in any fetched ref; G03 wording not recovered and not fabricated.
- Reconciled P4 camera contracts, P2 proposed G03 contracts, F01 frozen contract, existing `iot/f04_camera_node.py` simulator + `CAPTURE_ADMISSION_BLOCKER`, `agrisense/images.py`, model registry and model package manifests.
- Verified model artifacts present in-tree (not LFS pointers) with registry-matching SHA-256; no model executed.

### Executable work (new, lane-local, allowlisted)
- Added `scripts/parallel/p6_camera_inference/p6_contract_seam.py`: reuses `iot/f01_contracts.py` unchanged; adds explicit evidence tiers and a trusted-context comparison seam; forbids metadata-only escalation to byte/decode/durable/inference tiers.
- Added `scripts/parallel/p6_camera_inference/__init__.py`.
- Added `tests/parallel/p6_camera_inference/test_p6_cp01_contract_seam.py` (62 tests).

### Test evidence (all in `evidence/CP01/`)
- CP01 seam attempt 1: 58 collected, 57 passed / 1 failed (test-expectation defect) — **preserved** (`04_ATTEMPT1_FAILED_JUNIT.xml`, `05_ATTEMPT1_FAILURE_NOTE.txt`).
- CP01 seam attempt 2: 61 collected, 60 passed / 1 failed (test wrote capture_id into wrapper instead of body) — **preserved** (`06_ATTEMPT2_FAILED_*`).
- CP01 seam attempt 3: 62 collected, **62 passed, 0 failed** (`07_ATTEMPT3_*`).
- Accepted F01 suites: 601 collected, **601 passed** (`08_F01_*`).
- Existing F04 camera-node suite: 10 collected, **9 passed, 1 skipped** (`09_F04_CAMERA_JUNIT.xml`; skip: no mosquitto source tree — recorded, not counted as pass).
- Causal mutation controls (`test_p6_t13_*`): disposable mutated seam copies stop rejecting when one gate is removed; genuine seam still rejects; no mutated source committed.

### Interface register
- Added proposed interfaces for P5/G01, G02, P2, P4, P7/G04 (all PROPOSED, not approved).

### Constraints observed
- `NO_MERGE=true NO_PRODUCTION=true NO_PHYSICAL_ACTUATION=true NO_OTHER_LANE_MODIFICATION=true`
- No tracked file modified outside the three P6 namespaces; no shared-path edit; no dependency repin; no global install (venv is outside workspace in `/tmp`).

### Next
- `P6_CP02_PROTECTED_UPLOAD_AND_CAPTURE_RECEIPT` (not started under Directive 01).

---

# P6 CP01-CORRECTIVE + CP02 Changelog — `P6_CP01_CORRECTED_CP02_PROTECTED_UPLOAD_AND_CAPTURE_RECEIPT` (2026-12-14, Directive 02)

## Entry
- Bound to `arena/05177125-agrisence` at `051c8124…` (tree `990a738b…`, parent `3649cc69…`); base ancestor confirmed; official `parallel/p6-g03-camera-inference` left at `3649cc69…`.

## Part A — corrective closure (P6-R01..R04)
- **P6-R01 manifest integrity:** added Git-tree/index-blob manifest tool `p6_manifest_tool.py` (replaces filesystem walk; excludes manifest itself; forbids caches/DBs; validates unique paths/bytes/SHA-256/exact path-set; rejects missing/unexpected/duplicate/mismatch/forbidden; normalizes absolute root). Defective CP01 manifest SHA-256 `9d1643e9…` (32 entries, 3 `__pycache__`) preserved in history + snapshot; rejection recorded in `evidence/CP01_CORRECTIVE/R01_HISTORICAL_MANIFEST_REJECTION.txt`; 8 tool tests. Corrected manifest regenerated from staged blobs covering all corrective+CP02 files.
- **P6-R02:** rewrote `p6_contract_seam.py`; removed `validate_image_upload_bytes`/`validate_receipt_against_upload`; `synthetic_inspect_upload_bytes` always `SYNTHETIC_BYTE_INSPECTION_ONLY`; operational real decode owned by service. Discriminator reproduces historical non-JPEG bypass on preserved snapshot.
- **P6-R03:** `validate_in_memory_receipt_record` always refuses; durability only from trusted `ReceiptStore` commit + post-commit stored-byte readback consistency. Discriminator reproduces historical in-memory receipt bypass.
- **P6-R04:** added `p6_capture_admission.py` (fail-closed owner admission; scope/device/job/lease/expiry/versions; trusted UTC clock; fixture authority labelled; F01 wire unchanged).
- Historical CP01 seam/test snapshots stored as `.txt` in `evidence/CP01_CORRECTIVE/`; CP01 tests re-pointed to corrected seam (62 tests: 36 in final file).

## Part B — CP02 isolated reusable candidate
- `p6_jpeg_validator.py`: real Pillow 13.0.0 JPEG validation (bounded read, 15,728,640-byte operational cap, length/sha256==actual, SOI/EOI, format==JPEG, 20Mpx/96px pre-checks, full decode, warnings/bombs/exceptions reject). Exact 15 MiB boundary fixture feasible (COM-padded valid JPEG). OPEN decoder boundary documented (mid-stream truncation + re-appended EOI decodes silently; not claimed rejected).
- `p6_protected_storage.py`: protected byte store (private root, dir_fd/O_NOFOLLOW confinement, atomic fsync/replace, verify-existing, cross-scope isolation, conservative orphan scan) + SQLite `ReceiptStore` (synchronous=FULL, idempotent/conflict, thread lock).
- `p6_upload_service.py`: operational ingestion flow; receipt stops at `DURABLE_UPLOAD_RECEIPT`; `inference_state=NOT_STARTED`; CP03 handoff proposal; scoped read refusal.
- `p6_retention_proposal.py`, `p6_p7_event_proposal.py`: proposal-only surfaces (no execution/delivery/LED).
- Tests (149 total): GROUP A/C real JPEG (19), GROUP B admission/authority (20), GROUP D protected storage (12), GROUP E/F idempotence/restart/crash/evidence boundaries (14), GROUP G discriminator + disposable mutants M1a/M1b/M2/M3/M4 (10), corrected seam (36), manifest tool (8), proposal surfaces (4).

## Test evidence (all in `evidence/CP02/`)
- Frozen subject `01_FROZEN_SUBJECT.tsv` (18 files) before final acceptance; 0 changed after.
- Acceptance: **149 passed, 0 failed, 0 skipped, 0 errors** (`02_RUNTIME_AND_COMMANDS.txt`, `03_ACCEPTANCE_JUNIT.xml`, `03_ACCEPTANCE_STDOUT.txt`, `03_COLLECTION.txt`, `07_COUNTS_AND_UNRUN.txt`).
- F01 accepted frozen suites recheck: **601 passed** (`04_F01_ACCEPTED_SUITES_RECHECK.txt`; `iot/f01_contracts.py` unchanged).
- Existing F04 camera-node: 9 passed, 1 skipped (no mosquitto) (`04_F04_CAMERA_NODE_STDOUT.txt`).
- Decoder provenance `06_DECODER_PROVENANCE.txt`; summary `CP02_EVIDENCE_SUMMARY.md`.
- Runtime class `ORDINARY_DEVELOPMENT_CONTRACT_TEST_ENV`; disposable venv only; no global install; no repo dependency repin.
- Energy/process limits: process-restart/failpoint evidence only; **no power-loss qualification claimed**.

## Constraints observed
`NO_MERGE=true NO_PRODUCTION=true NO_PHYSICAL_ACTUATION=true NO_OTHER_LANE_MODIFICATION=true NO_CP03=true`
No shared-path modification; no other-lane modification; no dependency repin; no model execution; no `__pycache__`/DB/venv committed.

## Next
Independent Central review of CP01-corrective + CP02 candidate. CP03 NOT AUTHORIZED.

---

# P6 CP02-CORRECTIVE Changelog — `P6_CP02_CORRECTIVE_CLOSURE` (2026-12-14, Directive 03)

## Entry
- Bound to `arena/05177125-agrisence` at `3e64ed1d…` (tree `028bb44c…`, parent `7f2c4ee8…`; manifest blob `9ff4662f…` sha256 `da183bf7…`, 60 entries). Base `3649cc69…` and previous tested `c4a80c63…` are ancestors. Official `parallel/p6-g03-camera-inference` left at `3649cc69…`.
- Reproduced all P6-R05..R08 failures on the pre-fix subject before any change (`evidence/CP02_CORRECTIVE/02_ORIGINAL_FAILURE_REPRODUCERS.txt`); recorded the §8 read-only CP03 readiness probe's runtime/artifact facts.

## P6-R05 — receipt identity conservation (CLOSED)
- `p6_protected_storage.py`: `RECEIPT_IDENTITY_POLICY_VERSION="p6-receipt-identity/1.0"`, `RECEIPT_IDENTITY_FIELDS` (12 fields), `request_identity`, `receipt_identity_of`, `identity_mismatch_field`, `identities_match` — ONE policy.
- Enforced in pre-check (service), in-transaction (race), retry-result verification (`RECEIPT_IDENTITY_MISMATCH`), authoritative read, CP03 handoff; conflict audit row records `mismatch_field`; `UploadResult.conflict_field`.
- Lease renewal + session reconnect remain idempotent (PROPOSED semantics).

## P6-R06 — private-root, descendant, object, DB/sidecar, fd hardening (CLOSED)
- Pre-existing root must be real 0700 owned by user (never silently chmodded); absent root created+verified (hostile umask fails closed); root `(dev,ino)` identity bound (`STORE_ROOT_REPLACED`); descendant dirs fstat-validated after `O_NOFOLLOW`; objects validated regular/owner/0600; DB + `-journal/-wal/-shm` sidecars refused when symlink/non-regular/foreign/loose; DB `(dev,ino)` bound; concurrent first-open validated (multi-process).
- `_open_dir_chain` returns leaf-only fd, closes intermediates on success+failure; confined orphan scan; bounded fd-leak regression test.

## P6-R07 — enforced decoder pin + strict native probe (CLOSED)
- Pinned Pillow 13.0.0 ENFORCED (`DECODER_NOT_APPROVED` on version/capability mismatch or missing package); `LOAD_TRUNCATED_IMAGES` forced off + `MAX_IMAGE_PIXELS`/warning state restored; warnings → rejection (`DECODER_WARNING`).
- New `p6_jpeg_strict_probe.py` (isolated `python -I` child, ctypes on the approved wheel's own bundled libjpeg-turbo, reads `num_warnings`); any warning → `JPEG_DECODER_WARNINGS`; unavailable/failed probe → fail closed. NO new dependency, NO re-encoding.
- Exact 916-byte malformed reproducer (`b923a19d…`) now rejected; exact 15,728,640-byte positive + encoding variants preserved.

## P6-R08 — authoritative scope/read + commit-boundary revalidation (CLOSED)
- `p6_capture_admission.py`: `OwnerCaptureAuthorityFixture` (device enrollment, capture record, lease chain with `superseded_by`), `CaptureBinding`, `ManualClock`/`SystemUTCClock`, `check_read_authorization`, `validate_admission_at_commit_boundary`, `default_fixture_authority`; `check_admission(..., authority=)` refuses `NO_TRUSTED_AUTHORITY`.
- `p6_upload_service.read_scoped_bytes(*, admission, receipt_id|capture_id, authority)` — no caller scope/receipt; authority-derived scope; bounded ref; trusted receipt lookup; durable + correspondence + object-key + digest/length checks; forged receipt impossible.
- `ReceiptStore.commit_or_get(..., precommit_check=..., after_insert=...)`; `ReceiptPrecommitRefused`; final admission revalidation inside `BEGIN IMMEDIATE` before INSERT (expiry/revocation between admission and commit refuses the receipt).

## P6-R09 — real separate worker processes (CLOSED)
- New `p6_cp02_worker.py` (not collected) + `test_p6_cp02_corrective_process_crash_consistency.py`: real Linux processes, deterministic pipe failpoints + `SIGKILL`, fresh-process verification, cases A–F incl. stdin/stdout pipe gate for concurrent conflicting workers. Process death + filesystem state only; NO power-loss claim.

## §7 discriminators + disposable mutants
- New `test_p6_cp02_corrective_mutants.py`: M5 (identity comparison removed), M6 (private-root check removed), M7 (decoder gate removed), M8 (authoritative read bypassed), M9 (txn dedup bypassed) — loaded from `tmp_path` only; genuine source unmodified; never published. Existing M1a/M1b/M2/M3/M4 updated for the corrected API; M1b now also caught by the strict native probe.

## Tests (Directive 03, frozen subject `07_FROZEN_SUBJECT_D03.tsv`, 26 files)
- P6 acceptance: **215 passed, 0 failed, 0 skipped, 0 errors** (JUnit `tests=215`), 66 corrective additions over the prior 149 (`test_p6_cp02_corrective_*`: receipt-identity 8, storage-hardening 14, decoder-gate 15, authoritative-read 17, process-crash 7, mutants 5).
- F01 accepted frozen suites: **601 passed** (`iot/f01_contracts.py` unchanged). F04 camera-node: 9 passed, 1 skipped (no mosquitto). Broad `tests/` collection: 76 pre-existing env collection errors (unchanged).
- Runtime `ORDINARY_DEVELOPMENT_CONTRACT_TEST_ENV`; disposable venv only; no global install; no dependency repin; no model execution.

## §8 CP03 readiness probe (read-only; CP03 NOT authorized)
- Artifacts SHA-256 match registry/package manifests; loader surfaces inventoried; CP03 handoff seam present; runtime (torch/torchvision/ultralytics/numpy) absent; environment.json pins python 3.13.15 + CUDA torch; decision needed on runtime scope + qualified environment + inference-worker authority. Nothing CP03 implemented/executed.

## Constraints observed
`MERGE_AUTHORIZED=false OFFICIAL_REF_ADVANCEMENT_AUTHORIZED=false SHARED_PATH_MODIFICATION_AUTHORIZED=false PRODUCTION_AUTHORIZED=false PHYSICAL_ACTUATION_AUTHORIZED=false COLD_RUNTIME_RECOVERY_AUTHORIZED=false DEPENDENCY_REPIN_AUTHORIZED=false MODEL_RETRAINING_AUTHORIZED=false CP03_SUBSTANTIVE_IMPLEMENTATION_AUTHORIZED=false`
No shared-path/other-lane/iot/api/services/scheduler/registry/dependency/CI edits; no `__pycache__`/DB/venv committed; no force push/reset/clean.

## Next
Independent Central review of CP02 corrective closure (P6-R05..R09). CP03 NOT AUTHORIZED.

---

# Directive 04 — CP03 independent real inference worker (P6-R10..R14)

## P6-R10 — CP02 residual controls (finite)
- `p6_jpeg_validator.py`: `_ldd_libjpeg` restored as the FIRST bundled-libjpeg discovery step; `_bundled_libjpeg_path()` must resolve to an object inside `pillow.libs` AND be the image extension's ldd dependency, else `STRICT_NATIVE_PROBE_UNAVAILABLE` (`foreign_dependency`); `native_abi_binding()` exposes the actually-mapped libjpeg objects (`proc_maps_libjpeg_objects`) and only binds `proc_maps_libjpeg` when that object is among them.
- `p6_jpeg_strict_probe.py`: ABI profile binding — platform (Linux/x86_64/little-endian/64-bit pointers and longs), actual libjpeg library SHA-256 (historical `cc04bc42…` verified), JPEG API version 6.2 (`JPEG_LIB_VERSION 62`), libjpeg-turbo 3.2.0; unknown identity → exit 96/97 → `STRICT_PROBE_ABI_UNVERIFIED` (fail closed); `--abi-only` validation mode. Malformed `b923a19d…` (916 B) stays REJECTED; 15-MiB valid stays ACCEPTED.
- `test_p6_cp03_corrective_native_abi.py`: 13 tests (including A2 foreign-imaging-dependency discovery refusal and ldd-mismatch rejection); residual bundle `native_abi` + `decoder_gate` + `process_crash` = **37 passed** (`/tmp/d04_residual_junit.xml`).
- `test_p6_cp02_corrective_process_crash_consistency.py`: new Case G — same-content two-independent-process retry, sequential (different clocks) AND concurrent behind a pipe barrier: exactly one committed receipt, identical receipt returned (one `IDEMPOTENT`), no second terminal receipt, fresh-process verify; Case E conflict + Cases A–D SIGKILL kept.

## P6-R11 — CP03 inference worker (`scripts/parallel/p6_camera_inference/p6_inference_worker.py`)
- `HANDOFF_VERSION p6-cp03-handoff/1.0`, `WORKER_PROTOCOL_VERSION p6-cp03-worker/1.0`, `RESULT_CONTRACT_VERSION p6-cp03-result/1.0`.
- `P6InferenceWorker.accept_handoff(handoff, admission)` — consumes the CP02 handoff as an untrusted hint only: refuses any inference-result key; re-reads the authoritative receipt/bytes via `P6UploadIngestionService.read_scoped_bytes` (authority-derived scope); compares 15 handoff fields against the receipt (`HANDOFF_RECEIPT_MISMATCH` names every difference); re-verifies length+digest; re-validates with the approved decoder (strict native ABI binding); re-pins model version to the active registry + lane pins; deterministic `job_id = "infjob-" + sha256(rfc8785(...))`.
- `InferenceJobStore` (SQLite `inference_jobs.sqlite3`, 0600, root 0700, symlink/sidecar refusal): durable states PENDING/CLAIMED_OR_RUNNING/RETRY_PENDING/SUCCEEDED/INCONCLUSIVE/UNAVAILABLE_OR_DEGRADED/TERMINAL_FAILURE; `claim()` monotonic fencing token + attempt + lease TTL; `complete()` re-checks state/fence/lease/payload inside `BEGIN IMMEDIATE`; `recover_expired(now)` → RETRY_PENDING; immutable `inference_results` PK job_id + immutable `inference_job_events`/`inference_job_attempts`.
- Exactly-once terminal PUBLICATION (result insert + terminal flip in one transaction; second publish → ALREADY_TERMINAL); exactly-once computation explicitly NOT claimed.
- `ApprovedModelPredictor` — loads only registry-approved artifacts (cucumber classifier + YOLO detector; tomato classifier), `weights_only=True`, no auto-install, no network, CPU-masked policy (`CUDA_VISIBLE_DEVICES=-1`, `YOLO_AUTOINSTALL=False`, thread caps, `torch.set_num_threads(1)`), `enforce_cpu_policy` fails closed (`RUNTIME_POLICY_VIOLATION`).
- Immutable result provenance: `result_digest = sha256(rfc8785(payload minus result_digest))`; verbatim prediction or null; explicit `execution_class` (ACTUAL_APPROVED_MODEL_EXECUTION | SYNTHETIC_FIXTURE_CONTROL); no fabricated labels/confidences.

## P6-R12 — real approved model execution + qualified runtime survival
- P1-consuming recovery campaign (bounded, conditional authorization): stages C03/C07/C08/C10/C13 → COLD_RUNTIME_QUALIFIED `dc180f1b…`, full resume exit 0, exported R7 evidence 1054 files (manifest `ecad5d9e…`), PASS.
- Qualified consuming runtime `/home/user/p1-d04-runtime` (CPython 3.12.12, torch 2.11.0+cu130, ultralytics 8.4.192, Pillow 13.0.0, libjpeg-turbo 3.2.0): P6 import OK under `env -i … -IB`; P6 suite **215 passed** there too; decoder identity approved.
- Real approved model execution via the worker: cucumber (classifier + detector) and tomato (classifier) SUCCEEDED, `ACTUAL_APPROVED_MODEL_EXECUTION`, second invocation ALREADY_TERMINAL, one job / one result (`evidence/CP03/07_ACTUAL_MODEL_EXECUTION.txt`); live `predict` sanity: cucumber Gummy_Stem_Blight 0.3979, tomato Tomato___Late_blight 0.415376; repeat determinism identical (cpu-masked, 1 thread, ~0.3 s).

## P6-R13 — worker test groups A–F (139 new worker tests + 13 residual + 2 Case G = 154 new)
- Group A handoff consumption/revalidation: 60; B durable state machine/lease/fencing: 24; C provenance/exactly-once/no-fabrication: 27; D CPU policy + real model: 9 (5 real-model tests skip without torch; never faked); E real-process concurrency/crash (`p6_cp03_worker.py` run|verify|recover, pipe barrier, SIGKILL after_claim/before_publish): 6; F store hardening + untrusted-data + disposable mutants: 13.
- Support: `p6_cp03_support.py`, `p6_cp03_worker.py` (not collected).

## P6-R14 — packet docs + evidence
- `INTERFACE_REGISTER.md`: IF-P6-CP03-01 (worker + handoff revalidation), -02 (inference-job lease/fencing proposal to G02), -03 (job status DTO to P2), -04 (inference-status event to P7/G04) — all PROPOSED.
- `REQUIREMENT_MATRIX.csv`: added `CP03Status` column for T01–T13 (T08 `PASS_ISOLATED_REAL_MODEL_CANDIDATE`; T12 PROPOSAL_ONLY; others COVERED_ISOLATED_CANDIDATE).
- `evidence/CP03/`: 01 entry binding, 02 CP02 residual controls, 03 model artifact verification, 04 approved loader inventory, 05 runtime survival + resource probe, 06 P1 consuming recovery, 07 actual model execution, 08 worker lifecycle controls, 09 worker concurrency/crash controls, 10 frozen executable subject (36 entries), 11 final acceptance JUnit, 12 requirement coverage, 12a F01/F04/real-model recheck, 13 open obligations, `P1_CONSUMING_RECOVERY/R7-EXP/**`.

## Tests (Directive 04, frozen subject `10_FROZEN_EXECUTABLE_SUBJECT.tsv`, 36 files)
- Final acceptance in the qualified runtime (CPU-masked): **369 passed, 0 failed, 0 skipped, 0 errors** (JUnit `tests=369`, `time=38.256`) — `evidence/CP03/11_FINAL_ACCEPTANCE_JUNIT.xml`; subject verified unchanged after the run.
- CP01 disposable venv (CPython 3.11.2, no torch): 364 passed, 5 skipped (real-model tests skip, never faked).
- F01 accepted frozen suites: 601 passed; F04 camera node: 9 passed, 1 skipped; `tests/test_m3_b_real_models.py` (sha identical to P1 exec tree): 18 passed under the qualified runtime.

## Constraints observed (Directive 04 flags)
`CP03_IMPLEMENTATION_AUTHORIZED=true APPROVED_MODEL_EXECUTION_AUTHORIZED=true APPROVED_MODEL_LOADING_AUTHORIZED=true P1_CONSUMING_ALLOCATION_RECOVERY_AUTHORIZED_CONDITIONALLY=true` (one bounded campaign used); `DEPENDENCY_REPIN_AUTHORIZED=false MODEL_RETRAINING_AUTHORIZED=false OFFICIAL_REF_ADVANCEMENT_AUTHORIZED=false SHARED_PATH_MODIFICATION_AUTHORIZED=false MERGE_AUTHORIZED=false PRODUCTION_AUTHORIZED=false PHYSICAL_ACTUATION_AUTHORIZED=false`.
No shared-path/other-lane/iot/api/services/scheduler/registry/dependency/CI edits; no `__pycache__`/DB/venv/model weights copied into Git; P1 source/refs read-only (separate detached checkout only); no force push/reset/clean; official ref `parallel/p6-g03-camera-inference` left at `3649cc69…`.

## Next
Independent Central review. G03 integrated acceptance NOT claimed; CP04 (events/degraded-camera independence) remains open.

---

# Directive 05 — Part A (CP03 corrective closure R10–R13) + Part B (CP04 camera lifecycle)

## Part A — CP03 corrective closure (R10/R11/R12/R13) — evidence `evidence/CP03_CORRECTIVE/01..04`
- **R10 — owner-authorized result read**: `P6InferenceWorker.read_terminal_result(job_id, *, grant_authority=None, grant_id=None, operation=GRANT_OPERATION_READ_RESULT)` now requires an owner `read_result` inference grant; a caller with only the job id gets `found=False` with a machine refusal code (`READ_NOT_AUTHORIZED: INFERENCE_GRANT_MISSING` etc.) and `payload=None`. Scope/capture/receipt/job correspondence, immutable digest and terminal state are revalidated before returning. Internal admin read `InferenceJobStore.read_result` remains the only unscoped read.
- **R11 — separate inference grant (upload lease expiry no longer blocks)**: new `OwnerInferenceGrantAuthorityFixture` + `InferenceGrant` (`p6-inference-grant-proposal/1.0`, operations `infer`/`read_result`/`read_image`, lane-local `P6_FIXTURE_INFERENCE_GRANT_AUTHORITY_NOT_DEPLOYED_G02`); `p6_upload_service.read_bytes_for_inference(grant_authority=, grant_id=, receipt_id=, inference_job_id=, authorized_operation=, model_version=)`; `ADM.check_read_authorization_inference(...)`; `verify_inference_grant(..., bytes_sha256, byte_length)` → `INFERENCE_GRANT_*` codes; inference after upload-lease + capture expiry SUCCEEDED with `upload_authority_consulted=False`.
- **R12 — commit-boundary trusted clock + authority revalidation**: `P6InferenceWorker.complete(..., clock, precommit_revalidate, stamp_commit_instant)` samples the commit instant INSIDE the `BEGIN IMMEDIATE` publish transaction and re-checks lease/fence/grant at the final boundary; lease expiry before publish → `LEASE_EXPIRED_FENCED_OUT` (result_count 0); grant revoked after claim → `INFERENCE_GRANT_REFUSED_AT_COMMIT: INFERENCE_GRANT_REVOKED` (result_count 0); `completed_at == published_at` (12:00:02Z).
- **R13 — execution provenance boundary**: `P6InferenceWorker(..., inference_authority=, execution_mode=EXECUTION_MODE_APPROVED|SYNTHETIC, permit_synthetic_fixture=False)`; provenance comes from the trusted execution MODE, never from an attribute on the predictor. Spoofed predictor in approved mode → REFUSED at construction; in the explicit synthetic test boundary persisted with `execution_class=SYNTHETIC_FIXTURE_CONTROL`, `trusted_execution_path=SYNTHETIC_FIXTURE_INJECTION`, `declared_matches_trusted=False`.
- New corrective tests: `test_p6_cp03_corrective_r10_result_read_authority.py` (26), `..._r11_inference_grant.py`, `..._r12_commit_boundary.py`, `..._r13_execution_provenance.py` = **84 tests**; CP02/CP03 suites adapted to the new worker surface (`p6_cp03_support.py`, `p6_cp03_worker.py`, groups A/B/C/D/F).
- §2.5 confidence reconciliation: `evidence/CP03_CORRECTIVE/04_SECTION_2_5_CONFIDENCE_RECONCILIATION.txt` binds each narrative confidence to its OWN input digest — tomato 0.415376 ↔ `6972ca4e…` (40,160,60), tomato 0.457444 ↔ `b3454008…` (90,200,90); cucumber 0.3979 / 0.3615 respectively.

## Part B — CP04 isolated camera lifecycle — evidence `evidence/CP04/01..09`
- **`p6_camera_lifecycle.py`** — NEW: `LIFECYCLE_VERSION p6-cp04-camera-lifecycle/1.0`, `LIFECYCLE_STATUS ISOLATED_IMPLEMENTATION_NOT_DEPLOYED_G03`; F01 builders (`build_capture_request/status/image_upload/image_receipt`) validated through the CP01 seam; `CameraJobRecord` + `OwnerCameraFixtureInterface` (`P6_FIXTURE_CAMERA_JOB_INTERFACE_NOT_DEPLOYED_G02_G03`); `CameraLifecycleOrchestrator.run_once/drain/poll_due`; `classify_capture_status`; 13 explicit lifecycle states (never collapsed: captured != stored != inferred; unavailable != healthy; timeout fabricates nothing); lifecycle events ledger; yellow eligibility from the P7 durable-receipt proposal (proposal-only).
- **`P6InferenceWorker.process_persisted_job(job_id, ...)`** — NEW independent-consumer seam: receives ONLY the persisted job id, re-reads durable job/receipt/bytes from the trusted stores (no handoff), enforces `JOB_NOT_FOUND` / `INVALID_JOB_ID` / `PERSISTED_JOB_IDENTITY_MISMATCH` / `INFERENCE_GRANT_MISSING` / `MODEL_VERSION_NOT_REGISTRY_ACTIVE`; `process()` refactored to share `_execute_job` (full CP03 suite re-run green: 448 p in CP01 venv, 453 p in qualified runtime before CP04 tests).
- **`p6_cp04_events.py`** — 4 lifecycle event PROPOSALS (`p6-cp04-lifecycle-event-proposal/1.0`, `PROPOSED_NOT_EMITTED_NOT_DELIVERED`): `G03.CAMERA.CAPTURE_REQUESTED`, `G03.CAMERA.DURABLE_UPLOAD_RECEIPT`, `G03.CAMERA.INFERENCE_STATUS_OR_RESULT`, `G03.CAMERA.CAMERA_FAILURE_OR_DEGRADED`; stable dedup key = sha256(rfc8785(trusted identity fields)); durable receipt never implies inference completion; `yellow_led_eligibility(...)` proposal-only (verified durable receipt is the trigger; approved contract = nonblocking 2-second PULSE DURATION after the durable receipt, not a delay; trusted clock before commit fails closed as `YELLOW_TIME_BEFORE_COMMIT`; never metadata-only/uncommitted/conflicting/inference-derived; never GPIO). Directive 05-R1 reconciliation: `YELLOW_POLICY_DELAY_SECONDS` renamed to `YELLOW_POLICY_PULSE_SECONDS=2.0`, `policy_delay_seconds` -> `pulse_seconds` (+ `nonblocking=True`), `YELLOW_DELAY_NOT_ELAPSED` retired.
- **`p6_cp04_retention.py`** — `p6-cp04-retention-proposal/1.0` (`PROPOSED_NOT_IMPLEMENTED_NOT_AUTHORIZED`): `Cp04LifecycleRetentionPolicyProposal` (owner-supplied durations only; 5 subject classes), `retention_is_not_implemented()`, `dry_run_evaluate()` (report-only; `deletions_performed=0`, `mutated_anything=False`). Prior `p6_retention_proposal.py` unchanged.
- **CP04 tests A–G = 66 new**: A 17 capture/upload lifecycle + states; B 12 inference job + independent consumer; C 8 failure taxonomy/degradation; D 8 event proposals; E 10 yellow policy + retention; F 8 real-process restart/concurrency/mutants (`p6_cp04_worker.py` phase1/register/phase2/verify); G 3 real-model lifecycle (2 cucumber/tomato ACTUAL_APPROVED_MODEL_EXECUTION + 1 CPU-policy; skip without torch). Support: `p6_cp04_support.py`, `p6_cp04_worker.py`.
- **Interface proposals**: `INTERFACE_REGISTER.md` IF-P6-CP04-01 (camera-job/lifecycle seam to G02), IF-P6-CP04-02 (4 events + yellow-LED policy to P7/G04), IF-P6-CP04-03 (retention proposal usage to Central/P5/G01) — all PROPOSED.
- **`REQUIREMENT_MATRIX.csv`**: added `CP04Status` column for T01–T13 (T08 PASS_ISOLATED_REAL_MODEL_CANDIDATE; T12 PROPOSAL_ONLY; others COVERED_ISOLATED_CANDIDATE).
- **`evidence/CP04/`**: 01 scope/boundary, 02 modules+surfaces, 03 test groups A–G, 04 requirement coverage, 05 lifecycle verification (qualified runtime, real model, script sha `b30cf0e9…`), 06 event/retention surfaces, 07 scheduled-vs-on-demand + degraded-camera independence, 08 open obligations, 09 frozen executable subject, 10 final acceptance JUnit.
- Disposition: `P6_CP03_CORRECTED_CP04_PUBLISHED_PENDING_INDEPENDENT_REVIEW`.

---

# Directive 06-R3 authorization snapshot — Central runtime adjudication (historical pre-run state)

- Central decision `P6_D06_R3_RUNTIME_ADJUDICATION_01` explicitly authorizes continuation of the retained D06-R2 same-target P1 attempt. The prior unauthorized invocation remains a started campaign, is not retrospectively certified, and remains preserved in `evidence/CP05/04_FINAL_GATE_BLOCKER.txt` and Git history.
- Read-only verification matched the P6 entry/remote head and protected official ref. The P1 execution checkout and bound target are intact; C01–C04 PASS receipts and the C05 `RUNNING`/zero-command journal match their recorded SHA-256s; no controller or target lock remains. Same-target continuation is selected; no replacement campaign has been started.
- A pre-test frozen subject was generated from the exact Git tree: 14 P6 script Python files + 39 P6 test/support Python files = 53 entries, each with mode, bytes, SHA-256, and Git blob (`evidence/CP05/06_D06R3_PRETEST_EXECUTABLE_SUBJECT.tsv`). Central authorization/preflight is recorded at `evidence/CP05/05_D06R3_CENTRAL_AUTHORIZATION.txt`.
- The independent incompatible-CPU policy negative control passed (1 passed, 0 skipped) under `CUDA_VISIBLE_DEVICES=0`; it refused the incompatible policy without executing a model. The exact command, CP01 test interpreter fingerprint, CPU environment, stdout, and JUnit are recorded at `evidence/CP05/07_D06R3_CPU_NEGATIVE_CONTROL.txt` and `_JUNIT.xml`.
- At this authorization-time checkpoint the D06-R3 same-target runtime resume and final regression had not yet run. Final acceptance remained blocked; no CP06 or integrated G03 acceptance was claimed.

---

# Directive 06-R3 — final-runtime qualification and suite-evidence reconciliation

- Authorized immutable P1 same-target continuation completed C01–C13 with controller exit 0, `COLD_RUNTIME_QUALIFIED`, and scratch removed. Final fingerprint `e9af7eb5ff63563e7351167cfc90f89fab45948b67abe95fe8c6fb8e5f35745d` was independently recomputed using P1's exact algorithm and matched C11/C12/C13.
- Post-run audit `evidence/CP05/30_D06R3_POSTRUN_VERIFICATION.txt` verifies P1 runtime survival, the clean detached P1 checkout, all current receipts, frozen source, approved model hashes in ACTIVE/P1 trees, and final suite JUnits. Audit bytes 26,676; SHA-256 `1f96f57b2051911e2f82809ad3ed83ad48ba9e9cccf7ffe352fc89e370eeeebe`.
- Digest domains reconciled: `06_D06R3_PRETEST_EXECUTABLE_SUBJECT.tsv` is 53 entries / 15,630 bytes / SHA-256 `5cc84e807ddf2576cf3730b49fd9866c0637d036bef1b5f39d3b12b512e79b8d`; the distinct 123-package scientific-venv `pip freeze --all` is SHA-256 `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`. 53/53 frozen files matched their post-run worktree size/SHA, Git-index mode/blob and `git hash-object`. These digests identify different artifacts; neither substitutes for the other.
- Final JUnit matrix: P6 539 passed/1 in-policy skip; F01 601 passed; separate accepted F04 rerun 10 passed; immutable P1 approved real-model 18 passed; cucumber/tomato observed lifecycle 2 passed; independent incompatible-CPU-policy negative control 1 passed/0 skipped.
- The original sequential executor remains historical at overall exit 1 because its first F04 invocation had a setup error. CP05/27 separately reran F04 with `OPENSSL_CONF=/etc/ssl/openssl.cnf` and the already locked P1 C10 client-venv Paho 2.1.0 via test-process-only `sys.path`; 10/10 passed. The scientific runtime remains Paho-free, and no package was installed there. CP05/28 documents the non-executed ancillary path/freeze display error. The component suite evidence is green and reconciled; no single all-green aggregate executor exit 0 is claimed.
- The cucumber/tomato results are generated-fixture lifecycle tests, not physical-crop images or field-accuracy evidence. Cucumber remains development-only/external-validation pending; tomato remains validation-blocked/development-only. Integrated G03, production, hardware/physical actuation, event delivery and retention deletion are not claimed.
- Initial closeout commit `c87d0c5358d8cdb1c94c84fba9889ccfeb1ccfc3` (tree `22b76e8831ad94203ce7fb3492e3f7b6d8587ad8`) was pushed non-force to the execution ref and authenticated-readback verified. `evidence/CP05/31_D06R3_PUBLICATION_READBACK.txt` (2,100 bytes; SHA-256 `d7b558c14d09326a086e1429f9a87ff1510d4c1caa3e8e0dfa17492d7f503202`) records the initial packet readback. The final follow-up manifest was refreshed from the staged index to cover 2,212/2,212 paths; direct readback after the final push is part of closeout.
