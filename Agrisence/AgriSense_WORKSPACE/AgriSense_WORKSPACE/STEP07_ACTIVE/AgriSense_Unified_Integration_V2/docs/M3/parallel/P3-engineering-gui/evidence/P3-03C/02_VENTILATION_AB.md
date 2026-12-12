# P3-03C — Independent ventilation A and B

**Recorded:** 2026-12-12

## Scenarios

`WINDOW_PAIR_FIXTURES` now exposes eight pairs:

- `both_nominal` — A open, B open.
- `a_fault_b_nominal` — A driver fault, B confirmed open.
- `b_fault_a_nominal` — B driver fault, A confirmed open.
- `independent_failure` — A confirmed open, B fault.
- `both_unavailable` — A and B both unknown.
- `unconfirmed_position` — A unknown, B confirmed open.
- `stale_conflicting` — A stale report, B conflicting reports.
- `blocked_and_unknown` — A blocked, B unknown.

Each window panel renders its own identity, operation id, desired state,
reported state, position statement and event history. Position is labelled
`reported`, `stale`, `conflicting` or `unconfirmed`; no PWM value or inferred
angle is shown. The pair summary reports counts only and states
`combined success asserted: no`.

## Safety boundary

`renderVentilation()` never aggregates partial failure into success:
`summary.aggregateSuccess` is hard-coded `false` and `summariseWindowPair()`
counts successes, faults, unknowns and conflicts separately. The page issues
no window command.

## Executed

```
$ node --test tests/operational.test.mjs
# tests 7   # pass 7   # fail 0
```

The test asserts two distinct identities per pair, non-empty history, and
`aggregateSuccess === false` for every pair; it also checks the nominal,
single-fault, stale/conflicting and both-unavailable counts.

## Limit

No physical actuator is contacted; the fixtures are synthetic records.
