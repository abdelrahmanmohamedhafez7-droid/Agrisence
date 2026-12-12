# P3-03C — Settings and local reset

**Recorded:** 2026-12-12

## Working settings information

The Diagnostics & Settings page now reports, as live values rather than prose:

- active theme, token source and reduced-motion handling;
- active locale, text direction and measured translation coverage;
- fixture bundle id, as-of timestamp, provenance and network-call count;
- compatibility and adapter availability, including the count of pinned
  response contracts among the proposed templates;
- version provenance;
- known limitations.

## Session-local reset

"Reset session-local scenarios" clears overrides, the journey draft, the
sensor scenario, the irrigation/camera/window/alert selections, the alert
filters and the search/quality filters, then re-renders. It performs no
network request, deletes no stored record and issues no device command. The
recovery path after an unavailable source remains separate and still returns
to MOCK fixtures.

## Error copying

When an error is present, the page offers a "Copy error information" button
that writes `CODE: message` to the clipboard. If clipboard access is
unavailable the failure is reported in the editor status rather than thrown.

## Executed

```
$ node --test tests/operational.test.mjs
# tests 7   # pass 7   # fail 0
```

The test asserts the reset and export controls exist and that `main.js` wires
`resetScenarios()` and `downloadExport()`; the reset function contains no
fetch call.

## Limit

The reset is intentionally session-scoped; it is not a persistence or
data-erasure mechanism.
