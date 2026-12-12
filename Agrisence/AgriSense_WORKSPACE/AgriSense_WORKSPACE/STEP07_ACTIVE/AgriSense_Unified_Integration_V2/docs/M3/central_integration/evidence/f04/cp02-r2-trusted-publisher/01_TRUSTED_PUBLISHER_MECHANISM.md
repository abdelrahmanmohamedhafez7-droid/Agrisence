# CP02-R2 — Trusted Publisher Mechanism

**Status:** implemented, exercised against a real broker, mutation-verified.
**Not** production security qualification: loopback harness, per-test PKI, isolated feasibility
adapter.

---

## 1. The defect Central identified

CP02-R1 asserted that the broker's authentication decision could be *reconstructed* by having
the gateway read its own TLS peer subject and treat it as the publisher's identity.

That inference is invalid, for the reason Central gave: **a subscriber's TLS connection proves
the identity of the subscriber, not of whoever published the message it received.** The two
coincide only if the gateway happens to be the publisher's peer, which is not the case in a
broker topology — the broker is the subscriber's peer, and the publisher is a *third party* to
that connection. CP02-R1 therefore could not tell "device-one published this" from "the gateway
connected to the broker on behalf of device-one". A certificate-to-principal map does not fix
it, and neither does a nonce, because both operate on the wrong connection.

## 2. The mechanism Central pointed to, and what was actually done

Authoritative A7 mechanism, read read-only and **not** imported, merged or cherry-picked:

```
A7_EXECUTABLE   f0ec82adf501d39b0ef71a9ae18cc9ab891f0599   (verified present, untouched)
A7_FINAL        e6238be926f1ea35b73d4f76ea0bab2b3039a66e   (verified present, untouched)
A7_PLUGIN_BLOB  5f28c654ac11b1b66da99dc125f3cd4e6d4391a5   (verified identical to its ref)
```

Its essential move is `mosquitto_client_username(ed->client)` inside a `MOSQ_EVT_MESSAGE`
callback: the *broker* reads the authenticated username of the *publishing* connection and
attaches it to the message out-of-band from the payload.

**CP02 implements the same primitive as a separately owned plugin:**

```
scripts/f04_broker/f04_identity_forward.c     CP02-owned, no A7 lines copied
scripts/f04_broker/build_f04_plugin.sh        CP02-owned build path
built: /tmp/f04plugin/f04_identity_forward.so
       sha256 7b2ecec4fa64be8c96888124d3928b3fdb3cd58184ce2402c8009c576cc8da33
```

A verbatim A7 import was **not** possible without importing A7 authority: A7's envelope keys,
trusted prefix (`a7/trusted/`), `a7_synthetic` flag and `a7-*` user properties are A7
vocabulary and A7's synthetic-principal model. CP02 therefore uses its own namespace
(`f04/trusted/`) and its own manifest keys. What is shared is the *primitive*, which is what
Central asked to be adopted — not the A7 artefact, which is what Central forbade.

## 3. The hop, in order

```
device d1 (cert CN=device-one)
   │  PUBLISH agrisense/up/n  payload=<exact bytes>
   ▼
mosquitto 2.0.23
   │  MOSQ_EVT_MESSAGE  →  f04_cb_message()
   │      publisher = mosquitto_client_username(ed->client)   ← BROKER-OWNED
   │      client_id = mosquitto_client_id(ed->client)         ← labelled caller-selected
   │      envelope  = { f04_publisher: "device-one",
   │                    f04_source_topic: "agrisense/up/n",
   │                    f04_payload_b64: <exact bytes, base64>,
   │                    f04_authenticated: true, ... }
   │      topic     = "f04/trusted/" + original topic
   │      props     = Message Expiry Interval ONLY (all caller props dropped)
   ▼
gateway subscribes  f04/trusted/#   (server-owned namespace, devices denied write)
   │  adapter _read_trusted_envelope()
   │      refuse if outside namespace / unauthenticated / no source topic /
   │             topic ≠ prefix+source / base64 bad / length mismatch
   ▼
verifier.publisher_decision_for(publisher="device-one", ...)
   │      refuse if publisher has no server-side enrollment (a stranger is a
   │      stranger however well authenticated)
   │      refuse if retain (no live publishing connection behind a replay)
   ▼
verifier.verify_broker_forward()  → Attestation + AuthenticatedPrincipalContext
   │      provenance.publisher_provenance =
   │         'broker_forwarded_authenticated_publisher'
   │      provenance.broker_publisher = 'device-one'
   ▼
derive_f02_principal()  → single-use attestation redemption → F02 admission
```

## 4. Each element Central required

| Requirement | How it is met | Evidence |
|---|---|---|
| Actual broker-owned publisher identity | `mosquitto_client_username(ed->client)` inside the broker callback | T1, T5; broker log line `F04-PLUGIN forward publisher=device-one` |
| Trusted forwarding provenance | `provenance.publisher_provenance = 'broker_forwarded_authenticated_publisher'`, distinct from the TLS path | T5 |
| Exact application-byte preservation | base64 of the raw payload; plugin never parses it; declared length cross-checked on receipt | T5 (`b'\x00\x01\xfe\xff\r\n{"not":"json"}\x7f'` round-trips) |
| Observed original source topic | `f04_source_topic`, and the receipt guard requires `topic == prefix + source` | T5, T6 |
| Connection/session correspondence | envelope is produced inside the publishing connection's callback; `connection_id = 'broker-forward:<publisher>'` on the attestation | mechanism, §3 |
| Server-owned credential-version mapping | `EnrollmentMapping` supplies `credential_version`; the envelope never carries one | T1, T4b |
| Freshness / remaining expiry | Message Expiry Interval preserved through the hop; `message_expiry_s` still computed on receipt | `test_R4`, carried |
| Protected trusted-forwarding namespace | `f04/trusted/`; ACL `topic deny` for every device; default-deny ACL otherwise | T3 |
| Rejection of device-controlled identity metadata | client id forwarded only as `f04_client_id_caller_selected`; all caller user properties dropped | T2 |
| Actual managed F02 authority after verification | `derive_f02_principal` redemption; K control admits through a real executor | `test_K1_*` |

## 5. What this does and does not establish

**Established:** publisher identity for a delivered message is broker-origin and cannot be
influenced by the publishing device through its client id, payload, topic or MQTT user
properties. Proven against a real broker, and mutation-verified.

**Not established:**

- **Production security qualification.** The listener is loopback only, the PKI is generated per
  test run, and the plugin is a feasibility adapter. It has not been reviewed as a security
  component and is not offered as one.
- **A Mosquitto auth-plugin/v5 callback integration for production deployment.** This adapter
  uses `MOSQ_EVT_MESSAGE` payload rewriting, which is sufficient to prove the primitive but is
  not a claim about how a production broker would be configured.
- **That the plugin cannot be bypassed by an operator with broker config access.** As with all
  broker-side controls, the trust anchor is the broker's own configuration integrity.
- Anything about A7's certification. A7 was read, not re-run.
