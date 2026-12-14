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

## R2 targeted correction — supersedes affected R1 mock behavior

Outstanding supervision is independent of `current` (latest command/receipt tracking).
The inert `obligations` map retains the original unresolved run/movement envelope.
A run deadline is min(original application expiry, original abstract handoff tick +
authorized runtime). Stop admission never replaces or extends that envelope. Pending,
failed, unknown, reported-stopped, duplicate or storage-failed stop cannot discharge it.
No physical-confirmation or production re-enablement interface exists in this oracle.

Failed/unknown correlated results persist their original result tuple, become UNCERTAIN,
and latch LOCAL_PROTECTION_REQUIRED immediately, even with nominal other predicates.
Protection is a bounded once-per-resource abstract requirement; repeated monitoring does
not append unbounded requests. It never edits/removes existing journal evidence, reports
physical cutoff, infers water delivery, or guesses a window's safe direction/position.
A failed result does not prove inactivity. Duplicate/conflicting result classification
survives protection. Late claims cannot clear uncertainty or the latched requirement.

Startup with no durable history stays inhibited. Any resource with a durable record
(including RESERVED, possible handoff, reported or unknown result) becomes UNCERTAIN
and receives an abstract protection requirement; corruption conservatively covers all
three resources. Journal bytes are not repaired/reset; write failure cannot suppress
protection. Empty volatile current state does not prevent protection. Boot never replays
run, stop or set_state; LOCAL_PROTECTION_REQUIRED is not such a replay. Recovery cannot
prove correlation sufficiently to admit a stop: external reconciliation remains required.

Before restart, a still-correlated current run in MOCK_ACTIVE or REPORTED can accept a
fresh same-operation/resource, nonolder-version stop, after every normal wire-precondition,
identity, authority, shared, local and absolute-expiry predicate. REPORTED is only a claim.
Invalid stops are not accepted; independent protection is required for the outstanding
pump. A new run remains refused. This is NOT the separate F04 backend stop correction.

Clock ticks must be finite numeric values (not bool). Missing journal records cannot
throw before supervision records its requirement. Resource-local protection does not
change another window's position/state. All ticks are synthetic, not deployable timing.
Physical thresholds, wiring, calibration and protective mechanisms remain unresolved.

TTL-01 supplementary transport scope ACCEPTED per owner-relayed update at Central
1089d60a75bcec7e704f4d038b1e6f0ba131ff06 (corrected adapter blob
968aeaef7ef133755eb98336bc7d56d58c3695fb): required expiry-property construction failure
refuses transmission. Immutable BASE is unchanged. Final SC01–SC04/canonical runtime/
shared issuance PENDING; device absolute expiry MANDATORY. No newer implementation
adopted, no broker campaign rerun, no live/physical operation authorized.
