# P2 Contract Fixtures Policy (CP01-R4)

Reusable verified runtime fixtures for CP01-R4 live under `../../fixtures/current/` (9 verified runtime observations: 8 read-only `GET` `HTTP 200` fixtures and 1 negative `POST /api/v1/workflow/evaluate` `HTTP 422` `extra_forbidden` validation fixture, indexed by `../../fixtures/current/fixture-manifest.json`).

No positive workflow, disease, model, pump, vent, hardware, authentication, or persistence fixture is fabricated or promoted in CP01-R4.

A4's static fixture files were inspected read-only during CP01 and verified for manifest size/hash and JSON syntax, but none were copied or relabeled as P2 fixtures. Future proposed mock fixtures (`PROPOSED_MOCK_ONLY`) must remain strictly segregated from verified current fixtures under `../../fixtures/current/`. Preserve unavailable/missing measurements rather than guessing conversions.
