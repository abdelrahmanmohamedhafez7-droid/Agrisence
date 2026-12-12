# P3-04-R1 — Reset and export behaviour evidence

## Reset behaviour (DOM probe, jsdom 24.1.3)

A disposable probe booted the application in jsdom, selected a non-default
channel (`button[data-channel="temperature"]`) and the crop-constrained journey
`open_field:plant_selected_crop`, then exercised the settings reset dialog.

```text
before:            { channel: "true", journey: "true" }
after Cancel:      { channel: "true", journey: "true", confirmationVisible: 0 }
after Confirm:     { channelAfterRevisit: "false", journeyAfterRevisit: "false",
                     confirmationVisible: 0, locale: "en", theme: "light" }
```

Cancel removes the confirmation row and leaves both selections untouched.
Confirm removes the row, resets `selectedChannel` and `selectedJourney`, and the
revisited pages render both controls with `aria-pressed="false"`. Locale and
theme are unchanged (`en` / `light`); no backend or device request is made by
the reset path.

One implementation detail is recorded honestly: `render()` re-renders only the
active page (`main.js` lines 260–276). Hidden pages keep their previous
attributes until they are revisited, so the browser qualification test asserts
the post-confirm state after navigating back to the journeys and sensors pages
rather than reading the hidden pages' stale attributes. This is a rendering
detail, not a state leak — the selection state is cleared immediately.

The corresponding browser test
(`tests/browser/qualification.spec.mjs`, "confirmed local reset clears local
selections and cancel preserves them") encodes the same sequence: select a
channel and journey, open reset, Cancel → both remain `aria-pressed="true"` and
the search value is preserved; Confirm → search cleared, both controls
`aria-pressed="false"`. That test is discovered (`playwright test --list`) but
not executed here; see `08_REMAINING_BLOCKERS.md`.

## Export behaviour

`engineering_gui/tests/export.test.mjs` (12 tests, 12 passed, 0 failed) covers
the serialised bytes of `buildExportPayload()`:

* free-text note exclusion — the journey payload carries
  `freeTextNoteExcluded: true` and neither JSON nor CSV contains the note text
  or the private marker `PRIVATE_MARKER_DO_NOT_EXPORT`;
* fixture match states — missing crop (`REQUIRED_INPUT_MISSING`, null outcome),
  explicit match (`MATCHING_FIXTURE_OUTCOME` with `evaluated: false`), and
  unmatched crop (`NO_CORRESPONDING_FIXTURE_RESULT`, null outcome);
* local edits — an edited sensor channel appears in `fixture.localEdits` and is
  never presented as an evaluated result; the assertion
  "a local sensor edit never turns the fixture baseline into an evaluation"
  holds;
* non-default variants — irrigation `expired` with `deliveredMl: null`; two
  independent window records for `a_fault_b_nominal` with one `fault` and one
  `nominal`; camera stage `BUFFER_RECEIVED` with `non-image-buffer`;
* alert variant — the selected scenario's events, including two reboot events and
  an `unknown_offline` lifecycle;
* null/zero/false preservation, JSON/CSV consistency, RFC-4180 quoting and
  formula-injection protection for leading `=`, `+`, `-`, `@` and whitespace
  prefixes.

The default export still contains no invented backend fields: every projected
value comes from the fixture bundle or from an explicit local override.
