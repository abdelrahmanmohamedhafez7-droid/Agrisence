# P6 CP02-CORRECTIVE — Closure of Central Corrective Requirements P6-R05..R09

**Directive:** 03 — `P6_CP02_CORRECTIVE_CLOSURE` (+ read-only CP03 readiness probe)
**Checkpoint:** `P6_CP02_CORRECTIVE_CLOSURE`
**Disposition:** `P6_CP02_CORRECTIVE_CLOSURE_PUBLISHED_PENDING_REVIEW`
**Entry:** branch `arena/05177125-agrisence` at `3e64ed1d04681d6a2e0fa2792c9ca5a6758182de` (tree `028bb44c58ac208d1b673d8bdf05128e58ad0549`, manifest blob `9ff4662f…` sha256 `da183bf7…`, 60 entries).
**Previous tested candidate:** `c4a80c63fea21d534bed9a0cb115bc8ec90f235f` (tree `854f21e4…`, CP01-corrective + CP02).
**Branch policy:** non-force, ancestry-preserving push to `refs/heads/arena/05177125-agrisence` ONLY. Official `refs/heads/parallel/p6-g03-camera-inference` is NOT advanced (left at base `3649cc69…`). Base `3649cc69…` and previous tested `c4a80c63…` remain ancestors.
**Evidence tiers used:** `ACTUAL_CONTRACT_EXECUTION`, `SYNTHETIC_FIXTURE_CONTROL`, `ACTUAL_ISOLATED_IMPLEMENTATION`. No `QUALIFIED_REAL_MODEL_EXECUTION`, `INTEGRATED_SYSTEM_EXECUTION`, or `PHYSICAL_HARDWARE_EXECUTION` is claimed. No power-loss qualification is claimed (process death + filesystem state only).

Original failures were reproduced on the pre-fix subject and recorded in `02_ORIGINAL_FAILURE_REPRODUCERS.txt`; the post-fix transition on the same inputs is in `03_POST_FIX_TRANSITION.txt`. Entry binding is in `01_ENTRY_BINDING.txt`.

---

## P6-R05 — Receipt identity conservation (CLOSED)

**Defect (pre-fix, reproduced):** `ReceiptStore._commit_or_get_locked()` compared only `bytes_sha256`, `byte_length`, `media_type`, `job_id`, `storage_object_key`, so a retry with the SAME content+job but a DIFFERENT node (`node-b`), boot (`b9`), `binding_revision=2`, `session_id=s-9`, protocol `f01-msg/3.0`, image-contract `f01-msg/3.0` returned `IDEMPOTENT` with the OLD `receipt_id` (`02_ORIGINAL_FAILURE_REPRODUCERS.txt`: `R05_ORIGINAL_REPRODUCED: True`).

**Correction:** ONE comparison policy (`p6_protected_storage.RECEIPT_IDENTITY_FIELDS`, `request_identity()`, `receipt_identity_of()`, `identities_match()`) is enforced on every surface:
- **Pre-check** (`p6_upload_service.ingest`) uses `identities_match(receipt_identity_of(existing), request_identity)` — a mismatch records a scoped conflict audit row carrying `mismatch_field` and returns `CAPTURE_CONFLICT` with `conflict_field`, before any byte publication.
- **Inside the transaction** (`_commit_or_get_locked`) uses the same `identities_match`; a cross-identity retry is `CONFLICT`, never `IDEMPOTENT`. The audit row records the first differing field.
- **Retry result**: an `IDEMPOTENT` commit is re-verified against the request identity; divergence returns `RECEIPT_IDENTITY_MISMATCH` (fail-closed).
- **Authoritative scoped read** (`read_scoped_bytes`) verifies durable status + authority correspondence (`job`, `capture`, `scope`, object key = key(scope, sha), byte length).
- **CP03 handoff** carries `receipt_identity_policy`, `receipt_identity_fields`, `receipt_status` and adds "durable receipt identity" to `requires_worker_revalidation`.

