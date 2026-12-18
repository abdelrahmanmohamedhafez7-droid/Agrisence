# S06-CP02 — actual resource authorization

`G01_ACTUAL_RESOURCE_SELECTION` was the principal obligation. It is implemented
through the existing seams; **no competing ownership store was created**.

## Where ownership comes from

| concern | reused authority |
|---|---|
| membership / role | `G01Authority` memberships (`farm`, `plot`, `role`) |
| resource identity | the farm/plot scope already persisted on pump operations, vent operations/overrides/state and the scoped climate buffers |
| decision | `api_scope.authority().require(...)` — authoritative and audited |
| mutation boundary | `protected_operation` / `BEGIN IMMEDIATE` where G01 owns the effect; the simulation service's own transactional version guard where it owns the effect |

New module `services/g01/resource_scope.py` (thin seam, no new store):

* `admit_scope(permission, farm, plot)` — a caller-declared scope is admitted only
  if a membership covers it; a scope-less ("legacy default") request is refused
  for a scoped principal.
* `admit_record(permission, record)` — a record is admitted by the scope stored on
  it; outside the caller's scope it is an indistinguishable `404`.
* `filter_records(...)` — applied **before** `count`, so isolation is data
  selection, not response filtering.
* `require_declared_match(...)` — naming an authorized farm never authorizes a
  record owned by another farm/plot.
* `CURRENT_ACTOR` — the middleware publishes the verified actor; handlers never
  derive identity from a header, body field or query parameter.

## Routes actually enforced

| route | class | enforcement |
|---|---|---|
| `GET /vent-simulation/state`, `/operations/{id}`, `/overrides`, `/overrides/{id}`, `GET /pump-simulation/accounting` | `HUMAN_RESOURCE_SCOPED` | middleware: mandatory `farm`/`plot` + membership |
| `POST /vent-simulation/{initialize,evaluate,operations,transitions,safety,overrides,overrides/{id}/release}` | `HUMAN_PERMISSION_ENFORCED` (`vent:simulate`) | handler admits the body scope; service binds record↔declared scope |
| `POST /pump-simulation/operations`, `…/transitions` | `pump:simulate` | handler resolves the **persisted record** and admits its scope before the effect |
| `GET /pump-simulation/operations` | authenticated | record set constrained before `count` |
| `GET /pump-simulation/operations/{id}` | authenticated | record scope resolved; declared scope must match; foreign → `404` |
| `GET /irrigation/state` | authenticated | scope-less read refused for scoped principals |
| `PUT/DELETE /models|profiles|sensors…`, `POST …/reload` | `assets:write` | global asset permission (farm-scoped Operator refused) |

`vent:simulate` was added to the deny-by-default matrix (OWNER, OPERATOR) — an
additive matrix entry, not an identity redesign.

## Real HTTP controls (`tests/g01/test_resource_authorization.py`, 12 controls)

Two independent owners (`tenant-a` → giza/p1, `tenant-b` → aswan/p9) with real
sessions and **nonempty data created over the real route** in a private disposable
application store. All pass:

1. farm-scoped Operator creates and reads its own operation (no global Owner needed)
2. tenant A reading tenant B's operation by id → `404`, body leaks no scope
3. tenant A naming tenant B's scope → `403`
4. list/count constrained per tenant (1/1); the global principal sees 2
5. accounting for a foreign scope → `403`; own scope → `200`
6. viewer mutation → `403`
7. cross-tenant transition → `404` **and** the operation's version and event list are unchanged
8. scope-less irrigation read → `403`; scoped read → not `403`
9. vent state for a foreign scope → `403`; own scope → `200`
10. vent mutation with a **valid** payload for a foreign scope → `403`; own → admitted
11. revocation before the operation → `401` and no record created
12. census derived from the executable application (0 unclassified, 0 unbound entries)

## Census derived from the executable

The S05 prose split (34/19) did not match the source policy. `coverage_report()`
now derives the census from registered routes × policy bindings and also reports
`policy_entries`, `unbound_policy_entries`, `resource_scoped` and
`permission_enforced`. This checkpoint: 66 registered routes, 0 unclassified,
0 unbound entries, ≥5 resource-scoped, ≥18 permission-enforced.

## Honest residual

* Ownership resolution covers pump operations, vent operations/overrides/state,
  scoped climate buffers and global assets. Crop-session and device/node resource
  identities are **not** mapped to membership: no such persisted resource exists
  on these routes yet.
* Linearization is exact where G01 owns the effect (admission + mutation in one
  `BEGIN IMMEDIATE`). For pump/vent effects the authority store and the
  application store are different databases: authorization is revalidated
  immediately before the service's own transactional, version-guarded mutation.
  Cross-store 2PC is **not** implemented and is not claimed.
