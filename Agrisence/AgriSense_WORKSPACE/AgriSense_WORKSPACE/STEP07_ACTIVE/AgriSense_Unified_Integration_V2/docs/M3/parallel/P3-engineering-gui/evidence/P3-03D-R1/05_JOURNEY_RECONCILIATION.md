# P3-03D-R1 — Journey contract reconciliation

The six journey contracts in `src/domain/journeyContract.js` now separate:

- `requiredInputs` / `optionalInputs` — what the reduced view presents;
- `mockEditable` — the fields this MOCK shell actually lets the user edit;
- `backend.required` / `backend.optional` / `backend.source` — the pinned
  fixture-backed contract requirement, not a claim that the reduced form is the
  canonical backend contract;
- `unavailableInputs` — capabilities the shell does not expose.

`src/pages/journeys.js` renders all of these as distinct facts rows, so the UI
form is not presented as the backend contract. `resolveFixtureMatch()` is used
once per render for both the callout and the facts table; a ranked-alternative
journey without a crop requirement is not forced to ask for one. Unmatched or
missing crops render `NO_CORRESPONDING_FIXTURE_RESULT` / `REQUIRED_INPUT_MISSING`
and never a fabricated evaluation or invented crop ranking.
