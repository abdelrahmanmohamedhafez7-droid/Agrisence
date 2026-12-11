# 08 — safe parallel packages

Work that can proceed **now**, independently, without touching F04 source or re-opening an accepted
lane. Ordered by value per unit of Central attention.

## P1 — F04 gateway core against the frozen F02/F03 surfaces  (no broker needed)

Implements `iot/f04_gateway.py` + `iot/f04_stages.py` and controls G2–G9. Everything it needs is
frozen and byte-pinned. Risk: none to existing lanes — new files only, no protected path touched.
Depends on: the 7.2 allowlist being authorized.

## P2 — the two entry predicates from 7.4  (small, independent, high leverage)

`load_json` cwd resolution and the wall-clock fixture discipline. Both are already proven with
minimal reproductions. P2 can be done by anyone, in parallel with P1, because it touches only
`rules/common.py` (needs its own review) and test fixtures.

## P3 — schema 10 proposal  (design-only)

F04's durable objects need a version bump and a written refusal test. Designable now; must not be
implemented before G9 exists.

## P4 — transport adapter interface  (design-only)

`iot/f04_transport.py` interface + a **test double**. Zero broker dependency, and it lets P1 be
built and tested before any Mosquitto work starts.

## P5 — A7 mechanism port (b): principal forwarding  (isolated, opt-in)

The Mosquitto 2.0.x plugin and its verification need a build environment and a live broker on
loopback. Isolated from P1 by the `f04_transport` interface. This is the only package with a new
external dependency, so it should be the last to start and must be opt-in.

## Sequencing

```
P2 (independent, small)  ──┐
P1 ───────────────────────┼──► G1..G10 + mutants ──► schema 10 ──► P5 end-to-end
P3, P4 (design) ──────────┘
```

No package depends on re-running A7, on touching an accepted lane, or on physical hardware.
