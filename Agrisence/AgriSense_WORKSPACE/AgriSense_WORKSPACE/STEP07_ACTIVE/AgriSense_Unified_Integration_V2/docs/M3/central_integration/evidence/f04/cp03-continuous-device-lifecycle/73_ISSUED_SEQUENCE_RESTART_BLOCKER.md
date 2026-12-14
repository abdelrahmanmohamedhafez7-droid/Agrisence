# Normal issued sequence restart blocker

The actual gateway's `_issue_sequence` is in-memory and starts at zero in each
`Gateway` instance. `junit-issued-sequence-restart-blocker.xml` exercises the normal
owner fixture's issued run, then a newly constructed gateway's normally issued and
owner-bound stop. It reconstructs each exact wrapper from the real persisted F03
content, issuance session and digest, validates both with F01, and feeds those exact
bytes to the existing durable device receiver. Both commands carry downlink sequence
1. The receiver correctly refuses the second as stale while the original operation
remains running. The production stop gate remains closed and no MQTT delivery or
complete connected lifecycle is claimed.

This independently demonstrated restart/instance boundary blocks a normal lifecycle
even after publication authorization is solved. A qualified durable per-node/boot
issuance sequence and recovery treatment for a committed F03 command without issued
wire are needed; silently resetting, weakening the device replay guard, or inventing
an unpersisted original sequence is not acceptable. This observation does not change
any historical F03 dispositions or authorize a schema change. The existing owner
fixture advances owner state for setup; it is not the mandatory no-manual-advance E2E.
