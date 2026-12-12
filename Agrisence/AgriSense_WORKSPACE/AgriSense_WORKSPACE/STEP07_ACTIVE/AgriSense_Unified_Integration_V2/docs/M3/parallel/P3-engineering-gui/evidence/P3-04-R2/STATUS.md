# P3-04-R2 — Evidence status

**Checkpoint:** `P3_04_R2_FINAL_MOCK_QUALIFICATION`
**Entry head:** `6b3ba17734614eee4793861cd3528a8637f32942`
**Entry tree:** `69e658507414a5039340c6e368bb1a020c051672`
**Immutable base:** `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`

| Document | Purpose |
| --- | --- |
| `01_CANONICAL_CONTRACT_VERIFICATION.md` | 25-field inventory, six journeys, conditional rules, source pins. |
| `02_EXPORT_COMPLETENESS.md` | Sensor/irrigation/camera/alert projections and JSON-CSV parity. |
| `03_TEST_NODE_CONSERVATION.md` | Historical 127-node population reconciled with 144 nodes. |
| `04_NODE_DOM_RESULTS.json` | Machine-readable Node/DOM accounting. |
| `05_BROWSER_PREFLIGHT_AND_IDENTITY.md` | Toolchain identity and preflight result. |
| `06_REAL_BROWSER_BLOCKER.md` | Measured blocker and owner-side runner requirements. |
| `07_MOCK_ISOLATION.md` | MOCK-only execution, synthetic provenance, no actuation. |
| `08_PUBLICATION_READBACK.md` | Published commit, tree, parent and remote readback. |
| `08_PUBLICATION_READBACK.md` | Publication identity and remote readback (written after push). |
| `STATUS.md`, `STATUS.json`, `CHANGELOG.md`, `RECOVERY.md`, `HANDOFF_MANIFEST.json` | Status, change, recovery and manifest records. |

## Accounting

| Class | Result |
| --- | --- |
| Canonical contract tests | 8/8 pass |
| Export completeness tests | 21/21 pass (12 pre-existing + 9 new) |
| Full Node population, jsdom | 144 registered / 144 passed / 0 failed / 0 skipped |
| Full Node population, no jsdom | 144 registered / 140 passed / 0 failed / 4 explicit skips |
| Browser preflight | pass (no browser) |
| Browser discovery | 54 registered / 0 executed |
| Real browser | NOT_RUN — see `06_REAL_BROWSER_BLOCKER.md` |

Skipped tests are never counted as passed; DOM execution is never presented as
browser qualification.
