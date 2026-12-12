# P3-04-R1 — Evidence status

**Checkpoint:** `P3-04-R1_FINITE_CLOSEOUT_CORRECTIONS`
**Entry head:** `b75030a9861e92ba94b8c998ff69aa0db19bc95c`
**Entry tree:** `69a5b3ba91693d88038f7f0126b54d2d2687802f`
**Disposition:** `P3_BLOCKED_WITH_ACTUAL_EVIDENCE` /
`FUNCTIONAL_MOCK_DELIVERY_READY_BROWSER_QUALIFICATION_PENDING`

## Documents

| File | Purpose |
| --- | --- |
| `01_FINDINGS.md` | The seven independent findings, their root causes and dispositions. |
| `02_SOURCE_EVIDENCE.md` | Before/after source excerpts with file and line references. |
| `03_VALIDATION_RESULTS.json` | Command-by-command results with exit codes and test counts. |
| `04_SERVER_PREFLIGHT.md` | Browser server identity, startup and port-conflict preflight. |
| `05_DOM_ISOLATION.md` | Module-cache failure, isolation fix and DOM suite accounting. |
| `06_RESET_AND_EXPORT.md` | Reset behaviour probe and export coverage. |
| `07_DELIVERY_PATH.md` | Guide location, byte parity and status correction. |
| `08_REMAINING_BLOCKERS.md` | The genuine browser blocker and the limits of each evidence class. |
| `09_PUBLICATION_RECEIPT.md` | Publication target, prior tip, published commit, readback and scope verification. |
| `run_validation.mjs` | Reproducible runner that regenerates `03_VALIDATION_RESULTS.json`. |
| `STATUS.md`, `STATUS.json`, `CHANGELOG.md`, `RECOVERY.md`, `HANDOFF_MANIFEST.json` | Evidence-level status, change record, recovery notes and file manifest. |

## Accounting summary

| Class | Result |
| --- | --- |
| Static syntax (`node --check`) | 13/13 application files pass; config and spec checked separately |
| DOM (jsdom 24.1.3, pinned dev dependency) | 126 registered, 126 passed, 0 failed, 0 skipped |
| DOM-less extraction | 126 registered, 123 passed, 0 failed, 3 explicit skips |
| Browser server preflight | pass (no browser launched) |
| Browser discovery | 54 tests discovered, not executed |
| Real-browser execution | NOT_RUN — no browser binary; download blocked; administrator-blocked navigation not repeated |
| Structural validator | see `03_VALIDATION_RESULTS.json` (manifest checks re-run after final manifest recomputation) |

Skipped tests are never counted as passed; static checks are never presented as
DOM checks; DOM checks are never presented as browser checks.
