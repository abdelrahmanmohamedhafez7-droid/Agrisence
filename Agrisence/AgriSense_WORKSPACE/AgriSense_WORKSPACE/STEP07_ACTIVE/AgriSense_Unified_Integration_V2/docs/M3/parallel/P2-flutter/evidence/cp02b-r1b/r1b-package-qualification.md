# CP02B-R1B package qualification

Checkpoint `P2_CP02B_R1B_PROPOSED_SCHEMA_PACKAGE`. Entry `82ea7df529cdcadc9f05894243866b8c24ead3f9` (tree `dd4330fa84a2d4435a60ebaf3869a6e0af14901d`, parent `fe8b222f6380639bd9d179203273b6d5aa5d47ed`). Pinned backend base `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`. Working branch `arena/9531ab45-agrisence`, local and uncommitted; nothing was published onto `refs/heads/parallel/p2-flutter-handoff`, whose head is still the entry.

This document records a local qualification. `lane_accepted=false`, `project_accepted=false`, `external_team_released=false`.

## Scope

R1B delivers a proposed mock-only contract package for the 27 proposed `G01`–`G06` contracts and qualifies it against the entry. It adds no backend route, no mock server, no Flutter code and no runtime observation. The loopback fixture-replay adapter `mock/server.py` predates R1B (CP02B partial recovery), replays only the nine observed fixtures and was not changed.

| Not done | Evidence |
|---|---|
| Backend source changed | `entry-integrity-record.json` `scope.backend_source_modified=false`; the working tree has no change outside the owned root |
| Runtime probe | `scope.runtime_probe_executed=false`; `field-resolution-report.json` `runtime_verified=false` |
| Production approval | `scope.production_exposure_approved=false`; 0 of 57 routes and 0 of 40 screens are production-eligible |
| Re-categorization of unresolved bindings | `field-resolution-report.json` `matrix_changed=false`; counts remain 9 / 0 / 1 / 5 / 61 / 36 |

## Entry evidence

`entry-integrity-record.json` and `remote-refs-snapshot.txt` were written before any package file was created.

- 120 package files at the entry; the entry artifact manifest verified 119 of 119 entries against the entry tree (bytes, SHA-256 and Git blob).
- Four historical transfer inventories re-verified against the commits they produced: 33/33 at `28b9fab…`, 36/36 at `3754cef…`, 10/10 at `fe8b222…`, 16/16 at `82ea7df…`.
- `contracts/openapi-current.json` SHA-256 `8c86923bf41a9c2d5d220ca948dafe1fb1dc46c963aa5a8faeda5089df431cf8` preserved; the nine observed fixtures are unchanged since CP01-R4.
- 28 reviewed backend files recorded by Git blob SHA-1.

**Disclosure — `working_tree_clean_at_start=false`.** The entry record reports that the working tree was not clean when it was measured. The measuring script reads `git status --porcelain` before writing anything, and it was run a second time after its `model_registry.json` path correction, when its own untracked output directory `evidence/cp02b-r1b/` already existed; that is the most likely cause. It was not independently re-measured, and the record is left exactly as written. What is independently supported: the 119 manifest entries matched the entry tree byte for byte, the R1A transfer inventory verified 16 of 16, and the working tree has no change outside the owned root.

## Package contents

| Artifact | Measured |
|---|---|
| `schemas/proposed/` | 128 schemas (14 common, 114 contract) under `urn:agrisense:p2:proposed`, plus `schema-manifest.json` and `README.md` |
| `fixtures/proposed/` | 263 synthetic fixtures (54 success, 6 pending, 149 failure, 54 unavailable), plus `fixture-manifest.json` and `README.md` |
| `contracts/proposed/contract-index.json` | 27 contracts in 6 groups, 6 asynchronous, 61 field-ownership rows |
| `contracts/SCREEN_FIELD_BINDING_MATRIX.json`, `contracts/proposed/FIELD_REQUIREMENTS.{json,md}` | 61 `FUTURE_PROPOSED` bindings owned and typed; 18 multi-candidate owners resolved |
| `evidence/cp02b-r1b/field-resolution-report.json`, `FIELD_RESOLUTION_REPORT.md` | 36 unresolved bindings classified A–F; 92 source references verified across 17 backend files |
| `evidence/cp02b-r1b/transfer-inventory.json` | 417 entries relative to the entry: 404 added, 13 modified, 0 deleted. The inventory itself and the artifact manifest are excluded, as in R1A |
| `manifests/artifact-manifest.json` | 524 artifacts: every package file except the manifest itself |

