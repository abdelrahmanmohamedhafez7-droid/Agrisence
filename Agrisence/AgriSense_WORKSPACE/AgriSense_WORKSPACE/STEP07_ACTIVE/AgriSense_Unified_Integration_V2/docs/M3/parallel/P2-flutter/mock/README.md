# CP02B-R2B loopback synthetic mock — stateful scenario mode qualified (R2 complete, not accepted)

This is the single loopback mock adapter `mock/server.py` (version `3.0.0`). It is NOT a backend, a release, an acceptance or a hardware interface. Python 3.11 and the locked dependencies are required. From this P2 directory:

```sh
python3 -m venv .venv
. .venv/bin/activate                  # Windows: .venv\Scripts\activate
pip install -r mock/requirements.txt
python mock/server.py --host 127.0.0.1 --port 8765
# separate terminal:
curl http://127.0.0.1:8765/mock/health
.venv/bin/python conformance/catalog_runner_cp02b_r2a.py          # replay catalogue: 263 fixtures + 9 observed
.venv/bin/python conformance/validate_cp02b_r2a.py                # 19 replay semantic negative controls
.venv/bin/python conformance/validate_cp02b_r2b.py                # 43 stateful scenario controls
.venv/bin/python conformance/journey_runner_cp02b_r2b.py          # six journeys + twelve lifecycle scenarios
.venv/bin/python conformance/sample_contract_client.py --profile mock --port 8765 --reuse
```

Health reports `MOCK_ONLY`, `checkpoint: P2_CP02B_R2B_JOURNEY_LIFECYCLE_QUALIFICATION`, `modes: ["replay","scenario"]`, the scenario namespace `urn:agrisense:p2:mock:scenario`, the eight preconditions, the six journey ids, `production_approved: false` and `live_fallback: false`. Bind is restricted to `127.0.0.1` and a port from 1024 to 65535; any other bind refuses to start. No external network, service, database or device is contacted.

## Two modes, both explicitly mock-only

| Mode | Selector | What it proves | What it never proves |
|---|---|---|---|
| `replay` (default) | no header, or `X-Mock-Mode: replay` | a recorded synthetic fixture is reproduced deterministically | authorization, lifecycle progression, or any generated behaviour |
| `scenario` | `X-Mock-Mode: scenario` | refusals and resources are derived from synthetic session/scope/operation state | any real account, backend, hardware effect or diagnosis |

`X-Mock-Fixture` is a replay-mode selector only. In scenario mode it is refused (`422 FIXTURE_INPUT_MISMATCH`, "fixture selection cannot be combined with stateful scenario mode") so that a recorded refusal can never stand in for a generated one. An unregistered `X-Mock-Mode` value is refused rather than downgraded. `X-Mock-Journey: J1…J6` names the synthetic journey context; it selects context, never authority.

## Scenario surfaces (mock-only, versioned, not production schemas)

| Surface | Method | Purpose |
|---|---|---|
| `/mock/scenario/session` | GET | the synthetic session, account, role, membership, farms and units the bearer token resolves to |
| `/mock/scenario/state` | GET | the full synthetic state (accounts, sessions, operations, windows, captures, uploads, jobs, alerts, scheduler, timeline) |
| `/mock/scenario/state` | POST | apply a documented precondition; requires `X-Mock-Scenario: apply-local-only` |
| `/mock/scenario/journeys` | GET | the journey catalogue as served |
| `/mock/scenario/operations/{id}` | GET | lifecycle record for an irrigation intent or a window intent |
| `/mock/scenario/lifecycles/{id}` | GET | lifecycle record for a capture, an inference job or an automation pause |
| `/mock/scenario/operations/{id}/advance` | POST | advance one deterministic stage; requires `X-Mock-Scenario: apply-local-only` |

Response bodies are validated against `mock/scenario-schemas.json` (`urn:agrisense:p2:mock:scenario`, `MOCK_ONLY`, `x-production-approved: false`) before they are sent, exactly like contract responses.

Preconditions: `default`, `membership-suspended`, `credential-rotated`, `session-expired`, `session-revoked`, `session-other-owner`, `alert-foreign-owner`, `farmer-role`. Applying a precondition or calling `POST /mock/reset` with `X-Mock-Reset: reset-local-only` clears synthetic idempotency records too: reset is local-only and never touches anything outside the process.

## Order of checks in scenario mode

1. Authentication: the bearer token is resolved to a synthetic session; missing, unknown, expired or signed-out sessions are refused before anything else.
2. Request schema (`schemas/proposed/<contract>/{request,no-body}.json`), with property-level pointers.
3. Authorization from state: operator-only surfaces, membership status, farm and unit scope (path **and** body identities), role gates. No header grants a role.
4. Journey context: pre-planting journeys (`J1`, `J2`, `J4`, `J5`) never actuate; an open-field unit never vents a greenhouse window; `J3` cannot act on a greenhouse unit and `J6` cannot act on an open-field unit; actuation without a declared journey is refused.
5. Resource identity: captures, receipts, jobs, intents and alerts must belong to the acting synthetic account, and a crop session must match the addressed unit.
6. Idempotency: a repeated key with the same operation is `DUPLICATE_OPERATION`, a repeated key with a different operation is `CONFLICT`.
7. Response construction from state, then response schema validation, then send.

