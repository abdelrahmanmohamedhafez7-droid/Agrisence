# P2 Flutter Integration — CP02B-R3 integration specification

**Checkpoint:** `P2_CP02B_R3_INTEGRATION_QUALIFICATION`
**Entry:** `5c46450ba0bf8eeb2be87c9fb216b6837c97928c` (tree `77faef3e1e833290aa2f4903079ce35e4382cec2`, parent `c04f15199d686a84aeee0f3156414254b35afdcf`)
**Backend base (pinned):** `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` (tree `2857740bc8733b6db5336f855138c854a476c451`)
**Working branch:** `arena/39c0fe61-agrisence` (local, uncommitted, unpublished)
**Status:** `INTEGRATION_SPECIFICATION_QUALIFIED_PENDING_CENTRAL_REVIEW` (`lane_accepted=false`, `project_accepted=false`, `external_team_released=false`, `merge_performed=false`)

R3 makes the R2B mock usable as an integration target without pretending it is a backend. Five integration documents, a validator with twelve isolated negative controls, an executed example pack and a current/historical campaign split describe exactly what the Flutter team may build, what it must refuse to invent, and how each answer was obtained. Every proposed exchange quoted in the documents was executed against `mock/server.py` over loopback and captured; nothing was contacted outside the machine, no Dart or Flutter toolchain was run, and no route became production-eligible.

## Read in this order

1. `FLUTTER_TEAM_IMPLEMENTATION_AND_INTEGRATION_GUIDE.md` §10.1–§10.11 — the integration chapters (the rest of the guide is the CP02A design baseline, unchanged).
2. `integration/FLUTTER_ADAPTER_CONTRACT.md` — what an adapter must guarantee, with illustrative typed Dart (not compiled).
3. `integration/API_INTEGRATION_SEQUENCES.md` — J1–J6 and fifteen practical sequences, step by step, with the executed payloads.
4. `integration/CURRENT_API_CONSUMER_INDEX.md` — the 57 current routes: 25 consumable, 32 excluded, 0 production-eligible.
5. `integration/ERROR_AND_RETRY_POLICY.md` — the eleven wire codes, the retry rules and the reconciliation rules.
6. `integration/ENVIRONMENT_CONFIGURATION.md` — the mock profile and the unavailable staging candidate.

## Verify in one command

```bash
python3 conformance/validate_cp02b_r3.py
```

Needs `jsonschema` 4.25.1 and `pytest` 8.4.2 (a virtualenv is fine; a bare `python3` without `jsonschema` cannot run it). `R3_QUALIFIED` means 20 controls and 12 isolated negative controls passed against the shipped corpus. `python3 -m pytest conformance/test_cp02b_r3.py -q` drives the same validator through its CLI (6 tests). The mock itself is started with `python3 mock/server.py --port 8765` (loopback only).

## Deliverables added in CP02B-R3

- **Integration documents (`integration/`):** adapter contract, executed sequences, current-API consumer index, error/retry policy and environment configuration — `integration/FLUTTER_ADAPTER_CONTRACT.md`, `API_INTEGRATION_SEQUENCES.md`, `CURRENT_API_CONSUMER_INDEX.md`, `ERROR_AND_RETRY_POLICY.md`, `ENVIRONMENT_CONFIGURATION.md`.
- **Main guide:** §10.1–§10.11 replace the reserved CP02B placeholders (transport, envelope, errors, sequencing, current APIs, unknowns and units, camera vs inference, actuation safety, environments, conformance, handoff).
- **Executed example pack:** `conformance/export_integration_examples.py` → `evidence/cp02b-r3/integration-examples.json` (108 journey + 100 lifecycle exchanges, 13 supplementary refusals, 9 observed fixtures, 21 contracts, 0 failures).
- **Qualification:** `conformance/validate_cp02b_r3.py` (20 controls, 12 negative controls), `conformance/test_cp02b_r3.py` (6 tests), `conformance/run_historical_campaigns.py` (7 historical campaigns: evidence integrity, 2 off-tree re-executions, live drift).
- **Packaging:** `conformance/package_cp02b_r3.py` rewrites `manifests/artifact-manifest.json` and `evidence/cp02b-r3/transfer-inventory.json` against `5c46450b…`.
- **Mock correction:** `addressed_scope()` in `mock/scenario_responses.py`, called from `mock/server.py`, so ventilation responses cannot leak `unit-greenhouse-01` into an open-field answer. This post-dates the R2B evidence tag and is reported as such.

## Package orientation

| Path | Contents |
|---|---|
| `integration/` | the five R3 integration documents |
| `mock/` | the two-mode adapter (`replay`, `scenario`), scenario state and matrix |
| `conformance/` | validators, runners, exporters, packagers, pytest suites |
| `contracts/`, `schemas/`, `fixtures/` | current inventory (57 routes, 22 schemas), proposed package (27 contracts, 128 schemas, 263 fixtures) |
| `design/`, `screens/`, `architecture/` | CP02A design baseline (40 screens, 6 journeys, 112 bindings) |
| `evidence/` | per-checkpoint evidence, each immutable at its own entry |
| `manifests/artifact-manifest.json` | package integrity manifest (R3) |

## Historical checkpoints (not rewritten)

| Checkpoint | Entry | Record |
|---|---|---|
| CP01 / CP01-R4 | `89832b6a…` / `28b9fabc…` | endpoint inventory, 0/57 production-eligible |
| CP02A | `28b9fabcc4…` | 40 screens, 6 journeys, design system |
| CP02B (partial) | `fe8b222f…` | proposed package start |
| CP02B-R1A | `82ea7df5…` | field binding qualification |
| CP02B-R1B | `82ea7df5…` | 27 contracts, 128 schemas, 263 fixtures |
| CP02B-R2 | `bf6bd080…` | endpoint conformance |
| CP02B-R2A | `c6c0a45a…` | fixture semantic correction |
| CP02B-R2B | `c04f1519…` | 43 controls, 6 journeys, 12 lifecycles, `R2B_QUALIFIED` |

Their evidence directories are verified byte-for-byte by `conformance/run_historical_campaigns.py`; five of their validators now fail against the working tree because R3 changed files they read, and those failures are recorded, not hidden.

## Next action

`INDEPENDENT_P2_CENTRAL_CP02B_R3_REVIEW`. Do not treat a proposed contract as a backend contract, an unresolved field as a backend DTO, or a captured mock exchange as a runtime observation, and do not release the guide to the external team before Central completes its review.
