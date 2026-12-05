# Final Coordination Packet — F02_C_R3_FINAL_BOUNDARY_CLOSURE

Every value below was measured in this checkpoint. Nothing accepted from R2 is
re-presented as newly executed.

```text
CHECKPOINT=F02_C_R3_FINAL_BOUNDARY_CLOSURE

ENTRY_HEAD=b4840ae0d3a9f0c07afd409634200d6e259c9953
ENTRY_TREE=f2dfe4a6f479f4c7627aa291d5bbd0c6e256bb06
ACTUAL_REMOTE_ENTRY_HEAD=b4840ae0d3a9f0c07afd409634200d6e259c9953

RUNTIME_SURVIVAL=BOTH_PRESENT (/home/user/agrisence-a3/runtime and /home/user/.cache/agrisence-r3/runtime)
RUNTIME_RECOVERY_COUNT=0
RUNTIME_PRE_QUALIFICATION=CPython 3.12.12 / SQLite 3.50.4 / OpenSSL 3.0.20 / zlib 1.3.1 / GLVND 1.6.0
RUNTIME_POST_QUALIFICATION=SAME_RUNTIME; freeze 75d305cf, build-tools 60a5bf7f, pth 2638ce9e all reproduce
DISK_CAPACITY_DISPOSITION=4.0_GiB_FREE_AT_ENTRY; no new full clone created; verification used committed objects
```

Runtime digests were **regenerated**, not echoed: the package freeze hashed to
`75d305cf…` with 123 entries, the build-tools freeze to `60a5bf7f…`, the pth to
`2638ce9e…`, and GLVND reports `1.6.0` from its meson project info. No recovery was
needed and the allowance was not consumed.

## Gate A — historical and node-level disclosure

```text
GATE_A_HISTORICAL_RESOURCE_AUTHORIZATION=ORIGINATING_EVENT_RESOLVED_THEN_COMPARED
GATE_A_REVOKED_HISTORICAL_VALUE_NON_DISCLOSURE=NO_VALUE_UNIT_TIMESTAMP_OR_EVENT
GATE_A_MOVED_RESOURCE_NON_DISCLOSURE=SCOPE_MOVED_REFUSED
GATE_A_CURRENT_NODE_EVIDENCE_AUTHORITY=ORIGINATING_LIVENESS_EVENT_REVALIDATED
GATE_A_INVALIDATED_CLAIM_REDACTION=VALUE_AND_SOURCE_IDENTITY_WITHHELD
GATE_A_NODE_SCOPE_NON_WIDENING=FARM_PLOT_STILL_NARROWS
```

**A1.** The R2 code consulted `scope.historical` and emitted the stored last-known
value; the comment claimed current-scope authorization was required but no such check
existed. The entitlement is now resolved against the **actual historical resource**:
the row is joined to `iot_observation` on `(boot_id, stream, sequence)`, that event's
own session/boot/credential/binding are compared to the current chain, and the stored
tenant/farm/plot must still be the subject's current scope. Where the origin cannot be
resolved, the value is withheld (`HISTORICAL_ORIGIN_UNAVAILABLE`) rather than inferred.
Refusal never deletes the immutable rows.

**A2.** `node_status()` now revalidates the **originating** liveness event and the
message-kind authority applicable to it. A heartbeat whose node grant has been
withdrawn yields `HEARTBEAT_AUTHORITY_WITHDRAWN` and is not current. On invalidation
the payload carries no projected state, no event id, no receipt instant, no authority
tuple, and no claim value or source boot — previously it returned the stored verdict
under a generic `STALE_PROJECTION` label while still emitting all of those.

## Gate B — actual read snapshot

```text
GATE_B_ACTUAL_CONSISTENT_READ_SNAPSHOT=BEGIN_PRECEDES_FIRST_RELEVANT_QUERY
GATE_B_ACTUAL_CONNECTED_SNAPSHOT_CONTROL=TRACE_VERIFIED_ZERO_PREMATURE_READS
```

The R2 code read `node_authority()` and `channel_subjects()` on autocommit and only
then executed `BEGIN`, so the transaction covered the projection rows alone. `BEGIN` now
precedes the first relevant query, and a caller-owned transaction is **refused** rather
than silently joined.

The control is causal, not textual: it installs a `set_trace_callback` on the connection
and asserts that no statement precedes `BEGIN`, and that every subsequent `SELECT`
observes an open transaction. A source-text check that `BEGIN` exists would have passed
against the defective R2 implementation; this one does not.

## Gate C — telemetry authority and clock withdrawal

```text
GATE_C_CURRENT_TELEMETRY_AUTHORITY=FROZEN_B4_INGRESS_PREDICATE_APPLIED
GATE_C_ABSENT_CHANNEL_WITHDRAWAL_DURING_REGRESSION=UNCONDITIONAL
GATE_C_DURABLE_CURRENT_AVAILABILITY=FALSE_AFTER_REMOVAL
GATE_C_VALID_RECOVERY=RECOMPUTED_FROM_ELIGIBLE_EVIDENCE
```

