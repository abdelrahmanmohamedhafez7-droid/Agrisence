# §20 — CP03 Package A qualification packet

**Candidate:** `909ee227063e7b3075fb71e718cc3842572e02d2` (published before attribution)
**Measured on:** that commit, clean working tree (0 dirty files at measurement time)
**Result:** 97 F03 controls passed, 192 F02-C tests passed.

Package A is qualified. **Package B has not started.** Nothing below claims Package B.

---

## A01 — dispatch ownership and duplicate-effect prevention

Central's finding, confirmed and reproduced before correction: `dispatch()` re-read the
disposition and expiry, called `adapter.send()`, and only then wrote `SENT`. That is a
record of what happened, not prevention of it. The second half was worse: an interrupted
send leaves the attempt `CLAIMED` with a matching owner token, so a replay was
**indistinguishable from a fresh claim** — the state was identical.

`_reserve_for_send` now establishes, in one `IMMEDIATE` transaction before the adapter is
reachable: exact command and attempt; owner token equal to the durable row's; state
`CLAIMED`; not already reserved; not already sent; disposition still `AUTHORIZED`; expiry
not passed. It then writes `reserved_at_utc`/`reserved_by` — the durable pre-send
reservation, committed with the checks. The reservation is what makes an interrupted send
**non-repeatable** rather than merely non-retried: the row still reads `CLAIMED`, but
`reserved_at_utc` is set and the second dispatch is refused.

Adapter invocations are counted, not inferred from final state. A counting adapter records
every `send()`; the controls assert the count, so "no duplicate" means "the adapter was
called once", not "the database looks right afterwards". Concurrency is exercised with four
racing claims on one attempt.

**`retry_attempt` eligibility is now positive.** It previously refused `CLAIMED` and
permitted everything else — treating administrative abandonment as proof of non-delivery,
which Central explicitly forbade. It now requires an `ABANDONED` attempt whose
`failure_reason` establishes the send did not happen. `PENDING`, `SENT`, `CLAIMED` and
`UNCERTAIN_RESOLVED_AS_ABANDONED` are all refused. `failure_reason` became a stable code
for this reason; the prose moved to append-only dispatch history.

## A02 — trusted time

`require_utc_instant` was shape-only and accepted `2026-13-45T99:99:99Z` and
`2026-02-31T00:00:00Z`. This was not cosmetic: F03 stores instants as text and compares
them lexically, so a malformed value also sorts wrongly and an expired command could
compare as current. Groups are now parsed through `datetime`, rejecting impossible months,
days and leap years.

Expiry is enforced at submission, dispatch, retry and receipt classification. A simulated
device boundary rechecks expiry against its own clock independently of the server's. The
downward-clock control confirms a rewound clock cannot revive a command: `EXPIRED` is a
durable transition, not a derived comparison.

## A03 — actual F01 wire compatibility

CP02 used an internal vocabulary (`accepted`/`failed`, `succeeded`) and described it as the
accepted contract **without ever validating a mapping to it**. `iot/f03_wire.py` maps F03
onto F01 (`received`/`rejected`, `completed`) and delegates every structural, canonical and
correlation decision to the `f01_contracts` validators. No parser, canonicaliser or digest
is reimplemented — a second implementation of a canonical form is a second canonical form.

The F01 content digest derives from validated wire bytes. F03's own `command_digest()`
covers a different preimage; `WireBinding` carries both and `is_f03_digest_equivalent` is
structurally `False`, so the local digest cannot be passed off as the F01 digest.

A `rejected` ACK maps to `failed` with `is_success=False` and is asserted not to read as
success. Session, boot and node correlation is checked in F03 because F01 deliberately does
not decide peer identity; resource and result-kind correlation is left to F01's validator
rather than duplicated.

**A fifth defect was found here.** The inbox classified receipts from the **stored
disposition**, so an ACK arriving after expiry but before reconciliation was `applied`.
Authority is now revalidated against the clock and the ledger is moved to `EXPIRED` as a
side effect, so the two views agree afterwards. Late ACK and late result both control.

## A04 — non-creating reopen and environment assignment

`open_existing` now opens with `?mode=rw`, which SQLite will not create. The assignment
carries a `dev:ino` identity: a byte-identical copy of a valid ledger validates perfectly
and is still refused, because a valid schema is not proof of identity. Validation runs
before journal configuration, so a damaged file is not reconfigured on the way in.

**A defect in CP03's own work was found by a surviving mutation and fixed.** The module
still began with `if not path.exists()` — the check-then-act A04 exists to remove — sitting
in front of the `mode=rw` open. Because the two agree in every non-racing case, no ordinary
control could tell them apart; replacing `mode=rw` with `mode=rwc` changed nothing
observable. The pre-check is deleted and the refusal now derives from the open itself. The
discriminating control patches `Path.exists` to report `True` for a ledger that is not
there: a pre-check waves it through, `mode=rw` still refuses.

## A05 — R15, resolved without deleting the safeguard

CP02 recorded R15 as a survivor and argued the guard was unreachable. That was true of the
path CP02 exercised and false in general: after `reconcile()` the command is `REFUSED`, but
a caller that enumerates work **without** reconciling first passes straight through
`pending_commands()`' expiry check. The new control exercises that supported path and the
mutation is killed.

**The CP02 record stays 11 KILLED / 1 SURVIVED.** CP03's separate sweep is reported in
`MUTATIONS.md`, including the two surviving redundancies, which are described as defence in
depth rather than counted as kills.

## A06 — F02-C connected reuse

`test_A06_accepted_f02c_source_is_unchanged` pins `iot/f02c_read.py` to the accepted R5 blob
`bd49046c2542`, so a worker execution cannot silently certify a modified worker. F02-C
source is **unchanged** — 192 passed, and the frozen B4 blobs re-measured in the working
tree: `8d42790c` `f02_ingest.py`, `0e5c803f` `f02_b23_executor.py`, `2b903ade`
`f02_b23_validation.py` — all UNCHANGED. No F02-C source change was made or needed.

---

## Preservation

The seven-module F03 architecture is intact; `f03_wire.py` is the one new module and exists
because A03 required its own file to hold the bridge without inflating an existing one. The
separation of simulation ledger, server-minted identity, typed fixture authorization,
append-only receipts, claim exclusion, explicit uncertainty and the adapter protocol is
unchanged. R14 now pins the module set **by name** rather than by count — with eight names
listed, a substitution cannot hide behind a stable length.

Schema is versioned 1 → 2. An old ledger is refused rather than upgraded in place: this is a
fresh disposable-database correction, not a migration.

## Scope

`REAL_DEVICE_DISPATCH` = NOT_AUTHORIZED · `PHYSICAL_OPERATION` = NOT_AUTHORIZED ·
`F04_IMPLEMENTATION` = NOT_AUTHORIZED · `PRODUCTION_THRESHOLDS` = NOT_AUTHORIZED

Preserved verbatim: `ACTUAL_WORKER_ENTRY_REFUSAL=OWNERSHIP_GATE`,
`B23_SPECIFIC_NEGATIVE_CAUSE=NOT_ESTABLISHED_BY_THAT_PROBE`.

D07 remains the frozen fifteen-row matrix; the eighteen named predicates are supplements,
not replacements.
