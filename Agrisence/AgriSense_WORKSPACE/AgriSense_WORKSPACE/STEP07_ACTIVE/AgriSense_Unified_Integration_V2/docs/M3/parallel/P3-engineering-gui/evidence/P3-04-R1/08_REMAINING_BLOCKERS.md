# P3-04-R1 — Remaining blockers and honest accounting

## Real-browser qualification — NOT_RUN

No Chromium, Chrome, Firefox or Playwright browser cache is available in this
environment. `npx playwright install chromium` fails with a download error, and
an earlier navigation attempt was blocked by the platform administrator
(`net::ERR_BLOCKED_BY_ADMINISTRATOR`). Those attempts were not repeated, and no
policy bypass was attempted.

Consequently the Playwright suite is **discovered but not executed**:

* `npx playwright test --list` → 54 tests registered (27 desktop + 27 mobile),
  exit 0. Discovery launches neither the browser nor, for evidence purposes,
  the qualification itself.
* `node tests/browser/preflight.mjs` → exit 0. This proves the server and static
  assets, not rendering.
* No rendering, responsive-geometry, focus-order or accessibility result is
  claimed. No screenshot is offered as evidence.

The reset test, the export/fixture tests and the new initial-state and
unmatched-crop cases therefore remain unverified in a real browser. Their
locators were checked against the rendered DOM in jsdom, which is a different
class of evidence and is reported as such.

## DOM evidence

The jsdom suite is genuine DOM execution but is not a browser: no layout,
paint, focus-ring, hit-testing or real-network behaviour is exercised. Its
results are reported separately from static syntax checks and from browser
discovery.

## Not changed in this pass

* No application default was altered to satisfy an assertion.
* No backend or device campaign was restarted; no shared backend source was
  edited.
* No production deployment, physical actuation, merge, force-push or additional
  remote branch was created.
* No no-op `assert.ok(true)` fallback was added; jsdom-dependent cases skip
  explicitly when the tooling is absent.

## Disposition

`P3_BLOCKED_WITH_ACTUAL_EVIDENCE` /
`FUNCTIONAL_MOCK_DELIVERY_READY_BROWSER_QUALIFICATION_PENDING`, with
`lane_accepted=false`, `project_accepted=false`,
`production_ready=false` and `physical_commissioning_performed=false`. The
next action is independent P3 closeout review plus any genuinely remaining
browser qualification once an approved browser environment exists.
