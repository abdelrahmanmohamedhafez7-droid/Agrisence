# P2 CP02B-R3 integration specification qualification — NOT ACCEPTED

Checkpoint `P2_CP02B_R3_INTEGRATION_QUALIFICATION`. Subject / entry anchor: `5c46450ba0bf8eeb2be87c9fb216b6837c97928c` (tree `77faef3e1e833290aa2f4903079ce35e4382cec2`, parent `c04f15199d686a84aeee0f3156414254b35afdcf`). Pinned backend base `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`.

Local development snapshot on `arena/39c0fe61-agrisence`; no CP02B, lane, project or external-team acceptance, no merge and no publication onto `refs/heads/parallel/p2-flutter-handoff`. The CP01, CP02A, CP02B, R1A, R1B, R2, R2A and R2B records are historical at their immutable checkpoints and were not rewritten (`conformance/run_historical_campaigns.py` re-derives that evidence-by-evidence).

R3 turns the accepted-on-its-own-terms R2B mock into a practical integration specification for the Flutter team. Five integration documents now sit beside the mock: an adapter contract with illustrative typed Dart, the executed integration sequences, the current-API consumer index, the error and retry policy, and the environment configuration. Each proposed exchange in them was executed against `mock/server.py` and captured in `evidence/cp02b-r3/integration-examples.json`; nothing is invented, and nothing claims a backend implementation, a Flutter build, a production approval or a live staging run.

## Measured state

| Measure | R2B package | This package |
|---|---|---|
| integration documents | 1 (`ENVIRONMENT_CONFIGURATION.md`, mock-focused) | 5 (`FLUTTER_ADAPTER_CONTRACT`, `API_INTEGRATION_SEQUENCES`, `CURRENT_API_CONSUMER_INDEX`, `ERROR_AND_RETRY_POLICY`, `ENVIRONMENT_CONFIGURATION`) |
| main-guide integration chapters | reserved placeholders | §10.1–§10.11 written, placeholders gone |
| R3 controls | 0 | 20 of 20 |
| R3 isolated semantic negative controls | 0 | 12 of 12 |
| R3 verdict | — | `R3_QUALIFIED` |
| captured journey/lifecycle exchanges | 0 (journeys only) | 108 journey + 100 lifecycle = 208, 0 failing |
| supplementary refusal exchanges | 0 | 13, all matching their documented status and code |
| distinct proposed contracts exercised in the pack | 21 | 21 |
| current routes reconciled | 57 (inventory) | 57 reconciled, 25 consumer-eligible (=17+8), 32 excluded, 0 production-eligible |
| historical campaigns re-checked | — | 7, evidence intact (41 files), 2 re-executed green from their own subject, 5 not re-executable off-tree (recorded as such) |
| R3 pytest | 0 | 6 passed (`conformance/test_cp02b_r3.py`) |
| R2B evidence | 43 controls / journeys | unchanged, 43 of 43, `R2B_QUALIFIED`, 208 steps, 0 failing |

`lane_accepted=false`, `project_accepted=false`, `external_team_released=false`, `merge_performed=false`, `production_eligible_route_count=0`, `production_approved=false`. `r3_complete=true` means the R3 integration-specification scope is finished and measured; it is **not** an acceptance and **not** a CP03 handoff or CP04 acceptance.

NEXT_ACTION=NONE_PENDING_CENTRAL_REVIEW_OF_R3

## What R3 adds

