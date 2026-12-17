# S03-CP04 — real G01 identity / authorization candidate

Status ladder position: `G01_SOURCE_IMPLEMENTED=TRUE`, `G01_HOST_TESTED=TRUE`,
`G01_NATIVE_QUALIFIED=FALSE`, `G01_INTEGRATED_QUALIFIED=FALSE` (bounded scope
enforcement only), `G01_AUTHORITY_ACTIVATED=FALSE`.

## What was built

| module | role |
|---|---|
| `services/g01/identity.py` | the authorization authority: scrypt human credentials, separate device credential domain, server-side revocable sessions, membership lifecycle, deny-by-default permission matrix, append-only hash-chained audit, additive versioned schema (v3) |
| `services/g01/api_scope.py` | real HTTP enforcement bound to the application: verified-session dependency, `require(permission)` and `require_farm(...)`, governed identity routes |
| `api/app.py` | the application mounts the identity routes and guards mutating administrative operations — production path, not a test harness |

This is not a standalone test adapter: the guarded routes live on the real
`api.app`, and the probe below drives them through `TestClient` against the real
application object and a real SQLite authority database.

## Owner-direction mapping

* **D03** — `hashlib.scrypt` (N=2^14, r=8, p=1, per-credential salt, 32-byte
  digest). No plaintext, no reversible storage, no hand-rolled construction, no
  credential literal in source. Sessions are server-side rows; the bearer token
  is never stored, only its SHA-256 digest; expiry and revocation are enforced
  on the next request.
* **D04** — human credentials (`g01_human_credentials`) and device credentials
  (`g01_device_credentials`) are separate tables with separate verification
  paths. A device token cannot resolve as a human session and a human session
  cannot authenticate a device; both directions are controlled.
* **D05** — enrollment requires a verified Owner (`identity:enroll`); bootstrap
  is single-use and requires a deployment-configured token, so it cannot be
  used to install a hard-coded credential.
* **D06** — the actor is built only from a verified session row. A forged
  `Authorization` header, a caller-supplied `X-Farm`, `X-Role` or `X-User-Id`,
  or a body-declared farm is never treated as identity or as authority.
* **D07** — `PERMISSION_MATRIX` is deny-by-default: an unknown permission is
  refused, and role checks are combined with resource-level membership scope.
  A farm-scoped Operator cannot perform a global operation.
* **D08** — revocation is a timestamped state change; rows are never deleted.
  `g01_audit_log` is append-only and hash-chained; tampering breaks the chain.

## Enforcement scope (honest census)

Enforced now (unauthenticated requests are refused):

* `POST /api/v1/models/reload` — `assets:write`, global scope
* `POST /api/v1/profiles/reload` — `assets:write`, global scope
* `POST /api/v1/g01/sessions`, `GET /api/v1/g01/me`,
  `DELETE /api/v1/g01/sessions/current`, `POST /api/v1/g01/users`,
  `POST /api/v1/g01/memberships/{id}/revoke`, `POST /api/v1/g01/devices`,
  `GET /api/v1/g01/audit`

`NOT_YET_ENFORCED` — every other route. These keep their pre-existing behaviour
(this checkpoint introduces no new bypass). They are enumerated as residual
migration work, not as coverage:

* Legacy **device/adapter** paths (`PUT /api/v1/irrigation/state`,
  `POST /api/v1/irrigation/confirmed-dose`) remain fail-closed behind the
  configured `AGRISENCE_TRUSTED_ADAPTER_TOKEN` shared secret. Under D04 they are
  a *device* credential domain, not a human session, so migrating them means
  replacing a deployment secret with a registered device identity — an owner/M5
  decision, not something this checkpoint may invent.
* Read routes, model/sensor/profile `PUT`/`DELETE`, pump-simulation and
  inventory routes have host callers that depend on current behaviour (the host
  suites assert their current status codes). Enforcing them without updating
  those callers would break legitimate workflows, which the standing constraints
  prohibit. They are listed as residual rather than silently changed.

## Host probes

`G01_ENFORCEMENT_PROBE.txt` — 20/20 checks pass against `api.app`, covering
anonymous refusal, forged tokens, spoofed tenant headers, owner success,
farm-scoped operator refusal of a global action, viewer refusal, stale-session
refusal after membership revocation, device/human domain separation, audit-chain
validity and post-logout refusal.

`tests/g01/test_identity_authorization.py` — 27 controls, all passing.
