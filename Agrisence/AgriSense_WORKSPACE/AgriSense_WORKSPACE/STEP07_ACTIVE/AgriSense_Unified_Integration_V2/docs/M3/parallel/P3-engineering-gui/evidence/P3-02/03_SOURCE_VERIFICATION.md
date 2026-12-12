# P3-02 — Source verification

## 1. Read-only endpoint selection

The eighteen symbolic keys in `engineering_gui/src/api/readOnlyAdapter.js` map
one-to-one to the eighteen templates in
`READ_ONLY_ADAPTER_ALLOWLIST.json` (v3). The mapping is asserted by
`tests/readOnlyAdapter.test.mjs`, which fails if the count changes.

| Symbolic key | Template | Parameter rule |
|---|---|---|
| `health` | `/api/v1/health` | none |
| `iot-status` | `/api/v1/iot/status` | none |
| `iot-contracts` | `/api/v1/iot/contracts` | none |
| `config` | `/api/v1/config` | none |
| `providers` | `/api/v1/providers` | none |
| `models-registry` | `/api/v1/models/registry` | none |
| `sensors-registry` | `/api/v1/sensors/registry` | none |
| `sensors-mapping` | `/api/v1/sensors/mapping` | none |
| `workflow-plan` | `/api/v1/workflow/plan` | none |
| `workflow-dependencies` | `/api/v1/workflow/dependencies` | none |
| `components` | `/api/v1/components` | none |
| `integration-status` | `/api/v1/integration/status` | none |
| `profiles-crops` | `/api/v1/profiles/crops` | none |
| `irrigation-state` | `/api/v1/irrigation/state` | `day` — `YYYY-MM-DD` |
| `vent-state` | `/api/v1/vent-simulation/state` | none |
| `vent-operation` | `/api/v1/vent-simulation/operations/{operation_id}` | `^[A-Za-z0-9._-]{1,64}$` |
| `vent-overrides` | `/api/v1/vent-simulation/overrides` | none |
| `vent-override` | `/api/v1/vent-simulation/overrides/{override_id}` | `^[A-Za-z0-9._-]{1,64}$` |

The four routes excluded from the read-only view remain excluded: the three
`/api/v1/pump-simulation/*` reads (lazy timeout reconciliation inside `BEGIN
IMMEDIATE`) and `/api/v1/models/crops` (lazy module-global router construction).
No replacement route was invented.

## 2. Simulator persistence

Direct inspection of the pinned sources:

* `services/pump_simulation.py` — `class PumpSimulation` at line 540;
  `def __init__(self, store)` at line 547; `_reconcile_resource` at line 788;
  `_persist` at line 796; `conn.execute("BEGIN IMMEDIATE")` at lines 849, 1523,
  1863, 1922, 1992, 2661, 2673 and 2698.
* `services/vent_simulation.py` — module docstring states "Lifecycle is
  serialized server-side through SQLite (`BEGIN IMMEDIATE` + …)" (line 20);
  `class VentSimulation` at line 336; `def __init__(self, store)` at line 344;
  `conn.execute("BEGIN IMMEDIATE")` at lines 573, 829, 1887, 2087, 2270, 2943,
  3033, 3220, 3333, 3488 and 3592.

Both services therefore require a store and persist reconciliation state. They
are not pure in-memory state machines, and the browser shell does not execute
them.

## 3. No duplicated scientific logic

`engineering_gui/src/domain/derived.js` lists the four conversions the F04 node
refuses and throws on request. No rule table, model weight or conversion factor
is present in the shell.

## 4. Source hashes

SHA-256 of the files most relevant to this checkpoint:

| File | SHA-256 |
|---|---|
| `services/pump_simulation.py` | recorded in `SOURCE_PROVENANCE.json` |
| `services/vent_simulation.py` | recorded in `SOURCE_PROVENANCE.json` |
| `api/app.py` | recorded in `SOURCE_PROVENANCE.json` |

`SOURCE_PROVENANCE.json` is extended for this checkpoint with the UI sources
listed there; hashes are computed from the committed tree.