Identity fields (12): `scope, capture_id, job_id, node_id, boot_id, binding_revision, protocol_version, image_contract_version, media_type, byte_length, bytes_sha256, storage_object_key`. Policy version: `p6-receipt-identity/1.0`.

**Non-identity fields (PROPOSED semantics — not invented production semantics):** `lease_id`, `session_id`, `receipt_id`, `receipt_time_utc` are excluded so a **lease renewal** (new `lease_id` for the same job) and a **session reconnect** (new owner-supplied `session_id`) stay idempotent. Recorded as a proposal (`INTERFACE_REGISTER.md` IF-P6-CP02-01 §Lease renewal/reconnect) pending G02/P5/G01 owner contracts, not as an invented production contract.

**Discriminators:** `test_p6_cp02_corrective_receipt_identity.py` (8 tests) — every identity field discriminator (job/node/boot/binding_revision/protocol/image_contract/media_type/byte_length/bytes_sha256/object_key) yields `CONFLICT` naming that field; lease renewal + session reconnect remain `IDEMPOTENT`; race via two connections; the exact original cross-identity reproducer now conflicts; handoff fields; policy order. Disposable mutants M5 (identity comparison removed → defect reproduced) and M9 (txn dedup bypassed → false CONFLICT) in `test_p6_cp02_corrective_mutants.py`.

---

## P6-R06 — Private store root, descendant validation, symlink/sidecar refusal, fd lifecycle (CLOSED)

**Defect (pre-fix, reproduced):** `ProtectedByteStore.__init__` accepted a pre-existing `0755` root and a `0777` root (`02_ORIGINAL_FAILURE_REPRODUCERS.txt`: `R06_ORIGINAL_REPRODUCED: True`, `0777 root accepted: True`).

**Correction:**
- **Root:** pre-existing root must be a real directory (not symlink/non-dir), owned by the process user, mode **exactly 0700**; otherwise `BAD_STORE_PERMISSIONS` / `BAD_STORE_OWNER` / `BAD_STORE_ROOT`. The store **never silently chmods** a caller directory. An absent root is created (incl. missing private ancestors at 0700) and **verified** to be exactly 0700; a post-creation non-0700 result (e.g. hostile umask) fails closed and the created root is removed. Same validation for `ReceiptStore`.
- **Root identity binding:** initialization records `(st_dev, st_ino)`; every traversal re-opens the root with `O_NOFOLLOW|O_DIRECTORY` and verifies the identity (`STORE_ROOT_REPLACED` on a path swap).
- **Descendant directories:** every component traversed is `fstat`-validated after `O_NOFOLLOW|O_DIRECTORY` open — real dir, owner == euid, mode exactly 0700 (`SYMLINK_OR_NONDIR_ESCAPE`, `UNSAFE_DIRECTORY_PERMISSIONS/OWNER/TYPE`).
- **Stored objects:** validated as regular file, owner == euid, mode exactly 0600 (`OBJECT_NOT_REGULAR`, `UNSAFE_OBJECT_OWNER`, `UNSAFE_OBJECT_PERMISSIONS`); symlink objects refused (`SYMLINK_ESCAPE`) via `O_NOFOLLOW` + `ELOOP`.
- **Receipt DB:** created `O_CREAT|O_EXCL|O_NOFOLLOW` at 0600; validated pre- and post-open (symlink `SYMLINK_RECEIPT_DB`, non-regular, owner, mode exactly 0600); `(st_dev, st_ino)` bound and re-verified (`RECEIPT_DB_REPLACED`); concurrent multi-process first-open of the DB is a validated race (not an error).
- **Sidecars:** `-journal`, `-wal`, `-shm` are validated BEFORE SQLite opens the DB and again on every commit — symlink `SYMLINK_RECEIPT_SIDECAR`, non-regular `UNSAFE_RECEIPT_SIDECAR_TYPE`, owner/mode (`UNSAFE_RECEIPT_SIDECAR_*`).
- **`_open_dir_chain()` fd lifecycle:** returns ONLY the leaf fd; every intermediate fd is closed as soon as the next component opens (success path) and all held fds are closed on any failure path. `find_orphan_objects` uses confined `dir_fd` traversal (no path join / `os.listdir(path)`).

