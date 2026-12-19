# CP02 — reviewed rule versions and the workflow graph (MOD-03, MOD-04)

`services/g05/rules.py::run_cp02()` (13 controls) and `services/g05/graph.py::run_cp02_graph()`
(13 controls). The pinned R1–R5 implementations were **not modified**; the accepted lifecycle,
registry, bridge and graph validator were driven from an allocation.

## Lifecycle (MOD-03)

| control | observed |
| --- | --- |
| registration | `status: registered_not_active`, `active_unchanged: true` |
| preflight | contract-compatible, executed |
| activation + consumer routing | `activated_requires_restart`, `active_after: g05-rule1-cand`, `invoke_component_key == active_after` |
| rollback | `rolled_back_requires_restart`, `active_after: team_v1_2_4`, `pinned_artifact_unchanged: true` |
| registry before/after | identical (`rule1` = `team_v1_2_4`, artifact `rules/rule1_soil_analysis.py`, sha `ca8d32c6…`) |

Refusals: `Only human-reviewed local Python rule plugins are accepted` · `Missing version or artifact
path` · `Rule must not execute devices` · `AlreadyRegistered` (duplicate) · pinned-file edit
`Core artifact is missing or changed: rule1` · removal of the active version and of the rollback
target both refused.

**Bypass recorded, not patched.** `api_ignores_active_rule1_selection: true`; the proposed delta
(and its consumer-impact analysis) is in `run_cp02()["bypass"]["proposed_delta"]` and is **not
applied** — it modifies accepted components, so it goes back to Central.

## Graph (MOD-04)

Eight unsafe edits refused (`controls_refused_as_expected`): `cycle_rejected`,
`missing_prerequisite_rejected`, `incompatible_input_rejected`, `unsafe_ordering_rejected`,
`duplicate_node_rejected`, `incomplete_plan_set_rejected`, `safety_branch_removal_rejected`,
`indirect_actuation_rejected` (e.g. `Dependency order violation in open_field:recommend_crop:
rule1 -> rule2`). A compatible addition is the only allowed edit
(`{"valid": true, "plans_validated": 6, "no_automatic_actuators": true}`); rollback restores the
original digest, the six journeys are present, and `sha256_restored: true`.

Live API cross-check: `declared_execution_plan: ["rule1", "weather_context", "rule2"]`,
`actuator_execution_performed: false`.
