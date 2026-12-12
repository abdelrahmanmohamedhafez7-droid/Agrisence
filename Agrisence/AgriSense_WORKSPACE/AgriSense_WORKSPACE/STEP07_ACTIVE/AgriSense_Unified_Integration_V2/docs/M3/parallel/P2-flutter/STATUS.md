# P2 CP02B-R2B stateful journey & lifecycle qualification — NOT ACCEPTED

Checkpoint `P2_CP02B_R2B_JOURNEY_LIFECYCLE_QUALIFICATION`. Subject / entry anchor: `c04f15199d686a84aeee0f3156414254b35afdcf` (tree `2337c3289758da1ad1c75683c989b468da37699d`, parent `c6c0a45a31bf609d3f670be6f29b6f134c14d1f1`). Pinned backend base `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`.
Local development snapshot on `arena/39c0fe61-agrisence`; no CP02B, lane, project or external-team acceptance, no merge and no publication onto `refs/heads/parallel/p2-flutter-handoff`.
The CP01, CP02A, CP02B, R1A, R1B, R2 and R2A records are historical at their immutable checkpoints and were not rewritten.

R2B completes the mock qualification. The loopback adapter now runs in two explicit modes: `replay` reproduces the recorded synthetic catalogue, and `scenario` derives sessions, refusals and operation lifecycles from synthetic state. All eight former replay-only refusals are produced from state, and the six journeys (`J1`–`J6`) plus twelve lifecycle scenarios (`L1`–`L12`) execute end to end over loopback HTTP. Nothing here is a backend implementation, a runtime observation, a hardware action, an offline cache or a production approval, and every scenario response stays labelled `MOCK_ONLY`.

## Measured state

| Measure | R2A package | This package |
|---|---|---|
| replay catalogue entries attempted | 263 | 263 |
| replay catalogue matched | 255 | 255 |
| replay-only entries (reason stated) | 8 | 8 (unchanged surface) |
| replay catalogue failed | 0 | 0 |
| responses schema-validated | 263 | 263 |
| observed fixture replays | 9/9 | 9/9 |
| generated catalogue checks passing | — | 91 of 99 (the 8 residuals are the documented replay-only disposals) |
| R2A semantic negative controls | 19/19 | 19/19 |
| R2B stateful scenario controls | 0 | 43 of 43 |
| former replay-only cases closed by state | 0 | 8 of 8 |
| declared and exercised stateful discriminators | 0 | 18 |
| journeys executed end to end | 0 (read-only prefixes) | 6 (`J1` 10, `J2` 9, `J3` 21, `J4` 12, `J5` 15, `J6` 41 steps) |
| lifecycle scenarios executed | 0 | 12 (`L1`–`L12`) |
| ordered loopback requests in journeys | — | 208, 0 failing |
| R2B pytest | 0 | 16 passed |
| whole `conformance/` suite | 16 failed, 66 passed | 15 failed, 83 passed (all 15 are the historical R1B/CP01-R4 integrity checks; 0 new failures) |

`lane_accepted=false`, `project_accepted=false`, `external_team_released=false`, `merge_performed=false`. `r2_complete=true` means the R2 mock qualification scope is finished and measured; it is **not** an acceptance, and R3 integration qualification has not started.

NEXT_ACTION=NONE_PENDING_CENTRAL_REVIEW_OF_R2B

## What scenario mode adds

- Selector `X-Mock-Mode: scenario` (default `replay`), journey context `X-Mock-Journey: J1…J6`. `X-Mock-Fixture` is refused in scenario mode, so a recorded refusal can never replace a generated one; an unregistered mode value is refused rather than downgraded.
- Synthetic state: accounts, sessions (expired, revoked, rotated, foreign-owner, suspended membership), roles, farm/unit scope, irrigation and window operations, captures, receipts, inference jobs, alerts, scheduler/pause state and an ordered timeline.
- Refusals are derived from that state and expressed only with codes the addressed contract declares; a state condition with no dedicated contract code is mapped onto a declared code with the mapping stated in the message, never invented as a new status. Unresolvable protocol failures use the separate `urn:agrisense:p2:mock:protocol-error:1.0.0` schema.
- Lifecycle: `202`/`REQUESTED` is a submission, not a confirmation; `RESERVED`/`KNOWN`/`PARTIAL`/`UNKNOWN`/`NOT_APPLICABLE` quantities are reported as `reserved_ml`, `delivered_ml`, `uncertain_ml` with `null` for unknown (never `0`); terminal transitions and duplicates are refused; window A and window B progress independently; capture, receipt and inference job are three separate identities; alerts acknowledge/resolve with conflict detection; pause and recovery are explicit states.
- Local-only control: `POST /mock/scenario/state` (`X-Mock-Scenario: apply-local-only`), `POST /mock/scenario/operations/{id}/advance`, `POST /mock/reset` (`X-Mock-Reset: reset-local-only`) and `GET /mock/scenario/{session,state,journeys,operations/{id},lifecycles/{id}}`. Reset also forgets mock-local idempotency records and touches nothing outside the process.

## Fixture, schema and contract surface

No proposed contract, schema, fixture or observed payload was added, removed or edited in R2B; the `27` contracts, `128` schemas, `263` fixtures and `112` field bindings are exactly the R2A set, and the `18` unresolved bindings remain fail-closed. The lifecycle vocabulary gap (the enum has eight stages and no dedicated `PENDING`/`DENIED`/`STOPPED`/`EXPIRED`) is documented in `mock/SCENARIO_MATRIX.md` and `mock/README.md` instead of being patched into a proposed schema.

## Evidence

- `evidence/cp02b-r2b/scenario-qualification.json` — 43 controls, 18 discriminators, 8 closures, verdict `R2B_QUALIFIED`
- `evidence/cp02b-r2b/journey-results.json` — 6 journeys, 12 lifecycle scenarios, 208 steps, 0 failing
- `evidence/cp02b-r2b/catalog-rerun.json` — the replay catalogue re-measured with the R2B adapter
- `evidence/cp02b-r2b/execution-results.json` — pytest measurements, failure classification against the R2A baseline
- `evidence/cp02b-r2b/REPLAY_ONLY_CLOSURE.md` — how each former replay-only case is now produced from state
- `evidence/cp02b-r2b/CHECKPOINT_REPORT.md` — the checkpoint report
- `evidence/cp02b-r2b/transfer-inventory.json` — entry-to-package delta relative to `c04f1519…`
- `mock/SCENARIO_MATRIX.md` — the published scenario matrix
- `manifests/artifact-manifest.json` — package integrity manifest (566 artifacts, R2B checkpoint)

## Historical checkpoints (not rewritten)

CP01-R4, CP02A, R1A and R1B evidence, transfer inventories and checkpoint-pinned tests still describe their own entries. Fifteen of them assert an earlier checkpoint's identity against the current tree and therefore fail here; they are recorded in `evidence/cp02b-r2b/execution-results.json` as historical, not repaired. Rewriting them would falsify published records to make a check pass.

## Not done, and not claimed

Flutter screens, widgets, routing, offline caching, retry queues, connectivity handling, real hardware, real inference, staging connectivity, R3 integration chapters, CP03, external team execution, and any production approval. `mock/README.md` and `mock/SCENARIO_MATRIX.md` list the residual limits explicitly.
