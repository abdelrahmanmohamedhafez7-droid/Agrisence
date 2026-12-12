# CP02B-R2B scenario matrix — stateful scenario mode (MOCK_ONLY)

`mock/scenarios.json` version `2.0.0` holds ordered, runnable synthetic journeys. Every step is a real loopback HTTP request to `mock/server.py` in scenario mode; no step reads a fixture directly, no step replays a recorded refusal. Verified results: `conformance/journey_runner_cp02b_r2b.py --json evidence/cp02b-r2b/journey-results.json` → 6 journeys, 12 lifecycle scenarios, 208 requests, 0 failing steps; `conformance/validate_cp02b_r2b.py` → 43/43 controls, `R2B_QUALIFIED`.

## Journeys

| Journey | Environment / stage / selection | Steps | Synthetic session and scope | Ordered requests | Presentation outcome | Failure branches | Final state | Unavailable |
|---|---|---|---|---|---|---|---|---|
| `J1` | open field / pre-planting / selected crop | 10 | `usr-farmer-01` OPERATOR, `farm-nile-delta-01`, `unit-open-field-01`, `cs-lettuce-2026a` | state setup → login → memberships → farms → units → crop sessions → pre-planting persist (`201`) → irrigation intent refused → ventilation refused → final state | one crop card with suitability and limiting factors; the ranked list is collapsed; persistence is the only side effect | `E1` irrigation refused (pre-planting never actuates), `E2` ventilation refused (no windows in an open field) | scheduler `RUNNING`, no operation, one persisted record | greenhouse ventilation, pump/valve actuation, climate forecast, disease inference |
| `J2` | open field / pre-planting / ranked alternatives | 9 | same session and unit | state setup → login → memberships → farms → units → crop sessions → pre-planting persist (`201`, ≥2 ranked alternatives asserted) → irrigation refused → final state | ranked list with deterministic ranks and 0-100 coverage-adjusted scores (never a probability claim), no client-side re-ranking, persistence only after confirmation | `E1` irrigation refused | scheduler `RUNNING`, no operation, one persisted record | greenhouse ventilation, pump/valve actuation, client-side crop ranking |
| `J3` | open field / existing cultivation | 21 | same session, open-field unit, outdoor session template (`rule3 NOT_APPLICABLE`) | state setup → login → memberships → farms → units → crop sessions → telemetry history → scheduler jobs → alerts → irrigation intent (`202`, `REQUESTED`) → `AUTHORIZE` → operation read (`RESERVED`) → `DISPATCH`/`ACKNOWLEDGE`/`CONFIRM` → operation read (`KNOWN` delivery) → telemetry → stop of a terminal intent refused → ventilation refused → automation status → final state | R3 monitoring, R4 irrigation records and the optional R5 advisory stay separate; acceptance is never presented as delivery; delivered volume appears only at `CONFIRMED` | `E1` stop of a terminal intent → `409 CONFLICT`, `E2` ventilation refused | irrigation `CONFIRMED`, windows none, scheduler `RUNNING` | greenhouse ventilation, rule3 ventilation, greenhouse climate prediction, live pump actuation |
| `J4` | greenhouse / pre-planting / selected crop | 12 | `usr-farmer-01`, `unit-greenhouse-01`, `cs-tomato-2026a` | state setup → login → memberships → farms → units → crop sessions → pre-planting persist (`201`) → camera capture → `CAPTURE` event → irrigation refused → ventilation refused → final state | selected crop card, capture offered as synthetic scouting input only, no control before an active session | `E1` irrigation refused, `E2` ventilation refused | no operation, `cap-0001 CAPTURED` | pump/valve actuation, window A/B actuation, climate-cycle actuation |
| `J5` | greenhouse / pre-planting / ranked alternatives | 15 | same session and unit | state setup → login → memberships → farms → units → crop sessions → pre-planting persist (`201`, ranked) → capture → `CAPTURE` → upload receipt (`201`, receipt-only) → inference `RUN`/`SUCCEED INCONCLUSIVE` → disease job read → irrigation refused → final state | ranked list, capture and receipt are not a diagnosis, abstained inference shows `INCONCLUSIVE` with no label, no confidence, no prescription | `E1` irrigation refused | no operation, `job-0001 SUCCEEDED/INCONCLUSIVE` | pump/valve actuation, window A/B actuation, client-side crop ranking |
| `J6` | greenhouse / existing cultivation | 41 | same session, `unit-greenhouse-01`, `cs-tomato-2026a` | state setup → login → memberships → farms → units → crop sessions → automation status → scheduler jobs → irrigation intent (`202`) → `AUTHORIZE`→`CONFIRM` → window A intent → window B intent (`CLOSED`) → A `AUTHORIZE…CONFIRM`, B `AUTHORIZE…FAIL` → both reads → capture → `CAPTURE` → upload (`201`) → inference `RUN`/`SUCCEED CLASSIFIED` → job read → alerts → acknowledge → resolve → second resolve refused → pause → automation status → `RESUME` → automation status → preferences → report export → final state | five irrigation stages are distinct; A confirmed while B failed; capture ≠ receipt ≠ diagnosis; a classification always carries its development-only model status and no prescription; pause and recovery are explicit states | `E1` window B fails while A succeeds, `E2` resolving a resolved alert → `409 CONFLICT`, `E3` maintenance pause blocks automation until recovery | irrigation `CONFIRMED`, window A `CONFIRMED`, window B `FAILED`, scheduler `RUNNING`, `alt-0002 RESOLVED` | live pump actuation until commissioned, live window actuation until commissioned, climate model for unconfigured crops |