## Verification items

`conformance/validate_cp02b_r1b.py` evaluates 14 items independently. Measured with Python 3.11.2, `jsonschema` 4.25.1 and `referencing` 0.37.0.

| # | Item | What it verifies | Measured |
|---|---|---|---|
| 1 | `schema_package` | dialect, namespace, flags, manifest/file set, metaschema validity, every `$ref`, error-code mapping | 128 schemas, 530 reference resolutions, 11 error codes |
| 2 | `contract_index` | 27 contracts match the screen contracts; schema and fixture references resolve; ownership rows are consistent | 27 contracts, 6 groups, 6 asynchronous, 61 owners |
| 3 | `safety_boundaries` | control, disease, upload and pre-plant safety constants are pinned in the schemas | 15 constants, 4 control contracts |
| 4 | `segregation` | no proposed file carries an observed-runtime marker; observed fixtures are byte-identical | 263 proposed fixtures clean, 9 observed fixtures unchanged |
| 5 | `fixtures` | envelope, integrity hash, request and response schema validation, status and error-code consistency | 263 fixtures, 27 intentionally invalid requests |
| 6 | `field_ownership` | every proposed binding's pointer, type, nullability, requiredness and enum or unit is re-derived from its schema | 61 fields, 18 resolved in R1B |
| 7 | `unresolved_resolution` | the report covers exactly the unresolved bindings; each source reference matches the entry blob; outcome rules hold | 36 fields, A 4 / B 9 / C 1 / D 11 / E 4 / F 7, 92 references |
| 8 | `matrix_metadata` | matrix checkpoint, entry, R1B block and screen counts | checkpoint R1B, entry `82ea7df…`, 40 screens |
| 9 | `r1a_invariants` | the R1A validator passes unchanged | 9 / 0 / 1 / 5 / 61 / 36 |
| 10 | `current_immutability` | OpenAPI hash, 22 current schemas, 9 current fixtures, 57 routes, no production-eligible route | all preserved, 0 production-eligible |
| 11 | `docs_sync` | status, handoff, screen contracts, contract manifest, architecture reference and nine documents name the R1B checkpoint | 14 documents |
| 12 | `artifact_manifest` | the manifest lists exactly the package files with matching bytes, SHA-256 and Git blob | 524 artifacts |
| 13 | `transfer_inventory` | the inventory equals the entry-to-package delta computed from the entry tree | 417 entries |
| 14 | `entry_integrity` | entry and base identity against Git, entry tree, historical inventories re-verified from Git objects | 120 entry files (106 unchanged, 14 modified, 0 absent), 95 historical entries re-verified, 28 reviewed source files |

Result: 14 of 14 items pass.

## Negative suite

`conformance/test_cp02b_r1b.py` runs 13 isolated semantic negatives (pytest 8.4.2). Each copies the package, introduces one defect, re-derives the transfer inventory and the artifact manifest so the hash-level items stay consistent, and asserts that exactly one item fails.

| Target item | Defect |
|---|---|
| `schema_package` | a proposed schema is flagged `x-production-approved: true` |
| `contract_index` | a contract method differs from the screen contract |
| `safety_boundaries` | the vent intent no longer pins `client_direct_actuation_permitted` to `false` |
| `segregation` | a proposed fixture carries an observed-runtime marker |
| `fixtures` | a proposed fixture body violates its response schema |
| `field_ownership` | a proposed field type disagrees with its schema in both the matrix and the requirements |
| `unresolved_resolution` | a mutation-only field is reclassified as a listed read |
| `matrix_metadata` | the matrix claims runtime verification |
| `current_immutability` | a current schema file is changed |
| `docs_sync` | `STATUS.json` carries a stale next action |
| `artifact_manifest` | the manifest total is wrong |
| `transfer_inventory` | an added file is recorded as modified |
| `entry_integrity` | the entry record names a wrong entry tree |

