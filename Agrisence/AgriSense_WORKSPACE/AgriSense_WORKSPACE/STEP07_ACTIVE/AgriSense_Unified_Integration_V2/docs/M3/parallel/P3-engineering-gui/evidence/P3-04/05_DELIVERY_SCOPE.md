# P3-04 — Delivery scope and boundaries

**Recorded:** 2026-12-12

## In scope

- `engineering_gui/` application package, documentation, dependency-free tests
  and the separate Playwright qualification package.
- `ENGINEERING_STUDIO_USER_AND_INTEGRATION_GUIDE.md` (27 numbered sections plus
  an Egyptian Arabic quick-start).
- `README.md` quick-start and integration pointers.
- `P3_04_FINAL_MATRICES.md`, `P3_04_DELIVERY_REPORT.md` and
  `P3_LANE_CLOSEOUT_CANDIDATE.md`.
- `evidence/P3-04/` records.
- Status, changelog, recovery and handoff-manifest updates for the P3 lane.

## Out of scope

- Any backend implementation, schema change, migration or route addition.
- Any device command, actuator test or physical commissioning.
- Any production deployment, public binding or credential configuration.
- Any claim of real-browser, visual, responsive-geometry or
  assistive-technology qualification.
- Any upgrade of a capability status to `IMPLEMENTED_VERIFIED`.
- Any change to the read-only adapter's disabled default.

## Boundary statements carried into the delivery

1. The shell renders invented fixtures; a fixture replay is not a measurement.
2. `READ_ONLY_BACKEND` remains disabled and inert in the ordinary application.
3. A self-declared isolation flag is not proof of environment isolation.
4. The browser suite is discovered but not executed; discovery is not browser
   evidence.
5. The lane is not accepted by this delivery; independent P3 review remains
   required.