Refusals are expressed only with codes the addressed contract declares. When a state condition has no dedicated contract code (for example an expired session on a contract that declares only `UNAUTHENTICATED`), the refusal is expressed with the declared code and the message states the synthetic reason and the mapping; it is never invented as a new status. Refusals that no contract can express are refused with the separate protocol schema `urn:agrisense:p2:mock:protocol-error:1.0.0`.

## Lifecycle semantics

The proposed lifecycle enum has eight stages (`REQUESTED`, `AUTHORIZED`, `DISPATCHED`, `ACKNOWLEDGED`, `CONFIRMED`, `FAILED`, `UNKNOWN`, `CANCELLED`). The R2B qualification maps the operational vocabulary onto it and documents the gap rather than editing the schema:

| Operational state | Mock expression | Note |
|---|---|---|
| Requested / Pending | `202` with `stage: REQUESTED` | submission is not confirmation |
| Denied | contract refusal (`403`/`409`) | no operation record is created |
| Authorized | `AUTHORIZE` event → `AUTHORIZED` | reserved water only |
| Dispatched / Acknowledged | `DISPATCH`, `ACKNOWLEDGE` events | one stage per explicit event |
| Confirmed | `CONFIRM` event | measured synthetic delivery reported |
| Failed | `FAIL` event | delivered unknown, uncertain = reserved |
| Unknown / Expired | `EXPIRE` event | delivered unknown |
| Stopped | `STOP` event / `irrigation/stop` | `CANCELLED`, no invented volume |
| Duplicate / conflict | `409 CONFLICT` | terminal transitions refused |

Water is reported as three separate quantities in documented wire units: `reserved_ml`, `delivered_ml`, `uncertain_ml`, plus a `state` of `RESERVED`, `KNOWN`, `PARTIAL`, `UNKNOWN` or `NOT_APPLICABLE`. An unknown quantity is `null`; it is never coerced to zero. Window A and window B progress independently; a green status on one window says nothing about the other. A capture, an image receipt and an inference job are three separate records: a receipt carries `diagnosis_status: NOT_DIAGNOSED_RECEIPT_ONLY` and no inference identity, an abstained job returns `INCONCLUSIVE` with no label, no confidence and no prescription. Pause and recovery are explicit scheduler states; the pause surface only reports `PAUSED` and recovery is observed through `automation/status` after an explicit `RESUME` event on the pause record.

## Deterministic replay (unchanged from R2A)

The 27 proposed routes match `contracts/proposed/contract-index.json` exactly: method dispatch, parameterised path matching, typed query validation, required headers and body/no-body enforcement are all checked before a fixture is selected. Success and pending responses carry `contract.classification: PROPOSED_MOCK_ONLY`, `production_approved: false` and `actual_backend_implementation_claim: false`. Optional `X-Mock-Fixture` selects one recorded fixture explicitly; the submitted path, query, body and authorization must equal that fixture exactly, otherwise the request is refused rather than answered with a different payload. Observed replays require `X-Mock-Replay: observed` and the exact recorded request; unwrap `data`.

## Qualification state (measured at this checkpoint)

- Replay catalogue rerun: `263` entries attempted, `255` matched, `8` explicit replay-only with a stated reason, `0` failed, `263` schema-validated, `9/9` observed replays, `99` generated checks with `91` passing (the eight remaining generated checks are the same documented replay-only disposals, not regressions). Evidence: `evidence/cp02b-r2b/catalog-rerun.json`.
- Scenario qualification: `43/43` controls pass, all `8` former replay-only cases are now produced by synthetic state, `18` stateful discriminators are declared and exercised, `R2B_QUALIFIED`. Evidence: `evidence/cp02b-r2b/scenario-qualification.json`.
- Journeys: `6` journeys (`J1` 10 steps, `J2` 9, `J3` 21, `J4` 12, `J5` 15, `J6` 41) and `12` lifecycle scenarios, `208` ordered real HTTP requests, `0` failing steps. Evidence: `evidence/cp02b-r2b/journey-results.json`.
- R2A controls retained: `19/19`. Field bindings: `18` unresolved stay fail-closed.

`lane_accepted=false`, `project_accepted=false`, `external_team_released=false`, `merge_performed=false`. Nothing in this package is a production approval, a Flutter implementation or an offline-cache implementation; caching is Flutter's obligation and the mock only documents read-only outcomes.

## Boundaries

Mutations only change in-memory synthetic state; there is no device, no physical actuation and no model execution. No fallback to a live backend exists and none can be enabled by a header. Flutter may parse only marked mock envelopes with an explicit `mock` profile and must not queue offline commands or infer hardware success. Android emulators normally have host networking indirection, but loopback on a host is not reachable through that alias unless a separately approved, appropriately bound proxy is configured; this server intentionally refuses non-loopback binds. iOS simulators and physical devices have platform-specific network boundaries; do not claim reachability or automatically open networking. No production use, no real credentials, no owner database.

See `mock/SCENARIO_MATRIX.md` for the six journeys, the twelve lifecycle scenarios, the eighteen discriminators and the residual limits.
