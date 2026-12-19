# Browser qualification (GC-M4-B05)

`backend.spec.mjs` drives a real Chromium against the studio the operator runs. It is the
only evidence that counts as browser qualification — screenshots and manual clicking are
not.

## One command

```bash
# 1. start the studio + its isolated backend (prints two URLs)
npm run qualify

# 2. in another shell, point the suite at those URLs
STUDIO_URL=http://127.0.0.1:<studio-port> \
BACKEND_URL=http://127.0.0.1:<backend-port> \
npm run test:browser
```

`npm run test:browser` writes `tests/browser/backend-qualification.xml` (JUnit) next to the
package by default; set `JUNIT_OUT` to put it in an evidence directory instead.

## Browser binary

The suite uses Playwright's own Chromium: `npx playwright install chromium` once.

In an offline sandbox where that download is blocked, `@sparticuz/chromium` ships an
equivalent build inside the npm package:

```bash
CHROMIUM_PATH=$(node -e "import('@sparticuz/chromium').then(async m=>console.log(await m.default.executablePath()))") \
CHROMIUM_LIBS=/tmp/al2023/lib \
npm run test:browser
```

`CHROMIUM_LIBS` is only needed for that packaged build (it ships NSS separately). A normal
Playwright install needs neither variable.

## What it asserts

| # | Assertion |
|---|---|
| 1 | MOCK is the default and touches no API endpoint (only the availability probe) |
| 2 | SIMULATION is offered; HARDWARE_MONITORING is disabled and carries its reason |
| 3 | SIMULATION is served by the real backend through the verified session (roles, session id) |
| 4 | All nine pages render in SIMULATION with zero page errors |
| 5 | J1–J6 each return HTTP 200 with `scenario_id`/`environment` provenance |
| 6 | The synthetic six-reading window is accepted by `/readings/batch` |
| 7 | Inference returns a real verdict on an uploaded frame, and a contentless frame is refused (422) |
| 8 | The backend refuses an anonymous caller (401) |
| 9 | An unknown simulated operation is 404 and mutates nothing |
| 10 | Switching back to MOCK leaves no backend datum in the view |
| 11 | No credential is reachable from browser code or browser storage |
