# P6 CP01 — Path Allowlist and Namespace Check

ACTIVE_ROOT (repository-relative) =
`Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/`

## Authorized write namespaces (ONLY these)
1. `ACTIVE_ROOT/docs/M3/parallel/P6-camera-inference/**`
2. `ACTIVE_ROOT/scripts/parallel/p6_camera_inference/**`
3. `ACTIVE_ROOT/tests/parallel/p6_camera_inference/**`

## Collision check at entry (before any write)
- `git ls-tree -r --name-only HEAD | grep -i 'parallel/p6\|p6_camera'` → **NONE** (no pre-existing P6 paths).
- `docs/M3/parallel/**` did not exist at base (the parallel directory exists only on P1–P4 branches at their pinned refs).
- `scripts/parallel/**` and `tests/parallel/**` did not exist at base.
- Result: **NO COLLISION**; all namespaces created fresh.

## Files written in CP01 (all inside the allowlist)
- `docs/M3/parallel/P6-camera-inference/STATUS.md`
- `docs/M3/parallel/P6-camera-inference/STATUS.json`
- `docs/M3/parallel/P6-camera-inference/SOURCE_INVENTORY.md`
- `docs/M3/parallel/P6-camera-inference/REQUIREMENT_MATRIX.csv`
- `docs/M3/parallel/P6-camera-inference/INTERFACE_REGISTER.md`
- `docs/M3/parallel/P6-camera-inference/PATH_ALLOWLIST.md`
- `docs/M3/parallel/P6-camera-inference/CHANGELOG.md`
- `docs/M3/parallel/P6-camera-inference/HANDOFF_MANIFEST.json`
- `docs/M3/parallel/P6-camera-inference/evidence/CP01/**`
- `scripts/parallel/p6_camera_inference/__init__.py`
- `scripts/parallel/p6_camera_inference/p6_contract_seam.py`
- `tests/parallel/p6_camera_inference/test_p6_cp01_contract_seam.py`

## Post-write verification
`git status --porcelain=v1 -uall | awk '{print $2}' | grep -v -E 'ACTIVE_ROOT/(docs/M3/parallel/P6-camera-inference|scripts/parallel/p6_camera_inference|tests/parallel/p6_camera_inference)/'` → **NONE_OUTSIDE_ALLOWLIST**.
`git diff --name-status <base> -- .` → empty (no tracked-file modifications; only new untracked files in allowlisted namespaces).

## Explicitly prohibited and NOT touched
`iot/**`, `services/**`, `api/**`, shared DB/migrations/storage, scheduler/worker, model registry/rules, shared pytest config or `tests/conftest.py`, root requirements/lock/CI/deploy, other parallel lanes, Central evidence, root archives/duplicate backend. No merge, force-push, reset, clean, production service, camera access, or GPIO.

---

# CP01-CORRECTIVE + CP02 additions (Directive 02)

## Files changed/added (all inside the three authorized P6 namespaces)
- Modified: `scripts/parallel/p6_camera_inference/p6_contract_seam.py`, `tests/parallel/p6_camera_inference/test_p6_cp01_contract_seam.py`
- Added scripts: `p6_capture_admission.py`, `p6_jpeg_validator.py`, `p6_protected_storage.py`, `p6_upload_service.py`, `p6_manifest_tool.py`, `p6_retention_proposal.py`, `p6_p7_event_proposal.py`
- Added tests: `p6_cp02_support.py`, `test_p6_cp01_manifest_tool.py`, `test_p6_cp02_real_jpeg_validation.py`, `test_p6_cp02_admission_and_authority.py`, `test_p6_cp02_protected_storage.py`, `test_p6_cp02_idempotence_and_durability.py`, `test_p6_cp02_discriminator_and_mutants.py`, `test_p6_cp02_proposal_surfaces.py`
- Added evidence: `docs/M3/parallel/P6-camera-inference/evidence/CP01_CORRECTIVE/**`, `docs/M3/parallel/P6-camera-inference/evidence/CP02/**`
- Updated packet docs: `STATUS.md`, `STATUS.json`, `SOURCE_INVENTORY.md`, `REQUIREMENT_MATRIX.csv`, `INTERFACE_REGISTER.md`, `PATH_ALLOWLIST.md`, `CHANGELOG.md`, `HANDOFF_MANIFEST.json`
- Preserved: `evidence/CP01/**` untouched; historical defective manifest/seam/test snapshots captured as `.txt` in `evidence/CP01_CORRECTIVE/`.

