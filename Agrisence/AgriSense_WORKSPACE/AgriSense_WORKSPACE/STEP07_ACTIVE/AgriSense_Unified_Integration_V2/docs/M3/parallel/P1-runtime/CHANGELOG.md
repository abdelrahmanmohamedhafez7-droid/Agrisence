# Changes

## 2026-12-14 — P1-05-CP09 Final Runbook Errata (Directive 34)

- Verified Directive 34 entry identity (`2432a36da9eeb875887c56a33bc900929a5dcbdd`, tree `c8b8cfad320d197a4bd57f5766ab147aecd2ec51`, `parallel/p1-runtime-recovery` untouched at `2df3a056fa09b2c91a0ad437ab1b492c401cecc9`) and recorded `evidence/CP09-ERRATA/PROTECTED_REFS_BEFORE.json`.
- Corrected bounded operational runbook errata in `DEPLOYMENT_PREPARATION.md` and companion docs:
  1. Replaced `bash scripts/parallel/p1-runtime/transport_controls.sh "$Q"` with the two-argument invocation `bash scripts/parallel/p1-runtime/transport_controls.sh "$R" "$Q"` (`R` private runtime prefix, `Q` private broker prefix).
  2. Updated `B.4` staged recovery commands for `set -euo pipefail` with `run_expect` handling `exit 10` (`--stop-after C03|C07|C08|C10`), `exit 0` (`--stop-after C13` and full `resume`), and fail-closed abort on unexpected exit codes.
  3. Updated `G.2` `model_smoke.py` 1..10 loop with explicit `errexit` handling (`|| rc=$?`), nonzero failure exit propagation, and diagnostic scratch preservation on first failure.
  4. Removed the redundant direct-shell `a3_launch.py` launcher snippet (`kill -0` + scratch deletion) and standardized `startup_probe.py` (`observe_owned.py` process-group identity, `/proc` listener/FD checks, `a3-server-db-attestation-v1`, diagnostic capture prior to teardown) as the sole supported operational guarded-startup verification path.
- Preserved `evidence/CP08/*`, `evidence/CP09/*`, `evidence/R7-CAMPAIGN/**`, `scripts/parallel/p1-runtime/**`, backend source, and input locks byte-identical; regenerated `HANDOFF_MANIFEST.json`; validated in `evidence/CP09-ERRATA/P1_05_CP09_ERRATA_VALIDATION.json` (`P1_FINAL_CANDIDATE_READY_FOR_INDEPENDENT_ACCEPTANCE`).

## 2026-12-14 — P1-05-CP09 Bounded Final Documentation Correction and Closure

- Verified Directive 33 Entry Gate on `arena/f4ef7b58-agrisence` (`ce4864d0b7b10a98d0245ec24b17d6194c6a4716`, tree `304a19609c40ece682cc4e0165ec153c6a73e7a2`, parent `2df3a056fa09b2c91a0ad437ab1b492c401cecc9` matching `parallel/p1-runtime-recovery`) and `4,156`-entry manifest (`fa21bb9897638f98d48b7558b3d06d6fed59c93f300292bac266982ae591e1e4`), recording `evidence/CP09/PROTECTED_REFS_BEFORE.json`.
- Applied Corrections A–F in `DEPLOYMENT_PREPARATION.md` and companion handoff/status records:
  - **Correction A:** Added complete copy-ready Linux checkout/ancestry/detached-subject sequence for `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` and explicit 4-commit distinction (qualified executable vs. accepted P1-04 evidence vs. P1-05 documentation vs. future Central candidate).
  - **Correction B:** Documented `startup_probe.py`, a complete bounded loopback `a3_launch.py --mode server` operational sequence with all required private dirs, env vars, DB assignment bindings, `a3-server-db-attestation-v1` check, `SIGTERM`/`SIGKILL` cleanup, and `C12` `model_smoke.py` 1..10 sequence & prerequisites.
  - **Correction C:** Added 7-tier versioned release layout separating source, `$R`, `$Q`, `$E`, secrets, authoritative persistent SQLite WAL DB, and disposable A3 verification DBs, explicitly labeling unimplemented service-manager packaging.
  - **Correction D:** Standardized source-verified `AGRISENCE_WEATHER_PROVIDER` (and `AGRISENCE_WEATHER_*`, `AGRISENCE_FARM_LOCATIONS`, `AGRISENCE_TRUSTED_ADAPTER_TOKEN`) vs. `AGRISENSE_DB_PATH` (and forbidden `AGRISENCE_DB_PATH`).
  - **Correction E:** Distinguished minimum TLS 1.2 policy (`iot/f04_tls.py`), actual `C11` `TLSv1.3` + `MQTT 5` mTLS/ACL qualification (`R7-E/stages/C11.json`), and future deployment PKI configuration.
  - **Correction F:** Added 11-row individual requirement acceptance checklist (`P1-05-REQ-01`..`P1-05-REQ-11`) mapped in `evidence/CP09/P1_05_REQUIREMENTS_MATRIX.json`.
