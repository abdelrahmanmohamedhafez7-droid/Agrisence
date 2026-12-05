# SECTION 23 — Coordination packet · F02-C CP02-R5 + F03 CP02

**Status:** `COMPLETE_BOUNDED`. Both packages delivered, both published, both measured
against published objects. This is not milestone acceptance.

```
CHECKPOINT=F02_C_CP02_R5_REUSE_CLOSURE + F03_CP02_ISOLATED_IMPLEMENTATION
```

## Entry state, measured

```
ENTRY_HEAD=cd1bca5b734badb3b04983994c2c9376910849ca
ENTRY_TREE=bddc5ae050b79e444672ecdc32d0a83a6967c202
ENTRY_PARENT=079c50ec055c688afa4c6a5fecd7c34a7ec5d9c8
AUTHORIZED_BRANCH=refs/heads/arena/b7904c38-agrisence
```

The branch literal was copied from the assignment, not retyped from memory. The
one-character-duplicate ref `refs/heads/arena/b7904c38-agrisense` was refused by the
guard's exact-match control on every invocation (6 wrong spellings refused, approved
literal accepted).

## Published chain

Four commits, each published before the work that credits it.

| # | Commit | Tree | Group | Content |
|---|---|---|---|---|
| 1 | `fee52a1a05e843d0cc0a2ca8c5ab42dcc5941d13` | `4711499b…` | F02C_EXECUTABLE | A01/A02 reuse-boundary corrections |
| 2 | `1a8c4b5ba6fa77ae0eb2cafefe64077f9894a6a0` | `6fb53f22…` | F03_EXECUTABLE | 7 modules + 40 CP02 controls |
| 3 | `453c4ef693e0560c43870a5070176268a43f531d` | — | F03_EXECUTABLE | B07 D07 matrix, 17 controls |
| 4 | `8d2a05d3d9f8c9f69f0774d3292b978da540f529` | `036acc39…` | COORDINATION_EVIDENCE | evidence packet, guard extension |

```
PUBLISHED_HEAD=8d2a05d3d9f8c9f69f0774d3292b978da540f529
PUBLISHED_TREE=036acc39b2d8a90f626b490c8b5d737af5650863
PUBLICATION_MECHANISM=EXISTING_GUARD_EXTENDED (single literal destination)
POST_PUBLICATION_VERIFICATION=REMOTE_HEAD_EQUALS_CANDIDATE
MIXED_GROUP_COMMITS=0
```

### On this packet's own commit hash

The commit that publishes *this document* is not in the table above and its hash is not
claimed anywhere in this document. A packet cannot contain its own future commit hash, and
an earlier packet in this series was corrected for implying otherwise. The table lists the
identity of what was published **before** the packet that describes it; the final
publication identity is reported in the handoff message that accompanies the push, not
inside the pushed content.

The `PUBLISHED_HEAD` above is therefore the head at the moment of writing — commit 4 — and
is a fact about the past, not a prediction.

## Guard results

```
GUARD_WRONG_SPELLING=6 refused, approved literal accepted
GUARD_GROUP_CHECK=fee52a1a:F02C_EXECUTABLE:6 paths
GUARD_GROUP_CHECK=1a8c4b5b:F03_EXECUTABLE:8 paths
GUARD_GROUP_CHECK=453c4ef6:F03_EXECUTABLE:1 paths
GUARD_GROUP_CHECK=8d2a05d3:COORDINATION_EVIDENCE:11 paths
GUARD_MIXED_COMMIT_CONTROL=REFUSED_EXIT_1
PROTECTED_REFS_UNCHANGED=10/10
FORCE_PUSH_AVAILABLE=NO
```

The guard refused a genuinely mixed commit during this checkpoint (an early evidence
staging that swept executable paths in with documents), which is the control working rather
than a close call. Two defects in the guard were found and fixed by that refusal:

* the prefix table matched `evidence/f02-c/` before the more specific R5 evidence prefix,
  so a legitimate coordination commit was judged a mixture;
* the guard file itself lived in the F02-C group, so editing it mixed groups by
  definition.

## Package A — F02-C reuse boundary

### A01 — event-specific telemetry authority

`_liveness_origin_disposition` now resolves the exact originating accepted event and
applies that event's own telemetry authority before presenting liveness as current. At
least one of the event's own observations must be eligible; other withdrawn observations
are not disclosed.

The standalone `node_status` path now owns and enforces a real snapshot rather than
accepting an unchecked `_snapshot_owned=True` flag, which was not proof of anything. The
combined node-view snapshot is preserved, as is the farm/plot-versus-node-wide refusal. No
read-interface redesign.

