# P2 Flutter — CP03 final team handoff package

**Checkpoint:** `P2_CP03_FINAL_TEAM_HANDOFF`
**Package version:** `0.1.0` — classification `DEVELOPMENT_INTERFACE_HANDOFF_CANDIDATE`
**Entry:** `c8b497cc62f2949009dda33016fab433e2c6d77b` (tree `dc0941de09cac7f5a9473318f84e1e698b97c6ad`, parent `5c46450ba0bf8eeb2be87c9fb216b6837c97928c`)
**Backend base (pinned):** `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` (tree `2857740bc8733b6db5336f855138c854a476c451`)
**Published branch:** `parallel/p2-flutter-handoff` — reviewed CP03 subject `4ef826f76b695527dd0322d8dae4053cc8384b33`; CP04 metadata-only acceptance follows.
**Status:** `LANE_ACCEPTED_BOUNDED` (`lane_accepted=true`, `project_accepted=false`, `external_team_released=false`, `merge_performed=false`, `production_approved=false`, `flutter_build_performed=false`)

This package is what a Flutter team gets if they never see the chat that produced it. One guide, one checklist, one contract manifest, one validator, and the evidence that nothing else moved.

## Read in this order

1. **`FLUTTER_TEAM_IMPLEMENTATION_AND_INTEGRATION_GUIDE.md`** — the whole job, 2,782 lines: A the product and its six journeys, B standing up a project from zero, C the design system and bilingual rules, D the 40 screen contracts, E which API routes you may call and how failures must look, F mock-first development, G the 17-milestone plan, H what "delivered" means, I what is genuinely undecided.
2. **`TEAM_DELIVERY_CHECKLIST.md`** — the gate. 15 sections, 64 items, rejection criteria, owner review procedure, sign-off tables. If the checklist is not signed, nothing is delivered.
3. **`CONTRACT_MANIFEST.json`** (mirror of `manifests/contract-manifest.json`) — the machine-readable boundary: 23 consumable current routes, 32 excluded by class, 27 proposed contracts (mock-only), 22 current OpenAPI schemas, 9 observed fixtures, 112 field bindings of which 18 fail closed, 0 production approvals.

## Verify in one command

```bash
python3 conformance/validate_cp03.py
```

Requires `jsonschema` 4.25.1 (`with rfc3339-validator`) and `pytest` 8.4.2; a bare `python3` without them cannot run the validator, and the mock aborts on its first timestamped response. `CP03_QUALIFIED` means 25 controls and 12 isolated semantic negative controls passed against the shipped corpus. `python3 -m pytest conformance/test_cp03.py -q` drives the same validator through its CLI (6 tests).

## What is in the package

| Path | Contents |
|---|---|
| `FLUTTER_TEAM_IMPLEMENTATION_AND_INTEGRATION_GUIDE.md` | the standalone team guide, sections A–I plus three appendices |
| `TEAM_DELIVERY_CHECKLIST.md` | the mandatory delivery gate |
| `CONTRACT_MANIFEST.json`, `manifests/contract-manifest.json` | contract manifest mirror + authoritative sidecar |
| `manifests/artifact-manifest.json` | integrity record for every file in the package |
| `conformance/` | the validators and their pytest wrappers, the contract-manifest generator, the packaging tool, the journey runner, the sample client, the example exporter |
| `contracts/` | `endpoint-inventory.json` (57 routes), `openapi-current.json` (pinned), `proposed/contract-index.json` (27), `SCREEN_FIELD_BINDING_MATRIX.json` (112 bindings, 18 unresolved) |
| `design/` | screen contracts (40 screens, 9 states each), journey–screen map, design tokens with 28 contrast pairs, localization contract (47 ARB keys) |
| `schemas/current` (22 + manifest), `schemas/proposed` (128 + manifest) | OpenAPI component schemas and proposed contract schemas |
| `fixtures/current` (9), `fixtures/proposed` (263) | observed runtime payloads and synthetic contract fixtures |
| `mock/` | `server.py` 3.0.0, `scenarios.json`, `SCENARIO_MATRIX.md`, the scenario surfaces |
| `integration/` | adapter contract, executed sequences, current-API consumer index, error and retry policy, environment configuration |
| `journeys/`, `screens/`, `gaps/`, `architecture/`, `compatibility/` | journey specs, screen family documents, gap registers, architecture, version compatibility |
| `evidence/` | every checkpoint's evidence, including this one; `evidence/cp03/` holds entry verification, guide completeness, the validator report, the test log, the transfer inventory and the CP03 report |

## What this package is not

- Not an implemented application: no Dart or Flutter toolchain was run, no APK exists, and no build is claimed. The Dart in the guide and in `integration/FLUTTER_ADAPTER_CONTRACT.md` is illustrative and labelled not compiled.
- Not production-approved: `0` of 57 routes are production-eligible, all `production_approved` flags are `false`, and all 27 proposed contracts are `PROPOSED_MOCK_ONLY`.
- Bounded lane acceptance applies only to this development interface package. Project acceptance, external release, merge and production approval remain `false`. See `CP04_ACCEPTANCE.json` and `CENTRAL_REVIEW_PACKET.md`.
- Not a substitute for the owner's approval on shared-contract changes, and not a licence to ingest farmer telemetry from the client.
