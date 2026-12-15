# P6 / G03 Camera & Inference Lane — Status

**Checkpoint (current):** `P6_CP04_CAMERA_LIFECYCLE`
**Disposition:** `P6_D05_SOURCE_RECOVERED_PUBLISHED_FINAL_TESTS_PENDING` (Directive 05-R1 recovery/preservation checkpoint; recovered source + evidence published; final frozen-subject acceptance and real-runtime status recorded separately)
**Prior checkpoints (preserved in history):** `P6_CP01_SOURCE_AND_CONTRACT_INVENTORY` (`051c8124…`); `P6_CP01_CORRECTED_CP02_PROTECTED_UPLOAD_AND_CAPTURE_RECEIPT` (`c4a80c63…`); `P6_CP02_PROTECTED_UPLOAD_AND_CAPTURE_RECEIPT` (`7f2c4ee8…`, manifest refresh `3e64ed1d…`); `P6_CP02_CORRECTIVE_CLOSURE` (`de534d4a…`, readback `9540eb0d…`, manifest refresh `be5ba554…`, entry `682090a3…`); `P6_CP03_INFERENCE_WORKER` (`07252997…`, readback `7dedba6f…`, manifest refresh `59563c79…` 1162 entries)
**Lane:** independent P6 engineering lane (`parallel/p6-g03-camera-inference` official ref; session execution `arena/05177125-agrisence`)
**Authority:** independent P6 Central (Directive 05, authority `INDEPENDENT_P6_CENTRAL`). General Central owns F04/F05, final shared integration and integrated acceptance.
**Boundaries:** CP03 corrective (R10–R13) + CP04 isolated camera lifecycle authorized; **no** event emission/delivery, **no** GPIO/LED actuation, **no** retention execution, **no** dependency repin, **no** model retraining, **no** official-ref advancement, **no** shared-path modification, **no** merge, **no** production, **no** physical actuation.

---

## 0. Directive 05 — entry / session binding

| Field | Value |
|---|---|
| Repository | `abdelrahmanmohamedhafez7-droid/Agrisence` |
| Actual session branch | `arena/05177125-agrisence` |
| Official ref | `refs/heads/parallel/p6-g03-camera-inference` (left at base `3649cc69…`; NOT advanced) |
| Entry HEAD (Directive 05) | `7dedba6fa196aa2116b367b0e919d77096352a11` (tree `9501c8589f3f9beb4e4a280d8666797d20515e57`, parent `07252997…`) |
| Base ancestry | `3649cc69…` is ancestor of entry; `07252997…` is ancestor of entry |
| Accepted F01 source blob | `33b3d6330de56f6df14e97790a25e30c21a0f45f` (file SHA-256 `2798037d…`) — UNCHANGED |
| Entry manifest (blob / sha / entries) | blob `1ee53244…`, sha256 `59563c79…`, 1162 entries |
| Entry binding evidence | `evidence/CP03_CORRECTIVE/01_ENTRY_BINDING.txt` |

## 0a. Directive 05 Part A — CP03 corrective closure (R10–R13)

