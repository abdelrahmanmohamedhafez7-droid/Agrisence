# P1-05-CP09 final runbook errata — status & guidance

Directive 34 errata applied on `arena/f4ef7b58-agrisence` from `2432a36da9eeb875887c56a33bc900929a5dcbdd`: `transport_controls.sh "$R" "$Q"` two-argument invocation, `set -euo pipefail` staged recovery exit-`10`/`0` checks (`run_expect`), `model_smoke.py` nonzero exit propagation with diagnostic preservation, and `startup_probe.py` (`observe_owned.py`) as the sole supported guarded-startup path (`evidence/CP09-ERRATA/P1_05_CP09_ERRATA_VALIDATION.json`).

# P1-05-CP09 final documentation closure — status & guidance

On `arena/f4ef7b58-agrisence` (entry `ce4864d0b7b10a98d0245ec24b17d6194c6a4716`, parent `2df3a056fa09b2c91a0ad437ab1b492c401cecc9` matching `parallel/p1-runtime-recovery`), [`DEPLOYMENT_PREPARATION.md`](DEPLOYMENT_PREPARATION.md) incorporates bounded Corrections A–F (`P1_FINAL_CANDIDATE_READY_FOR_INDEPENDENT_ACCEPTANCE`):
- Copy-ready detached execution checkout & `C01` ancestry sequence pinned to `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` (never `--prefix` and never passing a doc-only commit as `--entry`).
- Complete bounded loopback `startup_probe.py` / `a3_launch.py --mode server` procedure, `C12` `model_smoke.py` orchestration, 7-tier versioned release layout, `AGRISENCE_WEATHER_PROVIDER` / `AGRISENCE_TRUSTED_ADAPTER_TOKEN` / `AGRISENSE_DB_PATH` source-exact env spellings, TLS 1.2 min vs. `C11` `TLSv1.3` + `MQTT 5` mTLS precision, and 11-item individual requirement checklist (`evidence/CP09/P1_05_REQUIREMENTS_MATRIX.json`).
- `P1_REFERENCE_ADJUDICATION_01` (`ACCEPTED` prospectively; historical promotion provenance `UNESTABLISHED`), sandbox rehydration limitations, and General Central residuals (`RT02`, `A6_INT_01`, `F04`/`F05`, final integrated regression, `G01`/`G02`, production deployment authorization, agronomic verification, hardware commissioning) remain explicitly preserved.

# P1-05-CP08 deployment preparation & final handoff — status & guidance

On `arena/f4ef7b58-agrisence` (verified entry `2df3a056fa09b2c91a0ad437ab1b492c401cecc9`, tree `bd05202e525c580214cfe69fa6e879ed2ae876c5`, matching `parallel/p1-runtime-recovery` at entry), `P1_REFERENCE_ADJUDICATION_01` is incorporated (`REFERENCE_ADJUDICATION=ACCEPTED`, `P1_04_FINAL_DISPOSITION=ACCEPTED`, prospective current-state approval only; historical promotion actor/authorization/owner approval `UNESTABLISHED`, `HISTORICAL_AUTHORIZATION_RETROACTIVELY_ASSERTED=false`).

- **Authoritative Operational Guide:** Use [`DEPLOYMENT_PREPARATION.md`](DEPLOYMENT_PREPARATION.md) (Sections A–I) for verified host/ABI/resource floors, exact positional `recover_runtime.py recover|resume <prefix> --cold ...` syntax (never `--prefix`), pinned identities, placeholder-only configuration/secrets rules, SQLite WAL backup/migration boundaries, guarded `a3_launch.py --mode server` loopback supervision, bounded smoke checks, transfer rules, and rollback checklist.
- **Handoff & Central Review:** See [`P1_FINAL_HANDOFF.md`](P1_FINAL_HANDOFF.md), [`CENTRAL_REVIEW_PACKET.md`](CENTRAL_REVIEW_PACKET.md), and `evidence/CP08/`.
- **Sandbox & Authorization Boundaries:** External `/home/user/p1-r7-*` directories from `r7-20261214T044845Z` did not survive sandbox rehydration. `REPEAT_COLD_RECOVERY_AUTHORIZED=FALSE`, `PRODUCTION_DEPLOYMENT_AUTHORIZED=FALSE`; `RT02`, `A6_INT_01`, `G01`/`G02`, `F04`/`F05`, consuming-allocation qualification, and independent P1-05 acceptance (`P1_05_COMPLETE_PENDING_INDEPENDENT_FINAL_ACCEPTANCE`) remain open.

# CP06-R7.3-CLOSURE bounded exporter closure — status & guidance

