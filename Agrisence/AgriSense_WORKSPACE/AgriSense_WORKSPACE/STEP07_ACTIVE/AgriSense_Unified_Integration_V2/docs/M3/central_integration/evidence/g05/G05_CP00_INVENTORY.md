# CP00 — capability inventory before any code was written

`services/g05/inventory.py::cp00_inventory()` (data: `campaign_summary.json` →
`results.cp00`).

## Result

| item | value |
| --- | --- |
| capabilities inventoried | **22** |
| entry points resolved | 22/22 (every dotted target imported and callable) |
| requirements mapped | MOD-01…MOD-12, all owned (`mod_coverage` all true) |
| duplication guard | `clean: true`, `findings: []` |
| lanes reused | model registry, component registry, workflow graph, sensor authority, persistence/A6, G01 identity, API |

The duplication guard is a static scan of `services/g05/**`: G05 may not define a registry, a
workflow engine, a database, or a plugin loader of its own. It found none, and none was added.

## The one thing the inventory refused to smooth over

The consumer-path audit (`rule_consumer_paths`) shows that only **`rule4`** reaches the R1–R5
implementations through the registry (`agrisense.rules_bridge.invoke`):

```
rules_invoked_through_registry: ["rule4"]
rule_modules_imported_directly: ["rules.common.Reading", "rules.nutrition_assessment.assess_nutrition",
                                 "rules.rule1_soil_analysis.analyze_soil",
                                 "rules.soil_texture.analyze_texture"]
bypass_present: true
```

`api/unified_workflow.py` imports `rules.*` directly, so activating a different `rule1` version in
the accepted registry does **not** change what the external workflow endpoint executes. CP02
therefore does not claim "actual consumer routing" for the HTTP path: it records
`api_ignores_active_rule1_selection: true` and returns the smallest proposed delta (below) to Central
instead of editing an accepted module.

## Boundaries respected

* no second registry, no replacement workflow engine, no shadow database authority, no generic
  arbitrary-code plugin loader;
* all copy-on-write work happens inside a private allocation, verified byte-identical on exit;
* the `config/*.json`, `models/`, `config/sensor_reference_profiles/`, `vendor/rules`, `rules/` and
  `components/` trees are carried into the allocation because the accepted engines resolve their
  paths from module-level roots — that coupling is recorded here rather than hidden.
