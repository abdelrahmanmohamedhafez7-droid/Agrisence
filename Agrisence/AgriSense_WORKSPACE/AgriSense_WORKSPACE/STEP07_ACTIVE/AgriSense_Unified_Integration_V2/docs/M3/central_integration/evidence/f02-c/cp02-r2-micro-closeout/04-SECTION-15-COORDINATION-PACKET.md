# §15 Coordination Packet — F02_C_CP02_R2_MICRO_CLOSEOUT

Measured, not asserted. Every number below came from an execution recorded in
`executions/` or from `git` against the actual repository.

```text
CHECKPOINT=F02_C_CP02_R2_MICRO_CLOSEOUT

ENTRY_HEAD=9dc98b9b0f32e016860012d3ac34343ef5318d64
ENTRY_TREE=7c69e632cd389b3b3f3810a43ae9ea514a56b256
ACTUAL_REMOTE_ENTRY_HEAD=9dc98b9b0f32e016860012d3ac34343ef5318d64

RUNTIME_SURVIVAL=BOTH_PRESENT
RUNTIME_RECOVERY_COUNT=0
RUNTIME_PRE_QUALIFICATION=CPython 3.12.12 / SQLite 3.50.4 / OpenSSL 3.0.20 / zlib 1.3.1 / freeze 75d305cf / pth 2638ce9e
RUNTIME_POST_QUALIFICATION=SAME_RUNTIME_SAME_DIGESTS
```

Both `/home/user/agrisence-a3/runtime` and `/home/user/.cache/agrisence-r3/runtime`
survived. No reconstruction was performed; the allowance was not consumed.

## R01 — cross-stream liveness selection

```text
R01_CROSS_STREAM_LATEST_RECEIPT=IMPLEMENTED_AND_CONTROLLED
R01_CURRENT_MESSAGE_KIND_AUTHORITY=APPLIED_PER_CANDIDATE_BEFORE_SELECTION
R01_DEVICE_CLAIM_ORIGIN_BINDING=BOUND_TO_ORIGINATING_IOT_EVENT
R01_ACTUAL_CONNECTED_CONTROLS=11_NODES_VIA_FROZEN_B4_INGRESS
```

The defect was exactly as Central described: `_evaluate_node` queried telemetry
first and consulted heartbeat only when telemetry was **absent**, so an older
telemetry receipt suppressed a newer heartbeat indefinitely.

`select_liveness_evidence()` resolves both streams independently and selects the
latest eligible receipt. Ordering is by parsed `received_at_utc` only; `sequence` is
a per-boot counter and is never used to imply chronology, least of all across two
streams. Ties break on `(stream, event_id)`, both time-free, so the winner does not
depend on row order.

Message-kind authority is applied **per candidate before selection**: a withdrawn
heartbeat grant removes that candidate, so it can neither win nor tie.

The node-grant predicate was also corrected. It previously took the most recent
`iot_node_grant` row regardless of revision:

```
ORDER BY g.binding_revision DESC LIMIT 1     ->     AND g.binding_revision = s.binding_revision
```

Device claims now resolve their **originating** `iot_event` rather than stamping the
current session onto an old heartbeat because its boot and binding happened to match.

One honest caveat, recorded rather than hidden: the claim's session/credential
predicate is *redundant* with `(boot_id, binding_revision)`, because a heartbeat is
admissible only while its own session is live. A mutant removing it is therefore an
**equivalent mutant** — no input distinguishes it. It is not counted as caught, and
the justification is written into the battery source. The observable property is
pinned by `test_R01_claim_identity_tracks_the_live_session_across_a_reboot`.

## R02 — clock anomaly covers channel projections

```text
R02_CHANNEL_CLOCK_ANOMALY=CHANNELS_WITHDRAWN_NOT_SKIPPED
R02_CURRENT_VALUE_WITHDRAWAL=SELECTION_CLEARED_AVAILABILITY_ZERO
R02_DURABLE_HIGH_WATER=UNCHANGED_DURING_ANOMALY
R02_RESTART_AND_RECOVERY=HIGH_WATER_SURVIVES_AND_RECOVERY_REEVALUATES
R02_AUTHORITY_WITHDRAWAL_DURING_REGRESSION=STATED_AS_WITHDRAWAL_NOT_MASKED
```

