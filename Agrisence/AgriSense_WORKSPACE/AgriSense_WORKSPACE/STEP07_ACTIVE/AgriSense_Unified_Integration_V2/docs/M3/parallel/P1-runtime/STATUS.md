# P1 runtime recovery — CP06-R7.2C identity & output closure candidate and current disposition

**Current disposition: R7.2A (progressive C08), R7.2B (progressive C10), and R7.2C (C08 environment content identity, C10 measured size/provenance/client binding, and exact command output classification) implemented and verified with 125/125 focused synthetic controls on branch `arena/f4ef7b58-agrisence`.** R7.3 (durable exporter/resume packaging) remains unimplemented; historical R6 raw evidence remains absent; P1-04 acceptance is not claimed.

## CP06-R7.2C identity, size & command output closure

- Post-idle entry verified at `41ecfb2507c0bdf71d76b01634b39b5f017ee697` (tree `89aaffd909eafb79b380bf42026539d32e1fc59a`, parent `be7aa48d9480891b1a51bfe4093eb2467d2b2832`) on `arena/f4ef7b58-agrisence` (with `parallel/p1-runtime-recovery` at `012200a6c0bb417ddbb81e794d4ed50f5dd589dc`). Sandbox allocation was recreated (`previous_workspace_survived=false`, `checkout_restoration_required=true`); same-branch HEAD and index were verified byte-for-byte against `89aaffd9...` and restored cleanly before revalidating all 284 owned P1 files and the 282-entry `HANDOFF_MANIFEST.json`.
- Bounded read-only resource preflight recorded `cpu_affinity_slots=2`, `available_ram_kib=3745420`, `home_free_inodes=5688901`, `home_free_bytes=20025565184` (~18.65 GiB shared on `/dev/vda`), Python 3.11.2 venv/ensurepip and build tools present, no surviving runtime/broker caches, and local shallow boundary omitting `C01` base `0f04da11ac2de0dd74ea87dc9fcfd8ea07b7361f` (verified 10 commits behind on GitHub).
- **C08 environment identity closure** (`cold_recovery.py`): added `measure_env_content_identity()` binding interpreter SHA-256/bytes and every regular file/symlink relative path, type, byte size, SHA-256, and containment (`exclusions=[]`, relying on `PYTHONDONTWRITEBYTECODE=1` and `-IB`), running full `validate_c08_install_evidence()` before returning initial `INSTALL` success and remeasuring on `REUSE`.
- **C10 actual size & identity closure** (`cold_recovery.py`): added `c10_live_identity()` and strengthened `validate_c10_build_evidence()` to bind measured `mosquitto-2.0.23.tar.gz`, `libmosquitto.so.1`, `mosquitto`, `f04_identity_forward.so` sizes/SHA-256s, immutable `f04_identity_forward.c` source size/SHA-256/blob, `locked_paho_candidate()` provenance/expected bytes, `client` venv interpreter and content identity, validating before returning initial `BUILD` success and remeasuring on `REUSE`.
- **Exact command output classification** (`cold_recovery.py`, `verified_wheels.py`): `Cold._exec_subprocess()` computes `raw_output_bytes` and `raw_output_sha256` from 100% of original subprocess bytes, classifies `tail_truncated`, `preview_truncated_8mib`, `decoded_with_replacement`, and `redacted` across `argv`/`tail` without persisting secrets, and preserves exact raw output metadata across `Cold.call()` and `Cold.pip()`/`install_named_wheels()`.
- Focused synthetic controls (`python3 -B`): `progress_c08_controls.py` **18/18 PASS**, `progress_c10_controls.py` **14/14 PASS**, `command_output_controls.py` **4/4 PASS**, `cold_wheel_path_controls.py` **4/4 PASS**, `wheel_controls.py` **35/35 PASS**, `receipt_history_controls.py` **8/8 PASS**, `stage_boundary_controls.py` **10/10 PASS**, `cold_controls.py` **22/22 PASS**, `recovery_controls.py` **10/10 PASS** (**125 passed, 0 failed**). Evidence: [`evidence/CP06-R7.2C/`](evidence/CP06-R7.2C/README.md).
- No actual cold recovery/resume, native build, package install, broker build/start, or model inference ran; R7.3 is not started.

## CP06-R7.2B progressive C10 broker & Paho evidence (published)

