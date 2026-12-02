# A6-CP01-R2 Correction Crosswalk

Final candidate: `400b2919049194a554a9699429a2dee397d61660`
Tree: `116dbd0596bad31d3c0fa6642188a843b52f6af8`
Candidate parent: `a319fd11adf1cf8e0d257b4bf35104e93b3100a2`.
R2 start (published R1 evidence): `48023032c31372e865f23dc410cdb60a751e1373` /
tree `e996700de8a07e3c09c0a8016018acb9b6f13e8c`.

Only the R01 residual was reopened. R02–R04 behavior was retained without
reopening. The final authoritative run collected, ran, and passed 132 tests
with zero failures, errors, skips, expected failures, unexpected successes,
or warnings. Its execution record, raw JSONL, observation payloads, causal
controls, protected metadata, and post-gate evidence are in this directory.

## R01 residual findings and closures

| Finding | Changed source paths / functions | Causal test identities | Evidence |
|---|---|---|---|
| A6-R01-A literal protected ancestors | `feasibility/run_checks.py` `protected_state_entry_gate`, pre/post canonical metadata baseline; `feasibility/common/isolation.py` `_walk_literal_path`, `validate_protected_state`, `metadata_only`, `protected_metadata`, `validate_private_destination` literal ancestor checks | `ProtectedStateGateTests.test_complete_absence_is_accepted`, `.test_canonical_existing_parent_absent_file_accepted`, `.test_legitimate_absent_components_handled_without_creation`, `.test_existing_symlink_ancestor_with_absent_final_rejected`, `.test_dangling_ancestor_rejected`, `.test_invalid_ancestor_type_rejected`, `.test_traversal_and_noncanonical_ancestors_rejected`, `.test_existing_database_rejected_before_connection`, `.test_dangling_symlink_not_treated_as_absent`, `.test_directory_at_database_path_rejected`, `.test_each_sidecar_rejected`; `RunnerBoundaryCausalTests.test_runner_entry_gate_rejects_protected_decoy`, `.test_protected_metadata_baseline_is_like_for_like` | `entry-gate-controls.json`, `protected-ancestor-controls.json`, `protected-integrity-before.txt`, `protected-integrity-after.txt`, `execution-record.json`; pre-correction symlink/dangling ancestors accepted |
| A6-R01-B validation before allocation, explicit assignment, exact cleanup | `feasibility/common/isolation.py` `validate_private_destination`, `_register_allocation`, `_validate_assignment_registered`, `allocate_private_root`, `allocate_evidence_destination`, `remove_private_root`, `validate_removed_assignment`; `feasibility/run_checks.py` allocation/registration ordering and assignment-bound cleanup | `PrivateDestinationTests.test_valid_destination_positive_control`, `.test_repository_destination_rejected`, `.test_traversal_rejected_without_creation`, `.test_symlinked_parent_rejected_without_target_creation`, `.test_dangling_alias_rejected`, `.test_existing_regular_file_as_directory_rejected`, `.test_existing_unsafe_permissions_rejected`, `.test_registered_assignment_cleanup_positive_control`, `.test_remove_private_root_refuses_unassigned_directory`, `.test_replaced_root_identity_rejected`, `.test_removed_assignment_cannot_authorize_substitute`, `IsolationEnvironmentTests.test_decoy_isolation_controls` | `destination-controls.json` (valid existing forbidden parent; rejected child never created; parent unchanged), `cleanup-authority-controls.json` (unregistered prefix directory and replacement inode preserved), `root-allocation-identities.json`, `isolation-attestation.json` |
| A6-R01-C independent complete observation and strict one-to-one accounting | `feasibility/common/isolation.py` audit hook, `configure_connection_observation`, `enable_connection_observation`, `dump_process_observations`, `load_observation_directory`, `merge_observation_payloads`, `connect_in_memory_reference`, `connect_synthetic`, `_connect_validated`, `_validate_open_record`, `_validate_attestation_record`, `reconcile_connection_accounting`, disjoint successful/failed populations and conservation identity; `feasibility/run_checks.py` observation merge and evidence population; `feasibility/storage/interrupt_worker.py` child observation; `feasibility/storage/migration_experiment.py` explicit in-memory reference; `feasibility/tests/test_storage_feasibility.py` child observation environment | `CompleteConnectionBoundaryTests.test_initial_reopen_and_distinct_connection_identities`, `.test_pre_sqlite_rejection_is_not_an_open_failure`, `.test_actual_sqlite_open_failure_is_distinct`, `.test_attestation_failure_prevents_pass`, `.test_accounting_reconciliation_detects_unmatched_records`; `StrictReconciliationCausalTests.test_valid_pair_positive_control`, `.test_unmatched_attestation_rejected`, `.test_unexplained_observed_persistent_connection_rejected`, `.test_live_and_disk_mirror_observations_not_double_counted`, `.test_population_conservation_identity`, and all mutation controls; `ProcessInterruptionTests.test_subprocess_interruption_before_commit_leaves_legacy_state` | `observed-connection-calls.jsonl` (174 actual calls), `connection-accounting.jsonl`, `database-attestations.jsonl` (81 probe/106 total attestations), `test-results/test-local-accounting/records.json`, `test-results/observations/` (runner + child), `connection-accounting.json` (PASS, conservation 174=107+65+2), `connection-population-definition.json` |
| A6-R01-D non-vacuous post-gate causal control | `feasibility/run_checks.py` `_mandatory_post_gate`, bounded synthetic-only selftest seam requiring disposable repository and matching config/CLI identity, mandatory pre-serialization execution; `feasibility/tests/test_isolation_controls.py` real runner entry/producer/failure/exit control | `RunnerBoundaryCausalTests.test_successful_producer_cannot_override_failed_post_gate` (valid entry, producer PASS, intended post-gate failure, exit 1), `.test_runner_success_positive_execution_control` (valid entry, producer PASS, post-gate PASS, exit 0), `MandatoryPostGateTests.test_post_gate_rejects_changed_head_and_dirty_state`, `.test_runner_rejects_unexpected_protected_state_before_dispatch` | `post-gate-causal-controls.json`; `post-gate-controls.json`; `execution-record.json` `mandatory_post_gate=PASS`; `execution-exit-codes.json` producer/logging/wrapper/enclosing all 0 |

