# §20 — CP03 continued: connected entry obligations and Package B

    CHECKPOINT=F03_CP03_CONNECTED_SIMULATION

    ENTRY_HEAD=2087ea15ae70e980b448e331bc61c64e731eaf68
    ENTRY_TREE=89151305aaad792b5f0bec9d6ac13a625d647f52
    ENTRY_PARENT=909ee227063e7b3075fb71e718cc3842572e02d2
    ACTUAL_REMOTE_ENTRY_HEAD=2087ea15ae70e980b448e331bc61c64e731eaf68

Entry HEAD measured locally and against the authenticated remote; they agree. No branch
reconciliation was performed and nothing was pushed to the `agrisense` duplicate.

---

## Package A — final entry gate

    PACKAGE_A_FINAL_ENTRY_GATE=PASS

    DISPATCH_RESERVATION=ACCEPTED_PRESERVED
    SAFE_RETRY=ACCEPTED_PRESERVED
    R15=ACCEPTED_PRESERVED

    DURABLE_CLOCK_CONTINUITY=PASS
    DISTINCT_PROCESS_CLOCK_REGRESSION_REFUSAL=PASS
    CONNECTED_DEVICE_EXPIRY_RECHECK=PASS
    CONNECTED_F01_V3_AUTHORITY=PASS
    MANDATORY_DATABASE_ASSIGNMENT=PASS
    ACTUAL_F02_C_WORKER_REUSE_QUALIFICATION=PASS

### A02 — durable clock high-water

    DURABLE_CLOCK_HIGH_WATER=PASS
    DISTINCT_PROCESS_CLOCK_REGRESSION_REFUSAL=PASS

Central's correction was exact: CP03 had calendar validity and terminal-state
non-resurrection, and neither is a clock. Every entry point still compared the caller's
`now_utc` against stored expiry, so a caller supplying an earlier instant moved the ledger
back in time while the command was still AUTHORIZED.

`iot/f03_clock.py` keeps one durable high-water in `f03_ledger_meta` and admits an instant
only if it is not earlier. Equal is admitted (two operations in one second are ordinary);
earlier is refused; later advances it, which is also why catch-up needs no special case.
Admission runs at submit, claim, dispatch, retry, receipt and reconciliation, inside each
caller's transaction so the high-water moves atomically with the state it timestamps.

No tolerance window. Any epsilon is an invented operational threshold, and a backward step
of any size is the thing being refused.

**The required causal witness**, as a control that runs the restart in a genuinely separate
interpreter:

1. submit a command that stays live;
2. advance the durable clock through a legitimate operation;
3. restart in a distinct process;
4. supply an earlier valid UTC instant;
5. the claim and the admission are both refused with `F03ClockError`;
6. `adapter_sends=0` — the refusal happens before any simulated dispatch — and the
   high-water is unchanged at `2026-12-06T00:10:00Z`;
7. legitimate catch-up is then admitted normally.

The decisive case is a LIVE command, not an already-terminal one. Removing the regression
guard fails seven of the entry controls (`7 failed, 44 passed`).

### A03 — connected F01 v3 authority

    ACTUAL_F01_V3_CONNECTED_COMMAND=PASS
    ACTUAL_DURABLE_WIRE_DIGEST=PASS
    CONNECTED_ACK_REJECTION_SEMANTICS=PASS
    CONNECTED_CURRENT_DEVICE_AUTHORITY=PASS
    CONNECTED_RECEIPT_CORRELATION=PASS

Three corrections:

* `build_wire_command` defaulted to v2. It now defaults to **v3**, the controlling
  contract. v2 remains explicitly available and its compatibility evidence keeps its own
  scope. The command bodies are byte-identical between the two, which is exactly why the
  default mattered — it silently pinned every caller to the older version.
