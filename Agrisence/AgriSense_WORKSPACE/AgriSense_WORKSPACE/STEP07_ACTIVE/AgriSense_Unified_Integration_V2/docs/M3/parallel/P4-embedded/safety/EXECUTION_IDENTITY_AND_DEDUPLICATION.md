# Local execution identity, duplicate safety and crash recovery
Exact issued F01 contentSHA256 distinct from internal F03 submissiondigest and exact
transmittedrawSHA256. Local record binds commandID,operationID/version,exactresource,
node/boot/session/binding/credential,mode/environment,validatedprotocol andcontentdigest.
This reference additionally compares immutable claim fields,not a newwirehash algorithm.

Atomic integrity-protected reservation before any controllerhandoff; versioned schema,
write ordering and corruption/rollback handling needed on actual target. Synthetic in-memory
journal proves only oracle ordering. Durable reservations do not prove exactly-once physical
execution; powerloss at boundary remains ambiguous. Never silently migrate/repair history.

SamecommandID+content/identity -> no newrequest; conflictingcontent refuses. Sameoperation
may legitimately have distinct run/stop IDs and versions; no assumption allversions1.
Resource substitution,obsoleteversion,changedbinding/session/recipient not accepted.
An outstandinguncertain actionblocksnewmotion. Fresh correlatedstop of a knownmockedrun
is distinct from emergencylocalcutoff,which never requires network/newcommand/storage.

Restartbefore durable reservation has no storedattempt and no automatic replay. After
reservation/handoff/unknown result restart isUNCERTAIN and cannot resumeblindly. Late,
foreign,conflicting results donot repair it; independentauthoritative reconciliation
required outside oracle. No productionreenablement method isprovided. Reportedstate is
not backenddomainstate or physicalconfirmation. MQTTQoS1/PUBACK/ACK/persistedID never
establish exactly-oncephysicalexecution. Keep schema/integrity/flashwear requirements CP03.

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
