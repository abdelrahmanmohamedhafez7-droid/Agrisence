# GC-G03 S02-R1 — checkpoint

Entry `9a6c3e52` (tree `ac50db00…`) → tested head `5d62588e` (tree `e1687c37…`). Additive only.

## What changed, in one line each

1. `services/g03/store.py` — the publication transaction re-samples the moment **after** it holds
   the write lock, so a stale pre-wait timestamp cannot authorize an expired completion.
2. `services/g03/lifecycle.py` — the accepted `ManagedSqliteOpener` is threaded through the whole
   lifecycle, and `worker_pass` is the operational recovery entry point (recover, then claim).
3. `services/g03/projection.py` — `project_for` enforces authoritative scope; a capture id is an
   address, never an authorization; the projection reads the real receipt, not a reference to it.
4. `services/g03/a6_campaign.py` — one shared campaign ledger over 36 declared opens, reconciled
   by `qualify_campaign` against the instrumentation's own observations and attestations.
5. `scripts/g03/run_s02r1_reconciliation.py` — the closeout evidence run, including the canonical
   A06 attempt, recorded as an attempt.

## Facts

* Changed controls: **65 passed, 0 failed** — `g03_s02r1_lifecycle` 7, `g03_s02r1_a6` 5,
  `g03_s02r1_projection` 8, `g03_s02r1_durability` 10, `g02_s02r1_camera_handoff` 18,
  `g02_s02r1_scheduler_store` 17.
* `tests/g03` full suite: **116 passed** (the CP02 104 all still green, plus 12 new).
* A6 campaign: 36 declared opens = 36 observed = 36 attested, 4 declared operations, 0 failures,
  0 stage failures, byte-store operations observed but **not** counted as SQLite opens, verdict ok.
* Evidence: `A6_G03_RECONCILIATION_S02R1.json` `4a1a1e5d…`; `P6_AUDIT_S02R1.json` `890a2685…`
  (identical to the CP02 P6 audit — the P6 sources did not move);
  `SUBJECT_MANIFEST_S02R1.json` `95561b6d…` (34 files, 363,093 bytes, digest `371b62a8…`).
* CP01/CP02 evidence re-digested before and after: `preserved_unchanged: true`.
* Runtime: CPython 3.11.2 (development runtime). The package declares 3.13.15, so
  `qualified_by_pin=false` — the same deviation CP02 recorded, not a new one.

## The one unmet requirement

**Actual canonical A06.** Central required exactly
`tests/test_f03_cp03_entry.py::test_A06_runtime_identity_is_the_qualified_one` and
`tests/test_f04_d40_a06_binding.py` in the authorized qualified runtime, 10 passed / 0
failed/errors/skips. The selectors were run unmodified: **10 tests, 5 failures**, all
`ModuleNotFoundError: No module named 'paho'` at import, before the runtime identity check.

The blocker, exactly: the qualified runtime `/home/user/p1s17-runtime` and broker
`/home/user/p1s17-broker` are **absent** from this sandbox; the P1 export under
`docs/…/p1-runtime-export/` is a receipt set (868 files, `target_bytes=220`, no payload); the
C01–C13 exporter is not in the repository; the sandbox cannot cold-rebuild (no apt, no
meson/ninja/pkg-config); installing dependency layers into the accepted CP02 runtime is not
allowed and would not satisfy the `python312` identity check anyway; and the P1
recovery/rebinding procedure, while documented, is **not authorized** for this closeout.

`CANONICAL_A06_UNCLAIMED_QUALIFIED_RUNTIME_ABSENT` — no native evidence claimed, no local suite
promoted, nothing weakened.

## Known intermittency (observed, not explained away)

One full-suite run at the tested tree failed
`tests/g03/test_g03_s02_durability.py::test_two_processes_uploading_identical_bytes_produce_one_receipt_and_one_job`
(115 passed, 1 failed). The failure text was not captured for that run, so **no cause is
claimed**. It did not reproduce in the 14 executions that followed: 3 isolated runs of that
control, 6 full `tests/g03` runs (one of them concurrent with a load run), 4 durability-suite runs
under load, and this suite's own JUnit record. The control spawns two real processes that upload
identical bytes concurrently, so the plausible families are lock/admission contention or a
timestamp race between the two commitments; none has been demonstrated, and this closeout adds no
scheduler, controller or timing workaround. Central should treat the single observation as an open
intermittency in a CP02 control, not as a passing result that was quietly re-run until green: the
9 further runs are recorded here precisely so the 1 does not disappear.

## Residuals, stated plainly

1. Canonical A06 remains unexecuted (above).
2. Weight digests are checked against the package manifest and the registry's declared values, not
   against an independent upstream publication.
3. The CP01 runtime is still gone; the CP02 development runtime is not the qualified runtime.
4. Event emission, notification delivery and retention are not implemented.
5. Physical capture and hardware activation remain out of scope (`PHYSICAL_ENABLEMENT=FALSE`).
6. The 1,210-test G02 campaign was not re-run; two suites ran as compatibility evidence.
7. Model qualification and canonical runtime identity are **unclaimed**.

## Standing status

```
G01_ACCEPTED=TRUE
G02_ACCEPTED=TRUE_BOUNDED
G03_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW
G04_STARTED=FALSE
```

Requirement-by-requirement account: `G03_S02R1_LEDGER.md`. Receipt with digests and readback:
`PUBLICATION_RECEIPT_S02R1.json`.
