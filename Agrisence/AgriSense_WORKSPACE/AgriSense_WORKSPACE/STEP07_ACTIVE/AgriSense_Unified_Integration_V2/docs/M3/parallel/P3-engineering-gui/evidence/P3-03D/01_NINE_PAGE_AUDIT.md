# P3-03D — Nine-page audit

**Recorded:** 2026-12-12

All nine page hashes were rendered in a single jsdom 24.1.3 document with
`runScripts: "outside-only"`, importing `src/main.js` once and dispatching a
`hashchange` per page. Exactly one page was visible at a time; no renderer
threw; each page produced a non-empty document tree.

| # | Page | Heading | Controls present | Status |
|---|---|---|---|---|
| 1 | overview | Overview | journey summary, operation records, limits | rendered |
| 2 | sensors | Sensor Studio | 15 channel inputs, scenario selector, quality filter, reset | rendered |
| 3 | journeys | Six-Journey Scenario Builder | 6 journey cards, crop select, note, contract tables | rendered |
| 4 | diagnostics | AI, Rules & Component Diagnostics | registry tables, readiness, inventory | rendered |
| 5 | irrigation | Irrigation | 7 variant buttons, water metrics, lifecycle, correlation | rendered |
| 6 | ventilation | Ventilation A & B | 8 pair buttons, 2 window panels | rendered |
| 7 | camera | Camera | 4 variant buttons, stage table, buffer placeholder | rendered |
| 8 | alerts | Alerts & Event Timeline | 5 scenario buttons, 3 filters, alert cards | rendered |
| 9 | settings | Diagnostics & Settings | profile table, locale/theme, reset, export buttons | rendered |

The audit also confirmed that controls absent by design are labelled rather
than hidden: no actuation buttons on irrigation or ventilation, no capture
button on camera, no backend profile selection on settings.

## Limits

jsdom does not lay out or paint. This audit proves module execution and DOM
structure; it does not prove visual hierarchy, responsive geometry, focus
order or screen-reader output. Those remain browser-dependent and are not
claimed.
