# CP02 Broker Preparation — Updated for the Corrected CP01 Boundary

**Status:** PREPARATION ONLY. No branch created, no session dispatched, no broker started.
`CP02_BROKER_IMPLEMENTATION_AUTHORIZED=false` and `PARALLEL_EXECUTION_AUTHORIZED=false`
are respected. The owner has explicitly deferred parallel execution.

This supersedes the CP02 package written at CP01. What changed is not the ambition but the
honesty of the entry condition: CP01's `derive_f02_principal()` **deliberately refuses**
broker-authenticated contexts, so CP02 cannot reach a real broker→F02 success merely by
adding an adapter.

---

## 1. Identity of the base this work would start from

| Item | Value |
|---|---|
| Base commit | the CP01-R1 tested candidate published by this checkpoint |
| Transport interface blob | `iot/f04_transport.py` = `1a7bb7a5160de9d2f0fa895ab029bd0fd352464f` (UNCHANGED by CP01-R1) |
| Gateway consumer blob | `iot/f04_gateway.py` at that same commit — identity recorded in `03_CHANGED_PATHS_AND_PROVENANCE.md` |

CP02 branches from the CP01-R1 candidate, not from `fcc42192`, because the corrected
receipt/dispatch paths do not exist there.

## 2. The exact future bounded change CP02 requires

This is the part CP01 did not say clearly enough.

**The blocker.** `iot/f04_principal.py::derive_f02_principal` contains, deliberately:

```python
if context.is_network_authenticated():
    raise PrincipalRefused(
        'a broker-authenticated principal cannot be accepted in CP01: no '
        'verified broker adapter exists, so the claim is unverifiable and is '
        'refused rather than trusted')
```

This is correct for CP01 and must **not** be relaxed in CP02 by simply deleting it. A
context is a dataclass; any in-process caller can construct one labelled
`broker_authenticated_channel`. The label proves nothing until something verifies it.

**The bounded change required** — a *principal verifier*, not a flag:

```
iot/f04_broker_verifier.py          NEW, CP02 only
    verify_broker_principal(transport_evidence) -> AuthenticatedPrincipalContext
```

It must be the **only** producer of a context with
`assertion_source='broker_authenticated_channel'`, and it must be supported by evidence the
adapter cannot fabricate:

| Requirement | Why |
|---|---|
| The broker's own authentication decision, obtained out-of-band from the connection | MQTT topics/user-properties/client-ids are device-controlled |
| The verified client certificate subject, matching the authenticated session | binds identity to a cryptographic fact, not a string |
| A per-connection nonce/challenge issued by the verifier | prevents replay of a previously-valid context |
| Refusal when the plugin reports no authentication at all | absence of evidence must not default to trust |

Only then may `derive_f02_principal` accept a broker context, and even then it accepts it
**because a verifier attested to it in this process**, not because the field says so. That
relaxation is itself a finite, separately authorized change with its own causal controls.

CP01-R1 leaves the refusal exactly as it is. **No adapter can reach an F02 success by
merely existing.**

## 3. What CP01-R1 gives CP02 that CP01 did not

| Capability | Status now |
|---|---|
| Receipt path that establishes *who is speaking* before F03 consumption | done (C1) |
| F02↔F03 cross-store disagreement made detectable and reportable | done (C1) |
| Dispatch reachable only through the durable outbox gates | done (C2) |
| Definite refusal distinguished from possible transmission | done (C2) |
| Startup enforcement bound to the execution boundary | done (C3) |
| Topic correspondence against server-owned routing | done (C1-N5) — server-owned templates, no invented grammar |

CP02 therefore inherits a gateway it can implement against without redesign: the adapter's
only job is to produce a *trustworthy* `AuthenticatedPrincipalContext` and to carry bytes.

## 4. Build pins and dependencies