## Post-write verification
`git status --porcelain=v1 -uall` → only paths under the three P6 namespaces. No tracked file modified outside them. `git diff HEAD -- iot/ agrisense/` → empty (F01/agrisense unchanged). No `__pycache__`, `.pyc`, sqlite DB, venv, or transient cache committed (`PYTHONDONTWRITEBYTECODE=1`, `-p no:cacheprovider`; caches removed from disk).

## Explicitly prohibited and NOT touched (unchanged from CP01)
`iot/**`, `services/**`, `api/**`, shared DB/migrations/storage, scheduler/worker, model registry/rules, shared pytest config/`tests/conftest.py`, root requirements/lock/CI/deploy, other parallel lanes, Central evidence, root archives. No merge, force-push, reset, clean, production service, camera/GPIO, model execution, or CP03 implementation.

---

# Directive 03 additions (P6-R05..R09 corrective closure + CP03 readiness probe)

## Files changed/added (all inside the three authorized P6 namespaces)
- Modified scripts: `p6_capture_admission.py` (authority fixture, binding, clocks, read authorization, commit-boundary revalidation), `p6_jpeg_validator.py` (enforced pin, strict decode, native probe), `p6_protected_storage.py` (one identity policy, root/descendant/object/DB/sidecar hardening, fd-safe traversal, commit hooks), `p6_upload_service.py` (authority-aware ingest, identity pre-check, commit-boundary revalidation, authority-derived `read_scoped_bytes`, enriched handoff)
- Added script: `p6_jpeg_strict_probe.py`
- Modified tests (corrected API/mutant anchors only): `p6_cp02_support.py`, `test_p6_cp02_real_jpeg_validation.py`, `test_p6_cp02_admission_and_authority.py`, `test_p6_cp02_idempotence_and_durability.py`, `test_p6_cp02_discriminator_and_mutants.py`
- Added tests/support: `p6_cp02_worker.py` (out-of-process worker, not collected), `test_p6_cp02_corrective_receipt_identity.py`, `test_p6_cp02_corrective_storage_hardening.py`, `test_p6_cp02_corrective_decoder_gate.py`, `test_p6_cp02_corrective_authoritative_read.py`, `test_p6_cp02_corrective_process_crash_consistency.py`, `test_p6_cp02_corrective_mutants.py`
- Added evidence: `docs/M3/parallel/P6-camera-inference/evidence/CP02_CORRECTIVE/**`
- Updated packet docs: `STATUS.md`, `STATUS.json`, `SOURCE_INVENTORY.md`, `REQUIREMENT_MATRIX.csv`, `INTERFACE_REGISTER.md`, `PATH_ALLOWLIST.md`, `CHANGELOG.md`, `HANDOFF_MANIFEST.json`
- Preserved: `evidence/CP01/**`, `evidence/CP02/**`, `evidence/CP01_CORRECTIVE/**` untouched; no prior source file deleted.

## Post-write verification
`git status --porcelain=v1 -uall` → only paths under the three P6 namespaces. `git diff HEAD -- iot/ agrisense/ models/ config/` → empty (F01/agrisense/model artifacts unchanged; artifacts only hashed read-only). No `__pycache__`, `.pyc`, sqlite DB, venv, or transient cache committed (`PYTHONDONTWRITEBYTECODE=1`, `-p no:cacheprovider`; caches removed from disk).

