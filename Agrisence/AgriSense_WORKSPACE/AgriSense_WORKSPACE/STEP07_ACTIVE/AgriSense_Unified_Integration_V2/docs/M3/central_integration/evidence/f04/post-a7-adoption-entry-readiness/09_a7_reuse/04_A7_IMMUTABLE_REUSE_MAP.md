# 04 — A7 immutable reuse map (read-only; no import, no copy, no merge)

## Identity verification — all five objects resolved in this repository

| Object | Resolved | Actual | Match |
|---|---|---|---|
| `A7_EXECUTABLE` | commit | `f0ec82adf501d39b0ef71a9ae18cc9ab891f0599` | yes |
| `A7_EXECUTABLE_TREE` | tree | `a70c5fcdc7b9a133c53dd600ea491933be159c1d` | yes |
| `A7_EVIDENCE_BOUNDARY` | commit | `a7de8a763346bc906e33dbd91cdc93593130db1d` (parent `f0ec82ad`) | yes |
| `A7_INVENTORY_COMMIT` | commit | `3d0ff90f46d808c4d4ac63bef7b026ac203b7be7` (parent `a7de8a76`) | yes |
| `A7_CERTIFIED_HEAD` | commit | `e6238be926f1ea35b73d4f76ea0bab2b3039a66e` (parent `3d0ff90f`) | yes |
| `FINAL_RESULT_BLOB` | blob | `a496aa6e2837d0bfdafe8f6ff01d116b736f2aed`, 135146 bytes | yes |
| `FINAL_RESULT_SHA256` | measured | `2c2353c2…4e3ce9` over the blob bytes | **yes** |

`RUN_ID` in the finalizer JSON equals `a7cp01-run.R4-f0ec82ad-20261210T234744Z-d3649f2ea63d`,
`finalized=true`, `reason_codes=[]`, `publication_target=refs/heads/arena/2992a1da-agrisence`.
A7 closure is adopted as recorded; **no campaign was re-run, no signature requested, no consumed
authorization touched**.

## The decisive branch fact

`parallel/a7-secure-transport` = `d57dfd05` and does **not** contain the A7 work. The A7 source,
harness, plugin and tests exist only at `f0ec82ad`. The A7 tree is built on a lineage that
**predates F02-C and F03** — against the current candidate it shows `iot/f02_ingest.py`,
`iot/f02c_*.py`, `iot/f03_*.py` as **deleted** and `f02_b23_executor.py` as **modified**:

```
iot/f02_ingest.py            DELETED at f0ec82ad
iot/f02_b23_executor.py      MODIFIED at f0ec82ad   (protected B4 blob 0e5c803f does not survive)
iot/f02c_*.py (5 files)      DELETED
iot/f03_*.py (11 files)      DELETED
```

**Consequence:** the accepted A7 tree cannot be merged or cherry-picked. Any reuse must be
concept-level re-implementation against the accepted F02/F03 blobs, or a separately reviewed
port. This confirms the packet's "no full A7 branch merge, no source copy or import".

## Reuse surface, classified

### (a) Host-only feasibility and evidence machinery — NOT reusable as product code

`a7h/r3_cli.py` (231 KB), `r3_finalize.py` (196 KB), `r3_control_manifest.py` (156 KB),
`r3_verify.py`, `r3_evidence.py`, `r3_gate.py`, `ns_worker.py`, `private_root.py`,
`g02_supervisor.py`, `closeout_inventory.py`, and `harness/tests/` (26 files).
Purpose: run a bounded campaign, isolate it in a netns, emit evidence, certify a manifest.
Value to F04: **patterns**, not imports — process identity observation, listener enumeration,
pre/post fingerprints, fail-closed teardown, artifact inventory. Reimplementing this machinery for
F04 would be a second evidence framework; Central's F04 packet should reuse the *existing*
`cp01_verify_wrapped_run.py` / `a3_run.py` pair instead.

### (b) Broker-derived authenticated principal propagation — REUSABLE MECHANISM

`harness/plugin/a7_identity_forward.c` (+ `build_plugin.sh`, 3.6 KB). A Mosquitto 2.0.x plugin
that moves messages from a source pattern to `<trusted_prefix><topic>` and replaces the payload
with a JSON envelope carrying **broker-derived** metadata plus the exact original application
bytes (base64). Key properties read from the source:

* principal read from `mosquitto_client_username` — the broker's own authenticated context;
  **never** from payload, topic, MQTT properties or client identifier;
* client identifier reported as caller-selected metadata only;
* the plugin never parses the application payload; raw bytes recoverable byte-for-byte;
* `envelope` mode (works with MQTT 3.1.1 receivers) vs `property` mode (MQTT 5 only).

