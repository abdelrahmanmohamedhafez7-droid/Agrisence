# CP02B-R2B checkpoint report — `P2_CP02B_R2B_JOURNEY_LIFECYCLE_QUALIFICATION`

Disclosure: the literal section template of the checkpoint instruction was not present in this session's context and searching Google Drive for it is forbidden, so this report keeps the section structure of the CP02B-R2A report (whose twelve sections answered that instruction) and names, under each heading, the requirement it answers, adding the sections the R2B scope requires. Every number below was produced by the script named beside it during this session; none is copied from memory or estimated.

## §1 Checkpoint identity and entry anchor

| Field | Value |
|---|---|
| Checkpoint | `P2_CP02B_R2B_JOURNEY_LIFECYCLE_QUALIFICATION` |
| Entry commit | `c04f15199d686a84aeee0f3156414254b35afdcf` |
| Entry tree | `2337c3289758da1ad1c75683c989b468da37699d` |
| Entry parent | `c6c0a45a31bf609d3f670be6f29b6f134c14d1f1` |
| Pinned backend base | `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` |
| Working branch | `arena/39c0fe61-agrisence` (local, uncommitted, unpublished) |
| Publication target | `refs/heads/parallel/p2-flutter-handoff`, unchanged and untouched |
| Package artifacts | `566` (`manifests/artifact-manifest.json`) |
| Entry-to-package delta | `28` paths: `13` added, `15` modified, `0` deleted (`evidence/cp02b-r2b/transfer-inventory.json`) |

Measured with `git rev-parse c04f1519^{tree}` and `git rev-parse c04f1519^`; the values equal the published R2A record. No commit, push, branch or tag was created.

## §2 Authorization matrix actually exercised (requirement: operate only inside the granted scope)

| Authority | Granted | Exercised | Evidence |
|---|---|---|---|
| `MOCK_CONTRACT_BEHAVIOUR` | true | yes | `mock/server.py` v3.0.0, `mock/scenario_state.py`, `mock/scenario_responses.py` |
| `SYNTHETIC_SCENARIO_AUTHORING` | true | yes | `mock/scenarios.json` v2.0.0 (6 journeys, 12 lifecycle scenarios), `mock/scenario-schemas.json` |
| `LOOPBACK_HTTP_TESTING` | true | yes | `evidence/cp02b-r2b/{scenario-qualification,journey-results,catalog-rerun}.json` |
| `SCOPED_CONFORMANCE_IMPLEMENTATION` | true | yes | `conformance/{journey_runner,validate,test,package}_cp02b_r2b.py`, `conformance/sample_contract_client.py` |
| `PROPOSED_CONTRACT_CHANGE` | false | not exercised | 0 files under `contracts/`, `schemas/`, `fixtures/` changed (transfer inventory lists none) |
| `OBSERVED_FIXTURE_CHANGE` | false | not exercised | the `9` observed payloads and `fixtures/current/` untouched |
| `HISTORICAL_RECORD_REWRITE` | false | not exercised | CP01-R4, CP02A, R1A, R1B, R2, R2A evidence and their pinned tests left byte-identical |
| `SHARED_SOURCE_CHANGE` | false | not exercised | all writes are under the P2 root |
| `GENERAL_CENTRAL_WRITE` | false | not exercised | no commit, no push, no file outside the P2 root |
| `OTHER_REMOTE_BRANCH_CREATION` | false | not exercised | branch `arena/39c0fe61-agrisence` only |

## §3 Why the mock needed state (requirement: stop the mock pretending)

At the R2A checkpoint the adapter was deterministic by design: it could replay a recorded refusal but could not derive one. Eight catalogue entries therefore carried an explicit `REPLAY_ONLY` disposal, and the six journeys were read-only context prefixes. Both facts were honest but incomplete: a Flutter team integrating against them would never see a scope refusal, a session expiry, a duplicate conflict or a pending-then-confirmed irrigation.

R2B adds state, not fiction. Sessions, roles, membership status, farm/unit scope, operation lifecycles, captures, receipts, jobs, alerts and scheduler state are synthetic records the adapter resolves per request; every refusal is a function of that state, expressed only with codes the addressed contract already declares. Where state has no dedicated contract code, the declared code is used and the mapping is stated. The adapter never invents a backend field, a physical quantity, a diagnosis or a success.

## §4 Replay-only closure (requirement: close the eight recorded refusals without weakening the record)

All eight are closed by state and asserted in both directions — wrong condition refused, corrected condition allowed after a local-only reset. Table and control references: `evidence/cp02b-r2b/REPLAY_ONLY_CLOSURE.md`; enforcement: control family 11–16 of `scenario-qualification.json`. `X-Mock-Fixture` in scenario mode is refused (`422 FIXTURE_INPUT_MISMATCH`), so a fixture can never impersonate a generated refusal. The eight recorded fixtures and the eight replay-mode `REPLAY_ONLY` dispositions are unchanged.

