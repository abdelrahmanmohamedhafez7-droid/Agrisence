# Supervised simulation protection and historical evidence — partial

This increment adds a separately supervised in-process loop that invokes persisted
deadline processing independent of MQTT and commands. It starts by processing overdue
state synchronously, then ticks while alive. SQLite stores the actual tick instant as
`ended_at`, not the scheduled deadline. Repeated ticks preserve the first terminal
instant. The supervisor exposes thread liveness and failure. A stopped process cannot
operate this loop; recovery marks an overdue operation only after the loop restarts.
Clock regression terminates the loop and exposes an error; it does **not** fabricate a
terminal instant or claim a fail-safe pump state. Supervisors and recovery authority
must handle that fault before any safety claim. This is simulation only, not physical
or process-independent actuator protection. No gateway stop gate is changed.

Committed device evidence can now be retrieved as historical evidence without accepting
a command or changing state, even after command expiry. Its F01 identity, digest and
synthetic outcome are checked against the stored record. Retrieval is not authorization
to publish or a fresh command execution. Ordinary replay still refuses an expired
command, and no automatic retry or re-publication is introduced. A real MQTT fixture
interrupts the device connection after receiving command bytes and before evidence
publication; the committed synthetic effect and original evidence survive. This is a
lost-uplink control, not owner reconciliation.

`junit-device-recovery-final.xml`: 103 passed, zero skipped; actual broker controls,
local receiver controls, four protection controls, existing owner and gateway guard
controls. No traffic/no broker, an actual device broker disconnect, repeated timeout,
interruption and recovery after the deadline, and visible clock regression are covered.
Causal mutations: `junit-device-mutation-mqtt-origin.xml` removes the device's publisher
check and the injected wrong-principal control produces an effect instead of refusal;
this is an in-process discriminator in addition to real broker ACL denial, not proof of
an unauthorized network publication. `junit-device-mutation-autonomous-timeout.xml`
disables the deadline check and the autonomous timeout control fails with state still
running. `junit-device-mutation-expired-replay.xml` disables absolute expiry and the
historical-versus-replay control fails. Previous target and replay mutation receipts
remain preserved. Initial receipts remain available; none of these tests qualify P1.

Same-identity restart and evidence retrieval are bounded only. Session/boot replacement
still fails closed; no recovery authority or identity handover has been implemented.
Clock regression fails visibly but does not force a qualified terminal state. DEV-F01–F14
as a named whole, a supervised production runner, all owner publication fence and
recovery work, normal connected lifecycle, accounting and final regressions remain open.
P4 has no wire schema delta in this increment; eventual embedded conformance must
independently establish authenticated reception, atomic active-target/replay fencing,
session/boot fencing, absolute expiry and independent protective deadlines.
