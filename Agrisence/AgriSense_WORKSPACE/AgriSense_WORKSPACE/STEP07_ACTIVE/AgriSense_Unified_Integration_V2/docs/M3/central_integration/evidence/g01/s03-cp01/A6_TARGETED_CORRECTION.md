# S03-CP01 — targeted A6 correction (all six reproduced defects accepted)

Subject: `services/g01/sqlite_open_reconciliation.py` (S02 blob `0c7df7ff…`).
Correction replaces it with an R2 reconciler that keeps the conservation
predicates and closes the six defects Central reproduced.

All six are **accepted as defects**; none is disputed. Each has a causal
control that fails on the S02 predicate and passes after the correction. The
previous 21 A6 test identities are preserved by name; new controls are added.

| id | reproduced defect | causal control | corrected predicate |
|---|---|---|---|
| C01 | empty population accepted | `test_c01_empty_population_is_rejected`, `…_without_governed_population_is_rejected`, `…_without_trust_anchor_is_rejected` | `vacuous_population`; `anchor` and `expected` are mandatory arguments, so a verdict cannot be produced without provenance and a governed population |
| C02 | whole child-pair disappearance undetected | `test_c02_complete_child_pair_disappearance_is_rejected`, `test_c02_root_count_matching_is_not_population_conservation` | set equality against `ExpectedPopulation.operation_ids` **plus** `child_count`; root count alone is explicitly insufficient |
| C03 | multiple attestations per observation accepted | `test_c03_excess_attestation_for_one_observation_is_rejected`, `test_c03_semantic_duplicate_attestation_is_rejected` | `excess_attestation_cardinality`: exactly one attestation per successful open; a semantic duplicate with a fresh identifier is still excess |
| C04 | failure record on a successful open accepted | `test_c04_failure_record_on_successful_open_is_rejected`, `test_c04_missing_failure_record_is_rejected` | a record must reference an observation whose observed outcome is `failed`, and every failed open must have exactly one record |
| C05 | malformed identifier raised `TypeError` | `test_c05_malformed_fields_never_raise_typeerror` (9 parametrisations), `test_c05_malformed_failure_and_attestation_records_never_raise` | every field is type/domain validated **before** hashing, comparison, sorting, indexing or serialisation; malformed input becomes a recorded `malformed_record`, never an escaping exception |
| C06 | caller-supplied `approved_by` string converted a mandatory failure into an approved negative | `test_c06_self_declared_approval_is_not_accepted`, `test_c06_approval_requires_the_trusted_authority_token`, `test_c06_a_caller_string_cannot_reclassify_a_mandatory_failure` | approval comes only from `NegativeApprovalRegistry`, which registers cases behind the campaign authority token; the retired `approved_by` surface no longer exists, and declaring an expectation in the population does not approve it (`unapproved_negative_population`) |

## Additional hardening required by the directive

* **Authenticity bound to the instrumentation.** `ManagedSqliteOpener.anchor()`
  issues a `TrustAnchor` over the trace tokens it actually produced. A public
  dataclass carrying the correct producer string but an unissued token is
  refused (`unauthenticated_observation`); a second opener with the same
  campaign id is also refused. The producer string alone proves nothing.
* **Exact linkage.** Campaign and process are compared across anchor,
  observation and attestation (`campaign_mismatch`,
  `wrong_process_attribution`); parent/child referential integrity is enforced
  (`orphan_child`, `parent_attribution_mismatch`).
* **Automatic failure propagation.** `qualify_campaign()` is the mandatory
  enclosing boundary and always folds `opener.stage_failures` into the verdict,
  so a caller cannot obtain a pass by omitting `ProducerGuard.apply()`.
* **Semantic duplicates at record level.** Duplicate observation identifiers,
  duplicate attestation identifiers and two records for one failed observation
  are all defects.
* **No reclassification.** An authoritative mandatory failure can only be
  approved by the registry; there is no string, header or population entry that
  changes its classification.

## Integration defect also corrected

`storage_adoption.py` previously opened `sqlite3.connect` directly while
`ManagedSqliteOpener` opened its own probe connections — the probes were not
production-path coverage. It now performs its real identification, migration and
source-identification work through `opener.managed_connection(...)`, so the
reconciled population **is** the set of operations the adapter actually ran, and
a failed managed open is observed as a failure rather than lost.

The disposable-subject guard no longer accepts a `p5-` name prefix as
provenance: it requires an allocation recorded by this campaign, containment
after symlink-resistant resolution, matching owner uid, a private (0700) root,
and refuses symlinked subjects, symlinked roots and wrong-owner roots. The guard
now covers the backup and restore entry points as well.

Provenance is no longer a dynamic hash of whatever bytes are present: it is
compared against the immutable imported identity register
(`G01_P5_IMPORT_MAP.json`) via `verify_provenance()`, and a present-bytes
recompute is kept only as a drift detector.

## Result

`pytest tests/g01/` → **117 passed, 0 failed, 0 errors, 0 skipped** (raw JUnit:
`s03-cp05/junit-g01-s03.xml`).

Residual: `A6_INT_01` remains `IMPLEMENTED_CANDIDATE` / `HOST_TESTED`;
`NATIVE_QUALIFIED=FALSE` because the qualified C13 runtime was not reached in
this checkpoint. `A5_R1_Q02` remains unqualified. `A06` and `A6_INT_01` are
different subjects and are not conflated.
