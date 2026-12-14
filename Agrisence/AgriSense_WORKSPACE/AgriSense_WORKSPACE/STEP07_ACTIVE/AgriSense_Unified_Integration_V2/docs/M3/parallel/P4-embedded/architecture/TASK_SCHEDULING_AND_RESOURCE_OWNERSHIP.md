# Proposed nonblocking runtime ownership
No numeric task periods, priorities, queue capacities or retry budgets are approved
physical constants. Team must bound and justify each with measured target memory,
latency, watchdog and approved safety/driver limits before enabling operation.
Model six-sample5min input spacing is a consumer window, not task scheduling policy.

| Work | Single owner | Queue/buffer policy | Timeout/retry/backpressure |
|---|---|---|---|
| Main sensor bus | M_HAL/M_ACQUIRE serial bus owner | per-device bounded requests; no concurrent bus driver mutation | driver deadline,refuse sample on timeout; bounded retry no fake reading |
| Main measurement publication | M_WIRE to M_TRANSPORT | bounded timestamped measurement queue; drop/mark stale obsolete telemetry under explicit policy | never refresh source time or fill gaps; diagnostics record drops |
| Main network | M_TRANSPORT | bounded complete-byte frames; no blocking acquisition/control | monotonic bounded reconnect/backoff; no blind command execution retry |
| Admission | M_COMMAND | bounded ordered command inbox; overflow refuses before eligibility | expiry checked on arrival AND before controller handoff; no renewal |
| Local safety | M_SAFETY independent scheduling | locally readable latest safety state; loss/overrun inhibits | watchdog protection cannot depend on MQTT task progress |
| Actuator interfaces | M_PUMP,M_WINDOWS(a,b independent) | one resource owner each; bounded immutable tickets | expired/uncertain/missing permit blocks; detailed transitions CP04 |
| Indicators/diagnostics | M_DIAG/C_DIAG | bounded sanitized ring,overflow counter | no blocking blink/buzzer/log loops; CP05 details pending |
| Camera capture | C_CAPTURE/C_HAL | bounded request and single-owner buffer lease | allocation/capture timeout releases once; blocked withoutG03 contract |
| Camera upload | C_UPLOAD | bounded in-flight lease; no unbounded retry/spool | expiry/cancel frees buffer; unknown receipt remains unknown; contractCP05/G03 |
| Camera MQTT heartbeat | C_TRANSPORT | separate camera identity/session/counters/network queues | independent bounded reconnect,never borrows main state |

Queue full is an explicit event. Command/ticket queues cannot silently drop then claim
execution; refusal before action or explicit uncertainty after potential handoff. Sensor
queues may coalesce only under approved policy preserving observed time and drop evidence.
Network publish completion never blocks safety/acquisition; finite waits and cancellation
must be implemented in chosen RTOS/library. A timed-out driver cannot retain bus locks.
Watchdog feeds from verified task health, not merely a busy network loop. Monitor stack,
heap/PSRAM ownership and queue high-water; provide target logs before acceptance.

Use monotonic time for local deadlines and aware approved UTC for protocol instants.
UTC loss/jump -> revoke time-sensitive eligibility; don't manufacture timestamps. Safety
must still inhibit independently. Configuration changes use immutable revision snapshots;
in-flight operations cannot silently switch profile/resource/version under them.
