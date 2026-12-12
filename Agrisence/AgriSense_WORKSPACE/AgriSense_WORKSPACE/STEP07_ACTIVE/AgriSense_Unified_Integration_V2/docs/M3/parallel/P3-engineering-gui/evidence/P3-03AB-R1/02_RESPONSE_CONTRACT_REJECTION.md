# P3-03AB-R1 — Response contract enforcement

**Recorded:** 2026-12-12

## Defect reproduced

The published adapter projected unknown payloads through an empty projection
and returned `{}` for `{"unexpected":"not a health response"}`. Dropping
unlisted keys is not schema validation: a payload can be structurally empty
and still be accepted.

## Correction

`RESPONSE_CONTRACTS` pins the shape of six endpoints — `health`,
`iot-status`, `irrigation-state`, `vent-state`, `components` and
`profiles-crops` — with explicit field types (`string`, `number`, `boolean`,
`object`, `array`, `|null` suffixes) and an inline nested shape for the
irrigation water triple. `validateResponse()` runs before projection and
rejects:

- non-object top-level payloads (arrays, strings, numbers, `null`);
- missing required fields;
- wrong field types, including `"7"` where `7` is required;
- invalid nested structures (e.g. `water: null`, `deliveredMl: "none"`).

`projectResponse()` then copies only the declared fields, using
`Object.defineProperty` so payload keys such as `__proto__` cannot alter the
resulting object's prototype.

Endpoints without a pinned contract — twelve of the eighteen templates — are
now **proposed and non-executable**: `request()` throws
`UNPINNED_CONTRACT` before any fetch. The generic `sanitizeResponse()` key-name
filter was removed; a key blacklist cannot prove a payload safe, so absence of
a contract now means absence of execution rather than a best-effort copy.

## Body consumption

`readBody()` keeps the timeout and cancellation signal armed while
`response.json()` is consumed, so an abort or timeout during body reading is
reported as `ABORTED` instead of producing a partial success. Invalid JSON is
`INVALID_RESPONSE`; a rejected payload is never reported as healthy.

## Executed

```
$ node --test tests/readOnlyAdapter.test.mjs
# tests 17   # pass 17   # fail 0
```

Covered cases: top-level array, top-level string, missing field, wrong type,
null field, unknown-only payload, invalid JSON, nested water triple, body
cancellation and body timeout.

## Limit

These contracts mirror the fields this shell already consumed; they are not
discovered from a live backend. No fake-fetch result is presented as canonical
backend runtime verification.
