# Populations, regression and reconciliation

Executed against candidate `3bb5c9f` / tree `a8b5be34`, through the accepted
launcher, with a guarded disposable assignment per run.

## Final populations

| Population | Tests | Failures | Errors | Skipped | wrapper / child / overall |
| --- | --- | --- | --- | --- | --- |
| b4 | **110** | 0 | 0 | 0 | PASS / 0 / 0 |
| b12 (B1/B2/B2.3) | **288** | 0 | 0 | 0 | PASS / 0 / 0 |
| b3 neighbours | **146** | 0 | 0 | 0 | PASS / 0 / 0 |
| v04 | **7** | 0 | 0 | 0 | PASS / 0 / 0 |
| r3-controls | **9** | 0 | 0 | 0 | PASS / 0 / 0 |

JUnit totals are authoritative and agree with the wrapper summaries. The expected
populations are 110 / 288 / 146 / 7 and are met exactly, with no deselection,
skip or xfail.

## v04 is 7 by exact node identity

v04 was executed from the seven node ids recorded in R3 — five parametrizations of
`test_all_supported_wrappers_reject_at_actual_climate_boundaries` plus two
individual tests — not by selecting their modules. R4 disclosed that selecting the
two modules collects 140; this run avoids that by construction.

## The four populations do not double count

Central noted the populations may overlap, so the overlap was measured rather than
assumed:

```
b4 modules  : test_f02_b4_{ingest, r1_authority, r1_concurrency, r1_faults,
              r1_profile, r1_restart, r2_verification, r3_verification}
v04 modules : test_f02_b3_2_s2, test_f02_b3_2_s2_r1
```

Disjoint. `r3-controls` *is* a subset of b4 (concurrency, r3_verification,
r1_restart, ingest nodes), which is expected and is why it is reported as a
regression population rather than added to any total. No figure above depends on
counting the same test twice.

## Derivation of the shared-tooling population

The changed authority is the four files in `scripts/f02_b3_2_runtime/parallel_a3/`.
The finite affected population was derived from them, not from a test-name search:

- **Repository tests that import the launcher:** none. `grep` over `tests/` returns
  no reference to `a3_run`, `a3_launch`, `a3_db_guard` or `a3_pytest_plugin`. The
  authority is exercised *through* the launcher, so a pytest-module selector would
  have been the wrong instrument and would have proved nothing.
- **The launcher's own control inventories:** `r3-controls`, 9 node ids, covering
  concurrency, sealed-payload conservation, genuine COMMIT refusal, exact row
  conservation on refusal, distinct-process restart, lost-response recovery and
  that ingress never creates a repository database.
- **The shell-level paths:** pytest mode, script mode, and the server attestation
  writer, exercised directly.

## What was deliberately not run

No full historical S3/S4/S5 regression. No re-run of every A3 experiment. The
populations above are the finite set the change can affect, plus the previously
pinned B4/B1/B2/B3 populations re-executed from scratch. R3's 288 and R4's 288
agree, but this 288 is an R5 execution and is not carried over.

## A note on the control suites

`a3_controls.py`, `a3_controls_r1.py` and `a3_controls_r2.py` are **libraries**,
not executables: they have no `__main__` and spawn their own launcher invocations.
Running them as a child of the launcher (the obvious first attempt) produced exit
3, and the attempt is retained in `executions/a3_controls*.wrapper.log.txt`.

That first attempt was a misuse, not a result. It also surfaced a genuine finding:
a `script`-mode child that writes its own post-state bypasses the
launcher-synthesised identity record, so its post-state is refused. That is the
correct fail-closed behaviour — a child may not certify itself — and the supported
application path is `--mode pytest`, or a script workload that leaves the
post-state to the launcher, as `script_workload.py` does.
