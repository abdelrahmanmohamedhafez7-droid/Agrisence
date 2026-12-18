# S08-CP03 — farm-wide under-selection corrected

Central's discriminator: membership `("farm-a", None, "viewer")` covers
`("farm-a","plot-1")`, but `resource_keys_for([("farm-a","")])` produced only
`v1:["farm-a",null]`, so an exact `resource_key IN (...)` constraint excluded the
legitimate plot-1 and plot-2 records. Under-selection, not leakage.

## Correction

Selection no longer encodes scope as a key string. `scope_constraints` constrains
the **canonical stored columns** with parameterized predicates:

| membership | predicate |
|---|---|
| `(farm, None)` farm-wide | `farm = ?` — every plot of that farm |
| `(farm, plot)` | `(farm = ? AND plot = ?)` |
| global `*` | no constraint |
| union of memberships | the predicates OR'd with bound parameters |

No string-prefix matching against encoded keys. The constraint set comes from
`resource_scope.selection_constraints()`, which reads **fresh authoritative
memberships** (`G01Authority.fresh_memberships`) at the selection boundary.

## Seam record

| item | value |
|---|---|
| path | `services/pump_simulation.py` |
| symbol | `PumpSimulation.list_operations` |
| obligation | source-constrained selection (§4A S07, §5 S08) |
| why the existing seam was insufficient | the S07 form constrained by exact encoded resource keys, which cannot express "all plots of a farm" without inventing keys |
| minimum change | new optional `scope_constraints=` argument adding a parameterized `WHERE` over the existing `farm`/`plot` columns; default `None` preserves prior behaviour |
| affected tests | `tests/test_m3_d_pump_simulation.py`, `test_m3_d_api_integration.py`, `tests/g01/` |
| causal controls | the four farm-wide controls below |

## HTTP discriminator (Farm A plot-1, Farm A plot-2, Farm B plot-1)

| session | visible records |
|---|---|
| farm-wide Operator on Farm A | 2 (plot-1, plot-2), all Farm A |
| plot-specific Operator on Farm A/plot-1 | 1 (plot-1) |
| plot-specific Operator on Farm A/plot-2 | 1 (plot-2) |
| Operator on Farm B/plot-B | 1 (Farm B only) |
| global Owner | all |
| plot grant vs farm-wide record | still refused (S07 direction preserved) |

`tests/g01/test_resource_authorization.py` — 23 controls, all pass.