- Entry verified at `be7aa48d9480891b1a51bfe4093eb2467d2b2832` (tree `23f3f67b4cd9e891c5b4e5c7691d45e40e770a1c`, parent `012200a6c0bb417ddbb81e794d4ed50f5dd589dc` verified via authenticated GitHub API) on `arena/f4ef7b58-agrisence`.
- Reused `scripts/parallel/p1-runtime/progress_records.py` in `cold_recovery.py` (`build_broker`, `Cold.execute('C10', ...)`, `validate_c10_build_evidence`) to persist 10 ordered progressive C10 records (`c10_mosquitto_archive`, `c10_mosquitto_extract`, `c10_mosquitto_build_lib`, `c10_mosquitto_build_src`, `c10_plugin_source_check`, `c10_plugin_build`, `c10_client_venv`, `c10_paho_wheel_archive`, `c10_paho_wheel_install`, `c10_final_validation`) with measured SHA-256/byte sizes, tag/commit verification, immutable plugin blob verification, separate `client` venv, and Paho 2.1.0 verified-wheel binding.
- Prohibited unqualified C10 `REUSE` without a valid prior `PASS` `C10.json` receipt, complete single-attempt 10-record progressive evidence matching live binaries, and passing `broker_live()` + Mosquitto archive verification; interrupted/failed attempts quarantine and rebuild cleanly.
- Focused synthetic controls (`python3 -B`): `progress_c10_controls.py` **10/10 PASS**, `progress_c08_controls.py` **15/15 PASS**, `cold_wheel_path_controls.py` **4/4 PASS**, `receipt_history_controls.py` **8/8 PASS**, `stage_boundary_controls.py` **10/10 PASS**, `cold_controls.py` **22/22 PASS**, `recovery_controls.py` **10/10 PASS** (**79 passed, 0 failed**). Evidence: [`evidence/CP06-R7.2B/`](evidence/CP06-R7.2B/README.md).
- No actual cold recovery/resume, native build, package install, broker build/start, or model inference ran; R7.3 is not started.

## CP06-R7.2A private progress records & C08 evidence (published)

- Entry verified at `012200a6c0bb417ddbb81e794d4ed50f5dd589dc` (tree `42e82f98d1fb358597ff17c18fe1a538fa442d41`, parent `c61b481dfd6c38845c5317644c9b7785c7fda80d`) on `arena/f4ef7b58-agrisence` (with `parallel/p1-runtime-recovery` at `012200a6c0bb417ddbb81e794d4ed50f5dd589dc`).
- Added `scripts/parallel/p1-runtime/progress_records.py` implementing exclusive `O_CREAT|O_EXCL|O_NOFOLLOW` `0o600`/`0o700` fsynced progressive records under `evidence/progress/<STAGE>/<attempt_id>/` bound to exact `target.json` bytes, source `entry`, `contract`, monotonic `seq`, and measured payload/record SHA-256 digests.
- Added optional `observer` hook in `verified_wheels.install_named_wheels()` and progressive C08 evidence persistence + validation in `cold_recovery.py` across all 122 ordered external wheels (retaining archive receipts before install and install receipts bound to archive receipts before advancing; keeping bundled `pip==25.0.1` separate and LightGBM tag-mismatch policy strict; prohibiting `REUSE` without a valid prior `PASS` receipt, complete single-attempt 122-wheel records, and passing `packages_live()`).
- Focused synthetic controls (`python3 -B`): `progress_c08_controls.py` **15/15 PASS**, `wheel_controls.py` **35/35 PASS**, `cold_wheel_path_controls.py` **4/4 PASS**, `receipt_history_controls.py` **8/8 PASS**, `stage_boundary_controls.py` **10/10 PASS**, `cold_controls.py` **22/22 PASS**, `recovery_controls.py` **10/10 PASS** (**104 passed, 0 failed**). Evidence: [`evidence/CP06-R7.2A/`](evidence/CP06-R7.2A/README.md).
- No actual cold recovery/resume, native build, actual package install, archive download, broker start, or model inference ran. Next: publish R7.2A to `arena/f4ef7b58-agrisence`, then implement R7.2B (C10 progressive evidence).

## CP06-R7.1 stage-boundary implementation (accepted)

