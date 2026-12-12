# P2 CP02B-R2A synthetic mock contract qualification — NOT ACCEPTED

Checkpoint `P2_CP02B_R2A_MOCK_CONTRACT_QUALIFICATION`. Subject / entry anchor: `c6c0a45a31bf609d3f670be6f29b6f134c14d1f1` (tree `1d15391472083f0c88cda610b2b002da304836bd`, parent `bf6bd0807774c9263e3a6aa161b09cc89897ede7`). Pinned backend base `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`.
Local development snapshot on `arena/39c0fe61-agrisence`; no CP02B, lane, project or external-team acceptance, no merge and no publication onto `refs/heads/parallel/p2-flutter-handoff`.
The CP01, CP02A, CP02B, R1A, R1B and R2 records are historical at their immutable checkpoints and were not rewritten.

R2A qualifies the **synthetic mock adapter** for the 27 proposed `G01`–`G06` contracts over loopback. It corrects synthetic fixture semantics, completes HTTP contract behaviour, replaces the generic failure envelope with the contract's own documented error schema, exercises the complete fixture catalogue over HTTP, and installs 19 semantic negative controls. Nothing here is a backend implementation, a runtime observation, a hardware action or a production approval.

## Measured state

| Measure | Entry `c6c0a45a…` | This package |
|---|---|---|
| fixtures | 263 | 263 |
| schema-valid | 263 | 263 |
| semantically consistent | 185 | 263 |
| inconsistent fixtures | 78 | 0 |
| semantic defects | 83 | 0 |
| fixtures corrected (byte diff) | — | 78 |
| catalogue entries exercised over HTTP | 0 | 263 |
| catalogue entries matched | — | 255 |
| catalogue entries replay-only (reason stated) | — | 8 |
| catalogue entries failed | — | 0 |
| responses schema-validated | — | 263 |
| observed fixture replays | 9 | 9 |
| semantic negative controls | 0 | 19 of 19 |

`lane_accepted=false`, `project_accepted=false`, `external_team_released=false`, `merge_performed=false`. **R2 is not complete**: the six journeys remain read-only prefixes, and R2B journey lifecycle qualification is outstanding.

NEXT_ACTION=P2_CP02B_R2B_JOURNEY_LIFECYCLE_QUALIFICATION

## Fixture semantic corrections

78 of 263 synthetic fixtures changed, each recorded with old and new bytes, SHA-256 and Git blob in `evidence/cp02b-r2a/fixture-corrections.json`:

| Correction class | Fixtures |
|---|---|
| `NEGATIVE_PRECONDITION` — the negative could not trigger its own refusal | 64 |
| `RESPONSE_VALUE` — the recorded echo contradicted the recorded request | 7 |
| `ADDRESSED_RESOURCE` — the response described a different resource than the request | 6 |
| `REQUEST_CONSTRAINT` — the request could never satisfy a required constraint | 1 |

Intentionally invalid negatives stayed invalid, no failure scenario became a happy path, and the nine observed `fixtures/current/` files were not touched.

## Mock adapter

`mock/server.py` v2.0.0 handles all 27 contracts: exact parameterised path matching, method dispatch, required headers, typed query validation, body/no-body enforcement, content-type and JSON refusal, request-schema validation with property-level pointers, synthetic authentication and farm/unit scope, a referential catalogue derived from the recorded positive fixtures, deterministic fixture selection, request/response identity re-verification, strict `Z`-suffixed UTC timestamps, duplicate and conflict detection against an idempotency registry (`POST /mock/reset` with `X-Mock-Reset: reset-local-only`), response schema validation before send, and an explicit `MOCK_ONLY` / `PROPOSED_MOCK_ONLY` provenance block. Bind is loopback-only and refused otherwise.

Contract failures are returned in the contract's own `failure`/`unavailable` schema and are validated before send; unresolved protocol failures use the separate versioned `urn:agrisense:p2:mock:protocol-error:1.0.0` schema. No undeclared code, path, secret or exception detail is emitted, and no invalid operation returns 200.

## Evidence

- `evidence/cp02b-r2a/FIXTURE_SEMANTIC_AUDIT.md`, `fixture-semantic-audit.json`, `fixture-corrections.json` — fixture audit and corrections
- `evidence/cp02b-r2a/catalog-results.json` — per-entry HTTP disposition for all 263 fixtures and the 9 observed replays
- `evidence/cp02b-r2a/negative-controls.json` — the 19 semantic negative controls
- `evidence/cp02b-r2a/execution-results.json` — current and entry-snapshot test measurements
- `evidence/cp02b-r2a/CHECKPOINT_REPORT.md` — the checkpoint report
- `evidence/cp02b-r2a/transfer-inventory.json` — entry-to-package delta relative to `c6c0a45a…`

## CP02B-R2 (historical, partial)

R1B published entry `bf6bd0807774c9263e3a6aa161b09cc89897ede7`. Strict UTC timestamp validation and a loopback fixture-replay adapter are present. Six journey entries are read-only **prefixes, incomplete**, not qualified scenarios. R2 is **partial, not qualified**. See `evidence/cp02b-r2/execution-results.json`, `mock/README.md` and `mock/SCENARIO_MATRIX.md`. Do not begin R3 until R2 is completed and qualified.

## CP02B-R1B (historical)

Checkpoint `P2_CP02B_R1B_PROPOSED_SCHEMA_PACKAGE`. Subject / entry anchor `82ea7df529cdcadc9f05894243866b8c24ead3f9`. Proposed mock-only JSON Schemas (`schemas/proposed/`, 128 files), synthetic fixtures (`fixtures/proposed/`, 263 files), a contract index for the 27 proposed contracts and typed ownership for all 61 proposed field bindings.
112 bindings, 40 screens: 9 current observed; 0 current source-derived; 1 presentation-derived; 5 proposed local state; 61 future proposed; 36 unresolved fail-closed. The 36 unresolved bindings are classified A–F in `evidence/cp02b-r1b/FIELD_RESOLUTION_REPORT.md` and stay fail-closed.

## R1A local qualification (historical)

Published partial recovery entry `fe8b222f6380639bd9d179203273b6d5aa5d47ed`. 112 mappings, 40 screens: 9 current observed; 0 current source-derived; 1 presentation-derived; 5 proposed local state; 61 future proposed; 36 unresolved fail-closed. No production route or screen approved.
