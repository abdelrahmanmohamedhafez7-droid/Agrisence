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