* `apply_ack` returned `ACKNOWLEDGED` for any live ACK, so a `rejected` ACK — the device
  refusing the command — was recorded as success. Verdicts are now the F01 vocabulary;
  `received` → `ACKNOWLEDGED`, `rejected` → `ACK_REJECTED`, and anything else is refused
  rather than stored as an unrecognised string. A late rejection keeps its verdict instead
  of being flattened into a generic historical note.
* Receipt identity is bound separately from content: `stable_receipt_id` keys on the
  correlation triple, so two receipts disagreeing about status are *one receipt with
  contradictory content*, refused as a conflict. The existing `receipt_id` is unchanged
  because CP02's conflict semantics are accepted.

`iot/f03_connected.py` derives expected authority from the ledger row, not from the
message. A structural validator accepts a well-formed ACK claiming a digest nobody issued;
the expected values come from the durable command and the trusted device record. Result
kind is derived from the command's intent. The F01 digest is obtained by re-validating
through F01, so F03 never becomes a second canonicalisation authority.

`iot/f03_wire.py` is the one new module A03 introduces; `f03_connected` is its connected
binding. The seven-module CP02 architecture is intact.

### A04 — mandatory database assignment

    MANDATORY_DATABASE_ASSIGNMENT=PASS
    ACTUAL_OPENED_DATABASE_IDENTITY=PASS
    FOREIGN_ENVIRONMENT_REFUSAL=PASS

`expected_identity` defaulted to `None`, so the connected path could decline to name its
database. It is now a `LedgerAssignment` value that must be constructed; `admit()` takes
nothing else.

Identity is verified **after** the connection is open, against the file the connection
actually opened (`PRAGMA database_list`), because a pre-open stat describes a path rather
than the database in use — the same check-then-act already removed once in CP03.

The environment is recorded in the ledger at provision time and compared on admission, so a
valid ledger from another environment is a foreign database rather than a match. The fixture
default is named `FIXTURE_ENVIRONMENT` and can be neither assigned nor admitted, keeping the
development convenience out of the connected path. A rejected database is left byte-identical.

`mode=rw` and the missing-file control are **not reopened**.

### A06 — actual standalone F02-C worker reuse

    ACTUAL_F02_C_WORKER_INVOCATION=PASS
    ACTUAL_F02_C_WORKER_POST_STATE=PASS
    ACTUAL_F02_C_PRODUCER_EXIT=0
    ACTUAL_F02_C_ENCLOSING_EXIT=0

`a06_worker_reuse.py` executes `python -m iot.f02c_worker` as its own process against a
freshly provisioned disposable database, and the supervisor records both exits independently
of the producer's claims.

The ownership gate is **reproduced, not routed around**: the first run deliberately uses a
0755 sandbox and records

    OWNERSHIP: sandbox must be a private owned directory below /tmp      (exit 3)

which is the recorded `ACTUAL_WORKER_ENTRY_REFUSAL=OWNERSHIP_GATE`, measured again rather
than restated. The qualified run uses a 0700 directory directly below `/tmp`, the documented
precondition.

Measured qualified run: producer exit 0, one cycle `completed`, 1 node / 1 channel
projected, and **real durable post-state** — `f02c_evaluation_cycle`, `f02c_node_liveness`,
`f02c_policy_registry`, `f02c_projection_meta` populated; 22 of 47 tables carry content.
Runtime and source identities measured before and after: unchanged.

`B23_SPECIFIC_NEGATIVE_CAUSE=NOT_ESTABLISHED_BY_THAT_PROBE` — preserved, B23 not reopened.

---

## Package B — connected domain simulation

    PACKAGE_B_CONDITIONAL_AUTHORIZATION_STATUS=ACTIVE
    PACKAGE_B_STATUS=CONNECTED_SIMULATION_QUALIFIED_BOUNDED

    ACTUAL_REUSED_DOMAIN_SERVICES=services.pump_simulation.PumpSimulation; services.vent_simulation.VentSimulation
    DURABLE_DOMAIN_OPERATION_CORRELATION=PASS
    ACTUAL_CONNECTED_DOMAIN_AUTHORITY=PASS

