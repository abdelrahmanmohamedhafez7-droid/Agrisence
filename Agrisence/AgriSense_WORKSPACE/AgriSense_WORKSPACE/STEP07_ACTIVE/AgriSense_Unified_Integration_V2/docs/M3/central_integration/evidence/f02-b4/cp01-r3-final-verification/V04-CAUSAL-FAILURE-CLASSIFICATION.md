# CP01-R3 — V04 causal classification of the B3 failures

**CHECKPOINT** `F02_B4_CP01_R3_FINAL_VERIFICATION`

Central required the six-versus-seven discrepancy reconciled and each failure
classified with causal evidence, not with the assumption that "identical across
two runtimes" implies pre-existing. That assumption was indeed insufficient, and
this record does not rely on it.

## 1. Six-versus-seven reconciliation — exact

The two counts are **not** the same population, and R2's prose conflated them:

| Source | Scope | Count |
|---|---|---|
| R2 `RUNTIME-QUALIFICATION.md` | `test_f02_b3_2_s2_r1.py` alone | **6** |
| R2 `CP01-R2-PACKET.md` | broad sweep = `b3_1* + b3_2_s1* + b3_2_s2* + consumer_adapters + continuation + feature_compatibility` | **7** |

The seventh comes from a **different module**, `test_f02_b3_2_s2.py`, which the
narrow `s2_r1`-only run never collected. There was no arithmetic error and no
disappearing failure; R2 simply reported a 6 from one scope and a 7 from a wider
one without reconciling them. That is now stated explicitly.

## 2. The exact seven failing node identities

```text
tests/test_f02_b3_2_s2.py::test_engineered_feature_order_and_scaling_contract
tests/test_f02_b3_2_s2_r1.py::test_all_supported_wrappers_reject_at_actual_climate_boundaries[SourceEvidence]
tests/test_f02_b3_2_s2_r1.py::test_all_supported_wrappers_reject_at_actual_climate_boundaries[Quantity]
tests/test_f02_b3_2_s2_r1.py::test_all_supported_wrappers_reject_at_actual_climate_boundaries[MeasurementResult]
tests/test_f02_b3_2_s2_r1.py::test_all_supported_wrappers_reject_at_actual_climate_boundaries[SimulationEvidence]
tests/test_f02_b3_2_s2_r1.py::test_all_supported_wrappers_reject_at_actual_climate_boundaries[DailyIntegral]
tests/test_f02_b3_2_s2_r1.py::test_finite_s2_consumer_family_audit_and_category_mutation
```

The `s2_r1` module contributes 6 (five parameter cases plus one other node);
`s2.py` contributes 1.

## 3. The actual failing assertion — one root cause, not seven

Every one of the seven fails on an **import error**, not on a semantic assertion:

```text
E   ModuleNotFoundError: No module named 'numpy'
    preprocessing/feature_engineering.py:2
    models/prediction_pipeline.py:2
E   ModuleNotFoundError: No module named 'pandas'
    preprocessing/scaler_manager.py:3
```

The tests are not wrong; the runtime was incomplete. These modules import the
scientific stack at module scope, and R2's reconstructed 21-package freeze omitted
it. This is the direct consequence of the R2 freeze defect that Central corrected
in §4 of the assignment.

## 4. Causal proof by differential installation

Classification was established by **intervention**, which is stronger than
correlation across two runtimes:

1. Before: all 7 fail with `ModuleNotFoundError: numpy`.
2. Install `numpy==2.1.3` only, re-run the two representative nodes:
   * `test_engineered_feature_order_and_scaling_contract` — **now passes**;
   * `test_finite_s2_consumer_family_audit_and_category_mutation` — advances past
     numpy and fails on the **next** missing package
     (`AttributeError: module 'models' has no attribute 'prediction_pipeline'`,
     itself a consequence of the numpy import failing inside that module).
3. Install nothing further, run the parametrized climate-boundary node: it now
   fails on `ModuleNotFoundError: pandas` from `preprocessing/scaler_manager.py:3`.

Each step moves the failure to the next absent dependency. That is the signature
of a chain of missing packages, and it is not the signature of a source defect.

## 5. Disposition

| Failure | Disposition | Evidence |
|---|---|---|
| all 7 | **environment-related / unresolved pending the complete canonical freeze** | import errors only; differential installation advances the failure rather than fixing code |

**Not** classified as pre-existing. **Not** classified as B4-induced. **Not**
counted as passing. **Not** silently excluded.

Central's constraint is respected: a failure is not called pre-existing without
sufficient causal evidence, and here the evidence indicates the opposite — these
are blocked on runtime completeness, which the canonical build in this checkpoint
is intended to supply. They will be re-executed on the qualified runtime and their
disposition updated from measurement.

## 6. Is a B4-induced regression demonstrated?

**No.** None of the seven touches the executor, the sealed frame, the ingress
boundary or normalization. They exercise feature engineering, the prediction
pipeline, climate-boundary wrappers and the S2 consumer family — none of which the
R2/R3 source changes modify. No correction within B4 scope is indicated, and none
was attempted.