This is exactly the "trusted publisher principal propagation" F04 §6.5 requires before Mosquitto
can be a candidate. It is a *feasibility adapter*, explicitly not the F04 gateway.

### (c) Trusted-context evaluation model — REUSABLE STAGE DESIGN

`a7h/trusted_context.py` (23 KB). 17 named rejection stages
(`trusted_context.envelope_structure` → `principal_present` → `principal_mapping` →
`credential_lifecycle` → `source_topic_binding` → `raw_json_parse` → `f01_validation` →
`identity_claim` → `session_binding` → `boot_binding` → `binding_revision` →
`stream/channel/resource_capability` → `transport_policy` → `transport_policy_retain` →
`accepted`). Every negative control reports the **actual causal rejection stage**. F04 should
adopt this stage vocabulary for its own authenticated-gateway rejection reporting.

### (d) F01 protocol and accepted vector reuse — DIRECTLY REUSABLE (verified identical)

`a7h/f01reuse.py` pins the accepted F01 authorities by SHA-256 and loads them read-only. All three
pins match the current HEAD bytes **exactly**:

```
iot/f01_contracts.py                        2798037d7aad2626723f629da272a2e69f1ff33de180b95a8661a8f9b0a58452  MATCH
contracts/f01/v3/message.schema.json        5d3e43e992079c5cd21411bbde31c409578a9abb8a2e184677330332a9ba4648  MATCH
contracts/f01/vectors/v2/vectors.json       2574c4c2128c9a9427952db2538d91d8b5d438e3acfd7f95547439284e215848  MATCH
```

`iot/f01_contracts.py` blob `33b3d633` is unchanged at `35ad78c8`, `c3beeee0` and `a3d1983`. So the
A7 F01 reuse is valid against the current candidate, and F04 can reuse the same digest-binding
pattern (which is also the A5 "source identity and cleanliness" property).

### (e) Synthetic registry and policy fixtures — NOT AUTHORITY

`a7h/synthetic.py` + `harness/fixtures/synthetic_registry.json`, `r2_policy.py`, `r2_authority.py`.
Synthetic principals, synthetic lifecycle states, an in-memory registry. Explicitly not
authoritative. **A7 synthetic authority is not F02 authority** — F04 must resolve every principal
against `iot/f02_ingest.py::_load_authority` durable state (see 05).

### (f) Potentially reusable transport mechanisms

`a7h/supported_profile.py` (17 KB): exact-bytes enumeration of one loopback TLS listener, password
auth with anonymous disabled, finite ACL, trusted namespace, CA/server-cert/key path assignment with
key/cert correspondence and server-cert chain/IP identity, byte hashes of config/ACL/password
file/registry/adapter/broker executable, post-start PID/executable/plugin inode/namespace/listener
ownership observation, `verify_supported_live` re-check that stops the broker on change.
`a7h/supported_receiver.py`, `a7h/acl_preflight.py`, `a7h/wiretap.py`, `a7h/client.py`,
`a7h/boundary.py`, `a7h/unixaddr.py`.

These are the mechanisms F04 needs for "secure MQTT broker and authenticated gateway". Selected
profile facts to carry forward: server-authenticated TLS + synthetic password auth (not mTLS), no
MAC on the envelope, TLS server verification ≠ authenticated publisher identity, SUBACK does not
establish read authorization.

A7 selects **Mosquitto 2.0.x** as the broker family. F04 is authorized to use a Mosquitto candidate
only if that principal propagation is proven — mechanism (b) is the proof path.

### (g) Certification and publication infrastructure — NOT reusable for F04

`r3_finalize.py` / `r4_issuance.py` / `A7 real Phase B finalizer` implement a one-shot,
authorization-consuming certification protocol. F04 must not inherit it, and its consumed
authorization must never be re-used.

## What A7 does **not** cover for F04 (actual gaps)

1. **No F02 consumption at all.** `trusted_context.py` models a future F02-B4 boundary against a
   *synthetic* registry; it never opens `iot/f02_ingest.py`, never reads `iot_session`,
   `iot_credential_ref`, `iot_binding_revision`, `iot_tenant`.
2. **No F03 consumption.** No command ledger, no outbox, no ACK/result admission, no domain
   correlation. A7 gates expire and de-duplicate *transport envelopes*, not F03 commands.
3. **No camera/HTTP path.** F04's camera command stub is out of A7 scope entirely (HTTP/HTTPS
   upload is a distinct contract per §6.5).
4. **No continuous main-node simulation.** A7 is a bounded campaign, not a persistent simulator.
5. **`tests/*.py` count 26** — those are A7's own transport controls, bound to its fixture tree;
   none of them can run against the current candidate without the A7 `a7h` package and its
   synthetic registry.
