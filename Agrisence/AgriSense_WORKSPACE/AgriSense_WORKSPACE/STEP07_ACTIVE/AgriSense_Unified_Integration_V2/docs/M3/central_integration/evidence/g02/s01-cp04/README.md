# GC-G02 S01 CP04 — native regression and qualification (bounded cycle)

## Runtime

| field | value |
| --- | --- |
| interpreter | `/home/user/p1s17-runtime/venv/bin/python` (surviving qualified runtime, reused — not rebuilt) |
| fingerprint before | `2fcde1483f6fc16b88b3dbe15521e4188fe1a294ddc4ad84a95ae408d300f860` (73,340 entries) |
| fingerprint after | identical (`fingerprint-before.json` == `fingerprint-after.json`) |
| broker | `6a11eb95e7608c483f7dcb0cbec56bace32438074efbee982d179ca2c7e16449` |

## Results (one collection per lane, JUnit in this directory)

| lane | selection | JUnit | tests | result |
| --- | --- | --- | --- | --- |
| A — new G02 controls | `tests/g02` | `junit-g02-new.xml` | **42** | PASS |
| B — G01 regression | `tests/g01` (all, includes the A6 campaigns) | `junit-g01-regression.xml` | **373** | PASS |
| C — F02-C regression | `test_f02c_closeout`, `test_f02c_projection`, `test_f02c_r3_boundary`, `test_f02c_r4_acceptance` | `junit-f02c-regression.xml` | **192** | PASS |
| **total** | | | **607** | **0 failures, 0 errors, 0 skips** |

A06 (the mandatory runtime-identity control) is inside lane B, not replaced by it:
`tests/g01` includes the A6 integration and device-read campaigns whose populations were
reconciled in this run.

The R1/R2 evidence packets were not modified; the new G02 A6 population is additive and
disjoint (`tests/g02/test_g02_a6.py::test_the_g02_population_is_additive_and_disjoint`).

## What is *not* qualified

This is a bounded cycle, not the complete M3-G milestone. Explicit residuals:

1. **Owner-thread monitoring while the supervised gateway runs.** Not delivered. The
   executor exposes only typed ingress; a projection operation would have to be added to
   `f02_b23_executor` (design noted in CP00 §2). Today the outcome is `deferred/OWNER_BUSY`.
2. **Climate / Rule 3 / dual-window ventilation handler.** Not delivered; `evaluate_vent_decision`
   needs its full internal contract, and a thin wrapper would be a duplicate controller.
3. **Broader soil / nutrition / rule-evaluation handlers.** Only Rule 4 advisory is wired.
4. **New scoped status/schedule route in the API census.** No route was added, so no route
   census change was needed — and the API is unchanged.
5. **Sustained soak with all clients closed.** A headless CLI cycle is proven; duration is
   not.
6. **P7 alerts/notifications interface.** Reviewed at ref `dbad70eb`; not consumed.
7. **Revocation during a G02 protected execution.** Delegated to the accepted domain
   revalidation; not separately exercised.

These are stated as residuals rather than dressed up as passes: a green lane that does not
cover a requirement is not evidence for that requirement.