Result: 13 of 13 negatives fail exactly their target item. `r1a_invariants` has no negative here because the R1A validator has its own suite (`conformance/test_cp02b_r1a.py`).

## Unresolved-field outcomes

The A–F taxonomy is defined by R1B; no external definition was available. No binding was re-categorized.

| Outcome | Meaning | Count |
|---|---|---|
| A | observed in a pinned fixture of a listed read | 4 |
| B | source-derived on a listed read, no pinned fixture | 9 |
| C | source-backed only on another operation | 1 |
| D | source-backed only on an evaluation or mutation | 11 |
| E | client-local, no wire field | 4 |
| F | no source literal, needs a contract | 7 |

## Corrections made during qualification

- `architecture/FLUTTER_APPLICATION_ARCHITECTURE.md`: the local diagnostic ring buffer is now attributed to Authorized Diagnostics `SCR-I05`, matching `design/screen-contracts.json`. `SCR-I06` is Proposed Component-Version Management.
- `design/screen-contracts.json`: checkpoint advanced to R1B; `content_origin_checkpoint` records that the screen content is unchanged CP02A material.
- `STATUS.{json,md}`, `HANDOFF_MANIFEST.json`, `README.md`, `RECOVERY.md`, `CHANGELOG.md`, `gaps/current-future-gap-matrix.md` and `manifests/contract-manifest.json` were synchronized with the R1B checkpoint. `STATUS.json` `input_patch_sha256` is `null` because R1B is an uncommitted working-tree package and no patch file exists.
- `HANDOFF_MANIFEST.json` `scope`: `mock_server_implemented` was replaced by `proposed_contract_mock_server_implemented=false` and `fixture_replay_loopback_adapter_present=true`, because the package contains the loopback fixture-replay adapter `mock/server.py`.

## Historical validators (measured)

- `conformance/validate_cp01_r4.py --skip-transfer`: PASS. 58 preserved files, 33 historical R4 transfer files, 15 pinned source blobs, 57 routes, 22 schemas, 9 fixtures, 459 JSON files parsed, 524 manifest entries, 525 files scanned for credentials with no match, 5 of 5 negative controls caught.
- `conformance/validate_cp02a.py --skip-transfer`: PASS. 28 contrast checks, 47 localization keys, 6 journeys, 40 screens, 27 proposed contracts, 8 of 8 negative controls caught.
- `conformance/test_cp02b_r1a.py`: 10 passed.
- Without `--skip-transfer`, both historical validators fail in `validate_transfer_inventory` with `Transfer inventory mismatch: extra=set(), missing={…}`; the missing set lists the R1A and R1B files that do not exist in the R4 entry tree.

## Known limitations

- The package is a proposal. A proposed schema is not a backend contract, a synthetic fixture is not an observed response, and an unresolved field is not a backend DTO.
- `validate_cp01_r4.py` and `validate_cp02a.py` compare the historical CP02A transfer inventory with the R4 entry tree, so they report the later R1A and R1B files. That inventory is historical and was not rewritten; run both with `--skip-transfer`.
- The D01 and D02 screen owners are proposals; the screens keep their `current_endpoint_ids` and nothing was runtime-verified. SCR-A04 and SCR-H02 have no current endpoints. SCR-C03 maps `factor_checks[]` and `region_trust`, which have no backend literal.
- Pinned-source hazards remain: wire volumes are millilitres, pump and vent responses are simulation-only wrappers, vent state and override reads need a non-empty farm and plot, and pre-planting and Rule 4 output are advisory.
- The section-13 report template was not present in the repository or the session workspace, so no template-conformant block is claimed here.
