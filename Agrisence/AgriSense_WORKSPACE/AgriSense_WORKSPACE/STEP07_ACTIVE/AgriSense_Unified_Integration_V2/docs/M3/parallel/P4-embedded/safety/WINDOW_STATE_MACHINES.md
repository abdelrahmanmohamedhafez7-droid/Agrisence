# Independent window A/B controllers
Same proposed localstate vocabulary as pump but separate resource/state/journal/current
command/correlation. Exact vent_v1:[farm,plot,a|b]; nolegacy/defaultwindow,both-window
alias,servoangle or pump_stop senttowindow. Actual set_state takes desired_state open/closed.

Desiredstate,issuedabstractsignal,and observedposition remain distinct. Unknownposition
staysunknown; syntheticfeedback predicate in tests is not commissioned physicalfeedback.
Onewindowfault doesnot overwrite otherstate/position/receipt. Need approved actual
feedback,mechanism/load/travel/endlimits before motioneligibility. NoPWM/degree/traveltime
or cutoffpolarity supplied. Unknown/lostfeedback blocksnew and requires localprotection
if possiblymoving. Do NOT assumeclosingisalwayssafe. Actual inhibit/stop behavior must
come from approvedhardwaredesign,not a newF01command. Tablelistsproposedtransitions
and actualmockscenarios; postrestart motionnever automatically resumed.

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
