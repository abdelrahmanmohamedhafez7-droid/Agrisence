# F02-B3.1 bounded independent acceptance candidate

2026-11-26. **Ready for independent bounded review; not owner-accepted.** The detailed evidence, sixteen-transformation matrix, finding-by-finding dispositions, test commands and remaining limitations are in `M3_F_F02_B3_1_R2_C_PRIORITY_B_EVIDENCE.md`. Historical NOT READY evidence remains unchanged.

The candidate covers managed registry source normalization and current VPD; context-owned experimental light estimates and bounded daily history; synthetic linear calibration and changed-coefficient B2 binding replacement; pinned synthetic MQ ADC/circuit with managed ambient, fixed counter/flow and independently configured uncommissioned switches; and pinned synthetic linear/flow reference fits. Every integrated result is model-ineligible. Synthetic providers, fixture clocks, fixed classifications, static circuits and instruments are operator-trusted, not authenticated physical sources. Opaque references work only inside their context and are not persistent or reusable B4 authorization.

| Disposition | Scope |
|---|---|
| PA-03 | Bounded evidence, source roles, static/run context, owned intermediate results and typed rejection. |
| SM-R09 | Bounded fixed synthetic reference-instrument/linear fit context. |
| SM-R10 | Bounded fixed synthetic flow reference run, with actual managed pulse binding. |
| SM-R11 | Bounded fixed synthetic counter run and trusted classification, with actual managed identity/boot. |
| SM-R12 | Bounded synthetic ADC and circuit with managed ambient, owned resistance and experimental gas. |
| SM-R13 | Bounded context-owned execution and checked result/history correspondence; legacy offline math is non-authoritative. |
| SC-01 | Pinned versioned binding/policy association, 41→61 replacement and optional channel suspension. |
| SC-02 | Exact DLI-to-upstream PPFD profile association; alternative and mixed estimates reject. |
| SC-03 | Explicit roles, static/configuration and run evidence, quality, incomplete DLI and result checks. |

Physical device calibration, calibration reference traceability, sensor accuracy, physical commissioning and actuation remain unverified or unauthorized. In particular, MQ is an experimental synthetic ammonia fit, not verified CO2; estimated PPFD/DLI is not a verified physical PAR measurement; N/P/K remains device-reported, not laboratory plant availability. B3.2 must determine scientific/model feature compatibility and restore the supported ML runtime before rerunning the previously failed Rule 3 ML tests. `M3-B-RUNTIME-EXCEPTION-001` remains open.

F01 has not been changed. Raw Modbus register tuples, discrete switches and interval counters need an explicitly reviewed B4 typed-event contract, production authentication, transaction-time authorization, durability and replay/deduplication before ingestion. There is no durable observation store, live authority-update watcher, production signing or anti-rollback. Operator must close/recreate a context when authority changes. No assumption is made about malicious unrestricted Python/database access.

```text
F02_B2=OWNER_ACCEPTED_BOUNDED_SIMULATION_REGISTRY_AND_SESSIONS
SHARED_MEASUREMENT_CONTEXT=COMPLETE_BOUNDED_REFERENCE
TRUSTED_HISTORICAL_CAPTURE=COMPLETE_BOUNDED_REFERENCE
TRUSTED_MQ_INTEGRATION=COMPLETE_BOUNDED_SYNTHETIC_REFERENCE
COUNTER_AND_FLOW_INTEGRATION=COMPLETE_BOUNDED_FIXED_SYNTHETIC_RUN
FLOAT_SWITCH_INTEGRATION=COMPLETE_BOUNDED_UNCOMMISSIONED_REFERENCE
REFERENCE_CALIBRATION_RUNS=COMPLETE_BOUNDED_FIXED_SYNTHETIC_RUNS
UNIFIED_RESULT_ENVELOPE=COMPLETE_BOUNDED_REFERENCE
SENSOR_PROFILE_REPLACEMENT=COMPLETE_BOUNDED_SYNTHETIC_REFERENCE
PA_03=BOUNDED_CANDIDATE_PENDING_REVIEW
SM_R09=BOUNDED_CANDIDATE_PENDING_REVIEW
SM_R10=BOUNDED_CANDIDATE_PENDING_REVIEW
SM_R11=BOUNDED_CANDIDATE_PENDING_REVIEW
SM_R12=BOUNDED_CANDIDATE_PENDING_REVIEW
SM_R13=BOUNDED_CANDIDATE_PENDING_REVIEW
SC_01=BOUNDED_CANDIDATE_PENDING_REVIEW
SC_02=BOUNDED_CANDIDATE_PENDING_REVIEW
SC_03=BOUNDED_CANDIDATE_PENDING_REVIEW
F02_B3_1_R2_C=READY_FOR_INDEPENDENT_REVIEW
F02_B3_1=READY_FOR_BOUNDED_INDEPENDENT_ACCEPTANCE
F02_B3_2=NOT_STARTED
MODEL_FEATURE_COMPATIBILITY=PENDING_B3_2
RULE3_FULL_ML_REGRESSION=FAILED_ENVIRONMENT_PENDING_RERUN
F02_B4=NOT_STARTED
SENSOR_CALIBRATION=PHYSICAL_VERIFICATION_PENDING
PHYSICAL_ACTUATION=NOT_AUTHORIZED
MERGE=NOT_AUTHORIZED
```
