# F02-B3.2 matrix-driven integration checkpoint — NOT READY

Starting commit `eb349ccd5772ff2aa230907c596ee5a3ba8b008e`; B3.1 owner acceptance remains bounded to simulation/reference. This is an incremental checkpoint, **not** an acceptance candidate. The requested matrix-first sequencing is not complete: the tracked matrix and the connected paths are explicitly partial and must be completed before declaring integration readiness. Prior evidence, NOT READY results and constraints remain in force.

## Field inventory and mapping

`config/f02_b3_2_feature_contracts.json` is schema-versioned and declares `PARTIAL_NOT_COMPLETE_NOT_AUTHORITY`. `scripts/generate_f02_b3_2_partial_matrix.py --check` checks reproducibility from the existing inventories and model metadata; it is a data generator, not another registry or scientific authority. It generates 120 current-code tomato CatBoost names and 122 cucumber names from ten raw features, and contains diagnostic quantity/unit contracts and explicit consumer/path alias patterns for a subset of Rule 1/2/3/4, greenhouse, irrigation simulation and ventilation. `preprocessing/feature_compatibility.py` now resolves these patterns rather than its previous field-substring heuristics, and retains the existing independent assessments and original evidence object.

`tests/test_f02_b3_2_matrix.py` checks actual engineering arithmetic and order against current code, metadata and cucumber manifest, not a claim about undocumented artifact training semantics. It verifies lux differs dimensionally from PPFD; synthetic lux-to-PPFD and irradiance estimates retain their conversion identity and coefficient and are never physical-model eligible. Native lux, DLI and true Iglob remain distinct diagnostic quantities. It checks selected nested aliases and unknown paths, not exhaustive paths or all light stages, methods, coverage and provenance combinations.

**Still missing:** complete 11-family field-level contracts including disease/Rule5 image, class, confidence, fusion and availability; Rule2 v3 criteria and all positions; Rule3 forecast, VPD and DLI coverage; Rule4, controller and workflow state/configuration fields; GRU/persistence and every model input/source/method/quality/scope/time requirement; exact required/optional and failure behavior per path; complete explicit mapping without unknown known fields; training semantics where not documented must remain unknown. The current generic contract fields are placeholders, not proof of those obligations. The cucumber manifest has opaque target-specific labels: current implementation's order is tested but is not silently equated to undisclosed training semantics. Independent compatibility axes and all six journeys across the requested variants remain incomplete. No newly generated matrix record grants physical authority.

## Actual consumer paths and limitations

* `evaluate_preplanting` narrowly separates direct B3.1-typed N/P/K in `soil.measurements` as optional unavailable readings, retains the original decision/evidence in-process, and reports path, reasons and dimensional status; it does not extract their numbers. If the same raw register is present, it does **not** discard the typed value and falls closed, so a rejected value cannot be silently replaced. Other nested shapes remain fail-closed. Four real open-field/greenhouse preplanting journeys demonstrate remaining pH assessment and no actuation. These tests do not establish all required/optional independence cases; output does not serialize the full original evidence.
* Public irrigation simulation and ventilation entry points reject typed evidence before legacy arithmetic; tests exercise the real entry points. The Rule4 guard was moved to the public boundary after the first new test exposed an earlier simulation-profile error masking the diagnostic. No pinned Rule1/2/3/4 artifacts, registry entries, policy thresholds or scientific parameters changed. Monitoring's Rule1 component-selection semantics are unchanged.
* Earlier adapter, disease and six scalar journey checks remain in `M3_F_F02_B3_2_CONSUMER_INTEGRATION_EVIDENCE.md`; they do not prove all required journeys or that every applicable consumer handles optional failure independently. Legacy scalars are unverified, not model/actuator authority; B3.1 objects cannot authorize physical execution. B4 must recheck in its own event transaction.

## Local supported-runtime regression

