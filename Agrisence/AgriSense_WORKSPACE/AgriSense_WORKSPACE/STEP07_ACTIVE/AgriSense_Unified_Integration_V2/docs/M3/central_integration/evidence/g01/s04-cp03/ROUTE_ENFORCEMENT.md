# S04-CP03 — complete actual G01 route enforcement

The S03 candidate protected two administrative routes plus the identity routes.
That gap is closed: **every registered route is now classified and enforced**
through `services/g01/route_policy.py`, which matches requests against the
application's real route table.

## Inventory (measured, not assumed)

`coverage_report(app)` enumerates the actual route table:

| class | count |
|---|---|
| `PUBLIC_EXPLICIT` | 8 |
| `HUMAN_AUTHENTICATED` | 53 |
| `DEVICE_AUTHORITY` | 5 |
| **registered total** | **66** |
| **unclassified** | **0** |
| **unenforced protected** | **0** |

Public routes are exactly `/`, `/health`, `/api/v1/health`, `/docs`,
`/docs/oauth2-redirect`, `/openapi.json`, `/redoc` (liveness and schema, no
data) and `POST /api/v1/g01/sessions` (the login endpoint itself).

## Fail-closed mechanism

A request is matched to its route template. If the template is not in `POLICY`,
the response is **403** — even for an authenticated caller. A newly registered
route that nobody classified is therefore detected and denied instead of
silently exposed, and
`test_a_newly_registered_unclassified_route_is_denied` proves it against a
route injected at runtime.

## Identity

Identity comes only from the verified session resolved in the middleware.
`X-User-Id`, `X-Role`, `X-Farm`, `X-G01-Actor` and a forged bearer token confer
nothing (`test_caller_supplied_identity_headers_confer_nothing`). Revocation is
observed at the route boundary (`test_revoked_session_is_refused_by_the_route_boundary`).

## Device boundary preserved, not converted

The trusted-adapter paths (`PUT /api/v1/irrigation/state`,
`POST /api/v1/irrigation/confirmed-dose`) and sensor ingestion
(`POST /api/v1/readings`, `POST /api/v1/readings/batch`,
`DELETE /api/v1/readings`) are classified `DEVICE_AUTHORITY` and keep their
existing fail-closed shared-secret gate. A human session does **not** satisfy
them, and they were not converted into human authentication
(`test_device_authority_routes_are_not_converted_to_human_authentication`).

## Historical suites

Sixteen historical assertions depended on anonymous access. They were not
weakened and not preserved as anonymous: the suites now authenticate with a
**real session obtained by real login** against the real authority
(`tests/conftest.py`), and every original domain assertion is intact. The CORS
control's subprocess now presents that real token for its authorized cases while
its allowlist assertions are unchanged. `tests/g01/conftest.py` disables the
default injection so the G01 controls continue to assert anonymous refusal.

## Honest residuals

* `HUMAN_RESOURCE_SCOPED` is implemented and enforced for query-carried
  `farm`/`plot`, but no current route carries resource scope in the query
  string, so no route uses that class today. Farm scope carried in a **body** is
  enforced by `api_scope.require_farm` only where it is wired (the device-domain
  irrigation paths). Applying ownership constraints to list, detail, pagination,
  nested and history selection on every resource route is **not complete** and
  is reported as a residual rather than claimed.
* All 53 protected routes require a valid session with a covered membership, but
  cross-tenant *data selection* filtering beyond the above is not implemented.