Control: two authorized channels → telemetry on A → project → withdraw A, keep B → read
before another worker cycle. The result is non-permissive, with no protected invalidated
evidence, and recovery requires a new eligible event. Reverting the fix produces a leaked
`e-temp` observation and `presently_authorized=True` — the control discriminates.

### A02 — expected refusal leaves no trace

An expected `PolicyError` is now caught inside the transaction boundary, so a refusal
leaves the projection and cycle rows unmodified and no open transaction, and the
assignment is not left uncertain. The next worker with a valid policy completes.

Unexpected commit or ownership uncertainty stays fail-closed. Identity→digest is immutable:
the primary key blocked duplicates only, so two triggers now refuse update and
delete/re-register as well.

Reversing the fix produces `runtime ownership interrupted or malformed`, which is the
refusal path the control exists to distinguish from a clean refusal.

### A03 — post-publication attribution

**The R4 prepublication run is not presented as certification.** `06_A03_POSTPUBLICATION_ATTRIBUTION.md`
records an execution that happened after publication, against a clean detached worktree at
the published commit, with zero source files modified.

Two defects in the first version of this packet are corrected there, not overwritten:

* the first `attribution.json` was a prepublication record committed as if it were the
  postpublication run;
* the first A03 document was written in the attribution worktree and never committed, so
  the packet shipped without the document explaining its own numbers;
* the F03 population was 40 nodes while the packet published a 57-node artifact set. The
  harness now refuses that drift, and the reconciling run is the one recorded.

```
A03_CANDIDATE=8d2a05d3d9f8c9f69f0774d3292b978da540f529
A03_F02C=192/192 required, 0 failures, 0 skipped, producer exit 0
A03_F03=57/57 required, 0 failures, 0 skipped, producer exit 0
A03_ENCLOSING_EXIT=0
A03_SOURCE_DRIFT=none
```

Preserved verbatim, and deliberately not re-probed:

```
ACTUAL_WORKER_ENTRY_REFUSAL=OWNERSHIP_GATE
B23_SPECIFIC_NEGATIVE_CAUSE=NOT_ESTABLISHED_BY_THAT_PROBE
```

Nothing in this checkpoint changed a worker entry protocol or a B23 control, so re-running
the probe could only produce a different measurement of unchanged code. The 972-node
population, the 35-mutant campaign and the 176-node shared set were not re-run for the same
reason: no affected dependency changed.

## Package B — F03 CP02 isolated implementation

Seven modules, 57 executable controls, one disposable SQLite file.

```
f03_contracts        vocabulary, identities, resource keys derived from accepted F01 encoders
f03_schema           exact DDL, verbatim shape validation, atomic provisioning, insert-only triggers
f03_ledger           command identity, lifecycle, ledger+outbox in ONE transaction
f03_outbox           exclusive claiming, append-only history, SENT only after the adapter returns
f03_inbox            content-addressed receipts, duplicates idempotent, conflicts preserved
f03_reconciliation   not-sent vs possibly-sent, explicit resolution of uncertainty
f03_authority        trusted-caller gate and the B06 DomainOperationAdapter protocol
```

### The five decisions, implemented as decided

**D1** separate isolated simulation SQLite ledger, explicitly assigned. No default path and
no implicit creation: `open_existing` refuses a missing file rather than creating one.
Command history and dispatch intent only — no competing domain authority, and no
cross-database atomicity claim.

**D2** server mints `command_id`; the client supplies a stable `request_id`. Identical
content under one request identity resolves to the first command; different content is
refused so the two can never be conflated.

**D3** expiry validated at submission and again immediately before dispatch, against the
caller's clock. A missing or regressed clock cannot extend authority; an expired command
never leaves, however long it sat.

**D4** no automatic purge.

**D5** startup/reconnect reconciliation plus a pre-dispatch check. No periodic sweep: G02
owns cadence, and inventing one here would invent an operational parameter.

### Two design questions answered in code

**ACK receipt identity is keyed on the command, not the reported status.** Keying it on
status made "accepted" then "failed" two independent receipts that both applied, silently
losing the contradiction. Result evidence is keyed on content instead, because one command
may legitimately accumulate several observations.

**Outbox CHECKs are implications, not biconditionals.** A row that *was* claimed keeps its
claim instant after being abandoned or sent. Demanding `NULL` there would erase the history
the table exists to keep.

### B06 — stated as a Protocol, not prose

