# B03 / B06 — transactional outbox and the connected-adapter boundary

Two things in CP02 forced decisions the frozen design deliberately left to
implementation. Both are recorded here because both are places where a plausible-looking
alternative is wrong in a way that only shows up after a crash or a retry.

## B03 — ledger row and dispatch intent are one commit

`f03_ledger.submit` writes the command row and the initial outbox row inside a single
transaction. The control `test_B03_ledger_and_initial_outbox_are_one_transaction` reads
both rows back; `test_B03_rollback_leaves_neither_row` forces a failure *after both
writes* (anchored on `get_command`, which `submit` calls last) and asserts that neither
row survives.

The alternative — write the command, commit, then insert the intent — produces a command
that is authorized and has no delivery path. It is invisible until reconciliation runs,
and it looks exactly like a command that was never intended to be sent. One commit
removes the state rather than detecting it.

Three details that are load-bearing and easy to get wrong:

**Outbox CHECKs are implications, not biconditionals.** The first version asserted
`(state='CLAIMED') = (claimed_at_utc IS NOT NULL)`. That fails the moment an
already-claimed attempt is abandoned: the row keeps its claim instant, and demanding
`NULL` there would erase the history the table exists to preserve. The correct forms are
`state <> 'CLAIMED' OR claimed_at_utc IS NOT NULL`, and likewise for `SENT`.

**`SENT` is written only after the adapter returns.** Writing it before the call would
record a delivery that may never have happened. `DispatchInterrupted` derives from
`BaseException` deliberately, so a broad `except Exception` in a caller cannot swallow
the one signal that says the process may have sent something.

**An uncertain attempt stays `CLAIMED` and is never reissued automatically.**
`retry_attempt` refuses a `CLAIMED` attempt with "possibly sent". Resolving it is an
explicit, recorded decision (`UNCERTAIN_RESOLVED_AS_ABANDONED` in dispatch history), not
a retry. This is R10: the mutation that makes `CLAIMED` retryable is killed by
`test_B07_R10_uncertain_dispatch_is_never_reissued`.

## B06 — what a connected adapter must provide

CP02 exercises the domain boundary only through `FixtureOperationAdapter`. The shape a
real adapter must satisfy is stated as a Protocol in `f03_authority.py` rather than as
prose, because prose cannot be checked.

The required method is **`create_or_resolve`**, not `create_operation`:

```python
def create_or_resolve(request_id, *, resource_key, intent, parameters,
                      operation_version) -> OperationIdentity
```

`test_B06_fixture_adapter_resolves_before_creating` shows the property: the same
`request_id` called twice yields the same operation and `created_count == 1`.

The reason for that name is the crash window. If an adapter creates the domain operation
and the process dies before the ledger link is written, a naive `create_operation` will
happily create a *second* operation on restart. Domain-first ordering does not prevent
this; it causes it. Resolution by stable request identity before creation is the only
ordering that closes the window, and the Protocol requires it so an adapter that cannot
do it fails to type-check rather than failing in production.

### `CONNECTED_ADAPTER_REQUIREMENTS`

Recorded in `f03_authority.py` as five named requirements. A connected adapter must:

1. resolve by stable request identity before creating any domain operation;
2. return an identity that is stable across process restarts, not process-local;
3. refuse rather than approximate when the domain cannot answer (an unknown position is
   a refusal, never a default);
4. perform no transport, network or actuation work inside the adapter — that belongs to
   the outbox and its transport, and mixing them makes the transaction boundary a lie;
5. report its own provenance so a receipt can distinguish a fixture from a connected
   result.

None of these is exercised against a real pump or vent service in CP02, because
`REAL_DOMAIN_OPERATION_INTEGRATION=NOT_AUTHORIZED`. What CP02 proves is that the
boundary *shape* admits a correct adapter and rejects a naive one; it does not prove that
any particular connected adapter is correct.

## What is deliberately not claimed

* **No exactly-once physical execution.** The outbox distinguishes not-sent,
  possibly-sent, handed-to-transport, acknowledged and independently-resolved. It does
  not claim that a possibly-sent command executed exactly once, because that claim is not
  available from a single database.
* **No cross-database atomicity.** The domain operation and the ledger row live in
  different stores. `create_or_resolve` makes the seam recoverable; it does not make it
  atomic.
* **No physical confirmation from a receipt.** `REPORTED_SUCCEEDED` is what the evidence
  says, not what the pump did. `evidence_quality != 'qualified'` degrades the verdict to
  `REPORTED_UNKNOWN`.
