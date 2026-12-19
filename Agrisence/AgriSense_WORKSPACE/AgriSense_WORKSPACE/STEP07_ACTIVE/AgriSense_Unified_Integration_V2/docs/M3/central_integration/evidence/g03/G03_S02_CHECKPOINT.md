# GC-G03-S02 — Integrated Lifecycle Closure and Native Qualification — checkpoint

Lane `arena/92fe256e-agrisense`. Entry `63d9131c` / tree `4b1e1e8a` (CP01 published head).
Published head `fba59165` / tree `5eea637f`, fast-forward only, verified by authenticated
readback. `G03_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW` — this is a submission, not a claim of
acceptance.

## What changed, in one paragraph per section

**CP02.1 — the authority boundary.** Central's finding was exact: a transaction on `g03.sqlite3`
does not exclude writers to the separate G01 store, so authorization could be read, an effect
authorized, and a revocation committed in between. G03 now holds **G01's own accepted writer
exclusion** (`binding_ordering_guard`) across the final authorization read and the protected
commit — for the capture receipt and for result publication — and revalidates the complete
durable request on that excluded connection. A **real second process** revokes authority between
the first read and the guard; the guard observes it and refuses the receipt, leaving no row and
reporting the bytes it had written as an orphan. A **real second process** that tries to revoke
*inside* the interval cannot commit until G03 releases it. If the exclusion cannot be taken, the
effect is refused rather than committed blind.

**CP02.2 — durability, with real deaths.** Ten controls kill real child processes: after the
object is written, between the receipt and the job, and during inference. Surviving store state is
then reconciled. The recovery is the existing design completed, not a new scheduler: the missing
job identity is *derived* from the receipt identity, inserted idempotently, and the recovered job
publishes once. Stale recovery is conditioned on the claim it observed (state, attempt, fence,
deadline) so it can only do nothing. Retry exhaustion writes a visible `TERMINAL_FAILURE` /
`ATTEMPTS_EXHAUSTED` **before** refusing. Exactly-once publication is a counted row, proven across
a death, a recovery and three competing claimants — not inferred from leases.

**CP02.3 — an approved prediction, or an honest refusal.** `ApprovedModelRuntime` executes the
pinned package instead of raising: registry, weights, package manifest and frozen class policy are
verified; the exact stored bytes are scored; the result carries the model version, the package,
policy and class-map digests, the runtime identity with its deviations, attribution to
capture/receipt/job/current claim, and `model_qualification_claimed=false` with the release
classification `development_only_external_validation_pending`. A live run produced
`Healthy 57.25 percent` on bytes whose digest equals the durable object's. Tampered weights and a
reordered class map are refused, not absorbed. With the runtime withheld, the outcome is
`UNAVAILABLE_OR_DEGRADED` with a *durable* reason and no label.

**CP02.4 — from local controls to canonical evidence.** A second A06 record
(`g03-a06-native/2.0`) sits beside CP01's, referencing it by digest and describing its narrower
scope; CP01's record is byte-identical (`cc52e28e…`) and the qualification fails if it moves.
Verdict `A06_NATIVE_QUALIFIED_CP02`, findings `[]`: 104 controls across nine suites, an A6
population that includes the refusal paths, a clean declared/observed/delegated reconciliation,
the approved package executed in the census, and the G02 compatibility suites CP01 could not host
now running (35 tests) and reported separately.

**CP02.5 — the consumer view.** A scoped, read-only projection distinguishes nine states of one
capture, carries the receipt, the claim, the attributed result and its classification, states the
durable degraded reason, reports P6 manifest correspondence only where an audit exists, and lists
what this boundary does not emit. It is censused to read operations only, and the G02 request row
and G03 rows are byte-identical before and after projecting.

## The three defects the controls found (not the reviewer)

1. Retry exhaustion inserted into a result schema that no longer existed: exhaustion **crashed**
   instead of reporting.
2. That exhaustion disposition was written inside a transaction the refusal rolled back, and the
   claim UPDATE then overwrote it with a claim nobody could honour.
3. The unavailable path computed its reason and then dropped it, so an unavailable status reported
   a generic code. The reason is now durable on the job.

## Facts

* Tests: `tests/g03` **104 passed** (61 CP01 conserved + 43 S02); compatibility: 35 passed
  (`test_g02_store.py` 17, `test_g02_s03_camera_handoff.py` 18).
* A06 CP02 record `8e4565d3…`; P6 audit `890a2685…`; subject manifest `1e4b404e…`
  (30 files, 314,044 bytes); CP01 record unchanged `cc52e28e…`.
* Runtime: CPython 3.11.2, torch 2.11.0+cu130 (cuda False), ultralytics 8.4.192, cv2 5.1.0,
  numpy 2.1.3, Pillow 13.0.0, pytest 9.2.0. The package declares Python 3.13.15, so
  `qualified_by_pin=false` and the deviation is recorded rather than hidden.
* Model: `cucumber-model-v1.0.0`, weights `22b80a15…`, detector `15d4399e…`, 6 classes,
  percent confidence, 224×224 classifier / 640 detector.
* Protected refs unchanged: `main d80f903e`, `parallel/central-integration 41db190a`,
  `parallel/p1-runtime-recovery ad830a79`, P6 `d14cd7a4`, P7 `dbad70eb`.
* G01/G02 acceptance evidence: no diff between `63d9131c` and this head.

## Residuals, stated plainly

1. Weight digests are verified against the package manifest and the registry's declared values;
   they are not checked against an independent upstream publication.
2. The archived CP01 runtime was gone and was **not** recovered: a fresh runtime was built from the
   frozen contract pins plus the heavy-layer install procedure. The P1 recovery ref was read for
   host prerequisites only. Nothing accepted was modified — and no claim is made that this is that
   qualified runtime.
3. Event emission, notification delivery and retention are not implemented.
4. Physical capture, hardware activation and live sensor profiles remain out of scope
   (`PHYSICAL_ENABLEMENT=FALSE`).
5. The 1,210-test G02 campaign was not re-run here; only the two compatible suites were run, as
   compatibility evidence.

Full requirement-by-requirement account: `G03_S02_LEDGER.md`. Receipt with digests and readback:
`PUBLICATION_RECEIPT_CP02.json`.
