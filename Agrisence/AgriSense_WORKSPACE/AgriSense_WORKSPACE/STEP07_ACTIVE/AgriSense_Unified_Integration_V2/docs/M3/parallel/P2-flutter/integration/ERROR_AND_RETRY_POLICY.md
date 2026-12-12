# Error and retry policy — normalized Flutter failure model (CP02B-R3)

Applies to both surfaces: the 57 current routes (FastAPI-shaped failures, no envelope) and the 27 proposed contracts (enveloped `failure`/`unavailable` bodies). The adapter normalizes both into one `AppFailure` hierarchy (`integration/FLUTTER_ADAPTER_CONTRACT.md` §10) without changing what the server actually said. No policy in this document has been executed in Flutter; the wire behaviour it describes was measured against the mock and the pinned observations.

## 1. Non-negotiable rules

1. **No blind retry of a physical operation intent.** `G02-PUMP-INTENT-V1`, `G02-PUMP-STOP-V1`, `G02-VENT-INTENT-V1`, `G03-CAMERA-CAPTURE-V1`, `G03-IMAGE-UPLOAD-V1` and `G06-PREPLANT-PERSIST-V1` are never re-sent automatically.
2. **No offline actuator command queue.** When offline, mutation controls are disabled with `offline_no_commands`. Nothing is stored for later replay.
3. **No optimistic physical confirmation.** A `202`/`201` updates the operation to "submitted"; it never renders delivered water, an open window or a diagnosis.
4. **Unknown stays unknown.** `delivered_ml: null` renders "unknown", never `0`. A missing sensor point renders a gap, never `0 °C`.
5. **No meaning-changing fallback.** A declared wire code maps to exactly one `AppFailure`; an unmapped code becomes `UnmappedWireFailure` carrying the code and status. A generic "Something went wrong" may never replace a contract-specific refusal.
6. **Version mismatch is a refusal.** If `contract.contract_version`/`schema_version` differ from the pinned versions, the response is discarded and `VersionIncompatible` is shown. Silent downgrade, best-effort parsing and "probably fine" are forbidden.
7. **Definite failure and unknown delivery are different outcomes** and must look different in the UI.

## 2. Wire code inventory (measured)

`contracts/proposed/contract-index.json` declares exactly these failure codes across the 27 contracts, and two unavailable codes on every contract:

| Wire code | Declared by | HTTP | Meaning | Retryable (policy) |
|---|---|---|---|---|
| `INVALID_INPUT` | 27/27 | 422 | request schema violation, with `/body/…`, `/query/…`, `/headers/…` pointers | no |
| `INVALID_CREDENTIALS` | 1 (`login`) | 401 | wrong synthetic credential | no (the user edits the form) |
| `UNAUTHENTICATED` | 25/27 | 401 | missing/expired/unusable session | once after a successful refresh |
| `SESSION_EXPIRED` | 1 (`refresh`) | 401 | refresh token no longer valid | no (sign in again) |
| `UNAUTHORIZED_SCOPE` | 24/27 | 403 | outside the session's farm/unit/window scope, or role not permitted | no |
| `RESOURCE_NOT_FOUND` | 21/27 | 404 | addressed record does not exist (or is not yours) | no |
| `UNSUPPORTED_CAPABILITY` | 27/27 | 409 | the capability is not offered (e.g. federated SSO, a control on this unit) | no |
| `CONFLICT` | 10/27 | 409 | terminal state, duplicate resolve, impossible transition | no |
| `DUPLICATE_OPERATION` | 13/27 | 409 | same idempotency key, same operation already recorded | no (treat as success-of-submission) |
| `PROVIDER_DEGRADED` | 27/27 (unavailable) | 503 | advisory provider degraded; reads can still work | yes, bounded |
| `SERVICE_UNAVAILABLE` | 27/27 (unavailable) | 503 | dependency unavailable | yes, bounded, honour `retry_after_seconds` |

Mock-only protocol failures use a separate schema (`urn:agrisense:p2:mock:protocol-error:1.0.0`) and are never produced by a real service; treat them as transport bugs, report them, do not map them onto product outcomes.

## 3. Normalized failure taxonomy

