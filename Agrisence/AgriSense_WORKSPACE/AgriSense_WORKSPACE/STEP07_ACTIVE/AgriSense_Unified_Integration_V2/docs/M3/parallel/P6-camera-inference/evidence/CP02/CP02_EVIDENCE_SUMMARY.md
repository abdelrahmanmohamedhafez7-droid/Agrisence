# P6 CP02 — Protected Upload and Capture Receipt — Evidence Summary

**Checkpoint:** `P6_CP02_PROTECTED_UPLOAD_AND_CAPTURE_RECEIPT` (labeled isolated reusable candidate; Central later adopts)
**Disposition:** `P6_CP01_CORRECTED_CP02_PUBLISHED_PENDING_INDEPENDENT_REVIEW`
**Runtime class:** `ORDINARY_DEVELOPMENT_CONTRACT_TEST_ENV` — Debian 12 x86_64, disposable venv `/tmp/agrisense_p6_cp01_venv` (CPython 3.11.2), `pytest 9.2.0`, `rfc8785 0.1.4`, `jsonschema 4.25.1`, `openapi-spec-validator 0.7.2`, **`Pillow 13.0.0`** (approved decoder), stdlib `sqlite3 3.40.1`.

**Boundaries:** `MERGE_AUTHORIZED=false PRODUCTION_AUTHORIZED=false PHYSICAL_ACTUATION_AUTHORIZED=false SHARED_PATH_MODIFICATION_AUTHORIZED=false COLD_RUNTIME_RECOVERY_AUTHORIZED=false MODEL_RETRAINING_AUTHORIZED=false CP03_IMPLEMENTATION_AUTHORIZED=false`. No CP03 model inference was executed; no physical capture/GPIO; no production services.

---

## Approved decoder provenance (discovered, not invented/repinned)

- `models/cucumber/v1/requirements.txt` → `Pillow==13.0.0`; `models/cucumber/v1/environment.json` → pillow 13.0.0; `requirements-unified.txt` → `Pillow>=12,<14`; base `requirements.txt` has no Pillow pin.
- Installed only in the disposable venv: wheel `pillow-13.0.0-cp311-cp311-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl`, 7140667 bytes, SHA-256 `a625df9a2a5597fa5e5266e01aefc82604bb85d291e3547981e863560d75da6c`; `--no-deps`.
- `decoder_identity()` reports package Pillow, version 13.0.0, `libjpeg_turbo=true`, `jpg=true`, `expected_pinned_version=13.0.0`, `pinned_version_match=true`. Details in `06_DECODER_PROVENANCE.txt`.

**Fixtures:** all JPEGs are `GENERATED_DETERMINISTIC_TEST_INPUT` synthesized with the approved decoder — NOT physical captures.

## Executable acceptance result (frozen subject)

- Subject frozen in `01_FROZEN_SUBJECT.tsv` (18 files: 9 scripts + 9 test/support) BEFORE the final acceptance run; verified unchanged after (0 files changed).
- Command (cwd = ACTIVE_ROOT): `PYTHONDONTWRITEBYTECODE=1 /tmp/agrisense_p6_cp01_venv/bin/python -m pytest tests/parallel/p6_camera_inference -q -p no:cacheprovider --junitxml=…/03_ACCEPTANCE_JUNIT.xml`
- Result: **149 passed, 0 failed, 0 skipped, 0 errors** (JUnit `tests=149 failures=0 errors=0 skipped=0`); collection in `03_COLLECTION.txt`; output in `03_ACCEPTANCE_STDOUT.txt`; runtime/commands in `02_RUNTIME_AND_COMMANDS.txt`; counts/unrun in `07_COUNTS_AND_UNRUN.txt`.
- F01 accepted frozen suites re-run on the same interpreter: **601 passed** (`04_F01_ACCEPTED_SUITES_RECHECK.txt`); `iot/f01_contracts.py` SHA-256 unchanged `2798037d7aad…`.
- Existing F04 camera-node suite: 9 passed, 1 skipped (no mosquitto source tree) — `04_F04_CAMERA_NODE_STDOUT.txt`; skip preserved and not counted as pass.

### Test breakdown by file

