# P2 Flutter Integration — CP01 Development Checkpoint

**Checkpoint:** CP01 — source truth, backend contract census, A4 reuse and compatibility review, safe runtime/OpenAPI probe.  
**Status:** `IN_PROGRESS / REVIEW_REQUIRED`  
**Backend base (pinned):** `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`  
**A4 read-only final ref:** `40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9`  
**Candidate parent recorded by A4:** `884d0ad769297132d64eda3f93afd378e87b37f2`  
**Lane / project acceptance:** `false / false`  
**R1 publication:** blocked locally; see `STATUS.md` for authenticated target readback and branch-scope reason.

This directory is the independently reviewable P2 record. It is not a Flutter handoff or release. Source truth is deliberately fixed to the backend base above; Central is not followed. A4 files and evidence were reviewed read-only and were not merged, cherry-picked, or rerun as a campaign.

## Scope and boundary

CP01 inventories the backend interface and source contracts, assesses what may be reused from A4, records journeys/rules/models and current-vs-future gaps, and documents the safe import/OpenAPI check. The backend remains authoritative for scientific reasoning, model inference, authorization, rankings, operational decisions, persisted state, and physical/alert truth. A future Flutter client is a presentation and intent-capture surface; it must not duplicate these decisions.

No replacement Flutter application or G01–G06/shared capability is implemented here. No shared backend/API/auth/database/test/dependency, historical A1–A7, other lane, or external Flutter source is modified by these checkpoint artifacts.

## Evidence posture

Use only these exact classifications: `IMPLEMENTED_VERIFIED`, `IMPLEMENTED_NOT_VERIFIED`, `SIMULATION_ONLY`, `PROPOSED_MOCK_ONLY`, `BLOCKED`, `NOT_APPLICABLE`.

`IMPLEMENTED_VERIFIED` is reserved for the narrow checks actually exercised and listed in `evidence/CP01-runtime-verification.md`; it does not mean production, Flutter, hardware, scientific, or end-to-end verification. Static source/OpenAPI inventory is not runtime verification. The temporary runtime used Python 3.11.2 and a dependency set different from the repository's target environment; it was an in-process ASGI TestClient, not a live server or network deployment. The complete `app.openapi()` JSON is now included at `contracts/openapi-current.json` (106,799 bytes; SHA-256 `8c86923bf41a9c2d5d220ca948dafe1fb1dc46c963aa5a8faeda5089df431cf8`).

No unsafe write, delete, reset, reload, override, transition, simulator mutation, actuator, broker, notification, or device route was called. The tested POST was a deliberately malformed `WorkflowRequest` rejected by validation before its handler. No public JWT/login lifecycle, general role system, tenant guarantee, pagination, WebSocket, or live hardware endpoint is established. Internal trusted-adapter protection is not public authentication.

## Contents

- `STATUS.md` and `STATUS.json` — checkpoint state, scope, classifications, actual R1 remote readback, and publication blocker.
- `HANDOFF_MANIFEST.json` — canonical filename mappings, scope, provenance, and acceptance boundary.
- `CHANGELOG.md` — CP01/R1 additions and publication status.
- `RECOVERY.md` — continuation instructions and safe retry boundaries.
- `SOURCE_PROVENANCE.json` — canonical copy of pinned source/A4 provenance.
- `manifests/artifact-manifest.json` — files and the claims they support.
- `manifests/source-manifest.json` — pinned sources and provenance.
- `manifests/contract-manifest.json` — OpenAPI/runtime census and schema inventory.
- `contracts/endpoint-inventory.json` — method/path inventory and operational boundary labels.
- `contracts/openapi-availability.md` — extraction method, environment, counts, limitations.
- `contracts/openapi-current.json` — complete raw JSON returned by pinned-source `app.openapi()`, copied to P2 and hash-recorded.
- `contracts/error-contract.md` — observed validation behavior and source-level error notes.
- `contracts/schema-snapshots.json` — focused, source-backed current request/model contract snapshots; not a replacement for the complete generated OpenAPI document.
- `contracts/fixtures/README.md` and `fixtures/current/README.md` — no current P2 fixtures; fixture provenance and non-fabrication policy.
- `schemas/current/` — 22 component-schema JSON objects extracted from the complete pinned-source OpenAPI; `schema-manifest.json` maps each to its OpenAPI pointer.
- `evidence/cp01/` — raw sanitized TestClient extraction, request evidence, remote precondition, recovery hashes, and publication blocker.
- `compatibility/A4-reuse-and-compatibility.md` — A4 verification record and reuse limits.
- `journeys/journey-rule-model-applicability.md` — six journey plans, rule/model applicability, and safety boundaries.
- `gaps/current-future-gap-matrix.md` — current, future, and blocked interface boundaries.
- `evidence/CP01-runtime-verification.md` and `evidence/CP01-evidence.json` — safe probe details and exact outcomes.

## Current checkpoint result

- Pinned-source route census: 57 method/path registrations, including hidden legacy `GET /health`; A4's 57 route entries match exactly. The 56 schema-visible operations across 48 paths match the generated OpenAPI set exactly.
- OpenAPI generated from the imported pinned app: 3.1.0, API 1.2.4, 48 paths, 56 operations, 22 component schemas.
- Safe runtime probe: 8 read-only GET requests returned HTTP 200; 1 negative workflow validation probe returned HTTP 422 with no cycle readings buffered.
- A4 strict execution record: 35 passed, 0 failed, 0 skipped. This is A4 evidence, not Flutter runtime/interoperability acceptance. A4 Flutter package status is `STATIC_INVENTORY_ONLY`.
- Current evidence does not establish production dependency parity, a public authentication contract, deployed API reachability, Flutter interoperability, model release readiness, commissioned hardware, or lane/project acceptance.

## Review instruction

Reviewers should start with `STATUS.md`, then the source and artifact manifests, endpoint inventory, compatibility report, journey/rule/model applicability, gap matrix, and runtime evidence. Keep `lane_accepted=false` and `project_accepted=false` until separately authorized acceptance criteria are satisfied. Do not interpret a mock/example, simulation record, candidate crop, requested action, or catalog entry as real inference, physical state, eligibility, or authorization.
