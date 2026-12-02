# A4 Flutter Package — Authentication & Tenant-Access Limitations (R12 facts)

Baseline `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d`. This document states what R12 source actually
provides. **Deployment authentication must never be inferred from local request schemas**, and no
production auth/tenancy claim may be made from this package.

## 1. What exists at R12

1. **No user accounts, no login, no sessions, no tokens, no roles, no tenants.** Verified by source
   inspection of `api/app.py`, `api/unified_workflow.py`, `agrisense/api.py`: no FastAPI `Depends`
   security schemes, no OAuth/JWT/API-key middleware, no user/tenant tables or checks.
2. **`farm`/`plot` are scope partition keys, NOT an authentication boundary.** Source-documented in
   `api/app.py` (ReadingIn/CycleContext docstrings, `_buffer_for`, irrigation handlers) and
   `api/unified_workflow.py` (`WorkflowRequest.farm/plot` comment, `_resolve_effective_scope`).
   Any client that can reach the API can address any scope string it sends.
3. **One genuinely trusted internal boundary exists:** the trusted-adapter token guarding
   `PUT /api/v1/irrigation/state` and `POST /api/v1/irrigation/confirmed-dose`
   (`api/app.py:727-745`):
   - server env `AGRISENCE_TRUSTED_ADAPTER_TOKEN`; if unconfigured → **fail closed 403** for all callers;
   - caller header `x-agrisence-trusted-adapter-token`; missing → 403; mismatch → 403
     (`hmac.compare_digest`, constant-time);
   - success → state replacement / confirmed-dose recording only. This is an application-configured
     shared secret for an internal adapter — it is a single deployment-level credential, not per-user
     or per-tenant auth, and it grants no read access.
4. **CORS is opt-in** via `AGRISENSE_CORS_ORIGINS` (explicit trusted Flutter Web origins;
   `allow_credentials=False`; no wildcard). The disease sub-app's middleware is not transferred by
   route merging (`api/app.py:68-71` comment).
5. **Device enrollment/grants/revocation** exist only as accepted **offline** F01/B2 design
   primitives (`contracts/f01/`, `iot/f02_*`), not as live network enrollment endpoints.

## 2. What is explicitly BLOCKED / PLANNED (do not build UI claims on these)

| Capability | R12 status | Future owner |
|---|---|---|
| Users/roles/memberships, login/session, tenant isolation, IDOR protection | BLOCKED (absent) | M3-G01 (`PLANNED`) |
| Authorization scopes per user/device | BLOCKED (absent) | M3-G01 / F03-F05 |
| Device enrollment over network, grants, revocation | BLOCKED (offline reference only) | B4 in-process ingestion service (no HTTP/network surface; F04 owns transport) + G01 |
| Production-authenticated deployment mode | BLOCKED (no deployment authorized) | M5 |

## 3. Consequences the Flutter client must handle honestly

- Until G01 lands, **any** reachable backend instance treats every caller as equally trusted within
  its configured scopes. The client must not present login/mfa/tenant-switching UI as connected to
  R12 behavior; show it as unavailable/not-configured if the backend exposes no auth surface.
- Cross-scope reads are possible by scope string; UI scope pickers are a convenience, **not a security
  control**. Never label them as "secure tenant switching".
- Denied states: the only R12 denial is 403 from the trusted-adapter endpoints (and 404 for unknown/
  foreign-scope vent override ids, which deliberately does not disclose foreign data). Auth-denial
  fixtures: `fixtures/negative/neg-irrigation-state-missing-token.json`,
  `neg-confirmed-dose-invalid-token.json`. Any *user-level* auth-denial fixtures are **proposed, not
  implemented** — they will arrive with G01 and must be regenerated from accepted source then.
- Secrets: tokens are provisioned outside the repo/environment of this package; fixtures contain
  placeholders only (`REPLACE_WITH_DEPLOYMENT_SECRET` style notes), never real credentials.

## 4. Shared change requests related to auth

None raised by A4. The absence of auth at R12 is a known, documented milestone boundary (M3-G01),
not a defect requiring a change request. If Central Integration later decides R12-era staging needs
an auth guard, that is a shared decision — recorded in `../../shared-change-requests.md` only if
genuinely required (currently: NONE).
