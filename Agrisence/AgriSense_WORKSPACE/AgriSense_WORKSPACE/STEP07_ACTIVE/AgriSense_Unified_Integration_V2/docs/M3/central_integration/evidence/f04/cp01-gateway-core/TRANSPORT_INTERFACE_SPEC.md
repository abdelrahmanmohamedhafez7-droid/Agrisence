# Stable Transport Interface Specification

**Module:** `iot/f04_transport.py` — blob identity in `03_SOURCE_PROVENANCE.md`
**Status:** FROZEN for CP02 purposes. A CP02 adapter implements this interface; it
does not change it.

## Methods

```python
class TransportPort:
    name: str
    def receive(self, *, timeout_s=None) -> Optional[TransportDelivery]: ...
    def dispatch(self, frame: OutboundFrame, *, timeout_s=None) -> DispatchResult: ...
    def close(self) -> None: ...
```

Two data methods only. A transport that needs more surface has started to own
gateway policy.

## Trust ownership

| Field | Owner | Trusted for identity |
|---|---|---|
| `TransportDelivery.raw_payload` | device | **no** — exact bytes, validated by F01 |
| `TransportDelivery.principal_context` | transport server | **YES — the only one** |
| `TransportDelivery.observed_topic` | device | no — compared, never trusted |
| `TransportDelivery.client_id` | device | no |
| `TransportDelivery.user_properties` | device | no |
| `TransportDelivery.correlation_data` | device | no |
| `TransportDelivery.delivered_at_utc` | transport server | ordering only, not authority |
| `TransportDelivery.message_expiry_s` | transport server | no |
| `TransportDelivery.delivery_kind` | transport server | routing only |

`AuthenticatedPrincipalContext` carries `principal_ref`, `credential_version`,
`environment`, `assertion_source`, `provenance`.

`is_network_authenticated()` is `True` **only** for
`assertion_source == 'broker_authenticated_channel'`.

## Construction boundaries

- `SimulationTransport(environment=...)` refuses anything but `'sim'` and exposes no
  network surface.
- `UnavailableTransport()` can never carry; used to prove fail-closed behaviour.
- `simulated_context(...)` produces `assertion_source='server_owned_isolated_simulation'`
  so its evidence can never be presented as broker delivery.
- `broker_context(...)` exists for CP02; `derive_f02_principal` **refuses** it in
  CP01 because nothing here could have verified it.

## Refusal semantics

| Failure | Type | Meaning |
|---|---|---|
| carrier could not deliver | `TransportUnavailable` | no authority consulted |
| transport declined | `DispatchResult(outcome='refused')` | not a domain verdict |
| malformed delivery | `TransportRefused` | no authority consulted |

A transport refusal is never a domain outcome, and `DispatchResult` has no
`delivered_to_device`/`actuated` attribute — a dispatched verdict cannot be read as
physical delivery.

## What this interface is not

No method returns a cryptographic proof. `AuthenticatedPrincipalContext` is a value
that a transport owner populates from its authenticated channel; a Python dataclass
cannot prevent a same-interpreter caller from constructing one, and the module does
not claim it does. The guarantee is about **which field the gateway reads**, not about
being unable to forge in-process values. CP02 provides the mechanism (mTLS + plugin)
that makes the field trustworthy on the wire.

## CP02 adapter obligations

1. Implement `TransportPort` without editing this module.
2. Populate `principal_context` only from the broker's authenticated identity
   (client certificate subject via plugin), never from topic/client-id/properties.
3. Preserve `raw_payload` byte-for-byte; never re-serialise.
4. Report `dispatched` only after the broker accepted the publish.
5. Record TLS peer subject in `principal_context.provenance`.
6. Refuse retained messages arriving on an `up` topic.
