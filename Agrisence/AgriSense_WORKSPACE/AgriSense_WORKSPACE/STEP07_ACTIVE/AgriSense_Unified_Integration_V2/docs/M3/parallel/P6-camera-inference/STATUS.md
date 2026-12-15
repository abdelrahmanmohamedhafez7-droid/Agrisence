# P6 / G03 Camera & Inference Lane — Status

**Checkpoint (current):** `P6_CP05_D06_R3_FINAL_GATE_QUALIFIED_RECONCILED`
**Disposition:** `P6_FINAL_GATE_PASS_BY_RECONCILED_ISOLATED_SUITE_EVIDENCE` (not integrated G03 acceptance). The authorized same-target P1 resume completed C01–C13 with exit 0 and `COLD_RUNTIME_QUALIFIED`; the final fingerprint is `e9af7eb5ff63563e7351167cfc90f89fab45948b67abe95fe8c6fb8e5f35745d`. Post-run verification recomputed that fingerprint, rechecked runtime survival, and verified the 53-entry executable subject unchanged (CP05/30; SHA-256 `1f96f57b2051911e2f82809ad3ed83ad48ba9e9cccf7ffe352fc89e370eeeebe`). Suite evidence: P6 539 passed/1 approved in-policy skip; F01 601 passed; F04 10 passed in the separate accepted CP05/27 rerun; immutable P1 real-model 18 passed; cucumber/tomato lifecycle 2 passed; incompatible-CPU negative control 1 passed. The original sequential executor remains preserved with exit 1 from its initial F04 setup error; the independent F04 rerun resolves the suite evidence, but no single all-green executor exit 0 is claimed. See §14 and `FINAL_CENTRAL_HANDOFF.md`.
**Digest reconciliation:** `5cc84e807ddf2576cf3730b49fd9866c0637d036bef1b5f39d3b12b512e79b8d` is the 15,630-byte, 53-row pre-test subject TSV digest; `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597` is the distinct 123-package scientific P1 venv `pip freeze --all` digest. They are different artifacts, not competing hashes. The qualified scientific runtime remains Paho-free; no runtime package was installed.
**Boundaries:** The historical unauthorized D06-R2 start remains uncertified and preserved. Cucumber remains development-only with external validation pending; tomato remains validation-blocked/development-only. No field-accuracy, production, hardware/physical-actuation, event-delivery, retention-deletion, or integrated G03 acceptance is claimed.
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
| Yellow-LED policy (verified durable receipt only; approved nonblocking 2-second pulse after durable receipt — duration, not delay; never GPIO) | **PROPOSAL_ONLY** | `yellow_led_eligibility` (`YELLOW_POLICY_PULSE_SECONDS=2.0`); never claimed/actuated | 06; group E |
| Retention proposal usage (dry-run report only; owner durations only) | **PROPOSAL_ONLY** | `p6_cp04_retention.py` (`p6-cp04-retention-proposal/1.0`); deletes nothing | 06; group E |
| Degraded-camera independence | **COVERED_ISOLATED_CANDIDATE (structural)** | no coupling to irrigation/ventilation/actuator modules in the lane; camera failure never gates other subsystems | 07; groups A/C |
| Real approved-model lifecycle (cucumber + tomato) | **DONE — ACTUAL_APPROVED_MODEL_EXECUTION** | group G in qualified runtime (CPU-masked): full lifecycle through approved path; `declared_matches_trusted=True`; digest-verified readback; skip w/o torch (never faked) | 05; group G |
| Interface proposals G02 / P7-G04 / Central-P5-G01 | **PROPOSED** | `INTERFACE_REGISTER.md` IF-P6-CP04-01..03 | register |

## 0c. Directive 05-R1 — runtime revalidation + final frozen-subject acceptance (CURRENT numbers)

