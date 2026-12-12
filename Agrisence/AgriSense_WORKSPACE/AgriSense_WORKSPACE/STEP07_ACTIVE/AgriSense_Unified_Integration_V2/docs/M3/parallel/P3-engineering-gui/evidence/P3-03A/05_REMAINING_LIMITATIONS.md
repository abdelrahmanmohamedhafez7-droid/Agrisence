# P3-03A — Remaining limitations

**Recorded:** 2026-12-12

## Browser-dependent behaviour

No browser engine was available in this environment. The DOM harness in
`03_INTERACTION_TEST_EVIDENCE.md` exercises document construction and event
handlers under jsdom; it does not establish paint, layout, focus order in a real
engine, zoom behaviour, or assistive-technology output. The sensor filter's
focus preservation is verified at the DOM level only.

## Server scope

The server is a static file server, not a network service for the application's
data. It still accepts `HOST` with an explicit `ALLOW_NON_LOOPBACK=1` opt-in;
that opt-in is not used in this repository and is not a general authorization.

## Adapter scope

`READ_ONLY_BACKEND` remains disabled. The isolation requirement is enforced in
code, but no isolated backend exists here, so the enabled path is exercised only
with injected fake `fetch` implementations. No claim of canonical backend
integration is made.

## Scientific scope

Nothing in P3-03A adds inference, conversion or agronomic interpretation. The
sensor page still renders raw values with native units and refuses the four
conversions listed in `src/domain/derived.js`.

## Evidence scope

The HTTP controls are deterministic assertions against the real handler. They
do not constitute a penetration test, and no claim is made about behaviour
under concurrent load or hostile local filesystem access.
