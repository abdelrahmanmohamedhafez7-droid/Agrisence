# A7-CP01 coordination packet — blocked development checkpoint

- **A7_CP01=BLOCKED**
- **A7_FINAL_ACCEPTANCE=NOT_SELF_AUTHORIZED**
- **PROPERTY_MODE=REJECTED_AS_ACCEPTED_TRANSPORT_CANDIDATE**

This checkpoint preserves useful work; it is not an accepted transport design, an authoritative run, a Central acceptance or authorization to start A7-CP02, production F04, deployment, or physical operation. The executable development snapshot is `136011e05cd6a11deb8b394acfc8e266517a98a5`, tree `dd14431d7741d6f1d1e992cda45ef108e33d3b15`. A separate nonauthoritative development-evidence commit is `aa3cba3acd0f85a63d8c260a191644e0ff39565f`, tree `512c14719be05c9f1ff5a1703ed37f13dcd0d721`. This document is not part of that executed tree. The authoritative runner deliberately exits 69 until incomplete gates are implemented.

## D1 — source-to-gap inventory (partial; not closure)

| Authority / source | Relevant boundary | Remaining gap |
|---|---|---|
| Accepted F01 `iot/f01_contracts.py`, `contracts/f01/v3/message.schema.json`, `contracts/f01/vectors/v2/vectors.json` | Strict JSON, canonical bytes and digest, version and deployment selected from server-owned state | Corpus now passes through synthetic MQTT envelope and F01 evaluation; fixed-topic test does not prove end-to-end policy acceptance for all streams and identities. Full required transport/version and downstream controls remain. |
| F01 M3 design and acceptance evidence (`docs/M3/M3_F_F01_*`) | Identity, communication and security contracts | A plain MQTT subscription supplies no authenticated publisher identity. Envelope feasibility relies on configuration and broker provenance not yet fully bound. |
| F02 accepted M3 design and evidence (`docs/M3/M3_F_F02_*`) | Durable identity/binding/session/replay state and downstream ingest | Synthetic registry and transient repeat labels do not implement or supersede F02-B4/F02-C durability and replay authority. |
| F03 accepted lane, followed by F04 and F05 | Command lifecycle, integration and subsequent decisions | Broker retention/expiry is not a stale-command interlock; real application integration and sequencing are separate responsibilities. |
| Harness development artifacts in this directory | Reusable protocol/security experiments | A7-F01–F05 and original acceptance obligations below remain incomplete; development outcomes do not authorize production. |

## D2 — trusted-principal feasibility and findings

An ordinary subscriber does not receive the broker-authenticated publishing principal; client IDs, topics, payload claims and client MQTT user properties are not authenticated identities. The synthetic broker plugin demonstrates forwarding the authenticated principal through a protected envelope namespace; the consumer validates server-owned node, tenant, session, binding, capability and F01 context. This is a feasibility result, not an accepted production mechanism. A7-N24 reproduces that an unsafe ACL permitting client writes to the trusted namespace permits forgery: the namespace is not safe without effective configuration and access validation. A7-N25 reproduces an uncovered property-mode message that avoids the configured processing pattern; A7-N26 demonstrates missing metadata rejection for another uncovered path. Consequently property mode is rejected as an accepted candidate, rather than represented as complete. A wildcard SUBACK is not proof of authorized message delivery; read authorization must be observed at delivery.

## D3 — reusable harness and outstanding implementation

`harness/` contains pinned F01 reuse, synthetic registry and boundary, MQTT clients/wire proxy, broker infrastructure, plugin, isolated runner, and controls. It does not start the application or access a protected database. F05 development changes check all adapter property-add results, free partial lists and retain broker-owned originals on errors; six injected API failures plus a success case passed. These injections do not prove real OOM behavior or exhaustive memory safety. Root validation, 0600 ACL generation, ACL baseline checks, process namespace/listener attribution and selective screening are improvements, **not** the complete F01/F03/F04 gates.

## D4 — evidence matrix

