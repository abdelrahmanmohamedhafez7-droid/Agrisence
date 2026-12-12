# P3-04 — Final delivery matrices

**Recorded:** 2026-12-12
**Subject:** `engineering_gui/` shell version `0.1.0`

These matrices summarise the delivered state. They do not upgrade any
capability status and they do not convert fixture or DOM evidence into browser
or backend verification.

## 1. Capability-record accounting

The feature contract matrix keeps its historical arrays. Counts are additive;
no record was reclassified.

| Record set | Records | Status split |
|---|---:|---|
| P3-01 base (`records`) | 99 | 66 `IMPLEMENTED_NOT_VERIFIED`, 17 `BLOCKED`, 15 `SIMULATION_ONLY`, 1 `NOT_APPLICABLE` |
| P3-02 (`p3_02_records`) | 15 | 11 `SIMULATION_ONLY`, 4 `IMPLEMENTED_NOT_VERIFIED` |
| P3-03A (`p3_03a_records`) | 7 | 7 `IMPLEMENTED_NOT_VERIFIED` |
| P3-03B (`p3_03b_records`) | 5 | 5 `IMPLEMENTED_NOT_VERIFIED` |
| P3-03AB-R1 (`p3_03ab_r1_records`) | 6 | 6 `IMPLEMENTED_NOT_VERIFIED` |
| P3-03C (`p3_03c_records`) | 6 | 6 `IMPLEMENTED_NOT_VERIFIED` |
| **Total** | **148** | No `IMPLEMENTED_VERIFIED` record exists |

Nine functional areas, six journeys (`J1`–`J6`) and fifteen channels
(`P3-B-01`…`P3-B-15`) remain represented. The read-only eligibility count is
unchanged; no new backend route, schema or registry entry was added.

## 2. Journey and scenario accounting

| Item | Count | Status |
|---|---:|---|
| Journey contracts | 6 | Four view-input states: matching, missing, mismatch, no-crop-constraint |
| Reading scenarios | 6 | nominal, missing, stale, zero-and-false, duplicate, mixed |
| Irrigation lifecycle variants | 7 | reserved/delivered/uncertain kept separate; ACK never delivery |
| Ventilation window-pair variants | 8 | independent identities; no aggregate success |
| Camera scenarios | 4 | heartbeat, unavailable, non-image buffer, unreadable image |
| Alert bundles | 5 | sequence, reconnection, reboot, partial failure, unknown delivery |
| Planned test scenarios (`SCENARIO_TEST_MATRIX.md`) | 36 | S01–S36; not all executed in this environment |

## 3. Test accounting

| Suite | Registered | Passed | Failed | Skipped | Blocked |
|---|---:|---:|---:|---:|---:|
| Dependency-free Node suites with pinned DOM tooling (`node --test tests/*.test.mjs`) | 126 | 126 | 0 | 0 | 0 |
| Dependency-free Node suites in a standalone extraction without DOM tooling | 123 | 120 | 0 | 3 | 0 |
| Playwright browser suite (`playwright test --list`) | 54 | not run | not run | not run | not run |
| Canonical contract suite (`tests/canonicalContract.test.mjs`) | 8 | 8 | 0 | 0 | 0 |

The three Node skips are jsdom-dependent interaction tests; jsdom is not part of
the dependency-free runtime. A skip is not a passing behavioral test. The 50
browser tests are discovered, not executed; no rendering, responsive-geometry or
assistive-technology result is claimed.

## 4. Static and structural gates

| Gate | Result |
|---|---|
| `node --check` on every `engineering_gui/**/*.mjs` | pass |
| `npm ci` in `tests/browser` from committed lockfile | pass (3 packages) |
| Module load of `playwright.config.mjs` | pass; 2 projects, base URL `http://127.0.0.1:8080` |
| `npx playwright test --list` | pass; 54 tests discovered |
| Browser server preflight (`node tests/browser/preflight.mjs`) | pass; server starts, assets 200, occupied port rejected |
| `validate_p3_01_r1.py` | 41/41 checks, exit 0 |
| Clean-extraction Node suite without DOM tooling | 126 registered, 123 passed, 0 failed, 3 skipped |
| DOM-enabled Node suite | 126 registered, 126 passed, 0 failed, 0 skipped |
| Clean-extraction static-server smoke | index 200, module 200, missing 404, dotfile 404, traversal 404 |

## 5. Delivery inventory

| Area | Delivered |
|---|---|
| Application | Nine pages, dependency-free ES modules, static server, no runtime dependencies |
| Documentation | This guide, README, page contracts, state/source contract, fixture contract, security posture |
| Tests | 123 Node tests; 50 browser tests discovered (not executed) |
| Evidence | P3-03D-R1 correction record; P3-04 package, extraction, boundary and publication records |
| Publication | Normal fast-forward to `refs/heads/parallel/p3-engineering-gui`; no force-push, merge commit, PR or tag |

## 6. Explicit non-claims

No production readiness, scientific or agronomic conclusion, real-browser
qualification, live backend binding, notification delivery, incident-store
functionality or physical actuation is claimed. The lane remains
`lane_accepted=false`; project acceptance and final production readiness remain
false.