| Finding | Correction | State |
|---|---|---|
| R10 result read had no authority | `read_terminal_result(job_id, *, grant_authority, grant_id, operation=read_result)`; job id alone → `found=False` + machine code, `payload=None`; internal admin `InferenceJobStore.read_result` is the only unscoped read | **CLOSED** |
| R11 upload lease expiry blocked inference | separate `OwnerInferenceGrantAuthorityFixture` / `InferenceGrant` (`p6-inference-grant-proposal/1.0`, ops infer/read_result/read_image); `read_bytes_for_inference`; `check_read_authorization_inference`; inference after upload-lease+capture expiry SUCCEEDED `upload_authority_consulted=False` | **CLOSED** |
| R12 no commit-boundary revalidation | `complete(..., clock, precommit_revalidate, stamp_commit_instant)` re-checks lease/fence/grant inside `BEGIN IMMEDIATE`; lease expiry → `LEASE_EXPIRED_FENCED_OUT` count 0; grant revoked after claim → `INFERENCE_GRANT_REFUSED_AT_COMMIT: INFERENCE_GRANT_REVOKED` count 0; commit instant sampled in txn | **CLOSED** |
| R13 provenance from predictor attribute | provenance from trusted execution MODE (`EXECUTION_MODE_APPROVED`/`SYNTHETIC`); spoof refused in approved mode; synthetic boundary persisted `SYNTHETIC_FIXTURE_CONTROL`, `trusted_execution_path=SYNTHETIC_FIXTURE_INJECTION`, `declared_matches_trusted=False` | **CLOSED** |
| §2.5 confidence provenance | two narrative confidences bound to their OWN generated inputs: `6972ca4e…` (40,160,60) → tomato 0.415376 / cucumber 0.3979; `b3454008…` (90,200,90) → tomato 0.457444 / cucumber 0.3615 | **RESOLVED** |

Evidence: `evidence/CP03_CORRECTIVE/01..04` (verification script sha `76e02e87…`); new corrective tests **84** (`test_p6_cp03_corrective_r10..r13`).

## 0b. Directive 05 Part B — CP04 isolated camera lifecycle

| Requirement | Disposition | Implementation | Evidence |
|---|---|---|---|
| Bounded capture→upload→inference→read lifecycle (run_once/drain/poll_due; scheduled + on_demand) | **CLOSED (isolated candidate)** | `p6_camera_lifecycle.py`: F01 builders validated via CP01 seam; capture status correlated+classified; CP02 ingest → durable receipt; deterministic inference job; `process_persisted_job` independent consumer; authorized readback | 01, 03, 05; groups A 17, B 12 |
| Never-collapsed distinctions (captured≠stored≠inferred; unavailable≠healthy; timeout fabricates nothing) | **CLOSED** | explicit 13-state lifecycle record + machine codes; no fabricated capture/receipt/prediction | 03, 05; groups A/C |
| Restart-safe correlation / dedup | **CLOSED (isolated candidate)** | durable stores are truth; duplicate phase1 → one receipt; concurrent consumers → exactly one terminal publication; fresh-process verify | 03; group F 8 (real processes) |
| Failure/degradation taxonomy | **CLOSED** | explicit fail-closed codes; device failure/unknown/timeout/expired/conflict rejected; unavailable inference ≠ healthy | 03; group C |
| Event proposals (4 lifecycle events; stable dedup; receipt≠inference) | **PROPOSAL_ONLY** | `p6_cp04_events.py` (`p6-cp04-lifecycle-event-proposal/1.0`, `PROPOSED_NOT_EMITTED_NOT_DELIVERED`) | 06; group D 8 |
| Yellow-LED policy (verified durable receipt only; 2 s owner policy; never GPIO) | **PROPOSAL_ONLY** | `yellow_led_eligibility`; never claimed/actuated | 06; group E |
| Retention proposal usage (dry-run report only; owner durations only) | **PROPOSAL_ONLY** | `p6_cp04_retention.py` (`p6-cp04-retention-proposal/1.0`); deletes nothing | 06; group E |
| Degraded-camera independence | **COVERED_ISOLATED_CANDIDATE (structural)** | no coupling to irrigation/ventilation/actuator modules in the lane; camera failure never gates other subsystems | 07; groups A/C |
| Real approved-model lifecycle (cucumber + tomato) | **DONE — ACTUAL_APPROVED_MODEL_EXECUTION** | group G in qualified runtime (CPU-masked): full lifecycle through approved path; `declared_matches_trusted=True`; digest-verified readback; skip w/o torch (never faked) | 05; group G |
| Interface proposals G02 / P7-G04 / Central-P5-G01 | **PROPOSED** | `INTERFACE_REGISTER.md` IF-P6-CP04-01..03 | register |

---

## 1. Prior directive (04) — Entry / session binding (historical record)

