# P3-03AB-R1 — Sensor scenarios and journey contracts

**Recorded:** 2026-12-12

## Sensor Studio

The page previously rendered `snapshot.nominalReadings` only; the existence of
`edgeCaseReadings` in the bundle did not make those conditions reachable. Six
scenarios are now selectable (`nominal`, `missing`, `stale`, `invalid`,
`fault`, `conflicting`). Each scenario starts from the same fifteen-channel
nominal set and replaces only the channels that exercise its condition, so
channel identity, raw value, unit, provenance, quality, timestamp, freshness
and synthetic marker stay separate fields.

- `missing` — `flow_pulses` becomes `null`; the table shows an em dash, not 0.
- `stale` — `float_high` keeps `true` but its timestamp moves outside the
  freshness window; freshness is a separate column, so a good-quality filter
  cannot hide it.
- `invalid` — `soil_moisture` keeps a flagged value (`148.0`) with quality
  `invalid`.
- `fault` — `float_low` reports a driver fault with no usable value
  (`quality: "unknown"`, `value: null`); it is not relabelled as invalid.
- `conflicting` — `temperature` keeps both sources unresolved
  (`quality: "conflict"`); no winner is chosen.

`valueTextFor()` preserves valid `0` and `false` and renders `null`/`undefined`
as an em dash. Editor feedback is carried in `ctx.editorMessage` and survives
rerenders; clearing a field writes `null` explicitly.

## Six-Journey Scenario Builder

`src/domain/journeyContract.js` adds per-journey metadata: required inputs,
optional inputs, inputs unavailable in this shell, the journey restriction
and the applicable component set. `renderJourneys()` renders a contract table
and a component-applicability table whose status column distinguishes
`rendered from fixture`, `reported — never executed`, `skipped` and
`unavailable`. Ranked-alternative journeys (J2, J5) declare no required crop,
matching their fixtures; the crop selector remains optional there.

## Executed

```
$ node --test tests/workflowPages.test.mjs
# tests 10   # pass 10   # fail 0
$ node --test tests/interaction.test.mjs
# tests 12   # pass 12   # fail 0
```

The workflow tests assert scenario coverage, zero/false preservation and the
presence of contract metadata for all six journeys. The interaction file adds a
DOM-harness variant for journey selection and scenario switching; it self-skips
when jsdom is not installed, which is this case.

## Limit

No browser engine was available. The scenario switch and the contract tables
are DOM-level results; layout, focus order and screen-reader output were not
observed.
