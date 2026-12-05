# STOP_CONNECTED_UNSUPPORTED

## Disposition

`CONNECTED_STOP=UNSUPPORTED` — unchanged, and now measured rather than asserted.

## The exact missing interface

For the accepted `services.pump_simulation.PumpSimulation.transition(...)` the adapter must
supply:

| Parameter | Required | Available from the F03 command? |
| --- | --- | --- |
| `operation_id` | the **domain's** id | **NO** — the command carries F03's own `op-*` |
| `expected_version` | current domain version | **NO** — F03's `operation_version` is its own |
| `event_type='stop'` | literal | yes |
| `event_id` | stable identity | yes (`correlation_event_id`) |
| `simulation`, `simulation_confirmed` | literal `True` | yes |

Measured, `e03_connected_stop_probe.txt`:

```
command.operation_id = op-stopq
domain.operation_id  = sim-f03-a7384e892e961a78c19cc7f110aeacf2
identities_are_distinct = True
```

The link store *can* resolve F03 command → domain operation after a **run** resolved, but a
stop command has no prior run of its own, and the command's own `operation_id` is F03's
submission identity. Deriving the target by "the currently active operation on this
resource" would be inventing the correlation the stop command did not carry — a stop could
then land on an operation this command never addressed.

## Why safe refusal is the correct finite answer

`pump_stop` is refused as unsupported intent, **before** any domain call
(`test_E03_connected_stop_remains_unsupported_and_the_reason_is_measured`):

- outcome `failed`, reason `TRANSPORT_REFUSED`;
- operation count unchanged;
- the pre-existing run operation's status is unchanged — a refused stop stops nothing.

This refusal is genuinely retry-safe *because nothing was called*, which is asserted and is
why it legitimately remains in `SAFE_RETRY_REASONS` — unlike the runtime mismatch.

## F04 reuse restriction

`RUNTIME_AUTHORITY_MISMATCH` is **not** retry-eligible and must not be made so. A refused
runtime correspondence leaves a prepared operation record holding the resource; an automated
retry would manufacture the duplicate this path exists to prevent. Closure requires an
explicit decision about what happens to the prepared record — cancellation, expiry, or an
operator-driven reconcile — and that decision is F04 scope, not this gate.

## What closure would need

Either (a) a durable correlation from an F03 stop command to a specific domain operation
identity and version, established before dispatch; or (b) an accepted service surface that
stops by resource scope. Both are interface decisions requiring Central authorisation;
neither may be fabricated here.

## Related runtime-correspondence restriction

F03 cannot know the service-derived runtime at **submission** time. `create_operation` takes
no runtime parameter and is server-authoritative; the accepted service exposes no read-only
decision preview (`PumpSimulation` public surface: `accounting_for_resource`,
`carried_unresolved_uncertainty_ml`, `create_operation`, `get`, `get_policy`,
`list_operations`, `project_simulation_state`, `set_policy`, `transition`).

Consequence: a command can only carry the runtime the service will derive if the *caller*
computes it from the same declared inputs using the accepted rule's own arithmetic
(`rules/rule4_dynamic.py`: `run_s = amount / flow * 60`, then `round(run_s, 1)`). The
fixtures do exactly that from their own declared numbers (150 ml ÷ 105 ml/min), disclosed in
`tests/test_f03_cp03_connected.py::_FIXTURE_ESTIMATED_RUN_S` and
`tests/test_f03_cp03_entry.py::PUMP_FIXTURE_ESTIMATED_RUN_S`.

This is a real limitation of the connected path, published rather than hidden: **an F04
transport cannot construct an arbitrary pump command without either a read-only decision
preview or a stop/run surface that accepts server-derived authority by reference.**
