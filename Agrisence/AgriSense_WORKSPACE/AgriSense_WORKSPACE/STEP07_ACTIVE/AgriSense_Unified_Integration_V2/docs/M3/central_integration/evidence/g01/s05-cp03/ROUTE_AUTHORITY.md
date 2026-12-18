# S05-CP03 — route authority beyond classification

S04 reported "zero unenforced protected routes" on the strength of every route
having a policy entry. That was not resource authorisation. The census below
records what is enforced, not what is labelled.

| class | count | enforcement |
|---|---|---|
| `PUBLIC_EXPLICIT` | 8 | none required (liveness/schema/login) |
| `HUMAN_AUTHENTICATED` | 34 | verified session required |
| `HUMAN_PERMISSION_ENFORCED` | 19 | verified session **and** a named permission delivered by the deny-by-default matrix |
| `TRUSTED_INTERNAL_ENFORCED` | 3 | configured internal-adapter secret, enforced in middleware |
| `DEVICE_AUTHORITY` | 2 | existing trusted-adapter boundary (device domain) |
| **registered** | **66** | **0 unclassified** |

## Permission-enforced mutations

`assets:write` on `POST /models/reload`, `PUT|DELETE /models/crops/{crop_id}`,
`POST /profiles/reload`, `PUT|DELETE /profiles/crops/{crop_id}`,
`PUT|DELETE /sensors/registry/{sensor_id}`, `POST /sensors/reload`.
`pump:simulate` on pump/vent operation creation, transitions, safety, overrides,
release and initialisation.

Because these are **global** assets, a farm-scoped Operator is refused
(`403`) and only a globally-scoped Owner is admitted — proven for viewer,
operator and owner in
`test_global_asset_mutations_require_the_permission` and
`test_owner_reaches_the_handler_for_global_assets`.

## Honest residual

`G01_ACTUAL_RESOURCE_SELECTION` is **not complete**. List/detail/pagination/
nested/history ownership filtering is not implemented for resource routes; the
middleware supports `HUMAN_RESOURCE_SCOPED` for query-carried `farm`/`plot` but
no route carries scope that way today, and body-carried farm scope is enforced
only through `api_scope.require_farm` where it is wired. This is reported as an
open requirement rather than claimed as coverage.