- Generated `evidence/CP09/P1_05_VALIDATION.json` (`bash -n`, JSON parse, CLI parser, env-spelling, secret scan, scope/preservation, manifest validation) and regenerated `HANDOFF_MANIFEST.json`, keeping `evidence/CP08/*`, `evidence/R7-CAMPAIGN/**`, `scripts/parallel/p1-runtime/**`, backend code, and input locks byte-identical (`P1_FINAL_CANDIDATE_READY_FOR_INDEPENDENT_ACCEPTANCE`).

## 2026-12-14 — P1-05-CP08 Deployment Preparation and Final Handoff Candidate

- Verified Directive 32 Entry Gate on `arena/f4ef7b58-agrisence` matching `parallel/p1-runtime-recovery` at `2df3a056fa09b2c91a0ad437ab1b492c401cecc9` (`tree bd05202e525c580214cfe69fa6e879ed2ae876c5`), descending from qualified `r7-20261214T044845Z` execution subject `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` (`tree 00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7`), and recorded `evidence/CP08/PROTECTED_REFS_BEFORE.json`.
- Incorporated `P1_REFERENCE_ADJUDICATION_01` (`REFERENCE_ADJUDICATION=ACCEPTED`, `P1_04_FINAL_DISPOSITION=ACCEPTED`, prospective current-state approval only; historical promotion actor/authorization/owner approval `UNESTABLISHED`, `HISTORICAL_AUTHORIZATION_RETROACTIVELY_ASSERTED=false`).
- Authored `DEPLOYMENT_PREPARATION.md` (Sections A–I grounded in committed source, with positional `prefix` guardrail, placeholder-only env template, SQLite/WAL boundaries, provisional `G01`/`G02`/`F04`/`F05`/`A6` labeling, and rollback procedures), `P1_FINAL_HANDOFF.md`, and `CENTRAL_REVIEW_PACKET.md`.
- Updated `STATUS.md`, `STATUS.json`, `CHANGELOG.md`, `RECOVERY.md`, `RUNTIME_RECOVERY_AND_QUALIFICATION.md`, `RUNTIME_TRANSFER_CONTRACT.md`, `CANONICAL_IDENTITY.json`, `VERIFIED_INPUTS.json`; generated `evidence/CP08/{P1_04_ACCEPTANCE_RECORD.json,P1_05_REQUIREMENTS_MATRIX.json,P1_05_VALIDATION.json}`; and regenerated `HANDOFF_MANIFEST.json`.
- Preserved `scripts/parallel/p1-runtime/**`, backend code, `RECOVERY_INPUT_LOCK.json`, `RECOVERY_WHEELS.requirements.txt`, `evidence/R7-CAMPAIGN/**`, and `evidence/CP01..CP07/**` byte-identical. Static validation only (`P1_05_COMPLETE_PENDING_INDEPENDENT_FINAL_ACCEPTANCE`); no live deployment, repeat cold recovery, or actuation occurred.

## 2026-12-14 — Actual R7 Batch R7-F (PASS)

- `RUN_ID=r7-20261214T044845Z`, pinned subject `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` (`tree 00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7`).
- Controller exit `0`, disposition `COLD_RUNTIME_QUALIFIED`, elapsed `156.14s`.
- Exporter status `EXPORTED`, export disposition `FULL_COLD_RUNTIME_QUALIFIED`, evidence under `evidence/R7-CAMPAIGN/r7-20261214T044845Z/R7-F/`.
- Post-batch free disk `9086533632` B (`8.462 GiB`), available RAM `3641600` KiB.

