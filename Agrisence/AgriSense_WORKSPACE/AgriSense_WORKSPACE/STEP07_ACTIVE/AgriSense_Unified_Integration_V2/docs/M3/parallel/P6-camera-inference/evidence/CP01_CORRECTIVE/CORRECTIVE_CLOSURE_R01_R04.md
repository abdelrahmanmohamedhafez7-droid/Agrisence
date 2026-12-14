# P6 CP01-CORRECTIVE — Closure of Central Corrective Requirements P6-R01..R04

**Directive:** 02 (PART A `P6_CP01_CORRECTIVE_CLOSURE` + PART B `P6_CP02_PROTECTED_UPLOAD_AND_CAPTURE_RECEIPT`)
**Prior CP01 publication (left intact in history):** commit `051c8124ca84a79101fea4ac4606e64b49eb38f1` (tree `990a738b977399e042a033a9cdf6a35494d746c0`, parent `3649cc69e16ecd49d80ca08a0bf806738a1f888f`).
**Branch:** `arena/05177125-agrisence` (non-force push to this execution ref only; official `parallel/p6-g03-camera-inference` NOT advanced).
**Evidence tiers used:** `ACTUAL_CONTRACT_EXECUTION`, `SYNTHETIC_FIXTURE_CONTROL`, `ACTUAL_ISOLATED_IMPLEMENTATION`. No claim of `QUALIFIED_REAL_MODEL_EXECUTION`, `INTEGRATED_SYSTEM_EXECUTION`, or `PHYSICAL_HARDWARE_EXECUTION` is made anywhere in this checkpoint.

---

## P6-R01 — Manifest integrity (CLOSED)

**Defect (from CP01):** `HANDOFF_MANIFEST.json` was produced by an unrestricted filesystem walk (`os.walk`), which captured three interpreter cache files that were never part of the published Git tree:
`scripts/.../p6_camera_inference/__pycache__/__init__.cpython-311.pyc`, `scripts/.../p6_camera_inference/__pycache__/p6_contract_seam.cpython-311.pyc`, `tests/.../p6_camera_inference/__pycache__/test_p6_cp01_contract_seam.cpython-311-pytest-9.2.0.pyc`.
Defective manifest: 32 entries, SHA-256 `9d1643e93f977a0a68ac7d7d3e787e2ada4f6254a21b22907320a757af60fdb8`.

**Preservation:** the defective manifest is preserved verbatim in history (`051c8124…`) and snapshotted at
`evidence/CP01_CORRECTIVE/HISTORICAL_CP01_HANDOFF_MANIFEST_DEFECTIVE.json.txt` (same SHA-256 verified). The vulnerable CP01 seam and its test file are preserved as `.txt` snapshots in this directory.

**Correction:**
- New tool `scripts/parallel/p6_camera_inference/p6_manifest_tool.py` derives the inventory from the **Git tree/index blobs** (`git ls-tree -r` / `git ls-files --stage` + `git cat-file blob`), never a filesystem walk. It:
  - excludes the manifest file itself (no self-hash);
  - rejects forbidden durable paths (`__pycache__`, `.pytest_cache`, `.mypy_cache`, `.ruff_cache`, `.venv`, `venv`, and `.pyc/.pyo/.pyd/.sqlite3/.sqlite3-wal/.sqlite3-shm/.db` suffixes) present in the tree;
  - validates unique paths, byte counts, SHA-256 values and exact path-set coverage;
  - rejects missing paths, unexpected paths, duplicate paths and any byte/SHA/blob mismatch (`ManifestError`, exit code 1);
  - normalizes an absolute `--root` to repo-relative (and rejects a root outside the repo).
- Corrected manifest regenerated with `--ref INDEX` from staged blobs after all corrective and CP02 files were staged; it covers the **new corrective-checkpoint files** (not merely 32→29). New verifier is run against the published commit (authenticated readback step) and must report `valid: true`.

**Rejection evidence:** `evidence/CP01_CORRECTIVE/R01_HISTORICAL_MANIFEST_REJECTION.txt` — running the corrected verifier against the published CP01 tree with the historical manifest yields `valid:false`, 3 forbidden `__pycache__` paths, 32 listed vs 29 expected, exit code 1. `tests/parallel/p6_camera_inference/test_p6_cp01_manifest_tool.py` (8 tests) locks the rejection behaviour in a disposable repo (missing, unexpected, duplicate, byte/SHA mismatch, forbidden tracked cache, untracked cache ignored, absolute-root normalization, root-outside-repo refusal).

