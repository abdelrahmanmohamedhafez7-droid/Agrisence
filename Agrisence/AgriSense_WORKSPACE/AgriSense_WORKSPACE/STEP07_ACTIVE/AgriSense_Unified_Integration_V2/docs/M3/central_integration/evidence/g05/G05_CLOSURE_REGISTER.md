# Pre-integration closure register — GC-G05-S01

These obligations are **carried**: not waived, not completed, and not to be reported as satisfied by
this campaign. Central owns their disposition. Machine-readable copy:
`campaign_summary.json → summary.closure_register`.

| id | owner | item | state |
| --- | --- | --- | --- |
| DEP-01 | G03 | canonical A06 qualification (no canonical payload in this environment) | carried |
| DEP-02 | G03 | actual model-runtime regression (requires torch/ultralytics) | carried |
| DEP-03 | G04 | approved alert-specific permission and scope authority contracts | carried |
| DEP-04 | G04 | authoritative health-fact provenance, incl. rejection of fabricated producer labels | carried |
| DEP-05 | G04 | mandatory node/scope correspondence, incl. refusal when scope is absent | carried |
| DEP-06 | G04 | notification authorization and claim validity at the real dispatch boundary | carried |
| DEP-07 | G04 | remaining producer/sensor/notification integration dependencies | carried |
| DEP-08 | G05 | in-process registry mutations carry no principal (proposed delta returned, not applied) | open-finding |
| DEP-09 | G05 | real inference over the shipped crop weights not executable here | environment-blocked |
| DEP-10 | G05 | no physical transport exists; disabled adapter remains the production default | by-design |

## Deltas returned to Central (not applied)

1. **CP02** — `api/unified_workflow.py` imports `rules.*` directly, so the external workflow endpoint
   ignores the active `rule1` selection. Proposed delta + consumer-impact analysis in
   `run_cp02()["bypass"]["proposed_delta"]`.
2. **CP05** — the accepted registries expose unauthenticated in-process mutators
   (`model_lifecycle.register/activate`, `core_component_registry.register/activate`). Proposed
   keyword-only `actor` parameter + `assets:write` enforcement when supplied; no signature break.

Neither delta was applied: both modify accepted components, which is outside this directive's change
boundary (`services/g05/**`, `tests/g05/**`, evidence).
