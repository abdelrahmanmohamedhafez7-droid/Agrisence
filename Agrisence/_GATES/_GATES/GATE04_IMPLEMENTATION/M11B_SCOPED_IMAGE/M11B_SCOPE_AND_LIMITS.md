# Gate04 M11B — Scoped image monitoring + Rule5 fusion

## New behavior
- Adds a *separate* `POST /api/v2/workflow/scoped/decision-bundle-with-image` multipart endpoint.
- Uses the exact M11A five-part scope + `WorkflowRequest` contract. Only `monitor_existing_crop`, only cucumber/tomato currently holding disease models.
- Calls existing `/api/v1/workflow/monitor` implementation **as a Python function**, which calls the registered V1.5 disease predictor and Rule5 *once* and gets weather once. No duplicate model, label mapping or guidance implementation.
- Reuses M11A `compose_journey_bundle` for Rule1, weather, M04/M08 policy and optional same-scope M07 Rule3/4; refuses fabricated disease source, different crop, impossible automatic pesticide/hardware flags and executable instructions. The M11A JSON route and schema stay unchanged.
- Rule5's requested environment review remains advisory: no forced control cycle; no claimed disease cause.
- HTTP route is OFF by default, loopback only, needs `AGRISENSE_ENABLE_DEV_SCOPED_V2=1`, `AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE=1`, `AGRISENSE_ENABLE_M11B_DISEASE_BUNDLE=1`.
- No modifications to trained models, weights, old APIs, Rule1–5 modules, Profiles, databases, adapters, simulated/physical commands.

## Evidence boundary
- The M11B HTTP regression uses the **real V1 image decoder/validation and Rule5**, with a **stubbed neural predictor** to test cucumber/tomato low/high-confidence decision logic. This is *not evidence that the real disease weights were exercised*.
- M11A's previous genuine cucumber/tomato climate weights are re-smoked and checked independently.
- Actual disease-weight image inference with user's known, suitably focused leaf images is an additional follow-up acceptance task; no classification accuracy implied by this contract smoke.
- No new crops activated, no field-approved crop/weather/irrigation thresholds, no real external-weather live test, no physical simulator or irrigation authorization.

## Windows gate
- SHA-pinned accepted M11A preflight, backup, one-time install with rollback on mid-install failures; reject repeat.
- Full Windows regression expected **817 passed, 2 skipped** with current test inventory; runtime decides actual result.
- Re-run M11A real-climate/six-journey smoke + 2 test files including M11B image Rule5 integration.