- Entry verified at `c61b481dfd6c38845c5317644c9b7785c7fda80d` (tree `511e900bf78f6fd0edb85c7dc3ebba526e2557cb`, parent `249cd4a698a706a62ee83fa8f823cf4054ac2a93` verified via authenticated GitHub API) on replacement branch `arena/f4ef7b58-agrisence` (`arena/fc6ee1ee-agrisence` retired preserved).
- Added optional `--stop-after C01..C13` in `scripts/parallel/p1-runtime/recover_runtime.py` and `scripts/parallel/p1-runtime/cold_recovery.py` for `--cold` `recover`/`resume` only.
- Partial stops (`C01`–`C12`) persist/fsync stage and attempt receipts (`fsync_dir` added to `atomic()`), remove scratch, release locks, stop before the next stage, return explicit `PARTIAL_STOPPED_AFTER_Cxx` (`partial=true`, `next_stage=C(xx+1)`), and exit `10` — never emitting `COLD_RUNTIME_QUALIFIED`. Default full runs and `--stop-after C13` preserve full `C13` completion requirements and exit `0`. Same-target `resume` revalidates prerequisites and enforces `target.json` binding; failures propagate as `BLOCKED` (exit `20`).
- Focused synthetic controls (`python3 -B`): `stage_boundary_controls.py` **10/10 PASS**, `receipt_history_controls.py` **8/8 PASS**, `cold_controls.py` **22/22 PASS** (**40 passed, 0 failed**). Evidence: [`evidence/CP06-R7.1/`](evidence/CP06-R7.1/README.md).
- No actual cold recovery/resume, native build, package install, broker start, or model inference ran; historical D22 results are not reused; R7.2 progressive C08/C10 receipts and exporter are not implemented. Next: Independent Central review and fast-forward promotion, then R7.2 progressive evidence.

## Historical CP06-R6 finalization (preserved)

The authenticated publication `249cd4a698a706a62ee83fa8f823cf4054ac2a93` (tree `664edad2cd35e9156dcdb6cf864114bb3438e4d6`, parent `bf8be024da552d4455674273b5379ebc194d198a`) is a source-preservation head. The reported R6 recovery execution subject remains `bf8be024da552d4455674273b5379ebc194d198a`; the new publication is not a rebind or new runtime qualification.

At the start of this directive, `/tmp/p1-cp06-r6-evidence`, the named preflight files, and controller logs were absent. No R6 `target.json` survived to identify target-bound runtime/broker paths; the previously noted CP06-R4 runtime and broker paths were separately checked and were absent. No C01–C13 raw receipt, C11 original failure receipt, C09 output, C12 per-case result, C13 receipt, successful process exit log, or idempotence journal was recovered. The required `final-verification.json`, `resume-idempotence.json`, and `stage-receipt-retention-gap.json` are not reconstructed. See `evidence/CP06-R6/evidence-survival-audit.md` and `evidence/CP06-R6/receipt-retention-reconciliation.json`.

The earlier conversation reported two successful same-target `resume --cold` invocations, C01–C13 PASS, a second-pass C11/C12 REUSE, and fingerprint `ef8ab5fca50f0a814f9b421965b49d055d610038ca5a1afeb2005b3254b7f0ec`. These are prior narrative claims, not independently verified raw evidence here; the fingerprint was not recomputed. The C11 first failure digest cannot be recalculated because its receipt is absent. The suspected CONNACK race remains unconfirmed.

The bounded C08/C10 audit did not recover their original detailed PASS receipts or another actual log containing those details. No R6 target mapping or target-bound runtime/broker roots survived, so current package/binary identities and actual installation provenance cannot be revalidated. The previously noted CP06-R4 paths are not treated as R6 bindings. The committed input lock provides expected values only; it is not evidence of the specific R6 wheel acquisition or installation. CP06-R4 and CP06-R5 receipts remain historical and are not substituted for R6.

A future-only receipt-retention correction now archives exact prior stage and attempt receipt bytes, byte counts, SHA-256, and target mapping before replacement; interrupted or mismatched archives fail closed. Eight focused synthetic controls passed (0 failed), including driver-wiring and forced version-collision no-overwrite checks. No actual recovery/resume, runtime build, package install, broker build, or model inference was run. The correction is not qualified by the historical R5 execution. P1-04 remains unadjudicated; P1-05 is not started. A6, RT02 and final integration remain General Central residuals.

## Historical CP06-R5 focused result