## 2026-12-14 — Actual R7 Batch R7-E (PASS)

- `RUN_ID=r7-20261214T044845Z`, pinned subject `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` (`tree 00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7`).
- Controller exit `0`, disposition `COLD_RUNTIME_QUALIFIED`, elapsed `324.915s`.
- Exporter status `EXPORTED`, export disposition `FULL_COLD_RUNTIME_QUALIFIED`, evidence under `evidence/R7-CAMPAIGN/r7-20261214T044845Z/R7-E/`.
- Post-batch free disk `9097793536` B (`8.473 GiB`), available RAM `3649252` KiB.

## 2026-12-14 — Actual R7 Batch R7-D (PASS)

- `RUN_ID=r7-20261214T044845Z`, pinned subject `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` (`tree 00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7`).
- Controller exit `10`, disposition `PARTIAL_STOPPED_AFTER_C10`, elapsed `78.011s`.
- Exporter status `EXPORTED`, export disposition `PARTIAL_CHECKPOINT`, evidence under `evidence/R7-CAMPAIGN/r7-20261214T044845Z/R7-D/`.
- Post-batch free disk `9108533248` B (`8.483 GiB`), available RAM `3645368` KiB.

## 2026-12-14 — Actual R7 Batch R7-C (PASS)

- `RUN_ID=r7-20261214T044845Z`, pinned subject `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` (`tree 00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7`).
- Controller exit `10`, disposition `PARTIAL_STOPPED_AFTER_C08`, elapsed `327.78s`.
- Exporter status `EXPORTED`, export disposition `PARTIAL_CHECKPOINT`, evidence under `evidence/R7-CAMPAIGN/r7-20261214T044845Z/R7-C/`.
- Post-batch free disk `9154269184` B (`8.526 GiB`), available RAM `3650616` KiB.

## 2026-12-14 — Actual R7 Batch R7-B (PASS)

- `RUN_ID=r7-20261214T044845Z`, pinned subject `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` (`tree 00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7`).
- Controller exit `10`, disposition `PARTIAL_STOPPED_AFTER_C07`, elapsed `363.369s`.
- Exporter status `EXPORTED`, export disposition `PARTIAL_CHECKPOINT`, evidence under `evidence/R7-CAMPAIGN/r7-20261214T044845Z/R7-B/`.
- Post-batch free disk `17755832320` B (`16.536 GiB`), available RAM `3641968` KiB.

## 2026-12-14 — Actual R7 Batch R7-A (PASS)

- `RUN_ID=r7-20261214T044845Z`, pinned subject `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` (`tree 00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7`).
- Controller exit `10`, disposition `PARTIAL_STOPPED_AFTER_C03`, elapsed `109.446s`.
- Exporter status `EXPORTED`, export disposition `PARTIAL_CHECKPOINT`, evidence under `evidence/R7-CAMPAIGN/r7-20261214T044845Z/R7-A/`.
- Post-batch free disk `18851131392` B (`17.556 GiB`), available RAM `3673036` KiB.

## 2026-12-14 — Actual R7 Batch R7-A (BLOCKED)

- `RUN_ID=r7-20261214T044845Z`, pinned subject `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` (`tree 00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7`).
- Controller exit `2`, disposition `None`, elapsed `0.043s`.
- Exporter status `BLOCKED`, export disposition `None`, evidence under `evidence/R7-CAMPAIGN/r7-20261214T044845Z/R7-A/`.
- Post-batch free disk `19350749184` B (`18.022 GiB`), available RAM `3680632` KiB.

## 2026-12-14 — CP06-R7.3-CLOSURE bounded exporter & execution-subject closure

