# Owner fence diagnosis and qualified A5 amendment record

At executable candidate da407b753849ec3bf42461255499e41d228eca28 / tree
7929a57fb6b02f85eefe01f214f440efde0dc0b3, an actual pump operation prepared through
the accepted domain owner was read by one PumpSimulation/GreenhouseStore instance.
A second instance of the same database successfully acknowledged that operation and
advanced its version before the first instance's next read. Their process-local RLocks
are distinct. `junit-owner-stop-race-and-atomicity.xml`: 7 passed including that
interleaving and six A1 transaction controls; `junit-owner-submission-rollback.xml`:
6 passed, including an INSERT integrity failure rolling back supersession and request
identity conflict preserving the run. These are focused, overlapping results.

Concrete concurrency limit: `services/pump_simulation.py:get` lines 2656–2666 owns a
SQLite transaction only for the duration of get; `transition` lines 1963, 1991–1992
opens a different operation transaction. F03 ledger submission/outbox and broker
publication have separate owners. A read-only original-run preflight and a second
pre-dispatch read cannot exclude an independent owner transition between validation
and publication. A per-instance `GreenhouseStore._lock` does not solve cross-instance
or cross-process access. There is no demonstrated shared owner fence or atomic
cross-database commit here. Therefore F04 stop gates remain closed, as instructed for
an unexcluded race. A minimal amendment proposal is an accepted pump-owner durable,
version-specific reservation/fence enforced by every relevant lifecycle writer, with
an explicit release/uncertain-send protocol and tests for concurrent independent
owners; determine schema/owner authorization before implementing it. Holding a
process-local lock or claiming atomicity across the broker is not a substitute.

Qualified amendment record (git blob SHA-1, historical pins unchanged):

| File | Historical pin | Current blob | Bounded change |
|---|---|---|---|
| f03_wire.py | da9f8d5b | 254a0a96407add4b077b06fe4e01ca8cff20b621 | validated stop parameter projection |
| f03_ledger.py | c7f87495 | f0d5567fc9cbfec1475f2eb535b40ef8f159d2ff | authorized atomic supersession ordering |
| f03_connected.py | 19ea616c | 5ca25023436d3108988f009f96c7b6574f237a1a | projected wire parameter binding |
| f03_inbox.py | 42e17ef9 | 5eb034d20dc2afdd9809b364055db190e5cc7adf | prior raw outcome verdict interpretation |
| f03_contracts.py | 7276cc8e | 7276cc8e6e02c01c830c9f0b876b2679d9dd6794 | unchanged |

`junit-owner-a5-historical-pins.xml` preserves 2 failed / 5 passed: original pin
tripwires correctly detect amendments. No test or historical pin was disabled or
rewritten. These amendments are authorized development changes, not a renewed A5
reuse acceptance. A6 is not reopened. STOP-01–08, superseded-run measurement,
OE03/OE10 confirmation, connected lifecycle and complete regression remain open.