| Field | Value |
|---|---|
| Repository | `abdelrahmanmohamedhafez7-droid/Agrisence` |
| Actual session branch | `arena/05177125-agrisence` |
| Official ref | `refs/heads/parallel/p6-g03-camera-inference` (left at base `3649cc69…`; NOT advanced) |
| Entry HEAD (Directive 04) | `682090a3809a0153022b46b717609303071619a7` (tree `e4aac84c94e397103020f4d98ccce51fc7c6e154`, parent `be5ba554…`) |
| Previous tested candidate | `de534d4a33cf159ed073528ace7aca7496ad2aaf` (tree `9ac3de52…`) — remains ancestor |
| Base ancestry | `3649cc69…` is ancestor of entry (YES); `de534d4a…` is ancestor of entry (YES) |
| Accepted F01 source blob | `33b3d6330de56f6df14e97790a25e30c21a0f45f` (file SHA-256 `2798037d7aad2626723f629da272a2e69f1ff33de180b95a8661a8f9b0a58452`) — UNCHANGED |
| Entry manifest (blob / sha / entries) | blob `fdbe8717…`, sha256 `118a279380cf520efc2cf229b2659ced415b498f90607e0e3168fadba5a85609`, 83 entries |
| Directive 03 frozen subject correspondence | 26/26 unchanged (0 changed) |

Entry binding evidence: `evidence/CP03/01_ENTRY_BINDING.txt` (entry head/tree/parent verified before any write; remote refs recorded).

## 2. Prior directive (04) — CP03 independent real inference worker (P6-R10..R14) — historical record

| Requirement | Disposition | Implementation | Evidence |
|---|---|---|---|
| CP02 residual — native strict probe ABI binding | **CLOSED** | `p6_jpeg_validator.py` + `p6_jpeg_strict_probe.py`: platform (Linux/x86_64/LE/64-bit), actual libjpeg sha `cc04bc42…`, JPEG API 6.2, libjpeg-turbo 3.2.0; unknown identity → `STRICT_PROBE_ABI_UNVERIFIED`; malformed `b923a19d…` (916 B) rejected, 15-MiB valid accepted; ldd-first bundled discovery + mapped-object membership | `02_CP02_RESIDUAL_CONTROLS.txt`; 13 A2 tests; residual bundle 37 passed |
| CP02 residual — same-content two-process retry | **CLOSED** | process-crash Case G (sequential + concurrent gated real processes): one committed receipt, identical receipt, no second terminal receipt, fresh-process verify; conflict + SIGKILL controls kept | `02_CP02_RESIDUAL_CONTROLS.txt`; `test_p6_cp02_corrective_process_crash_consistency.py` (9 tests) |
| CP03 handoff consumption + authoritative revalidation | **CLOSED (isolated candidate)** | `p6_inference_worker.py`: handoff is a hint; `read_scoped_bytes` re-read; 15-field compare; decoder re-validation; registry pin; deterministic `job_id` | 08; group A 60 tests |
| CP03 durable job states + lease/fencing/stale-worker prevention | **CLOSED (isolated candidate)** | `InferenceJobStore`: PENDING/CLAIMED_OR_RUNNING/RETRY_PENDING/SUCCEEDED/INCONCLUSIVE/UNAVAILABLE_OR_DEGRADED/TERMINAL_FAILURE; monotonic fencing token + attempt + lease; fenced `complete()`; `recover_expired`; real-process SIGKILL/takeover | 08, 09; groups B 24, E 6 |
| Exactly-once terminal publication ≠ exactly-once computation | **CLOSED (publication only)** | results PK `job_id` + terminal flip in one transaction; second publish → ALREADY_TERMINAL; computation may repeat after takeover (explicitly stated) | 08, 09; groups B/C/E |
| Immutable result provenance | **CLOSED (isolated candidate)** | canonical payload + `result_digest`; job/capture/receipt ids, scope, JPEG sha+len, crop, model/artifact shas, registry pin, class-map/preprocess/policy version, runtime identity, attempt, UTC | 07, 08; group C 27 tests |
| No fabricated results | **CLOSED** | verbatim prediction or null; INCONCLUSIVE = null label/0.0; TERMINAL_FAILURE null prediction; execution_class explicit | 07; groups C/D/F |
| Real approved model execution, CPU-masked | **DONE — ACTUAL_APPROVED_MODEL_EXECUTION** | `ApprovedModelPredictor` in P1-qualified consuming runtime: cucumber classifier + YOLO detector, tomato classifier; `CUDA_VISIBLE_DEVICES=-1`, `YOLO_AUTOINSTALL=False`, thread caps, `torch.set_num_threads(1)` | 03, 04, 05, 07; group D (5 real tests) |
| Real worker path per crop | **DONE — ACTUAL_APPROVED_MODEL_EXECUTION** | valid JPEG → durable receipt → admission → claim → real inference → persisted terminal result → authoritative readback (cucumber and tomato) | 07; group D |
| Worker test groups A–F | **DONE** | 139 worker tests (+13 residual A2 +2 Case G = 154 new; 369 total) | 08, 09, 11 |
| Interface proposals G02/G01/P2/P7 | **PROPOSED** | `INTERFACE_REGISTER.md` IF-P6-CP03-01..-04 | register |
| Evidence records | **DONE** | `evidence/CP03/01..13` + 12a | evidence dir |

