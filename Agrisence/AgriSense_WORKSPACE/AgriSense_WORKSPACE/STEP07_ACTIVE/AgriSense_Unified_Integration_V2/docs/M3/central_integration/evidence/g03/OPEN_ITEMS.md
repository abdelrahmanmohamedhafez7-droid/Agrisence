# GC-G03-S01 — open items after CP01

Each item is an obligation with a trigger, not a wish. Nothing here is claimed as done.

## 1. Approved-model execution (blocking for any real diagnosis claim)

* **State:** impossible in this runtime. `torch` and `ultralytics` are absent; the registry pin
  `cucumber-model-v1.0.0` resolves but reports `runtime_available=false`. Every operational
  inference therefore ends `UNAVAILABLE_OR_DEGRADED / MODEL_OR_DEPENDENCY_UNAVAILABLE`.
* **Obligation:** run the approved model in a runtime that actually holds it, and record the
  runtime identity of *that* run the way §7 of the checkpoint records this one.
* **Guard already in place:** a synthetic predictor can never publish an operational result
  (`SYNTHETIC_RESULT_NOT_PUBLISHABLE`), so a later run cannot accidentally "pass" on fixtures.
* **Also open:** the pin's `release_status` is `development_only_external_validation_pending`;
  external validation of the cucumber model is not G03's to perform and is not claimed here.

## 2. G02 accepted-suite re-verification

* **State:** the archived P1 runtime (`/home/user/p1s17-runtime/venv`) that hosted the accepted
  1,210-pass campaign is gone. This runtime cannot import `fastapi`, so G02's handler dispatch path
  fails with `HANDLER_ERROR:ModuleNotFoundError`; the affected suites are listed verbatim in
  `A06_NATIVE_QUALIFICATION.json` under `unavailable_g02_suites`.
* **Obligation:** either (a) Central decides the accepted campaign remains the historical evidence
  and G03 preservation is proven by `g02_store_contract` + the in-process controls, or (b) a runtime
  capable of hosting G02's API/handler path is provisioned and the affected suites are re-run there
  as a *new*, separately labelled campaign.
* **Not done, deliberately:** the accepted campaign was not re-run in a foreign runtime.

## 3. Live sensor profile and camera availability

* G03 consumes durable requests; it does not sense. `unavailable sensor-profile capabilities`
  remain unavailable and are not invented. A later slice must state, per profile, what is real.

## 4. Event emission and retention

* G03 emits nothing and deletes nothing. P6's event proposals stay non-emitted/non-delivered and
  its retention behaviour stays dry-run-only. Any delivery or deletion obligation belongs to a later
  slice with its own evidence.

## 5. Slice boundary / next checkpoint (CP02 candidates)

Ordered by dependency, not by preference:

1. crash recovery and idempotency **across processes** with a second concurrent writer (the CP01
   control kills a writer before commit; a concurrent-writer race is not yet exercised);
2. approved-model execution where the runtime exists, with the model-run evidence tier;
3. delivery/receipt propagation back to the G02/P7 consumer boundary — **read-only from G03's side**
   until Central authorizes otherwise;
4. A6 census extension covering the consumer boundary once it exists;
5. G04 work — **not started**, by instruction.

## 6. Reporting obligations

* This checkpoint must be published as a normal fast-forward of the lane branch only; no force
  push, no merge, no protected-ref change.
* Any finding that contradicts this packet must be reported as a correction, not edited away.
