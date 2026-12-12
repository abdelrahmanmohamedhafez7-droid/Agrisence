# P3-03C — Irrigation lifecycle

**Recorded:** 2026-12-12

## Scenarios

`IRRIGATION_FIXTURES` now carries seven selectable records:

| Variant | State | Water accounting |
|---|---|---|
| `completed` | confirmed | reserved 900 · delivered 882 · uncertain 0 |
| `acknowledged` | acknowledged | reserved 1200 · delivered — · uncertain — |
| `unknown` | unknown | reserved 1500 · delivered — · uncertain 1500 |
| `expired` | expired | reserved 600 · delivered — · uncertain — |
| `blocked` | blocked | reserved 0 · delivered — · uncertain — |
| `duplicate` | acknowledged | reserved 800 · delivered — · uncertain — (2 identical ACKs) |
| `stopped` | confirmed | reserved 900 · delivered 882 · uncertain 0 (stop correlated) |

Resource id, operation id and command id are rendered as separate rows. The
page keeps `reservedMl`, `deliveredMl` and `uncertainMl` in three separate
metric cards; `deliveredMl` is `null` unless a physical confirmation exists.
The `acknowledged` fixture carries an explicit "Acknowledgement is not
delivery" callout. The `duplicate` fixture counts repeated acknowledgements
once for delivery purposes. The `stopped` fixture records a stop command
correlated to the same operation id and states that the delivered volume is
unchanged.

## Safety boundary

The page renders fixture records only. It issues no valve command, cannot
modify an operation, and does not infer litres from flow pulses. A lifecycle
step is labelled "observed in this fixture" or "not observed"; nothing is
suggested to be pending.

## Executed

```
$ node --test tests/operational.test.mjs
# tests 7   # pass 7   # fail 0
```

The test asserts every state in `IRRIGATION_STATES` is exercised, that
non-confirmed fixtures never carry `deliveredMl`, and that duplicate/stop
metadata is present.

## Limit

Fixture playback is not canonical service execution; the record is invented
for interface testing.