## 3. CP03 modules (all under `scripts/parallel/p6_camera_inference/`)

- `p6_inference_worker.py` — NEW (96,357 B): `HANDOFF_VERSION p6-cp03-handoff/1.0`, `WORKER_PROTOCOL_VERSION p6-cp03-worker/1.0`, `RESULT_CONTRACT_VERSION p6-cp03-result/1.0`; `ApprovedModelPredictor`, `InferenceJobStore` (SQLite `inference_jobs.sqlite3`), `P6InferenceWorker` (`accept_handoff`, `process`, `read_terminal_result`), `runtime_identity`, `cpu_policy_check/snapshot`, `deterministic_job_id`, `seal_result_payload`/`compute_result_digest`.
- `p6_jpeg_validator.py` — `_ldd_libjpeg` restored as first discovery step; `_bundled_libjpeg_path` must resolve inside `pillow.libs` AND equal the image extension's ldd dependency else `foreign_dependency`; `native_abi_binding()` binds only a mapped libjpeg object (`proc_maps_libjpeg_objects`).
- `p6_jpeg_strict_probe.py` — ABI profile binding (platform, libjpeg sha, API 6.2, turbo 3.2.0), exit 96/97, `--abi-only`.
- Other modules (`p6_capture_admission.py`, `p6_protected_storage.py`, `p6_upload_service.py`, `p6_retention_proposal.py`, `p6_p7_event_proposal.py`, `p6_manifest_tool.py`, `p6_contract_seam.py`, `__init__.py`) unchanged since Directive 03.

## 4. Tests actually executed (Directive 04, frozen subject)

Runtime classes: **QUALIFIED_CONSUMING_RUNTIME** `/home/user/p1-d04-runtime` (CPython 3.12.12, torch 2.11.0+cu130, torchvision 0.26.0, ultralytics 8.4.192, numpy 2.1.3, Pillow 13.0.0, libjpeg-turbo 3.2.0 sha `cc04bc42…`; CPU-masked env; `R7-EXP` recovery manifest `ecad5d9e…`) and **ORDINARY_DEVELOPMENT_CONTRACT_TEST_ENV** `/tmp/agrisense_p6_cp01_venv` (CPython 3.11.2, pytest 9.2.0, rfc8785 0.1.4, jsonschema 4.25.1, Pillow 13.0.0; no torch → 5 real-model tests skip, never faked).