| Run | Command | Result |
|---|---|---|
| **P6 final acceptance** (frozen subject 52, qualified runtime `/home/user/p1-d05-runtime`, CPU-masked) | `python -IB -m pytest tests/parallel/p6_camera_inference -q -p no:cacheprovider --junitxml=…/evidence/CP04/10_CP04_FINAL_ACCEPTANCE_JUNIT.xml` | **518 passed, 1 skipped, 0 failed, 0 errors** (519 collected; `time=65.170`; JUnit sha `dacde6f0…`) |
| Frozen-subject integrity | `evidence/CP04/09_CP04_FROZEN_EXECUTABLE_SUBJECT.tsv` (52: 14 scripts + 38 tests) | **52/52 unchanged after the run** (0 changed, 0 missing; TSV sha `dfd028a1…`) |
| CP04 lifecycle verify (real models) | `/tmp/d05_cp04_verify.py` in recovered runtime | `CP04_VERIFY_OK` — cucumber `Gummy_Stem_Blight` 0.3979 / tomato `Tomato___Late_blight` 0.415376; consumer SUCCEEDED; controls fail-closed; yellow pulse reconciled; retention DRY_RUN 0 deletions (`evidence/CP04/05`) |
| Corrective R10–R13 | `pytest test_p6_cp03_corrective_r10..r13` (CP01 venv) | **84 passed** |
| CP04 groups A–G | `pytest test_p6_cp04_group_{a..g}` (CP01 venv) | **64 passed, 2 skipped** (real-model group G skips w/o torch; never faked) |
| P6 suite (CP01 disposable venv) | `pytest tests/parallel/p6_camera_inference` (CPython 3.11.2) | **512 passed, 7 skipped** (real-model tests skip; never faked) |
| F01 accepted frozen suites | `pytest tests/test_f01_d1_contracts.py … e2r1_contracts.py` | **601 passed** (F01 blob 33b3d633… unchanged) |
| F04 camera node | `pytest tests/test_f04_camera_node.py` | **9 passed, 1 skipped** (no mosquitto) |
| P1 real-model suite | `pytest tests/test_m3_b_real_models.py` (recovered runtime) | **18 passed** |

The 1 skipped test in the final acceptance is the *by-design negative control* `test_cp04_g2_cpu_policy_violation_refuses_real_model` (it skips when the CPU-masked policy is already satisfied in the environment). The positive real-model tests ran under the approved path and are `ACTUAL_APPROVED_MODEL_EXECUTION`.

**Yellow-pulse semantics reconciliation (Directive 05-R1):** approved contract = *"yellow nonblocking 2-second pulse after backend durable upload receipt (not model accuracy)"* → 2 s is the **pulse DURATION after the durable receipt**, not a delay. Corrected: `YELLOW_POLICY_DELAY_SECONDS` → `YELLOW_POLICY_PULSE_SECONDS=2.0`, `YellowLedProposal.policy_delay_seconds` → `pulse_seconds` (+ `nonblocking=True`); receipt commit instant is the trigger; trusted clock before commit fails closed (`YELLOW_TIME_BEFORE_COMMIT`); `YELLOW_DELAY_NOT_ELAPSED` retired; group E updated; docs/evidence/matrix/interface register reconciled. A new frozen subject was generated because code changed.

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

## 6. Runtime identity

**Directive 05-R1 (CURRENT):** recovered qualified consuming runtime `/home/user/p1-d05-runtime` (recovery campaign `d05-20261215` / `R7-D05`): CPython 3.12.12, sqlite 3.50.4, torch 2.11.0+cu130, torchvision 0.26.0+cu130, ultralytics 8.4.192, numpy 2.1.3, Pillow 13.0.0 (libjpeg-turbo 3.2.0, jpg 6.2, decoder approved=True), pytest 9.2.0; 123-package freeze sha `75d305cf…` (= P1 lock unchanged; no dependency repinned); NEW fingerprint `ab466400…a4bc`; `COLD_RUNTIME_QUALIFIED`; CPU-masked env enforced. Runtime/venv lives outside Git. See `evidence/CP04/13_D05R1_RUNTIME_AND_FINAL_ACCEPTANCE.txt`.

**Directive 04 (historical; runtime lost in the interruption):** `/home/user/p1-d04-runtime`: CPython 3.12.12, sqlite 3.50.4, openssl 3.0.20, zlib 1.3.1; torch 2.11.0+cu130, torchvision 0.26.0, tensorflow 2.20.0, ultralytics 8.4.192, numpy 2.1.3, Pillow 13.0.0, fastapi 0.165.0, httpx 0.29.0, rfc8785 0.1.4, jsonschema 4.26.0; 123-package freeze sha `75d305cf`; COLD_RUNTIME_QUALIFIED `dc180f1b…cfcc`. P6 imports and passes under `env -i … -IB`; decoder identity approved (`cc04bc42…`, API 6.2, turbo 3.2.0); CPU-masked policy enforced. Runtime/venv lives outside Git. DISPOSABLE CP01 venv `/tmp/agrisense_p6_cp01_venv` (CPython 3.11.2) for contract tests.