The shared verified-wheel path now contains an exception bound to only the exact locked `lightgbm==4.6.0` archive and its exact URL, filename, archive size/hash, filename/WHEEL tag sets, and raw WHEEL bytes/hash. The target interpreter must independently support both the filename tag and the internal WHEEL tag; all other wheels retain strict tag-intersection checks. The installer receipt records the exception and each tag set's target compatibility.

Validation passed: implementation syntax/import; 35/35 synthetic wheel-helper controls; 10/10 read-only LightGBM exception controls; 22/22 cold-protocol controls; 10/10 recovery controls; and 4/4 mocked cold wheel-path controls. A disposable private CPython 3.12.12 venv, separate from the retained R4 partial venv, installed locked NumPy 2.1.3, SciPy 1.18.1 and LightGBM 4.6.0 through the actual `install_named_wheels` path. The venv used the preserved CPython 3.12.12 interpreter under the R4 root as its base; no packages were installed into that base or the R4 partial venv, and R4 roots remain unchanged. `pip check` passed, LightGBM loaded both real cucumber LightGBM models and returned finite 122-feature smoke predictions, and `ldd` found no unresolved shared libraries. The existing `tests/test_cucumber_prediction_pipeline.py` regression passed **5/5** in a separate 12-pin focused inventory including locked XGBoost, pytest and the `rfc8785` test-fixture dependency.

These are **focused supporting proofs only**, not a complete C08 stage or canonical full-lock freeze. The focused raw freeze receipts are deliberately labeled as subsets and are not compared to, or substituted for, the immutable canonical 123-package freeze. The standalone WHEEL text is a documentary reconstruction from the preserved CP06-R4 JSON field, verified to 106 bytes and its recorded SHA-256; it was not recovered from a separate source file. The unsupported claim that Independent Central confirmed preservation of other remote heads was removed; the read-only snapshot observes 30 heads and confirms the P1 tip, but other-head protection/preservation was not independently verified.

**Historical CP06-R4 remains unchanged and failed at C08 after 37/122 wheels** on the filename/WHEEL tag disagreement; C09-C13 were not reached. R5 did not rerun full cold recovery. C01-C13, all 123 locked distributions, the canonical full-environment freeze, full C08 wheel acquisition/installation, broker/Paho, transport/startup, new-runtime qualification, and clean-host/cross-host transfer remain untested. P1-04 is **not technically candidate-ready and not accepted**; P1-05 is not authorized. No remote write, push, merge, deployment, or physical actuation occurred.

Historical R5 evidence: [`evidence/CP06-R5/README.md`](evidence/CP06-R5/README.md), [`evidence/CP06-R5/evidence-manifest.json`](evidence/CP06-R5/evidence-manifest.json), and the per-control/installation/regression receipts in that directory. The contemporaneous R5 handoff validation is preserved at [`evidence/CP06-R5/handoff-manifest-validation.json`](evidence/CP06-R5/handoff-manifest-validation.json); the current exact-scope two-root manifest and CP06-R6 validation are recorded in `HANDOFF_MANIFEST.json` and [`evidence/CP06-R6/global-manifest-validation.json`](evidence/CP06-R6/global-manifest-validation.json).

## Historical CP06-R3 result (preserved)


**Result: the reconstructed focused C04 six-wheel proof passed; full cold recovery and runtime qualification remain untested.** The source is authenticated published CP06-R2 entry `e3ddb2309ec0b800d4b8e178d147ffa59cdaf11d` (tree `8fa5a76b25e03e5fd5ab449aa662b7ca8c852a6b`, parent `8b8c345557965899daeaeec0193658f95b5cd51a`). Implementation checkpoint `fa7771fef658d560808b52c7a8e9b2bfcfe18571` descends directly from that entry.

A fresh disposable CPython 3.11.2 build-tools venv installed only the six locked C04 candidates through a private, verified wheelhouse and exact named pins with hashes. All six origins/redirects, filenames, versions, target tags, recorded byte counts and SHA-256 values passed. Raw `pip freeze --all` was **96 bytes / six entries**, byte-identical to the immutable canonical freeze, SHA-256 `60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2`; `pip check` returned `No broken requirements found.` Evidence: [`evidence/CP06-R3/c04-positive.json`](evidence/CP06-R3/c04-positive.json), raw bytes [`c04-raw-freeze.txt`](evidence/CP06-R3/c04-raw-freeze.txt), and [`post-proof-validation.json`](evidence/CP06-R3/post-proof-validation.json).