| Component | Requirement |
|---|---|
| Broker | Mosquitto ≥ 2.0 with the dynamic-security or `auth-plugin` hook |
| Client | `paho-mqtt` ≥ 2.0 (or `asyncio-mqtt`), pinned in `pip freeze --all` |
| Auth plugin | Mosquitto `auth-plugin` ABI, or `mosquitto-go-auth` for JWT/file backing |
| Python | the SAME qualified 3.12.12 runtime — **never** A7's 3.11.2 |
| Recovery | committed EP-01-R1 recovery records; rebuild only if genuinely absent |

The broker and plugin are build-time dependencies recorded in a portable recovery document.
The qualified runtime is not rebuilt to accommodate them, and its `pip freeze --all`
identity is re-verified after the adapter is installed.

## 5. TLS

- TLS 1.2 minimum, 1.3 preferred; no plaintext listener in any environment
- server certificate validated against a **pinned** CA bundle, not the system store
- mutual TLS for device connections; the client certificate subject is the only
  admissible input to identity
- `require_certificate true`, `use_identity_as_username true`
- a distinct listener/credential for the gateway's own subscription
- the TLS peer subject is recorded in `AuthenticatedPrincipalContext.provenance`

## 6. ACL

- per-device topic ACL keyed by **certificate identity**, never by client id
- publish allowed only to that device's own `up` subtree; subscribe only to its `down`
- no wildcard subscriptions for device identities
- the gateway principal reads `up/#` and writes `down/#` only
- an ACL denial surfaces as `TransportRefused` — never as a domain verdict

## 7. Reconnect and QoS 1 semantics

| # | Behaviour | Required property |
|---|---|---|
| R1 | QoS 1 duplicate delivery | the F02 exact-byte duplicate path returns the original receipt; no second event |
| R2 | reconnect, `clean_session=false` | in-flight QoS 1 frames redelivered; gateway idempotent |
| R3 | reconnect, `clean_session=true` | session loss detected; no silent gap accepted |
| R4 | message expiry | a broker-dropped expired message never arrives as fresh |
| R5 | retained message on an `up` topic | refused — a retained device message is not a live observation |
| R6 | out-of-order QoS 1 after reconnect | refused as conflicting identity, not applied |
| R7 | broker restart mid-dispatch | outbox claim preserved; transport verdict `unavailable`; attempt stays CLAIMED and is **not** auto-resent |
| R8 | subscription re-established | no silent message loss; a sequence gap is recorded |

R7 is the one CP01-R1 already constrains: `DispatchInterrupted` keeps the attempt CLAIMED
and non-retryable. CP02 must not weaken that to obtain "cleaner" reconnect behaviour.

## 8. Collision-free integration boundary

1. `TransportPort` implemented without modifying `iot/f04_transport.py`
2. no gateway change required to accept the adapter
3. the adapter imports **no** F02 or F03 module — it sees bytes and produces a context
4. no new persistent schema. If QoS-1 in-flight state genuinely requires a store, CP02 must
   return that as a **separate authorized schema decision**; CP01-R1's position is that the
   broker already owns in-flight state and the gateway must not duplicate it
5. the adapter refuses to construct outside its configured environment
6. `derive_f02_principal` is relaxed **only** together with the verifier, in the same
   authorized change, with causal controls proving the label alone is still insufficient

## 9. Portable recovery to publish

- exact broker + plugin versions and build recipe
- an offline-reproducible compose file or equivalent
- CA/cert generation procedure — **no private keys committed**
- `pip freeze --all` after adapter installation
- a recovery document that restores the environment from a clean container

## 10. Entry conditions

CP02 may begin only when all hold:

1. CP01-R1 is accepted by Central
2. the CP01-R1 tested candidate is published and read back
3. a real Mosquitto instance is available in the CP02 environment
4. `CP02_BROKER_IMPLEMENTATION_AUTHORIZED=true`, `PARALLEL_EXECUTION_AUTHORIZED=true` and
   any branch-creation authorization are granted

None of those is true now, and none was requested.