## §5 Journeys J1–J6 (requirement: open field vs greenhouse × selected/ranked vs existing cultivation)

`conformance/journey_runner_cp02b_r2b.py --json evidence/cp02b-r2b/journey-results.json` → `RESULT: PASS`.

| Journey | Shape | Steps | Key outcomes asserted |
|---|---|---|---|
| `J1` | open field, pre-planting, selected | 10 | one crop card, persistence `201`, irrigation and ventilation refused, no operation created |
| `J2` | open field, pre-planting, ranked | 9 | ≥2 ranked alternatives, deterministic ranks, persistence `201`, irrigation refused |
| `J3` | open field, existing cultivation | 21 | intent `202 REQUESTED`, five distinct stages, `RESERVED` then `KNOWN` delivery, stop of a terminal intent `409`, ventilation refused |
| `J4` | greenhouse, pre-planting, selected | 12 | persistence `201`, capture `CAPTURED`, no actuation before an active session |
| `J5` | greenhouse, pre-planting, ranked | 15 | ranked list, receipt-only upload `201`, abstained inference `INCONCLUSIVE` with no label/confidence/prescription |
| `J6` | greenhouse, existing cultivation | 41 | irrigation confirmed, window A confirmed while B failed, capture≠receipt≠job, alert ack/resolve with a refused second resolve, pause and recovery, report export |

Total `208` ordered loopback requests, `0` failing. Each step is a real HTTP request to `mock/server.py`; no step reads a fixture directly.

## §6 Lifecycle semantics L1–L12 (requirement: pending ≠ confirmation, unknown ≠ 0, independent windows, terminal transitions)

| Property | Scenario | Measured |
|---|---|---|
| pending submission is not physical confirmation | `L1` | `REQUESTED` with reserved water only; no delivery claimed |
| successful progression | `L2` | `AUTHORIZED → DISPATCHED → ACKNOWLEDGED → CONFIRMED` with measured delivery |
| failure leaves water unknown | `L3` | `delivered_ml: null`, `uncertain_ml` equals the reservation |
| stop before delivery | `L4` | `CANCELLED`, no invented measurement |
| expiry | `L5` | `UNKNOWN` outcome preserved |
| duplicate on a terminal operation | `L6` | `409`/conflict, single terminal record |
| window A/B independence | `L7`, `L8`, `L9` | A confirmed/B failed, A failed/B confirmed, A pending/B confirmed — each read separately |
| both windows unknown | `L10` | both `UNKNOWN`, no success inference |
| refused actuation creates nothing | `L11` | no operation record after a refusal |
| capture/receipt identity agreement | `L12` | mismatched capture → `422 INVALID_INPUT`; unknown receipt → `404 RESOURCE_NOT_FOUND` |

Quantities are reported as `reserved_ml`, `delivered_ml`, `uncertain_ml` with `state ∈ {RESERVED, KNOWN, PARTIAL, UNKNOWN, NOT_APPLICABLE}`; unknown is `null` in schema and code paths, never `0`. The stage vocabulary gap (`PENDING`, `DENIED`, `STOPPED`, `EXPIRED` have no enum member) is documented in `mock/SCENARIO_MATRIX.md` and expressed through `REQUESTED`/`CANCELLED`/`UNKNOWN` plus refusal codes; no proposed schema was edited.

## §7 Stateful discriminators and anti-pretence controls (requirement: prove the behaviour is state-derived, not scripted)

`18` discriminators are declared in `mock/scenarios.json` and exercised: stateful login/session reuse, logout invalidation, refresh under expiry/revocation, scope on path/body/stored identity, role gates without header override, membership suspension, alert ownership, pre-planting never actuates, open field never vents, explicit-event lifecycles, reserved vs delivered vs uncertain water, window A/B independence, capture vs receipt vs job, abstain without label, alert conflicts, pause/recovery, duplicate idempotency, local-only reset, fixture selection unable to bypass state. Controls 17, 22 and 37–40 additionally refuse: production approval claims, `MOCK_ONLY`-label removal, 200 on an invalid operation, a physical-success inference from `202`, a diagnosis presented for a receipt, and any live fallback.

## §8 Independent qualification and tests (requirement: independent control layer plus pytest)

| Layer | Result |
|---|---|
| `conformance/validate_cp02b_r2b.py` | `43/43` controls, `8` closures, `18` discriminators, verdict `R2B_QUALIFIED` |
| `conformance/journey_runner_cp02b_r2b.py` | `6` journeys, `12` lifecycle scenarios, `208` steps, `0` failing, `PASS` |
| `conformance/test_cp02b_r2b.py` | `16 passed` |
| `conformance/catalog_runner_cp02b_r2a.py` (rerun) | `263` attempted, `255` matched, `8` replay-only, `0` failed, `263` schema-validated, `9/9` observed, `99` generated checks with `91` passing, `CATALOG_HTTP_QUALIFIED` |
| `conformance/validate_cp02b_r2a.py` | `19/19` retained |
| whole `conformance/` suite | `15 failed, 83 passed` |