**Root-cause hygiene:** `PYTHONDONTWRITEBYTECODE=1` and `-p no:cacheprovider` used for every run; the three invalid `.pyc` files were deleted from disk and no `__pycache__` is committed.

---

## P6-R02 — Synthetic predicate must never emit authoritative byte validation (CLOSED)

**Defect (from CP01):** `validate_image_upload_bytes(...)` accepted a caller-supplied predicate whose `ByteInspection(accepted=True, actual_decode_observed=True)` escalated non-JPEG synthetic bytes to the authoritative `ACTUAL_BYTES_VALIDATED` tier. Any caller-constructed object could therefore mint operational-looking acceptance. Reproduced by `test_p6_cp02_discriminator_and_mutants.py::test_group_g_discriminator_historical_snapshot_reproduces_bypass` against the preserved historical snapshot.

**Correction:**
- `p6_contract_seam.py` rewritten: the operational-escalation helper `validate_image_upload_bytes` and the receipt-escalation helper `validate_receipt_against_upload` were **removed**. The seam exposes only `synthetic_inspect_upload_bytes`, which **always** returns tier `SYNTHETIC_BYTE_INSPECTION_ONLY` (reason `SYNTHETIC_ACCEPTED_NOT_OPERATIONAL`), even when the predicate claims `actual_decode_observed=True`. Synthetic code is isolated to unit controls.
- Operational real-byte acceptance is owned by trusted code: `p6_upload_service.P6UploadIngestionService.ingest()` invokes the repository-approved decoder (`p6_jpeg_validator`, Pillow 13.0.0) on the exact raw bytes and never consumes any caller-supplied predicate, outcome, receipt record or metadata claim as acceptance.
- Discriminator: the **same** non-JPEG bytes that the historical seam escalated are rejected by the operational path (`NOT_JPEG_SIGNATURE`), and the current seam cannot leave the synthetic tier. `test_group_g_discriminator_current_seam_never_escalates_synthetic` asserts `not hasattr(SEAM, "validate_image_upload_bytes")`.
- Historical test/failure context preserved and documented as a **security-requirement correction**: the CP01 causal test that mutated a decode gate was replaced by a mutation that restores the vulnerable escalation (`test_p6_t13_bypassing_synthetic_tier_boundary_is_caught`), so the security invariant is exercised (the genuine seam keeps SYNTHETIC tier; the mutant reaches ACTUAL_BYTES_VALIDATED and is caught).

---

## P6-R03 — In-memory `DurableReceiptRecord` must never establish durability (CLOSED)

**Defect (from CP01):** `validate_receipt_against_upload(...)` accepted a caller-constructed in-memory `DurableReceiptRecord` as sufficient proof of a `DURABLE_UPLOAD_RECEIPT`. Reproduced by `test_group_g_discriminator_historical_receipt_bypass_requires_only_matching_record`.

**Correction:**
- `p6_contract_seam.validate_in_memory_receipt_record(record)` **always refuses**, with distinct reason codes: `NO_RECORD`, `RECORD_STATUS_NOT_DURABLE` (status != "durable"), `IN_MEMORY_RECORD_NOT_DURABLE`. It never returns an operational tier.
- Operational durability is established only by the trusted `ReceiptStore` transaction: `p6_upload_service.ingest()` commits via `ReceiptStore.commit_or_get(...)` which returns a status **`durable`** only after a real `BEGIN IMMEDIATE … COMMIT` against `receipts.sqlite3` (PRAGMA `synchronous=FULL`), and then performs a post-commit consistency check: it reads the stored bytes back with `ProtectedByteStore.get_bytes(...)` and verifies `status == "durable"`, digest equality and byte consistency. Failures are explicit: `COMMITTED_RECEIPT_STORED_BYTES_UNREADABLE`, `COMMITTED_RECEIPT_STORED_BYTES_INCONSISTENT`, `COMMITTED_RECEIPT_NOT_DURABLE`.
- Negatives tested: forged in-memory record, non-durable status, missing record, other scope, other capture/job, missing committed record, missing/inconsistent stored bytes (receipt row with absent bytes -> explicit `MISSING_OBJECT` / never false success).
- The receipt never implies inference (`inference_state="NOT_STARTED"`, `receipt_tier="DURABLE_UPLOAD_RECEIPT"`, `handoff.classification="PROPOSED_NOT_EXECUTED"`, `inference_completion_is_not_established()` returns `NOT_IMPLEMENTED_IN_CP02`).