Subject frozen in `evidence/CP03/10_FROZEN_EXECUTABLE_SUBJECT.tsv` (36 executable files: 11 scripts + 25 tests/support) BEFORE the acceptance run; re-verified unchanged after (0 changed, 0 missing).

| Run | Command (cwd = ACTIVE_ROOT) | Result |
|---|---|---|
| P6 acceptance (final, frozen subject, qualified runtime, CPU-masked) | `pytest tests/parallel/p6_camera_inference -q -p no:cacheprovider --junitxml=…/11_FINAL_ACCEPTANCE_JUNIT.xml` | **369 passed, 0 failed, 0 skipped, 0 errors** (`time=38.256`) |
| P6 acceptance (CP01 disposable venv) | same, CPython 3.11.2 venv | **364 passed, 5 skipped** (real-model tests skip; never faked) |
| CP02 residual bundle | `pytest test_p6_cp03_corrective_native_abi.py test_p6_cp02_corrective_decoder_gate.py test_p6_cp02_corrective_process_crash_consistency.py` | **37 passed** (13 native_abi incl. 2 Case G) |
| Group D under qualified runtime | `pytest test_p6_cp03_worker_group_d_real_model.py` | **9 passed** (5 ACTUAL_APPROVED_MODEL_EXECUTION) |
| F01 accepted frozen suites | `pytest tests/test_f01_d1_contracts.py tests/test_f01_d2_contracts.py tests/test_f01_e2a_contracts.py tests/test_f01_e2b_artifacts.py tests/test_f01_e2r1_contracts.py` | **601 passed** (`iot/f01_contracts.py` unchanged) |
| F04 camera node | `pytest tests/test_f04_camera_node.py` | **9 passed, 1 skipped** (no mosquitto) |
| P1 real-model suite | `pytest tests/test_m3_b_real_models.py` (sha `628be251…6eac`, identical to P1 exec tree) | **18 passed** under qualified runtime |

Breakdown (369): seam 62, manifest 8, jpeg 19, admission 20, storage 12, idempotence 14, discriminator 10, proposal 4, corrective receipt-identity 8, storage-hardening 14, decoder-gate 15, authoritative-read 17, process-crash 9 (7+2 Case G), mutants 5, **native-abi 13**, **CP03 group A 60, B 24, C 27, D 9, E 6, F 13**.

**Evidence tiers:** `ACTUAL_ISOLATED_IMPLEMENTATION`, `SYNTHETIC_FIXTURE_CONTROL`, `ACTUAL_APPROVED_MODEL_EXECUTION` (real approved weights, CPU-masked, qualified consuming runtime). No `QUALIFIED_REAL_MODEL_EXECUTION` (product), `INTEGRATED_SYSTEM_EXECUTION`, or `PHYSICAL_HARDWARE_EXECUTION` is claimed.

**Fixtures:** all JPEGs are `GENERATED_DETERMINISTIC_TEST_INPUT` (Pillow 13.0.0 solid-colour) — not leaf photos, not physical captures. Real-model tests use the same synthetic JPEG through the worker.

**No full PASS on metadata/synthetic-only evidence:** P6-T08 is `PASS_ISOLATED_REAL_MODEL_CANDIDATE` (isolated lane; model `release_status` still development-only); T12 `PROPOSAL_ONLY`; T09/T10 `COVERED_ISOLATED_CANDIDATE`; G03 integrated acceptance NOT claimed.

## 5. Coverage inventory (T01–T13)

