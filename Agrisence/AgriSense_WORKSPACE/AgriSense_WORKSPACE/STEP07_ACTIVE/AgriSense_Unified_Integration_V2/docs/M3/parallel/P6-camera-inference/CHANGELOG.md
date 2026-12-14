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
