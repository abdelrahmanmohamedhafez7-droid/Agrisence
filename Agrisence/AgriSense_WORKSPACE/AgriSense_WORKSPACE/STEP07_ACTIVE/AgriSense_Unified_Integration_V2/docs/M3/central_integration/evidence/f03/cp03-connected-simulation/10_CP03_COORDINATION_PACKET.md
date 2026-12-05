# §20 — CP03 coordination packet: bounded Package A through connected Package B

This is the complete CP03 coordination packet. It spans the accepted-bounded Package A
boundary and the four connected entry obligations that followed it, then Package B. The
earlier packets (`08_CP03_PACKAGE_A.md` and `09_SECTION_20_PACKET.md`) remain in place as
their own attributed records; this document is the single end-to-end account and does not
relabel their measurements.

    ASSIGNMENT=F03_CP03_PACKAGE_A_CLOSURE_AND_PACKAGE_B_CONTINUATION
    CHECKPOINT=F03_CP03_CONNECTED_SIMULATION

---

## 1. Publication identity

    AUTHORIZED_BRANCH=refs/heads/arena/b7904c38-agrisence
    VERIFIED_REMOTE_HEAD=85cfd189e09259b388f54c9e8eacf2acc5821da9

The local head and the authenticated remote head agree. Full CP03 chain, each commit
classified by the guard before publication:

| Commit | Group | Paths | Subject |
|---|---|---|---|
| `f53f50f0d820` | COORDINATION_EVIDENCE | 1 | register f03_clock and f03_connected in the guard |
| `8a78f64d4937` | F03_CP03_EXECUTABLE | 3 | clock, connected-wire and assignment controls |
| `f9c6bc79a80b` | F03_CP03_EVIDENCE | 2 | A06 actual standalone F02-C worker reuse |
| `df3fce242491` | COORDINATION_EVIDENCE | 1 | register the connected domain adapter in the guard |
| `cdc074739dda` | F03_EXECUTABLE | 1 | R14 pins the F03 module set at eleven names |
| `3d01bb6053cd` | F03_EXECUTABLE | 2 | keep reason_code a code; dispatch prose in its own column |
| `2387550af712` | F03_CP03_EXECUTABLE | 2 | Package B connected domain simulation |
| `5807ae892f34` | F03_CP03_EVIDENCE | 9 | evidence for the connected simulation boundary |
| `85cfd189e092` | F03_CP03_EVIDENCE | 1 | record the artifact verification result |

Published before CP03, and unchanged since:

    ACCEPTED_BOUNDED_PUBLICATION=1079484bece36b790401de4353f30e615cad5863

Source, evidence and inventory are separate commits because the guard refuses a commit that
mixes an executable group with F02-C executable content, and because a manifest cannot
contain its own digest.

### Protected references

    PROTECTED_REFERENCES=10_OF_10_IDENTICAL

Measured against the authenticated remote at the end of this run:

    arena/33eb9825-agrisence      73075c2952d1
    arena/39adb68d-agrisence      41db190a46bd
    arena/797cdd6a-agrisence      0b811b56c956
    arena/ab4efc72-agrisence      40ed0c3f1f4e
    arena/b7904c38-agrisense      91ff1cf386e3     (NOT written to)
    arena/d047b5b9-agrisence      bca1ad5a5804
    arena/eb780cb6-agrisence      2c3c4775ab28
    parallel/a5-offline-tooling   40e6eb71f4ff
    parallel/a7-secure-transport  d57dfd05cee0
    parallel/central-integration  41db190a46bd

Nothing was pushed to the `agrisense` duplicate; no branch was renamed, reconciled, reset,
force-pushed or merged. The moving A7 branch and PR #7 were not touched.

---

## 2. Entrance state

The four connected obligations were the whole of `PACKAGE_A_FINAL_ENTRY_GATE=PENDING`.
Package A's own controls were already accepted and were not re-litigated:

    DISPATCH_RESERVATION=ACCEPTED_PRESERVED
    SAFE_RETRY=ACCEPTED_PRESERVED
    R15=ACCEPTED_PRESERVED

What the entry work had, at the start, was: calendar validity, terminal-state
non-resurrection, a test-local device clock adapter, and v2 wire compatibility that had been
honestly reported as real but not v3 integration.

