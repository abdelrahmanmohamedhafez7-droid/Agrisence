# GC-G05-S01 — central integration candidate (MOD-01…12)

Entry HEAD: `13108085c9994c9c444c1faa1423177ae1b48f5e` (branch `arena/92fe256e-agrisense`)
Governing source: Master Engineering Plan V4 §4.2.1–4.2.5.
Campaign code: `services/g05/**` · tests: `tests/g05/**` · evidence: this directory.

## What this campaign is

A **replacement-lifecycle campaign**, not a scientific release. Every control drives an *accepted*
implementation from this repository:

| plane | accepted implementation exercised |
| --- | --- |
| model | `agrisense.model_lifecycle`, `agrisense.registry`, `agrisense.adapters` |
| rules | `services.core_component_registry`, `agrisense.component_registry`, `agrisense.component_lifecycle`, `agrisense.rules_bridge` |
| workflow | `services.workflow_graph`, `api.unified_workflow` |
| sensors | `iot.f02_registry`, `iot.f02_sessions`, `iot.f02_managed_database`, `iot.sensor_profile_catalog` |
| contract | `iot.contracts`, `api.app` (the shipped routes) |
| identity | `services.g01.identity`, `services.g01.route_policy`, `services.g01.api_scope` (allocation-local database) |
| persistence | `services.g01.sqlite_open_reconciliation` (A6 opener + verdict), `services.g03.store`, `services.g04.store` |

Nothing accepted was modified. `services/g05/allocation.py` copies the shipped registries and
configuration into a private temporary root, rebinds the modules' *path globals* for the duration of a
control (the mechanism the shipped tests already use) and verifies on exit that every shipped file it
copied is byte-identical. `allocation.verify_source_untouched()["untouched"] is True` in every phase.

## Evidence classes (never collapsed into "passed")

| class | meaning |
| --- | --- |
| `executed-passed` | the accepted implementation ran and the assertion held |
| `executed-synthetic-scope` | the mechanism ran on a reviewed synthetic candidate / allocation — evidence about the lifecycle, never about scientific validity |
| `executed-failed` | ran and failed (reported, not retried away) |
| `environment-blocked` | refused because a runtime or artifact is absent here — carried, never counted |
| `not-executed` | no control written |

Campaign totals (CP06): **62 executed-passed · 32 executed-synthetic-scope · 0 executed-failed ·
1 environment-blocked**. Twelve requirement records: 9 `executed-passed`, 1 `partial` (MOD-01, the
blocked real runtime), 2 `executed-synthetic-scope`. **`twelve_of_twelve_claimed: false`.**

## Documents

| file | content |
| --- | --- |
| `G05_CP00_INVENTORY.md` | capability inventory, MOD mapping, duplication guard, bypass audit |
| `G05_CP01_MODEL_REPLACEMENT.md` | model replacement lifecycle (MOD-01/02) |
| `G05_CP02_RULE_AND_GRAPH.md` | reviewed rule versions + workflow graph (MOD-03/04) |
| `G05_CP03_SENSOR_PROFILE.md` | calibration/profile versions, binding revisions, sessions (MOD-05/06/07) |
| `G05_CP04_TRANSPORT_CONTRACTS.md` | versioned consumer contracts through adapter replacement (MOD-08/12) |
| `G05_CP05_CONCURRENCY_A6.md` | concurrency, in-flight selection, authorization, A6 census (MOD-09/10/11) |
| `G05_CP06_REQUIREMENT_RECORD.md` | per-requirement record and counting rules |
| `G05_CLOSURE_REGISTER.md` | carried obligations (not waived, not completed) |
| `campaign_summary.json` | machine-readable record produced by `services.g05.report.run_cp06` |

## Reproduction

```bash
LANE=<lane root>
PYTHONPATH="$LANE:$LANE/tests" python -B -m pytest -p no:cacheprovider tests/g05 -q
PYTHONPATH="$LANE:$LANE/tests" python -B -c "
import tempfile, pathlib
from services.g05.report import run_cp06, write_evidence
r = run_cp06(pathlib.Path(tempfile.mkdtemp()))
write_evidence(r['summary'], pathlib.Path('docs/M3/central_integration/evidence/g05'))"
```

Every phase also runs standalone: `cp00_inventory()`, `run_cp01`, `run_cp02`, `run_cp02_graph`,
`run_cp03`, `run_cp04`, `run_cp05` (each takes a temporary directory).

## Flags (carried, not moved by this campaign)

```
G01_ACCEPTED=TRUE   G02_ACCEPTED_BOUNDED=TRUE
G03_ACCEPTED=FALSE_PENDING_CANONICAL_QUALIFICATION
G04_ACCEPTED=FALSE_PENDING_INTEGRATED_QUALIFICATION
G05_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW
G06_STARTED=FALSE   TERM1_ACCEPTED=FALSE
GATE_SW_ACCEPTED=FALSE   GATE_FULL_ACCEPTED=FALSE   PHYSICAL_ENABLEMENT=FALSE
```

Not claimed anywhere in this campaign: scientific release promotion, real-inference qualification,
field calibration, physical actuation, FCM/push delivery, database-engine migration, a new registry,
an arbitrary-code plugin loader, or replacement of a production gateway.
