# P3-03D-R1 — One view-state snapshot for rendering and export

`src/viewState.js` is the single `agrisense.view-state/v1` contract. Pages,
fixture-match validation and `src/export.js` all consume it; `buildExportPayload`
accepts either a built view-state object or a raw context bundle and routes the
latter through `buildViewState()`.

`BASELINE_FIXTURE_REFERENCE` (the fixture's declared crop, readings, windows and
states) is kept separate from `MATCHING_FIXTURE_OUTCOME`, which is `null` unless
`resolveFixtureMatch()` returns `MATCHING_FIXTURE_OUTCOME`. A missing crop yields
`REQUIRED_INPUT_MISSING`; a different crop yields
`NO_CORRESPONDING_FIXTURE_RESULT`; a fixture with no crop constraint yields
`NO_CROP_CONSTRAINT`.

Export uses explicit field-level projections (`identity`, `journey`, `sensor`,
`operational`, `fixture`, `events`, capability labels and limitations). It does
not copy arbitrary raw configuration. Credentials, tokens, owner data and
private paths are absent by construction; the payload carries an explicit
`syntheticMarker` and `capabilityLabels`. CSV cells are RFC-4180 quoted and
formula-like values (including leading whitespace/control characters) are
prefixed; JSON/CSV bytes are produced from the same payload. Numeric, boolean and
null override values survive serialization as distinct values.
