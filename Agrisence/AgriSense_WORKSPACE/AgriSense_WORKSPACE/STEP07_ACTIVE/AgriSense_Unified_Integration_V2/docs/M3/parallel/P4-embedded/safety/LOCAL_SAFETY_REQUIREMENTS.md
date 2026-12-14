# Independent local protection requirements
Inactive system: no output enabling until exact pin/configuration/inactive polarity,
mechanical/electrical protection and evidence gates are approved. An unknown safe state
cannot be replaced by a guessed LOW GPIO or automatic window close. New execution needs
current authority, valid clock/deadline, safety inputs and durable identity.

Possibly active system: independent local protection MUST remain available even when
network, UTC, backend command issuance, queue processing or journal writes fail. Storage
failure inhibits new reservation, but cannot be used to skip emergency inhibit/cutoff.
Actual physical cutoff wiring, response and time threshold are unresolved external gates;
the model records LOCAL_PROTECTION_REQUIRED only, NEVER a measured stopped/closed state.

Supervisor/watchdog must detect stalled acquisition/control/network tasks with bounded
queues and deadlines; no long network/indicator loop can block local protection. Queue
capacity/overflow policy must be approved from target measurements, not invented values.
Missing/stale/conflicting sensor, low/high switch, flow or window feedback cannot be
substituted with healthy nominal data or another resource's observation. No nighttime
blanketban; actual context/profile applies. Backend cannot override unresolved local gate.

On clock loss/rollback/expiry: no new eligible handoff; if possiblyactive require local
protection. On network disconnect: no automatic resend/reexecution; preserve uncertain
outcome and independent protection. On corruptjournal/reset/brownout: never silently
repair/discard or resume operations; reconcile trusted history and current local safety.
UNRESOLVED_SAFETY_CONFIGURATION_TEMPLATE contains nulls,not deployable defaults.