## Accounting correction details

The final successful population is disjoint from attempted-but-failed opens:

- 109 recorded open attempts:
  - 107 successful persistent opens, comprising 81 authoritative-probe opens
    and 26 test-local opens;
  - 2 observed actual SQLite open failures, both deliberately induced with
    permission-denied regular files;
- 106 persisted attestations:
  - 81 authoritative probe opens, including 1 child-process open;
  - 25 test-local successful opens, plus 1 deliberately induced
    `attestation_failure` caused by an unavailable attestation destination;
- 65 explicit in-memory structural-reference connections;
- 174 actual `sqlite3.connect` calls and 172 successful handles;
- 6 pre-SQLite rejected requests, which never reached SQLite and are not
  counted as actual open failures;
- conservation identity: 174 = 107 successful persistent + 65 in-memory + 2
  failed opens; `population_conservation.holds=true`.

All duplicate, unmatched, contradictory, invalid-required-field, main identity,
foreign-key, and observation-linkage counts are zero. The runner observation,
test-local JSONL, child observation payloads, and in-memory references are
correlated one-to-one; the mirrored runner disk payload is deduplicated, while
the distinct child observation payload is retained.

## Candidate lineage and preserved attempts

No history was amended. R2 candidate commits in order:

1. `109db6c2448b47aa7f6718d7e15f9a6b5ff947e9` — initial R01 implementation.
2. `3d15bf88dc06034659f216aafb2aa3ce0cfe569d` — canonical protected-metadata
   baseline correction.
3. `a319fd11adf1cf8e0d257b4bf35104e93b3100a2` — live/disk observation census
   deduplication.
4. `400b2919049194a554a9699429a2dee397d61660` — final disjoint
   successful/failed population accounting and mirrored in-memory/pre-rejection
   deduplication.

Attempts preserved under `failed-attempts/`:

- `attempt-00-protected-metadata-baseline`: candidate `109db6c…`; 129/129
  producer tests passed, but the mandatory post gate compared R01-A's rich
  absence observations to the canonical lstat baseline and exited 1. Real
  postcondition defect; fixed in `3d15bf8…`. No protected material appeared.
- `attempt-01-superseded-mirrored-census`: candidate `3d15bf8…`; 130/130 and
  exit 0. Preserved because mirrored live/disk observations were later found
  to double-count the connect census. Fixed in `a319fd1…`.
- `attempt-02-superseded-mirrored-pre-rejections`: candidate `a319fd1…`;
  131/131 and exit 0. Preserved because mirrored in-memory references and
  pre-SQLite rejections were still double-counted in runner finalization.
  Fixed in `400b291…`.
- Final authoritative execution: candidate `400b291…`; 132/132, exit 0,
  mandatory gates PASS, exact disjoint populations, conservation holds.

## Scope preservation

R02 composite tenant/node relationship, R03 exact resource/purpose
authorization and human/device separation, and R04 complete migration-state
validation are unchanged. Their existing tests remain in the authoritative
run and pass. CP01 and CP01-R1 evidence, packets, failed attempts, and
manifests are unchanged. No production authorization, storage, migration, or
scientific artifact was modified or imported.
