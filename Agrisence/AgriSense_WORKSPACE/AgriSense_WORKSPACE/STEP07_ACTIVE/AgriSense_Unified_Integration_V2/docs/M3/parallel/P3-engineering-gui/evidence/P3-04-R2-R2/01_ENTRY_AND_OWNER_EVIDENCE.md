# P3-04-R2-R2 — Entry identity and owner-side evidence

## Entry

| Item | Value |
| --- | --- |
| Publication ref | `refs/heads/parallel/p3-engineering-gui` |
| Entry commit | `33bc78c810a7c854773181706f887ff4b76d58b6` |
| Entry tree | `ab4c9f5c86cbfce95dae132e93fb9c88b25d69d2` |
| Entry parent | `fcca3f7c89abb173cee38f6bc88ebc4c55a9d249` |
| Immutable base | `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` |
| Manifest | 198 entries: 124 document + 74 UI; complete coverage |

The entry commit is the owner-side manifest reconciliation. It removed one stale generated `playwright-report/index.html` entry and preserved all other historical identities. The report is not tracked and must not be reintroduced.

## Owner-side qualification evidence

The external browser blocker was resolved in the owner environment. The owner executed the Independent Central qualification runner against the exact published candidate `33bc78c810a7c854773181706f887ff4b76d58b6`.

Evidence archive SHA-256:

`91cc2d9892876088e2bcee15eb1692cbfe26663e1b377372005366af8e401aec`

Environment recorded by the owner:

- Windows 11, build 10.0.26300, AMD64
- Node.js 22.16.0
- npm 10.9.2
- jsdom 24.1.3
- Playwright 1.49.1
- Chromium 131.0.6778.33, revision 1148

Owner-side results:

| Measure | Result |
| --- | ---: |
| Manifest entries verified | 198/198 |
| Guide byte parity | PASS |
| Node/DOM registered | 155 |
| Node/DOM executed | 155 |
| Node/DOM passed | 155 |
| Node/DOM failed | 0 |
| Node/DOM skipped | 0 |
| Browser preflight | PASS |
| Browser discovered | 56 |
| Browser executed | 56 |
| Browser first-pass passed | 48 |
| Browser failed | 8 |
| Browser skipped / flaky / retries | 0 / 0 / 0 |

Desktop: 24 passed, 4 failed. Mobile: 24 passed, 4 failed. The eight failures are four distinct failure groups reproduced in both projects. This was an actual failing campaign, not a passing qualification.

## Local environment boundary

Arena's local environment still has no browser binary or Playwright browser cache. That is a local execution limitation, not evidence that the owner-side environment is unavailable. The owner-side failures are recorded as measured facts; they are not overwritten with anticipated local results.