On `arena/f4ef7b58-agrisence` (verified entry `ed9b80dd94066646b336b89f673a3c353ff6c119`, tree `d47058adb2372c35961aee1bd1c0dd44bc7446ae`), `export_cold_evidence.py` now handles prior `PASS` + subsequent `FAIL`/`RUNNING` revalidation attempts via immutable `history/` provenance verification, supports safety-screened `UNVALIDATED_FAILURE_DIAGNOSTIC` export (`--diagnostic-dest`), separates `--exec-repo` `immutable_execution_commit`/`immutable_execution_tree` from advancing publication HEAD/tree, and validates C09/C11/C12/C13 qualification artifacts (`export_evidence_controls.py` **24/24 PASS**). Proceed to fresh resource readiness checks and detached immutable execution pinning before starting `R7-A`..`R7-F`.

# CP06-R7.3 durable evidence export and execution readiness — status & guidance

On `arena/f4ef7b58-agrisence` (verified entry `d9396e75f42a890641e8f74d7393b5de193647ed`, tree `e252346334c7deb1e5518d9b56dd8b597dc44b17`, matching `parallel/p1-runtime-recovery`), local `C01` ancestry (`0f04da11ac2de0dd74ea87dc9fcfd8ea07b7361f`) is now locally present and verified via `git fetch --deepen=7`, fresh allocation preflight (`18.65 GiB` shared free disk, `3.72 GiB` cgroup `memory.max`, `2` CPU affinity slots, `5,688,799` free inodes) is recorded, `export_cold_evidence.py` provides fail-closed exact-byte evidence export with `17/17` export controls (`67/67` total R7.3 synthetic controls passing), and `evidence/CP06-R7.3/R7-EXECUTION-PACKET.md` defines the finite `R7-A`..`R7-F` campaign and detached immutable execution-pinning arrangement. **Actual cold recovery/resume, native build, package install, broker build/start, and model inference remain unauthorized and unexecuted.**

# CP06-R7.2C identity, size & command output closure — evidence and authorization status

On `arena/f4ef7b58-agrisence` (post-idle verified entry `41ecfb2507c0bdf71d76b01634b39b5f017ee697`, tree `89aaffd909eafb79b380bf42026539d32e1fc59a`), `cold_recovery.py` and `verified_wheels.py` now bind full `venv` and `client` content SHA-256s/sizes/symlink containment (`exclusions=[]`), exact C10 archive/binary/plugin/Paho sizes & provenance, initial `INSTALL`/`BUILD` semantic validation before return, strict `REUSE` remeasurement, and exact raw subprocess byte/SHA-256 measurement with truncation/decoding/redaction classification without persisting secrets.

125/125 focused synthetic controls passed (`progress_c08_controls.py` 18/18, `progress_c10_controls.py` 14/14, `command_output_controls.py` 4/4, `cold_wheel_path_controls.py` 4/4, `wheel_controls.py` 35/35, `receipt_history_controls.py` 8/8, `stage_boundary_controls.py` 10/10, `cold_controls.py` 22/22, `recovery_controls.py` 10/10); see `evidence/CP06-R7.2C/`. **Recovery, resume, rebuild, package install, broker build/start, and model inference remain unauthorized and unexecuted; R7.3 is not started.**

# CP06-R7.2B progressive C10 broker & Paho evidence — evidence and authorization status

On `arena/f4ef7b58-agrisence` (entry `be7aa48d9480891b1a51bfe4093eb2467d2b2832`, tree `23f3f67b4cd9e891c5b4e5c7691d45e40e770a1c`), `cold_recovery.py` now records progressive C10 evidence (`evidence/progress/C10/<attempt_id>/`) across Mosquitto tag/commit/archive, extraction, library/broker builds, immutable plugin check/build, separate `client` venv, Paho 2.1.0 archive/install, and final `broker_live()` verification, requiring complete single-attempt evidence plus live checks before granting `REUSE`.

79/79 focused synthetic controls passed (`progress_c10_controls.py` 10/10, `progress_c08_controls.py` 15/15, `cold_wheel_path_controls.py` 4/4, `receipt_history_controls.py` 8/8, `stage_boundary_controls.py` 10/10, `cold_controls.py` 22/22, `recovery_controls.py` 10/10); see `evidence/CP06-R7.2B/`. **Recovery, resume, rebuild, package install, broker build/start, and model inference remain unauthorized and unexecuted; R7.3 is not started.**

# CP06-R7.2A private progressive evidence & C08 candidate — evidence and authorization status

