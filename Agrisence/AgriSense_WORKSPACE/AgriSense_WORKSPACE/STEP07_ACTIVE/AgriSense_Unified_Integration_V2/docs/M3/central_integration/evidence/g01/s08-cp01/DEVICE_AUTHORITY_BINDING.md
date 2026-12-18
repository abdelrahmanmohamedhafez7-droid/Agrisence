# S08-CP01 — device authority binding (implemented)

`G01_DEVICE_AUTHORITY_BINDING` was `NOT_IMPLEMENTED`. It is now implemented as the
smallest real bridge to the authority that already exists.

## What is reused, and what G01 adds

| concern | authority |
|---|---|
| node identity, device id, credential id, session, binding revision, liveness | `iot.f03_connected.current_authority` over the F03 durable ledger (`f03_current_authority`, written only through `record_current_authority`) |
| credential/binding revocation | `revoke_current_authority` and revision supersession — absence of a live row is a refusal |
| farm/plot ownership | **new** G01 record `g01_device_bindings`, granted by a human Owner through the existing membership matrix (`device:manage`) |
| credential issuance | none. No token is minted anywhere in this path |

No second registry, no second issuer, no synthetic principal promoted to authority.
The trusted internal adapter secret stays a *different* authority and is never
converted into a device principal. The alternate G01 device issuer remains
unreachable (API `503`, factory test-only).

## Admission order (every step before any mutation)

1. `current_authority(node)` → refuses missing, revoked or superseded authority.
2. live G01 ownership binding for the node → refuses unbound nodes.
3. binding revision equality → a re-binding or supersession invalidates the grant.
4. declared farm/plot must equal the authoritative binding → no caller-selected scope.
5. only then does ingestion touch the scope buffer.

## Routes

* `POST /api/v1/g01/devices/bindings` — Owner binds an existing device identity
  (ownership metadata only; idempotent re-grant of an identical live record).
* `POST /api/v1/g01/devices/bindings/{binding_id}/revoke` — Owner revokes.
* `POST /api/v1/readings` — a `X-Agrisence-Device-Node` header selects the device
  authority path; without it the trusted internal adapter path is unchanged.

Schema: `user_version` 5 → **6** (additive `g01_device_bindings` + partial unique
index on live node).

## Actual result (`tests/g01/test_device_authority.py`, 9 controls, all pass)

Real F02 provisioning (`provision_f02`: tenant, plot, node, credential, binding)
and a real F03 owned ledger (`f03_assignment` + `record_f03_authority`), then real
HTTP:

| control | result |
|---|---|
| existing node + valid grant ingests into its bound scope | 200, buffer +1 |
| F02 registry identity is the one bound | provisioning asserted |
| unknown node | 403, buffer unchanged |
| human bearer only | 403, buffer unchanged |
| declared scope substitution | 403, buffer unchanged |
| superseded binding revision (F03 revision 2) | 403 "superseded", buffer unchanged |
| revoked F03 authority (through `admit_owned`) | 403, buffer unchanged |
| revoked ownership binding | 403, buffer unchanged, revocation durable in the authority file |
| two refusals leave no protected mutation | buffer unchanged |

F03 additionally refused an unowned mutation of its own authority table
(`F03SchemaError: the ledger content changed since this assignment was last held`),
which is the accepted protection working — the control was moved to `admit_owned`
rather than bypassed.

## Not claimed

No physical hardware qualification, no broker transport enablement, no actuation.
F02/F04 remain software simulation.
