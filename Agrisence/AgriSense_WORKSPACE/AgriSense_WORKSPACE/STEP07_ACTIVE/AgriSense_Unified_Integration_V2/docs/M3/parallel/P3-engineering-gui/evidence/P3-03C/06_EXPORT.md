# P3-03C — JSON and CSV export

**Recorded:** 2026-12-12

## Payload

`buildExportPayload()` serialises the current view with schema
`agrisense.workspace-export/v1`. It includes:

- source profile and subject identity (bundle id, as-of time, provenance,
  network-call count);
- the selected scenario id, journey id, `actuation` value and crop/model
  status;
- every session-local override with its channel and value;
- the matching fixture outcome counts (readings, windows, irrigation state,
  camera status, alert records);
- unsupported or skipped components (unsupported model, capture blocker,
  degraded scenario);
- event ids, timestamps, lifecycle, severity and severity source;
- capability labels (`readOnlyBackend: disabled`, `browserQualification:
  NOT_RUN`, `physicalActuation: not_performed`, `liveBackendBinding: none`);
- explicit limitations and a top-level `syntheticMarker: true`.

Credentials, tokens, private filesystem paths, owner data and hidden backend
configuration are never read, so the export cannot contain them.

## CSV handling

`flattenExport()` produces a deterministic section/key/value/type table.
`toCsv()` emits RFC-4180-style quoting (double quotes doubled, fields quoted
when they contain commas, quotes or line breaks) with CRLF line endings.
`protectCsvCell()` prefixes `'` to values beginning with `=`, `+`, `-`, `@`,
tab or carriage return, so spreadsheet software cannot evaluate user-controlled
text as a formula. Numeric-looking identifiers longer than 13 characters are
also protected.

## Executed

```
$ node --test tests/export.test.mjs
# tests 7   # pass 7   # fail 0
```

Covered assertions include the synthetic marker, absence of credential-like
strings, embedded quotes and commas, embedded newlines, formula-like values,
deterministic ordering, explicit file names and media types, and the
unsupported-component labelling.

## Limit

The export is a snapshot of browser state, not a backend report; it cannot
contain data the shell never held.
