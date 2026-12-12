# Environment boundary (CP02B-R2B; not accepted, not released)

`mock` uses explicit loopback configuration and mock envelope decoding. `approved_staging_candidate` requires a separately authorized TLS endpoint, verified contract, scope and authentication; this package contains no approved staging configuration. Never fall back silently from staging to mock. No production mutations are permitted. The two profiles must have distinct transport decoders; the current mock replay is not interchangeable with a live DTO.

## CP02B-R2B local mock: replay and stateful scenario modes

Use the locked setup, commands, example request, reset, replay unwrapping, JSON/error behaviour and emulator cautions in `../mock/README.md`. Client profile must be explicitly `mock`; staging/non-loopback execution is rejected, never silently downgraded. The server is loopback-only, with no backend, MQTT, model or physical device.

Two modes are negotiated per request and both are labelled `MOCK_ONLY`:

- `replay` (default): deterministic recorded synthetic fixtures. `X-Mock-Fixture: <fixture-id>` may select one recorded fixture; the submitted request must equal the recorded one.
- `scenario`: `X-Mock-Mode: scenario` derives sessions, refusals and operation lifecycles from synthetic state. Optional `X-Mock-Journey: J1…J6` names the journey context. `X-Mock-Fixture` is refused in this mode so a recorded refusal can never masquerade as a generated one.

State control is local-only and explicit:

```sh
curl -X POST -H 'X-Mock-Scenario: apply-local-only' -H 'Content-Type: application/json'   -d '{"precondition":"membership-suspended"}' http://127.0.0.1:8765/mock/scenario/state
curl -X POST -H 'X-Mock-Reset: reset-local-only' http://127.0.0.1:8765/mock/reset
```

Preconditions are `default`, `membership-suspended`, `credential-rotated`, `session-expired`, `session-revoked`, `session-other-owner`, `alert-foreign-owner`, `farmer-role`. Reset restores the default synthetic state and forgets mock-local idempotency records; it touches nothing outside the process.

Client rules for integrators:

- Treat the scenario namespace `urn:agrisense:p2:mock:scenario` as development-only. Do not ship it as a production DTO.
- Do not infer physical success from a `202` or from an accepted intent; read the lifecycle record or the contract response.
- Do not expect an inference job identity in an upload receipt, and never present a receipt as a diagnosis.
- Offline caching, retry queues and connectivity are Flutter's responsibility. The mock documents read-only degraded outcomes only and implements no cache.
- There is no live→mock fallback and no header that enables one.

Qualification is recorded in `../evidence/cp02b-r2b/`. No staging endpoint, TLS pinning, credential or production configuration is supplied by this package, and no production mutation is permitted.