| Control | CP03 status |
|---|---|
| P6-T01 valid capture & real JPEG | COVERED_ISOLATED_CANDIDATE (worker re-validates with approved decoder + strict ABI binding) |
| P6-T02 wrong scope/device/crop/job/version | COVERED_ISOLATED_CANDIDATE (authority-derived read; revoked/expired refuses; handoff tamper refused) |
| P6-T03 exact size boundary | COVERED_ISOLATED_CANDIDATE (unchanged: 15 MiB accept, 15 MiB+1 reject) |
| P6-T04 MIME/magic/decode/truncation/hash | COVERED_ISOLATED_CANDIDATE (ABI binding; malformed 916 B rejected; 15 MiB valid accepted) |
| P6-T05 traversal/symlink/unauthorized read | COVERED_ISOLATED_CANDIDATE (scoped read; job-store root/db/sidecar hardened 0700/0600) |
| P6-T06 duplicate & conflicting bytes | COVERED_ISOLATED_CANDIDATE (two-process same-content retry; conflict audit) |
| P6-T07 durable restart after receipt | COVERED_ISOLATED_CANDIDATE (durable job store; SIGKILL after_claim/before_publish; fresh-process verify) |
| P6-T08 approved real model & provenance | **PASS_ISOLATED_REAL_MODEL_CANDIDATE** (real cucumber classifier+detector, tomato classifier; immutable provenance; NOT integrated) |
| P6-T09 unsupported input/quality/abstention/model missing | COVERED_ISOLATED_CANDIDATE (INCONCLUSIVE / UNAVAILABLE_OR_DEGRADED / TERMINAL_FAILURE with null prediction) |
| P6-T10 concurrent/retry job dedup | COVERED_ISOLATED_CANDIDATE (deterministic job_id, lease/fencing, exactly-once terminal publication) |
| P6-T11 receipt separate from inference completion | COVERED_ISOLATED_CANDIDATE (receipt stays durable upload; separate immutable result row) |
| P6-T12 events & independent degraded camera | PROPOSAL_ONLY (IF-P6-CP03-04; PROPOSED_NOT_EMITTED_NOT_DELIVERED; CP04 remains open) |
| P6-T13 causal validation/dedup mutation | COVERED_ISOLATED_CANDIDATE (worker mutants fence-ignoring, receipt-compare-skipping, label-fabricating) |
| P6-T12 (Directive 05) | CP04 PROPOSAL_ONLY: 4 lifecycle event proposals + yellow policy + retention dry-run; degraded-camera independence structural; see `evidence/CP04/04_CP04_REQUIREMENT_COVERAGE.txt` and `REQUIREMENT_MATRIX.csv` CP04Status column |

## 6. Runtime identity (Directive 04)

Qualified consuming runtime `/home/user/p1-d04-runtime`: CPython 3.12.12, sqlite 3.50.4, openssl 3.0.20, zlib 1.3.1; torch 2.11.0+cu130, torchvision 0.26.0, tensorflow 2.20.0, ultralytics 8.4.192, numpy 2.1.3, Pillow 13.0.0, fastapi 0.165.0, httpx 0.29.0, rfc8785 0.1.4, jsonschema 4.26.0; 123-package freeze sha `75d305cf`; COLD_RUNTIME_QUALIFIED `dc180f1b…cfcc`. P6 imports and passes under `env -i … -IB`; decoder identity approved (`cc04bc42…`, API 6.2, turbo 3.2.0); CPU-masked policy enforced. Runtime/venv lives outside Git. DISPOSABLE CP01 venv `/tmp/agrisense_p6_cp01_venv` (CPython 3.11.2) for contract tests.

## 7. P1 consuming-allocation recovery (bounded, once)

`evidence/CP03/06_P1_CONSUMING_RECOVERY.txt`: single bounded campaign against immutable P1 executable commit `f2b79f45…` (never P1_FINAL `ad830a79`); separate detached checkout `/home/user/p1-d04-exec`; stages C03/C07/C08/C10/C13 → COLD_RUNTIME_QUALIFIED; full resume exit 0; export 1054 files (text/JSON, no binaries) with manifest `ecad5d9e…`, PASS 22:53:25Z. P1 source/refs read-only; no P1 evidence modified; exported copy under `evidence/CP03/P1_CONSUMING_RECOVERY/R7-EXP/`.

## 8. Cross-lane dependencies / interface proposals

