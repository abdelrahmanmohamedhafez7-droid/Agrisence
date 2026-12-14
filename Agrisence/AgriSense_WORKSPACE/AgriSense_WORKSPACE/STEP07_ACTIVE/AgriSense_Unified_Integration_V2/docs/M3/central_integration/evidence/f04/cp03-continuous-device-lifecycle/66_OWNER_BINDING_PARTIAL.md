# Durable stop command binding — partial Batch B, not dispatch authority

Entry 12778a8f7e48cc88c8ab341e8fd920f5e851bd35. `bind_stop_command` rechecks the
normal owner admission, original F03 lineage, exact submitted stop command, current
authority/issuance snapshot and F01-revalidated issued wire (including exact original
operation and empty stop parameters), then records the command ID, issued digest,
session and authority revision in the owner database. Only a unique pending,
unreserved F03 outbox intent is accepted. Owner authorization, request digest,
resource, tenant, creation and dispatch correlation remain bound by the existing
admission and F03 revalidation; they are not selected by resource alone. Binding
and owner `authorized -> queued` are one BEGIN IMMEDIATE transaction. Exact queued
replay is accepted only while the same single pending F03 outbox intent remains.

`record_stop_publication_intent` requires that immutable binding, rechecked owner
version and F03 authority, and one exact claimed unreserved F03 outbox attempt and
owner token. It writes an immutable token digest/attempt/instant and changes owner
`queued -> possibly_sent` atomically, before any attempted publication. It does not
publish and explicitly returns dispatch_authorized=False. A durable publication
intent prohibits rebinding even if a state string and outbox row are reset. No
automatic retry or expiry-based uncertainty release exists. Neither API is wired
into the F04 gateway: its existing issue and dispatch stop gates remain closed.
No network operations occur under the owner transaction; cross-owner DB atomicity
or a publication fence after the transaction is NOT claimed.

Two additive pump-owner-only tables store immutable binding and publication intent.
Their exact tables, CHECK constraints, FKs, unconditional command uniqueness and
UPDATE/DELETE/INSERT-OR-REPLACE refusal triggers are validated on open; missing or
substituted schema on an existing binding installation is refused. No historical
owner rows, vent migration version or other ledger schemas are rewritten. This is
not cryptographic protection against coordinated modification of trusted databases.
The accepted legacy test IDs and earlier evidence remain.

## Executed controls

`junit-owner-binding-focused.xml`: 144 passed. `junit-owner-binding-f03-focused.xml`:
163 passed. Exact overlap 55, union 252 distinct test identities; this is a focused
union, not the final F03/F04 population. `junit-owner-binding-schema-controls.xml`:
21 passed and overlaps both. Tests use actual F03 submit, F01 frame construction,
wire issuance and outbox claim with a normal coordinator link setup; no broker send,
device observation or actual MQTT execution is asserted. They cover replay after
store reopen, wrong request, missing owner admission/marker, changed wire digest,
immutable row update/delete/replace, missing or altered schema triggers, invalid
state, owner/authority change, expiration, preserved reservation, and protective fail.

`junit-owner-binding-initial.xml` preserves an actual initial 1 failed/6 passed: the
unissued/no-admission fixture expected an admission error, but the wire check
correctly refused earlier. The corrected fixture separately checks both conditions.
Two in-memory causal mutations have one expected assertion failure each: ignoring
the claim owner token and ignoring the immutable uncertainty marker. No source file
was altered by mutations.

## Recovery boundaries, honestly bounded

R01 admission with no F03 command: existing owner admission persists; no dispatch.
R02 F03 command and wire before owner binding: tested as a recoverable explicit
binding; an unissued command refuses. F03 submission itself atomically creates its
outbox intent; no cross-database atomicity is claimed.
R03 bound without F03 queue: no accepted state; binding requires the F03 pending
outbox (not a proof for all crash scenarios).
R04 pending queue and binding: exact replay after reopening owner store tested.
R05 publication intent before broker result: recorded conservatively as
`possibly_sent`, no retry via these APIs; restart and expiry controls passed.
R06 broker-accepted/lost outcome, R07 observation-before-reconciliation and R08
accounting-before-response: NOT exercised or implemented. `observed`, `invalidated`
and `resolved` transitions have no new consumer and are not claimed implemented.
There is no qualified observation or accounting resolver, no actual F04 publication
fence, no complete OWNER-T01–T10 or STOP-01–08, and no connected lifecycle closure.
The broker and plugin remain absent; supplementary Python is not P1 qualification.