---

## 3. A02 — durable clock continuity

    A02_DURABLE_CLOCK_CONTINUITY=PASS
    DURABLE_CLOCK_HIGH_WATER=PASS
    DISTINCT_PROCESS_CLOCK_REGRESSION_REFUSAL=PASS
    CONNECTED_DEVICE_EXPIRY_RECHECK=PASS

Central's correction was exact and worth restating in its own words: CP03 had calendar
validity and terminal-state non-resurrection, and **neither is a clock**. Every entry point
still compared the caller's `now_utc` against stored expiry, so a caller supplying an earlier
instant moved the ledger backwards in time while the command was still `AUTHORIZED`.

`iot/f03_clock.py` keeps one durable high-water in `f03_ledger_meta` and admits an instant
only if it is not earlier than that high-water:

* equal is admitted — two operations in one second are ordinary, and refusing them would
  make the ledger unusable;
* earlier is refused with `F03ClockError`;
* later advances it, which is also why legitimate catch-up needs no special case.

Admission runs at submit, claim, dispatch, retry, receipt and reconciliation, inside each
caller's own transaction, so the high-water moves atomically with the state it timestamps.

**No operational tolerance was invented.** Any epsilon would be a threshold nobody measured,
and a backward step of any size is precisely the thing being refused.

The required causal witness runs the restart in a genuinely separate interpreter:

1. submit a command that stays live;
2. advance the durable clock through a legitimate operation to `2026-12-06T00:10:00Z`;
3. restart in a distinct process with a fresh connection;
4. supply `2026-12-06T00:05:00Z` — an earlier but perfectly valid UTC instant;
5. measured: `REFUSED=F03ClockError` at claim, `ADMIT_REFUSED=F03ClockError` at admission;
6. `adapter_sends=0` — the refusal happens before any simulated dispatch is reachable;
7. `high_water_after=2026-12-06T00:10:00Z` — no backward movement;
8. durably: one command, one outbox intent, still `CLAIMED`, no duplicate intent created;
9. legitimate catch-up is then admitted normally.

The decisive case is a **live** command, not an already-terminal one. Removing the regression
guard fails seven entry controls (`7 failed, 44 passed` when the sweep ran).

The test-local `DeviceClockAdapter` result is retained but is not the connected control. The
connected simulation adapter that Package B uses carries its own independent expiry gate
(`test_A02_simulated_device_rechecks_expiry_independently`).

---

## 4. A03 — connected F01 v3 authority

    A03_CONNECTED_F01_V3_AUTHORITY=PASS
    ACTUAL_F01_V3_CONNECTED_COMMAND=PASS
    ACTUAL_DURABLE_WIRE_DIGEST=PASS
    CONNECTED_ACK_REJECTION_SEMANTICS=PASS
    CONNECTED_CURRENT_DEVICE_AUTHORITY=PASS
    CONNECTED_RECEIPT_CORRELATION=PASS

Central's binding correction: v2 compatibility evidence is real, but it is **not** v3
integration, and a bridge that defaults to v2 silently pins every caller to it.

Three defects, each with its own control:

**The default was v2.** `build_wire_command` now defaults to `f01-msg/3.0`, the controlling
contract. v2 remains explicitly selectable and its compatibility evidence keeps its own
scope. The command *bodies* are byte-identical between the versions — which is exactly why
the default mattered, and why "it produces the same bytes" was never a defence.

**A rejected ACK was recorded as success.** `apply_ack` returned `ACKNOWLEDGED` for any live
ACK. A device which **refused** the command was therefore indistinguishable from one which
received it. Verdicts are now the F01 vocabulary: `received` → `ACKNOWLEDGED`, `rejected` →
`ACK_REJECTED`, and a status outside that vocabulary is refused rather than stored as an
unrecognised string.

**Receipt identity was coupled to content.** `stable_receipt_id` keys on the correlation
triple alone, so two receipts disagreeing about status are *one receipt with contradictory
content* — refused as a conflict, not stored twice. The existing `receipt_id` is unchanged
because CP02's conflict semantics are accepted.

