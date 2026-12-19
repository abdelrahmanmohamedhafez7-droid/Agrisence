# GC-G03-S02 — Integrated Lifecycle Closure and Native Qualification — ledger

Lane `arena/92fe256e-agrisense`, branched from `ENTRY_HEAD=63d9131c0da794cb198d5c8234ae0ff3254b66ee`
(`ENTRY_TREE=4b1e1e8a21708709d3d7b39bc0e2bb2831a594a5`), which is CP01's published head.

Standing tokens unchanged by this section: `G01_ACCEPTED=TRUE`, `G02_ACCEPTED=TRUE_BOUNDED`,
`G03_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW`, `G04_STARTED=FALSE`, `TERM1_ACCEPTED=FALSE`,
`GATE_SW_ACCEPTED=FALSE`, `GATE_FULL_ACCEPTED=FALSE`, `PHYSICAL_ENABLEMENT=FALSE`.
Nothing here is a claim of acceptance. It is a claim about what ran and what it produced.

**CP01 conservation.** The 78 published controls are conserved as 61 `tests/g03` controls
(unchanged in count) plus the 17 `tests/g02/test_g02_store.py` contract controls that CP01 also
ran. Three CP01 controls were *re-expressed* rather than deleted, because each made a claim about
a machine rather than about the code: `…reports_its_runtime_capability_honestly` (previously
"the runtime is absent"), `…never_opens_sqlite_outside_the_managed_opener` (previously "exactly
two callers"), and `…never_fabricates_a_prediction` (now accepts a real approved execution).
CP01's evidence files are byte-identical: `A06_NATIVE_QUALIFICATION.json` still hashes to
`cc52e28e5c2471f424ebeac9d02efaaf5f091f67aa571f819da4eb43c6302861`, `P6_AUDIT.json` and
`SUBJECT_MANIFEST.json` show no diff against `63d9131c`.

---

## CP02.0 — origin re-query, discrepancy vs failed publication, recovery, runtime inventory

| Requirement | Observation (authenticated `git ls-remote`, `git fetch`) | Verdict |
| --- | --- | --- |
| Re-query the authenticated origin | lane head at origin was `63d9131c` = `ENTRY_HEAD` | corresponds |
| Distinguish observation discrepancy from failed publication | Nothing published by this section was missing; no ref was rewritten. The earlier "seven commits behind `6ea326ed`" reading was the legacy `…-agrisence` branch, not a failed publication | not a publication failure |
| Fast-forward-only recovery, stop on divergence | local base `63d9131c` is an ancestor of the work; every push in this section is a fast-forward. No force push, no divergence to stop on | satisfied |
| Protected refs unmodified | `main d80f903eb4d9…`, `parallel/central-integration 41db190a…`, `parallel/p1-runtime-recovery ad830a79…`; local pins `refs/g03/p6-pin d14cd7a4…`, `refs/g03/p7-pin dbad70eb…` | unchanged |
| G01/G02 acceptance records preserved | `git diff 63d9131c..HEAD -- evidence/g01 evidence/g02 evidence/cp0*` is empty. `g01/central_acceptance/frozen_to_published_delta.json` `582a4f4f…`, `g02/central_acceptance/G02_FINAL_ACCEPTANCE.md` `1d12f178…`, `g01/PUBLICATION_RECEIPT.md` `9d8fece7…` | preserved |
| Runtime inventory; no accepted runtime modified; recovery mechanism used as authorized | The CP01 runtime was **gone and was not recovered**. A fresh runtime was built at `/home/user/g03-runtime/venv` from the frozen `requirements-contract-tests.txt` pins plus the heavy-layer install procedure (CPython 3.11.2, torch 2.11.0+cu130 cuda=False, torchvision 0.26.0, ultralytics 8.4.192, cv2 5.1.0, numpy 2.1.3, Pillow 13.0.0, pytest 9.2.0, SQLite 3.40.1). The authorized P1 recovery ref (`parallel/p1-runtime-recovery @ ad830a79`) was consulted for its recovered host prerequisites, not substituted for a runtime. No accepted runtime file was modified, and this record does **not** claim to be that runtime — which is why `qualified_by_pin=false` is carried | recorded honestly |

## CP02.1 — the authority boundary: exclude the writer, not just the database

Central's finding: a transaction on `g03.sqlite3` does not exclude writers to the separate G01
authority store, so authorization could be read, an effect authorized, and a revocation committed
in between. The fix holds **G01's own accepted writer exclusion**
(`services/g01/device_authority.binding_ordering_guard`: allocation admission then
`BEGIN IMMEDIATE`) across the final authorization read and the protected commit — for the capture
receipt **and** for result publication — and revalidates the complete durable request on that
excluded connection.

| Requirement | Evidence | Verdict |
| --- | --- | --- |
| Hold authoritative exclusion from final read through protected commit | `services/g03/exclusion.py`; `ingest()` records `revalidations>=2`, `effects_committed=1`, events `acquired, final-authorization-read, receipt-committed, released`; the interval is snapshotted **after** release (a claim of being held must not outlive the hold) | implemented, controlled |
| Revalidate the complete durable G02 request + scope/resource/lease/expiry correspondence | `admission.admit(..., connection=_excluded)` routes to `G01Authority.revalidate` on the excluded connection; the G02 side is read `query_only` through `ManagedSqliteOpener` | implemented |
| Execution-time authorization for inference, revalidated before publication | `g03-inference-pre-execution` interval, then `_publish()` under `g03-inference-publication`; integrity path `g03-inference-integrity` with `require_authority=False` | implemented |
| Protect publication through commit | the result insert commits inside the same excluded interval | implemented |
| Real cross-process causal control: revocation after the final authorization read | `test_a_revocation_after_the_first_read_is_observed_inside_the_guard` — a **real child process** revokes between the first read and the guard; the guard re-reads and refuses `AUTHORITY_REVOKED`; no receipt, no capture row, the written bytes reported as an orphan | proved |
| No protected effects from a revoked or mismatched request | same control plus `test_a_result_cannot_be_republished_after_a_revocation`, `test_a_result_cannot_publish_after_a_revocation` | proved |
| G02 stays read-only owned | `G02RequestSource` uses `query_only` on a managed connection; the projection census shows only `g03-g02-camera-request-read` against G02 | proved |
| No exclusion, no effect | `test_an_unavailable_exclusion_refuses_the_effect_instead_of_proceeding`: a real holder keeps the lock past G03's timeout; the ingest refuses `GUARD_NOT_ACQUIRED` and commits nothing. A busy authority store is now a refusal with a stated cause, not a leaked `sqlite3` error | proved |

## CP02.2 — the existing recovery design completed (no new scheduler)

| Requirement | Evidence | Verdict |
| --- | --- | --- |
| Identical-bytes race → one receipt + one inference identity | `test_two_processes_uploading_identical_bytes_produce_one_receipt_and_one_job`: two children, same `receipt_id`, same `job_id`, `receipts=1`, one job, `results=1`, second drain empty | proved |
| Different-bytes race → original preserved + deterministic conflict | `…different_bytes_preserve_the_first_and_refuse_the_second`: `CAPTURE_CONFLICT`, stored digest = the first upload's, `verify_stored` re-reads the real bytes, conflict audited | proved |
| Death after object, before receipt | `test_a_death_after_writing_the_object_…`: child `os._exit(9)` after `bytes.put`; no row, one orphan object, the retry adopts that same key | proved |
| Death after receipt, before enqueue → exactly one recovered job | `…death_between_the_receipt_and_the_job_recovers_exactly_one_job`: `recover_missing_inference_jobs()` derives the same id `ingest` would have written (asserted independently), is idempotent, and the recovered job publishes once | proved |
| Death during inference | `…death_during_inference_leaves_an_expired_claim…`: orphan attempt visible, nothing published before the deadline, `recover_expired` returns it to `RETRY_PENDING` | proved |
| Expired lease + replacement claimant | same control: replacement publishes exactly one result | proved |
| Stale snapshot must not reset a newly claimed job | `test_a_stale_recovery_snapshot_cannot_reset_a_newly_claimed_job`: the recovery UPDATE is conditioned on state, attempt, fence **and** the deadline; a competitor claims in between; the stale recoverer changes nothing and reports `[]` | proved |
| Stale completion and stale retry settlement both refused | `test_a_dead_attempt_cannot_publish_after_the_job_moved_on`: `FENCED_OUT`/`ALREADY_PUBLISHED`, result digest unchanged, terminal state never reopened | proved |
| Validate state/attempt/fence/worker/lease/current deadline transactionally | `G03Store._assert_current` (fence reported before the generic claim mismatch; deadline last) | implemented |
| Retry exhaustion → visible truthful disposition | `test_retry_exhaustion_…`: lapses three leases, the fourth claim writes `TERMINAL_FAILURE` + `ATTEMPTS_EXHAUSTED` **before** refusing; status reports `failed`/`ATTEMPTS_EXHAUSTED` | proved |
| Exactly-once publication, proven not inferred | `test_publication_happens_exactly_once_across_death_recovery_and_replacement`: one death, a recovery, three competing claimants → one success, `results=1`, digest stable, no orphan attempts. The count is a row count, not a lease inference | proved |

Two real defects were found by these controls rather than by reading the code, and both were
fixed: exhaustion inserted into a result schema that no longer existed (it crashed instead of
reporting), and the exhaustion disposition was written inside a transaction that the refusal
rolled back — after which the claim UPDATE overwrote it with an unhonourable claim.

## CP02.3 — an approved prediction, or an honest refusal

`ApprovedModelRuntime` now executes the pinned package (`models/cucumber/v1/inference.py`) rather
than raising: registry, weights, package manifest and frozen class policy are verified, the exact
stored bytes are scored, and the runtime identity travels with the result.

| Requirement | Evidence | Verdict |
| --- | --- | --- |
| Registry/weights/class-map correspondence | `test_the_pinned_package_manifest_covers_every_artifact_it_claims`: every listed file re-hashed; the registry's `weights_sha256` and `detector_sha256` are among the manifest files; class map equals the registry class set, `frozen_for_reserved_test` | proved |
| No second pipeline, no retrained model | the adapter imports the artifact's own module and restores `sys.path`; no model code in `services/g03` | satisfied |
| Model + version + artifact digests | result carries `model_version`, `package_manifest_sha256 b9c8f8b0…`, `policy_sha256 1e2df3ac…`, `class_map_sha256 cc5a72e3…` | proved |
| Exact stored image-byte correspondence | `prediction.image_sha256` equals the durable object's digest (asserted in the suite and in the qualification: `cd54b389…`), and different bytes give different digests | proved |
| Actual prediction + runtime identity | live: `Healthy 57.25 percent`, `status=accepted`, `release_status=development_only_external_validation_pending`; identity records python/device/packages and its deviations | proved |
| Durable attribution to capture/receipt/job/current claim | `payload.attribution` carries capture, receipt, job, attempt, fencing token, worker, lease | proved |
| No synthetic→operational promotion | `publishable()` refuses a synthetic class for an operational consumer; a synthetic result is stored as `SYNTHETIC_FIXTURE_CONTROL` and cannot present a label | proved |
| Dev-only classification kept | `model_qualification_claimed=false` and `release_status` are asserted in every execution control and in the qualification | proved |
| If artifacts/runtime unrecoverable → UNAVAILABLE, no qualification | `test_an_absent_runtime_produces_unavailability_and_claims_no_qualification`: `UNAVAILABLE_OR_DEGRADED`, no label, no result row, and the **reason is durable** (this was a third real defect: the reason was computed and dropped) | proved |
| Substitution refused, not absorbed | tampered weights refused by manifest correspondence; a reordered class map refused with "disagree" | proved |

## CP02.4 — from local controls to canonical A06 evidence

`services/g03/qualification_cp02.py` writes a **second** record beside CP01's, protocol
`g03-a06-native/2.0`, and references CP01 by path and digest with a statement of its narrower
scope. It never rewrites CP01's record, and it fails the verdict if that record's digest moved.

Executed here (`scripts/g03/run_s02_qualification.py`):

* verdict `A06_NATIVE_QUALIFIED_CP02`, findings `[]`, record sha256 `8e4565d32f46…`;
* 104 required controls green across nine suites (5 CP01 conserved + 4 S02);
* A6 population including the refusal paths: `REQUEST_NOT_FOUND`, `RAW_BYTES_OVER_LIMIT`,
  `AUTHORITY_REVOKED`;
* operation reconciliation: 6 declared / 6 observed / 0 undeclared, `observed_only_in_cp02=[]`,
  `consistent=true`;
* approved package executed in the census: `ACTUAL_APPROVED_MODEL_EXECUTION`, `Healthy 57.25`,
  image digest equal to the stored bytes, `model_qualification_claimed=false`;
* runtime deviations carried, not hidden: the package declares Python `3.13.15`, this runtime is
  `3.11.2`, therefore `qualified_by_pin=false` and the deviation is in the record;
* G02 compatibility suites that CP01 could not host (its recorded reason was an absent `fastapi`)
  now run here: `test_g02_s03_camera_handoff.py` 18 passed, `test_g02_store.py` 17 passed,
  reported separately from G03 controls;
* `P6_AUDIT_CP02.json`: `P6_AUDIT_CLEAN`, both adopted sources match their published digests.

| JUnit (evidence/g03/junit_s02) | prefix | tests | failures+errors |
| --- | --- | --- | --- |
| g03_cp01_admission | `38bd8e75` | 14 | 0 |
| g03_cp01_evidence | `1d1eefff` | 14 | 0 |
| g03_cp01_inference | `73a94c24` | 14 | 0 |
| g03_cp01_p6_audit | `0b6836e1` | 10 | 0 |
| g03_cp01_system | `597cc74f` | 9 | 0 |
| g03_s02_authority_ordering | `88586206` | 7 | 0 |
| g03_s02_durability | `e9b46429` | 10 | 0 |
| g03_s02_model_runtime | `e23c3070` | 9 | 0 |
| g03_s02_projection | `61974dec` | 8 | 0 |
| g03_s02_qualification | `67be1a56` | 9 | 0 |
| g02_s03_camera_handoff (compat) | `1f293800` | 18 | 0 |
| g02_store_contract (compat) | `34149bbe` | 17 | 0 |

## CP02.5 — the read-only consumer projection

`services/g03/projection.py` answers one question — "what happened to this capture?" — with nine
distinguishable stages (`NO_ADMITTED_CAPTURE`, `PENDING_CAPTURE`, `DURABLE_UPLOAD_RECEIPT`,
`INFERENCE_PENDING`, `INFERENCE_RETRY_PENDING`, `RESULT_AVAILABLE`, `INCONCLUSIVE`,
`UNAVAILABLE_OR_DEGRADED`, `TERMINAL_FAILURE`), each with consumer guidance, the receipt, the
claim, the attributed result (model version, image digest, execution class, release status,
`model_qualification_claimed=false`), the durable degraded reason, and P6 manifest correspondence
per audited artifact.

| Requirement | Evidence | Verdict |
| --- | --- | --- |
| Distinguishes pending capture / durable receipt / pending inference / attributed result / inconclusive-degraded-unavailable | `test_the_projection_distinguishes_every_state_of_one_capture`, `…unavailable_capture…`, `…inconclusive_result_is_not_a_label`, `…retry_pending_job…` | proved |
| No mutation of G02 state | the G02 request row digest and the G03 job/result rows are identical before and after projecting; the projection performs only `g03-state-read`, `g03-object-read`, `g03-g02-camera-request-read` under a census | proved |
| P6 manifest correspondence per adopted artifact | reported when an audit is supplied; otherwise reported as `audited=false` with the reason — an unaudited artifact is never presented as corresponding | proved |
| Proposed P7 interfaces kept separate from emission/delivery | `not_emitted_by_this_boundary` lists notification, delivery, physical capture, hardware activation, treatment recommendation; no delivery code exists | satisfied |

## Fingerprints

* tested code HEAD `ad9ba231d74d766a716c8d586f804e334be318ad`, tree `3a73f60693e693ccd31b77f28508f2c7cb7c80be`
  (commits after it touch only evidence and this ledger)
* published content head `1b97c3679f9dedaf24aa02c32eab6c4f8df769c3`, tree `760f2f5602a17147ca8baf3e9d0fbb3ae2ab2121`,
  fast-forward from `63d9131c`; receipt commit published as `fba59165`, tree `5eea637f`, read back
  from origin and identical
* runtime: CPython 3.11.2, Linux x86_64; torch 2.11.0+cu130 (cuda False), torchvision 0.26.0,
  ultralytics 8.4.192, cv2 5.1.0, numpy 2.1.3, Pillow 13.0.0, pytest 9.2.0, SQLite 3.40.1
* model pin: `cucumber-model-v1.0.0`, weights `22b80a15…`, detector `15d4399e…`,
  `release_status=development_only_external_validation_pending`, package environment declares
  Python 3.13.15 (deviation recorded, `qualified_by_pin=false`)
* A06 CP02 record `8e4565d3…`; P6 audit `890a2685…`; subject manifest `1e4b404e…`
  (30 files, 314,044 bytes, `manifest_digest=004c0fe6…`)
* CP01 record unchanged `cc52e28e…`

## Remaining mandatory G03 residuals (exact)

1. Model weight digests are verified through the package manifest and the registry's declared
   values; they have **not** been checked against an independent external publication of those
   weights. The adapter proves internal correspondence, not upstream provenance.
2. The qualification ran on CPython 3.11.2 while the package declares 3.13.15
   (`qualified_by_pin=false`). A run in the declared environment is not available here, and this
   runtime is a rebuild, not the archived CP01 runtime.
3. Acceptance: `G03_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW`. This section claims no acceptance.
4. Event emission, notification delivery and retention are not implemented; the projection states
   that it does not emit them.
5. Physical capture, hardware activation and live sensor profiles remain out of scope
   (`PHYSICAL_ENABLEMENT=FALSE`); the capture here is a client-produced JPEG through the existing
   G02 camera request.
6. The wider 1,210-test G02 campaign was not re-run in this runtime; only the two compatible
   suites CP02 could host were run, and they are reported as compatibility evidence.
