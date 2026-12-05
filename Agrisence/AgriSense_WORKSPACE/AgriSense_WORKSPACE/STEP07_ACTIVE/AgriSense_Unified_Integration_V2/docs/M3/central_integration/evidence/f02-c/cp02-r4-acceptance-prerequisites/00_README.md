# F02-C CP02-R4 — Acceptance prerequisites and F03 CP01 design

**Checkpoint:** `F02_C_ACCEPTANCE_PREREQUISITES_AND_F03_CP01_DESIGN`
**Branch:** `arena/b7904c38-agrisence`
**Entry:** `d434a1328521425a8d2be0de4591e35424f041f9` (R3 evidence manifest, verified against `EXPECTED_ENTRY_HEAD`)

This package is **Package A**: the five exact remaining F02-C prerequisites. Package B
(F03 CP01, design only) is in `../f03/cp01-command-ledger-design/` and shares no source
with this one.

## What this package is, and what it is not

R3 was accepted bounded (`F02_C_R3_PROGRESS=ACCEPTED_BOUNDED`). Central then identified
five *insertion points* — not broad rework — where the R3 implementation still admitted
an authoritative-looking answer it had not actually earned. Each is corrected here at its
own insertion point, with a discriminating control that fails on the pre-correction code
and passes on the corrected code.

It is **not** a re-implementation. The retained R3 results (170 F02-C, B4 110, 233 shared,
12/12 mutants, R2 972) are preserved under their own execution identities and are **not**
re-executed, re-attributed or re-recorded here. Nothing in the 972/35/12 campaigns was
rerun, because their shared dependencies did not change: the frozen B4 ingress
(`iot/f02_ingest.py` = `8d42790ced6b202bf4705d02aaa2d951c66239d1`) and the B2.3 executor
(`iot/f02_b23_executor.py` = `0e5c803facfc721f442f9ce03438d8a3cf6f5197`) are byte-identical
to their published form.

## Runtime

The sandbox was reset before this checkpoint, so the single authorized bounded runtime
recovery was performed in full and measured, not assumed. See `01_RUNTIME_QUALIFICATION.md`
for the exact identities and the two build blockers that had to be resolved honestly
(`_sqlite3` was silently skipped; a truncated `sqlite3.h` produced a corrupt static
library). The runtime meets CPython 3.12.12 / SQLite 3.50.4 / zlib 1.3.1 / OpenSSL 3.0.20.

**GLVND 1.6.0 is not exercised.** It is a graphics/EGL identity; nothing in the F02-C
read, worker or test closure links it. The requirement is recorded as
`NOT_EXERCISED_BY_THIS_CLOSURE` rather than claimed.

## Results measured in this checkpoint

| Measurement | Command scope | Result |
|---|---|---|
| Pre-correction F02-C | `test_f02c_{projection,closeout,r3_boundary}.py` at `d434a132` semantics | **170 passed** |
| Post-correction F02-C | the same three plus `test_f02c_r4_acceptance.py` | **185 passed** |
| Shared B4 boundary | 8 `test_f02_b*.py` files importing the frozen ingress | **176 passed** |

The pre-correction number is what reproduces R3's 170 on this rebuilt runtime — a
*new* measurement, not a re-recording of the retained one.

The increase from 170 to 185 is 15 new discriminating controls (A01×4, A02×4, A03×4,
A04×3), not a change to any retained test's expectation. Three retained fixtures did have
to be *updated* because the correction deliberately changes what is authoritative; each
change is listed and justified in `03_CORRECTION_A01_EVENT_SPECIFIC_AUTHORITY.md`
through `06_A05_RECONCILIATION.md`, and none of them weakens an assertion.

## Correction summary

| ID | Defect | Insertion point | Document |
|---|---|---|---|
| A01 | subject-level telemetry authority let an unrelated channel authorize another channel's event | `f02c_repository.eligible_node_liveness_evidence` | `03_CORRECTION_A01_EVENT_SPECIFIC_AUTHORITY.md` |
| A02 | `o.observed_at_utc = f.last_known_observed_at_utc` + `fetchone()` did not prove origin | `f02c_read._historical_entitlement` | `04_CORRECTION_A02_EXACT_HISTORICAL_ORIGIN.md` |
| A03 | `node_status`/`channel_status` ran as two transactions; claim inherited liveness authority | `f02c_read.node_view` / `node_status` | `05_CORRECTION_A03_SNAPSHOT_AND_CLAIM.md` |
| A04 | policy identity → configuration was a process-local mutable dict | `f02c_contracts` + `f02c_policy_registry` | `06_CORRECTION_A04_DURABLE_POLICY_IDENTITY.md` |

Three of the four required a schema-version bump. It is `SCHEMA_VERSION 2 → 3 → 4`, and
it applies **only to disposable simulation databases**: the extension is created solely by
`ManagedSimulation.install_f02c_extension()`, which no production path calls.

## Files changed

Executable (all inside the authorized write scope):

```
iot/f02c_contracts.py     policy identity: durable registration + verification
iot/f02c_repository.py    A01 per-event telemetry authority
iot/f02c_read.py          A02 exact origin, A03 single snapshot + claim authority
iot/f02c_schema.py        v4: origin columns, f02c_policy_registry
iot/f02c_worker.py        A04 durable verification before the cycle; origin columns
```

Tests (existing fixtures updated only where the correction changes authority):

```
tests/test_f02c_projection.py    five→six objects; durable registration in policy-change
tests/test_f02c_closeout.py      durable registration in the R04 policy-change fixture
tests/test_f02c_r3_boundary.py   D1 rewired to the durable registry
tests/test_f02c_r4_acceptance.py NEW — 15 discriminating controls
```

**Not changed:** `iot/f02_ingest.py`, `iot/f02_b23_executor.py`, `iot/f02_b23_validation.py`,
`iot/f02_managed_database.py`, `services/*`, and every F01/calibration/model artefact.

## What is still not claimed

`PUBLIC_HTTP_ROUTE=DEFERRED_TO_G01`; `GENERAL_ORCHESTRATION=DEFERRED_TO_G02`;
`PRODUCTION_THRESHOLDS=NOT_AUTHORIZED`; `PHYSICAL_OPERATION=NOT_AUTHORIZED`;
`F03_EXECUTABLE_SOURCE_CHANGES=0`. No physical actuator, relay, pump, servo or motor is
referenced by any correction in this package.
