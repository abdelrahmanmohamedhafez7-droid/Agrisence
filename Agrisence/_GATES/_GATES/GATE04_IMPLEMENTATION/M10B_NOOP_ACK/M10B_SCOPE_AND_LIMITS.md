# M10B scope: NO-OP simulator feedback contract

- This is a **dev-only protocol exercise**, not a real simulation engine, irrigation approval, actuation, or a complete lifecycle.
- A POST `/api/v2/simulation/scoped/prepare` attaches a random receipt token to the six-row scoped snapshot. `ack` accepts only `local_simulator_fixture` outcomes `noop_acknowledged` or `noop_rejected`. `query` reads the process-local result.
- These operations never send a command to a pump, IoT adapter, simulator process, controller, or queue.
- No results are persisted. The bounded memory registry expires after 300 seconds, is process-local, and is not a durable source of truth. Process restarts erase it.
- Five-part scope + snapshot sequence + SHA256 digest + secret token are checked. A newer snapshot fails closed. ACK replay with identical outcome is idempotent; conflicting ACKs are rejected.
- The simulator assertion is **not externally attested**: this is a local fixture. It does **not** prove real simulator execution or irrigation safety.
- The caller cannot use the ACK to authorize irrigation, planting, dosing, or hardware. Rule4 remains blocked for unverified crop thresholds.
- The operational multi-rule decision engine, actual simulator integration, lasting lifecycle and Egypt-specific crop activation remain future work.
