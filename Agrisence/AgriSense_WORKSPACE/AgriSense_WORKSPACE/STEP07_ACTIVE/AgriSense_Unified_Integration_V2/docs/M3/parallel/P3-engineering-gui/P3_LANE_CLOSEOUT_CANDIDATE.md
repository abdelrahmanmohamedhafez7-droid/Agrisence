# P3 Lane Closeout — superseded candidate

Current decision: [`P3_FINAL_MOCK_ACCEPTANCE.md`](P3_FINAL_MOCK_ACCEPTANCE.md), `P3_MOCK_QUALIFICATION_ACCEPTED`. Exact subject `027b690b70b0b466871a37ddebd801d43604d66d` passed 159/159 Node/DOM and 56/56 real browser cases. The candidate text below is retained as historical evidence only. Full backend integration, project, production and merge remain unaccepted.

---

# P3 Lane Closeout Candidate

**Date:** 2026-12-12
**Lane:** P3 — Engineering GUI
**Candidate disposition:** `P3_BLOCKED_WITH_ACTUAL_EVIDENCE`
**Subtype:** `FUNCTIONAL_MOCK_DELIVERY_READY_BROWSER_QUALIFICATION_PENDING`

## 1. Why this candidate

The Engineering Studio is complete as a functional MOCK delivery: nine pages,
six journeys, fifteen channels, deterministic fixtures, session-local state,
JSON/CSV export, a documented user and integration guide, and a clean-extraction
test suite all pass their available gates. The mandatory real-browser
qualification, however, was not executed. The environment has no browser engine,
the Playwright Chromium download is blocked, and a prior navigation was blocked
by administrator policy.

The candidate-naming rule is explicit: `P3_ENGINEERING_STUDIO_CANDIDATE_READY`
may be used only if every lane-level acceptance gate actually passes. Because
the browser qualification gate did not run, that name would be false. The
evidence-backed blocked disposition is the accurate one.

## 2. What is ready

- Functional MOCK rendering for all nine pages.
- Six journey contracts with explicit fixture-match states.
- Fifteen sensor channels with six reading scenarios and session-local
  overrides.
- Irrigation, ventilation, camera and alert domain pages with conservative
  accounting and no fabricated outcomes.
- Session-local reset behind an accessible two-step confirmation.
- Deterministic JSON/CSV export from the current view-state snapshot.
- Dependency-free Node test suite: 126 registered, 126 passed, 0 failed when
  the pinned jsdom tooling is installed; 3 explicit skips in a standalone
  extraction without that development-only dependency.
- Clean-checkout verification: the same suite passes from a standalone
  extraction with no dependency tree.
- Structural validator: 41/41 checks, exit 0.
- Playwright suite: 54 tests discovered; static gates and server preflight pass.

## 3. What is not ready

- Real-browser execution, rendering verification, responsive measurement and
  assistive-technology testing.
- A live `READ_ONLY_BACKEND` binding or any backend contract verification.
- Production deployment, operational acceptance or field commissioning.
- Any claim of scientific, agronomic or safety validity.

## 4. Residual obligations

1. Run the Playwright suite in an approved environment with a permitted browser
   binary; retain the report and record the Playwright/Node versions.
2. Re-run the structural validator and the dependency-free suite after any
   future change.
3. Keep `READ_ONLY_BACKEND` disabled until a private isolated backend and an
   independent isolation proof exist.
4. Do not upgrade capability statuses without evidence of the corresponding
   gate.

## 5. Acceptance boundary

`lane_accepted=false` and `project_accepted=false`. This closeout candidate does
not claim lane acceptance and cannot authorise final independent Central
acceptance. `general_central_review_required=false`: the ordinary P3 review
path remains sufficient; no General Central escalation condition is identified.
`independent_p3_review_required=true`.

No force-push, merge commit, PR or tag was used. The delivery is published only
to `refs/heads/parallel/p3-engineering-gui` by normal fast-forward, and the
manifest excludes its own hash by construction.