- Entry verified on `arena/f4ef7b58-agrisence` at `ed9b80dd94066646b336b89f673a3c353ff6c119` (tree `d47058adb2372c35961aee1bd1c0dd44bc7446ae`, parent `d9396e75f42a890641e8f74d7393b5de193647ed`); 318 owned files and 316 `HANDOFF_MANIFEST.json` entries validated; local `C01` shallow boundary (`0f04da11...`) present.
- Closed the exporter revalidation and execution-attribution blocker in `scripts/parallel/p1-runtime/export_cold_evidence.py`:
  - Supports legitimate subsequent `FAIL` and `RUNNING` revalidation attempts alongside historical `PASS` stage receipts by validating prior `PASS` provenance in `history/` without counting historical `PASS` as current revalidation or full qualification.
  - Added fail-closed `UNVALIDATED_FAILURE_DIAGNOSTIC` packet export (`--diagnostic-dest`) preserving only safety-screened files and rejection reasons without bypassing symlink/escape/binary/secret checks.
  - Enforced explicit `--entry` and `--exec-repo` binding for actual exports, recording `immutable_execution_commit`/`immutable_execution_tree` separately from advancing `publication_repo_head`/`publication_repo_tree`, and validating retained C09/C11/C12/C13 qualification artifacts.
- Extended `scripts/parallel/p1-runtime/export_evidence_controls.py` with 7 new causal closure controls (**24/24 PASS**, 0 failed) preserved under `docs/M3/parallel/P1-runtime/evidence/CP06-R7.3-CLOSURE/`.

## 2026-12-14 — CP06-R7.3 durable evidence export and final execution readiness

- Entry verified on `arena/f4ef7b58-agrisence` and `parallel/p1-runtime-recovery` at `d9396e75f42a890641e8f74d7393b5de193647ed` (tree `e252346334c7deb1e5518d9b56dd8b597dc44b17`, parent `41ecfb2507c0bdf71d76b01634b39b5f017ee697`); all 300 owned P1 files and 298 `HANDOFF_MANIFEST.json` entries validated.
- Resolved the local `C01` ancestry blocker via read-only `git fetch --deepen=7 origin refs/heads/arena/f4ef7b58-agrisence` (`exit 0`), verifying `0f04da11ac2de0dd74ea87dc9fcfd8ea07b7361f` locally (`git cat-file -t`, `git merge-base --is-ancestor`, and protected-source `git diff --exit-code` all `exit 0`); measured fresh host/CPU/RAM/cgroup/disk/inode preflight.
- Added `scripts/parallel/p1-runtime/export_cold_evidence.py` implementing fail-closed safe byte-exact evidence export, target/contract binding, history/progress/output-classification validation, secret/binary/symlink screening, exclusive destination creation, `fsync` + independent readback (`export-manifest.json` & `export-verification.json`), and strict partial/failed/synthetic/full-qualified disposition tagging.
- Added `scripts/parallel/p1-runtime/export_evidence_controls.py` (**17/17 PASS**) and ran affected regression suites (`stage_boundary_controls.py` 10/10, `receipt_history_controls.py` 8/8, `cold_controls.py` 22/22, `recovery_controls.py` 10/10 — **67 passed, 0 failed**).
- Prepared immutable execution-pinning workflow (`immutable-execution-pin.json`) and finite `R7-A`..`R7-F` execution packet (`R7-EXECUTION-PACKET.md`, `R7-EXECUTION-PACKET.json`) under `docs/M3/parallel/P1-runtime/evidence/CP06-R7.3/`, preserving all prior evidence directories untouched.
- Synthetic controls only; no actual cold recovery/resume, native build, package install, broker build/start, or model inference ran.

## 2026-12-14 — CP06-R7.2C C08/C10 identity, size & command output closure

