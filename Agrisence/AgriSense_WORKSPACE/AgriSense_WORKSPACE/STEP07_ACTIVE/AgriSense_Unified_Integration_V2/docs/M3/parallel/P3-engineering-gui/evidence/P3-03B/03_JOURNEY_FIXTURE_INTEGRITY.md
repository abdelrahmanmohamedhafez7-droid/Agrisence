# P3-03B — Journey fixture integrity

**Recorded:** 2026-12-12

## Behaviour

The Six-Journey Scenario Builder now exposes two local inputs: a crop selector
and an optional note. The crop selector is populated from the fixture scenarios
(`tomato`, `cucumber`) plus the explicit "no crop" option.

Three states are distinguished:

1. **Match** — the selected crop equals the fixture scenario's crop; the fixture
   facts and operation records are shown.
2. **Required input missing** — the fixture declares a crop but none is selected;
   a warning states that no result is asserted.
3. **Mismatch** — the selected crop differs from the fixture; the page renders
   `NO_CORRESPONDING_FIXTURE_RESULT` and suppresses the fixture facts rather than
   implying that a recomputation occurred.

A user note is displayed separately and labelled as not part of the fixture.

## Executed checks

A scratch jsdom harness confirmed all three transitions: selecting `cucumber`
against a `tomato` fixture produced `NO_CORRESPONDING_FIXTURE_RESULT`; clearing
the selector produced the required-input warning; restoring `tomato` restored the
fixture table. `tests/workflowPages.test.mjs` asserts the guard text and the
request-is-none statement.

## Limits

No ranking, recommendation or model output is produced for an edited input. The
page never claims that a fixture scenario was re-run.
