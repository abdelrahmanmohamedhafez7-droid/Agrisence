# Owner revocation and already-in-flight stop — demonstrated boundary

This is a local receiver/owner control, not a production publication or a broker
receipt. With real persisted F03 run and stop bytes, the normal owner admission and
binding, a real claimed unreserved attempt and `record_stop_publication_intent`, the
control executes the run on `DurablePumpReceiver`, then commits the owner's protective
`fail`, and then delivers the previously issued stop bytes to the receiver. The device
still has the **same** active operation; its frozen stop wire carries the operation and
a newer version with parameters `{}`, but no owner-failure/revocation evidence. The
receiver accepts and stops it. The production `Gateway.dispatch_claimed` remains
closed and the control confirms it made no transport call.

`junit-owner-revocation-gap.xml` records the demonstrated behavior. In
`junit-owner-revocation-required-property-fails.xml`, the same actual test was run
with the assertion changed to demand that the device refuse the old stop after the
owner transition; it fails `DID NOT RAISE`, showing that this stronger claim is not
established. The runnable checked-in control asserts the observed behavior; it does
not claim that any real wire was delivered after failure. `junit-owner-revocation-gap-regression.xml`
records 46 passing focused controls, no skips. The owner remains `possibly_sent`; no
uncertainty release or fabricated result is introduced.

The indispensable conflicting invariant is: if owner failure must immediately revoke
an already-published stop even when the device has not received a revocation signal,
a host check immediately before publish and the frozen active-operation predicate
cannot establish it. This is not a claim that instantaneous network revocation is
possible, nor that stopping the same operation is necessarily unsafe under a different
policy. General Central must decide the accepted semantics. A minimum candidate
amendment for review is an authenticated, durable device-visible authority epoch or
revocation barrier with ordering/acknowledgement and replay rules, while preserving
protective owner transitions; alternatively an explicitly approved bounded in-flight
semantics would need separate qualification. Either could require a shared-contract or
control-plane amendment; no frozen wire or P4 file is changed here. Do not present
either as already authorized or implemented. The exact mechanism and its interaction
with lost/delayed/reordered messages, timeout and device restart remain unproved.

Until that issue and the claimed-unreserved intent-to-reservation and final consuming
boundary are qualified, the normal stop effecting gate and direct-outbox guard remain
closed. Durable issuance is a separate partial increment, not a solution to this race.
