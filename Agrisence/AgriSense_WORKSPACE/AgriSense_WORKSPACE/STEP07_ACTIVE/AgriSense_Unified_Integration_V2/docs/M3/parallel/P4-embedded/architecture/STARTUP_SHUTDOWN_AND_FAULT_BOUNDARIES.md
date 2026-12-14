# Startup, shutdown and fault boundaries (design only)

## Main startup
Hardware must enter approved inactive output state before communication; that actual
state/polarity needs specialist review. Load config schema and integrity; refuse unresolved
pins/identity/profile. Recover execution journal BEFORE accepting any command. Corrupt/
unknown journal -> explicit uncertainty, inhibit actuation, request owner reconciliation.
Create new boot on actual reboot; establish authorized application session, preserve counters
across sameboot reconnect. Establish trusted clock and separate TLS identity/binding.
Start local safety/watchdog first, then acquisition, bounded diagnostics and communications.
No queued historical operation resumes from reboot. Publish honest status only with valid
time/schema; no synthetic healthy measurement to prove liveness.

## Camera startup
Validate camera board and independent config/secure references; memory/camera driver
capability checks before allocation. Own boot/session/time/counters. G03 capture/upload
adapter remains unavailable until accepted owner contract. Heartbeat independent of main.
No pump/window controller exists here. No diagnosis on MCU.

## Shutdown / failure
Stop accepting new tickets; independently inhibit outputs according to approved physical
safe design; mark potentially handed-off attempts unresolved before closing journal. Cancel
bounded network/capture operations, release buffers/locks exactly once, flush only bounded
sanitized diagnostics; never wait indefinitely for network. Controller shutdown does not
imply physical position/delivery confirmed. Unexpected internal failures propagate to
supervisor; do not swallow and continue as healthy. Watchdog reset does not authorize resume.

Clock missing: time-sensitive admission blocked, local cutoff remains independent.
Transport disconnected: local safety active,unknown send not refusal nor physical retry.
Driver timeout: missing/fault measurement, no default nominal; task owner releases bus.
Queue overflow: explicit refusal/drop evidence,never silently admit command then lose it.
Storage failure: block actions needing durable identity; preserve uncertain operation.
Camera allocation/upload failure: release lease,record metadata only,no success receipt.
Safety fault: inhibit/take approved local safe response; no guessed automatic window close.
CP04 detailed pump/window transitions and CP05 detailed camera/indicator semantics remain
future checkpoints; this architecture defines interfaces, not completed implementations.