`if regressed: continue` skipped channel evaluation entirely, leaving a previously
FRESH row asserting current availability while the time base was unknown. The
anomaly now withdraws the channel explicitly.

A second defect surfaced from the controls, and it was **not** one Central listed
separately: during regression the anomaly label **masked authority withdrawal**. A
credential revoked while the clock was backward reported `CLOCK_REGRESSION`, so an
operator could not see the revocation. Authority is now evaluated first and stated as
`UNAVAILABLE / AUTHORITY_NOT_ACTIVE`; the anomaly disposition applies only to
subjects that are still authorised.

Withdrawal clears the current-selection columns while leaving `last_known_*`
untouched, so history is preserved and recovery is legitimate rather than frozen.

## R03 — actual non-disclosure and current-authority binding

```text
R03_ACTUAL_PROJECTION_AUTHORITY_COMPARISON=ORIGINATED_EVENT_VS_CURRENT_AUTHORITY
R03_CURRENT_VALUE_PAYLOAD_REDACTION=VALUES_UNITS_AND_PROVENANCE_WITHHELD
R03_REVOCATION_BEFORE_NEXT_CYCLE=REDACTED
R03_BINDING_AND_PLOT_CHANGE_NON_DISCLOSURE=OLD_SCOPE_REFUSED
R03_HISTORICAL_VISIBILITY_AUTHORITY=SEPARATE_EXPLICIT_ENTITLEMENT
R03_NODE_WIDE_SCOPE_BOUNDARY=EXPLICIT_NODE_SCOPE_REQUIRED
R03_ACTUAL_CONSISTENT_READ_SNAPSHOT=BEGIN_AND_COMMIT_WITH_TRANSACTION_OWNERSHIP_CHECK
```

The reported defect was real: `channel_status()` passed the current authority's own
session, boot, revision and tenant to `_authority_disposition()` on **both** sides, so
it compared current authority with itself and could never detect that a projection
was produced under authority that has since gone.

The projection's originating authority is now resolved from `iot_event` via the
stored `selected_event_id` (unique per node), and compared field by field: session,
boot, credential version, binding revision, tenant, plus the subject's current
farm/plot so a channel that moved is not readable through its old scope.

Non-disclosure was also only a label before: the payload returned
`normalized_value` and `normalized_unit` with `available: False`. It now returns a
redacted current-value object and `provenance: None`. A refused caller learns nothing.

Node-wide views now require `node_scope=True`. A plot-restricted caller receives only
its channel slice with `authority_disposition=SCOPE_CHANNEL_SLICE_ONLY`; liveness,
device claim and authority are absent rather than blanked. A foreign tenant is
refused outright even on the slice path — returning an empty slice would itself
disclose that the node exists.

## R04 — projection semantics completed

```text
R04_STALE_VALUE_HISTORICAL_ONLY=current_available_FALSE
R04_LAST_KNOWN_HISTORY_CONSERVATION=PRESERVED_BEYOND_WINDOW
R04_EFFECTIVE_POLICY_IDENTITY=STORED_ON_PROJECTION_AND_CYCLE
R04_AUTHORITY_AND_POLICY_CHANGE_REEVALUATION=POLICY_CHANGE_DISPLACES_ROW
```

`project_freshness()` returned `current_available=True` on the STALE branch. Central
resolved the ambiguity: `FRESH` eligible is current, `STALE` is historical context
only. The flag is now False. `last_known_*` continues to hold history after the value
ages out, reachable only through the separate historical entitlement.

One R1 assertion explicitly encoded the old semantics
(`assert ch['current_value']['available'] is True  # stale but still the value`). It
is corrected in place with a comment naming the reason — the assertion was wrong, not
the behaviour.

## R05 — actual worker transaction and execution evidence

```text
R05_CONNECTED_WORKER_COMMIT_REFUSAL=REAL_COMMIT_STAGE_REFUSAL_IN_WORKER_TRANSACTION
R05_TRANSACTION_AND_PUBLICATION_DISPOSITION=UNCERTAIN_COMMIT_REPORTED_LEASE_UNREOPENABLE
R05_ACTUAL_B23_ADMISSION_REFUSAL=RAISED_AT_MANAGED_BOUNDARY_NO_CYCLE_RECORDED
R05_ACTUAL_EXECUTION_AUTHORITY=STANDALONE_WORKER_AND_OVERLAY_PYTEST
R05_ACTUAL_MANAGED_POST_STATE=RECORDED_AFTER_WRITERS_FINISHED
```

