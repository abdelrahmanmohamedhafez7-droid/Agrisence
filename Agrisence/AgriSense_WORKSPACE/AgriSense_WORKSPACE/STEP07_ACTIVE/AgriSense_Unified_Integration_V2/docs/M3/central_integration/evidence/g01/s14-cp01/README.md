# GC-S14 CP01 — actual G01 connected device end-to-end

Entry: HEAD `6a150aba9785e3aa1fd44cc9c70ef40d5562b1e8`, tree
`0908b8e002287f7e19c374f37811167fd057c0dd`, parent `e9de0c5e`, worktree clean, protected
refs unchanged (`main d80f903e`, `arena/b7904c38 3649cc69`, `arena/803721a2 cf6ec596`).
Runtime: fingerprint `53f551c5…`, 73,340 entries, unchanged.

## The chain, and what each link is

| link | component (accepted, reused) |
| --- | --- |
| transport | real Mosquitto (`scripts/f04_broker.broker_harness`) over mutual TLS; device `d1` publishes with its certificate |
| trusted authentication | `iot.f04_mqtt_adapter.MqttTransport.receive()` → `iot.f04_broker_verifier.BrokerVerifier.verify()` mints the single-use attestation; publisher identity comes from the broker's own journal |
| G01 authorization | `services.g01.device_authority.admit_authenticated_principal` — G01 ownership binding, F03 live authority, credential revision, binding revision, declared farm/plot |
| new composition | `services/g01/connected_ingress.py` — authorizes, binds scope, then calls the consumer |
| consumer | `iot.f02_b23_executor.SimulationExecutor.submit_ingest` (the accepted durable F02 ingest boundary) |
| effect | the committed row in the authoritative F02 store, read back through an accepted managed lease |

**Why the executor and not the gateway bridge.** The broker attestation is single use. The
G01 boundary redeems it — that redemption *is* the proof of transport identity — so a
second derivation (exactly what `Gateway.ingest` performs) is a replay and is refused. The
composition therefore passes the principal the G01 boundary already derived to the real F02
boundary. One derivation per delivery; same durable boundary; no second authority.

## Positive control (native, real broker)

`test_one_real_connected_delivery_is_a_g01_authorized_protected_effect` — one published
frame, one authorized delivery, one committed effect. Asserted bindings:

| provenance field | value observed |
| --- | --- |
| delivery identity | `observed_topic = agrisense/up/n`, `delivered_at_utc` recorded |
| authenticated principal | `principal`, `assertion_source = broker_authenticated_channel`, `tls_peer_subject = device-one` |
| node identity | `n` (G01 ownership and F03 live authority agree) |
| credential revision | `1`, `credential_id = cred-1` |
| authority / binding revision | `authority_revision = 1`, `binding_revision = 1` |
| resource scope | `farm-1` / `plot-1`, and the delivery topic is the authorized node's own uplink |
| persisted effect | durable F02 receipt (`event_id`, `boot_id`, `stream`, `sequence`, `content_sha256`) plus the wire digest, and `iot_ingest_attempt ≥ 1`, `iot_observation ≥ 1` in the authoritative store |

The effect is never asserted from the publisher's ACK: acceptance requires the durable
receipt, and the row counts are read on the store after the executor released it.

## Negatives (each with its exact cause and no protected mutation)

| negative | refusal cause observed | mutation |
| --- | --- | --- |
| revoked binding | `authorization: ... has no live G01 ownership binding` | none (`iot_observation` unchanged) |
| unenrolled identity (no ownership grant) | `authorization: ... no live G01 ownership binding` | none |
| scope disagreement between the verifier's enrollment and G01 | `authorization`/`enrollment` stage | none |
| stale binding revision (F03 superseded to 2, binding granted at 1) | `authorization: ... binding revision` | none |
| replayed/consumed attestation | `authorization: this attestation has already been redeemed` | none |
| payload identity spoofing (frame names `n2`, publisher authorized for `n`) | `consumer: the durable boundary returned 'rejected' (not_authorized)` | none |
| unsupported capability (channel `flow` is not enrolled) | `consumer: ... 'rejected' (not_authorized)` | none |

Revocation and authority ordering are preserved because the accepted boundary re-reads the
F03 live authority on every call, and G01 authorization happens **before** the consumer is
invoked, so a refused delivery never reaches the store.

## §4 — the default device-authority consumers now sit on the managed boundary

`live_authority`, `binding_for` and `binding_for_principal` used a bare `sqlite3.connect`,
so the A6 campaign's optional managed connection proved nothing about the production path.
They now open through the accepted managed opener (`read_connection`), which holds the
cross-process admission lock for the whole connection lifetime. Controls (native):

* a default read holds the admission for its lifetime — a maintenance lease over the same
  allocation is refused with `operations_in_flight` while it is open, and granted once it
  closed;
* during a maintenance interval, default reads issued from an **independent thread** are
  refused with `maintenance_in_progress` (the lease holder's own connections are part of the
  maintenance work, by design);
* the reads are observable through the accepted reconciler (`g01-device-binding-principal`).

No new storage or lock authority is introduced: the opener and the admission are the ones
accepted in GC-S13.

## Native result

`junit-device-native.xml`: **11 passed, 0 failed, 0 errors, 0 skipped** (8 end-to-end
controls + 3 managed-coverage controls), run on the qualified 3.12.12 interpreter with the
approved broker client path. Host runs of the same files show 8 skips because no broker
binary is on the host `PATH`; those skips are recorded as skips, never as passes.
