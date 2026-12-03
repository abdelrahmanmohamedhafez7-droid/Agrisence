# FC01–FC05 Final Source-Derived Crosswalk

Every row names exact source and exact executed evidence. A static source reading
is never promoted to an executed PASS.

## FC01 — Field identity and dimensions

| Field | Value |
|---|---|
| Identity carriers | `rules/common.py::Reading`, `::Result`; typed B3.1 objects in `preprocessing/feature_compatibility.py` |
| Identity rule | `assess_candidate` compares `kind`/`unit`/`stage`; a typed object is never converted to a numeric value |
| Dimensions | `contracts[feature]['quantity']` + `['unit']` resolved by `_feature_matrix()` |
| Diagnostics vs authority | Dimensional match yields a `CompatibilityDecision` that is **diagnostic only** — `test_exact_dimensions_are_not_model_authority_and_original_identity_retained` |
| Executed evidence | `test_f02_b3_2_feature_compatibility.py` (46-case consumer-boundary run) |

## FC02 — Wire and normalized units

| Field | Value |
|---|---|
| Wire unit | Declared on the incoming channel revision: `iot_channel_revision.declared_unit` |
| Normalized unit | `rules/common.py::convert_unit`, `::to_vwc_pct` |
| Interchangeability | `kind == expected_kind and (unit == expected_unit or exact_ec_conversion)` — only the reviewed exact EC conversion (`dS/m` → `µS/cm`) is dimensional |
| Negative evidence | `test_quantity_and_unit_are_not_interchangeable` |
| No invented conversion | `test_dli_and_soil_method_are_not_implied_by_dimensions` |

## FC03 — Input/output shapes

| Field | Value |
|---|---|
| Accepted shapes | `guard_consumer_evidence` walks dicts, lists, tuples and existing `Reading`/`Result` carriers |
| Unknown paths | Remain **unknown** — the map covers only known field names/positions |
| Rejection shape | `EvidenceNotEligible` carries a path and an independent `CompatibilityDecision` retaining the **same object** |
| Evidence | `test_actual_mapping_and_merge_reject_evidence_objects`, `test_unknown_training_semantics_remain_unknown` |

**Documented limit:** not resistance to arbitrary malicious Python, arbitrary custom
object wrappers, or provenance deliberately stripped into a scalar.

## FC04 — Supported consumer mappings

| Consumer | Entry point |
|---|---|
| `rule5` | `agrisense/rules_bridge.py:89` |
| `irrigation` | `api/unified_workflow.py:363` |
| `rule1` | `api/unified_workflow.py:1140` |
| `nutrition` | `api/unified_workflow.py:1174` |
| `texture` | `api/unified_workflow.py:1188` |

## FC05 — Applicable environment and crop

| Field | Value |
|---|---|
| Environment | Open field vs greenhouse drives whether climate/Rule3 participates |
| Crop | `test_unknown_crop_does_not_fall_back_to_tomato_model`; unsupported crop has no fallback |
| Scope | `farm`/`plot` carried through the decision; credential/scope authority in `f02_registry` |
| Evidence | CF05 executed group (44 passed) + `test_unsupported_disease_crop_has_no_fallback` |

## Active and rollback component versions

| Component | Active | Rollback |
|---|---|---|
| Rule2 | `rule2_comprehensive_v3` | `rule2_comprehensive_v2` |

Source: `config/core_component_registry.json`. Preserved unchanged.

## Quality, scope, source, time and profile predicates

| Predicate | Enforcement |
|---|---|
| Quality | `verification_status` on the channel revision; unverified stays unverified |
| Scope | `test_scope_rejected_before_db_access_all_pump_boundaries` |
| Source | `test_weather_location_from_trusted_farm_config`; `test_request_override_of_pinned_trusted_scope_rejected` |
| Time | CF06 executed group (15 passed); stale/future never eligible to score |
| Profile | `test_scope_quality_profile_and_future_are_checked_without_invented_freshness` |

## Missing, unsupported and degraded outcomes

| Outcome | Behaviour | Evidence |
|---|---|---|
| Missing climate | Does **not** suppress independent Rule4 | `test_unavailable_climate_does_not_suppress_independent_rule4` |
| Unsupported crop model | Does **not** block real independent Rule4 | `test_unsupported_crop_model_does_not_block_real_independent_rule4` |
| Missing disease inference | Preserves unrelated monitoring | `test_unavailable_disease_inference_preserves_unrelated_monitoring` |
| Contradictory float states | Cannot become tank percentage | `test_contradictory_and_missing_float_states_cannot_be_tank_percentage` |

## Legacy compatibility versus trusted typed authority

| Path | Claim |
|---|---|
| Legacy scalar | Preserved, labelled `legacy_scalar_unverified`; **no** physical eligibility, **no** actuator authorization |
| Trusted typed | Authorization requires source-authorized typed evidence; synthetic B3.1 is not authority |
| Evidence | `test_existing_cycle_exposes_unverified_legacy_disposition`, `test_legacy_status_does_not_claim_fixture_or_physical_proof` |

## Positive dimensional diagnostics versus physical authority

Dimensions matching is a **diagnostic**. It never creates model authority, planting
clearance or actuator permission —
`test_exact_dimensions_are_not_model_authority_and_original_identity_retained`,
`test_constructed_simulation_claims_never_authorize`.

## Explicit non-claims

No calibration, sensor capability, threshold or model feature is invented anywhere
in this crosswalk. No static inspection is reported as an executed PASS.
