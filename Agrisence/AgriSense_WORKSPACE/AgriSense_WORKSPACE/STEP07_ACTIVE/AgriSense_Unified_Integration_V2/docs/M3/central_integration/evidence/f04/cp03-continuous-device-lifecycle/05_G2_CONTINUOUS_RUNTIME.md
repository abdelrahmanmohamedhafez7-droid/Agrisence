# F04 CP03 — G2: Continuous Connected Runtime

```
DEVELOPMENT_CHECKPOINT=G2
PHASE_COMPLETED=false
CENTRAL_ENGINEERING_ACCEPTED=false
FULL_RUNTIME_QUALIFICATION_PENDING=true
G3_G8_REMAINING=true
RUNTIME_LABEL=SUPPLEMENTARY_RECONSTRUCTED_RUNTIME
```

---

## What was built

`iot/f04_runtime.py` — `ContinuousRuntime`. One bounded, restartable loop over an
already-constructed `Gateway`.

It re-implements **nothing** that already exists:

| Concern | Owner | Runtime's role |
|---|---|---|
| authorization | `Gateway.issue_command` reads current F03 authority | none |
| command ledger | `iot.f03_ledger` / `f03_schema` | none |
| outbox claim/dispatch | `iot.f03_outbox.claim_next` / `dispatch` | asks, reports |
| science / rules | `rules`, `services` | none |
| transport | `MqttTransport` | pumps, closes |
| F02 sandbox | `SimulationExecutor` | none (caller owns) |

What it adds is supervision: pump ingress, drain at most one outbox item, pump ingress
again, bound every wait, propagate every failure, close the transport on every exit path.

## Design decisions that are load-bearing

**Ingress precedes dispatch, then ingress again.** A result already on the wire must be
consumed before new work is created, so a result can reconcile a dispatch the same turn
would otherwise duplicate. This matters directly for the unknown-outcome rules in G4.

**A worker exception is a failure, not a refusal.** Gateway refusals come back as outcome
dicts. Anything *raised* is unexpected, so it stops the loop, is recorded with its
traceback, and is re-raised. A runtime that logged and continued would turn a defect into
a healthy-looking process.

**Idle polls are counted.** Without `idle_polls` a runtime that did nothing is
indistinguishable from one that worked. `test_G2_e` asserts 5 loops produce 5 idle polls.

**The transport is closed on every exit, including the failure path**, exactly once, and
`close()` is idempotent. Closing a broken transport cannot mask the real failure.

**The A2 invariant is enforced at construction.** A transport without a trusted prefix,
or with `require_trusted_forwarding=False`, is refused. Callers cannot opt out.

**No virtual-clock cheating.** `receive(timeout_s=...)` uses real elapsed time; the
application clock advances only when the scenario says so. `run(run_for_s=...)` uses
`time.monotonic()`, never the application clock.

## Controls

| Control | Asserts |
|---|---|
| `test_G2_a` | no gateway ⇒ refused (no invented authority) |
| `test_G2_b` | no application clock ⇒ refused (no silent wall-time coupling) |
| `test_G2_c` | transport without broker-origin identity ⇒ refused at construction |
| `test_G2_d` | **real** forwarded telemetry → routed → admitted → durable F02 ingest row |
| `test_G2_e` | bounded shutdown, idempotent close, idle polls counted |
| `test_G2_f` | worker failure stops the loop, propagates, is recorded, releases transport |

`test_G2_d` reads `iot_ingest_attempt` **after** the executor released the sandbox, so the
durable claim is not a claim about the in-memory outcome dict.

## Result

```
tests/test_f04_continuous_runtime.py    6 passed
```

Environment: `SUPPLEMENTARY_RECONSTRUCTED_RUNTIME` (CPython 3.12.12, pytest 8.4.2,
Mosquitto 2.0.23 source build, paho 2.1.0 isolated).

## Not yet done

- No command dispatch driven through the outbox yet (`drain_outbox` is injected; the
  real wiring and the pump/window lifecycle are G4).
- No device simulator (G3), camera (G5), reconnect campaign (G6).
- Full canonical runtime qualification still pending — see `04_G1_DEVELOPMENT_CHECKPOINT.md` §3.

## Non-claims

No CP03 acceptance. A broker PUBACK is not an ACK; an ACK is not completion.