## 7. P1 consuming-allocation recovery (bounded)

**Directive 05-R1 (CURRENT):** the historical Directive 04 runtime was ABSENT at continuation start (all `/home/user/p1-d04-*` dirs and `/tmp/agrisense_p6_cp01_venv` gone). ONE new bounded P6 consuming-runtime recovery campaign was run: separate detached checkout `/home/user/p1-d05-exec`, immutable P1 executable entry `f2b79f45…` (tree `00fbfa90…`; never P1_FINAL `ad830a79`), disjoint owner-private roots `/home/user/p1-d05-{runtime,broker,evidence,logs}`, positional prefix (never `--prefix`), live gates passed (disk ~18.6 GiB ≥ 15 GiB floor; RAM 3.7 GB ≥ 2.5M KiB; affinity 2; inodes 5.68M ≥ 100k). Staged C01–C03 (exit 10) → C04–C07 (exit 10) → C08 122 sequential wheels (exit 10) → C09–C10 qualify+broker (exit 10) → C11–C13 exit 0 `COLD_RUNTIME_QUALIFIED`, NEW fingerprint `ab466400…` (never reused `dc180f1b`). Export: `evidence/CP04/P1_CONSUMING_RECOVERY/R7-D05/` 971 files, manifest `21553175…`, exact-byte verified PASS. P1 source/refs/evidence read-only.

**Directive 04 (historical):**

`evidence/CP03/06_P1_CONSUMING_RECOVERY.txt`: single bounded campaign against immutable P1 executable commit `f2b79f45…` (never P1_FINAL `ad830a79`); separate detached checkout `/home/user/p1-d04-exec`; stages C03/C07/C08/C10/C13 → COLD_RUNTIME_QUALIFIED; full resume exit 0; export 1054 files (text/JSON, no binaries) with manifest `ecad5d9e…`, PASS 22:53:25Z. P1 source/refs read-only; no P1 evidence modified; exported copy under `evidence/CP03/P1_CONSUMING_RECOVERY/R7-EXP/`.

## 8. Cross-lane dependencies / interface proposals

See `INTERFACE_REGISTER.md` IF-P6-CP03-01 (worker + handoff revalidation), IF-P6-CP03-02 (inference-job lease/fencing proposal to G02), IF-P6-CP03-03 (job status DTO to P2), IF-P6-CP03-04 (inference-status event to P7/G04) — all PROPOSED. Prior IF-P6-CP02-01..06 remain. No other lane modified.

## 9. Source gaps (recorded, not fabricated)

`AGRISENSE_NEW_CENTRAL_MASTER_HANDOFF_20261211.md` (SHA256 `3013e429…`) remains absent from all fetched refs; its G03 wording was not recovered and is not invented.

## 10. Publication record (Directive 05-R1 final)

