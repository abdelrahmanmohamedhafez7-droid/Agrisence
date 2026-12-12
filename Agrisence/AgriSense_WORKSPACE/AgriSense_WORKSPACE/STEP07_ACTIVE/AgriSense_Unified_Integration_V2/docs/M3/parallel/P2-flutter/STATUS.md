# P2 CP01 Status

**As of:** 2026-12-12 UTC  
**State:** `IN_PROGRESS / BLOCKED_WITH_ACTUAL_EVIDENCE` — CP01 evidence is locally validated; durable publication is not complete from this fixed branch allocation.  
**Pinned backend base:** `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`  
**A4 final ref:** `40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9` (read-only)  
**Lane accepted:** `false`  
**Project accepted:** `false`

## Summary of work completed

1. Pinned source identity and selected backend contract/config/model/hardware evidence were reviewed at the exact base above.
2. A method/path inventory was reconciled against the imported application and generated OpenAPI. OpenAPI reports version 3.1.0, 48 paths, 56 operations, and 22 component schemas. The 57 source route registrations reconcile as 56 OpenAPI-visible operations plus one legacy hidden `GET /health` route; all visible method/path pairs match exactly.
3. A4 Flutter package, inventories, compatibility documents, and artifact manifest were inspected at the fixed final ref. Its 76 manifest-listed artifacts matched declared sizes and SHA-256 values; 70 JSON artifacts parsed. A4's strict execution record is 35 passed, 0 failed, 0 skipped. The Flutter package remains `STATIC_INVENTORY_ONLY`.
4. A safe isolated in-process TestClient probe returned 200 for 8 read-only GETs. One negative POST carrying an extra forbidden `WorkflowRequest` property returned 422 at validation and left the climate buffer unchanged (0 before, 0 after).
5. Journey, rule, model, sensor, hardware, current/future, and safety constraints are documented in the linked CP01 artifacts.
6. The complete raw OpenAPI JSON was copied to `contracts/openapi-current.json` (106,799 bytes; SHA-256 `8c86923bf41a9c2d5d220ca948dafe1fb1dc46c963aa5a8faeda5089df431cf8`). The temporary SQLite database and extraction-run JSON remain in `/tmp`.
7. R1 preserved a 17-file pre-edit recovery copy and reverified the prior 16/16 artifact-manifest entries. Canonical status/handoff and evidence records were added under the same P2 root; no shared source, commit, or remote write was made.
8. Post-addition local audit passed: all 56 package files were inventoried, all 37 JSON files parsed, all 55 non-self artifact-manifest entries matched current bytes/SHA-256, all 15 pinned-source blob IDs matched, all 76 A4 manifest artifacts and 70 A4 JSON files validated, all 22 component extracts matched the raw OpenAPI objects, and the 56-visible/1-hidden route reconciliation and A4 57/57 route-set match passed. Existing isolated TestClient evidence was validated, not rerun.

## Classification summary

- Observed read-only GET routes in this isolated ASGI check: `IMPLEMENTED_VERIFIED` **for the exact request, temporary environment, and returned status only**.
- The single negative request-validation case: `IMPLEMENTED_VERIFIED` **for that exact schema rejection only**.
- Backend route contracts and schemas not exercised end-to-end from Flutter: `IMPLEMENTED_NOT_VERIFIED`.
- Persistent pump/vent simulation lifecycle behavior: `SIMULATION_ONLY`; CP01 did not execute mutations.
- Future Flutter presentation/integration behavior: `PROPOSED_MOCK_ONLY` where illustrated in A4, otherwise `BLOCKED` pending separate implementation and acceptance.
- Hardware actuation / commissioned telemetry: `BLOCKED` (disabled/uncommissioned at source and inventory status).
- Rules/features not appropriate to a journey (e.g. Rule 3 ventilation in open field): `NOT_APPLICABLE`.

These labels are scoped; they do not turn the overall lane or project into accepted work.

## Not done / unresolved

- No Flutter source was built, run, imported, or changed. No Dart runtime, generated client, device/browser check, or client/backend interoperability test was executed.
- No live HTTP server was started; no production deployment, CORS, authentication, TLS, broker, notification, or device transport was tested.
- The temporary Python 3.11.2 environment and dependency versions differ from the project's declared runtime target; installed NumPy, Torch, and Uvicorn were absent. Climate/disease model inference was not loaded in the safe CP01 probe.
- Static handler-level HTTP error inspection is not an exhaustive route/error guarantee. Error-code reconciliation remains a review item.
- A4's broader 61-route interface inventory and 57-endpoint Flutter inventory have different counting scopes; the latter was compared with pinned source routes. Workflow routes must include the router mount prefix `/api/v1` when comparing decorator-only paths.
- Profile catalog evidence is 20 total records, 18 enabled and two disabled/archived (`wheat`, `maize`); nine enabled profiles mark greenhouse support. These are catalog facts, not proof of trained model coverage.

## Review gates before closing CP01

- Independently verify source refs and every manifest path/hash using a non-destructive, P2-root-only procedure.
- Review the method/path census, error-code caveats, and all scoped labels; resolve any accidental presentation of a simulation or illustrative example as an operational capability.
- Confirm artifact changes remain entirely within the P2 owned root and do not overlap another owner's files.
- Authenticated readback now confirms `refs/heads/parallel/p2-flutter-handoff` exists at `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` (tree `2857740bc8733b6db5336f855138c854a476c451`, parent `a3ee12cd525292a9c8678ed53597bb0321155aba`); the remote has 30 heads. No CP01 commit or remote write has been made.
- The active local branch remains `arena/62c0e77d-agrisence` at `d62fd8313f1ff9d566c381ac1e784a943cdc9d33`, directly above the pinned base. That existing commit adds/modifies three F04 Central evidence paths outside P2; pushing this branch to the P2 target would violate the exclusive P2 changed-path boundary. No checkout, branch switch, or attempt to push this branch was performed. Publication is blocked in this allocation; a clean-base publication context is required.
- Preserve `lane_accepted=false`, `project_accepted=false`; next milestone remains CP01 review, not full Flutter handoff.