Central was right that the R1 control proved SQLite, not the worker. The refusal is
now injected into the **worker's own** `BEGIN IMMEDIATE` projection transaction: a
deferred foreign key against `iot_registry_audit(audit_id)` — a genuine single-column
primary key — so the statements succeed and `managed._commit()` is what fails.

Two dead ends worth recording, because they are the kind of thing that looks like it
worked:

1. `CREATE TEMP TABLE` cannot reference a `main`-schema parent (`no such table:
   temp.iot_node`), so the statement failed rather than the commit. The failure was
   swallowed by the worker's own error handling and the cycle still reported
   `completed`.
2. `iot_node` and `iot_event` have composite keys, so a single-column reference is a
   `foreign key mismatch`, not a deferred violation.

The proof now: cycle reports `refused` with `OWNERSHIP: uncertain commit; runtime
cannot publish`; all projection rows are byte-identical to before; no cycle is
recorded; and the lease genuinely refuses to reopen — uncertainty is not repaired.

B2.3 admission is proven by a connected negative control: dropping
`f02_b23_legacy_audit` makes the managed boundary refuse the tamper at lease exit and
the worker refuse to run at all. No cycle is recorded, so no workload executed.

## Executed populations

The candidate is published **before** the final attributed run, as required. The
attributed record then names the exact commit it measured:

```text
executions/attribution.json  ->  candidate_head / candidate_tree / worktree_status
```

Its own identity is therefore a measurement of the published object, not a promise
made in advance. The earlier local development runs executed the uncommitted
working tree and are not presented as attribution.

```text
EXECUTED_CANDIDATE_HEAD=37fd5a6802e58a6d3bdf0680ca2355b3d033e8a2
EXECUTED_CANDIDATE_TREE=e38c9cca8c6caf2f3e3130164a6aef20ddb49ef6
EXECUTED_FROM=FRESH_CLONE_OF_PUBLISHED_REF (git clone --depth 1, worktree clean)

F02_C_COLLECTED=143
F02_C_PASSED=143
F02_C_FAILED=0
F02_C_SKIPPED=0
F02_C_DESELECTED=0

ACTUAL_MUTATION_RESULTS=35_DEFINED_35_APPLIED_35_CAUGHT
ACTUAL_JUNIT=executions/f02c.junit.xml + executions/b4-exact.junit.xml
ACTUAL_PROCESS_EXITS=pytest 0 / worker 0 / autonomy 0 / attributed harness 0
ACTUAL_POST_STATE=node OFFLINE(EVIDENCE_EXPIRED); channel 1 row; authority eligible
IMMUTABLE_EVIDENCE_CONSERVATION=FROZEN_B4_BLOB_HASHES_UNCHANGED
```

Per-item node counts: C01 10, C02 6, C03 16, C04 9, C05 9, C06 5, R01 11, R02 7,
R03 12, R04 5, R05 4 = 94, plus 49 preserved projection nodes = 143.

`f02_managed_database.py` was **not** modified in R2 — the commit-refusal seam lives
in `iot/f02c_worker.py`, inside the worker's own transaction. The exact B4 population
was nonetheless re-run rather than inherited, because the worker's transaction, the
read boundary and the repository all sit on shared B1/B2/B2.3 code:
**110 passed, node set identical to the accepted set, 0 missing, 0 extra.** The
972-node affected regression was also executed here, not inherited.

Changed paths in this checkpoint: `iot/f02c_contracts.py`, `iot/f02c_read.py`,
`iot/f02c_repository.py`, `iot/f02c_worker.py`, `tests/test_f02c_projection.py`,
`tests/test_f02c_closeout.py`, and the new `cp02-r2-micro-closeout/` evidence
directory. `iot/f02c_schema.py` and `iot/f02_managed_database.py` are unchanged —
no schema v2 amendment was needed.

## Fresh-clone reproduction

The candidate was published **first**, then cloned and re-verified, so these numbers
describe the object Central can fetch rather than a private working tree:

