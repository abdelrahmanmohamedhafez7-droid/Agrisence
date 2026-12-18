# GC-G02 S01 — checkpoint packet (CP00–CP04)

Bounded execution cycle for M3-G02 on `arena/92fe256e-agrisence`, from the accepted entry
`f7367206` / `7060f2e4` (executable `44640ff8` / `c12f078d`).

| checkpoint | content |
| --- | --- |
| `s01-cp00/` | entry verification, protected refs, real source/topology inventory, requirement ledger, impact inventory |
| `s01-cp01/` | durable scheduler schema, claim/lease/fence semantics, idempotency and reconciliation, retry policy, A6 wiring |
| `s01-cp02/` | worker topology, real handler inventory, ownership/deferral semantics, camera dependency honesty |
| `s01-cp03/` | authorization lifecycle, causal concurrency/fault/restart controls, explicit gaps |
| `s01-cp04/` | runtime identity, three-lane regression (607 passed), residuals |

## Status at this checkpoint

Delivered and proven: durable scheduler store; transactional claims; leases and
stale-worker fencing; retries with backoff and terminal failure; receipt-based idempotency
and restart reconciliation; execution-time scope/revocation re-derivation; worker health;
independent scheduling by family and scope; two real domain handlers (F02-C projection,
Rule 4 advisory); the P6 camera contract with an honest unavailable consumer; a standalone
headless CLI that refuses repository paths; additive A6 reconciliation of the scheduler's
nine authoritative call sites.

Not delivered (see `s01-cp04/README.md`): owner-thread monitoring while the supervised
gateway runs, the climate/dual-window handler, broader soil/nutrition handlers, a status
route, sustained soak, P7 consumption, revocation-during-execution for G02 families.

No merge, no deployment, no actuation, no new lane, no production threshold.
