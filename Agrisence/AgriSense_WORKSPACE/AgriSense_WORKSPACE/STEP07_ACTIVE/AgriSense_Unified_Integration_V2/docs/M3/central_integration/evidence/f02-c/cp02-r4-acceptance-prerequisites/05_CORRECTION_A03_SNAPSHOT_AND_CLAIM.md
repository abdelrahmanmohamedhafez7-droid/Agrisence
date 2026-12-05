# A03 — one read snapshot, and independent claim authority

**Requirement:** `COMBINED_READ_SNAPSHOT`, `INDEPENDENT_CLAIM_AUTHORITY`
**Status:** `PASS`
**Insertion point:** `iot/f02c_read.py::node_view`, `node_status`, and the claim block
**Control file:** `tests/test_f02c_r4_acceptance.py` (4 tests, prefix `test_A03_`)

## Defect A — two transactions behind one asserted view

`node_view` called the two sub-reads in sequence:

```python
view = node_status(conn, scope=scope, node_id=node_id)      # opens BEGIN ... COMMIT
channels = channel_status(conn, scope=scope, node_id=node_id)  # opens BEGIN ... COMMIT
```

Each opened and closed its **own** transaction. A writer committing between them produced
a payload whose node-level facts came from one database state and whose channel rows came
from another — while the document still asserted a single, coherent account. Scope
resolution, node authority and the originating-event read additionally happened outside
either boundary in the node-scope path.

R3 had already established that *within* `channel_status` the snapshot had to exist before
the first relevant query; the same argument applies one level up, and had not been made.

### Correction

`node_view` now owns exactly one transaction, opened before the first query, and the
sub-reads join it:

```python
if conn.in_transaction:
    raise RuntimeError('node_view requires snapshot ownership')
conn.execute('BEGIN')
try:
    result = _node_view_in_snapshot(conn, scope=scope, node_id=node_id)
except BaseException:
    conn.execute('ROLLBACK')
    raise
conn.execute('COMMIT')
```

`node_status` and `channel_status` accept `_snapshot_owned=True` and skip their own
`BEGIN`/`COMMIT` in that case; `channel_status` still refuses an *unowned* caller
transaction exactly as before. Scope resolution, node authority, the originating event,
the device claim, the channel subject inventory, the projection rows and the historical
entitlement all now read inside the one boundary.

A caller that already holds a transaction is refused rather than silently joined: the
function will not report a consistency guarantee it does not own.

### Control

`test_A03_all_reads_share_one_consistency_boundary` wraps `node_authority` and asserts
`conn.in_transaction` is true at **every** invocation during a `node_view`, and that the
boundary is closed afterwards. `test_A03_snapshot_rejects_a_caller_owned_transaction`
proves the refusal path.

## Defect B — the claim inherited the liveness verdict

The device claim was validated against the liveness result:

```python
claim_current = (authorized and c[4] == authority.session_id)
```

`authorized` is the verdict on the **liveness projection**, which may be backed by a
telemetry event. So a claim whose own originating heartbeat evidence had been withdrawn
stayed `CURRENT` as long as *any* telemetry still made the node look live. Telemetry
liveness was authorizing a heartbeat claim — two different message-kind authorities
treated as one.

### Correction

`_claim_origin_disposition` revalidates the claim on its own terms, independently of the
liveness verdict:

- the authority must be currently eligible;
- the session recorded on the claim must be the current session;
- the claim's `source_boot_id` must be the current boot;
- the claim's `source_sequence` must resolve to an **accepted heartbeat event of that
  boot**, and that event's session, credential version and binding revision must all be
  current;
- the node's `heartbeat_node` grant must still be active.

A claim that fails any of these is reported `INVALIDATED_NOT_CURRENT` with a bounded
`reason_code`, and its **value, source boot and receipt instant are withheld** (all were
already `None`; only the reason was added).

### Control

`test_A03_telemetry_liveness_does_not_authorize_a_heartbeat_claim` projects a heartbeat
claim, then withdraws **only** the `heartbeat_node` grant while telemetry keeps flowing.
The node still reads `ONLINE`; the claim must not read `CURRENT`, and must carry no value
or source metadata.

### Measured discrimination

```
corrected code          : 12 passed
pre-correction claim    : 1 failed
                          test_A03_telemetry_liveness_does_not_authorize_a_heartbeat_claim
                          AssertionError: assert 'CURRENT' != 'CURRENT'
```

The original expression returns `CURRENT` for the invalidated claim.

## Defect C — restricted scope widening (regression check)

The requirement also restates that a restricted farm/plot scope must not be widened by a
node-wide flag. The architecture preserves the distinction: a caller without
`scope.node_scope` receives `SCOPE_CHANNEL_SLICE_ONLY` with `liveness`, `authority`,
`last_claimed_status` and `policy` all `None` — not a populated view with fields blanked —
and only channels whose own scope falls inside the caller's. This was already correct and
is pinned by `test_A03_restricted_scope_cannot_be_widened_by_a_node_flag`, plus the
retained R3 `test_A2_conflicting_node_and_plot_scope_does_not_widen` and
`test_A2_foreign_scope_is_refused_without_disclosure`.

## What this correction does not do

- No nested or competing transaction is introduced anywhere.
- No new node-level fact is exposed to a restricted caller.
- The claim remains a **claim** (`authority='device_claim'`); it is never promoted to a
  server verdict, and no physical state is inferred.