On `arena/f4ef7b58-agrisence` (entry `012200a6c0bb417ddbb81e794d4ed50f5dd589dc`, tree `42e82f98d1fb358597ff17c18fe1a538fa442d41`), `progress_records.py`, `verified_wheels.py`, and `cold_recovery.py` now provide fail-closed owner-private progressive evidence (`evidence/progress/<STAGE>/<attempt_id>/`) across all 122 C08 external wheels:
- Each wheel persists `c08_wheel_archive` before `pip install` and `c08_wheel_install` bound to that archive record before advancing to the next wheel; failures/interruptions preserve prior completed records without silent deletion.
- `C08` `REUSE` requires a prior `PASS` `C08.json`, complete unmixed single-attempt 122-wheel progressive records bound to the same `venv_identity`, and passing `packages_live()`; interrupted attempts quarantine and rebuild cleanly.

104/104 focused synthetic controls passed (`progress_c08_controls.py` 15/15, `wheel_controls.py` 35/35, `cold_wheel_path_controls.py` 4/4, `receipt_history_controls.py` 8/8, `stage_boundary_controls.py` 10/10, `cold_controls.py` 22/22, `recovery_controls.py` 10/10); see `evidence/CP06-R7.2A/`. **Recovery, resume, rebuild, package install, broker build, and model inference remain unauthorized and unexecuted.** Next: publish R7.2A, then implement R7.2B (C10 progressive evidence).

# CP06-R7.1 stage-boundary candidate — evidence and authorization status

On replacement branch `arena/f4ef7b58-agrisence` (entry `c61b481dfd6c38845c5317644c9b7785c7fda80d`, tree `511e900bf78f6fd0edb85c7dc3ebba526e2557cb`), `recover_runtime.py` and `cold_recovery.py` now support `--stop-after C01..C13` for `--cold` `recover`/`resume`:
- `C01`–`C12` stop after durably persisting/fsyncing `Cxx.json` and `Cxx.attempt.json`, release locks, remove scratch, and exit `10` with `PARTIAL_STOPPED_AFTER_Cxx` (never `COLD_RUNTIME_QUALIFIED`).
- Default full runs and `--stop-after C13` preserve all `C01`–`C13` checks and exit `0` only on full `COLD_RUNTIME_QUALIFIED`.
- Invalid stages/combinations, changed `target.json` bindings, skipped prerequisites, and stage failures exit `20` (`BLOCKED`).

40/40 focused synthetic controls passed (`stage_boundary_controls.py` 10/10, `receipt_history_controls.py` 8/8, `cold_controls.py` 22/22); see `evidence/CP06-R7.1/`. **Recovery, resume, rebuild, package install, broker build, and model inference remain unauthorized and unexecuted.** Next: Independent Central review and fast-forward promotion, then R7.2 progressive evidence.

# CP06-R6 finalization — evidence and authorization status

The current source-preservation publication is `249cd4a698a706a62ee83fa8f823cf4054ac2a93` (tree `664edad2cd35e9156dcdb6cf864114bb3438e4d6`, parent `bf8be024da552d4455674273b5379ebc194d198a`). Keep the reported R6 recovery execution subject bound to `bf8be024da552d4455674273b5379ebc194d198a`; do not rebind it to the newer publication.

The reported `/tmp/p1-cp06-r6-evidence`, R6 stage receipts, and controller logs were absent during finalization. No surviving R6 `target.json` identified target-bound runtime/broker paths; the previously noted CP06-R4 paths were absent and were not rebound to R6. Prior interactive output reported successful cold-resume and idempotence results, but the raw evidence is not available for verification or fingerprint recomputation. The original C11 failure's SHA-256 is not recalculable from this workspace. See `evidence/CP06-R6/evidence-survival-audit.md` and `evidence/CP06-R6/receipt-retention-reconciliation.json`. Do not recreate missing receipts or substitute CP06-R2/R4/R5 evidence.

The current source adds an exact-byte, target-bound, fail-closed stage receipt history. Eight synthetic retention controls passed; this change is future-only and is not qualified by the historical R5 runtime. **Recovery, resume, rebuild, package install, broker build, and model inference remain unauthorized in this checkpoint.** P1-04 acceptance is not claimed; do not start P1-05. A6, RT02, final integration, and consuming-allocation obligations remain with General Central.

# Historical recovery guidance (CP05/CP06)

Preserve the qualified scientific runtime at `/home/user/p1-runtime/candidate-p102` and private broker tools at `/home/user/p1-broker-cp05`. `transport_controls.sh` and `startup_probe.py` rerun only the selected bounded controls using disposable scratch. Do not treat the absolute paths as portable. Reverify source, binary and distribution identities before reusing the private broker. No Paho in the scientific venv. No P1-04 or P1-05 started.