Preflight `bash scripts/f02_b3_2_runtime/runtime.sh --preflight` exit 0, pip check clean, freeze unchanged (`75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`). The process environment and commands below are the same as the previous evidence; each invocation used its own temporary SQLite DB and the Torch-first import plugin. Logs in `evidence/f02-b3-2-matrix/`; all final test commands exit 0. Times are pytest / shell wall seconds. Concurrent tests affect wall times. All groups had the same one Starlette/httpx deprecation warning.

| Group | Passed / skipped | pytest / wall |
|---|---:|---:|
| Matrix + adapters + soil + journeys + disease | 133 / 0 | 2.94 / 7.438 |
| Exact eight former failures + cucumber routing | 9 / 0 | 11.76 / 18.178 |
| Reconstructed Rule3 + routing | 136 / 0 | 12.09 / 17.742 |
| Real climate/disease, startup orders, workflows | 146 / 0 | 46.80 / 52.669 |
| B3.1 numerical/sensor | 603 / 0 | 37.08 / 41.649 |
| B2/persistence | 341 / 0 | 26.45 / 30.872 |
| F01/IoT | 612 / 0 | 2.23 / 6.421 |
| Full `tests tests_disease` | 3228 / 1 | 147.31 / 153.686 |

The full skip is the pre-existing `tests_disease/test_integration_contracts.py::test_missing_ultralytics_never_silent_classifier_fallback`, conditional on Ultralytics installation. Historical Rule3 132-node selection is unavailable; this reconstructed set is not claimed identical. Exact environment, test selections and eight node IDs are in `M3_F_F02_B3_2_CONSUMER_INTEGRATION_EVIDENCE.md` and `M3_F_F02_B3_2_EXECUTION_CONTINUATION_EVIDENCE.md`. This checkpoint used those same commands with `tests/test_f02_b3_2_matrix.py` prepended to the first group; all other commands are unchanged. Initial new focused run returned 1 failed/84 passed because the simulation guard was inside the implementation after the public profile check; moving the guard to the public entry then produced 85 passed (the smaller focused group) and the final results above. A first post-test hash-report command had exit 1 due to a reporting-script `KeyError: versions`; the corrected registry enumeration matched all six starting hashes. Neither failure was hidden by a test skip.

Before/after checks: 26 protected scientific artifact hashes all matched, all six registered active/rollback component hashes matched, and registry, downstream Rule2 and inventory SHA identities remain `f3e2ebe7ea5e1e6d58ebfa6b4df7a07373480fc124594815f32f9635026c891b`, `594dbeba6ebc4591616bb15a271072e49c38e413b2cf907fbfba7219f78c565b`, and `8c6f3c2cca60fcd2dd66f3256aa98483d47b589431913b806a5c55bcc997adbf` respectively. Evidence files contain preflight, pip freeze/check and hash results. No clean-host reproduction occurred; archive checks from the prior checkpoint are not a substitute for it.

## Disposition

```text
F02_B3_1=OWNER_ACCEPTED_BOUNDED_SIMULATION_REFERENCE
FC_01=PARTIAL FC_02=PARTIAL FC_03=PARTIAL FC_04=PARTIAL FC_05=PARTIAL
CI_01=PARTIAL CI_02=PARTIAL CI_03=PARTIAL CI_04=PARTIAL
RT_01=ARCHIVE_CHECKS_PREVIOUSLY_EXERCISED RT_02=PARTIAL_CLEAN_HOST_UNVERIFIED
MODEL_RULE_FEATURE_MATRIX=INCOMPLETE
SIX_JOURNEY_COMPATIBILITY=PARTIAL
M3_B_RUNTIME_EXCEPTION_001=OPEN
F02_B3_2=NOT_READY
F02_B4=NOT_STARTED
PHYSICAL_ACTUATION=NOT_AUTHORIZED
```

Next: finish the field matrix first, test exhaustive deterministic aliases and positional/nested paths against real consumer signatures and implementations, then complete consumer boundaries and all six evidence-aware journeys/independence cases before final regressions and independent review. No purchase, commissioning, production deployment, merge or runtime-exception closure is implied.
