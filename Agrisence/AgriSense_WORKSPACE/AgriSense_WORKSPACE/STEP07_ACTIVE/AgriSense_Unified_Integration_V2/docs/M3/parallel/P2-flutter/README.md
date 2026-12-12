# P2 Flutter Integration — CP01-R4 Contract Qualification Checkpoint

**Checkpoint:** `P2_CP01_R4_CONTRACT_QUALIFICATION` — recovery entry verification, reproducible runtime probe, complete 57-route contract census, current runtime fixtures, and focused conformance suite.  
**Published CP01 entry:** `89832b6a0c685fc0198ac3f81f751c877b470bd2` on `refs/heads/parallel/p2-flutter-handoff`  
**Backend base (pinned):** `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` (tree `2857740bc8733b6db5336f855138c854a476c451`)  
**A4 read-only final ref:** `40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9`  
**Status:** `VALIDATED_LOCAL_CHECKPOINT_PATCH_READY` (`lane_accepted=false`, `project_accepted=false`)

Independent P2 Central recovered all 56 original CP01 files byte-for-byte and published `89832b6a0c685fc0198ac3f81f751c877b470bd2` to `refs/heads/parallel/p2-flutter-handoff`, resolving the historical R1 blocker. This CP01-R4 qualification preserves all original CP01 raw evidence (`evidence/cp01/*`, `evidence/CP01-evidence.json`, `evidence/CP01-runtime-verification.md`, `contracts/openapi-current.json`, `schemas/current/*`) unchanged and closes GAP-01 through GAP-05 without starting CP02.

## Scope and safety boundary

The backend remains authoritative for scientific rules (R1–R5), model inference, rankings, authorization, persisted state, and operational decisions. Flutter is a presentation and intent-capture client. No shared backend/API/auth/database/test file, A4 file, or other lane file is modified. No pre-plant actuation, open-field ventilation, client-side rule logic, direct Flutter MQTT/DB access, or synthetic live success is introduced.

## Contents added/updated in CP01-R4

- `conformance/cp01_runtime_probe.py` & `conformance/CP01_RUNTIME_REPRODUCTION.md` — durable isolated ASGI/TestClient probe reproducing the 8 safe GET (`200`) and 1 negative `POST` (`422`) checks and OpenAPI reconciliation (`48` paths, `56` operations, `22` schemas, `57` registered routes).
- `conformance/validate_cp01_r4.py` & `conformance/test_cp01_r4_conformance.py` — positive package integrity checks and 4 isolated negative controls.
- `contracts/endpoint-inventory.json` — complete source-grounded census of all 57 registered method/path pairs (`56` visible + `1` hidden `GET /health`), distinguishing `OBSERVED_RUNTIME_RESPONSE` vs `SOURCE_DERIVED_RESPONSE`, parameters, source status codes, `_trusted_adapter` 403 auth, scope partitions, UI eligibility, side effects, idempotency, and journey mapping.
- `fixtures/current/` — 9 verified runtime fixtures (`8` read-only GETs + `1` negative 422 workflow control) plus `fixture-manifest.json`, preserving CP01 + R4 provenance and canonical payload hashes.
- `evidence/cp01-r4/` — fresh reproducible probe output, OpenAPI comparison, remote readback, conformance results, and `transfer-inventory.json`.
- Updated coordination records: `STATUS.md`, `STATUS.json`, `README.md`, `CHANGELOG.md`, `RECOVERY.md`, `HANDOFF_MANIFEST.json`, `manifests/contract-manifest.json`, and `manifests/artifact-manifest.json`.

## Next action

`INDEPENDENT_P2_CENTRAL_CP01_FINAL_REVIEW` — apply the Arena Diff patch onto `89832b6a0c685fc0198ac3f81f751c877b470bd2` (`refs/heads/parallel/p2-flutter-handoff`) using `evidence/cp01-r4/transfer-inventory.json`. Do not begin CP02 until Central completes final review.