- Post-idle entry verified on `arena/f4ef7b58-agrisence` at `41ecfb2507c0bdf71d76b01634b39b5f017ee697` (tree `89aaffd909eafb79b380bf42026539d32e1fc59a`, parent `be7aa48d9480891b1a51bfe4093eb2467d2b2832`) after sandbox recreation (`previous_workspace_survived=false`, `checkout_restoration_required=true`) and clean same-branch restoration + 284-file / 282-entry manifest revalidation; resource preflight captured in `evidence/CP06-R7.2C/resource-preflight.json`.
- Updated `cold_recovery.py` and `verified_wheels.py`:
  - Added `measure_env_content_identity()` and strengthened `packages_live()` / `validate_c08_install_evidence()` / `Cold.execute('C08', ...)` to bind interpreter and full `venv` file/symlink contents (`exclusions=[]`), validate before initial `INSTALL` return, and remeasure on `REUSE`.
  - Added `c10_live_identity()` and strengthened `build_broker()` / `validate_c10_build_evidence()` / `Cold.execute('C10', ...)` to bind exact measured archive/binary/plugin-source bytes & SHA-256s, `locked_paho_candidate()` provenance/expected bytes, and isolated `client` venv content identity before initial `BUILD` return and on `REUSE`.
  - Updated `Cold._exec_subprocess()` / `Cold.call()` / `Cold.pip()` / `install_named_wheels()` to measure `raw_output_bytes` and `raw_output_sha256` from complete original bytes and explicitly classify truncation, non-UTF-8 replacement decoding, and secret redaction across `argv`/`tail` without persisting secrets.
- Extended `progress_c08_controls.py` (**18/18 PASS**) and `progress_c10_controls.py` (**14/14 PASS**), added `command_output_controls.py` (**4/4 PASS**), and ran all regressions (`cold_wheel_path_controls.py` 4/4, `wheel_controls.py` 35/35, `receipt_history_controls.py` 8/8, `stage_boundary_controls.py` 10/10, `cold_controls.py` 22/22, `recovery_controls.py` 10/10 — **125 passed, 0 failed**). Evidence preserved under `docs/M3/parallel/P1-runtime/evidence/CP06-R7.2C/` with `CP06-R7.2A/` and `CP06-R7.2B/` unchanged.
- Synthetic controls only; no actual cold recovery/resume, native build, package install, broker build/start, or model inference ran; R7.3 remains unimplemented.

## 2026-12-13 — CP06-R7.2B progressive C10 Mosquitto, plugin & Paho evidence

- Entry verified on `arena/f4ef7b58-agrisence` at `be7aa48d9480891b1a51bfe4093eb2467d2b2832` (tree `23f3f67b4cd9e891c5b4e5c7691d45e40e770a1c`, parent `012200a6c0bb417ddbb81e794d4ed50f5dd589dc`).
- Updated `cold_recovery.py` (`build_broker`, `Cold.execute('C10', ...)`, `validate_c10_build_evidence`) to reuse `progress_records.py` across all 10 C10 milestones (Mosquitto tag/commit/archive, extraction, `libmosquitto.so.1`, `mosquitto`, immutable plugin blob, `f04_identity_forward.so`, separate `client` venv, Paho 2.1.0 archive/install, final `broker_live()` validation) and enforce single-attempt build evidence on C10 `REUSE`.
- Added `scripts/parallel/p1-runtime/progress_c10_controls.py` (**10/10 PASS**) and ran affected regressions (`progress_c08_controls.py` 15/15, `cold_wheel_path_controls.py` 4/4, `receipt_history_controls.py` 8/8, `stage_boundary_controls.py` 10/10, `cold_controls.py` 22/22, `recovery_controls.py` 10/10 — **79 passed, 0 failed**). Evidence preserved under `docs/M3/parallel/P1-runtime/evidence/CP06-R7.2B/` with `evidence/CP06-R7.2A/` unchanged.
- Synthetic controls only; no actual cold recovery/resume, native build, package install, broker build/start, or model inference ran; R7.3 remains unimplemented.

## 2026-12-13 — CP06-R7.2A private progressive evidence & C08 wheel persistence

- Entry verified on `arena/f4ef7b58-agrisence` at `012200a6c0bb417ddbb81e794d4ed50f5dd589dc` (tree `42e82f98d1fb358597ff17c18fe1a538fa442d41`, parent `c61b481dfd6c38845c5317644c9b7785c7fda80d`).
- Added `scripts/parallel/p1-runtime/progress_records.py` (`ProgressWriter`, `validate_progress_store`, `validate_attempt_dir`, `new_attempt_id`) with exclusive `O_CREAT|O_EXCL|O_NOFOLLOW` `0o600`/`0o700` file/dir creation, `fsync`, and fail-closed target/contract/entry/digest checks.
- Integrated optional `observer` into `verified_wheels.install_named_wheels()` and progressive 122-wheel archive/install persistence, `validate_c08_install_evidence()`, and conservative `REUSE` gating into `cold_recovery.py`.
- Added `scripts/parallel/p1-runtime/progress_c08_controls.py` (**15/15 PASS**) and ran affected regressions (`wheel_controls.py` 35/35, `cold_wheel_path_controls.py` 4/4, `receipt_history_controls.py` 8/8, `stage_boundary_controls.py` 10/10, `cold_controls.py` 22/22, `recovery_controls.py` 10/10 — **104 passed, 0 failed**). Evidence preserved under `docs/M3/parallel/P1-runtime/evidence/CP06-R7.2A/`.
- Synthetic controls only; no actual cold recovery/resume, native build, package install, broker build/start, or model inference ran; R7.2B and R7.3 remain unimplemented.

