# S09-CP01 — device authenticity (identifier-only path removed)

## The defect Central demonstrated

GC-S08 admitted a device from `X-Agrisence-Device-Node`. A node identifier is a
**claim**, not a credential: `live_authority()` and `admit_device_node()` establish
ledger state and ownership, never the identity of the sender. The route middleware
also treated that header as satisfying the internal-adapter boundary, and only the
single-reading handler carried the logic — batch and reset did not.

## Correction

1. **The header no longer satisfies any boundary.** `RouteEnforcer` now refuses any
   request carrying it on a device/internal route with
   `403 a node identifier is not device authentication; this route has no qualified
   device authentication carrier`. That covers `POST /readings`,
   `POST /readings/batch`, `DELETE /readings`, `PUT /irrigation/state` and
   `POST /irrigation/confirmed-dose` in one place, with or without the adapter
   secret.
2. **The identifier-only admission was deleted** from `api/app.py`; ingestion is
   the trusted internal adapter path or nothing.
3. **`admit_device_node()` was replaced by `admit_authenticated_principal()`**,
   which takes an `AuthenticatedPrincipalContext` — a value only a transport may
   construct — and refuses unless
   `is_network_authenticated()` is true (`assertion_source ==
   'broker_authenticated_channel'`). The simulated transport reports `False` by
   design, so simulated identity can never be presented as device authentication.
4. **The principal is bound to the ledger**: the live F03 authority must hold that
   device id, the credential must be the one the ownership binding was granted
   against, the binding revision must match, and a declared scope must equal the
   authoritative binding.
5. **`grant_binding()` now authorizes before the idempotent return.** Previously a
   repeat grant returned early — a path around the permission check. It now calls
   `require(actor, "device:manage", farm="*")` first, so a fabricated, stale or
   cross-domain actor is refused before any state is read.

## Actual results (`tests/g01/test_device_authority.py`, 14 controls, all pass)

| control | result |
|---|---|
| identifier-only ingestion, without and **with** the adapter secret | 403, buffer unchanged |
| identifier-only batch | 403, buffer unchanged |
| identifier-only reset (`DELETE /readings`) | 403, buffer unchanged |
| identifier-only on `PUT /irrigation/state` | 403 |
| simulated transport principal | refused (`is_network_authenticated() == False`) |
| no transport principal | refused |
| principal with no ownership binding | refused |
| principal that is not the live device | refused |
| rotated credential invalidates the grant | refused |
| revoked authority | refused |
| idempotent re-grant with a fabricated / cross-domain actor | refused |
| viewer grant | 403 |
| revoked binding is durable | `binding_for` → None |

## Blocker, stated exactly

**No positive device-authentication control is executed.** The only
network-authenticated carrier is the broker/MQTT path
(`assertion_source='broker_authenticated_channel'`), whose campaign needs a live
broker and TLS client; the simulation transport explicitly reports
`False`. Constructing that context by hand in a test would be the caller-controlled
principal injection the directive forbids, so it was not done. The boundary is
implemented and every reachable path is refused; the positive remains
**UNQUALIFIED**, not claimed.