| Field | Value |
|---|---|
| Execution branch | `arena/05177125-agrisence` (only ref pushed; non-force FF) |
| Verified remote head at continuation | `7dedba6fa196aa2116b367b0e919d77096352a11` (tree `9501c858…`) — Directive 04 readback head |
| Recovery scenario | **A — all source and evidence survived**; 52/52 frozen-subject files verified; surviving snapshot byte-identical to Central's reconstruction (1192/1192); recovery patch NOT applied (verified read-only: 514806 B, sha256 `33f8cd02…`) |
| Source-preservation commit | `3635269ae6b3fe99be63e77959758c383e697fa8` (tree `ddfbdc5af406edc28b8287c87a9e04861a0549c8`, parent `7dedba6f…`) — pushed + verified remote (FF `7dedba6f..3635269a`) |
| Runtime | recovered + qualified `/home/user/p1-d05-runtime`; NEW fingerprint `ab466400326b5f0bbcff441b0f15297dd9c468969c88aa882281bdf80c6ba4bc`; one bootstrapping campaign (`d05-20261215`/`R7-D05`), export 971 files exact-byte PASS `21553175…` |
| Yellow-pulse reconciliation | approved contract = nonblocking 2-second PULSE after the durable receipt (duration, not delay); code/docs/tests reconciled (`YELLOW_POLICY_PULSE_SECONDS=2.0`, `pulse_seconds`, `nonblocking=True`, `YELLOW_TIME_BEFORE_COMMIT`; delay constant retired); new frozen subject generated because code changed |
| Frozen subject | `evidence/CP04/09_CP04_FROZEN_EXECUTABLE_SUBJECT.tsv` (52 entries: 14 scripts + 38 tests; TSV sha256 `dfd028a1…`); verified 52/52 UNCHANGED after the acceptance run |
| Final acceptance (qualified runtime, CPU-masked) | **518 passed, 1 skipped, 0 failed, 0 errors** (519 collected; time 65.170 s); JUnit `evidence/CP04/10_CP04_FINAL_ACCEPTANCE_JUNIT.xml` sha256 `dacde6f0…`; the 1 skip is the by-design negative control (`test_cp04_g2_cpu_policy_violation_refuses_real_model` skips because the CPU-masked policy is already satisfied) |
| CP04 lifecycle verify (recovered runtime) | `evidence/CP04/05_CP04_LIFECYCLE_VERIFICATION.txt` — `CP04_VERIFY_OK`; cucumber `Gummy_Stem_Blight` 0.3979, tomato `Tomato___Late_blight` 0.415376 (`ACTUAL_APPROVED_MODEL_EXECUTION`, declared_matches_trusted=True); consumer SUCCEEDED published=True; controls fail-closed; yellow at commit eligible=True pulse 2.0 s; retention DRY_RUN 0 deletions |
| Cross-lane re-check (recovered runtime) | F01 601 passed; F04 camera 9 passed / 1 skipped; P1 real-model 18 passed — `evidence/CP04/14_D05R1_CROSS_LANE_AND_REAL_MODEL_RECHECK.txt` |
| Recovery/runtime evidence | `evidence/CP04/12_D05R1_RECOVERY_RECORD.txt`, `13_D05R1_RUNTIME_AND_FINAL_ACCEPTANCE.txt`, `CP04/P1_CONSUMING_RECOVERY/R7-D05/` |
| Published final-acceptance subject | `82b61dfe51bb9953f9d3a2b563ba0d333cbccff5` (tree `fd39841cd14990dffd5730ac7d66e0bb432919ae`, parent `3635269a…`) — FF non-force push to `refs/heads/arena/05177125-agrisence` (`3635269a..82b61dfe`) |
| Manifest at subject commit | 2168 entries, blob `8fd6c19f…`, sha256 `e72590723dabe766fdee16bab7a31c19d8ae852be4c46c2a485ea59b577eb61b`; valid 2168/2168 at the remote commit |
| Authenticated readback | `evidence/CP04/11_AUTHENTICATED_READBACK.txt` — remote head/tree match YES; subtree match docs/scripts/tests YES; manifest sha match YES; frozen subject 52/52 remote match; manifest valid 2168/2168 at remote; official ref unchanged `3649cc69…` |
| Readback evidence commit | publication follow-up commit (SHA in the Directive 05-R1 final report; not self-referenced); executable subject remains `82b61dfe…` |
| Other refs | official `parallel/p6-g03-camera-inference` left at `3649cc69…`; `main`/`central-integration`/`p1-runtime-recovery` untouched |

`NO_MERGE=true NO_PRODUCTION=true NO_PHYSICAL_ACTUATION=true NO_EVENT_EMISSION=true NO_GPIO_LED=true NO_RETENTION_EXECUTION=true NO_OTHER_LANE_MODIFICATION=true NO_DEPENDENCY_REPIN=true NO_MODEL_RETRAINING=true NO_OFFICIAL_REF_ADVANCEMENT=true NO_SHARED_PATH_MODIFICATION=true`

## 11. Directive 06-R2 — corrected source, focused evidence, and next checkpoint

The published Directive 05 candidate remains historical; it is not acceptance of Directive 06 changes. At entry, the active branch and remote both pointed to `75f30e9969e4e05f21324ca8bccca2e569da8d4b` (parent `96d2544ee079492db3db78729d449155c0f41cca`). The surviving increment was preserved first in commit `0a01e2a8cc52722ff2a11921b5ebdb6e6678f8f4` (tree `c0ae0b585eff43335f23b7c7a1f8921e228656a1`, parent `75f30e99…`), pushed non-force and authenticated-readback verified with exact P6 manifest coverage 2172/2172. This preservation commit contains the initial R14–R16 implementation and grant-ID/service/worker edits; it is not final acceptance.