## 2026-12-13 — CP06-R7.1 cold stage-boundary implementation (`--stop-after`)

- Entry verified on replacement branch `arena/f4ef7b58-agrisence` at `c61b481dfd6c38845c5317644c9b7785c7fda80d` (tree `511e900bf78f6fd0edb85c7dc3ebba526e2557cb`, parent `249cd4a698a706a62ee83fa8f823cf4054ac2a93` via authenticated GitHub API).
- Added `--stop-after C01..C13` to `recover_runtime.py` and `cold_recovery.py` for `--cold` `recover`/`resume`, with directory fsync durability in `atomic()`, explicit `PARTIAL_STOPPED_AFTER_Cxx` disposition and exit `10` for `C01`–`C12`, preserved default full-run and `C13` exit-`0` `COLD_RUNTIME_QUALIFIED` requirements, and `BLOCKED` exit-`20` propagation on invalid options, binding mismatches, or stage failures.
- Added `scripts/parallel/p1-runtime/stage_boundary_controls.py` and ran all three synthetic suites (`python3 -B`): `stage_boundary_controls.py` 10/10, `receipt_history_controls.py` 8/8, `cold_controls.py` 22/22 (**40 passed, 0 failed**). Evidence preserved under `docs/M3/parallel/P1-runtime/evidence/CP06-R7.1/`.
- No actual cold recovery/resume, native build, package install, broker start, or model inference ran; R7.2 progressive receipts/exporter remain unimplemented; historical D22 results are not reused and R6 raw receipts remain absent.

## 2026-12-12 — CP06-R6 finalization and future receipt retention

- Fetched and verified source-preservation head `249cd4a698a706a62ee83fa8f823cf4054ac2a93` (tree `664edad2cd35e9156dcdb6cf864114bb3438e4d6`, parent/execution subject `bf8be024da552d4455674273b5379ebc194d198a`).
- The reported `/tmp/p1-cp06-r6-evidence`, named stage receipts, required summary reports, and process logs were absent at finalization. No surviving R6 `target.json` identified target-bound runtime/broker paths; previously noted CP06-R4 paths were checked absent and not rebound to R6. Prior successful run output remains narrative-only; no missing R6 receipt or digest was reconstructed. P1-04 acceptance is not claimed.
- Added exact-byte, versioned, target-bound stage/attempt receipt history to the cold driver. Incomplete archives, changed target mappings, ownership/mode violations and collisions fail closed before the current receipt is replaced.
- Eight focused synthetic retention controls passed (0 failed), including version-collision protection. They do not qualify the new source against a runtime; no recovery, resume, rebuild, package installation, broker build or inference was performed.
- Detailed original C08/C10 installation receipts were not recovered. Input-lock pins remain expected identities, not proof of R6 acquisition or installation.
- General Central residuals remain A6, RT02, final integration and consuming-allocation qualification. P1-05 is not started.

- P1-03-CP05: accepted CP04 identity, canonical pytest disposition, isolated broker/client/plugin, five focused controls and guarded A3 startup.

- P1-02-CP04: package stage exits `{'e1': 0, 'e2': 0, 'e3': 0}`; same-runtime qualification `True`.
- P1-02-CP03: CP03-B native foundation and functional libffi passed; CP03-C canonical CPython 3.12.12 native identities, ctypes and critical linkage passed; CP03-D GLVND 1.6.0 build, real X11 linkage and headless GLX symbol probe passed.
- P1-02-CP02: authenticated published CP01; verified and cached all 11 source archives; added private intake orchestration. Exact build-tools freeze verified.
- P1-01-CP01: authenticated entry, pinned source ledger, allocation probes, discrepancy analysis and bounded recovery plan. Arena publication was not attempted; Central published the exact tree independently.

