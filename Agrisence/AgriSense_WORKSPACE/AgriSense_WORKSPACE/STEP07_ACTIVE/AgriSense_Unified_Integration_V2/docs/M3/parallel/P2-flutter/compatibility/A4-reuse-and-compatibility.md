# A4 Reuse and Compatibility Review (Read-Only)

## Source and status

- Reviewed A4 final ref: `40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9`.
- Its candidate commit `884d0ad769297132d64eda3f93afd378e87b37f2` is the parent of that final ref.
- A4 Flutter package version: `0.1.0-a4.draft`.
- A4 package status: `STATIC_INVENTORY_ONLY`.
- A4 strict execution record: **35 passed, 0 failed, 0 skipped**. This result applies to that recorded A4 campaign; it is not an A4 Flutter runtime, generated-client, deployed-backend, or interoperability acceptance.
- A4 route inventory: **57 endpoints**, marked `IMPLEMENTED_AT_R12`; a broader A4 interface inventory reports **61 routes** and has a different counting scope.
- A4 manifest: 76 listed files; all declared sizes and SHA-256 values matched during read-only review. 70 JSON files parsed: 14 schemas, 13 positive fixtures, 25 negative fixtures, 3 documented-failure fixtures, 11 response mocks, plus 4 other JSON artifacts.

No A4 ref was changed, merged, cherry-picked, or rerun. A4 files are not copied into the P2 deliverable. No external Flutter source was modified.

## Route compatibility against pinned backend

A4's 57 method/path inventory was compared with 57 route registrations expanded from the pinned app and included workflow router at `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`. The method/path sets match exactly. The apparent discrepancy in an intermediate decorator-only workflow extraction came from omitting `include_router`'s `/api/v1` prefix; the pinned runtime routes are:

- `/api/v1/workflow/evaluate`
- `/api/v1/workflow/monitor`

The temporary in-process import generated 56 OpenAPI method/path operations at 48 paths. The 57 runtime registrations comprise those 56 schema-visible methods plus the legacy disease liveness `GET /health` (`include_in_schema=false`). Every schema-visible route matches OpenAPI. A4's 57 inventory entries match the 57 runtime source method/path routes, including this hidden liveness path. The durable P2 inventory identifies the hidden route separately in `../contracts/endpoint-inventory.json`.

This is a static source/inventory compatibility result plus an import-time OpenAPI census. It does **not** establish that an A4-generated client, Flutter/Dart request serializer, runtime repository, or A4 mock behaves against this server.

## Safe reuse decisions

| A4 material | CP01 disposition | Reason / conditions |
|---|---|---|
| Route inventory, endpoint identifiers, source links | Reuse as a review checklist only (`IMPLEMENTED_NOT_VERIFIED`) | Reconcile each item with the pinned P2 inventory and mounted router prefix; route tags in A4 do not grant safe farmer-facing use. |
| Static API/request/response schemas | Candidate reference only (`IMPLEMENTED_NOT_VERIFIED`) | Compare against current pinned OpenAPI and source. OpenAPI responses are mostly generic objects and do not freeze every runtime status or error. No schema has been promoted to an accepted client contract in CP01. |
| Positive/negative fixtures and response mocks | Do not adopt as P2 evidence | A4 artifacts are static and versioned to A4's own review. Their hashes and parsed JSON establish artifact integrity/syntax, not that payloads are current, safe, authoritative, or runtime-verified against the pinned backend. |
| View-model / repository assumptions about auth, tenant, session, persistence, retries, notifications, pagination, or live channels | Reject unless separately specified and proven | The pinned backend does not establish a public JWT/login lifecycle, general role/tenant guarantee, pagination, WebSocket, or live notification/hardware endpoints. Never retrofit these assumptions from mocks. |
| Rule/model outputs and agronomic copy | Reuse only as non-authoritative presentation candidates after domain review | Backend remains the owner of scientific reasoning and decisions. Rule 5 is optional, bounded guidance; disease models are not certified. Do not duplicate thresholds, rankings, or model logic in Flutter. |
| Simulation lifecycle concepts | Keep behind clearly non-operational/internal review gates | Pump/vent simulation and overrides must not be presented as real device control, a farmer action, or physical confirmation. No simulator mutations were executed in CP01. |

## Compatibility hazards and required guardrails

1. **Pinned backend is the only contract baseline for this lane.** Do not follow Central or silently substitute a newer backend/A4 snapshot.
2. **No public auth design may be inferred.** A trusted internal adapter token is not an end-user login/JWT lifecycle. `farm` and `plot` often partition in-memory or persisted scope; they do not prove identity, membership, or tenant isolation.
3. **Route existence is not product eligibility.** Model registry, crop catalog, and workflow coverage are distinct. Catalog: 20 profiles, 18 enabled, two archived/disabled (`wheat`, `maize`); nine enabled support greenhouse. Climate models are enabled only for tomato and cucumber.
4. **No fabricated sensor conversion.** One indoor BME280 does not provide simultaneous outdoor observations. BH1750 lux is not `Iglob` or verified PPFD. A flow sensor requires actual calibration; float switches do not yield a tank percentage. Missing or undocumented units remain unavailable.
5. **Journey boundaries remain visible.** Pre-planting does not actuate. Open-field monitoring does not expose greenhouse ventilation. Rule 3 and Rule 4 are independent where applicable. Rule 5 remains optional/bounded. Window A and B are separate.
6. **Requested operation is not physical truth.** Simulation status and a commanded vent position never imply a pump ran, water was delivered, a window moved, or an alert was sent.
7. **No campaign inheritance.** A4's 35/0/0 strict record and manifest verification do not satisfy P2 lane acceptance.

## P2 acceptance gaps after A4 review

- No Dart/Flutter SDK or runtime was invoked; no `pub get`, analyzer, widget/integration test, app execution, platform build, or network call from a Flutter client.
- No public server/auth contract, production OpenAPI publication, successful end-to-end workflow, image model request, or error/timeout/retry behavior was validated.
- No API client type generation or A4 fixture replay was performed.
- No A4 campaign was rerun. No artifacts were imported as P2 fixtures, schemas, or evidence.

**Conclusion:** A4 is useful as a static inventory and review aid, not a reusable accepted integration. P2 remains `IMPLEMENTED_NOT_VERIFIED` for client/backend compatibility; future Flutter behavior is `PROPOSED_MOCK_ONLY` only where an explicitly identified mock is used and otherwise `BLOCKED` until separate implementation and testing. `lane_accepted=false`, `project_accepted=false`.
ock is used and otherwise `BLOCKED` until separate implementation and testing. `lane_accepted=false`, `project_accepted=false`.