The current corrected working increment closes the three finite source gaps: R14 receipt-first recovery before any new capture/status/upload, identity/data/JPEG revalidation and independent-grant resume; R15 actual state classification with a distinct inconclusive lifecycle status and explicit `inference_healthy` semantics (technical result availability only, never plant-health diagnosis); R16 event proposal schema v2.0 with separate capture-job and deterministic inference-job identities bound into stable event identity. Explicit mismatching caller bytes fail closed; a persisted receipt does not require or call the payload provider. The existing A6b/C4 and CP05 terminal replay expectations were corrected as requirement changes: no repeated capture/upload transition, but no relaxation of durable receipt, job, authorization, or digest checks.

Focused evidence is `evidence/CP05/03_D06R2_FOCUSED_ACCEPTANCE.txt` and its JUnit `evidence/CP05/03_D06R2_FOCUSED_JUNIT.xml` (SHA-256 `d44c36145fea91497aae1e8d6b07f16c5ab0eae2214d7d240a92944d037c51cf`): CP04 groups A–G plus CP05 — **84 passed, 2 skipped, 0 failed**. The two skips are approved-model cucumber/tomato positive cases because torch is absent from `/tmp/agrisense_p6_cp01_venv`; they are not model executions. This is focused-only evidence, not the final P6/F01/F04/P1 regression, not qualified approved-model execution, and not the final Central handoff.

At the source checkpoint above, the corrected source and focused evidence had been published and no new P1 controller invocation had yet started. A later final-gate check found the named reusable-runtime targets absent, but the D06-R1 one-campaign budget was not established. A cold controller was then started before that required budget gate and stopped after C01–C04 PASS, at C05 `RUNNING` with zero commands. This is disclosed as an instruction-gate failure, not qualification; preserve its partial roots and do not resume/retry without Central adjudication. See the current final-gate status in §12 and `evidence/CP05/04_FINAL_GATE_BLOCKER.txt`.

Carry forward CP04 open obligations in `evidence/CP04/08_CP04_OPEN_OBLIGATIONS.txt`: G01/G02 authority and camera-job interface absent (lane-local fixtures); scheduling owner G02; event-delivery owner P7/G04 (events remain `PROPOSED_NOT_EMITTED_NOT_DELIVERED`); yellow LED/GPIO owner absent (policy proposal only); retention executor absent (dry-run only); P2 DTO / G03 integration; runtime provisioning (historically qualified but not deployed; model release development-only); no physical capture/diagnosis; exactly-once computation and power-loss behavior NOT claimed; G03 integrated acceptance NOT claimed. No production, notification delivery, retention deletion, or physical actuation is authorized.

## 12. Directive 06-R2 — final gate result (2026-12-15 UTC)

**Final disposition:** `P6_FINAL_HANDOFF_BLOCKED_BY_EXACT_REMAINING_OBLIGATION`.

The R14–R16 corrected source and focused tests are already published at source checkpoint `6c2a2f08c0ce3faae68980ea1feb47029a1f804d` (tree `2fe700cb88eb85c40b2930d28b3702c5588a7b47`). Focused CP04 A–G plus CP05: 86 collected, 84 passed, 2 skipped, 0 failed/errors. All 20 CP05 parameter-expanded cases passed. The only skips are the approved cucumber/tomato positive-model cases because `torch` is absent. The focused JUnit is 25,598 bytes, SHA-256 `d44c36145fea91497aae1e8d6b07f16c5ab0eae2214d7d240a92944d037c51cf`. Exact executable source/test byte identities and R14–R16 control mapping are in `FINAL_CENTRAL_HANDOFF.md`.

No reusable qualified runtime was found at the recorded locations before the stopped invocation; the D06-R1 one-campaign budget was not verified. A controller was started before that gate was established and stopped after C01–C04 PASS, at C05 `RUNNING` with zero commands. C06–C13 were not reached. Its partial roots and stage receipts are preserved in `evidence/CP05/04_FINAL_GATE_BLOCKER.txt`; the partial build-tools prefix is not a qualified runtime. No current D06 runtime fingerprint exists; the old D05 fingerprint is historical and was not reused.

