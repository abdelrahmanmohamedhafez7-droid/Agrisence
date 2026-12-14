# OWNER_LINEAGE_02 — distinct owner creation and F04 correlation events

Entry 835d0d068a42306df11c8ab45c6212dc29c90fe4. Corrected the actual
`PumpSimulation` admission and validation paths; F04 issue/dispatch gates remain
closed. The existing `stop_target_event_id` continues to match the original F03
`DomainLink.event_id`, as `validate_original_stop_link` already requires. For a
normal F04 coordinator this is `correlation_event_id(run.command_id)`, not the
operation creation event. This is an owner-consumption qualification, not a rewrite
of any historical link, receipt, parameter or F01 contract. Legacy helper behavior
is explicitly controlled, but old non-coordinator links need not satisfy this new
F04 owner authorization predicate.

The owner separately reads the linked F03 preparation and checks the deterministic
`preparation_event_id(run.request_id)`, exact linked command/operation/resource,
and persisted owner environment. It checks the owner operation's relational row
against its payload, the actual `create` event's operation/resource/outcome, and
persists the preparation creation event (not the dispatch event) in the owner row.
It independently checks that the linked dispatch event is the deterministic F04
correlation event, run identity, issued wire, authority/session and scope. Submission
operation version must equal stop target version before checking owner version.
All are repeated on authorization validation. Neither a marker nor these checks
protect against coordinated modification of all trusted records.

## Controls and bounded interpretation

`junit-owner-lineage-new-controls.xml`: 15 passed. Tests exercise actual F04
issue and `DomainReconciliationCoordinator.correlate`, and explicitly call
`resolve_after_wire` to set up a resolved link. No wire was published and no device
execution or broker delivery is claimed. Creation and dispatch events are shown
distinct; wrong owner creation event, missing owner event, changed preparation,
wrong dispatch correlation even if the caller matches it, another same-resource
F03 run, deployment/tenant, conflicting versions, restart and post-admission link
change all refuse. Existing session/device controls remain in the companion suite.
The old admission test IDs and their assertions are preserved; their shared fixture
was refined from a synthetic creation-event F03 link to the normal coordinator's
dispatch event. This corrects its prior false premise rather than weakening checks.
The stale/future control now changes both submitted version fields, so it continues
to test the owner version rather than failing early on version disagreement.
Legacy F03 link helper semantics are tested; full v1/v2/v3 receipt compatibility is
not established by that one test.

`junit-owner-lineage-focused.xml`: 127 passed, including 15 new controls, earlier
admission, owner storage, M3-D pump and vent migration. `junit-owner-lineage-f03-focused.xml`:
146 passed, including F03 connected, prior submission/race and projection controls.
These sets overlap; neither is the final unique full regression.
In-memory creation-event-check mutation and independent dispatch-correlation-check
mutation each produced exactly one intended assertion failure (JUnit receipts
`junit-owner-lineage-creation-mutation.xml` and `...dispatch-mutation.xml`).

The live-owned F03 control opens each handle on its own worker, proves the second
concurrent admission of the SAME F03 assignment is refused by the accepted
exclusive lease, then cleanly releases the first, reopens on the worker, and
validates/replays the owner authorization. It is not a simultaneous pair of live
handles to the same F03 ledger: the accepted ownership contract prohibits that.
The earlier competing owner-DB race remains a separate pre-resolved-snapshot test.
An intervening current-authority revocation between preflight and the in-transaction
F03 re-read refuses without an owner authorization row. No distributed transaction,
network publication fence or full OWNER-T01–T06 acceptance is claimed.

## Remaining

OWNER_LINEAGE_02 production correction is covered at this bounded unit/integration
seam, not on actual MQTT. OWNER-T01–T10, STOP-01–08, binding and guarded states,
uncertain-send recovery, owner-to-wire fencing and all later lifecycle/measurement
and final regressions remain open. The supplementary Python environment survives;
Mosquitto/plugin do not. No canonical runtime, deployment, real actuator, final A5/A6
amendment or full F04 acceptance is claimed.