### Correlation is create-or-resolve, not a transaction

F03 and the domain services keep **separate SQLite databases** with no shared transaction. A
process can die after the domain wrote its operation and before F03 wrote the link. The
adapter does not claim atomicity. It derives the domain `event_id` deterministically from the
F03 command identity — a function of the command alone, because its entire purpose is to be
the same value after a restart — and records the link intent *before* the call. A restart
resolves to the same operation through the domain's own idempotency.

Measured: interruption after domain create but before linking resolves to the **same**
operation on retry with `duplicate=True`; the link then completes without touching the domain
again. The window is real and is reported.

Duplicate-effect prevention is the union of two mechanisms: F03's durable pre-send
reservation stops the same attempt dispatching twice, and the domain's `event_id` idempotency
stops the same command creating two operations even when a later attempt is legitimate.
Neither substitutes for the other.

### Connected irrigation

    CONNECTED_IRRIGATION=PASS
    WATER_LEDGER_CONSERVATION=PASS
    DUPLICATE_PUMP_OPERATION_REFUSAL=PASS

    PUMP_RESOURCE=v1:["farm","plot"]

Exact command-to-operation correlation through the real service; the adapter was invoked
once. An ACK changes nothing about the pump and nothing about the disposition. A created
operation is **not** counted as delivered water — `delivered_ml` stays 0 for an operation that
was only created. A stale-moisture command is refused by the domain with
`blocked_sensor`, recorded as `TRANSPORT_REFUSED` with the domain's own words in dispatch
history.

### Connected dual-window simulation

    CONNECTED_WINDOW_A=PASS
    CONNECTED_WINDOW_B=PASS
    PARTIAL_WINDOW_FAILURE=PASS
    ACTUAL_UNKNOWN_POSITION_REFUSAL=PASS

    WINDOW_A_RESOURCE=vent_v1:["farm","plot","a"]
    WINDOW_B_RESOURCE=vent_v1:["farm","plot","b"]

Lanes are structurally separate: the adapter holds exactly one lane, so cross-window
attribution is impossible rather than checked. There is no windowless default — `window` must
be `'a'` or `'b'`, and `'legacy'` is refused.

**The unknown-position refusal is the accepted domain's**, produced from its own persisted
state at the real canonical resource key:

    vent state for 'vent_v1:["farm","plot","a"]' is not initialized to a known position
    (reported_state='unknown'); no lifecycle operation may be created

The control drives the service into that state through its own table; nothing is programmed
to throw an equivalent error. A second control asserts an uninitialized lane is refused by
the service itself.

Partial failure is conserved: Window A dispatches and links, Window B is refused, and the
failure is scoped to B — A's link is untouched.

    CONNECTED_RESTART_RECONCILIATION=PASS
    NO_DUPLICATE_DOMAIN_OPERATION=PASS
    NO_PHYSICAL_AUTHORITY=PASS

---

## Evidence

    ACTUAL_REQUIRED_POPULATIONS=97_RETAINED_PLUS_28_NEW_ENTRY_PLUS_11_CONNECTED
    ACTUAL_JUNIT_RESULTS=F03:136_PASS_0_FAIL_0_ERROR_0_SKIP; F02C:192_PASS_0_FAIL_0_ERROR_0_SKIP
    ACTUAL_PRODUCER_EXITS=0
    ACTUAL_ENCLOSING_EXIT=0
    ACTUAL_DURABLE_POST_STATE=PASS
    ACTUAL_NEW_MUTATIONS=ENTRY:12_KILLED_0_SURVIVED; CONNECTED:6_KILLED_0_SURVIVED

    RETAINED_97_F03_RESULTS=PRESERVED_AS_THEIR_OWN_EXECUTION
    RETAINED_192_F02C_RESULTS=PRESERVED_AS_THEIR_OWN_EXECUTION
    F02C_SOURCE_FREEZE=UNCHANGED
    B4_SOURCE_FREEZE=3_OF_3_UNCHANGED
    RUNTIME_QUALIFICATION=PASS

