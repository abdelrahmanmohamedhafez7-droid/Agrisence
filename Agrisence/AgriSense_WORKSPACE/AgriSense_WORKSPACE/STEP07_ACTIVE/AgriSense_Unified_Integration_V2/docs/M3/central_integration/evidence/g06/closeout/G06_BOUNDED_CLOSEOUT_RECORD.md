# GC-G06 final bounded closeout — correction and qualification record

**Authority:** General Central Decision *GC-G06 FINAL BOUNDED CLOSEOUT* (entry `arena/92fe256e-agrisence`
@ `343092b2`). Scope: the five corrected legacy controls, their directly affected regression modules, the
consolidated ledger and the transition preparation. Nothing else.

**No G-stage was reopened.** No campaign was repeated, no assertion was weakened, no result was fabricated.
Historical evidence was read, never edited.

```
GATE_SW_ACCEPTED=FALSE   GATE_FULL_ACCEPTED=FALSE   TERM1_ACCEPTED=FALSE   PHYSICAL_ENABLEMENT=FALSE
```

---

## 1. The five remaining reconciliation failures, corrected

Central's directive named two corrections. Both were test-fixture corrections against the *real* authorized
contract; no product behaviour was changed to satisfy a test.

### 1.1 Four pump-transition sanitization controls (`tests/test_f02_b3_2_s3_r3.py`)

**What was wrong.** The transition half of `test_pump_http_unexpected_errors_are_sanitized` posted to
`/api/v1/pump-simulation/operations/op/transitions` — a placeholder id. The route resolves the record through
`pump_sim.get()` and `_rs.admit_record()` *before* it mutates, so the placeholder produced
`404 unknown operation 'op'` and the control never reached the sanitization path it exists to test. It was
asserting a status it could not reach.

**What it does now.** The control creates a **genuine authorized simulated operation** through the real create
route (software-only double opt-in, server-recomputed Rule 4 decision, canonical resource scope) and uses that
operation's own `operation_id`, resource `farm`/`plot` and `expected_version`. Each parametrized case owns its
own plot (`tr-<error>`), because the service admits one active simulated operation per resource; the operation
is created *before* the baseline snapshot, so the zero-mutation assertion still measures only the failing
request.

**Preserved, unchanged:**

| Assertion | Status |
| --- | --- |
| `RuntimeError`/`ValueError` ⇒ **500**, `PersistenceError`/`sqlite3.OperationalError` ⇒ **503** | preserved verbatim |
| information-disclosure prevention: `'private /database/path'` must not appear in the body | preserved verbatim |
| zero durable mutation: `dump(store) == before` after the failed request | preserved (baseline taken after setup) |
| the create half of the control (patched `create_operation`) | unchanged |

### 1.2 Accounting-scope control (`tests/test_f02_b3_2_s3_r12_callers.py`)

**What was wrong.** The control asserted that the 422 `detail` text names the offending parameter (`'plot' in
detail`). The route's real contract is scope-first: a plot-only scope cannot name a resource, so the refusal
reads `"this route requires an explicit farm scope"` — it does not name `plot`, because `plot` was not the
problem.

**What it does now** — asserted against the measured contract, in full:

| Request | Measured status | Measured detail |
| --- | --- | --- |
| `?farm=' '` | 422 | `farm must be a non-empty string when provided` |
| `?plot=' '` (no farm) | 422 | `this route requires an explicit farm scope` |
| `?farm=f&plot=' '` | 422 | `plot must be a non-empty string when provided` |

The corrected control requires **HTTP 422** in every case, requires the farm gap to be named for the plot-only
scope, requires the malformed plot to be named once the farm is supplied, and requires
`dump(store) == before` — zero durable mutation. Nothing was relaxed: the control is now stricter, because it
pins the full contract rather than a substring.

## 2. Execution

Runtime: the qualified runtime from the R1 allocation **survived** (`/tmp/p1-runtime2.BQRYcsVB`, Python 3.12.12),
so no reconstruction was performed, exactly as the directive required.

| Set | Result |
| --- | --- |
| the five corrected controls (`…r3.py::test_pump_http_unexpected_errors_are_sanitized`, 8 params; `…r12.py::test_accounting_invalid_scope_uses_existing_422_error_envelope`, 2 params) | **10 passed, 0 failed** |
| directly affected regression modules: `test_f02_b3_2_s3_r3`, `…s3_r12_callers`, `…s3_r2`, `test_m3_d_pump_simulation`, `test_confirmed_dose_trusted_adapter`, `test_m3_e_climate_cycle_vent`, `test_m3_e_workflow_vent`, `test_f02_b3_2_s3_r13_flags`, `test_f02_b3_2_s3_r14_downstream` | **806 passed, 0 failed** (26.93 s) |

JUnit: `docs/M3/central_integration/evidence/g06/s02-cp01/junit/junit-g06-closeout-corrected-controls.xml`.

With these, the S02-R1 reconciliation residue is **zero**: the 43 affected-suite failures reported in S02 are
now fully accounted for — 38 reconciled by boundary/fixture correction in R1, 5 by these contract corrections.

## 3. The four gated soak controls — final-release obligations, not passes

These are **not** passes and must never be counted as such. Each is a wall-clock qualification gate that this
allocation did not run; the tests skip themselves and say so explicitly ("a skip is never counted as a pass").

| ID | Control | Gate | Obligation at final release |
| --- | --- | --- | --- |
| `FRQ-SOAK-1` | `tests/g02/test_g02_s02_campaign.py::test_the_frozen_campaign_runs_natively_and_holds_its_invariants` | `G02_CAMPAIGN_SECONDS` | run the frozen campaign for its full duration on the release candidate and hold its invariants |
| `FRQ-SOAK-2` | `tests/g02/test_g02_s02_soak.py::test_sustained_operation_over_real_elapsed_time` | `G02_SOAK_SECONDS` | sustained operation over real elapsed time |
| `FRQ-SOAK-3` | `tests/g02/test_g02_s03_r1_operational_soak.py::test_the_operational_path_runs_for_300_seconds_…` | `G02_S03_R1_SOAK_SECONDS` | operational-path soak for its full configured window |
| `FRQ-SOAK-4` | `tests/g02/test_g02_s03_soak.py::test_the_integrated_soak_survives_a_supervised_sigkill` | `G02_S03_SOAK_SECONDS` | integrated soak including the supervised `SIGKILL` survivability case |

They are carried forward in the ledger as `FRQ-SOAK-1..4` with the same status: **open obligation**.

## 4. Preservation statement

- No file under `evidence/g01/**`, `evidence/g02/**`, `evidence/g03/**`, `evidence/g04/**`, `evidence/g05/**`,
  or the earlier `evidence/g06/**` packets was edited, moved or regenerated. Verified by inspecting the
  candidate diff before publication: the only changes are the two test modules and new records.
- The historical JUnit records (`junit-cp05-mandatory.xml`, `junit-cp05-reconciliation.xml`,
  `junit-s02-cp01-a06-rebind.xml`) are untouched; the closeout run writes a **new** file beside them.
- The historical S17 export (`evidence/g01/s17-cp00/p1-runtime-export`) is untouched.
- Runtime binaries remain outside Git; the runtime and broker prefixes are ephemeral `/tmp` paths and are
  recorded as measurement provenance only.

## 5. Publication

No force push, no merge, no deployment, no physical actuation. The closeout commits are appended to
`arena/92fe256e-agrisence` (canonical twin `arena/92fe256e-agrisense`) and verified by authenticated readback.