| File | Tests | Group |
|---|---|---|
| `test_p6_cp01_contract_seam.py` | 36 | Corrected CP01 seam (synthetic isolation, in-memory refusal, context gates, causal mutation) |
| `test_p6_cp01_manifest_tool.py` | 8 | P6-R01 manifest rejection controls |
| `test_p6_cp02_real_jpeg_validation.py` | 19 | A (valid op) + C (actual-image negatives) |
| `test_p6_cp02_admission_and_authority.py` | 20 | B (authority rejection) |
| `test_p6_cp02_protected_storage.py` | 12 | D (protected storage, race, symlink escape) |
| `test_p6_cp02_idempotence_and_durability.py` | 14 | E (idempotence/restart/crash) + F (evidence boundaries) |
| `test_p6_cp02_discriminator_and_mutants.py` | 10 | G (discriminator + disposable causal mutants M1a, M1b, M2, M3, M4) |
| `test_p6_cp02_proposal_surfaces.py` | 4 | retention + P7 proposal-only surfaces |

---

## GROUP A — valid operational acceptance

- `test_group_a_valid_jpeg_full_decode_accepted`: real 320×240 JPEG fully decoded (Pillow 13.0.0): `OK`, `detected_format=JPEG`, byte_length & sha256 equal actuals.
- `test_group_a_exact_15mib_boundary_jpeg_validates_and_decodes`: a **valid JPEG padded deterministically with COM segments to exactly 15,728,640 bytes** is accepted and fully decoded (width 320, height 240). Exact-boundary feasibility confirmed; the service cap is distinct from JPEG validity (documented).
- `test_group_a_cap_plus_one_rejected_on_actual_raw_bytes`: 15,728,641-byte valid JPEG → `RAW_BYTES_OVER_LIMIT`.
- `test_group_a_oversize_stream_is_not_read_beyond_cap`: `read_bounded` stops at cap (no unbounded buffering).
- `test_group_a_valid_96px_min_side_accepted`: 96×96 accepted (P4 proposed 96 px min-side preserved as proposal).

## GROUP B — authority / admission rejection

Missing context (`NO_TRUSTED_ADMISSION_CONTEXT`), unset authority (`MISSING_AUTHORITY_SOURCE`), revoked/inactive lease, expired capture/auth/lease/context at trusted UTC, job mismatch, unsupported protocol/image-contract version, node/boot/binding/session/capture mismatches, cross-scope isolation, non-canonical scope, unknown crop, caller-timestamp-cannot-override-expiry, v1 metadata cannot bypass the 15 MiB operational cap (`RAW_BYTES_OVER_LIMIT`), v2 metadata cap rejected by frozen F01 (`CONTRACT_REJECTED`), non-`image/jpeg` media rejected at contract, wrong kind rejected, no silent protocol downgrade (`CONTRACT_REJECTED`). 20 tests.

## GROUP C — actual-image rejection (real decoder required)

PNG relabeled (raw `NOT_JPEG_SIGNATURE`; wrapped `NOT_JPEG_DETECTED`/`UNDECODABLE_IMAGE`), garbage SOI–EOI (`UNDECODABLE_IMAGE`), missing EOI (`JPEG_MISSING_EOI`), broken entropy stream (`DECODE_FAILED`), header-only no scan (`DECODE_FAILED`), decompression-bomb SOF dims (`DECOMPRESSION_BOMB`), 4500×4500 pixel limit (`PIXEL_LIMIT_EXCEEDED`, rejected before decode), 95×95 min-side (`MIN_SIDE_TOO_SMALL`), length/digest claim mismatch, empty/non-JPEG signature, trailing garbage after EOI (`JPEG_MISSING_EOI`), default `LOAD_TRUNCATED_IMAGES` false.

**Documented decoder boundary (OPEN, not a pass):** libjpeg tolerates a scan truncated mid-stream if a syntactically valid EOI (`FFD9`) is re-appended — Pillow 13.0.0 decodes it silently (pixel fill). Detecting this would require re-encoding, which CP02 must not do under the same digest; recorded as an OPEN decoder boundary rather than claimed as rejected. Truncation without EOI is rejected (`JPEG_MISSING_EOI`).

## GROUP D — protected storage

Private root 0700 (owner-checked), objects 0600, `objects/<tenant>/<farm>/<plot>/<crop>/<sha[:2]>/<sha>.jpg`, server-controlled naming (no caller path), `dir_fd` + `O_NOFOLLOW` + `O_DIRECTORY` confined traversal (not just string sanitization or a single `resolve()`), no traversal/symlink escape (`UNSAFE_PATH_COMPONENT`, `SYMLINK_OR_NONDIR_ESCAPE`, `SYMLINK_ESCAPE`), cross-scope isolation, corrupt existing object never silently overwritten (`CORRUPT_EXISTING_OBJECT`), missing object explicit (`MISSING_OBJECT`), corrupt stored bytes (`CORRUPT_STORED_BYTES`), receipt metadata separate from byte objects, concurrent identical puts race control (4 threads) no corruption, conservative read-only orphan scan. 12 tests.

