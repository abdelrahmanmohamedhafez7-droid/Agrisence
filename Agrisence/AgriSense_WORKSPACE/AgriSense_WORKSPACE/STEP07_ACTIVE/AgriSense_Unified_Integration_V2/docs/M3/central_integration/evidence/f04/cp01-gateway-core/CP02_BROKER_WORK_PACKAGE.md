# CP02 Broker Parallel Work Package

**Status:** PROPOSED — not executed. No branch was created and no session was
dispatched.

This package is derived from the *finished* CP01 transport interface. Its purpose is
that a separate CP02 session can implement a real broker adapter without renegotiating
the gateway boundary. The interface blob identity below is therefore a contract: if
CP02 changes it, CP02 changes the gateway too, and that is exactly what this package
exists to avoid.

---

## 1. Immutable base

| Item | Value |
|---|---|
| Base commit | the CP01 tested candidate HEAD published by this checkpoint |
| Immutable interface blob | `iot/f04_transport.py` at that commit |
| Gateway consumer blob | `iot/f04_gateway.py` at that commit |

CP02 must branch from the CP01 tested candidate, not from `707770e3`, because the
interface does not exist there.

## 2. Proposed new paths (exhaustive — no wildcard)

```
iot/f04_mqtt_adapter.py            Mosquitto client / session / publish loop
iot/f04_mqtt_principal.py          plugin-authenticated identity → principal context
iot/f04_tls.py                     TLS + client-certificate configuration and refusal
tests/test_f04_mqtt_adapter.py
tests/test_f04_mqtt_principal.py
tests/test_f04_mqtt_reconnect.py
tests/test_f04_mqtt_tls_acl.py
docs/M3/central_integration/evidence/f04/cp02-broker/
```

No existing file is proposed for modification. If a change turns out to be necessary,
it becomes an explicit amendment, not an implicit edit.

## 3. Provenance for the principal-propagation mechanism

The mechanism CP01 preserves — *a transport establishes identity out-of-band and
hands the gateway a context it cannot derive from the message* — is documented in the
A7 handoff. A7 is **material only**: it is not imported, not merged, not
cherry-picked, not re-executed. CP02 must cite it as provenance for the *idea* and
implement independently against `f04_transport.AuthenticatedPrincipalContext`.

Relevant A7 heads for reference (do not merge):
- final immutable: `e6238be926f1ea35b73d4f76ea0bab2b3039a66e`
- executing candidate: `f0ec82adf501d39b0ef71a9ae18cc9ab891f0599`

## 4. Build dependencies

| Component | Requirement |
|---|---|
| Broker | Mosquitto ≥ 2.0 (dynamic security / plugin-auth hooks) |
| Client | `paho-mqtt` ≥ 2.0, or `asyncio-mqtt`, pinned in `pip freeze --all` |
| Auth plugin | Mosquitto `auth-plugin` ABI, or `mosquitto-go-auth` if JWT/file-backed |
| Python | the same qualified 3.12.12 runtime; **never** A7's 3.11.2 |
| Recovery | the committed EP-01-R1 runtime recovery records; no rebuild unless missing |

Broker and plugin are **build-time** dependencies recorded in a portable recovery
document; the qualified runtime is not rebuilt to accommodate them.

## 5. TLS requirements

- TLS 1.2 minimum, 1.3 preferred; no plaintext listener in any environment
- server certificate validated against a pinned CA bundle, not the system store
- **mutual TLS** for device connections; the client certificate subject is the only
  thing the plugin may use to establish identity
- `require_certificate true`, `use_identity_as_username true`
- separate listener for the gateway's own subscription, distinct credentials
- TLS peer subject must be recorded in `AuthenticatedPrincipalContext.provenance`

## 6. ACL requirements

- per-device topic ACL keyed by the **certificate identity**, never by client id
- publish allowed only to that device's own `up` subtree
- subscribe allowed only to that device's own `down` subtree
- no wildcard subscriptions for device identities
- the gateway principal has read on `up/#` and write on `down/#` only
- an ACL denial must surface as `TransportRefused`, never as a domain verdict

## 7. Real authenticated-principal controls (all required)

| # | Control | Property |
|---|---|---|
| P1 | valid mTLS cert + enrolled device | accepted, principal derived from cert subject |
| P2 | valid cert + **un**enrolled device | refused at F02 authority, not at the adapter |
| P3 | cert subject ≠ enrolled principal_ref | refused; no wire-selected identity |
| P4 | client id claiming another device's identity | changes nothing |
| P5 | MQTT user property claiming a principal | changes nothing |
| P6 | topic outside the device's ACL | `TransportRefused`, no gateway call |
| P7 | certificate signed by a different CA | connection refused |
| P8 | expired certificate | connection refused |
| P9 | revoked credential in F02 | accepted at transport, refused at F02 authority |
| P10 | broker down | `TransportUnavailable`, fail closed |

Each control asserts **which layer** refused. P6–P8 must never produce a domain
verdict; P2, P3 and P9 must produce one.

## 8. Reconnect, QoS 1, expiry and retained messages

| # | Test | Property |
|---|---|---|
| R1 | QoS 1 duplicate delivery | F02 exact-byte duplicate path returns the original receipt; no second event |
| R2 | reconnect with `clean_session=false` | in-flight QoS 1 frames re-delivered; gateway idempotent |
| R3 | reconnect with `clean_session=true` | session loss detected; no silent gap accepted |
| R4 | message expiry | broker-dropped expired message never reaches the gateway as fresh |
| R5 | retained message on `up` topic | refused: a retained device message is not a live observation |
| R6 | out-of-order QoS 1 after reconnect | refused as conflicting identity, not applied |
| R7 | broker restart mid-dispatch | outbox claim preserved; transport verdict `unavailable` |
| R8 | subscription re-established after reconnect | no messages silently skipped; sequence gap recorded |

## 9. Collision-free integration boundary

CP02 must satisfy all of:

1. `TransportPort` implemented without modifying `f04_transport.py`;
2. no gateway change required to accept it;
3. the adapter imports **no** F02 or F03 module — it sees bytes and a context, nothing
   more;
4. no new persistent schema. If a transport-owned store is genuinely required
   (e.g. QoS 1 in-flight tracking), CP02 must return that to Central as a **separate
   authorized schema decision**, not add it silently. CP01's position is that the
   broker already owns in-flight state and the gateway should not duplicate it;
5. the adapter refuses to construct in any environment other than the one it is
   configured for, and cannot be instantiated by the simulation transport.

## 10. Portable environment recovery

CP02 must publish, under `docs/M3/central_integration/evidence/f04/cp02-broker/`:

- the exact broker + plugin versions and their build recipe;
- a `docker-compose.yml` or equivalent that reproduces the environment offline;
- the CA/cert generation procedure (**no private keys committed**);
- the `pip freeze --all` of the qualified runtime after adapter install;
- a recovery document that restores the environment from a clean container.

## 11. What CP02 must NOT do

- create the branch — Central does;
- dispatch a session — Central does;
- modify the frozen F01/F02/F03 boundary;
- modify `f04_transport.py` interface semantics;
- present a simulated principal as broker-authenticated;
- launch G01–G06;
- claim physical readiness or production security.

## 12. Entry conditions for CP02

CP02 may begin only when:

1. CP01 is accepted by Central;
2. the CP01 tested candidate is published and read back;
3. a real Mosquitto instance is available in the CP02 environment;
4. `BRANCH_CREATION_AUTHORIZED` and a CP02 implementation authorization are both
   `true` in the assignment.
