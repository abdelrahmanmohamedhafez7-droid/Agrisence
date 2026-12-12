# Current P2 Fixtures (CP01-R4)

**Current verified fixture files: 9** (indexed in `fixture-manifest.json`), promoted exclusively from the sanitized CP01 historical ASGI/TestClient observations (`../../evidence/cp01/runtime-extraction.json`) and matched bit-for-bit by the reproducible CP01-R4 probe (`../../evidence/cp01-r4/runtime-extraction.json`).

## Included fixtures

- **8 read-only `GET` (`HTTP 200`, `OBSERVED_RUNTIME_RESPONSE`):**
  - `get_api_v1_health.200.json`
  - `get_api_v1_iot_status.200.json`
  - `get_api_v1_iot_contracts.200.json`
  - `get_api_v1_providers.200.json`
  - `get_api_v1_profiles_crops.200.json`
  - `get_api_v1_models_registry.200.json`
  - `get_api_v1_workflow_plan.200.json`
  - `get_api_v1_integration_status.200.json`
- **1 negative request-validation control (`HTTP 422`, `OBSERVED_RUNTIME_NEGATIVE_VALIDATION`):**
  - `post_api_v1_workflow_evaluate.extra_forbidden.422.json`

## Provenance and segregation policy

- Every fixture records exact `method`, `path`, `http_status`, `endpoint_id`, `runtime_subject`, `verification_environment`, historical CP01 + R4 provenance, and `payload_sha256` integrity hash.
- These fixtures represent **exact observed TestClient behavior** in an isolated Python 3.11.2 supplementary environment (`dependency_parity_with_target_requirements=false`). They are **not** exhaustive response specifications or proof of deployed server reachability.
- No positive pre-planting, monitoring, disease/camera, irrigation, or pump/vent simulation mutation fixture is fabricated or promoted here.
- Future proposed mock fixtures (`PROPOSED_MOCK_ONLY`) are strictly segregated from `fixtures/current/` and are not implemented in CP01-R4. A4 static fixtures were not copied or relabeled as P2 fixtures.
