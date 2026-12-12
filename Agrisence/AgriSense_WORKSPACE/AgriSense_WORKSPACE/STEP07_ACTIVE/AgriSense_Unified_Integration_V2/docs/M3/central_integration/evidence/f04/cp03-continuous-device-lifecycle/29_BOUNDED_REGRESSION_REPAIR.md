# CP03 — bounded repair of the three historical trust failures

`PHASE_COMPLETED=false`, `CENTRAL_ENGINEERING_ACCEPTED=false`

**Entry HEAD** `67cc3c207b27509eb534107c231bdc500a64ec91`

---

## 1. Why they failed — the layer, not the property

All three controls assert a property established strictly **before** application
classification:

* **A3** — an attestation authorizes *these exact application bytes*;
* **A3b** — an attestation authorizes *this exact source topic*;
* **T5** — the carrier preserves bytes a text pipeline would mangle (NUL, high bytes,
  CRLF).

Each published a payload that is not an F01 v3 message, then called
`transport.receive()`. Since C01, `receive()` **classifies** the forwarded payload via
`_classify_forwarded`, which refuses anything it cannot validate. The refusal happened
one layer below the property under test, so a genuine trust property was never
exercised. The controls were measuring classification, not binding or preservation.

## 2. The A..D separation Central required, and where each now lives

| Layer | Mechanism | Control |
|---|---|---|
| **A** broker-authenticated publisher provenance | envelope `f04_publisher` from the broker's own authenticated connection context; `publisher_decision_for` raises for an unenrolled publisher or a retained replay | unchanged; T1/T2/T3 |
| **B** exact raw bytes and source topic | `receive_authenticated_raw` — same broker-path refusals, returns exact bytes + topic + the verifier's decision | A3, A3b, T5 |
| **C** application message classification | `_classify_forwarded`, in `receive()` only | R11, C01 controls |
| **D** F01 validation and authorized consumption | gateway + F02/F03 boundaries | unchanged |

## 3. The smallest amendment

One new method on `MqttTransport`: `receive_authenticated_raw()`.

It performs **every** refusal the normal path performs — trusted namespace, envelope is
JSON/object, `f04_authenticated is True`, non-empty publisher, source-topic
correspondence with the forwarded topic, base64-decodable payload, declared-length
match, and the verifier's own `publisher_decision_for`. It then returns a **plain
mapping** with `raw_payload`, `observed_topic`, `publisher`, `broker_authenticated`,
`delivered_at_utc`, and `decision`.

**Why it cannot become an admission path:**

* it returns **no `delivery_kind`** — so it cannot claim an application kind;
* it returns **not a `TransportDelivery`** — `Gateway` requires one, so the value
  cannot enter the gateway, the runtime, or any receipt boundary;
* an attested context is only obtained by the caller *explicitly* calling
  `verify_broker_forward`, so reading raw evidence mints no authority;
* malformed or unauthenticated messages are refused exactly as before — this widens
  nothing.

### A second defect found while doing this

`_convert_trusted` built its delivery kind as

```python
delivery_kind=deliver_on or self._classify_forwarded(...)
```

`deliver_on` is a caller-supplied parameter. On the **broker-forwarded** path it could
therefore stand in for classification entirely — a caller-controlled classification
bypass of F01 validation. Classification is now unconditional on that path;
`deliver_on` remains a selector on the subscriber-side path only, where it selects
among kinds the runtime already knows rather than blessing unvalidated bytes.

## 4. What was preserved

* T5's binary payload is **unchanged**: `b'\x00\x01\xfe\xff\r\n{"not":"json"}\x7f'`.
  It was not replaced with JSON.
* Every original causal assertion survives: the byte-transplant refusal
  (`'different application bytes'`), the topic-transplant refusal (`'source topic'`),
  the byte- and topic-preservation equalities, the principal ref, and both provenance
  fields (`publisher_provenance`, `broker_publisher`).
* Node identities unchanged (`NODE`, `device-one`, `d1`, topics `agrisense/up/n`).
* Broker-origin publisher authority, single-use redemption, exact byte binding, exact
  topic binding, trusted namespace protection, F01 structural validation and runtime
  fail-closed routing: all untouched.

## 5. Result

| Run | Result |
|---|---|
| A3, A3b, T5 (the three historical failures) | **3 passed** |
| trust / publisher / adapter / tls-acl / principal / verifier | **73 passed** in 59.07 s |
