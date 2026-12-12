# P2 CP03 final Flutter-team handoff package — NOT ACCEPTED

Checkpoint `P2_CP03_FINAL_TEAM_HANDOFF`. Subject / entry anchor: `c8b497cc62f2949009dda33016fab433e2c6d77b` (tree `dc0941de09cac7f5a9473318f84e1e698b97c6ad`, parent `5c46450ba0bf8eeb2be87c9fb216b6837c97928c`). Pinned backend base `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` (tree `2857740bc8733b6db5336f855138c854a476c451`).

Local development snapshot on `arena/39c0fe61-agrisence`; nothing committed, pushed, published to `refs/heads/parallel/p2-flutter-handoff`, merged or released. Every earlier checkpoint (CP01, CP01-R4, CP02A, CP02B, R1A, R1B, R2, R2A, R2B, R3) keeps its own historical evidence, unrewritten; R3's qualified guide is preserved byte-for-byte at `evidence/cp03/superseded/r3-guide.md` and its R3 structural controls are re-pointed at that archive (see §"Historical compatibility").

CP03 is consolidation, not construction. The API surface, architecture, design system, screen contracts, fixtures, mock, journeys, schemas and integration documents all already existed and were not rebuilt. What CP03 adds is the artifact a real Flutter team can work from without this chat: one standalone implementation-and-integration guide, one mandatory delivery checklist, one machine-readable contract manifest, one validator with twelve isolated semantic negative controls, and the evidence that the resulting package is exactly the entry package plus these additions.

## The delivery

| Artifact | What it is | Size |
|---|---|---|
| `FLUTTER_TEAM_IMPLEMENTATION_AND_INTEGRATION_GUIDE.md` | the standalone team guide: A product, B setup from zero, C design system, D 40 screen contracts, E API integration, F mock-first development, G 17 ordered milestones, H mandatory handover, I remaining gaps, plus an Arabic RTL quick start, an English glossary, a document map and a command reference | 2,782 lines / 208,389 bytes, 40 screen blocks, 17 milestones, 18 unresolved bindings, 11 wire codes, 2,265 Arabic characters, no placeholder residue |
| `TEAM_DELIVERY_CHECKLIST.md` | the acceptance gate the team must satisfy before claiming delivery: 15 sections, 64 open checkbox items, an owner review procedure, rejection criteria, an ambiguity-reporting procedure and sign-off tables | 189 lines / 10 KB |
| `CONTRACT_MANIFEST.json` + `manifests/contract-manifest.json` | the machine-readable contract surface: 23 Flutter-consumable current routes, 32 excluded by class, 27 proposed contracts (mock-only), 22 current OpenAPI schemas, 9 observed fixtures, 112 field bindings of which 18 are unresolved and fail closed, 0 production approvals | sidecar + root mirror, byte-identical, `--check` clean |
| `conformance/validate_cp03.py` | 25 controls and 12 isolated semantic negative controls, verdict `CP03_QUALIFIED`, exit codes 0/1/2, `--json`, `--verbose` | 25 of 25 controls, 12 of 12 negative controls |
| `conformance/test_cp03.py` | pytest wrapper: the full control set, all twelve negative controls with their exact expected failure code, the CLI exit contract, the manifest mirror, and the guide's required surface | 6 tests |
| `evidence/cp03/` | entry verification, guide completeness, the validator report, the three test logs, the transfer inventory against `c8b497cc…` (16 added entries, 10 modified, 0 deleted, 581 entry files carried over), the supersession record for the R3 guide and the checkpoint report with the failure ledger | 597 package artifacts (bytes in `manifests/artifact-manifest.json`) |

## Measured state

| Measure | R3 package | This package |
|---|---|---|
| standalone team guide | none (R3 was a chapter set inside an internal document) | 2,782 lines covering A–I, usable with no access to any chat or evidence directory |
| screen implementation contracts | 40 in `design/screen-contracts.json`, not written out per screen | 40 written out, each with 14 labelled fields (purpose, journeys and proposed route, entry conditions, role and scope, inputs and validation, data sources, required components, user actions, response-to-view mapping, nine named failure states, accessibility and localization, negative acceptance tests, definition of done, safety invariants) |
| ordered implementation plan | none | 17 milestones, each with inputs, build, artifacts, definition of done, positive tests, negative tests and blocking conditions |
| mandatory delivery checklist | none | 15 sections, 64 items, rejection criteria, sign-off |
| contract manifest | none | sidecar + root mirror, `--check` verified |
| CP03 controls | 0 | 25 of 25 |
| CP03 isolated semantic negative controls | 0 | 12 of 12 |
| CP03 verdict | — | `CP03_QUALIFIED` |
| focused pytest (R2 + R2A + R2B + R3 + CP03) | 56 passed | 68 passed, 0 failed |
| R2B journey runner | 208 steps, 0 failing | 208 steps, 0 failing (unchanged) |
| sample client, all journeys | 6 journeys, 0 failed | 6 journeys, 0 failed (unchanged) |
| current routes reconciled | 57 | 57, 23 consumable by the application, 32 excluded, 0 production-eligible |
| proposed contracts | 27 mock-only | 27 mock-only, unchanged |
| OpenAPI pin | `8c86923b…` | unchanged |
| observed fixtures | 9 | unchanged |
| unresolved fail-closed bindings | 18 | 18, each published with its missing evidence, unavailable UI and reopen condition |

