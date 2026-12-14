# Gateway consumes owner admission and binding — partial; stop dispatch closed

Entry execution and Central refs both 695c4d0a33a2bb757052e6022b2fb527b42d50ba,
tree a2f46e49fc66d4941438a97fe9949d65815dcdef, parent
6043d57549dd4e91be01e7a19cc689e7efd06a2e. Reused supplementary broker hash
 d82d27d2017df9c04a6b2ce668d340e34f518022fa1e02728d934cd565be1135 and plugin
7b2ecec4fa64be8c96888124d3928b3fdb3cd58184ce2402c8009c576cc8da33; no rebuild.

The normal `Gateway.issue_command` stop path now resolves the owner only from the
trusted construction-time pump binding, checks simulation/deployment/resource scope,
commits exact owner admission and validates it before F03 submit, derives and durably
binds the F03-issued wire, then consumes the owner immutable command-binding API.
An identical replay recovers the same issued command/binding; unresolved possibly-sent
state is refused. Caller-supplied wire stays prohibited. No stop wire parameters were
added. The owner and F03 databases are separate: a fault after F03 submission may
leave a submitted, unbound command and F03's normal supersession effects. Owner or
authority changes can occur between checks; failed binding does not roll back F03.
Both `dispatch_claimed` stop refusal and the direct-outbox transport guard remain
unchanged and closed. Admission/queueing is not device execution or permission to send.
The publication-intent API is not yet consumed at the outbox boundary.

`junit-owner-gateway-submission-final.xml`: 114 passed, zero skipped across the
new gateway submission tests, existing owner admission/lineage/binding, transport
guard, gateway, device receiver/protection and actual broker controls. Six new tests
cover exact admission/binding/replay, denial before F03, owner protective transition
between admission and submit, interruption before F03, interruption after issued wire
before owner binding, and possible-send uncertainty refusal. The normal fixture uses
manually established owner running state and is NOT an end-to-end lifecycle.

Two causal mutation receipts remove admission and binding consumption respectively;
each produces its intended failing control. Existing device mutations are preserved.
`junit-owner-gateway-submission-with-historical-failure.xml` records an expanded run
with 85 passed and one failure: historical `test_G4_P1b...pump_run` compares wrapper
hash to the F01 content digest. Repeating that unchanged test with the entry-head
`f04_gateway.py` also fails (`junit-owner-gateway-entry-baseline-control.xml`). This is
an observed pre-existing incompatibility, not an excuse to weaken or rewrite the test;
full conservation and historical amendment qualification remain open.

Pending: reservation/possible-send consumer, current owner and authority revalidation
at publication, reconnect and session/boot fencing, supervisor integration and safe
clock-fault state, owner observation/invalidation/resolution, R06–R08 and named
matrices, actual production connected stop lifecycle, independent measurement and
exactly-one debit, OE03/OE10, compatibility, SC/A5/A6 and full regression. Stop gates
must remain closed. P4 wire delta: none proposed; embedded behavior requires independent
proof of authenticated reception, atomic original-target/replay fencing, session/boot
fencing, expiry and protective deadlines.