The prior temporary R3 worktree/report/proof artifacts were absent and are **not** claimed recovered. This run independently reproduced a separate one-wheel PEP 610 direct-URL negative control; the earlier separately reported one-wheel control remains historical and distinct from this six-wheel positive proof. Synthetic helper controls passed 34/34, preserved cold-protocol controls 22/22, and mocked C08/C10 path checks passed 4/4. These controls are not stage qualification.

This is a **focused helper/live-gate proof only**, not a full cold-driver C04 pass: C01 and the cold driver were not run. C08/C10 were not executed; no scientific wheels were downloaded, no broker was built, and no Paho wheel was installed. C05-C13, new-runtime qualification, full cold recovery and clean-host transfer remain untested. P1-04 remains **not technically candidate-ready, not accepted**, and no P1-05 work is authorized by this result. No remote write, merge, deployment or physical actuation occurred. Next: Independent Central review; any full recovery requires separate authorization and fresh roots bound to the reviewed publication.

## Historical CP06-R2 status (preserved)

**Bounded independent execution; blocked at C04.** On 2026-12-12, the authenticated published entry was `8b8c345557965899daeaeec0193658f95b5cd51a` (tree `9d96136584e321a772762047c12b9a7b4182c432`, parent `0f04da11ac2de0dd74ea87dc9fcfd8ea07b7361f`) on the actual Arena branch `arena/fc6ee1ee-agrisence`. Three new empty, owner-private roots were created; the previous producing runtime was not used.

C01 initially stopped because this checkout was shallow and omitted the parent object. After a read-only one-parent fetch, the supported resume passed C01-C03. The initial 15 GiB disk gate passed (20,029,169,664 bytes available; preferred 20 GiB was not met), C02 passed its ABI/RAM/CPU/inode gates, and C03 acquired and independently rehashed all 11 locked archives, including the exact SQLite branch response. C04 hash-installed all six exact-version build-tool candidate wheels but failed its live freeze check: `pip freeze --all` emitted direct-URL lines (observed SHA-256 `d1b12108beeac36d1472879fae4cd944ef333d1635686a276ebfa7218313b16e`) instead of the accepted canonical six-pin freeze (SHA-256 `60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2`).

C05-C13 were not reached. No CPython/native runtime, scientific packages, new-runtime qualification, broker, transport/startup, real-model inference, complementary controls, or final preservation pass is claimed. Both actual pipeline invocations exited 20; first incomplete stage is C04. P1-04 is not technically candidate-ready or accepted. Preserve the partial roots and request Independent Central review of the documented C04 correction proposal; do not begin P1-05. Full evidence: [`evidence/CP06-R2/`](evidence/CP06-R2/).

---

# P1-03-CP05 — local transport checkpoint

Published CP04 `7a1f016237b437742cf306d8bd851ffef228482c` is technically accepted in the producing allocation. Central resolved pytest: preserve canonical pytest==9.2.0, add no extra test distributions. Five focused controls and guarded A3 readiness passed; transport evidence gaps remain. No lane or project acceptance.

Next: Central review; capture live broker PID/socket and descriptor correlation and separately scoped fixed-window negative delivery if required before transport acceptance.

## CP05-R1 — transport and startup candidate ready

Real MQTT 5 fixed-window denial and matching rightful delivery, live loopback ownership, guarded A3 HTTP 200, and normal and deliberate failure cleanup passed. No lane or project acceptance.

Published CP05 entry: `97fb1fc032cedd9f61a6fdaa930bf86de45d74a7`.

## CP06

P1-04 CP06: warm recovery and idempotent resume passed, verified archive/zlib separate-root subset passed, and all four committed real model smoke cases passed. Full cold recovery and cross-host transfer are untested; the candidate is incomplete. Independent Central technically accepted P1-03 for its bounded scope.

Published CP05-R1: `2af1351f6b2c531c3d72e5ab03acec81e13722e6`.

## CP06-R1

CP06-R1 implements the C01–C13 cold path and passes focused implementation controls. CP06 warm, separate-root subset and model smoke results remain accepted. Actual full cold recovery and consuming-allocation qualification await a new allocation; P1-04 is not technically accepted.

Published CP06 entry: `0f04da11ac2de0dd74ea87dc9fcfd8ea07b7361f`.