`lane_accepted=false`, `project_accepted=false`, `external_team_released=false`, `merge_performed=false`, `production_eligible_route_count=0`, `production_approved=false`, `flutter_build_performed=false`.

NEXT_ACTION=NONE_PENDING_CENTRAL_REVIEW_OF_CP03

## What CP03 adds and what it deliberately does not

- **Adds** the guide (A–I), the checklist, the contract manifest pair, the CP03 validator and its pytest wrapper, the CP03 evidence set, the R3-guide supersession record, refreshed `STATUS`/`README`/`CHANGELOG`/`RECOVERY`/`HANDOFF_MANIFEST`, and a regenerated artifact manifest and transfer inventory against `c8b497cc…`.
- **Does not add** a Flutter application, a Dart toolchain run, an APK, a build log, a staging execution, a deployment, a production approval, a contract freeze, a lane acceptance, a CP04 acceptance or any change to the shared backend source. There is no Dart or Flutter SDK in this environment, and the guide says so in the same sentence it presents its Dart snippets.
- **Does not rebuild** the API inventory, the architecture documents, the design system, the screen contracts, the schemas, the fixtures, the mock, the journeys or the integration documents. CP03 reads them and consolidates them; where CP03 corrects a document it is because the document was wrong, and the correction is listed below.
- **Does not weaken** any safety control. The two documentation corrections in this checkpoint make the package *more* restrictive (telemetry ingest removed from the application's surface, a mislabelled read corrected), never less.

## Corrections made in CP03

- `integration/CURRENT_API_CONSUMER_INDEX.md` §2 carried "25 (17 read, 8 mutation)" arithmetic that double-counted the route inventory; the corrected split is **18 reads + 7 mutations = 25 inventory-eligible**, of which the two telemetry-ingest mutations (`ep_v1_readings_post`, `ep_v1_readings_batch_post`) are **not** application authority, leaving **23 Flutter-consumable routes (18 reads + 5 mutations)**. New §2.1 states the boundary and why a client that can write readings can forge the data the product displays.
- `ep_v1_models_crops_get` was labelled a mutation in that table. The pinned source is `@app.get("/api/v1/models/crops")` (`api/app.py:585`), the inventory records `READ_ONLY_IDEMPOTENT`, and the row is now `read-only`. No route's production eligibility changed (`0/57`).
- The guide's own earlier drafts cited `G02-VENT-STATUS-V1`, which no contract index declares. The milestone input list now cites only declared contracts (`G02-PUMP-INTENT-V1`, `G02-PUMP-STOP-V1`, `G02-VENT-INTENT-V1`).
- Nothing else in the contract, schema, fixture, mock, journey or design surface was edited. The nine observed fixtures and the 22 current OpenAPI schemas are byte-identical to the entry commit.

## Historical compatibility

The CP02B-R3 validator qualified the R3 package *including its guide's chapter structure and its artifact manifest identity*. CP03 legitimately replaces both. Rather than delete historical assertions or quietly relax them, CP03:

1. preserves the R3 guide byte-for-byte at `evidence/cp03/superseded/r3-guide.md` (`sha256 40370e96…`, 340 lines) and records it in `evidence/cp03/superseded-guides.json` with its source commit `c8b497cc…`;
2. adds a declared-supersession branch to `conformance/validate_cp02b_r3.py` that activates only when `manifests/contract-manifest.json` names a declared daughter checkpoint **and** the preservation record verifies; the R3 chapter and checkpoint-identity controls then run against the preserved archive instead of the replaced live document;
3. keeps every R3 semantic control (references, separation, production flags, unresolved bindings, windows, camera versus inference, unknowns and units, retry policy, consumer-index reconciliation, environment, Dart honesty, OpenAPI pin) running against the live package, unchanged and unweakened;
4. keeps the live artifact manifest under full path-set and hash verification — CP03 staleness is fixed by regenerating the manifest, never by exempting files.

The six R3 pytest tests and all twelve R3 negative controls still pass against the CP03 package.

## Verification

```bash
python3 conformance/validate_cp03.py                    # 25 controls + 12 negative controls -> CP03_QUALIFIED
python3 conformance/validate_cp03.py --json evidence/cp03/qualification.json
python3 conformance/build_contract_manifest.py --check  # sidecar, mirror and mirror hash
python3 conformance/package_cp03.py --check             # transfer inventory + artifact manifest
python3 -m pytest -q conformance/test_cp02b_r2.py conformance/test_cp02b_r2a.py \
    conformance/test_cp02b_r2b.py conformance/test_cp02b_r3.py conformance/test_cp03.py
python3 conformance/journey_runner_cp02b_r2b.py
python3 conformance/sample_contract_client.py --profile mock --journey all
```

Environment note: `jsonschema` 4.25.1 with `rfc3339-validator` and `pytest` 8.4.2 are required. A fresh virtualenv without `rfc3339-validator` makes the mock abort with `KeyError: 'date-time'` inside `jsonschema` the first time it validates a timestamped response, which surfaces as `RemoteDisconnected` in the HTTP tests. This is an environment dependency, not a package defect, and it is recorded in `RECOVERY.md`.