```text
CLONE_HEAD=37fd5a6802e58a6d3bdf0680ca2355b3d033e8a2   (matches published ref)
CLONE_WORKTREE=CLEAN
CLONE_F02_C=143_EXECUTED_0_FAIL_0_ERR_0_SKIP
CLONE_B4_EXACT=110_EXECUTED_0_FAIL_NODE_SET_IDENTICAL_0_MISSING_0_EXTRA
CLONE_MUTANTS=35_DEFINED_35_APPLIED_35_CAUGHT
CLONE_BASELINE_RESTORED=143_PASSED
CLONE_AUTONOMY=PASS (durable 5 expected 5; race 7 attempted / 2 completed / 5 refused; 9 processes, 12 attempts, 7 durable, [1] subject row)
CLONE_WORKER=EXIT_0_STDERR_0B_POST_STATE_OFFLINE/EVIDENCE_EXPIRED/e1
```

The retained 933-node regression and the 972-node affected surface were **not**
independently re-executed from the clone; they were executed once in this checkpoint
against this source and are reported as such. The 110 and 143 populations were
executed from the clone.

## Guarded publication

```text
GUARDED_PUBLICATION=PUBLISHED_AND_VERIFIED 37fd5a6802e58a6d3bdf0680ca2355b3d033e8a2
PUBLICATION_DESTINATION=refs/heads/arena/b7904c38-agrisence (exact literal, fast-forward)
PUBLICATION_REFUSALS=NONE
PROTECTED_REFERENCES=10_OF_10_IDENTICAL_BEFORE_AND_10_OF_10_AFTER
COMMITTED_MANIFEST_VERIFICATION=VERIFIED_FROM_FRESHLY_FETCHED_OBJECTS
```

## Operational note — disk exhaustion during verification

Recorded because a verification step produced a wrong answer partway through, and a
reviewer should see the sequence rather than only the corrected result.

While re-verifying the published evidence commit from a fresh clone, the filesystem
reached 100% (`No space left on device`). Two effects, both measured:

1. `git clone` could not check out the full worktree. The checkout failed, but the
   clone's object database was complete, so `git cat-file` remained authoritative.
2. `git ls-remote` had nowhere to write its output. The comparison then read an empty
   ref table and reported **0/10 protected references identical**, with `ours: None`.
   That reading was an artifact of the empty file, not of reference movement.

After removing only (a) my own incomplete clone and (b) the two clone directories this
record already listed as superseded (`/tmp/final-verify`, `/tmp/final2`), 1.9 GB was
recovered and both measurements were repeated from a working filesystem:

```text
ls-remote exit=0, 40 lines
PROTECTED_REFERENCES=10_OF_10_IDENTICAL (re-measured, not merely re-asserted)
MANIFEST=11_OF_11_RESOLVED_AND_SHA256_VERIFIED_FROM_COMMITTED_OBJECT
MANIFEST_SET_EQUALS_TREE_SET (11 listed, 11 in tree, 0 unlisted, 0 absent)
```

The manifest check was strengthened rather than repeated: it now reads the manifest and
every listed blob directly out of the committed tree object by SHA, with no worktree
involved, and additionally asserts that the manifest's file set *equals* the tree's file
set — so an unlisted file cannot hide behind an incomplete manifest.

No working-tree evidence was ever at risk: the manifest and the packet are read from Git
objects, and the source candidate had already been published. No repository content
changed as a result of this event. Four prior checkpoint clones belonging to earlier
closeouts were left untouched — they are not this lane's to remove.

## Boundaries

```text
PUBLIC_HTTP_ROUTE=DEFERRED_TO_G01
GENERAL_ORCHESTRATION=DEFERRED_TO_G02
PRODUCTION_THRESHOLDS=NOT_AUTHORIZED
PHYSICAL_OPERATION=NOT_AUTHORIZED
```

Frozen B4 blobs verified unchanged at entry and at exit:
`iot/f02_ingest.py` `8d42790c…`, `iot/f02_b23_executor.py` `0e5c803f…`.
No `api/app.py`, GreenhouseStore, scientific, calibration or F01 change.

```text
REMAINING_CONCRETE_BLOCKERS=NONE_WITHIN_THIS_CHECKPOINT
F02_C_FINAL_ACCEPTANCE_RECOMMENDATION=RECOMMEND_ACCEPTANCE
STATUS=COMPLETE_AWAITING_CENTRAL_DISPOSITION
```
