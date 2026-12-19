# GC-G03 S02-R1 — final bounded closeout ledger

Entry identity: commit `9a6c3e52f39bb4e548150390000640b4f0dac443`, tree
`ac50db005560555543c5a63bc0e704b857de0bfb`, verified clean before any edit.
Tested code head: commit `5d62588e`, tree `e1687c37` — the tree every control below was run at.
Nothing accepted by CP01 or CP02 was reopened, rewritten or re-interpreted. This document is
additive; the CP02 ledger and checkpoint remain byte-identical (digests in the record).

---

## 1. Actual canonical A06 — **BLOCKED, reported, not fabricated**

Central required exactly two selectors, executed in the authorized qualified runtime:

```
tests/test_f03_cp03_entry.py::test_A06_runtime_identity_is_the_qualified_one
tests/test_f04_d40_a06_binding.py
```

Both were run, unmodified and un-substituted, and both were recorded verbatim in
`A6_G03_RECONCILIATION_S02R1.json → canonical_a06` (with the JUnit XML beside it under
`junit_s02r1/canonical_*.xml`). They do **not** produce the required "10 passed, zero
failures/errors/skips":

| selector | tests | failures | result |
|---|---|---|---|
| `f03_cp03_entry::test_A06_runtime_identity_is_the_qualified_one` | 1 | 1 | `ModuleNotFoundError: No module named 'paho'` |
| `f04_d40_a06_binding` | 9 | 4 | `ModuleNotFoundError: No module named 'paho'` (4 cases) |
| **selection total** | **10** | **5** | **required bar unmet** |

`require_execution()` in `tests/f04_a06_binding.py` demands
`/home/user/p1s17-runtime/python312/bin/python3.12`; `verify_live()` additionally demands the
live `_ssl`/`_sqlite3`/`zlib`/paho paths, `/proc/self/maps` native libraries, paho 2.1.0 and the
broker/plugin digests, then a full 866-file tree fingerprint.

### The exact blocker

* **The qualified runtime is absent from this sandbox.** `/home/user/p1s17-runtime` and
  `/home/user/p1s17-broker` do not exist (re-measured at closeout: `qualified_runtime_present:
  false`, `qualified_broker_present: false`).
* **The P1 export is a receipt set, not a runtime.** `docs/…/g01/s17-cp00/p1-runtime-export/`
  holds 868 files / 8.2 MB of stage records (`export-verification.json`, `campaign-summary.json`,
  `target.json`, `stages/C01..C13(.attempt).json`) with `target_bytes=220` and no payload.
  `export-verification.json` reports `FULL_COLD_RUNTIME_QUALIFIED` for run
  `r7-export-20261218T202442Z-dbc8b4a7` — a *record* that the runtime was once qualified, not the
  runtime.
* **The exporter is not in the repository.** Commit `f2b79f45…` (tree `00bfa908…`) contains no
  C01–C13 exporter; the cold-build wrapper
  `docs/…/cp01-a/commands/run-runtime-build.sh` and `scripts/f02_b3_2_runtime/runtime.sh
  --build` are present, but the scripted export stages they would feed are not.
* **This sandbox cannot cold-rebuild it.** No `apt` (`deb.debian.org` unreachable, curl 52);
  `meson`, `ninja`, `pkg-config` absent; the build also needs `gcc make curl tar sha256sum`, the
  `libffi/libX11/libXext/liblzma` SONAMEs, CPython 3.12.12, glvnd 1.6.0, xorgproto-2022.1 and
  `paho-mqtt` 2.1.0 (the archive paths are reachable, the toolchain is not).
* **The P1 recovery/rebinding procedure is available but not authorized for this closeout**, so
  it was not used (`recovery_procedure_authorized: false`).
* **Installing `paho` into the CP02 runtime is not an option**: the CP02 runtime is the accepted
  infrastructure runtime, and the standing instruction is not to modify it to install model or
  test dependencies. Doing so would also leave the `python312` identity check failing.

