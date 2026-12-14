# CP01 execution and verification record

**Date:** 2026-12-14 UTC
**Writer:** `arena/f1a30657-agrisence`
**Entry commit/tree:** `3649cc69e16ecd49d80ca08a0bf806738a1f888f` / `f41eca13b8091dca88b2c2395d10127f47ee8036`
**Target root:** `/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2`
**Runtime:** see `RUNTIME_ENVIRONMENT.txt`.

## Commands and final full-suite result

Executed from the target root with no project dependency installation and no bytecode cache writes:

```sh
cd /home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
PYTHONDONTWRITEBYTECODE=1 /usr/bin/python scripts/parallel/p7_alerts_notifications/run_tests.py --junit docs/M3/parallel/P7-alerts-notifications/evidence/CP01/adapter-tests.junit.xml
```

The shell redirected stdout/stderr to `adapter-tests.log`, recorded the command exit code in that log, and returned exit code **0**. JUnit suite totals: `tests=22`, `failures=0`, `errors=0`, `skipped=0`. The log's `SHELL_COMMAND_EXIT_CODE=0` and runner's `EXIT_CODE=0` are both recorded. The final full-suite run was after the causal mutation had been restored.

Exact node IDs from the final run:

```text
test_adapter.AdapterTests.test_ack_read_and_mute_are_inert_interaction_intents
test_adapter.AdapterTests.test_acknowledged_command_is_not_resolution_evidence
test_adapter.AdapterTests.test_adapter_imports_no_io_provider_or_production_route
test_adapter.AdapterTests.test_bad_optional_candidate_does_not_mutate_an_independent_candidate
test_adapter.AdapterTests.test_candidate_key_matches_contract_vector
test_adapter.AdapterTests.test_command_ack_is_not_measured_flow
test_adapter.AdapterTests.test_conflicting_same_identity_has_same_key_but_distinct_fingerprint
test_adapter.AdapterTests.test_delivery_evidence_stages_remain_distinct
test_adapter.AdapterTests.test_distinct_source_events_are_not_ordered_or_erased_by_the_adapter
test_adapter.AdapterTests.test_each_scope_dimension_is_required_and_unverified
test_adapter.AdapterTests.test_exact_replay_produces_equal_deterministic_candidate
test_adapter.AdapterTests.test_f02c_vocabulary_rejects_unapproved_normal_alias
test_adapter.AdapterTests.test_indicator_colour_is_unavailable_until_p4_reconciliation
test_adapter.AdapterTests.test_interaction_rejects_resolution_and_malformed_actions
test_adapter.AdapterTests.test_offline_liveness_is_not_promoted_to_stopped
test_adapter.AdapterTests.test_provider_error_is_not_delivery
test_adapter.AdapterTests.test_resolution_fails_closed_without_approved_recovery_contract
test_adapter.AdapterTests.test_synthetic_camera_source_stays_unclassified
test_adapter.AdapterTests.test_unknown_and_unavailable_freshness_are_not_normal
test_adapter.AdapterTests.test_unknown_liveness_remains_unknown_and_unclassified
test_adapter.AdapterTests.test_unrecognized_delivery_claim_is_unknown_not_delivered
test_adapter.AdapterTests.test_upload_evidence_is_not_inference_or_diagnosis
```

## Causal mutation — fail, restore, pass

The exact command executed from the target root was:

```sh
cd /home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
PYTHONDONTWRITEBYTECODE=1 /usr/bin/python scripts/parallel/p7_alerts_notifications/mutation_probe.py
```

The driver captured each subprocess command, output, JUnit, and exit code in `mutation-probe.log`:

1. Baseline target `test_adapter.AdapterTests.test_candidate_key_matches_contract_vector`: **1 node, pass, exit 0**.
2. Temporary mutant changed only `digest = hashlib.sha256(identity_bytes).hexdigest()` to append `b"|P7-CP01-CAUSAL-MUTANT"`: the same target failed at its expected `assertEqual` vector with an `AssertionError`; **1 failure, 0 errors, 0 skips, exit 1**. This is the intended causal failure, not a setup/import error.
3. The `finally` restore wrote the exact original source bytes. `ORIGINAL_SOURCE_SHA256` and `RESTORED_SOURCE_SHA256` both equal `3eb90d1ff577ab876171b43838984d0b505b07a2078b93c8b22220aa3ce561bc`; `RESTORE_BYTE_IDENTITY=TRUE`.
4. Post-restore target: **1 node, pass, exit 0**. The driver exited `0` only after proving the intended mutant assertion failure, byte-identical restoration, and restored-test pass.
5. The separate final full suite then ran again and passed all 22 nodes, exit `0`.

JUnit artifacts: `mutation-baseline.junit.xml`, `mutation-mutant.junit.xml`, `mutation-restored.junit.xml`; full-run JUnit: `adapter-tests.junit.xml`. They are preserved alongside text logs.

## Isolation and test limits

- All CP01 adapter tests are pure in-memory values; they use no database, filesystem fixture, external service, broker, route, provider, hardware, or persistent/shared test resource.
- The test runner uses Python's standard-library `unittest`; `pytest` was absent. No packages, system libraries, or project requirements were installed.
- No broader existing pytest suite, canonical runtime, cross-language parser, MQTT, real camera/image/inference, live notification, physical, or production qualification was run.
- This result is bounded development evidence on the measured local substitute runtime. It is not Independent Central review or P7/G04 acceptance.
