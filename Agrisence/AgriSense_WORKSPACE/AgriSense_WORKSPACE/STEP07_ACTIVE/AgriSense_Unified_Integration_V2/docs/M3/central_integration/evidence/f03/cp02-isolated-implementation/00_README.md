# F03 CP02 — isolated implementation, evidence packet

**Status:** `IMPLEMENTED_AND_MEASURED_ISOLATED`. Not milestone acceptance.

This packet describes executable code, not a design. The design is frozen and read-only
at `evidence/f03/cp01-command-ledger-design/` and was not modified. What is here is the
CP02 implementation of that design, its measured controls, and the places where
implementation forced a decision the design left open.

## Publication boundary

| Artifact | Commit | Status |
|---|---|---|
| Executable implementation (7 modules + 40 controls) | `1a8c4b5ba6fa77ae0eb2cafefe64077f9894a6a0` | **published** before the run it is credited with |
| B07 D07 matrix (17 controls) | `453c4ef693e0560c43870a5070176268a43f531d` | **published**, then measured |
| This evidence packet | written after that publication | published separately, later |

The executable candidate was published **before** the attributed execution that
certifies it. The order matters and is the reason the packet can say "these tests ran
against the published object" rather than "these tests ran against something that later
became the published object."

## Files

| File | Content |
|---|---|
| `B07_D07_APPLICABILITY_MATRIX.md` | the frozen D07 rows R01–R15, applied, with mutation results |
| `expected-f03-cp02-nodes.txt` | all 57 required node ids, pinned before execution |
| `expected-f03-b07-nodes.txt` | the 17 B07 nodes specifically |
| `execution/` | JUnit, producer logs and the attribution record |
| `../f02-c/cp02-r5-reuse-closure/06_A03_POSTPUBLICATION_ATTRIBUTION.md` | the attributed run that covers both populations |

## Measured

```
tests/test_f03_cp02_isolated.py   40 passed
tests/test_f03_b07_matrix.py      17 passed   (15 D07 rows, R11 x3 boundaries)
                                 ---------
                                  57 passed
```

F02-C was re-measured in the same attributed run at **192 passed** and is unchanged by
this work.

The attributed run covering both populations is recorded at
`../../f02-c/cp02-r5-reuse-closure/06_A03_POSTPUBLICATION_ATTRIBUTION.md`. It ran against
a clean detached worktree at the published head, with zero source files modified, and
required exactly these 57 node ids as inputs pinned before execution. An earlier version of
that run covered only the 40 CP02 controls while this packet already described 57; the
harness now refuses that drift (`AttributionFailure` on a missing or extra node) instead of
counting a pass.

## Row-count correction

An earlier note claimed eighteen D07 rows named `EXACT_SCHEMA_AND_REOPEN` …
`NO_PHYSICAL_AUTHORITY`. The frozen matrix contains fifteen rows, `R01`–`R15`, and those
eighteen names do not appear anywhere in the repository. The eighteen-row figure was an
error on my part and should not be propagated. `B07_D07_APPLICABILITY_MATRIX.md` §1
records this in full.

## Scope, in the terms Central set

```
REAL_DOMAIN_OPERATION_INTEGRATION = NOT_AUTHORIZED
REAL_DEVICE_DISPATCH              = NOT_AUTHORIZED
PUBLIC_HTTP_ROUTE                 = DEFERRED_TO_G01
GENERAL_ORCHESTRATION             = DEFERRED_TO_G02
PRODUCTION_THRESHOLDS             = NOT_AUTHORIZED
PHYSICAL_OPERATION                = NOT_AUTHORIZED
```

Everything in this packet runs against a disposable SQLite file under `tmp_path`. The
only dispatch adapter is `SimulationDispatchAdapter`. The only operation adapter is
`FixtureOperationAdapter`. No pump, vent, relay, servo or network path is contacted, and
`R14` asserts that absence structurally.

CP02 completion is not milestone acceptance. Acceptance remains Central's to grant, and
this packet does not claim it.
