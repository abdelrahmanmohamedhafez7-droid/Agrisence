# F04_DIGEST_05 amendment and bounded claim validation

Entry execution and Central refs both f948a4a4f8ed7ccb8878cd12c3979a4fedf3a265,
tree 2557933c7531540f88801a76620f4f41a4579109, parent
695c4d0a33a2bb757052e6022b2fb527b42d50ba. Supplementary broker and plugin hashes
matched the Directive 22 pins and were reused, not rebuilt.

## F04_DIGEST_05

The historical test identity and its real runtime, claim/outbox/SENT assertions remain.
The test now subscribes as the actual mTLS device, compares actual broker-delivered
wrapper bytes with the canonical wrapper reconstructed from durable issuance content,
content digest and issuance session, checks the transport's wrapper digest separately,
and applies the accepted F01 validator to the actual bytes and command/content digest.
Altered wrapper session and altered command content (even with a recomputed content
hash) are rejected by byte correspondence. `junit-digest-05-final.xml` contains 9
passing pump-lifecycle and SC01 wrapper controls; the earlier failed receipts are
unchanged. No digest field's meaning was changed.

**Important correction to Directive 22's field description:** the current implementation
of `bind_issued_wire` persists `rfc8785.dumps(frame['content'])` in `wire_payload` and
its SHA-256 in `wire_payload_sha256`; it does NOT persist wrapper bytes there. Both
that hash and `issued_wire_digest` cover canonical F01 content. The complete wrapper
is reconstructed from these persisted bytes, digest and `wire_session_id`, then its
separate hash is recorded by `MqttTransport`. The test compares actual wrapper bytes
to this reconstruction; it does not claim the wrapper itself was persisted. Source:
`iot/f03_connected.py` bind_issued_wire and `_OutboxTransportAdapter.send`.

## Normal gateway claim boundary (not publication)

`Gateway.dispatch_claimed` now reconstructs the stop submission from the durable F03
command, verifies its request digest and trusted owner scope, then invokes the owner's
`validate_queued_stop_claim` before the closed stop dispatch gate. That owner check
revalidates admission/lineage/current owner and issuance authority, exact immutable
binding, absence of possible-send intent, and the unique unreserved claim/token. It
may perform existing protective timeout reconciliation. It does NOT write publication
intent, reserve, send, grant a permit or create a network call. Tests prove a protective
owner failure, authority replacement and pre-existing reservation are refused; the
closed gateway and direct-outbox guards continue to prevent effect. The check is a
cross-database observation and a race can occur after return: it is not a fence and
must never be treated as publication authority. Removing the reservation predicate
makes the reservation control fail (`junit-stop-claim-mutation-reservation.xml`).

`junit-d22-focused-final.xml`: 129 unique collected identities passed, zero skipped,
covering these additions, existing owner and device tests, real broker tests, the amended
historical node and SC01. Not a full regression or connected owner lifecycle.

## S01–S07 bounded evidence

- S01: owner admission then F03 interruption is recoverable by exact request.
- S02: F03 commit followed by absent issued wire remains **blocked**; retry keeps the
  same command but cannot reconstruct the original unpersisted frame/sequence safely.
- S03: issued wire then binding interruption resumes binding of the same command.
- S04: owner safety failure between admission and F03 commit blocks owner binding;
  F03 residue/supersession is not rolled back.
- S05: authority replacement after wire issuance blocks owner binding.
- S06: the original run may be F03 SUPERSEDED while owner remains running and original
  domain link persists; no physical or simulated stop is inferred. The unbound stop
  remains non-effecting behind both guards.
- S07: exact-request replay does not mint a replacement; safe S02 wire reconstruction
  remains unimplemented. These are bounded tests, not full recovery qualification.

## Remaining indispensable boundary

No production stop publication or vertical lifecycle was executed. The possible-send API
requires an unreserved owned claim, while F03 reserves before adapter send; the gateway
must durably record that intent before reservation, then revalidate the exact owner,
claim, binding, authority and expiry at the effect boundary. Current device target
checking prevents stop A acting on B, but does not prevent a stop against the same
operation after owner safety failure or authority revocation. These are separate stores
and their checks cannot be represented as one transaction. Without a qualified solution
for those races, plus supervisor/clock and reconnect/session safety, both effecting stop
guards remain closed. No automatic retry or uncertainty release is introduced.
Observation/resolution, R05–R08, actual normal MQTT stop, independent measurement,
exactly-one debit, OE03/OE10, full named matrices, A5/A6 and complete regressions remain
open. P4 wire delta: none proposed; its embedded target needs independent behavioral
conformance for authentication, atomic target/replay, identity fencing, expiry and
protective deadlines. No P1–P4 files changed.
