# A4 Flutter Package — Error & Retry Guidance (based on actual R12 support)

Baseline `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d`. Guidance derives from handler source, **not**
from the assumption that every POST is safely retryable.

## 1. Error classification at R12 (must stay distinct in UI)

| Class | HTTP | Source evidence | Client behavior |
|---|---|---|---|
| Validation (stock FastAPI) | 422 `{"detail":[...]}` | `api/app.py:1124-1143` controlled handler; non-finite floats sanitized to controlled 422 | Fix input; do not retry blindly |
| Domain validation / conflict | 422 `{detail:string}` | e.g. `CreatePumpOperationIn` strict validators; `PumpSimulationError` non-409 branch (`api/app.py:919-923`) | Show message; correct payload |
| Auth denial | 403 | trusted-adapter token missing/invalid/unconfigured (`api/app.py:727-745`) | Never retry with a guessed token; surface provisioning need |
| Not found | 404 | unknown operation (`api/app.py:983-985`), unknown crop profile; vent unknown **and foreign-scope** override ids share one controlled 404 (CP04A-R3, `api/app.py:1993-1999`) | Do not probe; foreign-scope data is never disclosed |
| Conflict / readiness | 409 | cycle buffer not ready or stale (`api/app.py:2402-2429`); pump duplicate/active-operation (`api/app.py:919-921`); terminal/version-mismatch transitions (`api/app.py:963-968`) | Re-read state; do not force |
| Known unavailable | 503 | `TrustedTimezoneUnavailable`, `PersistenceError`/sqlite, `DiseaseComponentUnavailable`, `PumpSimulationError` service branch | Degrade the affected branch only; independent branches remain valid |
| Internal failure | 500 | "Internal cycle failure" (`api/app.py:2657`), "Internal irrigation service failure" (`api/unified_workflow.py:1414-1415`), sanitized disease 503 (`agrisense/api.py:98-101`) | Report as internal error; **never** display as ordinary unavailability or success |
| Cadence restart | 202 | readings batch restart acknowledgment (`api/app.py:2299-2308`) | Not an error: batch stopped; earlier samples may be discarded; re-plan cadence |

Degradation inside a 200 response is explicit, e.g. workflow `status=monitoring_partial_*`,
`skipped_components`, ventilation `failure_kind=service_unavailable|internal_error`,
`failure_kind` + `reason` fields. A 200 with a degraded block is **not** full success.

## 2. Idempotency & retry safety by endpoint class (actual R12 support)

| Class | Endpoints | Idempotency at R12 | Retry guidance |
|---|---|---|---|
| Read-only GET | health, config, registries, workflow/plan, workflow/dependencies, integration/status, components, irrigation/state (GET), pump/vent GETs, accounting | n/a (read-only by contract; irrigation GET can never rewrite history) | Safe to retry with backoff |
| Stateless computation POST | `/api/v1/workflow/evaluate`, `/api/v1/workflow/monitor` | No idempotency key, but evaluation is request-scoped; weather provider may be re-queried | Retry safe with backoff; avoid tight retry loops when a live weather provider is configured (rate/latency) |
| Event-scoped mutation POST (server dedup) | pump create/transitions, vent initialize/create/transitions/safety, irrigation confirmed-dose | **Idempotent by `event_id`** (pump: "Transactional, idempotent by event_id"; duplicate → `status: already_exists/duplicate`); `expected_version` guards replay/concurrency on transitions | Safe to retry **with the same `event_id`/`expected_version`**; a conflict response (409/422) means re-read state — do not invent a new event_id to force through |
| State-mutating POST without idempotency key | `/api/v1/readings`, `/api/v1/readings/batch`, `/api/v1/cycle`, `/api/v1/pre-planting/evaluate`, irrigation state PUT (trusted), registry PUT/DELETE/POST-reload | No dedup key at R12 | **Do not blind-retry.** A retried reading can duplicate a buffer sample or trigger another cadence restart; retried cycle re-runs the full pipeline. Use 202/422/409 responses to decide; surface failures to the user |
| Multipart image POST | `/api/v1/disease/predict` | No dedup; re-upload re-runs validation+inference | Retry only on transport failure with user awareness; 415/422 are input errors, 503 known-unavailable |

## 3. Migration-relevant contract corrections (R11/R12, reflected here)

- Scope omission/`null` is the only documented absence; **blank/non-string scope values are rejected
  (422)**, never defaulted (R11 malformed-scope fixes; R12 nested-null workflow scope policy fix).
- Documented null vs invalid internal null: ventilation degradation distinguishes
  `service_unavailable` from `internal_error`; confirmed-dose distinguishes 422 input/conflict,
  503 unavailable, 500 internal.
- Freshness: cycle requires 6 readings within `MAX_INPUT_AGE_SECONDS=600` (−30 s clock lead);
  future-dated or naive `local_datetime` on irrigation state GET → 422; rollover uses the trusted clock only.
- Boolean coercion boundaries: pump/vent models use **literal `true`** double opt-in (strict mode);
  `expected_version`, `month`, `low_tank_pct`, vent measurement `value` reject booleans/numeric
  strings/non-finite values before coercion. **R13 pending:** the residual `bool(require_flow_feedback)`
  coercion at `api/app.py:~889` (and `api/unified_workflow.py:~745/763`, `services/pump_simulation.py:~1148`)
  is an approved R13 correction target — it is NOT part of the R12 contract; clients must not rely on
  truthy-string behavior either way.

## 4. Prohibited client behaviors

- No client-side recomputation of scientific rules, unit conversions, VPD/DLI/flow math, or VWC scaling.
- No conversion of `unknown`/`unavailable` into `0`, `ok`, or success states.
- No automatic retry that could duplicate irreversible effects; no retry storms on 5xx.
- No treating 202 cadence-restart as success of the unprocessed remainder.
- No actuation affordances: at R12 nothing in the API actuates hardware; UI must not imply physical control.
