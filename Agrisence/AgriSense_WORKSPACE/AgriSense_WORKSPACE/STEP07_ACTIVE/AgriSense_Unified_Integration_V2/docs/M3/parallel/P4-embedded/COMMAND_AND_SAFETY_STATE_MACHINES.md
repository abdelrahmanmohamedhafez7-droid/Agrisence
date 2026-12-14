# CP04 mock-only control and local safety handoff
Start at safety/COMMAND_ADMISSION_CONTRACT.md; source-backed vocabulary is CP02 unchanged.
Local pump and independent A/B window transitions are proposed INTERNAL_REFERENCE_ONLY.
Tables separate guard,durableidentity,abstractHAL request,nextstate and uncertainty.

```mermaid
flowchart LR
  Parsed[Previously validated F01 claim] --> Authority[Backend authority and target binding]
  Authority --> Eligibility[Local clock expiry safety and shared gates]
  Eligibility --> Reservation[Atomic local reservation]
  Reservation --> Mock[Fake HAL list append ONLY]
  Safety[Independent local supervisor] --> Protection[Local protection requirement]
  Mock --> Claims[Reported claims not physical confirmation]
```

No actual output driver exists. Defaultconfig refuses; expressly synthetic fixtures may
exercise satisfied gate predicates without closingSC01–04/TTL01 or authorizing aphysical
resource. Scopeofproof: deterministic hostdesignoracle only,not productionfirmware,
wireparser rerun,backend replacement,broker/runtimeintegration or safetycertification.
No exactly-once physical guarantee; no pulsevolume/tankpercent/PWMposition inference.
Detailed camera/indicator lifecycle CP05 is outside this checkpoint.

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