Next: Central review; capture live broker PID/socket and descriptor correlation and separately scoped fixed-window negative delivery if required before transport acceptance.

## CP05-R1 continuation

Preserve both private prefixes. Review `evidence/CP05-R1/` before authorizing recovery. The runtime is qualified in this allocation; portable recovery remains untested.

Published CP05 entry: `97fb1fc032cedd9f61a6fdaa930bf86de45d74a7`.

## CP06

Resume at the full cold recovery gate in `RUNTIME_TRANSFER_CONTRACT.md`; see `RUNTIME_RECOVERY_AND_QUALIFICATION.md` for tested warm and separate-root commands. Do not replace the working runtime.

Published CP05-R1: `2af1351f6b2c531c3d72e5ab03acec81e13722e6`.

## CP06-R1

Use `COLD_RECOVERY_EXECUTION_PACKET.md` after the next Central authorization and publication. Do not touch the producing runtime or repeat CP06 warm or model smoke just to duplicate evidence.

Published CP06 entry: `0f04da11ac2de0dd74ea87dc9fcfd8ea07b7361f`.


## CP06-R2 — preserve the bounded cold attempt

The fresh execution on published entry `8b8c345557965899daeaeec0193658f95b5cd51a` passed C01-C03 and stopped at C04 with `build-tools freeze mismatch`. The exact receipts, resources, roots, all 11 source archive identities, six build-tool input hashes, and proposed narrow correction are in `evidence/CP06-R2/`.

Preserve the external partial roots as-is: runtime `/home/user/p1-cp06-r2-runtime.587XKmx3`, broker `/home/user/p1-cp06-r2-broker.vsZRsOTf`, evidence `/home/user/p1-cp06-r2-evidence.H2sLRfyY`. Do not delete the acquired archives or failed build-tools output, edit `target.json`, manufacture C04 completion, or run C05-C13 with the current implementation. `target.json` binds this attempt to the published entry. A local CP06-R3 reconstruction now exists, but it is not published and does not authorize a new full recovery. Review `evidence/CP06-R3/`; do not resume or modify the old entry-bound roots. The earlier R3 worktree/report/proof artifacts were absent and were not recovered. No P1-05 started.

## CP06-R3 — focused C04 correction proof (local checkpoint)

The reconstruction starts from published CP06-R2 entry `e3ddb2309ec0b800d4b8e178d147ffa59cdaf11d` (tree `8fa5a76b25e03e5fd5ab449aa662b7ca8c852a6b`). Implementation checkpoint `fa7771fef658d560808b52c7a8e9b2bfcfe18571` is its direct child. The bounded six-wheel proof passed in a disposable CPython 3.11.2 build-tools environment: exact locked wheel sizes and SHA-256 values, raw freeze byte-match (96 bytes, digest `60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2`), and `pip check` all passed. See `evidence/CP06-R3/c04-positive.json` and `evidence/CP06-R3/c04-raw-freeze.txt`.

This was not the full cold driver or a completed C04 stage. C01 and C05-C13 were not run; no scientific wheels, broker archive or Paho wheel were acquired for this correction. The 34 synthetic wheel controls, 22 preserved cold controls and 4 mocked C08/C10 path checks are controls only. No new runtime qualification, clean-host transfer, P1-04 acceptance, remote write or P1-05 work is claimed.

Next: Independent Central review the local source and R3 evidence. A full attempt requires separate authorization, a reviewed/published exact entry, freshly measured resources and three new empty private roots; do not reuse the historical CP06-R2 partial roots. The original CP06-R2 receipts remain preserved under `evidence/CP06-R2/`.

## CP06-R5 — current local focused correction; no cold resume authorized

The current local R5 correction is based on published CP06-R4 `3ce20934f233f597e012716e7cbadc412b8ae3c3`. CP06-R4's cold attempt stopped at C08 after 37/122 wheels; C09-C13 were not reached. R5 did not rerun the cold driver, alter R4 evidence, or modify the retained R4 partial runtime. The exact LightGBM-only wheel mismatch exception has focused controls plus a real named-wheel install and five passing cucumber application regression tests in a separate disposable CPython 3.12.12 venv. This is not a full C08 stage, full lock, runtime qualification or clean-host transfer.

Review `evidence/CP06-R5/README.md` before any action. Full C01-C13 recovery requires separate authorization, a reviewed exact publication and fresh, measured, disjoint private runtime/broker/evidence roots. Do not resume or modify the R4 partial roots. P1-04 remains not technically candidate-ready or accepted; no P1-05 work is authorized.