Authority is derived from the ledger, never from the message. `iot/f03_connected.py` resolves
expected command digest, resource, result kind and device from the durable command row and the
trusted device record; a structural validator will happily accept a well-formed ACK claiming
a digest nobody issued, and that is the case the controls drive. The F01 content digest is
obtained by re-validating through F01, so F03 never becomes a second canonicalisation
authority. The local request digest is carried as a **separate** identity from the F01 content
digest, and a control asserts the two differ.

Controls, by the names Central specified:

| Required control | Control |
|---|---|
| `ACTUAL_F01_V3_LEDGER_OUTBOX_ROUND_TRIP` | `test_A03_actual_f01_v3_ledger_outbox_round_trip` |
| `ACTUAL_DURABLE_WIRE_DIGEST_CORRELATION` | `test_A03_actual_durable_wire_digest_correlation` |
| `RECEIVED_ACK_NOT_PHYSICAL_COMPLETION` | `test_A03_received_ack_is_not_physical_completion` |
| `REJECTED_ACK_NOT_SUCCESS` | `test_A03_rejected_ack_is_not_success` |
| `WRONG_CURRENT_DEVICE_REFUSAL` | `test_A03_wrong_current_device_is_refused` |
| `WRONG_BINDING_SESSION_BOOT_REFUSAL` | `test_A03_wrong_binding_session_boot_is_refused` |
| `WRONG_RESOURCE_RESULT_KIND_REFUSAL` | `test_A03_wrong_resource_and_result_kind_are_refused` |
| `CONFLICTING_STABLE_RECEIPT_REFUSAL` | `test_A03_conflicting_stable_receipt_is_refused` |
| `LATE_RECEIPT_NON_RESURRECTION` | `test_A03_late_receipt_does_not_resurrect` |
| `VALID_OUT_OF_ORDER_EVIDENCE_CONSERVATION` | `test_A03_out_of_order_evidence_is_conserved` |

`iot/f03_wire.py` is the one module A03 introduces and `f03_connected.py` is its connected
binding. The accepted seven-module CP02 architecture is intact.

---

## 5. A04 — mandatory database assignment

    A04_MANDATORY_DATABASE_ASSIGNMENT=PASS
    ACTUAL_OPENED_DATABASE_IDENTITY=PASS
    FOREIGN_ENVIRONMENT_REFUSAL=PASS

`expected_identity` defaulted to `None`, so the connected path could simply decline to name
its database — an optional safety check is not a mandate. It is now a `LedgerAssignment`
value that must be constructed, and `admit()` accepts nothing else.

Identity is verified **after** the connection is open, against the file the connection
actually opened, read from `PRAGMA database_list` — because a pre-open `stat` describes a path
rather than the database in use. This is the same check-then-act gap already removed once in
CP03, and reopening it in the guise of a pre-check would have been regression.

The environment is recorded at provision time and compared on admission, so a valid ledger
belonging to a **foreign environment** is refused as a foreign database rather than matched.
The fixture default is named `FIXTURE_ENVIRONMENT` and can be neither assigned nor admitted,
which keeps the development convenience out of the connected path. A rejected database is
left byte-identical: no mutation happens before admission.

`mode=rw` and the missing-file control are **not reopened**.

---

## 6. A06 — actual standalone F02-C worker qualification

    A06_ACTUAL_F02_C_WORKER_QUALIFICATION=PASS
    ACTUAL_F02_C_WORKER_INVOCATION=PASS
    ACTUAL_F02_C_WORKER_POST_STATE=PASS
    ACTUAL_F02_C_PRODUCER_EXIT=0
    ACTUAL_F02_C_ENCLOSING_EXIT=0

`a06_worker_reuse.py` executes `python -m iot.f02c_worker` as its own process against a
freshly provisioned disposable database, and the enclosing supervisor records both exits
independently of anything the producer prints.

The ownership gate is **reproduced, not routed around**. The first run deliberately uses a
0755 sandbox:

    OWNERSHIP: sandbox must be a private owned directory below /tmp      (exit 3)

That is the recorded `ACTUAL_WORKER_ENTRY_REFUSAL=OWNERSHIP_GATE`, measured again rather than
restated from the earlier run. The qualified run then uses a 0700 directory directly below
`/tmp`, which is the documented precondition.

