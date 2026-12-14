# Local indicator and buzzer contract — proposed firmware behavior

Exact V4 plan G04 (lines292–297): red fault/unsafe; green required healthy/fresh;
yellow2s nonblocking after durable upload receipt,not inference; buzzer critical/mute
not resolution. This is an existing PLAN requirement,not implemented/accepted G04.
Inventory HW625 red/green/yellow LEDs and HW626 nominal active5V buzzer are inventory
names,NOT approved voltage/drive/polarity/pins. Main-node M_DIAG owns abstract local
indications; camera owns capture identity,not main safety/indicator lifecycle.

Proposed deterministic priority: unresolved critical -> RED+buzzer unless muted;
other fault/inhibit/unknown/stale/missing context -> RED; otherwise eligible one-shot
correlated durable image notification -> YELLOW until synthetic deadline; otherwise
explicit fresh required health -> GREEN. Missing time/network cannot be green. Red
supersedes yellow/green; fault arriving before output requires re-evaluation. New healthy
observation cannot clear unresolved criticalfault. Buzzer mute silences audible REQUEST
only,not acknowledge/resolve/clear fault. No physical activation is implemented.

No public fault-clear/release API in this reference: future approved recovery predicate
must prove cause removed,required evidence fresh,authority and reconciliation. Restart
retains unresolved faults in mock snapshot; missing snapshot -> unresolved unknown RED.
Capture success/transport handoff alone never triggers yellow. Durable receipt notification
requires trusted synthetic G03 proof and exact capture ownership; duplicate no retrigger.
Fault cancels pending low-priority notice rather than replaying success when it clears.
Two seconds is plan design guidance; tests use explicit synthetic ticks,not approved
hardware calibration. One update is finite,list recording only; no sleep/timer thread.
Indicators cannot clear CP04protection or authorize motion: no actuator API/dependency.
