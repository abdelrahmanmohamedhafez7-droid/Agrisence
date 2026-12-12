# P3-02 — Known limitations

**Recorded:** 2026-12-12

## L-01 — No browser engine

No Chromium, Chrome or Firefox binary was present, and the Playwright-managed
Chromium download was refused by the network allowlist. Consequently:

* no screenshot, layout measurement or visual-regression result is claimed;
* no keyboard-only walkthrough is claimed;
* no screen-reader output is claimed;
* no responsive-viewport test is claimed;
* no WCAG conformance statement is made beyond the token contrast
  measurements recorded in `UI_DESIGN_TOKENS.md` and the structural checks in
  `tests/staticStructure.test.mjs`.

The jsdom harness exercises DOM construction only.

## L-02 — No backend runtime

`fastapi`, `pydantic`, `uvicorn`, `httpx` and `pytest` are absent. No backend
module was imported, no route was invoked, and no request was sent. The
eighteen read-only templates are source-reviewed proposals, not verified
endpoints.

## L-03 — Read-only profile disabled by design

`READ_ONLY_BACKEND` cannot be enabled from this shell. Enabling it requires a
private, isolated test backend, a loopback-only origin and an isolation proof.
The disabled control is a deliberate safety property, not a placeholder for a
finished feature.

## L-04 — Fixtures are invented

All values in the MOCK profile are synthetic. They are not measurements, not
device telemetry and not agronomic recommendations. Several pages exist
specifically to show that a value is a fixture: the synthetic marker and the
provenance footer appear on every rendered table.

## L-05 — No scientific computation

The shell performs no model inference and no rule evaluation. The four
conversions the F04 node refuses (`co2_ppm_from_raw`, `ppfd_from_lux`,
`litres_from_pulses`, `tank_percentage`) are refused by explicit guard code
rather than approximated. A refusal is not a measurement of accuracy.

## L-06 — Water accounting is deliberately three-way

Reserved, delivered and uncertain water are separate quantities. An
acknowledgement is never converted into delivered volume, and delivered volume
is never inferred from an elapsed time or a valve state. No reconciliation
between the three is attempted in the shell.

## L-07 — Ventilation windows are independent

Window A and Window B keep separate identities, separate outcomes and separate
records. A failure in one window is not averaged, cancelled or absorbed by the
other, and no pair-level success is asserted.

## L-08 — Camera identity is not diagnosis

The camera page shows pipeline stages and an explicitly labelled buffer slot.
A non-image buffer is rendered as a labelled placeholder, never as a JPEG.
Inference and diagnosis are reported as not performed; no model is invoked.

## L-09 — Timeline ordering is advisory

`orderTimeline` sorts by timestamp and then by sequence, and detects ties. The
recorded order is explicitly described as non-authoritative: records may arrive
out of order, and equal timestamps are not resolved by this shell. No claim of
causal ordering is made.

## L-10 — Alerts do not imply delivery

Alert intent, feedback, acknowledgement and resolution are separate states.
An acknowledgement is distinct from physical confirmation, and the shell never
claims that a notification was delivered to a device or a person.

## L-11 — Locale switching is not localization

The EN/AR switch changes visible strings and document direction. It does not
translate scientific notation, unit labels embedded in fixtures, or operator
notes. Arabic text is supplied for navigation and explanatory copy; content
that originates from fixtures remains in its recorded language.

## L-12 — Persistence is out of scope

The shell keeps no durable state. Reloading the page returns to the default
route, the `MOCK` profile and the default theme. Nothing in the shell writes to
disk, to a database or to a remote service.

## L-13 — P3-03 not implemented

Full functional implementation (real data binding, diagnosis workflows,
operator tooling) is outside this checkpoint's authorization. The pages are
review surfaces, not finished operational screens.
