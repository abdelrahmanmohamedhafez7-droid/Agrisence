# G06-S02 CP00 — the evaluation-route authorization correction (record)

**Directive:** GC-G06-S02, checkpoint CP00.
**Document class:** additive candidate evidence. No acceptance flag moves.
**Entry:** `19e03f20309164fcb66937667048c501f1bce1bb` (G06-S01 CP05 publication).
**Flags carried unchanged:** `GATE_SW_ACCEPTED=FALSE`, `GATE_FULL_ACCEPTED=FALSE`, `TERM1_ACCEPTED=FALSE`,
`PHYSICAL_ENABLEMENT=FALSE`, `G03_CANONICAL_A06=OPEN_ENVIRONMENT_BLOCKED`, `G04/G05/G06` unaccepted.

Central authorized the smallest necessary correction of G06 finding **B6**:
`POST /api/v1/workflow/evaluate` accepted anonymous requests, and the historical cross-scope control
tolerated an HTTP 200.

---

## 1. What was actually wrong (measured, not inferred)

The S01 finding said "the route is unclassified in `route_policy.POLICY`, so it is reachable
anonymously". The *root cause* turned out to be one layer deeper, and correcting only the policy entry
would have been a documentation change that changed nothing:

| Observation | Measurement |
| --- | --- |
| `classify("POST", "/api/v1/workflow/evaluate")` | `None` |
| application route table | `/api/v1/workflow/evaluate` **absent** from `app.router.routes` |
| the same path, requested | `422` from the route's own body validator — i.e. served |
| the audit-routers member | `app.router.routes[n]` is a `fastapi.routing._IncludedRouter` whose `path` and `methods` are `None`; `original_router.routes` holds `evaluate` and `monitor` |

`include_router` stores a **lazy** wrapper. `RouteEnforcer._match` and `coverage_report` both iterated
`app.router.routes` only, so they never saw the two mounted routes: the middleware passed the request
through its "404/405 downstream" branch, and the census reported a clean, fully classified application
(`unclassified_count == 0`) while two of its routes were anonymous. A policy entry alone would have been
invisible to the same matcher.

## 2. The correction

Three changes, all inside the accepted G01 mechanisms. No new authentication system, no parallel
authority, no widened permission.

| Layer | Change |
| --- | --- |
| Census / matcher (`services/g01/route_policy.py`) | `iter_effective_routes()` flattens included routers and mounts (recursing through `original_router`, then any `routes`); `RouteEnforcer._match` and `coverage_report` both use it, so what the policy sees is what a request can reach. |
| Classification | `POST /api/v1/workflow/evaluate` and `POST /api/v1/workflow/monitor` are `HUMAN_PERMISSION_ENFORCED` with `workflow:evaluate` (`farm=ANY_SCOPE`): the middleware proves the permission is held *somewhere*; the handler binds it to the request's own scope. |
| Handler binding (`api/unified_workflow.py`) | `_authorize_evaluation(actor, payload)` resolves the request's effective `(farm, plot)` through the existing `_resolve_effective_scope` and calls `api_scope.require_farm(actor, "workflow:evaluate", farm, plot)` **before** `_result`, so no evaluation and no durable effect happens for a scope the principal does not hold. An unscoped (legacy) request is authorized by the permission held on one of the principal's own memberships and claims no scope. |

`workflow:evaluate` is a **reviewed role decision**, not a borrowed permission (the same shape as the CP02
alert family): evaluation writes durable scope state (the irrigation evaluation and its persisted state), so
it is an operational act. OWNER and OPERATOR hold it in their own scope; a VIEWER keeps its read routes and
is refused here. The pinned matrix in the controls proves no existing family moved.

## 3. Controls

`tests/g06/test_g06_s02_cp00_authorization.py` — **10 passed**.

| Class | Control |
| --- | --- |
| boundary | `test_the_mounted_evaluation_routes_are_governed_and_in_the_census` (census sees both routes, `unclassified_count == 0`, the middleware resolves the mounted template) |
| anonymous | `test_an_anonymous_caller_cannot_evaluate_and_nothing_durable_moves` (401 on `/evaluate` **and** `/monitor`; durable state byte-identical) |
| invalid | `test_an_invalid_session_cannot_evaluate` (401) |
| revoked | `test_a_revoked_session_cannot_evaluate` (200 → revoke → 401, on an isolated real authority) |
| cross-scope | `test_a_cross_scope_principal_is_refused_before_any_durable_effect` (403 for another farm, target state unchanged, **and** the same principal is 200 in its own scope) |
| no widening | `test_a_viewer_may_not_produce_a_durable_evaluation` (403) and `test_the_correction_did_not_widen_any_permission` (pinned matrix) |
| positive | `test_an_authorized_member_evaluates_their_own_scope`, `test_all_six_journeys_still_run_for_an_authorized_principal` (J1–J6 all 200) |
| residual | `test_an_unscoped_evaluation_is_authorized_but_claims_no_scope` (documented legacy path; a VIEWER is still refused) |

The historical finding-only assertion in `tests/g06/test_g06_cp03_journeys.py` was **replaced by the named
corrective control** `test_the_evaluation_route_refuses_an_anonymous_caller`. The S01 finding and its
evidence documents are preserved unchanged; this record is the correction.

## 4. Blast radius, measured against the unchanged candidate

Requiring a session on a route that 39 suites call could not be assumed harmless, so the affected suites were
run at the entry commit and at the correction, in a read-only worktree at `19e03f20`:

```
39 suites that call /workflow/evaluate or /monitor, plus the G01 route-coverage suites
  entry 19e03f20  →  77 failed, 1405 passed
  correct  candidate →  43 failed, 1439 passed
  NEW failures  →  0
  fixed         →  34 (they had been failing because the caller was anonymous)
```

Two follow-on corrections were needed and are part of this checkpoint:

1. Seven legacy suites built their client with `fastapi.testclient.TestClient` (no session). They now use the
   suite's real-session helper (`tests.g01_test_support.authenticated_client`) — the session is the boundary,
   not a test convenience. No production permission was changed to keep them green.
2. CP03's cross-scope journey control was made honest: `world` authenticates as the bootstrap OWNER, whose
   membership is the explicit `farm="*"` global scope (a real, revocable row), so that control can only
   assert the claimed scope and the absence of physical effect. The *refusal* is proven by the scoped
   principal control above.

## 5. What this correction does not claim

- No route was removed, no permission widened, no second authentication system introduced.
- The unscoped legacy evaluation path remains: it is authenticated and permission-checked, and it claims no
  scope. It is reported as a residual, not as a boundary that is closed.
- No change to `TRUSTED_INTERNAL_ENFORCED` device routes: `POST /api/v1/readings` still requires the
  internal adapter credential, and the six-reading climate cycle is still environment-blocked here.
- No acceptance: G06 remains unaccepted and every gate flag is unchanged.

## 6. Evidence

```
tests/g06                                              → 113 passed
  (… + test_g06_s02_cp00_authorization.py            →  10 passed)
tests/g01/test_route_coverage.py, test_resource_authorization.py → passed
affected-suite comparison (entry vs correction)        → 0 new, 34 fixed
```