The required approved model hash checks, both CPU-masked real-model crops, separate incompatible-CPU negative control, complete P6 suite, five F01 suites, F04 camera suite, P1 real-model suite, final frozen-subject byte verification, and final acceptance were **not run**. Central must adjudicate the campaign budget and retained C01–C04/C05-RUNNING attempt and authorize a qualified runtime path before any such execution. Do not resume or retry the cold controller, repeat CP01–CP04, or open CP06 without that direction.

The final handoff is `FINAL_CENTRAL_HANDOFF.md`. Its SHA-256/Git blob are recorded in the current-state block of `STATUS.json` and the corresponding Git-tree-derived `HANDOFF_MANIFEST.json` entry. The published D06-R2 blocked manifest covered 2176/2176 indexed P6 paths and was validated against all staged Git blobs, byte counts, SHA-256 digests, and working-tree bytes. Protected `refs/heads/parallel/p6-g03-camera-inference` remains `3649cc69e16ecd49d80ca08a0bf806738a1f888f`; only `arena/05177125-agrisence` is eligible for non-force publication. Integrated G03 acceptance, production, physical capture/diagnosis, notification, retention deletion, event delivery, GPIO/LED or hardware actuation remain unclaimed and unauthorized.

## 13. Directive 06-R3 — authorization-time pre-run snapshot (historical; superseded by §14)

**Historical snapshot only:** the following text records the state immediately after Central authorized continuation and before the P1 resumes/regression. It is retained for chronology; §14 below is the current closeout.

Central decision `P6_D06_R3_RUNTIME_ADJUDICATION_01` explicitly permits same-target continuation, recognizes the original D06-R2 invocation as a started campaign, and does not retroactively certify it. The blocked D06-R2 handoff and exact error evidence remain preserved in the prior publication and `evidence/CP05/04_FINAL_GATE_BLOCKER.txt`.

Read-only entry checks matched local/remote execution head `f0b1909ff92024321634932f0ffd7a2d8fdf2f32`, tree `817c73b518b7a2ad4c4572a63b06e649253b9a5b`, branch `arena/05177125-agrisence`, and official P6 head `3649cc69e16ecd49d80ca08a0bf806738a1f888f`. The detached P1 executable worktree is clean at entry `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` / tree `00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7`.

The retained D06-R2 `target.json`, C01–C04 receipts, and C05 attempt all match their recorded SHA-256 identities and the same target contract. C01–C04 are PASS; C05 remains `RUNNING` with zero commands; C06–C13 are not reached. No controller process or matching lock owns the target. Runtime, broker, evidence, and log roots are owner-private mode `0700`, disjoint, and retain their contents. Same-target continuation is selected; no replacement campaign is used or started.

Current resource snapshot: two CPU-affinity slots; 3,658,316 KiB available RAM; 18,674,556,928 bytes free disk; 5,658,185 free inodes. The C02/C08 disk, RAM, CPU and inode gates pass. The current executable subject was enumerated from the exact entry tree and frozen as 53 Python files (14 P6 script files and 39 P6 test/support files), with path/mode/bytes/SHA-256/Git blob, at `evidence/CP05/06_D06R3_PRETEST_EXECUTABLE_SUBJECT.tsv`.

At the time of this authorization snapshot, the incompatible-CPU control had passed (1 passed, 0 skipped) and the P1 same-target resume/regression had not yet run. The authorization-time status and chronology are retained here; the final results and current disposition are in §14.

## 14. Directive 06-R3 — final closeout and post-run reconciliation

**Closeout evidence:** `evidence/CP05/30_D06R3_POSTRUN_VERIFICATION.txt` (26,676 bytes; SHA-256 `1f96f57b2051911e2f82809ad3ed83ad48ba9e9cccf7ffe352fc89e370eeeebe`), generated by the read-only audit `evidence/CP05/29_D06R3_POSTRUN_AUDIT.py`. The audit revalidated local/remote execution ref identity, protected official ref, detached P1 checkout, target contract, C01–C13 receipts and journals, the immutable runtime and broker payload, all JUnit files, approved model hashes, and frozen source identities.

