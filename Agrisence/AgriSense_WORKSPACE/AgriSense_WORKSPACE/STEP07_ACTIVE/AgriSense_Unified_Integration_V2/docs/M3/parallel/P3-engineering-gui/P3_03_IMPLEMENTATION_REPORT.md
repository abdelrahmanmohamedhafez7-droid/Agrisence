# P3-03 — Full Functional Engineering Studio: implementation report

**Status:** candidate, published as `P3_03_FUNCTIONAL_MOCK_CANDIDATE_PUBLISHED_BROWSER_QUALIFICATION_BLOCKED`
**Base:** `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`

## 1. Scope delivered

P3-03 extends the P3-02 nine-page shell in place under
`engineering_gui/` and `docs/M3/parallel/P3-engineering-gui/`. No page was
replaced; each was extended behind the same router, locale and theme layers.

| Checkpoint | Content |
|---|---|
| P3-03A | Hardened static server, focus/selection behaviour, adapter safety boundaries |
| P3-03B | Overview, Sensor Studio, Six-Journey Builder, diagnostics workflows |
| P3-03AB-R1 | Independent-review corrections (authorization gate, response contracts, profile enumeration, loopback-only server, sensor scenarios, journey contracts) |
| P3-03C | Irrigation, ventilation A/B, camera, alerts/timeline, settings and local reset, JSON/CSV export |
| P3-03D | Nine-page audit, executable browser suite, final documentation (this report) |

## 2. Runtime properties

- Zero runtime dependencies; Node ≥ 20 for the test suite; the browser build is
  a static file tree served by `engineering_gui/serve.mjs`.
- MOCK is the only enabled source. No network call is constructed in the
  browser path; `networkCalls` in the fixture bundle is 0.
- The static server binds loopback only. `ALLOW_NON_LOOPBACK` was removed in
  P3-03AB-R1; a non-loopback `HOST` fails at startup.
- `READ_ONLY_BACKEND` remains disabled. Its adapter requires both explicit
  authorization and a strict isolation record, and six of its eighteen
  templates carry pinned response contracts; the rest stay proposed and
  non-executable.

## 3. Page-by-page implementation

**Overview** — journey summary, fixture identity, `actuation: none`, the
selected journey's operation records and explicit limits.

**Sensor Studio** — fifteen channel fields with separate raw value, unit,
provenance, quality, timestamp, freshness and synthetic marker; six selectable
scenarios; local overrides with type validation; gap-preserving charts; a
detail panel that unpacks the selected record.

**Six-Journey Scenario Builder** — six journey cards, per-journey contract and
component applicability, crop selection with required/mismatch states, optional
local note, and operation-record timeline.

**AI/Rules diagnostics** — crop registry, component versions, R1–R5 rule
families marked not performed, configured-versus-loaded distinction, rule
availability by journey (declaration only), feature readiness, dependency
boundary, abstention reasons, and the read-only endpoint inventory.

**Irrigation** — seven lifecycle fixtures with separate resource, operation and
command identities and three-way water accounting.

**Ventilation A & B** — eight independent window pairs; per-window position
statements; counts-only summary with no aggregate success.

**Camera** — four scenarios across eight pipeline stages; non-image buffers
labelled and never decoded; no fabricated diagnosis.

**Alerts & timeline** — five bundles, three filters, duplicate handling and a
delivery-boundary table.

**Diagnostics & Settings** — compatibility/adapter availability, version
provenance, session-local reset, clipboard error copy, and JSON/CSV export.

## 4. Safety properties preserved

ACK is not confirmation; reserved, delivered and uncertain water are never
summed; independent window outcomes are never aggregated; a heartbeat is not a
capture; a non-image buffer is not a JPEG; inference and diagnosis are never
fabricated; acknowledgement is not resolution; no notification delivery is
claimed. Local overrides and scenario selections are session-scoped and
disappear on reload.

## 5. Evidence

- `evidence/P3-03A/` — server and adapter hardening.
- `evidence/P3-03B/` — workflow rendering, sensor input and journey integrity.
- `evidence/P3-03AB-R1/` — correction reproducers and containment results.
- `evidence/P3-03C/` — operational scenarios, reset and export.
- `evidence/P3-03D/` — nine-page audit and browser-suite disposition.

## 6. Known limitations

No browser engine was available; the qualification suite is delivered but not
executed. Series, readings and scenario records are invented fixtures. The six
pinned response contracts describe fields the shell consumes, not a live
backend schema. Localization covers chrome and quick-start documentation; long
technical prose remains English.
