# F04 CP03 — Gate G1: Final Trust Consumer Integration

**Gate:** G1 — close Central's three remaining trust-consumer gaps before any continuous
runtime work.
**Status:** complete. 9 new controls, 3 mutants, all green.

---

## A1 — the real final trusted path into F02

**Central's finding.** The historical `K1` control used `broker_world` (no plugin),
`JournalEvidenceSource`, a monkey-patched `verifier.publisher_decision`, and
`enforce_preflight=False`. It subscribed to the **original upstream topic**. Its positive
therefore exercised the pre-CP02-R2 path — the very subscriber-side reconstruction R2 replaced.
It could not independently establish the plugin-to-F02 chain.

**What closed it.** `test_A1_a_device_reaches_durable_f02_through_the_real_forwarding_plugin`
drives the complete real path:

```
device d1 (cert CN=device-one)
  → TLS-authenticated mosquitto 2.0.23
  → actual f04_identity_forward plugin
  → f04/trusted/agrisense/up/n
  → MqttTransport._convert_trusted
  → BrokerVerifier.verify_broker_forward
  → message-bound attestation
  → Gateway.ingest
  → SimulationExecutor.submit_ingest
  → durable F02 rows
```

Asserted, not assumed:

| Property | Assertion |
|---|---|
| provenance | `publisher_provenance == 'broker_forwarded_authenticated_publisher'` |
| publisher | `broker_publisher == 'device-one'` (broker-named) |
| source topic | `source_topic == 'agrisense/up/n'` |
| exact bytes | `delivery.raw_payload == payload` |
| admission | `outcome == 'accepted'`, `established_disposition is True` |
| principal | `assertion_source == 'broker_authenticated_channel'`, `converted_to_f02_principal` |
| receipt | `receipt.node_id == NODE`, `wire_bytes_sha256` present |
| **durability** | `iot_ingest_attempt >= 1`, read **after** the executor released the sandbox |
| single-use | re-presenting the same attestation fails with *"already been redeemed"* |

An ingest-attempt counter alone was explicitly rejected as insufficient: the assertions above
are about provenance and durable effect, which a reconstruction path cannot produce.

**Deliberate detail.** Durability is read after `with executor:` exits. Opening a second lease
while the executor holds sandbox ownership is refused — correctly, because that would be a
second owner. Reading inside the block was tried and is wrong.

## A2 — no weak fallback in the integrated runtime

**Central's finding.** `_convert` chose the trusted path only when `trusted_prefix` was set.
Without it the transport quietly used subscriber-side reconstruction.

**What closed it.** `BrokerConfig.require_trusted_forwarding` (default `False` so historical
diagnostic lanes are untouched) plus `MqttTransport._refuse_unsatisfiable_forwarding`.

**A finding worth recording.** The guard had to fire at `connect`/`subscribe`, not per message.
The forwarder **moves** matching publishes out of the upstream topics, so a transport subscribed
to the original topic receives *nothing at all* — a per-message refusal would never fire and the
consumer would sit idle looking healthy. That is a worse failure than an exception. The
misconfiguration now fails at startup with a named cause:

> refusing to connect: this transport requires broker-origin publisher identity
> (require_trusted_forwarding=True) but no trusted forwarding namespace is configured.
> Subscriber-side reconstruction is not an acceptable substitute, and the upstream path cannot
> be used because the forwarder moves those publishes out of it

The per-delivery guard remains in `_convert` as defence in depth.

## A3 — the attestation is bound to the actual message

**Central's finding.** `Attestation` stored principal, credential, environment and lifetime. The
payload digest lived in `evidence` and was never enforced at redemption, so a valid attestation
for one message could authorize different bytes or a different topic.

**What closed it.**

1. `Attestation` gained `payload_sha256`, `source_topic`, `broker_publisher`, recorded at issue.
2. `consume_attestation(..., delivery=...)` enforces them at redemption.
3. `derive_f02_principal(..., delivery=...)` threads the delivery from the gateway.
4. Both `Gateway.ingest` and the command path present the delivery they are about to act on.

**A defect found while doing this.** `_convert_trusted` was calling
`verify_broker_forward(decision, payload=message.payload)` — the **envelope** bytes, not the
application bytes. The digest was therefore computed over the wrapper. Enforcing it as-was would
have produced a binding check that could never match, or worse, one that matched the wrong thing.
It now digests `envelope['payload']`.

**An invariant deliberately preserved.** `AuthenticatedPrincipalContext` is a *frozen* dataclass.
The first implementation tried to attach `bound_delivery` to it and raised `FrozenInstanceError`.
Rather than unfreeze a security-relevant type, the delivery is passed as an explicit parameter.
The binding therefore cannot be rewritten by anyone holding the context — both properties wanted.

**Controls.**

| Control | Refusal asserted |
|---|---|
| `test_A3` | same context, different bytes ⇒ *"different application bytes"* |
| `test_A3b` | same bytes, different source topic ⇒ *"source topic"* |

## A4 — final integrated trust controls

| Control | Subject |
|---|---|
| `test_A4` | device-two is genuinely authenticated but unenrolled ⇒ refused as a stranger |
| `test_A4b` | a fabricated `broker_forwarded_authenticated_publisher` label with no attestation ⇒ refused |
| `test_A4c` | broker environment + non-network transport ⇒ preflight refuses (see below) |
| `test_A4d` | requiring forwarding with no namespace stays representable so it can be *refused* |

### The preflight change, and the gap a live mutation found

`Gateway.preflight` admitted only `environment == 'sim'`. That was correct for CP01, which
shipped no network authenticator. CP02 supplied broker-origin identity and CP03 consumes it, so
the broker environment had to become servable — **under a stricter condition than `sim`**: the
transport must be network-facing. Otherwise a synthetic double could be presented under network
identity, which is exactly the confusion preflight exists to prevent.

That condition was added, and `M-A4-1` (delete it) was run. **It survived** — every control
stayed green. The guard was real but unpinned. `test_A4c` was written to name it, and `M-A4-1`
was then re-run against the *mutant* tree and **killed**. Recorded because a mutation that
survives is a fact about the test suite, not a detail to quietly fix.

## Mutations

Every mutant was applied to a copy of the tree, and the imported module path was verified so the
mutant was genuinely the code under test (`/tmp/mA3/iot/f04_broker_verifier.py` etc.), not the
original.

| Mutant | Change | Result |
|---|---|---|
| `M-A3-1` | `if attestation.payload_sha256:` → `if False:` (record, don't enforce) | **KILLED** — A3, A3b |
| `M-A2-1` | unsatisfiable-forwarding guard → no-op | **KILLED** — A2 |
| `M-A4-1` | network-transport requirement dropped | **survived, then KILLED by A4c** after the gap was closed |

## Populations after G1

| Set | Nodes | Result |
|---|---|---|
| Broker (53 carried + 9 new) | **62** | 62 passed, 0 failed, 0 skipped |
| Isolated | 153 | 153 passed |
| Default repository database | — | **absent** after every run |

## Non-claims

- No production security qualification; loopback listener, per-test PKI, feasibility adapter.
- No claim of protection against arbitrary privileged same-interpreter modification.
- QoS1 application duplicates are preserved: a fresh legitimate transport delivery still reaches
  the existing application deduplication boundary. One-time attestation use is **not** the same
  thing as application-message replay handling, and this work does not conflate them.
- No unfreezing of `AuthenticatedPrincipalContext`.
- No weakening of F01 validation to make a chain test pass; A1 publishes a real F01 frame and
  byte-exactness is proven separately by T5.