- **Runtime:** the authorized same-target full resume exited 0; C01–C13 are PASS; disposition `COLD_RUNTIME_QUALIFIED`; scratch removed. Final fingerprint `e9af7eb5ff63563e7351167cfc90f89fab45948b67abe95fe8c6fb8e5f35745d` was independently recomputed with P1's exact fingerprint algorithm and matches C11/C12/C13. P1 entry `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` remains detached and clean. CPython binary SHA-256 `2034450fda38b371e5ee0633eb3721ccb7991be2d6c4ffc19c7e19ab29dceb24`; scientific venv `pip check` passes.
- **Digest reconciliation:** the pre-test executable-subject TSV is 53 rows / 15,630 bytes, SHA-256 `5cc84e807ddf2576cf3730b49fd9866c0637d036bef1b5f39d3b12b512e79b8d`. The distinct scientific-venv `pip freeze --all` output is 123 packages, SHA-256 `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`. These identify different objects; there is no digest conflict. Post-run comparison matched all 53 subject rows to worktree bytes, Git-index mode/blob and `git hash-object` (53/53 unchanged). The qualified scientific venv remains Paho-free; no package was installed or copied into it.
- **Regression evidence:**

  | Suite | Result | JUnit SHA-256 |
  |---|---:|---|
  | P6 `tests/parallel/p6_camera_inference` | 539 passed, 1 in-policy skip (540 total) | `76ed5737c2b82e34c31924c8afa98909e1793c2d6f59dfef4e189c2676462e47` |
  | Five accepted F01 suites | 601 passed | `2392745cefcbd6df8a69b9380fe02ba693dba6c1c53adb52cebaf20e090bbebe` |
  | F04 camera node, accepted standalone rerun | 10 passed | `0da6ceb2de6748d06c6fc8f62040c9c5eebebb557d15385e4cbea6501d7c89c3` |
  | Immutable P1 approved real-model suite | 18 passed | `d5aa33835a2624704d4426fedb94b202ce16fbbb23aff4d9b5a9344c68f0f6d2` |
  | Cucumber + tomato approved-model lifecycle observer | 2 passed | `d07559358504e6f215d4e0dc4dfd7ac93d7209cf23fd3c4472593d6e66d38e3d` |
  | Separate incompatible-CPU policy negative control | 1 passed, 0 skipped; no model execution | `755280e92d9be460f22d9ed2ad6c89c5bbe941d0a89702bbd711e6b7ee67a542` |

- **Aggregate-runner reconciliation:** CP05/25 remains unchanged and records overall exit 1 because its first F04 invocation had a setup error. The CP05/26 retry resolved the OpenSSL configuration but then exposed the expected isolation boundary (Paho absent from the scientific venv). The accepted CP05/27 standalone F04 rerun used existing locked P1 C10 client-venv Paho 2.1.0 with a test-process-only `sys.path` addition and `OPENSSL_CONF=/etc/ssl/openssl.cnf`; it passed 10/10. CP05/28 documents the ancillary display-only path/freeze logging error. CP05/30 independently validates the complete suite matrix. **The original executor's exit 1 is historical; the suites pass by reconciled separate evidence, and no single all-green executor exit 0 is claimed.**
- **Manifest and publication:** the refreshed Git-index-derived handoff manifest covers 2,212/2,212 indexed paths across the P6 publication namespaces; verification reports zero missing, unexpected, forbidden, or mismatched paths. It was generated with `p6_manifest_tool.py --ref INDEX`; the manifest is intentionally not self-hashed. The initial closeout commit `c87d0c5358d8cdb1c94c84fba9889ccfeb1ccfc3` (tree `22b76e8831ad94203ce7fb3492e3f7b6d8587ad8`) was non-force pushed and read back; CP05/31 records exact remote hashes and a 2,211/2,211 verification of that initial packet. The follow-up containing CP05/31 refreshed the manifest to 2,212 entries; final ref readback is checked after that publication.
- **Model/lifecycle boundary:** all three approved model artifacts match their locked hashes in both active P6 and immutable P1 trees. The observed cucumber fixture predicted `Gummy_Stem_Blight` (0.3979); the tomato fixture predicted `Tomato___Late_blight` (0.415376). Both terminal results were persisted and digest-verified. These are generated deterministic test fixtures, not physical crop photos and not accuracy evidence. Cucumber remains `development_only_external_validation_pending`; tomato remains `validation_blocked_development_only`.
- **Historical and remaining boundaries:** the original D06-R2 C05 `RUNNING`/zero-command receipt and quarantine remain preserved and uncertified; no historical receipt was rewritten. This closeout does not claim integrated G03 acceptance, production readiness, field accuracy, physical capture, notification/event delivery, retention deletion, GPIO/LED actuation or hardware execution. Existing ownership/interface gaps and proposal-only/dry-run boundaries remain open.