Telemetry candidates are now gated on the applicable channel authority derived from the
frozen B4 ingress — enabled revision, active `telemetry_channel` grant, active plot —
before selection, so an older accepted telemetry event cannot assert current liveness
after that authority is withdrawn. The B4 ingress itself is untouched.

**One honest correction to Central's reading.** Central stated that
`if not regressed: withdraw_absent_subjects(...)` lets a removed channel avoid durable
withdrawal. The branch is real and the guard is removed, but it was measured to be
**unreachable for a stale row**: every route by which a channel leaves the inventory —
suspended revision, revoked grant, retired plot — makes the subject ineligible, and the
in-loop authority branch withdraws it first. A channel can only be "absent" while
already withdrawn. The guard is removed anyway because the unconditional call no longer
depends on an invariant held in another branch, and because that measurement is what
made the R2 branch safe by accident rather than by construction.

## Gate D — effective policy identity and retention

```text
GATE_D_EFFECTIVE_POLICY_IDENTITY=IMMUTABLE_ID_TO_CONFIGURATION_DIGEST_MAPPING
GATE_D_POLICY_IDENTITY_CONFLICT_REFUSAL=REFUSED_BEFORE_ANY_PROJECTION_WRITE
GATE_D_HISTORICAL_RETENTION=INTRINSIC_AT_RECEIPT_SURVIVES_WINDOW_EXPIRY
GATE_D_INTRINSIC_INVALIDITY_CONSERVATION=INVALID_AT_RECEIPT_NEVER_REVIVED
```

`configuration_digest` was a property nobody consulted; the worker wrote `policy_id`
and `policy_version`. A hardcoded, read-only registry now maps each identity to exactly
one effective configuration digest, and the worker calls
`require_registered_identity()` before any projection write. Reusing an identity with
different thresholds raises `PolicyError`. Legitimate change is an explicit
`register_policy_identity()` call, and re-registering an existing identity with a
different digest is itself refused.

The registry is written out literally rather than derived from the policy object:
deriving it would be circular, since editing a threshold would move the reference digest
with it and the conflict could never be detected.

**Retention.** `last_known` was drawn from the *usable* set, and usability includes
evaluation-time age, so a value valid at receipt vanished from history the moment its
window expired. Worse, the `if not usable:` branch hard-coded `last_known=None` — the
history was discarded at exactly the moment it became history. Retention now derives
from **intrinsic validity at receipt** (`_eligibility` evaluated with the receipt
instant as "now"), while `selected` still uses present-time eligibility. A candidate
invalid when received stays invalid: advancing the clock cannot revoke that.

No schema change was required; existing columns represent these identities. No
migration and no production or historical database was touched.

## Gate E — execution authority

```text
GATE_E_ACTUAL_PRODUCER_EXIT_PROPAGATION=NONZERO_EXIT
GATE_E_INVALID_POST_STATE_REFUSAL=CERTIFICATION_FAILS
GATE_E_ACTUAL_ENCLOSING_EXIT=1_ON_ANY_MANDATORY_FAILURE
GATE_E_B23_ADMISSION_DISPOSITION=REFUSED_AT_WORKER_ENTRY_BEFORE_WORKLOAD
```

The R2 utility recorded exit statuses and returned `0` unconditionally, and its
recorded `argv` was truncated with `'...'`. It now certifies: producer exits, JUnit
presence and parseability, failures/errors/skips, required population size, exact
required node set, worker exit, stderr bytes, and mandatory post state. Any failure
makes the enclosing process exit nonzero. The full argv is recorded.

The required node set is pinned in a committed expectation file rather than read from
the JUnit the run itself produces — reading its own output would be circular and would
certify nothing.

**B2.3.** The negative control runs the actual standalone worker process against a
tampered boundary and requires a nonzero exit, a reported refusal, and an unchanged
cycle count read through a read-only connection. It refuses at **entry** with
`OWNERSHIP: runtime ownership interrupted or malformed`. That is *earlier* than the
B2.3 check — the managed entry validates ownership first — so it is not a B2.3-specific
message, and the packet says so rather than overclaiming. The accepted B2.3
implementation is unmodified.

## Populations

```text
EXECUTED_CANDIDATE_HEAD=b8002c23e2547243abc4f2ccd49c0226b1ec9c4e
EXECUTED_CANDIDATE_TREE=6fe0920b18399ef3157496350fbfb9df869c57bd
EXECUTED_FROM=FRESH_CLONE_OF_PUBLISHED_REF (worktree clean, 0 modified)

F02_C_COLLECTED=170
F02_C_PASSED=170
F02_C_FAILED=0
F02_C_SKIPPED=0
F02_C_DESELECTED=0

ACTUAL_NEW_MUTATION_RESULTS=12_DEFINED_12_APPLIED_12_CAUGHT
RETAINED_R2_MUTATION_RESULTS=35_CAUGHT_UNDER_ITS_OWN_R2_IDENTITY_NOT_RERUN
RETAINED_R2_B4_110_EVIDENCE=110_NODE_SET_IDENTICAL_TO_ACCEPTED_0_MISSING_0_EXTRA
RETAINED_R2_972_REGRESSION_EVIDENCE=RETAINED_NOT_RERUN
ADDITIONAL_AFFECTED_REGRESSION_IF_REQUIRED=233_SHARED_DEPENDENCY_NODES_PASS
```