## CP05-R1

Added focused live ownership, five-second delivery, guarded startup and controlled failure evidence without rebuilding or installing.

Published CP05 entry: `97fb1fc032cedd9f61a6fdaa930bf86de45d74a7`.

## CP06

CP06 adds the recovery input lock, bounded recovery CLI, actual warm and alternate-root archive/zlib tests, and four real model smoke results.

Published CP05-R1: `2af1351f6b2c531c3d72e5ab03acec81e13722e6`.

## CP06-R1

CP06-R1 adds complete cold orchestration, an independent new-runtime qualification mode, bounded provenance checks and a fresh-allocation execution packet.

Published CP06 entry: `0f04da11ac2de0dd74ea87dc9fcfd8ea07b7361f`.


## CP06-R2 — independent cold execution (bounded blocker)

Authenticated the CP06-R1 entry and actual Arena branch; established fresh private roots; passed C01-C03; verified all 11 native source archives including the exact SQLite branch-response digest. C04 installed six hash-verified build-tool candidate wheels but failed because pip's direct-URL freeze representation does not match the accepted pinned freeze. Preserved failure and partial outputs; C05-C13 not reached. No new runtime qualification, P1-04 acceptance, remote write, or P1-05. See `evidence/CP06-R2/`.

## CP06-R5 — exact LightGBM tag-mismatch correction (local, focused only)

Based on published CP06-R4 `3ce20934f233f597e012716e7cbadc412b8ae3c3`. The shared wheel verifier now admits only the exact locked LightGBM 4.6.0 archive with the recorded filename/WHEEL metadata mismatch; both tag sets must still be independently supported by the target. All other candidates retain strict behavior. Exact-artifact read-only controls passed 10/10; wheel-helper controls passed 35/35; preserved cold protocol, recovery and mocked cold-wheel-path controls passed 22/22, 10/10 and 4/4.

A focused disposable CPython 3.12.12 venv installed locked NumPy, SciPy and LightGBM through the real named-wheel path; pip check and imports/model loads for both cucumber LightGBM artifacts passed. The existing cucumber pipeline regression passed 5/5 using a 12-pin focused inventory. This is not full C08 or cold-recovery qualification: C01–C13, all 123 locked distributions, the full canonical freeze, broker/Paho, clean-host transfer and final qualification remain untested. P1-04 remains not candidate-ready or accepted; no remote write or P1-05 work occurred. Evidence: `evidence/CP06-R5/`.

## CP06-R3 — reconstructed verified-wheel correction (local only)

Reconstructed from published CP06-R2 entry `e3ddb2309ec0b800d4b8e178d147ffa59cdaf11d`; missing earlier R3 worktree/report/proof artifacts were not recovered. Implementation checkpoint `fa7771fef658d560808b52c7a8e9b2bfcfe18571` adds shared verified-wheel acquisition and named-pin installation for C04, sequential C08, and a separate C10 Paho client environment.

The bounded actual six-wheel C04-focused proof passed: locked candidate origins, redirects, filenames, metadata versions, compatible target tags, exact byte sizes and SHA-256 values; private wheelhouse; exact hash-enforced named pins; raw freeze byte equality (96 bytes, six lines, SHA-256 `60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2`); and `pip check`. A separate disposable one-wheel PEP 610 direct-URL negative control reproduced the URL-form freeze; it is distinct from the six-wheel positive proof and from the earlier historical one-wheel report. Controls: 34/34 synthetic wheel-helper, 22/22 cold protocol, and 4/4 mocked C08/C10 path checks.

This was not a full cold-driver C04 pass. C01 and C05-C13 were not executed; C08 scientific wheels were not downloaded, C10 broker/Paho were not executed, and the new runtime is not qualified. Full cold recovery, P1-04 acceptance and P1-05 remain outstanding. No remote write, merge, deployment or physical actuation occurred. See `evidence/CP06-R3/`.
