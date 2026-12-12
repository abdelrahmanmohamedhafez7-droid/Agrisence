# P3-03B — DOM render evidence

**Recorded:** 2026-12-12

## Method

`index.html` was loaded into a jsdom 24.1.3 document with `runScripts:
"outside-only"`, the document globals were installed, and `src/main.js` was
imported directly. Each of the nine page hashes was then selected and a
`hashchange` event dispatched, forcing a full re-render per page. No network
request was made; the MOCK adapter has no network path.

## Result

| Page | Visible | Rendered characters | Heading |
|---|---|---|---|
| overview | yes | 1,517 | Overview |
| sensors | yes | 2,585 | Sensor Studio |
| journeys | yes | 1,875 | Six-Journey Scenario Builder |
| diagnostics | yes | 2,834 | AI, Rules & Component Diagnostics |
| irrigation | yes | 1,881 | Irrigation |
| ventilation | yes | 1,582 | Ventilation A & B |
| camera | yes | 1,482 | Camera |
| alerts | yes | 3,497 | Alerts & Event Timeline |
| settings | yes | 2,079 | Diagnostics & Settings |

Exactly one page was visible at a time; the other eight stayed hidden. No
renderer threw. The harness also asserted that `#page-*` containers keep their
`aria-label` and that the `h1` matches the page title.

## What this does not establish

jsdom does not lay out or paint. The results prove that the modules execute and
produce a document tree; they do not prove visual hierarchy, responsive
behaviour, focus order or screen-reader output. Those remain browser-dependent.