## GROUP E — idempotence, restart, crash consistency (cases A–E)

- Identical retry → same `receipt_id` and `receipt_time_utc`, `idempotent=True`, no duplicate row.
- Conflicting content for same capture → `CAPTURE_CONFLICT`, `conflict_recorded=True`, scoped audit row (`receipt_conflicts`), other scope sees zero; original receipt/bytes unchanged.
- Restart (reopen stores from same private root) → receipt rediscovered, retry idempotent, bytes verified.
- **Crash A** (bytes published, receipt not committed): no durable receipt; orphan candidate listed (never deleted); healthy retry commits.
- **Crash B** (before byte publication): nothing durable; retry succeeds.
- **Crash C** (lost response after durable commit): receipt durable; retry idempotent with same receipt.
- **Crash D** (stored bytes corrupted after commit): explicit failure, never false success.
- **Crash E** (stored bytes missing after receipt): explicit `MISSING_OBJECT`; retry only accepted after bytes republished and verified.
- Concurrent identical ingests (5 threads): single receipt row.
- Database row alone (forged committed row with nonexistent bytes): explicit failure; never accepted from the row alone.
- **No power-loss qualification is claimed** from these process-restart/failpoint tests.

## GROUP F — evidence boundaries

Receipt stops at `DURABLE_UPLOAD_RECEIPT`; `inference_state="NOT_STARTED"`; handoff `classification="PROPOSED_NOT_EXECUTED"`, no labels/confidence/predictions; CP03 handoff seam (`p6-cp03-handoff/1.0`) carries capture_id, receipt_id, protected object key, content sha256, crop scope, `expected_model_version` from `model_registry` active versions, job binding and `requires_worker_revalidation` (worker must revalidate provenance); tier never `INFERENCE_JOB_COMPLETION`; scoped read refuses cross-scope (`CROSS_SCOPE_READ_REFUSED`).

## GROUP G — discriminator and disposable causal mutants

- Discriminator reproduces the original CP01 synthetic non-JPEG bypass and the in-memory receipt bypass on the preserved historical snapshot; the corrected seam cannot leave the synthetic tier (`SYNTHETIC_BYTE_INSPECTION_ONLY`), has no operational escalation helper, and refuses in-memory records (`IN_MEMORY_RECORD_NOT_DURABLE`); the operational path rejects the same non-JPEG bytes (`NOT_JPEG_SIGNATURE`).
- Disposable causal mutants (loaded only from pytest `tmp_path`, never published, genuine source unmodified): M1a remove EOI-position gate (trailing bytes accepted by mutant), M1b lazy open instead of full decode (corrupt stream accepted by mutant), M2 remove validator raw cap (over-cap JPEG accepted by mutant; service still fails closed at independent cap), M3 treat all existing rows idempotent (mutant returns IDEMPOTENT for conflicting content), M4 remove capture-expiry gate (mutant admits expired capture). Each exercises its own intended invariant.

## Proposal-only surfaces

- Retention: `p6_retention_proposal.py` — `PROPOSED_NOT_IMPLEMENTED_NOT_AUTHORIZED`; `retention_execution_is_not_available()` refuses; orphan scan report-only.
- P7 durable-receipt event: `p6_p7_event_proposal.py` — `PROPOSED_NOT_EMITTED_NOT_DELIVERED`, `G03.IMAGE_UPLOAD.DURABLE_RECEIPT`, `delivery_claimed=physical_actuation_claimed=yellow_led_claimed=False`; requires a durable receipt; never inference completion. No physical yellow LED, no event-delivery claim.

## Coverage (T01–T13 at this checkpoint)

No full PASS is claimed on metadata/synthetic-only evidence. T01 valid capture+real JPEG (A), T02 scope/device/crop/job/version rejection (A/B), T03 exact boundary on actual bytes (A), T04 MIME/magic/decode/truncation/hash (C), T05 traversal/symlink/unauthorized read (D), T06 duplicate/conflicting bytes (E), T07 durable restart (E), T09 partly (file-level caps; abstention/model-missing remain CP03), T10 concurrency/retry dedup at receipt level (E), T11 receipt separate from inference (F), T13 causal mutants (G). **T08 approved real model & provenance** remains `INVENTORIED_ONLY` (CP03, not authorized); **T12 events & independent degraded camera** remains `NOT_COVERED` (CP04/P7 proposal only). CP03 not started.