| Case | Wire signal | `AppFailure` | UI state | Automatic retry |
|---|---|---|---|---|
| Invalid input | 422 `INVALID_INPUT` with pointers | `InvalidInput(pointers)` | inline field errors, form stays | no |
| Current-route validation | 422 FastAPI `detail[{loc,msg,type}]` | `InvalidInput` (normalized pointers) | inline field errors | no |
| Authentication failure | 401 `INVALID_CREDENTIALS` / `UNAUTHENTICATED` | `Unauthenticated` | sign-in screen, no data | refresh once, then stop |
| Session expired | 401 `SESSION_EXPIRED` | `SessionExpired` | sign-in with "session ended" banner | no |
| Unauthorized scope | 403 `UNAUTHORIZED_SCOPE` | `ForbiddenScope` | scope error panel; scope selector offered | no |
| Missing resource | 404 `RESOURCE_NOT_FOUND` | `NotFound` | "no longer available", refresh list | no |
| Unsupported capability | 409 `UNSUPPORTED_CAPABILITY` | `UnsupportedCapability(capability)` | feature disabled with reason | no |
| Version incompatibility | `contract_version`/`schema_version` ≠ pin | `VersionIncompatible(expected, observed)` | blocking "update required" panel | no |
| Conflict | 409 `CONFLICT` | `Conflict` | terminal-state message with the record | no |
| Duplicate operation | 409 `DUPLICATE_OPERATION` | `DuplicateOperation` | show the existing operation as submitted | no |
| Unavailable service | 503 `SERVICE_UNAVAILABLE` | `ServiceUnavailable(retryAfter)` | inline retry banner, cached reads stay visible with "as of" | yes, bounded |
| Provider degraded | 503 `PROVIDER_DEGRADED` | `ProviderDegraded` | advisory section unavailable, rest of screen works | yes, bounded |
| Network timeout | no response within `requestTimeout` | `TransportFailure(timeout)` | offline/timeout banner; reads from cache marked stale | yes for reads only |
| Offline | socket/DNS failure, connectivity monitor | `TransportFailure(offline)` | offline banner; mutations disabled | no mutations, ever |
| Missing or stale data | `null`, absent key, `quality: MISSING/UNCERTAIN` | not a failure; `Unknown`/`NotApplicable` value | "not available" per field + "as of" marker | no |
| Unknown operation outcome | read after submit fails repeatedly | `UnknownOutcome(operationId)` | "outcome unknown — do not repeat" with the operation id | polling stops |
| Unmapped declared code | code not in §2 | `UnmappedWireFailure(code, status)` | generic failure with the code visible | no |
| Cancellation | user leaves or cancels | not a failure | polling stops; operation continues server-side | n/a |

## 4. Normalizing current-route failures

The pinned backend returns `{"detail": [...]}` (or `{"detail": "…"}`). The transport boundary converts it once:

- `detail[].loc` → pointer string `/body/<field>` (a `loc` of `["body","x"]` becomes `/body/x`).
- `type` values observed: `extra_forbidden`. Others are passed through unchanged.
- Status 422 → `InvalidInput`; 404 → `NotFound`; 500 → `ServiceUnavailable` (not a contract failure).
- No current route declares authentication or scope, so `401`/`403` from a current route means infrastructure (proxy/gateway), not G01 authorization.

The normalized failure keeps `detail[].type` verbatim in `UnmappedWireFailure.rawType` when it is not recognized; it is never renamed.

## 5. Retry policy

**Safe reads** (`GET` on the 19 read-only proposed contracts and the consumer-eligible current GETs):

- Up to 3 attempts total, backoff 250 ms → 500 ms → 1 s, with ±20 % jitter.
- Retry only on: timeout, connection reset, `SERVICE_UNAVAILABLE`, `PROVIDER_DEGRADED`.
- Never retry: `INVALID_INPUT`, `UNAUTHENTICATED` (unless the refresh succeeded), `UNAUTHORIZED_SCOPE`, `RESOURCE_NOT_FOUND`, `UNSUPPORTED_CAPABILITY`, `CONFLICT`, `VersionIncompatible`.
- `Retry-After` / `retry_after_seconds` wins over the backoff schedule.
- Serve cached data with an "as of" marker while retrying; do not blank the screen.

**Mutations** (idempotent per `contracts/proposed/contract-index.json`, 13 contracts):

