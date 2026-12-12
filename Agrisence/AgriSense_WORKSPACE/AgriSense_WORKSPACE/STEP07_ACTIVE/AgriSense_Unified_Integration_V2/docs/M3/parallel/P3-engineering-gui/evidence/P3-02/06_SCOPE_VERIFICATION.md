# P3-02 — Scope verification

**Recorded:** 2026-12-12

## 1. Owned roots

| Root | Contents | Changed by this checkpoint |
|---|---|---|
| `engineering_gui/` | Standalone shell, styles, tests, static server | Created and populated |
| `docs/M3/parallel/P3-engineering-gui/` | P3-01/R1 documents plus P3-02 documents and evidence | Extended additively |

No file outside these two roots was created, deleted or renamed. The backend
tree under `ACTIVE_BACKEND_ROOT` (`services/`, `api/`, `contracts/`, `tests/`)
was read for evidence only; no backend file was modified.

## 2. Explicitly not done

* No backend route, schema, migration, adapter registration or service was added.
* No actuator, valve, pump or vent control was implemented.
* No preplant actuation path exists.
* No open-field ventilation control exists.
* No simulation service is exposed over the network; the shell has no server
  endpoint beyond static file serving.
* No second backend was introduced; the shell holds no database.
* No scientific rule or model was reimplemented in JavaScript.
* No external font, icon font, analytics or telemetry dependency was added.
* No credential, token or host secret is embedded in source.
* No live mutating browser route exists; the shell has no POST/PUT/DELETE path.
* No image buffer other than an explicitly labelled placeholder is rendered.

## 3. Read-only profile remains disabled

`READ_ONLY_BACKEND` is present in the selector with `disabled` set. The profile
controller rejects the selection with `PROFILE_DISABLED`, resets the selector to
`MOCK`, and surfaces an explicit unavailable state. A disabled control is not
evidence that the underlying adapter works; the adapter's eighteen templates
remain source-reviewed proposals.

## 4. Feature-status discipline

The P3-01 matrix keeps its 99 records and their statuses. Fifteen P3-02 records
are appended in a separate array. No P3-01 status was upgraded by a filename, a
document statement, a test count or the presence of a route. In particular,
`IMPLEMENTED_VERIFIED` remains at zero for both sets.

## 5. Scenario discipline

S40–S59 were added to the scenario matrix. Several are deliberately marked
`IMPLEMENTED_NOT_VERIFIED` because only unit or static checks were available.
No scenario is recorded as executed in a browser.

## 6. Simulator boundary

The browser shell does not import, instantiate or execute `PumpSimulation` or
`VentSimulation`. Those services are SQLite-backed and require a store; the
shell has no store and no path to construct one. A fixture replay is a
deterministic rendering of invented values, not a simulation run, and it is not
reported as one.