---

## P6-R04 — Owner-provided capture admission interface (CLOSED)

**Correction:** new `scripts/parallel/p6_camera_inference/p6_capture_admission.py` provides a lane-local, owner-supplied admission interface that **fails closed** when trusted context/binding is absent (no defaulting):
- Binds resource scope `ResourceScope(tenant_id, farm_id, plot_id, crop)` (canonical lowercase, closed crop set from the accepted model registry: cucumber, tomato), enrolled device + binding revision (`node_id`, `boot_id`, `binding_revision`), `session_id`, `capture_id`, `expected_job_id`, `LeaseState(lease_id, job_id, active, revoked, expires_at)`, capture expiry, authorization expiry, lease expiry, context expiry, selected `protocol_version` and `image_contract_version`.
- Trusted UTC clock `TrustedClock(utc_now)` with explicit offset; deterministic injected clocks in tests. Caller `sent_at` is never used as authorization time (`test_group_b_caller_timestamp_is_never_authorization_time`).
- Fails closed: `NO_TRUSTED_ADMISSION_CONTEXT`, `BAD_TRUSTED_ADMISSION_TYPE`, `MISSING_AUTHORITY_SOURCE`, `INVALID_LEASE`, `AUTHORIZATION_REVOKED`, `LEASE_NOT_ACTIVE`, `JOB_MISMATCH`, `UNSUPPORTED_PROTOCOL_VERSION`/`UNSUPPORTED_IMAGE_CONTRACT_VERSION`, `INVALID_TRUSTED_TIME`, `CAPTURE_EXPIRED`, `AUTHORIZATION_EXPIRED`, `LEASE_EXPIRED`, `CONTEXT_EXPIRED`, `DEPLOYMENT/NODE/BOOT/BINDING/SESSION_MISMATCH`, `PROTOCOL_SELECTION_MISMATCH`, `CAPTURE_MISMATCH`, `NO_MESSAGE`.
- Fixture authority is explicitly labelled: `FIXTURE_CAPTURE_AUTHORITY_SOURCE = "P6_FIXTURE_CAPTURE_AUTHORITY_NOT_DEPLOYED_G01_G02"`; the seam requires a non-`UNSET` authority source.
- Reboot/session semantics reconciled **without rewriting F01**: F01 wire grammar/correlators are unchanged (`iot/f01_contracts.py` byte-identical, SHA-256 `2798037d7aad…`); no G01/G02 business fields were inserted into F01 wire schemas — all scope/job/lease/expiry data is owner-side context. Docstrings record the P4/F01 reboot semantics alignment.

**F01 unchanged check:** `sha256(iot/f01_contracts.py) = 2798037d7aad2626723f629da272a2e69f1ff33de180b95a8661a8f9b0a58452`; accepted F01 suites 601/601 pass.

---

## Files changed / added in this checkpoint

Modified (tracked): `scripts/parallel/p6_camera_inference/p6_contract_seam.py` (rewritten corrective), `tests/parallel/p6_camera_inference/test_p6_cp01_contract_seam.py` (targeted corrective re-point).
Added (new): `p6_capture_admission.py`, `p6_jpeg_validator.py`, `p6_protected_storage.py`, `p6_upload_service.py`, `p6_manifest_tool.py`, `p6_retention_proposal.py`, `p6_p7_event_proposal.py`; tests `p6_cp02_support.py`, `test_p6_cp01_manifest_tool.py`, `test_p6_cp02_real_jpeg_validation.py`, `test_p6_cp02_admission_and_authority.py`, `test_p6_cp02_protected_storage.py`, `test_p6_cp02_idempotence_and_durability.py`, `test_p6_cp02_discriminator_and_mutants.py`, `test_p6_cp02_proposal_surfaces.py`; evidence `evidence/CP01_CORRECTIVE/**`, `evidence/CP02/**`.

All within the three authorized P6 namespaces; no shared-path modification; `evidence/CP01/` preserved untouched.
