# S07-CP03 — directional coverage and source-constrained selection

## Central's discriminator, fixed

`covers(actor, "farm-a", None)` returned `True` for the membership
`(("farm-a", "plot-1", "viewer"),)`, and a farm-wide record (`plot=None`) leaked
into a plot grant. Coverage is now **directional**:

| membership | covers (farm, plot-1) | covers (farm, None) |
|---|---|---|
| `("farm-a", "plot-1")` | **True** | **False** (was True) |
| `("farm-a", None)` — explicit farm-wide | True | True |
| `("*", None)` — global | True | True |

Causal controls: `test_plot_grant_does_not_cover_the_farm_wide_scope`,
`test_explicit_farm_wide_membership_stays_legitimate`,
`test_global_membership_covers_everything`,
`test_record_filter_drops_the_farm_wide_record_for_a_plot_grant`.

## Selection moved to the source

`filter_records()` after the fact was a response filter. Now:

* `resource_scope.allowed_scopes()` reads **fresh authoritative memberships**
  (`G01Authority.fresh_memberships`) so a revocation committed before the
  selection is observed and no stale snapshot selects data;
* `resource_scope.resource_keys_for()` derives canonical `resource_key` values for
  that population;
* `PumpSimulation.list_operations(..., resource_keys=[...])` constrains the SQL
  itself (`WHERE resource_key IN (…)`), so another tenant's rows are never
  fetched. The response filter is retained only as defence in depth;
* a caller-supplied `resource_key` is decoded and admitted against membership
  before use (`split_resource_key` + `admit_scope`), never trusted.

Controls: `test_list_selection_uses_the_authoritative_scope_population`,
`test_resource_key_round_trip_is_scope_exact`,
`test_revocation_before_selection_refuses_the_list` (401 after revocation),
`test_list_count_is_constrained_before_the_response_is_built`.

## Seam record (Central §6 requirement, recorded before/with the edit)

| item | value |
|---|---|
| path | `services/pump_simulation.py` |
| symbol | `PumpSimulation.list_operations` |
| obligation | source-constrained resource selection (§4A) |
| why the existing seam was insufficient | the only authorized selection seam was the app-level post-filter; the store returned every tenant's rows first |
| minimum semantic change | new optional `resource_keys=` argument that adds a `WHERE resource_key IN (…)` constraint; default `None` preserves existing behaviour exactly |
| affected regressions | `tests/test_m3_d_pump_simulation.py`, `test_m3_d_api_integration.py`, `tests/g01/` |
| causal controls | the four controls named above |

`vent_sim.list_overrides(farm, plot)` already selects by scope at the store and is
authorized by the middleware; no change was needed there.
