# A1 submission ordering — bounded increment, not Batch A closure

Entry 7aa0f607. F03 submit still uses its existing transaction and request-id replay
semantics. It now scans all live candidates and checks same/newer-version conflicts
before modifying earlier commands. An expired-at-submission command is still recorded
EXPIRED without an outbox entry but no longer supersedes a live run. Only a valid,
non-expired new command supersedes older versions, atomically with its own insertion.

Focused controls exercise invalid stop shape, expired newer stop, an actual owner-ledger
multi-live legacy conflict state, valid newer supersession and exact replay. The
multi-live setup uses an explicit test-only DB update to reach the otherwise unusual
state; it is not presented as a normal workflow. `junit-owner-submission-focused.xml`:
183 passed across F03 isolated/connected and F04 focused populations; it is not the
final F03/F04 regression. Restoring the entry submit function in memory produced two
expected test failures: expired and conflicted submissions each wrongly superseded the
run (`junit-owner-submission-mutation.xml`). The other isolated focused receipt has
44 passes and overlaps this population.

This amendment is limited to iot/f03_ledger.py, separately authorized at 58. Historical
A5/A6 pins are not modified. F04 stop issue/dispatch gates remain closed: owner-backed
pre-submission and pre-dispatch validation, simulator target proof and STOP-01–08 are
not complete. Measurement qualification, OE03/OE10, lifecycle and final regression
remain open. No F01/F02/schema, scientific, A7, P4 or canonical-runtime change.
