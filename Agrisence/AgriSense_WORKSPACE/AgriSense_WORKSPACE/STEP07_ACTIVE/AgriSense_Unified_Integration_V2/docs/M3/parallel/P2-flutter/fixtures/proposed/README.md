# Proposed synthetic fixtures (CP02B-R1B)

Checkpoint `P2_CP02B_R1B_PROPOSED_SCHEMA_PACKAGE`. Scope `PROPOSED_MOCK_ONLY_SYNTHETIC`; classification `PROPOSED_MOCK_ONLY`; `production_approved=false`; `actual_backend_implementation_claim=false`; `runtime_observed=false`.

263 synthetic fixtures for the 27 proposed contracts. None of them was captured from a running backend and none may be presented as an observed response. Observed fixtures remain exclusively under `../current/`.

File name: `<CONTRACT_ID>__<variant>__<scenario>.json`. Variants are `success`, `pending`, `failure` and `unavailable`. Each file records the contract, the variant, the scenario, the applicable screen, the mock path, the expected status, the scope, the schema references used for delegated validation, the request, the response and a content hash.

A fixture with `request_validation=INTENTIONALLY_INVALID` must fail its request schema; every other request must validate. Every response body must validate against the schema named in `schema_refs.response`.

`fixture-manifest.json` lists every fixture with its content hash, file size and file SHA-256.
