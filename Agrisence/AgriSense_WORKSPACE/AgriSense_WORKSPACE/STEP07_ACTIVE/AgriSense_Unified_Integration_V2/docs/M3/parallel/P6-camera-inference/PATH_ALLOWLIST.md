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
