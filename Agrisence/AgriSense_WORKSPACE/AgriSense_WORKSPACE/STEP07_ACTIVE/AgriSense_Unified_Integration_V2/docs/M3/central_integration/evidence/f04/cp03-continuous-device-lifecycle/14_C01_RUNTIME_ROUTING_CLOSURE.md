# C01 — Real Runtime Routing: Closure of Central's First Gap

**Date:** 2026-12-11
**Environment:** supplementary runtime (NOT canonical, NOT qualified — P1 owns qualification)
**Determination:** `C01_CLOSED` on the supplementary runtime
`PHASE_COMPLETED=false`, `CENTRAL_ENGINEERING_ACCEPTED=false`

---

## 1. The defect Central named

`MqttTransport._convert_trusted` built every broker-forwarded delivery with

```python
delivery_kind=deliver_on or 'telemetry'
```

The runtime's routing was already correct; the *kind* it routed on was a hard-coded
default. Consequently a real ACK or a real result arriving over the normal
device → Mosquitto → trusted-forwarding-plugin → `MqttTransport` → `ContinuousRuntime`
path was structurally relabelled `'telemetry'` before the runtime saw it, and would be
handed to F02 ingest instead of the F03 connected receipt boundary. The G7p_2 controls
proved the *component* (delivery → `admit_receipt`) but never the *normal runtime path*.

## 2. The correction

Two production corrections, both in the F04 modules the packet authorises.

### 2.1 `iot/f04_mqtt_adapter.py` — classify, never default

`_classify_forwarded()` derives the kind from
`iot.f01_contracts.validate_message(payload, expected_deployment=…, expected_protocol_version=PROTOCOL_VERSION_V3)`
— the same accepted v3 structural validator the gateway runs — and requires:

1. the payload is structurally valid under the accepted F01 v3 contract;
2. it is an up-direction frame whose `stream` is its `kind`;
3. it arrived on that node's exact server-owned up topic (`agrisense/up/{node_id}`).

An unclassifiable payload raises `MqttTransportRefused`. Absence of a valid
classification is **not** `'telemetry'`.

`_convert_trusted()` now calls this with `node_id=verified.mapping.node_id` — the node
the *verifier* resolved for the broker-named publisher, which is server-owned. It is not
the node the frame claims.

### 2.2 `iot/f04_runtime.py` — accept the verifier's provenance key

`_receipt_source_id()` read `provenance['topic']`, but the accepted broker verifier
records `provenance['source_topic']`. No real broker-forwarded receipt could therefore
ever supply the provenance the function demanded, so **every** real ACK/result refused
with *"a receipt carries no server-recorded forwarding provenance"*. The function now
accepts either key. This does not loosen the rule:

* the value must still be the forwarding namespace the broker assigned;
* a delivery carrying neither still refuses;
* the receipt digest is still keyed on `principal_ref`, `credential_version`,
  `environment` and the forwarded namespace, so two publishers on one topic tail cannot
  collide.

## 3. A wrong turn, recorded rather than hidden

The first implementation *also* enforced node identity inside `_classify_forwarded`
(broker-attributed node == frame-claimed node). The accepted G3 identity control
(`test_G3_i_a_node_claiming_another_nodes_identity_is_refused`) caught it:

```
RuntimeFailed: ingress receive failed: MqttTransportRefused: the broker attributes
this frame to node 'n' but the frame claims node 'n2'
```

The runtime treats a raising `receive()` as a **failed ingress worker** and stops. So a
duplicated identity check turned one impostor frame into a denial of service for every
honest node. Identity is the **gateway's** rule: `Gateway.ingest`/`admit_receipt` return
a *recorded* refusal with a stage and leave the durable ingress untouched. The duplicate
check was removed and the boundary restored to its accepted division of labour —
transport classifies, gateway authorises and records.

A second self-inflicted error is recorded for the same reason: an early version of the
C01_6 control ended with `assert refused or True`, which cannot fail. It was replaced
with assertions that fail if the frame is admitted **or** if the runtime dies instead of
refusing.

## 4. Controls

New file `tests/test_f04_runtime_routing.py`, 7 controls:

| Control | What it establishes | Pre-fix behaviour |
|---|---|---|
| C01_1 | a forwarded heartbeat is classified `heartbeat`, not `telemetry` | killed |
| C01_2 | telemetry **and** heartbeat reach durable F02 through the normal runtime | killed |
| C01_3 | an ACK reaches the F03 receipt boundary through the normal runtime | killed |
| C01_4 | a result reaches the F03 receipt boundary through the normal runtime | killed |
| C01_5 | an unclassifiable payload is refused, not defaulted | killed |
| C01_6 | a frame claiming another node is refused **by the gateway** and the runtime survives | killed |
| C01_7 | the mandated startup preflight runs on the same path that routes | survives (see §5) |

Every control runs a real device on its own certificate through the real loopback
Mosquitto and the real trusted-forwarding plugin. Nothing replaces a delivery kind by
hand (`deliver_on` appears nowhere in the file), calls a gateway boundary directly, or
patches a classifier.

## 5. Mutation causality

Isolated copy of the tree at `/tmp/a3-tmp/mut-c01-full` (mode 0700), with the single
editing mutation `delivery_kind=deliver_on or 'telemetry'` reinstated. The imported
module was confirmed to be the mutant (`/tmp/…/iot/f04_mqtt_adapter.py`). The
`OWNER_HARDWARE_INVENTORY_V2.json` (sha `8c6f3c2c…`) was copied in, because without it
every test failed for an unrelated provisioning reason — an environment artefact is not
a kill and was not counted as one.

```
5 failed, 2 passed in 139.93 s
FAILED C01_1  C01_3  C01_4  C01_5  C01_6
```

C01_1's failure message is the defect verbatim:

```
- heartbeat
+ telemetry
```

C01_7 survives the mutation legitimately: it asserts that the preflight *runs* and that
routing still works afterwards, and the mutant still admits a *telemetry* frame. It is a
preflight control, not a classification control, and is not claimed as a classification
kill.

## 6. Regression

**New controls, standalone:** 7 passed in 140.92 s.

**Affected F04 regression at a coherent boundary:**

```
tests/test_f04_runtime_routing.py tests/test_f04_continuous_runtime.py
tests/test_f04_main_node.py test_f04_pump_connected.py
test_f04_restart_recovery.py test_f04_camera_node.py
test_f04_lifecycle_corrections.py test_f04_dual_window.py
80 passed in 327.42 s, 0 brokers
```

**The committed 83-case CP03 population, unchanged:**

```
83 passed in 167.61 s, 0 skipped, 0 brokers, database ABSENT
```

(committed baseline at `d62fd831` was 83 passed in 166.02 s)

**G4 receipt-identity suite:** 18 passed — the `source_topic` acceptance does not
weaken receipt attribution.

**Protected module shas unchanged:**

```
iot/f04_gateway.py       1a4d46e64ccc083a…
iot/f04_main_node.py     84adfdad779e56b3…
iot/f04_camera_node.py   7d2fc2e7fc277bc4…
```

No F01/F02/F03 contract, scientific profile, historical test or domain owner was
modified. No second ledger, outbox, command ledger or classifier was created.

## 7. What this does not claim

* Not a qualified-runtime result. The runtime is supplementary; P1 owns qualification.
* No connected capture, JPEG storage, upload or disease inference.
* No physical actuation and no calibrated-volume claim.
* `C02`–`C06` remain open. `STATUS=F04_CP03_BLOCKED_WITH_ACTUAL_EVIDENCE`.
