# P3-04-R2 — Historical test-node conservation

The historical population was 127 registered nodes (124 passed, 3 explicit
jsdom skips, 0 failed) under `node --test tests/*.mjs` without the DOM
tooling. That count is reproducible today: `tests/*.mjs` includes the helper
`checkGuideParity.mjs`, which Node executes as one additional test node.

| Population | Registered | Executed | Passed | Failed | Skipped |
| --- | --- | --- | --- | --- | --- |
| Historical, no jsdom (`tests/*.mjs`) | 127 | 124 | 124 | 0 | 3 |
| Candidate, no jsdom (`tests/*.mjs`, clean extraction) | 144 | 140 | 140 | 0 | 4 |
| Candidate, jsdom 24.1.3 (`tests/*.mjs`) | 144 | 144 | 144 | 0 | 0 |
| Candidate, `tests/*.test.mjs` (excludes helper) | 143 | 143 | 143 | 0 | 0 |

Additions in this revision (17 nodes, all new; none removed or weakened):

* `tests/canonicalContract.test.mjs` — 8 nodes: 25-field inventory,
  required/optional/default distinctions, six journeys and sequences, source
  pin, JSON parity (module + delivery copy), no-actuation/no-fabrication
  checks, unchanged fixture matching, rendered source pin.
* `tests/export.test.mjs` — 9 new nodes: fifteen-channel nominal projection,
  missing/stale/invalid/conflicting readings, local override with baseline,
  irrigation history/stop correlation/duplicate acks, eight-stage camera
  history, alert bundle and filters, JSON/CSV leaf parity, formula protection,
  reset re-export.

Existing assertions were preserved; no historical test was deleted, renamed or
converted into a no-op. The DOM-less skip count rises from 3 to 4 because the
canonical-contract render check requires jsdom and registers an explicit skip.