170 = 143 preserved + 27 new R3 controls. The B4 population **was** re-executed
(110, node set identical, 0 missing, 0 extra) because `f02c_repository` read paths
changed; it is reported as newly executed, not inherited. The 972-node affected
surface was **not** re-run: no `api/`, GreenhouseStore, B2.3 or managed-database
dependency changed. 233 shared-dependency nodes (B1/B2/B2.3/B3.1) were run and pass.

## Mutation disposition

Two mutants are recorded as equivalent rather than faked:

- **N03/N10** — restoring `if not regressed:` leaves the suite green, because the
  in-loop authority branch withdraws the subject first. Measured, not assumed.
- **Single-conjunct origin checks** — removing any one of the four
  session/boot/credential/binding comparisons is masked by its siblings, since all four
  describe the same instant. N02 was rescoped to the decision boundary (the read
  ignoring the entitlement verdict), which is the actual R2 defect shape, and it is
  caught by three tests.

## Attributed execution — certification

The utility certifies; it does not merely report. Its first three runs all returned
**NOT_CERTIFIED** and were correct to do so, each naming the actual defect:

1. the population list still named only the R2 modules, so 143 executed against a
   required 170;
2. `EXPECTED` still said 143;
3. the recorded JUnit path was relative to the executions directory while
   certification runs with the repository root as cwd, so both artifacts read as
   missing even though they had been written.

A fourth run found the last one: the pinned node set was being copied into the clone
after cloning, so the worktree was dirty and certification refused — correctly, since
a run cannot attribute its result to a published object while carrying an uncommitted
input. The expectation now lives inside the candidate.

That sequence is reported rather than tidied away, because a fail-closed check that
never fired would not have demonstrated anything.

```text
ENCLOSING_OUTCOME=CERTIFIED (exit 0, empty failure list)
F02_C=170_EXECUTED_0_FAIL_0_ERR_0_SKIP
B4_EXACT=110_EXECUTED_NODE_SET_IDENTICAL_0_MISSING_0_EXTRA
WORKER=EXIT_0_STDERR_0B_POST_STATE_OFFLINE/EVIDENCE_EXPIRED/e1
WORKTREE=CLEAN
```

## Negative control

`03_negative_control.py` proves the enclosing process exits nonzero for a failed
producer, a failed standalone worker, an invalid post state, and a missing post state,
and it spawns a real subprocess to confirm the exit code rather than only the helper's
return value. Log: `executions/negative-control.log`.

## Boundaries

```text
PUBLIC_HTTP_ROUTE=DEFERRED_TO_G01
GENERAL_ORCHESTRATION=DEFERRED_TO_G02
PRODUCTION_THRESHOLDS=NOT_AUTHORIZED
PHYSICAL_OPERATION=NOT_AUTHORIZED

B4_SOURCE_FREEZE_VERIFICATION=UNCHANGED_AT_PUBLISHED_CANDIDATE
  (ingest 8d42790ced6b202bf4705d02aaa2d951c66239d1, b23exec 0e5c803facfc721f442f9ce03438d8a3cf6f5197)
```

No `api/app.py`, no GreenhouseStore, no scientific artifact, no calibration, no F01
contract, no production HTTP route, no deployment.

```text
PUBLISHED_CANDIDATE_HEAD=b8002c23e2547243abc4f2ccd49c0226b1ec9c4e
PUBLISHED_CANDIDATE_TREE=6fe0920b18399ef3157496350fbfb9df869c57bd
PUBLISHED_HEAD=1d2cc1ab608dd0f419c83198345f6b9d3fd33bb5
PUBLISHED_TREE=SEE_MANIFEST_COMMIT
ACTUAL_REMOTE_HEAD=1d2cc1ab608dd0f419c83198345f6b9d3fd33bb5
FINAL_WORKTREE_STATUS=CLEAN_0_MODIFIED
PROTECTED_REFERENCES=10_OF_10_IDENTICAL_BEFORE_AND_10_OF_10_AFTER
GUARDED_PUBLICATION=PUBLISHED_AND_VERIFIED_THREE_SEPARATE_PUSHES (source, evidence, manifest)
COMMITTED_MANIFEST_VERIFICATION=12_OF_12_RESOLVED_AND_SHA256_VERIFIED_FROM_FETCHED_OBJECTS; SET_EQUALS_TREE

REMAINING_CONCRETE_BLOCKERS=NONE_WITHIN_THIS_CHECKPOINT
F02_C_FINAL_ACCEPTANCE_RECOMMENDATION=RECOMMEND_ACCEPTANCE
STATUS=COMPLETE_AWAITING_CENTRAL_DISPOSITION
```
