# Proposed pump-local states — INTERNAL_REFERENCE_ONLY
PUMP_TRANSITION_TABLE is a proposed finite local contract,not BASE backend enum.
INHIBITED(startup),IDLE(explicit future reconciled readiness,not used as auto-recovery),
RESERVED,MOCK_ACTIVE(abstractrequest only),REPORTED(claim only),UNCERTAIN,FAULT.
No real pump state follows from these names. IDLE requires externally approved review;
reference deliberately has no production reconcile/enable method.

Requested command != admitted != received != localpermission != durable reservation
!= mock handoff != reportedstate != operation delivery evidence != backend reconciliation
!= physicalconfirmation. Fresh valid run reserves before abstractrequest. Correlatedstop
uses newcommandID sameoperation/resource with correct currentversion; emergency protection
never waits for this networkcommand. Storage failure before handoff inhibits execution;
postrequest failure/crash retains uncertainty and independentprotection requirement.
Clock/deadline/flow/tank/network/safety loss inhibitsnew and requires approved localcutoff
if possiblyactive. Watchdog/cutoff independence is an external hardware requirement,
not an observed physical stop here. No runtime/flow/electrical/polarity threshold invented.
A test clock/timeconstant is syntheticnondeployable. Table scenarioIDs map actual verifier.

Exact BASE backend vocabulary (f03_contracts): dispositionsDESIRED,AUTHORIZED,EXPIRED,
REFUSED,CANCELLED,SUPERSEDED; outboxPENDING,CLAIMED,SENT,ABANDONED. These are separate
from local states and domain lifecycle. SENT only handed to transport,not physical proof.