Measured qualified run:

    producer_exit=0  enclosing_exit=0
    cycles=1  outcome=completed  nodes=1  channels=1
    policy=f02c-synthetic-simulation v1   environment=sim   clock_regressed=False
    cycle_id=6640711c2c4a46b399a33af527cc01ba
    tables=47  populated=22
      f02c_evaluation_cycle=1  f02c_node_liveness=1
      f02c_policy_registry=1   f02c_projection_meta=1
      iot_channel=1  iot_node=1  iot_resource_binding=1  iot_resource_grant=2

The fixture state is independently expected rather than read back from whatever the producer
produced: `tests/test_f03_cp03_entry.py::test_A06_accepted_f02c_source_is_unchanged` pins the
accepted source identities and `test_A06_runtime_identity_is_the_qualified_one` pins the
qualified runtime.

Policy classification is explicit, not inferred: `f02c-synthetic-simulation` v1 with
`environment=sim`. Nothing in this run is presented as a production policy.

Runtime and source identities measured **before and after** the run: unchanged.

    RUNTIME_QUALIFICATION=PASS
    cpython 3.12.12  sqlite 3.50.4  openssl 3.0.20  zlib 1.3.1
    source: f02c_read bd49046c2542  f02c_worker a047b0bbe9e8
            f02_ingest 8d42790ced6b  f02_b23_executor 0e5c803facfc
            f02_b23_validation 2b903ade4d8c

`B23_SPECIFIC_NEGATIVE_CAUSE=NOT_ESTABLISHED_BY_THAT_PROBE` — preserved. B23 was not reopened.

---

## 7. Entry gate

    PACKAGE_A_FINAL_ENTRY_GATE=PASS

All four predicates were measured on the published candidate and passed. Package B was
authorized conditionally and the condition was the gate; the gate passed, so this run
proceeded directly into Package B without requesting another Central authorization.

---

## 8. Package B — connected domain simulation

    PACKAGE_B_CONDITIONAL_AUTHORIZATION_STATUS=ACTIVE
    PACKAGE_B_STATUS=CONNECTED_SIMULATION_QUALIFIED_BOUNDED
    ACTUAL_REUSED_DOMAIN_SERVICES=services.pump_simulation.PumpSimulation; services.vent_simulation.VentSimulation
    ACTUAL_CONNECTED_DOMAIN_AUTHORITY=PASS
    DURABLE_DOMAIN_OPERATION_CORRELATION=PASS
    NO_DUPLICATE_DOMAIN_OPERATION=PASS
    NO_PHYSICAL_AUTHORITY=PASS

Every authorization decision in the connected path is made by the **actual accepted**
irrigation and ventilation services against their own durable state. Nothing in the adapter
recomputes a dose, a threshold, a window rule or a safety verdict. There is no relabelled
fixture: where a refusal is asserted, the refusal is raised inside `services/`.

### 8.1 Correlation is create-or-resolve, not a transaction

F03 and the domain services keep **separate SQLite databases** with no shared transaction. A
process can die after the domain wrote its operation and before F03 wrote the link. The
adapter does not claim atomicity and this packet does not either.

Instead the adapter derives the domain `event_id` deterministically from the F03 command
identity, and records the link intent *before* the call. The derivation is a function of the
command alone — that is the whole point, because a value that changed across a restart would
be useless for resolution. A restart then resolves to the same operation through the domain's
own idempotency instead of creating a second one.

Measured: `duplicate=True` on the retry, the **same** `operation_id` (`sim-f03-<sha256[:32]>`),
no second operation created, and the link completes without touching the domain again. The
window between domain creation and ledger linking is real, and it is reported rather than
papered over.

Duplicate-effect prevention is the union of two mechanisms, and neither substitutes for the
other: F03's durable pre-send reservation stops the same attempt dispatching twice, and the
domain's `event_id` idempotency stops the same command creating two operations even when a
later attempt is legitimate.

### 8.2 Connected irrigation

    CONNECTED_IRRIGATION=PASS
    PUMP_RESOURCE=v1:["farm","plot"]
    WATER_LEDGER_CONSERVATION=PASS
    DUPLICATE_PUMP_OPERATION_REFUSAL=PASS

Exact command-to-operation correlation through the real service; the adapter was invoked
once, counted rather than inferred. An ACK changes nothing about the pump and nothing about
the disposition — `ACKNOWLEDGED` leaves both untouched.

