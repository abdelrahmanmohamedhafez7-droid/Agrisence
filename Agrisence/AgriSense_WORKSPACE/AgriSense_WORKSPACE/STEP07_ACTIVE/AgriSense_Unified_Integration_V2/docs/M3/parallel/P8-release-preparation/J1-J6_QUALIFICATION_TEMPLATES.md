# J1–J6 integrated workflow qualification templates

**Source authority:** journey definitions are taken from the Dec 11 Central handoff (pinned under `SOURCE_INVENTORY.json`) and reconciled against the six plan entries in `config/workflow_graph.json` plus `services/workflow_graph.py` at the CP03 accepted source subject. The handoff describes target product journeys; CP04 did not run or accept these end-to-end journeys. Each row is a future evidence template with blank actual result fields. Keep source inspection, mock acceptance and integrated executable evidence separate.

## Shared execution record (copy for every J)

| Field | Fill at authorized run |
|---|---|
| Journey / case ID | `J__-TC__` |
| Exact repository / commit / tree / manifest digest | `TBD` |
| Runtime, OS, exact Python/native dependencies, model artifact IDs | `TBD` |
| Client build/commit and API/interface version | `TBD` |
| DB engine/schema/fixture identity; synthetic or owner-approved | `TBD` |
| Input evidence and provenance; timestamps, units, scope, calibration | `TBD` |
| Exact command/runner, collected test IDs, stdout/stderr log identities | `TBD` |
| Expected result and explicit forbidden side effects | `TBD` |
| Actual result, persisted evidence IDs, screenshots/recording digest | `TBD` |
| Passed/failed/skipped/not-run; deviation and defect reference | `TBD` |
| Reviewer/owner approval and acceptance boundary | `TBD` |

### J1 — Open field, selected-crop evaluation

**Handoff flow:** Rule 1 soil evidence → weather context → Rule 2 selected-crop assessment. No automatic actuation, camera or forecast requirement. Source graph: `open_field:plant_selected_crop`.

Cases: valid scoped inputs; missing/invalid soil feature; missing/unavailable weather; supported vs unsupported crop; unknown crop; feature unit/quality/provenance mismatch; altered model/rule digest; stale context; request replay; unauthorized scope. Assert selection vs recommendation semantics, coverage/missing evidence explicitly, correct provenance/version, refusal of unsupported values, stable history and no command/actuation. **Not** a measured probability of success.

### J2 — Open field, crop recommendation

**Handoff flow:** Rule 1 + weather → Rule 2 ranking. Coverage and missing criteria explicit, not success probability. Source graph: `open_field:recommend_crop`.

Cases: ranking over explicit eligible catalog; partial evidence/coverage; invalid input; unavailable weather; unsupported profile; each candidate-specific missing value; deterministic tie handling if contract defines it; client/server parity; unauthorized cross-scope request. Assert ranking and evidence coverage reflect server rules, unknowns do not become zero, no unapproved crop/model fallback and no planting or actuation effect.

### J3 — Open field, monitor an existing crop

**Handoff flow:** soil/nutrition/texture and weather; optional independent Rule 4; optional disease model + Rule 5. No greenhouse climate forecast/ventilation; optional failure isolated. Source graph: `open_field:monitor_existing_crop`.

Cases: stable Rule 1 inputs; optional Rule 4 absent/invalid; image omitted, malformed, oversized, valid supported crop; model artifact unavailable; disease output unavailable; old/stale readings; restart; one optional branch fails while independent branch returns. Assert no Rule 2 rerun, no greenhouse climate/vent path, no fabricated diagnostics, Rule 5 remains advisory, and image upload is not described as durable capture evidence.

### J4 — Greenhouse, selected-crop evaluation

**Handoff flow:** Rule 1 + indoor observations/outdoor context → Rule 2. No pre-plant automation. Source graph: `greenhouse:plant_selected_crop`.

Cases: indoor observation completeness and validity; exact units/feature contract; outdoor context unavailable; crop-specific suitability; contradictory or stale data; missing required sensor; registry/version mismatch. Assert correct greenhouse graph, explicit unavailable/degraded state, no climate forecast or command side effect before planting, and no hidden model fallback.

### J5 — Greenhouse, crop recommendation

**Handoff flow:** Rule 1 + observations/context → Rule 2 eligible-crop ranking. Incomplete evidence must not become planting clearance. Source graph: `greenhouse:recommend_crop`.

Cases: candidates with complete, partial and invalid indoor/outdoor evidence; required-sensor absence; unknown crop; changed registry version; scoped tenant/farm/plot; client refresh during registry update. Assert ranking/caveats/coverage are visible, required missing evidence blocks unsupported conclusions, no planting permission or physical side effect.

### J6 — Greenhouse, monitor existing crop

**Handoff flow:** Rule 1/nutrition/texture; supported climate model → Rule 3 → ventilation advisory; independent Rule 4 → pump advisory/simulation; optional camera → disease → Rule 5; alerts/history. Every branch can be available, unavailable or degraded; no unsupported crop fallback. Source graph: `greenhouse:monitor_existing_crop`.

Cases: Rule 3 supported vs unsupported crop/model; time window coverage; missing/invalid/stale observations; independent Rule 4 success/failure; separate window resources; camera image/prediction branch absent, invalid or unsupported; registry swap; repeat request; process restart; offline node; transport ACK without result; result without physical feedback; notification provider unavailable. Assert branch independence, correct source/model/rule versions, explicit unknown/stale, no inferred stopped/position/flow, no real pump/window actuation, no completed alert unless delivery evidence exists, and durable histories only when actually implemented/approved.

## Journey acceptance gate

All six integrated executable routes must run from the approved client/GUI against the same central contract/service and exact immutable release subject, without Swagger/manual backend-only substitution. Record source, test list, runtime, DB, fixture, request/response, durable state and logs. Cross-client journeys must confirm same policy/version. Attach actual logs and hashes before reviewer signature. `MOCK_ONLY`, source validation or endpoint-only tests do not satisfy this gate. Current status for each journey: `NOT_EXECUTED / PENDING_CENTRAL_INTEGRATION`.
