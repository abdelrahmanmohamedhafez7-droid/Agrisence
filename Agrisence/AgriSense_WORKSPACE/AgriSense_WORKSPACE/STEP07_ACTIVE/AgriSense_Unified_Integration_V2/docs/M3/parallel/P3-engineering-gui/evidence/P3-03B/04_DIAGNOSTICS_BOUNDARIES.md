# P3-03B — Diagnostics boundaries

**Recorded:** 2026-12-12

`src/api/mockAdapter.js` now exposes five rule-family descriptors (`R1`–`R5`)
with `execution: "not_performed"` and an explicit statement that their logic is
not duplicated in this shell. `renderDiagnostics` renders them as a separate
table and adds a "Configured versus loaded" section stating that a version
string is not a loaded model. The component table gained a "Loaded in this
shell" column whose value is `no — static fixture`.

The page continues to report versions without asserting compatibility, keeps the
read-only template count distinct from the eligible-record count, and retains
the deliberate-absence table (inference execution, model loading, compatibility
verdict, device identity).

## Limits

No rule is executed and no model is loaded. The descriptors identify families;
they do not claim semantics beyond what the registry reports, and they do not
turn a configured component into an active one.
