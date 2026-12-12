# P3-03B — Sensor Studio input and gap evidence

**Recorded:** 2026-12-12

## Local synthetic input

`src/pages/sensors.js` renders one control per channel (15 in total). Applying a
value writes to a session-local override map exposed by the page context; the
fixture bundle is never mutated and no backend or model is invoked. Boolean
channels use checkboxes; count channels reject non-integer values; every numeric
entry must be a finite number. Clearing a field writes an explicit `null`, which
renders as a gap rather than zero.

## Gaps

`src/fixtures/channels.js` now exposes `seriesFor(channel)`, a deterministic
12-point synthetic series per channel. Gaps are deliberate: `flow_pulses` has two
`null` points, `illuminance` and `raw_adc` one each. The chart renders gaps as
hatched segments and the caption states that hatched segments are preserved gaps,
not zero.

## Executed checks

```
$ node --test tests/workflowPages.test.mjs
# tests 7   # pass 7   # fail 0
```

A scratch jsdom harness additionally confirmed: 15 inputs render; entering
`31.5` for `temperature` and applying it changes the value cell and marks the row
`local edit`; the reset control removes the marker.

## Limits

The series are invented fixtures. They are not measurements, not a calibration
history and not evidence of a sensor's real behaviour. The editor changes only
what this browser renders.