**Consequence, stated plainly:** `CANONICAL_A06_UNCLAIMED_QUALIFIED_RUNTIME_ABSENT`.
`native_evidence_produced: false`, `substituted: false`, `weakened: false`. No local G03 suite is
promoted into native A06 evidence, and the canonical claim stays unclaimed pending the qualified
runtime.

---

## 2. Actual A6 reconciliation — one shared campaign ledger

The CP02 report reconciled **local observer names**: G03 fired its own callback and counted the
callbacks. That is a log line, not an observation. `services/g03/a6_campaign.py` now reconciles
the accepted mechanism's real population.

One `ManagedSqliteOpener` is constructed for the campaign and injected into the lifecycle, so
every authoritative open lands in the same population:

* **reconciled class (G03's own store):** `g03-state-write`, `g03-state-read`;
* **delegated class:** `g03-g02-camera-request-read` (G02's scheduler store, read `query_only`)
  and `g01-admission-ordering` (the G01 authority store, opened by
  `binding_ordering_guard` for each protected effect);
* **not an open at all:** `g03-protected-object-{write,read,scan}` — the protected byte store. Its
  operations are visible in the observer trace and recorded in the report, and they are
  deliberately absent from the reconciled population.

The population is **declared before execution** and sealed with the instrumentation's MAC; the
verdict is `qualify_campaign`'s over the ledger's own observations, attestations, failure records
and stage failures.

Observed result (`a6_campaign` in `A6_G03_RECONCILIATION_S02R1.json`):

| fact | value |
|---|---|
| declared opens | `36` (`G03_CAMPAIGN_OPENS`, declared before the run) |
| observed opens / roots / children | `36` / `36` / `0` |
| attestations | `36` |
| failure records | `0` |
| stage failures | `0` |
| declared operations / observed operations | `4` / `4` |
| undeclared observed operations | none |
| byte-store operations in the SQLite population | none (`byte_store_counted_as_sqlite_open: false`) |
| guard | held, read ok, released; `authority.sqlite3`; `wait_seconds=0.0003` |
| verdict | **ok**, no errors |

Stages: `install → ingest → worker-pass → project → byte-store-scan → status → ordering-guard`.

Two of the five controls are negative on purpose, because a reconciliation that cannot fail is not
one:

* declaring a byte-store operation as an expected open yields `population_loss` (the census
  refuses to treat a file scan as a database open);
* under-declaring the real population yields `population_conservation` (the reconciler refuses to
  round a short declaration up to a pass), while the same ledger passes when the declaration
  matches what happened;
* an operation id that is not declared cannot open the store at all (`UNDECLARED_OPERATION`), and
  the refused attempt adds no observation.

---

## 3. Final lifecycle closure — the three bounded corrections

### (A) Recovery is wired into the worker lifecycle

`CameraLifecycle.worker_pass(worker_id=, limit=, lease_s=, recover=, expired=)` is the operational
entry point: it runs the `recover_missing_inference_jobs` mechanism, then lease-expiry recovery,
then the claims, and returns what it did (`recovered_jobs`, `recovered_leases`, `outcomes`,
`published`). `drain` remains as the claim-only wrapper for callers that want exactly that.

Control: `test_the_worker_recovers_a_job_after_a_death_and_publishes_it_once`. A real child process
ingests (receipt committed, inference job durable), then `os._exit(9)` after the receipt. The
parent does **not** call the missing-job helper; it calls `worker_pass` on a fresh lifecycle. One
job is recovered with its original durable identity (`infjob-…`), exactly one result is published,
`store.jobs()` returns exactly that one job afterwards, and a second pass recovers nothing and
publishes nothing — one durable inference identity, one publication, no duplicate.

### (B) The lease deadline is verified *inside* the publication transaction

`G03Store.complete` / `_settle_retryable` take `now=` and derive the transactional moment as
`max(sampled_now, now())` **after** `BEGIN IMMEDIATE` acquires the write lock, so every deadline,
lease and fence check in `_assert_current` runs against post-wait time. A timestamp sampled before
waiting for a lock cannot authorize a completion after expiry.

Control: `test_a_completion_delayed_past_its_lease_cannot_publish` holds the store's write lock in
another connection, samples completion before the wait, delays past the lease, then attempts the
completion: it is refused (`FENCED_OUT`), no result exists, and the job is still claimable — after
which `recover_expired` hands the same job to a replacement claim which publishes normally. The
matching control `test_the_pre_wait_sample_alone_would_have_authorized_the_same_completion`
performs the same completion without `now=` and shows it publishing, with its `published_at_utc`
inside the sampled window — i.e. the difference between the two controls *is* the fix.

### (C) The projection stays internal, read-only, and scope-authoritative

`ConsumerProjection` remains internal (import-boundary control over `services|agrisense|iot|scripts`
and the package `__init__`). `project_for(capture_id=, actor=, authority=, permission=,
farm=, plot=)` refuses:

* `AUTHORITY_NOT_HELD` when no actor/authority is presented, or when the principal lacks the
  permission at the capture's scope (G01's `AuthorizationDenied` is translated into this
  boundary's vocabulary, with G01's reason retained);
* `NO_TRUSTED_ADMISSION` when the capture is unknown — there is no oracle to authorize against;
* `SCOPE_MISMATCH` when the caller names a different farm/plot than the capture was admitted
  under, and when the capture carries no scope at all (deny by default, never allocation-wide).

Controls: a capture id alone is an address, not an authorization (`SCOPE_MISMATCH`); an anonymous
caller is refused (`AUTHORITY_NOT_HELD`); an outsider **Owner of another farm** is refused
(`AUTHORITY_NOT_HELD`, reason names `farm-a`); an unknown capture is refused
(`NO_TRUSTED_ADMISSION`); the authorized caller gets exactly the read-only projection with
`capture_id_treated_as_authorization: false`, `authority_revalidated: true`.

Finding, recorded because the controls found it rather than a reviewer: `store.capture()` returns a
*reference* to the receipt, not its identity fields, so the first version of `project_for`
enforced a scope that was always `None` and projected an empty receipt section. The projection now
reads the full receipt and takes its scope from durable state, refusing when there is none.

---

## 4. Preservation and qualification

* **Changed controls only:** `g03_s02r1_lifecycle` 7, `g03_s02r1_a6` 5,
  `g03_s02r1_projection` 8, `g03_s02r1_durability` 10, `g02_s02r1_camera_handoff` 18,
  `g02_s02r1_scheduler_store` 17 — **65 tests, 0 failures, 0 errors** (JUnit under
  `junit_s02r1/`).
* **Full G03 suite:** `tests/g03` **116 passed** at the tested head (61 CP01 conserved + 45 S02 +
  5 S02-R1 A6 + 5 S02-R1 lifecycle … the exact split is in the JUnit above; the point is that the
  104 CP02 tests still all pass and 12 new ones join them).
* **CP02 evidence preserved:** all 12 JUnit artifacts, the A06 CP02 record, the P6 audit, the
  subject manifest, the ledger, the checkpoint and the publication receipt are re-digested before
  and after this run — `preserved_unchanged: true`.
* **Not repeated:** the 1,210-test G02 campaign. Only the two directly affected G02 suites ran.
* **Unclaimed, deliberately:** model qualification (`model_qualification_claimed: false`),
  physical capture (`physical_capture_claimed: false`, `PHYSICAL_ENABLEMENT=FALSE`), and the
  canonical A06 selection above.

## 4a. One intermittent control failure, recorded rather than smoothed over

A full-suite run at the tested head reported 115 passed / 1 failed:
`test_two_processes_uploading_identical_bytes_produce_one_receipt_and_one_job`. The failure text
was not captured, so the cause is **unclaimed**. Fourteen subsequent executions of that control —
isolated, inside the full suite, and under concurrent load — passed. Nothing was changed to make it
pass, and no evidence file was rewritten: the 1-in-N observation is recorded so that a later
reviewer inherits the fact rather than a clean number.

## 5. Standing status

```
G01_ACCEPTED=TRUE
G02_ACCEPTED=TRUE_BOUNDED
G03_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW
G04_STARTED=FALSE
```

No acceptance is claimed here. This closeout returns to Central at the G03 acceptance boundary
with one unmet requirement — the actual canonical A06 — and its exact blocker.