"Selected" and "ranked" are different presentations of the same pre-planting contract: `J1`/`J4` collapse the list to one crop card, `J2`/`J5` present the full ranked list and assert at least two entries. Open-field and greenhouse journeys never share units, session templates or ventilation affordances. `J3` and `J6` keep the R3/R4/R5 outcomes separate and are not the same journey in two colours.

## Lifecycle scenarios

| Id | Property | Steps |
|---|---|---|
| `L1` | a pending submission is not physical confirmation (`REQUESTED`, reserved water, no delivery) | 5 |
| `L2` | successful progression to `CONFIRMED` with measured delivery | 8 |
| `L3` | failure leaves delivered water unknown, uncertain = reserved | 7 |
| `L4` | stop before delivery cancels without inventing a measurement | 6 |
| `L5` | expiry yields `UNKNOWN` | 7 |
| `L6` | duplicate transition on a terminal operation is refused | 9 |
| `L7` | window A confirmed while window B fails | 13 |
| `L8` | window A fails while window B confirms | 13 |
| `L9` | window A pending while window B is confirmed | 11 |
| `L10` | both windows unknown | 12 |
| `L11` | a refused actuation creates no operation | 4 |
| `L12` | capture and receipt identities must agree (`422 INVALID_INPUT`, `404 RESOURCE_NOT_FOUND`) | 5 |

## Eighteen stateful discriminators

Declared in `mock/scenarios.json` and exercised by the controls and journeys: stateful login → session reuse; logout invalidation; refresh under expiry/revocation; scope checked on path, body and stored identity; role gates with no header override; membership suspension; alert ownership; pre-planting never actuates; open field never vents; explicit-event lifecycles; reserved vs delivered vs uncertain water with unknown preserved; window A/B independence; capture vs receipt vs inference job; abstain without a label; alert acknowledge/resolve conflicts; pause and recovery; duplicate idempotency; local-only reset; fixture selection unable to bypass state.

## Former replay-only cases (closed by state, not by fixtures)

| Case | Scenario condition | Observed |
|---|---|---|
| login refusal | wrong synthetic credential | `401 INVALID_CREDENTIALS`; the correct credential returns `200` |
| refresh refusal | `session-expired` precondition | `401`; reset restores `200` |
| logout scope refusal | `session-other-owner` | `403 UNAUTHORIZED_SCOPE`; the owner gets `200` |
| farms list refusal | `membership-suspended` | `403 UNAUTHORIZED_SCOPE`; reset restores `200` |
| memberships refusal | `membership-suspended` | `403 UNAUTHORIZED_SCOPE`; reset restores `200` |
| alert acknowledge refusal | `alert-foreign-owner` | `403 UNAUTHORIZED_SCOPE`; the owner gets `200` |
| alert resolve refusal | `alert-foreign-owner` | `403 UNAUTHORIZED_SCOPE`; the owner gets `200` |
| component rollout refusal | `farmer-role` | `403 UNAUTHORIZED_SCOPE`; `OPERATOR` gets `200` |

Each pair is state-dependent in both directions, so the refusal cannot be a fixture choice; `X-Mock-Fixture` in scenario mode is refused outright.

## Residual limits, stated not hidden

- The proposed lifecycle enum has no dedicated `PENDING`, `DENIED`, `STOPPED` or `EXPIRED` stage. They are expressed as `REQUESTED`/`CANCELLED`/`UNKNOWN` plus refusal codes, and the mapping is documented here instead of editing an approved-but-proposed schema. A compatibility proposal is out of scope for R2B.
- The upload contract is receipt-only by construction: it cannot carry an inference identity, so the mock keeps the job identity in synthetic state and exposes it through `/mock/scenario/lifecycles/{id}`. A client must not expect a job id in the upload response.
- The pause contract reports only `PAUSED`; recovery is a mock-local `RESUME` event observed afterwards through `automation/status`. A real resume contract is not proposed yet.
- Degraded/offline behaviour is documented as a read-only outcome only. Offline caching, retry queues and connectivity are Flutter's obligation and are **not** implemented or claimed here.
- Eight catalogue entries remain explicit replay-only disposals in replay mode (documented in `evidence/cp02b-r2b/catalog-rerun.json`); their stateful counterparts are covered by scenario mode, which is a different surface and not a replacement for the recorded payload.
- No scientific value is computed anywhere: no CO2/PPFD/Iglob derivation, no litres from uncalibrated pulses, no tank percentage from float switches, no position from PWM. Unknown stays unknown.
