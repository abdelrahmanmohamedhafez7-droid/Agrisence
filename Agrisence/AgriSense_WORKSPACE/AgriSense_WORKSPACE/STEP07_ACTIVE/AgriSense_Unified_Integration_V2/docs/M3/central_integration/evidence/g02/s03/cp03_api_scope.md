# GC-G02-S03 / CP03 — the scoped interface, corrected

Status: **CP03 complete, controls green.** Additive on CP01/CP02. `api/app.py`,
`services/g02/store.py` and `services/g01/route_policy.py` (comment accuracy only) changed.

## Central's S02 findings and the answer to each

| S02 finding | Answer | Control |
| --- | --- | --- |
| status returned every tenant's `workers` and `camera_requests` | both are scope-filtered; a worker is shown only while the work it holds is visible to the caller, and is never listed with its identity otherwise | `test_the_status_view_returns_only_the_callers_scope` |
| farm-level membership did not inherit its farm's plots | visibility uses `resource_scope.selection_constraints`, so a farm-wide membership selects every authorized plot and a plot membership selects exactly its plot | `test_a_farm_level_membership_inherits_its_farms_plots_only` |
| a revision was authorized against the body's declared scope | the existing schedule identity is read and authorized in its own scope, by the same family/mode permission | `test_another_tenants_schedule_cannot_be_replaced_by_naming_its_id` |
| read/decide/write were separate moments | `store.upsert_schedule(expect_scope=…, expect_revision=…)` checks the identity and the revision inside the write transaction (`ScopeChangeRefused`, `StaleRevisionRefused`) | `test_a_revision_may_not_move_a_definition_to_another_scope`, `test_a_revision_authorized_against_a_stale_read_is_refused` |
| family/mode permissions were not enforced | `G02_FAMILY_MODES` maps every supported family × mode onto an **accepted** G01 permission; an unsupported mode or unknown family is refused with a named reason | `test_family_and_mode_permissions_are_enforced` |
| status returned whole rows | each view returns its declared minimal field set; payloads, grants, sessions and free-text detail stay in the store | `test_the_interface_returns_minimal_fields_only` |
| the allocation path was used as given; no single-allocation binding | `realpath` + symlink refusal + 0700 requirement, and the authority DB and domain state must both resolve inside the same allocation (`G02_BINDING_MISMATCH`) | `test_the_allocation_is_canonicalized_and_bound_to_one_deployment` |
| `execution_independent_of_api: true` was metadata | the field is gone; the causal control is a worker process that cannot import the API, materializing and executing work with no server present | `test_scheduling_progresses_while_no_api_process_exists` |

## Family x mode permission table (accepted permissions only)

| family | monitor | advisory | automate |
| --- | --- | --- | --- |
| `monitoring.projection` | `inventory:read` | — | — |
| `soil.irrigation.advisory` | `irrigation:read` | `irrigation:read` | `irrigation:write` |
| `climate.ventilation.advisory` | `vent:simulate` | `vent:simulate` | — |
| `camera.capture.request` | — | — | `assets:write` |

A `—` is a refusal (`G02_MODE_NOT_PERMITTED_FOR_FAMILY`), not an omission: no activity is
admitted that the accepted permission matrix cannot express.

## Observed

```
python -B -m pytest -p no:cacheprovider tests/g02 -q   -> 99 passed, 2 skipped
python -B -m pytest -p no:cacheprovider tests/g01 -q   -> 373 passed
```

(`junit-g02-cp03.xml`, `junit-g01-cp03.xml`.) The two skips are the broker-gated S02
controls that need `F04_MOSQUITTO`; with it set, `tests/g02` is 101 passed, 0 skipped.

## Residual, disclosed

Combining `tests/test_api_smoke.py` with `tests/g02/test_g02_a6.py` in **one** pytest
process makes `tests/g01/test_login_and_bootstrap.py::test_harness_*` observe a leaked
`AGRISENCE_G01_DB`/bootstrap token. `tests/g02/_support.py` sets the bootstrap token in the
process environment (an S02 test-support pattern, unchanged here) and `tests/g01_test_support`
caches its allocation for the session. This is a **test-harness hygiene defect, not a
product defect**: the canonical populations (`tests/g02`, `tests/g01`) are run as separate
suites, exactly as S02 did, and both are green. It is recorded for CP07 so the final
campaign either runs the suites separately (as the accepted population demands) or fixes
the harness without touching product code.