| Controls | Observed development result | Qualification |
|---|---|---|
| Baseline / propagation / negatives | 55 total controls passed in latest full run; N24 and N25 are adverse findings | PASS on an adverse test means it reproduced the adverse behavior. |
| A7-T01–T07 | TLS positive, CA/hostname/plaintext negatives and client-certificate synthetic principal controls | TLS 1.3 observed in earlier run; no production TLS or mTLS claim. |
| A7-Q01–Q02 | Dropped PUBACK induced real QoS1 retransmission with same packet ID and DUP set; separate deliberate republication used new IDs without DUP | Receiver repeats are observational only, not durable deduplication or exactly-once. |
| A7-V01–V03 | 51 v3-selected vectors: 32 F01 accept, 19 reject; direct raw-byte equality over MQTT envelope in V03 | Only 3 of 32 valid payloads were admitted with the single fixed principal/topic; other policy rejections are recorded, not F01 failures. |
| A7-R01–R03 | Retained delivery and broker expiry with early positive and live-sentinel controls; broker delivered an inert retained command in no-plugin profile | R03 is adverse, not prevention of stale commands; no hardware actuation. |
| A7-F05 fault probe | Six property API failure positions and success checked | Simulated failures, not complete memory-safety proof. |

Selected evidence and hashes: `development/isolation_dev55/`; focused records: `development/qos_protocol_probe/`, `development/retention_probe/`, `development/f01_transport_probe/`. Earlier 37-test results and `development/recovery_dev03/` 44-test and `development/isolation_dev49/` 49-test runs remain nonauthoritative and do not become acceptance evidence retroactively.

## D5 — future implementation boundary

A future implementation must obtain identity only from a broker-authenticated principal and enforce an actually effective protected namespace with default deny, supported finite configuration and no client impersonation. Transport must deliver unchanged F01 payload bytes into server-owned identity/version/deployment/session/capability checks, then hand off in the approved S4 → S5 → F02-B4 → F02-C → F03 → F04 → F05 sequence. ESP32 telemetry/command communication is distinct from ESP32-CAM image upload over HTTPS. Broker delivery, MQTT QoS, retention and expiry do not themselves authorize actuation, resolve F02 replay or impose F03 command policy. No exactly-once, real-hardware, scientific, production or mTLS result is inferred from these synthetic controls.

## D6 — dependencies, decisions and blockers

1. **A7-F01:** bind a finite, default-deny supported effective broker configuration to the actual running process, verify trusted namespace, principals, listener/authentication, plugin and includes, and run causal misconfiguration controls. Current ACL equality check is not so bound; preserve A7-N24.
2. **A7-F02:** property mode remains explicitly rejected; preserve N25/N26 and never use caller user properties as authenticated identity. Envelope mode is also not accepted until F01/F03/F04 are satisfied.
3. **A7-F03:** implement and inject complete fail-closed producer, postcondition and publication gates, including successful producer with failing postcondition; retain separate producer/wrapper/tee/enclosing exit statuses and require a complete mandatory manifest. Current runner cannot safely authorize evidence publication.
4. **A7-F04:** establish exact and race-resistant private roots/paths, live namespace and listener attribution, inside connectivity and outside-to-namespace denial across relevant paths, teardown, ACL permissions, and comprehensive staged/post-copy secret screening. A network namespace with loopback alone and an isolated host-loopback probe are not proof against every path. Full private run roots contain disposable secrets and must not be published.
5. **A7-F05 / originals:** broaden ownership and failure assurance; complete all required version, session/reconnect, applicable end-to-end vector routing and retain/expiry policy controls. Independent review must assess scope and causal sufficiency.
6. A complete candidate must be committed and clean, frozen inputs verified, the complete suite executed authoritatively against that exact reachable candidate, and sanitized authoritative evidence independently screened and published in a separate evidence-only commit. None exists yet. Central retains all acceptance decisions.

## D7 — execution and publication status

The latest complete **development** run at the source snapshot above used a private `unshare -Urn` network namespace. Plugin build, namespace wrapper, pytest and runner exited 0; 55 collected/passed, and pre/post records report a clean matching tree. Selected sanitized development records were separately published; their manifest and limitations are in `development/isolation_dev55/README.md`. The full private-runtime scan found keys and password-file hashes, so the private runtime itself was not clean and was not published. Limited selected-file pattern screening is not a comprehensive secret audit. No authoritative execution, authoritative evidence-only commit, production transport acceptance, independent review, or Central acceptance is claimed.

Frozen read-only references: A1 `41db190a46bd7427c0077035df8d13c0ceb34a22`, A2 `73075c2952d1fc4d42a82735e09a883f5443d150`, A3 `2c3c4775ab28e1618abb72a4ef64d7e4c1db76c4`, A4 `40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9`, A5 `40e6eb71f4ffa1e720a82bcff31dd6ed13ae07dd`, A6 `0b811b56c9562f3ae88758ce0630d3b4ad4f0a7c`. Baseline A7 source: `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d`, tree `cf71d1ce232ab7dec89c947be0c9bf8dddb3f1d6`. Only the approved execution branch is modified; immutable source and frozen refs are not updated.
