# Proposed mock-only schemas (CP02B-R1B)

Checkpoint `P2_CP02B_R1B_PROPOSED_SCHEMA_PACKAGE`. Classification `PROPOSED_MOCK_ONLY`; `production_approved=false`; `actual_backend_implementation_claim=false`; `runtime_verified=false`.

This directory holds 128 JSON Schema 2020-12 documents: 14 shared schemas under `common/` and 114 contract schemas under `<CONTRACT_ID>/` (`request` or `no-body`, `success`, `pending` for asynchronous contracts, `failure`, `unavailable`).

These schemas describe proposed shapes for review. They are not extracted from the pinned backend, they do not extend `schemas/current/`, and they are not an OpenAPI document. Every `$id` is a URN under `urn:agrisense:p2:proposed` and every `$ref` resolves inside this package through a local registry, so validation is fully offline.

`schema-manifest.json` lists every file with its `$id`. `../current/` remains the only description of the pinned backend.