A created operation is **not** counted as delivered water: `delivered_ml` stays 0 for an
operation that was only created. ACK is not physical completion, and neither is an operation
existing.

A stale-moisture command is refused by the domain itself with `blocked_sensor`, recorded as
`TRANSPORT_REFUSED` with the domain's own words preserved in dispatch history:

    TRANSPORT_REFUSED: domain refused: Rule 4 decision is not a positive irrigation
    recommendation (decision='blocked_sensor')

### 8.3 Connected dual-window simulation

    CONNECTED_WINDOW_A=PASS
    CONNECTED_WINDOW_B=PASS
    WINDOW_A_RESOURCE=vent_v1:["farm","plot","a"]
    WINDOW_B_RESOURCE=vent_v1:["farm","plot","b"]
    PARTIAL_WINDOW_FAILURE=PASS
    ACTUAL_UNKNOWN_POSITION_REFUSAL=PASS

Lanes are structurally separate. The adapter holds exactly one lane, so cross-window
attribution is not an invariant to be checked but an impossibility — and the lane is carried
by the canonical `resource_key`, because `vent_simulation_operations` has no `window` column
and the resource key is the identity. There is no windowless default: `window` must be `'a'`
or `'b'`, and `'legacy'` is refused with its own message.

**The unknown-position refusal is the accepted domain's**, produced from its own persisted
state, at the real canonical resource key:

    vent state for 'vent_v1:["farm","plot","a"]' is not initialized to a known position
    (reported_state='unknown'); no lifecycle operation may be created

The control drives the service into that state through its own table; nothing is programmed
to throw an equivalent error. A second control asserts an uninitialized lane is refused by
the service itself:

    vent state for 'vent_v1:["farm","plot","b"]' is not initialized;
    no lifecycle operation may be created

Partial failure is conserved: Window A dispatches and links, Window B is refused, the failure
is scoped to B, and A's link is untouched.

### 8.4 Two defects found while connecting

**`history` was being written into `reason_code`.** `_record_decision` accepted a `history=`
argument and stored it in `reason_code` — the durable categorical value retry eligibility is
decided from. Prose in that column means a later eligibility check compares against a
sentence. `history` is now its own column and `reason_code` stays a code. The defect was
invisible until real domain refusals arrived, whose messages are long and specific.

**Both adapters captured decision inputs at construction.** Irrigation and ventilation
freshness-check their evidence against the dispatch instant, so evidence gathered at
construction was stale by send time and the domain refused on freshness — correctly. Inputs
are now built at send time. The wrong fix here, re-dating the fixture evidence, would have
been pretending the domain authorized something it did not.

---

## 9. Evidence

    ACTUAL_REQUIRED_POPULATIONS=97_RETAINED_PLUS_28_NEW_ENTRY_PLUS_11_CONNECTED
    ACTUAL_JUNIT_RESULTS=F03:136_PASS_0_FAIL_0_ERROR_0_SKIP; F02C:192_PASS_0_FAIL_0_ERROR_0_SKIP
    ACTUAL_PRODUCER_EXITS=0
    ACTUAL_ENCLOSING_EXIT=0
    ACTUAL_DURABLE_POST_STATE=PASS
    ACTUAL_NEW_MUTATIONS=ENTRY:12_KILLED_0_SURVIVED; CONNECTED:6_KILLED_0_SURVIVED

Composition, by file, at both boundaries:

| File | Package A (97) | This candidate (136) |
|---|---|---|
| `tests/test_f03_cp02_isolated.py` | 40 | 40 |
| `tests/test_f03_b07_matrix.py` | 17 | 17 |
| `tests/test_f03_cp03_entry.py` | 40 | 68 |
| `tests/test_f03_cp03_connected.py` | — | 11 |
| **total** | **97** | **136** |

All 97 Package A node identities were compared by name against the current collection:
**0 missing**. The entry population grew by **28**, not 39 — an earlier draft of
`09_SECTION_20_PACKET.md` said 39, which would have summed to 147 rather than 136. The
per-file table is what makes the arithmetic checkable.

    RETAINED_97_F03_RESULTS=PRESERVED_AS_THEIR_OWN_EXECUTION
    RETAINED_192_F02C_RESULTS=PRESERVED_AS_THEIR_OWN_EXECUTION
    F02C_SOURCE_FREEZE=UNCHANGED
    B4_SOURCE_FREEZE=3_OF_3_UNCHANGED