**Tests:** `test_p6_cp02_corrective_storage_hardening.py` (14 tests) — loose roots rejected and not chmodded (0755/0777/0750/0775/0704 + DB), symlink/non-dir root, foreign owner (simulated euid), absent-root private creation, hostile-umask fail-closed, root path-swap identity, unsafe descendant directory, object mode/type, DB + sidecar symlink/dir rejection, DB loose mode/foreign owner, `_open_dir_chain` returns only leaf + closes intermediates on success AND on symlink/missing failure, **bounded fd-leak regression over repeated real ops** (`/proc/self/fd` baseline == after 60×(put+get+orphan scan+lookup+2 negative ops)), read-only confined orphan scan. Disposable mutant M6 (root permission check removed → 0755 accepted).

---

## P6-R07 — Enforced decoder pin and strict decode (CLOSED, including the previously-OPEN malformed case)

**Defect (pre-fix, reproduced):** `pinned_version_match` was recorded in `decoder_identity()` but not enforced; the malformed JPEG (320×240 q75 truncated at len//2 with a re-appended EOI, 916 bytes, sha256 `b923a19d…`) was accepted (`accepted=True reason=OK`, Pillow warnings `[]`) — an OPEN decoder boundary in CP02 (`02_ORIGINAL_FAILURE_REPRODUCERS.txt`: `R07_ORIGINAL_REPRODUCED: True`).

**Decision (permitted by Directive 03):** close the known malformed case with NO new dependency, by probing the approved Pillow 13.0.0 wheel's OWN bundled libjpeg-turbo (`pillow.libs/libjpeg-*.so.62.4.0`, turbo 3.2.0) in an isolated child process and reading the native `jpeg_error_mgr.num_warnings` that Pillow's `JpegDecode.c` discards. This is part of the already-approved, already-installed wheel — no new image dependency, no dependency repin, no re-encoding.

**Correction:**
- **Enforced pin:** `decoder_identity()` sets `approved: True` only when Pillow == exactly `13.0.0` AND real `jpg` (6.2) + `libjpeg_turbo` (3.2.0) capability is present; `inspect_jpeg_bytes` runs the gate FIRST and returns `DECODER_NOT_APPROVED` (no durable receipt) otherwise. Missing package (`DECODER_PACKAGE_UNAVAILABLE`) also fails closed.
- **Strict settings:** `LOAD_TRUNCATED_IMAGES` forced `False` for the guarded decode and the prior global state restored in `finally`; `Image.MAX_IMAGE_PIXELS` restored; all warnings captured (`catch_warnings(record=True)` + `simplefilter("always")`), bombs still raised; any non-bomb decoder warning → `DECODER_WARNING`.
- **Strict native warning probe:** `p6_jpeg_strict_probe.py` (isolated `python -I` child; `error_exit` replaced with an `os._exit(97)` callback; struct offsets verified against libjpeg-turbo 3.2.0 headers: `sizeof(jpeg_decompress_struct)=632`, `sizeof(jpeg_error_mgr)=168`, `num_warnings` offset 128). Library located via `/proc/self/maps` (exact library Pillow mapped) with a `pillow.libs` fallback. Strictly fail-closed: library not found → `STRICT_NATIVE_PROBE_UNAVAILABLE`; child crash/timeout/malformed output → `DECODER_STRICT_PROBE_FAILED`; any `num_warnings > 0` → `JPEG_DECODER_WARNINGS`.
- **Preserved exact reproducer (now rejected):** 916-byte fixture → `accepted=False reason=JPEG_DECODER_WARNINGS`, `strict_probe.warnings=1`, detail "Corrupt JPEG data: premature end of data segment". A second independent warning class (extraneous bytes before EOI) is also rejected.
- **Preserved positives:** exact 15,728,640-byte COM-padded valid JPEG still `accepted=True`, `warning=0`; valid encoding variants (q70/q75/q80/q95, grayscale, progressive, subsampling 0/1/2, optimized, 96×96) all accepted with zero native warnings.

**Tests:** `test_p6_cp02_corrective_decoder_gate.py` (15 tests) — identity reports enforced approval; unapproved-version pin → `DECODER_NOT_APPROVED`; missing package (subprocess with PIL blocked) → `DECODER_NOT_APPROVED`; truncated-recovery forced off + global state restored (both directions); guarded decode spy confirms `LOAD_TRUNCATED_IMAGES=False` during the call; exact malformed reproducer rejected with native warning; service rejects malformed reproducer with no receipt; extraneous-bytes warning case; exact boundary positive; encoding variants; libjpeg discovery; unavailable/crash/timeout probe → fail closed; isolated child reproduces OK vs WARNING. Disposable mutant M7 (decoder gate removed → unapproved pin accepted).

**Library provenance:** `05_DECODER_PROVENANCE_D03.txt` (wheel's bundled `libjpeg-6dc8d115.so.62.4.0`, sha256 `cc04bc42…`, turbo 3.2.0; probe results table).

---

## P6-R08 — Authoritative scope/read authorization and commit-boundary revalidation (CLOSED)

**Defect (pre-fix, reproduced):** `read_scoped_bytes(requested_scope, receipt)` accepted a caller-supplied scope + a caller-built `CommittedReceipt`; a forged `CommittedReceipt(receipt_id="rcpt-FORGED", …)` authorized a read and returned the 1828 original bytes (`02_ORIGINAL_FAILURE_REPRODUCERS.txt`: `R08_FORGED_REPRODUCED: True`).

**Correction:**
- **Authority fixture:** `p6_capture_admission.OwnerCaptureAuthorityFixture` holds authoritative records — `DeviceEnrollment`, `CaptureRecord`, `LeaseRecord` (with `superseded_by` for lease renewal) — and `verify()` compares the admission against the authority's own records (deployment, enrollment, capture scope/job/versions/expiry, effective lease chain, independent `CaptureBinding`). `check_admission(..., authority=...)` refuses `NO_TRUSTED_AUTHORITY` when no authority is supplied; a non-empty `authority_source` string is never treated as proof (`UNREGISTERED_AUTHORITY`). A self-consistent admission dataclass alone is not authorization.
- **Read API:** `read_scoped_bytes(*, admission, receipt_id=None, capture_id=None, authority=None)` — there is NO caller-supplied scope and NO receipt object parameter (the pre-fix signature is gone; passing `(scope, receipt)` raises `TypeError`). Steps: bounded-ref validation (`INVALID_READ_REF`), owner-authority authorization via `check_read_authorization()` (scope comes from the authority's capture record, never the caller), ref/capture correspondence (`READ_REF_MISMATCH`), receipt lookup in the trusted `ReceiptStore` by ref (`RECEIPT_NOT_FOUND`), and verification of durable status, scope/job/capture correspondence (`RECEIPT_NOT_DURABLE`, `RECEIPT_AUTHORITY_MISMATCH`), object key == key(scope, sha) (`RECEIPT_OBJECT_KEY_MISMATCH`), stored bytes digest/length (`CORRUPT_STORED_BYTES`, `MISSING_OBJECT`, `RECEIPT_LENGTH_MISMATCH`). Bytes returned only after all checks.
- **Commit-boundary revalidation:** `ReceiptStore.commit_or_get(..., precommit_check=...)` runs the caller's check INSIDE `BEGIN IMMEDIATE` immediately before the INSERT; a refusal raises `ReceiptPrecommitRefused` and rolls the transaction back (no receipt). The service passes `validate_admission_at_commit_boundary(admission, clock, authority)` — so authority that expired/revoked/changed between admission and commit refuses the receipt (`CAPTURE_EXPIRED`, `AUTHORIZATION_REVOKED`, …). `ManualClock.advance()` reproduces expiry-between-admission-and-commit deterministically (no sleeps). IDEMPOTENT retries return the existing row without a new INSERT (boundary check not repeated).

**Tests:** `test_p6_cp02_corrective_authoritative_read.py` (17 tests) — refs required/bounded/validated; forged receipt cannot authorize (no receipt/scope param; forged id → `RECEIPT_NOT_FOUND`); scope derived from authority; negative controls: expiry between admission and commit (`ManualClock`), revocation between admission and commit, no authority, missing admission, expired authority, revoked lease, wrong scope/binding, unregistered authority, device not enrolled, enrollment revoked, missing binding, binding scope mismatch, corrupt/missing bytes, tampered object key/job, receipt length mismatch; commit-boundary runs inside the transaction and only on new commits; authority lease renewal chain; revocation chain. Disposable mutant M8 (authority check bypassed → bytes served without authority).

---

## P6-R09 — Real separate worker processes with deterministic failpoints (CLOSED)

**Defect (pre-fix):** crash-consistency cases A–E were exercised only in-process with injected Python exceptions.

**Correction:** `tests/parallel/p6_camera_inference/p6_cp02_worker.py` (not collected by pytest) is a REAL separate Linux process (`python`, `start_new_session=True`) that performs `ingest` (optionally with a deterministic failpoint) or `verify` (a FRESH process opening the stores from disk and reporting the receipt row, stored-byte digest/length, orphan scan, conflict count, DB row count, and file list). Crash failpoints report over a **pipe** (stdout line, then block on stdin) — the parent waits on `select` and sends `SIGKILL` (real process death, return code `-9`, never an in-process exception or sleep). Concurrency uses a stdin/stdout pipe gate barrier (no timing sleeps).

**Cases (`test_p6_cp02_corrective_process_crash_consistency.py`, 7 tests):**
- **A** crash before receipt commit → fresh process sees bytes present, **no** receipt row (orphan listed); fresh-worker retry commits the receipt.
- **B** crash before byte store → nothing durable (no row, `MISSING_OBJECT`); retry succeeds.
- **C** crash after INSERT before COMMIT → hot SQLite journal rolled back by the fresh process: no receipt row; retry commits.
- **D** crash before response (after durable commit) → durable receipt survives; fresh-worker retry is IDEMPOTENT with the same stable `receipt_id`.
- **E** concurrent conflicting workers (two real processes released by a pipe gate) → exactly one accepted, one `CAPTURE_CONFLICT` with the audit field, one row, one conflict row; verified from a fresh process.
- **F** malformed JPEG rejected in a worker with no durable state; corrupt stored bytes detected by a fresh process; fresh-worker retry never reports success from the row alone.

**Qualification scope:** process death + filesystem state observed by a subsequent process only. **No power-loss claim.**

---

## §7 focused discriminators + disposable mutants

`test_p6_cp02_corrective_mutants.py` (5 tests), each loaded ONLY from pytest `tmp_path`, genuine source never modified, mutants never published:
- **M5** receipt identity comparison removed → cross-identity retry returns `IDEMPOTENT` with the old receipt (R05 defect reproduced).
- **M6** private-root validation removed → `0755` root accepted (R06 defect reproduced).
- **M7** approved-decoder gate removed → unapproved pin accepted (R07 defect reproduced).
- **M8** authoritative read bypassed → bytes served without owner authority (R08 defect reproduced).
- **M9** in-transaction idempotence bypassed → identical retry wrongly `CONFLICT` with a false audit row (R05 regression).

Plus the preserved CP02 mutants M1a/M1b/M2/M3/M4 in `test_p6_cp02_discriminator_and_mutants.py` (M1b now additionally caught by the strict native probe).

---

## Test results (Directive 03)

- **Frozen subject:** `07_FROZEN_SUBJECT_D03.tsv` — 26 executable files (10 scripts + 16 tests/support incl. `p6_cp02_worker.py`), frozen BEFORE acceptance, verified unchanged AFTER.
- **P6 acceptance:** `PYTHONDONTWRITEBYTECODE=1 /tmp/agrisense_p6_cp01_venv/bin/python -m pytest tests/parallel/p6_camera_inference -q -p no:cacheprovider --junitxml=…/08_ACCEPTANCE_JUNIT.xml` → **215 passed, 0 failed, 0 skipped, 0 errors** (JUnit `tests=215 errors=0 failures=0 skipped=0`). Breakdown: 62 seam, 8 manifest, 19 jpeg, 20 admission, 12 storage, 14 idempotence, 10 discriminator, 4 proposal (149 prior) + 8 receipt-identity, 14 storage-hardening, 15 decoder-gate, 17 authoritative-read, 7 process-crash, 5 mutants (66 corrective).
- **F01 accepted frozen suites:** **601 passed** (`09_F01_ACCEPTED_SUITES_RECHECK.txt`; `iot/f01_contracts.py` sha256 `2798037d…` unchanged).
- **Existing F04 camera-node:** **9 passed, 1 skipped** (no mosquitto source tree; skip preserved and not counted as pass) (`09_F04_CAMERA_NODE_STDOUT.txt`).
- **Broad `tests/` collection:** 76 pre-existing `ModuleNotFoundError` collection errors (environment; identical to CP02; not carried as new tests, not run as new tests).
- Runtime: `ORDINARY_DEVELOPMENT_CONTRACT_TEST_ENV` — Debian 12 x86_64, disposable venv `/tmp/agrisense_p6_cp01_venv` (CPython 3.11.2, pytest 9.2.0, rfc8785 0.1.4, jsonschema 4.25.1, Pillow 13.0.0, sqlite3 3.40.1). No global install, no dependency repin, no model execution.

## §8 CP03 readiness probe (read-only; CP03 substantive implementation NOT authorized)

`06_CP03_READINESS_PROBE.txt` — model artifact SHA-256 all match `model_registry.json`/`package_manifest.json` (cucumber `bestmodel.pt` `22b80a15…`, detector `15d4399e…`, tomato `b5c498e2…`; in-tree, not LFS); loader surfaces inventoried (torch `weights_only=True` loaders; `ultralytics` needed for the YOLO detector; crop_models.json forecast pipelines are separate from image classification); CP03 handoff seam present (`p6-cp03-handoff/1.0`). **Readiness gaps:** torch/torchvision/ultralytics/numpy absent in all interpreters (system 3.11.2 and the disposable venv; environment.json pins python 3.13.15 + CUDA torch 2.11.0+cu128 + ultralytics 8.4.192); no CUDA device; CPU-only 2 slots / ~3.9 GiB; no physical JPEG fixtures in tree. **Decision needed before CP03:** approve the model runtime dependency scope + a qualified execution environment (P1-qualified runtime) + CP03 inference-worker authority. **Nothing in CP03 was implemented or executed.**

## Constraints observed

`MERGE_AUTHORIZED=false` (no merge) · `OFFICIAL_REF_ADVANCEMENT_AUTHORIZED=false` (official P6 left at `3649cc69…`) · `SHARED_PATH_MODIFICATION_AUTHORIZED=false` (only the three P6 namespaces written) · `PRODUCTION_AUTHORIZED=false` · `PHYSICAL_ACTUATION_AUTHORIZED=false` · `COLD_RUNTIME_RECOVERY_AUTHORIZED=false` · `DEPENDENCY_REPIN_AUTHORIZED=false` (no new dependency; bundled libjpeg is part of the approved wheel) · `MODEL_RETRAINING_AUTHORIZED=false` · `CP03_SUBSTANTIVE_IMPLEMENTATION_AUTHORIZED=false` (read-only probe only).

No shared-path, other-lane, iot/api/services/scheduler/registry/dependency/CI edits. No `__pycache__`/`.pyc`/sqlite DB/venv committed. No force push; no destructive reset/clean. CP01 + CP02 evidence preserved (`evidence/CP01/**`, `evidence/CP02/**` untouched).