The original 97 were executed against `22c27c26`/`909ee227` and are **not** relabelled as
executions of this candidate. The 136 reported here are a new execution of the retained 97
plus **28** new entry controls plus the 11-control Package B population — the retained nodes
are a subset, not a replacement.

Composition, by file, both at Package A and at this candidate:

| File | Package A (97) | This candidate (136) |
|---|---|---|
| `tests/test_f03_cp02_isolated.py` | 40 | 40 |
| `tests/test_f03_b07_matrix.py` | 17 | 17 |
| `tests/test_f03_cp03_entry.py` | 40 | 68 |
| `tests/test_f03_cp03_connected.py` | — | 11 |
| **total** | **97** | **136** |

All 97 Package A node identities were compared by name against the current collection:
**0 missing**. The entry population grew by 28, not 39. An earlier draft of this packet said
39, which would have summed to 147 rather than 136; the count above is the measured one and
the per-file table is what makes the arithmetic checkable.

B4 blobs re-measured in the working tree: `8d42790c` `f02_ingest.py`, `0e5c803f`
`f02_b23_executor.py`, `2b903ade` `f02_b23_validation.py` — UNCHANGED. `f02c_read.py` still
`bd49046c2542`. F01 source untouched.

Mutation results, reported under their own identities:

    CP02_MUTATIONS=11_KILLED_1_SURVIVED        (historical; unrevised)
    CP03_PACKAGE_A_MUTATIONS=9_KILLED_2_SURVIVED   (historical; unrevised)
    CP03_ENTRY_MUTATIONS=12_KILLED_0_SURVIVED
    CP03_CONNECTED_MUTATIONS=6_KILLED_0_SURVIVED

The two Package A survivors remain survivors, as accepted.

### Candidate and publication

    EXECUTED_CANDIDATE_HEAD=2387550af712290da7a56f9072648022bc4e86a7
    EXECUTED_CANDIDATE_TREE=64a52d868cba7d6367a7423dd353b6437a3bc4c3
    EXECUTED_CANDIDATE_PARENT=3d01bb6053cd5ec0918eaebecd83d9bd863c0eba

    PROTECTED_REFERENCES=10_OF_10_IDENTICAL
    GUARDED_PUBLICATION=PASS
    FULL_COMMITTED_ARTIFACT_VERIFICATION=PENDING_AT_PACKET_WRITE

The candidate was published **before** the attributed execution above; the tree was clean
(0 dirty files) at measurement. Artifact paths and full SHA-256 digests are finalized in
`ARTIFACTS.md` in a separate commit, because a manifest cannot contain its own digest and a
packet cannot claim its future commit hash.

---

## Blockers and recommendation

    F03_REMAINING_CONCRETE_BLOCKERS=NONE_WITHIN_THE_AUTHORIZED_SIMULATION_SCOPE

No interface blocker was hit: both accepted domain services exposed the durable
create-or-resolve behaviour Package B required, so no protected interface needed changing and
scope was not broadened.

    F03_CONNECTED_ACCEPTANCE_RECOMMENDATION=ACCEPT_WITHIN_BOUNDED_SIMULATION_SCOPE
    F04_READINESS=BLOCKED_PENDING_CENTRAL_AUTHORIZATION

F04 is blocked by authorization, not by capability. The connected path is simulation-only and
establishes no physical authority.

## Scope

    REAL_DEVICE_DISPATCH=NOT_AUTHORIZED
    F04_IMPLEMENTATION=NOT_AUTHORIZED
    PHYSICAL_OPERATION=NOT_AUTHORIZED
    PRODUCTION_THRESHOLDS=NOT_AUTHORIZED
    PUBLIC_HTTP_ROUTE=DEFERRED_TO_G01
    GENERAL_ORCHESTRATION=DEFERRED_TO_G02

    STATUS=CP03_CONNECTED_SIMULATION_QUALIFIED_BOUNDED
