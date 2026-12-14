# D33: actual STOP accepted, SENT-persistence interruption — bounded control

The exact real-broker normal connected scenario now injects an exception in the
F03 `DISPATCH` decision inside the SENT transaction **after** the transport
reported actual broker acceptance. The test observes `possibly_sent`, no retry
eligibility, F03 `CLAIMED` reservation and no SENT timestamp, and owner
`possibly_sent`. It reconstructs owner and gateway, attempts the same claim and
observes no application-level dispatch. The actual receiver executes the STOP;
the exact previously published wrapper replayed **directly to the receiver** is
classified duplicate with identical stored ACK and result. One STOP command and
one device STOP execution remain. Authenticated MQTT STOP receipts then drive
owner observation, and the actual separately configured synthetic flow measurement
confirms 140 mL once and resolves the authorization. Exact measurement replay and
later conflict controls remain in the shared scenario.

This control uses actual MQTT handoff and a local SENT-persistence interruption,
not a lost-PUBACK injection. Its replay is a receiver replay, not a demonstrated
MQTT QoS retransmission. It neither claims one network packet nor proves behavior
for process death/reacquisition of an F03 lease, which still requires the accepted
ownership recovery procedure. R06 as a whole, lost PUBACK, reconnect and transport
QoS retransmission therefore remain open.

Supplementary reconstructed broker SHA-256
`d82d27d2017df9c04a6b2ce668d340e34f518022fa1e02728d934cd565be1135`, plugin
`7b2ecec4fa64be8c96888124d3928b3fdb3cd58184ce2402c8009c576cc8da33`.
`junit-d33-uncertain-stop-focused.xml`: 66 passed; and
`junit-d33-stop-transport-focused.xml`: 12 passed; both same code subject, no
skips (do not sum without checking identity overlap). The initial diagnostic
`junit-d33-uncertain-stop-initial.xml` failed because the test replayed stored
F03 content instead of the actual wrapper; the corrected test captures the actual
published wrapper and does not alter production. Diagnostic retained.

This is a test-only increment; accounting, consumer, authority, F01/F02 and wire
contracts are unchanged. Reports 86–88 retain the remaining qualification blockers.
No canonical runtime, hardware delivery or complete CP03 acceptance is claimed.