- The client generates the `X-Idempotency-Key` once per logical operation and reuses it for every attempt, including after a timeout.
- Retry only when: the request never received a response (timeout/connection error) **and** the contract is marked idempotent **and** the user explicitly chose "retry submission".
- On `DUPLICATE_OPERATION`, treat the submission as already recorded and re-read the operation record.
- Never retry `CONFLICT`, `UNSUPPORTED_CAPABILITY`, `UNAUTHORIZED_SCOPE` or `InvalidInput`.

**Non-idempotent mutations**: the 14 GET-only contracts are not mutations at all; the remaining mutations without `idempotent: true` are none in this catalogue, so the rule reduces to "idempotent or not offered".

**Session refresh** (`G01-AUTH-REFRESH-V1`):

- One in-flight refresh at a time (single-flight); concurrent 401s queue behind it.
- After a successful refresh, retry the original request **once**.
- If refresh fails with `SESSION_EXPIRED`, sign out, clear the read cache and secure storage, and route to sign-in.
- Never refresh in a loop; never refresh on `UNAUTHORIZED_SCOPE` (a refresh cannot grant scope).

## 6. Reconciliation after a mutation

1. Submit → record the returned id (`intent_id`, `capture_id`, `receipt_id`).
2. Poll the authoritative record (`operation read`, `G03-CAMERA-CAPTURE-STATUS-V1`, `G03-DISEASE-JOB-V1`, `G04-ALERTS-LIST-V1`) with bounded backoff: 2 s, 4 s, 8 s, 15 s, then 15 s, at most 10 attempts.
3. Stop polling at a terminal stage (`CONFIRMED`, `FAILED`, `UNKNOWN`, `CANCELLED`, `RESOLVED`, job `SUCCEEDED`/`FAILED`).
4. If polling exhausts, show `UnknownOutcome` with the operation id and instructions — never "failed", never "done".
5. If the response to the submit itself was lost, reconciliation starts with a read using the idempotency key or the operation id; a second submission is only allowed with the **same** key.

## 7. Pending, refusal and terminal presentation

| Situation | Required UI |
|---|---|
| Submitted (`202`, stage `REQUESTED`) | "request sent — not confirmed"; the accepted id is visible; only the authorized volume is shown, never a delivered one |
| Authorized / dispatched / acknowledged | stage stepper with real timestamps from `lifecycle.timestamps`; unknown steps greyed |
| Confirmed | delivered volume with its unit, timestamp, and the source record id |
| Failed / expired | "outcome unknown" with `uncertain_ml` and "do not repeat automatically" |
| Refused (403/409/422) | the declared code and message, mapped to a human explanation; the control stays visible and disabled |
| Paused | scheduler `PAUSED`, `paused_until_utc`, no automation claims until a later status read confirms recovery |
| Degraded provider | advisory section unavailable; the rest of the screen keeps working |

## 8. Cancellation and lifecycle

- Cancelling a poll or leaving a screen stops only the client-side polling.
- `G02-PUMP-STOP-V1` is the only way to request a stop, and it is refused (`409 CONFLICT`) once the intent is terminal.
- A cancelled screen must not later "complete" silently in the background; if the user returns, the record is re-read from the server.

## 9. Diagnostics and redaction in failures

- Show: contract id, declared code, HTTP status, correlation id, and the failing pointers.
- Never show: tokens, credentials, full headers, image bytes, server stack traces, file paths.
- Report at most one line per failure: `contract=<id> code=<code> status=<n> corr=<id>`.
- A `501`/`500` on a proposed contract is a mock or service defect: log the correlation id and surface "service defect", not a product meaning.

## 10. What the tests must assert

For each failure class: the mapped `AppFailure` type, the absence of any retry, the presence of the code in the UI, and — for unknown outcomes — that no screen claims success. Use the recorded refusals in `evidence/cp02b-r3/integration-examples.json` (`SUP-01`, `SUP-02`, `SUP-10`, `SUP-11`, `SUP-12`, plus the `409` cases from J3, J6) as fixtures rather than inventing payloads.

## 11. Prohibited patterns (review checklist)

- `?? 0`, `?? false`, `?? ''` on any wire quantity or status.
- `catch (_) { return Success(default) }` anywhere.
- A retry wrapper applied to a mutation path.
- A local queue, `WorkManager` job or `shared_preferences` buffer holding an intent.
- A "try live, else mock" branch.
- A UI that renders a `202` as confirmed.
- A UI that renders `NOT_DIAGNOSED_RECEIPT_ONLY` as a diagnosis or as an error.
- A generic error string that hides the declared code.