- **`integration/FLUTTER_ADAPTER_CONTRACT.md`** — the transport, envelope, error, identity, scope, unknown-value, units, lifecycle, pagination, idempotency, caching, retry and telemetry obligations an adapter must satisfy, with typed domain models and illustrative Dart (labelled not compiled; no Dart SDK was run) and the 18 unresolved bindings' fail-closed presentation.
- **`integration/API_INTEGRATION_SEQUENCES.md`** — six journey sections and fifteen practical sequences, each citing the executed request/response pair, the contract and the screen, plus the refusal each step must render.
- **`integration/CURRENT_API_CONSUMER_INDEX.md`** — all 57 mounted routes reconciled: 25 consumer-eligible (17 read, 8 mutation), 32 excluded by class, the read→proposed-successor map, and the rule that no administrative or engineering route reaches a farmer surface.
- **`integration/ERROR_AND_RETRY_POLICY.md`** — the eleven wire codes the 27 contracts declare, a 17-row normalization table, retry only where safe, reconciliation for non-idempotent calls, and the prohibition on offline command queues and optimistic confirmation.
- **`integration/ENVIRONMENT_CONFIGURATION.md`** — mock profile (`127.0.0.1:8765`) and the unavailable staging candidate, no fallback of any kind, TLS validation with `badCertificateCallback` forbidden, platform networking (emulator `10.0.2.2` refused for this profile), version pins, redaction and secure storage.
- **Mock correction (post-dates the R2B evidence tag):** `addressed_scope(state, request, body)` in `mock/scenario_responses.py`, called once from `server.py` after `echo_payload`, so a ventilation response can no longer echo `unit-greenhouse-01` for an open-field unit. The R2B evidence files were not edited; the fix and its effect are visible only in R3 evidence.
- **Qualification:** `conformance/validate_cp02b_r3.py` (20 controls, 12 isolated negative controls, `--json`, exit 0/1/2), `conformance/test_cp02b_r3.py`, `conformance/export_integration_examples.py` (the capture tool) and `conformance/run_historical_campaigns.py` (the current/historical split).
- **Packaging:** `conformance/package_cp02b_r3.py` rebuilds `manifests/artifact-manifest.json` and `evidence/cp02b-r3/transfer-inventory.json` against `5c46450b…`.

## Contract facts R3 had to correct in its own drafts

- `G02-PUMP-INTENT-V1` carries `authorized_volume` as a *measurement* (`value`, `unit`, `unit_status`, `state`, `reason_code`, `observed_at_utc`). It does not carry `accounting`, `reserved_ml`, `delivered_ml` or `uncertain_ml`; those names exist only on the mock's scenario-only operation record. An earlier R3 draft described a delivered quantity the contract does not declare; the documents now say so explicitly and the validator fails any draft that reintroduces it.
- A window operation carries `water.state = NOT_APPLICABLE` in both directions; window A/B independence is proven by stage (`CONFIRMED` vs `FAILED`), not by water.
- A polling contract answers `200` with either its pending or its completed body; the schema check accepts the declared pair and fails only when neither matches.

## Evidence

- `evidence/cp02b-r3/integration-examples.json` — 208 executed exchanges, 13 supplementary refusals, 9 observed fixtures, 0 failures
- `evidence/cp02b-r3/qualification.json` — the R3 control record (`--json` output)
- `evidence/cp02b-r3/historical-campaigns.json` — the seven historical campaigns, their evidence integrity and their live drift
- `evidence/cp02b-r3/CHECKPOINT_REPORT.md` — the checkpoint report
- `evidence/cp02b-r3/transfer-inventory.json` — entry-to-package delta relative to `5c46450b…`
- `manifests/artifact-manifest.json` — package integrity manifest (R3 checkpoint)

## Historical checkpoints (not rewritten)

CP01-R4, CP02A, R1A, R1B, R2, R2A and R2B keep their own entries, evidence and pinned tests. R3 changed four files that they read (`mock/server.py`, `mock/scenario_responses.py`, the guide and `integration/ENVIRONMENT_CONFIGURATION.md`), so five of the seven historical validators fail against the working tree: they assert a whole-package artifact set or repository-wide git provenance. They are recorded as drift in `evidence/cp02b-r3/historical-campaigns.json`, not repaired and not deleted. `CP02B-R2A` and `CP02B-R2B` are re-executed from exported copies of their own subjects and pass (`CONTROLS_PASS`, `R2B_QUALIFIED`).

## Not done, and not claimed

Flutter screens, widgets, routing, offline caching, connectivity handling, a Dart or Flutter build, real hardware, real inference, staging or production connectivity, CP03 handoff, CP04 acceptance, external-team release, and any production approval. `integration/*.md` §"not in scope" lists and `mock/SCENARIO_MATRIX.md` carry the residual limits verbatim.