See `INTERFACE_REGISTER.md` IF-P6-CP03-01 (worker + handoff revalidation), IF-P6-CP03-02 (inference-job lease/fencing proposal to G02), IF-P6-CP03-03 (job status DTO to P2), IF-P6-CP03-04 (inference-status event to P7/G04) — all PROPOSED. Prior IF-P6-CP02-01..06 remain. No other lane modified.

## 9. Source gaps (recorded, not fabricated)

`AGRISENSE_NEW_CENTRAL_MASTER_HANDOFF_20261211.md` (SHA256 `3013e429…`) remains absent from all fetched refs; its G03 wording was not recovered and is not invented.

## 10. Publication record (Directive 05-R1 recovery/preservation)

| Field | Value |
|---|---|
| Execution branch | `arena/05177125-agrisence` (only ref pushed; non-force FF) |
| Entry / verified remote head | `7dedba6fa196aa2116b367b0e919d77096352a11` (tree `9501c858…`, parent `07252997…`) — Directive 04 readback head |
| Recovery scenario | **A — all source and evidence survived**; 52/52 frozen-subject files verified; surviving snapshot byte-identical to Central's independent reconstruction (1192/1192) |
| Recovery patch | NOT applied (Scenario A); identity verified read-only: 514806 B, sha256 `33f8cd02acf2217038e84642b347c8bc906db70a1d8c499e86020a33f3139854`, 45 changed files (29 added + 16 modified) |
| Source-preservation commit | (SHA recorded in the readback follow-up commit and the Directive 05-R1 final report; not self-referenced) |
| Push | FF non-force to `refs/heads/arena/05177125-agrisence`; `parallel/p6-g03-camera-inference` left at `3649cc69…` (not advanced); `main`/`central-integration`/`p1-runtime-recovery` untouched |
| Runtime | historical `/home/user/p1-d04-*` and disposable venv ABSENT after the interruption; qualification status in `evidence/CP04/13_D05R1_RUNTIME_AND_FINAL_ACCEPTANCE.txt` |
| Recovery record | `evidence/CP04/12_D05R1_RECOVERY_RECORD.txt` |
| Frozen subject | `evidence/CP04/09_CP04_FROZEN_EXECUTABLE_SUBJECT.tsv` (52 files, verified 52/52) |
| Final acceptance | `evidence/CP04/13_D05R1_RUNTIME_AND_FINAL_ACCEPTANCE.txt` + `10_CP04_FINAL_ACCEPTANCE_JUNIT.xml` (see that record for actual interpreter/result) |
| Authenticated readback | `evidence/CP04/11_AUTHENTICATED_READBACK.txt` |
| Manifest | regenerated from Git index/tree blobs after the preservation commit; exact coverage recorded below |

`NO_MERGE=true NO_PRODUCTION=true NO_PHYSICAL_ACTUATION=true NO_EVENT_EMISSION=true NO_GPIO_LED=true NO_RETENTION_EXECUTION=true NO_OTHER_LANE_MODIFICATION=true NO_DEPENDENCY_REPIN=true NO_MODEL_RETRAINING=true NO_OFFICIAL_REF_ADVANCEMENT=true NO_SHARED_PATH_MODIFICATION=true`

## 11. Next checkpoint

Independent Central review of the Directive 05 candidate (`P6_CP03_CORRECTED_CP04_PUBLISHED_PENDING_INDEPENDENT_REVIEW`). Open obligations in `evidence/CP04/08_CP04_OPEN_OBLIGATIONS.txt`: G01/G02 authority + camera-job interface absent (lane-local fixtures); scheduling owner G02; event delivery owner P7/G04 (4 events PROPOSED_NOT_EMITTED_NOT_DELIVERED); yellow LED / GPIO owner absent (policy proposal only); retention executor absent (dry-run only); P2 DTO / G03 integration; runtime provisioning (qualified but not deployed; model release development-only); no physical capture/diagnosis; exactly-once computation NOT claimed; power-loss NOT claimed; G03 integrated acceptance NOT claimed.