The original 97 were executed against `22c27c26`/`909ee227`. They are **not** relabelled as
executions of this candidate; the retained nodes are a subset of the 136, not a replacement
for them. B4 blobs re-measured in the working tree:

    8d42790c  iot/f02_ingest.py         UNCHANGED
    0e5c803f  iot/f02_b23_executor.py   UNCHANGED
    2b903ade  iot/f02_b23_validation.py UNCHANGED
    bd49046c2542  iot/f02c_read.py      UNCHANGED

F01 validators and canonical digest authority untouched. No protected scientific source, no
domain-store source and no production migration was modified.

Mutation campaigns, each under its own identity:

    CP02_MUTATIONS=11_KILLED_1_SURVIVED            (historical; unrevised)
    CP03_PACKAGE_A_MUTATIONS=9_KILLED_2_SURVIVED   (historical; unrevised)
    CP03_ENTRY_MUTATIONS=12_KILLED_0_SURVIVED
    CP03_CONNECTED_MUTATIONS=6_KILLED_0_SURVIVED

The two Package A survivors — CP02's R15 `_cmp` and CP03's M4/M8 reservation pair — **remain
survivors**. Their stated redundancy was accepted within measured scope and no artificial
improvement was manufactured. The historical 11-mutant and 12-mutant campaigns were not
re-run. All new mutation execution used an exclusive disposable source assignment, asserted
its anchors, and recorded actual applied mutations, so the new zero-survivor results are not
collection errors.

### Attributed execution

The executable candidate was published **before** the attributed run:

    EXECUTED_CANDIDATE_HEAD=2387550af712290da7a56f9072648022bc4e86a7
    EXECUTED_CANDIDATE_TREE=64a52d868cba7d6367a7423dd353b6437a3bc4c3

The tree was clean (0 dirty files) at measurement. The two commits after it —
`5807ae892f34` and `85cfd189e092` — touch evidence only: 10 of 10 changed paths are under
`docs/M3/central_integration/evidence/`, and the `iot/` and `tests/` trees are byte-identical
between `2387550af712` and the current head (`cc00cebaf869` / `939e937a140b`). The measured
code is therefore the published code.

A06 was additionally re-executed on that published candidate, producing the JSON in
`09.../a06_worker_qualification.json`; the utility that produced it was committed in
`f9c6bc79a80b`, before the run.

### Artifacts

    FULL_COMMITTED_ARTIFACT_VERIFICATION=PASS   8_OF_8_IDENTICAL

Full SHA-256 digests and exact repository-relative paths are in `ARTIFACTS.md` beside this
packet. The executable candidate's own digests are recorded in `PUBLISHED_CANDIDATE.txt`.

---

## 10. Blockers and recommendation

    F03_REMAINING_CONCRETE_BLOCKERS=NONE_WITHIN_THE_AUTHORIZED_SIMULATION_SCOPE

No interface blocker was hit. Both accepted domain services exposed the durable
create-or-resolve behaviour Package B needed, so no protected interface required changing and
the write scope was not broadened.

    F03_PACKAGE_A_BOUNDED_CLOSURE=COMPLETE
    F03_CONNECTED_ACCEPTANCE_RECOMMENDATION=ACCEPT_WITHIN_BOUNDED_SIMULATION_SCOPE
    F04_READINESS=BLOCKED_PENDING_CENTRAL_AUTHORIZATION

F04 is blocked by authorization, not by capability. The connected path is simulation-only and
establishes no physical authority.

## 11. Scope

    REAL_DEVICE_DISPATCH=NOT_AUTHORIZED
    F04_IMPLEMENTATION=NOT_AUTHORIZED
    PHYSICAL_OPERATION=NOT_AUTHORIZED
    PRODUCTION_THRESHOLDS=NOT_AUTHORIZED
    PUBLIC_HTTP_ROUTE=DEFERRED_TO_G01
    GENERAL_ORCHESTRATION=DEFERRED_TO_G02

    STATUS=CP03_CONNECTED_SIMULATION_QUALIFIED_BOUNDED