The required method is `create_or_resolve`, not `create_operation`. Domain-first ordering
does not prevent a duplicate operation after a crash between creating the operation and
writing the ledger link; it causes it. Resolution by stable request identity before
creation is the only ordering that closes the window.

`CONNECTED_ADAPTER_REQUIREMENTS` names five requirements. CP02 exercises the boundary only
through `FixtureOperationAdapter`; no pump or vent service is called.

### B07 — the frozen D07 matrix

**A row-count correction.** My earlier working note claimed **eighteen** D07 rows named
`EXACT_SCHEMA_AND_REOPEN` … `NO_PHYSICAL_AUTHORITY`. The frozen matrix contains **fifteen**
rows, `R01`–`R15`, and states "15 rows. Not 150." A repository-wide grep finds none of the
eighteen names. They were my own shorthand, never published, and are not used. The
fifteen-row figure is the one traceable to a frozen document and should be the one carried
forward.

All 15 rows have positive and negative controls. Twelve causal mutations; eleven killed:

```
R01/R12  supersession disabled                     KILLED
R03      windowless identity accepted              KILLED
R04      dispatch-time expiry gate removed         KILLED
R05      reconcile stops marking expired           KILLED
R06/R07  existing-receipt short-circuit removed    KILLED
R08      absence encoded as a disposition          KILLED
R09      admission authorization check removed     KILLED
R10      uncertain CLAIMED attempt made retryable  KILLED
R13      scope predicate dropped from lookup       KILLED
R14      import http.client at module scope        KILLED
R14      import socket at module scope             KILLED
R15      pending_commands expiry filter removed    SURVIVED
```

**The survivor is reported as a survivor.** `reconcile()` already moves expired commands to
`EXPIRED` and abandons their outbox rows in one transaction, so `pending_commands` can never
observe the state its expiry check guards. It is unreachable defence in depth: correct,
cheap, and impossible to exercise through the public API. Three ways to make the table read
12/12 were available and rejected — delete the safeguard, weaken the mutation, or hand-edit
a database state `reconcile` cannot produce. A test of an unreachable state proves nothing
about the reachable one.

Two controls were widened *because* mutations escaped them, which is the point of measuring
rather than asserting: R14's forbidden-symbol list named expressions (`socket.socket`) rather
than capabilities, so a bare `import http.client` walked past it; and three mutations
initially reported false survivors because their anchors did not match and the tests were
measuring unmodified code.

### Row applicability

R09's domain half is marked `PENDING_CONNECTED_VERIFICATION`: the ledger half is proven
(when the domain refuses, no row is written), but that the real ventilation service refuses
on `UNKNOWN` position cannot be shown without
`REAL_DOMAIN_OPERATION_INTEGRATION`, which is `NOT_AUTHORIZED`.

R14 is proven as an absence over a named, reviewed set of transport and process-execution
entry points — not over every conceivable route to a device, which no inspection can claim.

## Scope held

```
REAL_DOMAIN_OPERATION_INTEGRATION=NOT_AUTHORIZED
REAL_DEVICE_DISPATCH=NOT_AUTHORIZED
PUBLIC_HTTP_ROUTE=DEFERRED_TO_G01
GENERAL_ORCHESTRATION=DEFERRED_TO_G02
PRODUCTION_THRESHOLDS=NOT_AUTHORIZED
PHYSICAL_OPERATION=NOT_AUTHORIZED
```

Every control runs against a disposable SQLite file under `tmp_path`. The only dispatch
adapter is `SimulationDispatchAdapter`. No network, GPIO, relay, pump or servo path exists,
and R14 asserts that structurally.

No force-push, no reset, no merge, no deployment, no raw database publication, no runtime
binary publication, no secrets. Frozen B4 blobs unchanged: `8d42790c` / `0e5c803f` /
`2b903ade`.

## Runtime

```
CPYTHON=3.12.12
SQLITE=3.50.4
PYTEST=9.2.0
RUNTIME_ROOT=/home/user/agrisence-a3/runtime
RUNTIME_REBUILT=NO
```

The surviving qualified runtime was reused throughout. No rebuild.

## What remains open

* CP02 completion is **not** milestone acceptance. Acceptance is Central's to grant.
* Connected domain operation integration, real device dispatch, public HTTP routes,
  general orchestration and production thresholds all remain unauthorized, as above.
* R09's domain half and R15's survivor are the two rows where the isolated evidence is
  explicitly bounded.
* The eighteen-row figure in my earlier notes is withdrawn in favour of the fifteen frozen
  rows.