The `15` failures are the `14` R1B integrity checks and `1` CP01-R4 transfer-inventory check: they assert earlier checkpoints' identities and inventories and already failed at the R2A baseline (`16 failed, 66 passed`). `0` new failures were introduced; `17` tests newly pass (16 R2B cases plus `test_cp01_r4_conformance.py::test_credentials_and_exclusive_p2_scope`, which the refreshed manifest made consistent). They are classified in `evidence/cp02b-r2b/execution-results.json`, not repaired: rewriting them would falsify published records.

## §9 Documentation and scenario matrix (requirement: a published matrix, not a stub)

- `mock/SCENARIO_MATRIX.md` — journeys (environment, stage, selection, steps, session, ordered requests, presentation outcome, failure branches, final state, unavailable surfaces), lifecycle scenarios, the eighteen discriminators, the eight closures and the residual limits.
- `mock/README.md` — rewritten for the two-mode adapter: selectors, surfaces, check order, lifecycle vocabulary, quantities, determinism, measured qualification state, boundaries. It no longer says R2 is incomplete, and it still says `MOCK_ONLY`, `production_approved: false`, `live_fallback: false`.
- `integration/ENVIRONMENT_CONFIGURATION.md` — mode negotiation, local-only state control, integrator rules (no DTO shipping, no physical inference from `202`, no job identity in a receipt, caching is Flutter's obligation, no live fallback).
- `FLUTTER_TEAM_IMPLEMENTATION_AND_INTEGRATION_GUIDE.md` — the progress section now states what R2B qualifies and what it does not; section 10 stays reserved and R3 has not started.

## §10 Mock-only honesty and boundaries (requirement: never invent backend behaviour or physical quantities)

Every scenario response is validated against `mock/scenario-schemas.json` (`urn:agrisense:p2:mock:scenario`, `MOCK_ONLY`, `x-production-approved: false`) before send, exactly like contract responses. Mutations change in-memory synthetic state only; there is no device, no actuation, no model execution and no live backend. No header enables a fallback. Unknown water, unmeasured tank level, unavailable climate values and undiagnosed captures stay `null`, `NOT_APPLICABLE`, `INCONCLUSIVE` or `NOT_DIAGNOSED_RECEIPT_ONLY`. No CO2/PPFD/Iglob derivation, no litres from uncalibrated pulses and no position from PWM exist anywhere in the adapter.

## §11 Transfer inventory and integrity

`conformance/package_cp02b_r2b.py` derives `evidence/cp02b-r2b/transfer-inventory.json` from the entry commit `c04f1519…` (Git blob SHA-1 per path, self-referential records excluded) and rewrites `manifests/artifact-manifest.json` for the R2B package (`566` artifacts, SHA-256 and Git blob each, manifest excluded from itself). `--check` re-derives both documents and exits non-zero on any drift. Package-wide SHA-256 values are recorded for every artifact, so a reviewer can detect any post-report edit with a single command.

## §12 Deviations and gaps, stated rather than hidden

- Lifecycle enum has no `PENDING`, `DENIED`, `STOPPED` or `EXPIRED` stage; the mapping is documented and a compatibility proposal is deferred.
- The upload contract is receipt-only by construction, so the mock exposes the inference job identity on a mock-only surface instead of inventing a field in a proposed contract.
- The pause contract reports only `PAUSED`; recovery is a mock-local `RESUME` event observed through `automation/status`.
- Degraded/offline behaviour is documented as a read-only outcome; caching and retry queues are not implemented or claimed.
- Eight replay-mode catalogue entries remain explicit `REPLAY_ONLY` dispositions; the stateful counterparts are a different surface.
- No mobile connectivity qualification, TLS, staging endpoint or credential exists in this package.

## §13 Acceptance state, campaign split and next action

| Flag | Value |
|---|---|
| `R2` mock qualification scope | complete and measured |
| `lane_accepted` | `false` |
| `project_accepted` | `false` |
| `external_team_released` | `false` |
| `merge_performed` | `false` |
| `production_approved` | `false` |

Campaign split: `CP01` (runtime/observability) and `CP02` (`A` business contract, `B` proposed screens/contracts/schemas/fixtures/mock) remain separate campaigns; `CP03` (integration chapters) has not started. Within `CP02B`, `R1A` (field mapping), `R1B` (proposed schema package), `R2A` (replay mock contract qualification) and `R2B` (this package) are separate checkpoints with separate entries and separate inventories; none rewrites another.

Next action: central review of `evidence/cp02b-r2b/`. No R3 or CP03 work may begin from this checkpoint, and nothing here authorises a commit, push, merge or release.