## Explicitly prohibited and NOT touched (Directive 03 flags)
`iot/**`, `services/**`, `api/**`, shared DB/migrations/storage, scheduler/worker, model registry/rules/artifacts, shared pytest config/`tests/conftest.py`, root requirements/lock/CI/deploy, other parallel lanes, Central evidence, root archives. No merge; no official-ref advancement (`parallel/p6-g03-camera-inference` left at `3649cc69…`); no force-push/reset/clean; no production service; no physical capture/GPIO; no model execution/deserialization/retraining; no dependency repin/install; **no CP03 substantive implementation** (read-only readiness probe only).

---

# Directive 04 additions (CP03 inference worker + residual CP02 controls)

## Files changed/added (all inside the three authorized P6 namespaces)
- Modified scripts: `scripts/parallel/p6_camera_inference/p6_jpeg_validator.py` (`_ldd_libjpeg` restored, ldd-first bundled libjpeg discovery, mapped-object membership), `scripts/parallel/p6_camera_inference/p6_jpeg_strict_probe.py` (platform ABI profile, libjpeg sha, API 6.2, turbo 3.2.0, exit 96/97, abi-only)
- Added script: `scripts/parallel/p6_camera_inference/p6_inference_worker.py` (CP03 worker: handoff revalidation, durable job store, lease/fencing, ApprovedModelPredictor, immutable provenance)
- Modified tests: `tests/parallel/p6_camera_inference/test_p6_cp03_corrective_native_abi.py` (13 tests incl. foreign-dependency refusal + ldd-mismatch), `tests/parallel/p6_camera_inference/test_p6_cp02_corrective_process_crash_consistency.py` (Case G same-content two-process retry)
- Added tests/support: `tests/parallel/p6_camera_inference/p6_cp03_support.py`, `tests/parallel/p6_camera_inference/p6_cp03_worker.py` (child-process helper, not collected), `test_p6_cp03_worker_group_a_handoff.py`, `test_p6_cp03_worker_group_b_state_machine.py`, `test_p6_cp03_worker_group_c_provenance.py`, `test_p6_cp03_worker_group_d_real_model.py`, `test_p6_cp03_worker_group_e_concurrency_and_crash.py`, `test_p6_cp03_worker_group_f_hardening.py`
- Added evidence: `docs/M3/parallel/P6-camera-inference/evidence/CP03/**` (01–13, 12a, `P1_CONSUMING_RECOVERY/R7-EXP/**`)
- Updated packet docs: `STATUS.md`, `STATUS.json`, `SOURCE_INVENTORY.md`, `REQUIREMENT_MATRIX.csv`, `INTERFACE_REGISTER.md`, `PATH_ALLOWLIST.md`, `CHANGELOG.md`, `HANDOFF_MANIFEST.json`
- Preserved: `evidence/CP01/**`, `evidence/CP02/**`, `evidence/CP01_CORRECTIVE/**`, `evidence/CP02_CORRECTIVE/**` untouched; no prior source file deleted.

## Post-write verification
`git status --porcelain=v1 -uall` → only paths under the three P6 namespaces. `git diff HEAD -- iot/ agrisense/ models/ config/` → empty. Frozen executable subject `10_FROZEN_EXECUTABLE_SUBJECT.tsv` (36 files) re-verified unchanged after the final acceptance run. No `__pycache__`, `.pyc`, sqlite DB, venv, model weights, or transient cache committed (`PYTHONDONTWRITEBYTECODE=1`, `-p no:cacheprovider`). Runtime/venv lives outside Git (`/home/user/p1-d04-runtime`); P1 evidence copied only as exported text/JSON under `evidence/CP03/P1_CONSUMING_RECOVERY/R7-EXP/` — no binaries.

## Explicitly prohibited and NOT touched (Directive 04 flags)
`iot/**`, `services/**`, `api/**`, shared DB/migrations/storage, scheduler/worker, model registry/rules/artifacts, shared pytest config/`tests/conftest.py`, root requirements/lock/CI/deploy, other parallel lanes, Central evidence, root archives. No merge; no official-ref advancement (`parallel/p6-g03-camera-inference` left at `3649cc69…`); no force-push/reset/clean; no dependency repin; no model retraining; no production service; no physical capture/GPIO/actuation; no shared-path modification; P1 source/refs read-only (separate immutable detached checkout `/home/user/p1-d04-exec` only).
