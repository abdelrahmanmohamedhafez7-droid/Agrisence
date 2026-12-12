# CP02-R2 — T1–T10 Control Results

All results are from committed JUnit (`junit-broker-r2.xml`), not transcribed from console.
Broker: **mosquitto 2.0.23**. Client: **paho-mqtt 2.1.0**. Protocol: **MQTT 5** unless noted.

New module: `tests/test_f04_trusted_publisher.py` — **13 nodes**.
Population after CP02-R2: **53 broker nodes, 0 failures, 0 skips** (40 carried + 13 new).

---

## T1 — two authenticated identities resolve from the broker-owned path

`test_f04_trusted_publisher.py::test_T1_each_device_resolves_from_the_broker_named_publisher`

Two real devices publish independently; a witness subscriber captures what the broker actually
forwarded.

| Observation | Value |
|---|---|
| envelope for `agrisense/up/n` | `f04_publisher == "device-one"` |
| envelope for `agrisense/up/n2` | `f04_publisher == "device-two"` |
| server-side resolution | `principal` vs `impostor` — **different principals** |

Publisher identity came from the broker's authenticated connection context in both cases. Killed
by mutant `M-R2-1` (publisher read from client id instead) and by `M-R2-3` (namespace writable).

## T2 — a device cannot become another by anything it controls

`::test_T2_no_device_controlled_field_changes_the_broker_named_publisher`

Device `d2` (certificate CN `device-two`) publishes while lying in every way available to it:

- **client id** set to `device-one`
- **payload** forged as `{"f04_publisher":"device-one"}`
- **MQTT 5 user properties** forged as `f04_publisher=device-one` and
  `a7-authenticated-principal=device-one`

Result: the broker named **`device-two`**. The client id was forwarded, but only as
`f04_client_id_caller_selected`, explicitly labelled as caller-selected metadata rather than
identity. The payload's lie survived only as exact bytes.

**This is the control that kills `M-R2-1` conceptually**: under that mutant the spoofed client id
*becomes* the published identity, which is precisely the failure mode Central described.

## T3 — no device can inject into the trusted namespace

`::test_T3_a_device_cannot_inject_into_the_trusted_namespace`

Device `d2` hand-writes a complete, well-formed envelope with `f04_publisher: "device-one"` and
publishes it directly to `f04/trusted/agrisense/up/n`.

| Observation | Value |
|---|---|
| delivered to a witness subscriber | **no** — nothing arrived |
| broker journal | `Denied PUBLISH from forge-T3 (…) 'f04/trusted/agrisense/up/n'` |

The denial is a **broker-recorded fact**, not an inference from silence.

**Honest note on mutants here:** removing the explicit `topic deny` line (`M-R2-2`) did **not**
kill T3 — correctly, because Mosquitto's ACL is default-deny, so removing an explicit denial
grants nothing. That mutant was a no-op, not a surviving gap, and it is recorded as such rather
than counted as a survivor. The guard was mutated properly instead: `M-R2-3` replaces the deny
with an explicit `topic write`, which **does** kill T3.

## T4 — fabricated provenance cannot reach admission

`::test_T4_a_fabricated_context_without_broker_provenance_is_refused` (in-process negative)
`::test_T4b_an_unenrolled_broker_publisher_is_refused_at_the_boundary` (real broker)

T4: a context constructed in-process claiming `assertion_source='broker_authenticated_channel'`
and carrying `publisher_provenance` is refused, because it carries no attestation any verifier
issued. A label is not an authentication.

T4b is the case that matters most for this checkpoint: device `device-two` is a **genuinely
authenticated** broker subject, and a verifier that enrolls only `device-one` refuses it —

> `the broker authenticated a publisher 'device-two' that has no server-side enrollment; a
> broker-authenticated stranger is still a stranger`

This is the distinction CP02-R1 could not make and is the reason the reconstruction was weaker:
"the broker authenticated them" and "this server accepts them" are two separate facts, and only
the second one authorizes admission.

## T5 — bytes, source topic and publisher stay associated

`::test_T5_exact_bytes_source_topic_and_publisher_arrive_together`

Payload deliberately chosen to break a text pipeline:

```python
exact = b'\x00\x01\xfe\xff\r\n{"not":"json"}\x7f'
```

| Assertion | Result |
|---|---|
| `delivery.raw_payload == exact` | **exact** |
| `delivery.observed_topic == 'agrisense/up/n'` (source topic restored) | **yes** |
| `principal_ref == 'principal'` | **yes** |
| `provenance.publisher_provenance == 'broker_forwarded_authenticated_publisher'` | **yes** |
| `provenance.broker_publisher == 'device-one'` | **yes** |

Killed by `M-R2-1` and `M-R2-3`.

## T6 — replayed, expired, mismatched and unauthenticated evidence refused

| Control | Refusal asserted |
|---|---|
| `::test_T6_a_mismatched_envelope_is_refused_by_the_receiving_guard` | a forwarded topic that does not equal `prefix + f04_source_topic` is treated as forged |
| `::test_T6b_a_truncated_envelope_is_refused` | declared `f04_payload_len` ≠ actual bytes ⇒ length mismatch |
| `::test_T6c_an_unauthenticated_envelope_is_refused` | `f04_authenticated` not true ⇒ no broker-authenticated publisher |
| `::test_T6d_an_outside_namespace_message_is_refused` | a message outside `f04/trusted/` has no broker hop behind it |
| `::test_T6e_a_retained_forward_is_refused_at_the_verifier` | a retained replay has no live publishing connection |
| `::test_T6f_a_mismatched_forward_decision_is_refused` | broker-named publisher ≠ enrolled subject |
| `::test_T6g_a_broker_context_without_an_attestation_is_refused` | label with no issued attestation |

T6's tampering is done on a **genuine** forwarded message captured from the real broker, then
mutated — because the namespace itself is not writable (T3), so this is the only honest way to
exercise the receiving guard.

## T7 — current F02 revocation still prevents admission after transport authentication

**Carried, not re-run.** `test_f04_connected_lifecycle.py::test_C1_N2_revoked_f02_credential_refused_while_f03_still_authoritative`
and `::test_C1_N6b_post_consumption_recheck_detects_a_revocation_that_pre_check_missed` are in
the isolated population (153 passed) and were not affected by the trust change: the trusted
publisher path terminates at `derive_f02_principal`, which produces a principal that F02 then
authorizes by its own rules, unchanged.

## T8 — the broker→Gateway→F02 chain succeeds with the final mechanism

`test_f04_broker_to_f02_chain.py::test_K1_a_broker_delivery_is_admitted_by_a_real_gateway_into_real_f02`
— **carried and passing** (see `../../cp02-secure-broker/04_STAGE_A_E_ACCEPTANCE_EVIDENCE.md` §K).

**Correction, per Central:** that control *does* reach `submit_ingest` — it calls
`Gateway.ingest` against a real `SimulationExecutor`, and `f04_gateway.py:359` submits into F02.
The CP02-R1 statement that "CP02 never enters `submit_ingest`" was wrong and is corrected in
`02_EXECUTION_FLOW_CORRECTION.md`. What CP02 does not do is enter the F02-B23 **worker entry
ownership gate** that `A6_INT_01`'s residual is about.

## T9 — authorized outbound command and authenticated ACK/result path

**Carried.** `test_f04_connected_lifecycle.py::test_C2_P_real_claim_reaches_the_transport_exactly_once`,
`::test_C2_N7_possibly_sent_dispatch_is_not_retryable`,
`test_f04_mqtt_adapter.py::test_adapter_dispatches_a_command_and_the_broker_accepts_it`.

The trusted-publisher change is inbound-only: `dispatch()` and the outbound path were not
modified, so these remain valid without re-execution beyond the population runs.

**No row here treats a broker PUBACK as device acknowledgement or domain completion.** The
codebase keeps `DOMAIN_OUTCOME_UNKNOWN` non-retryable precisely to prevent that.

## T10 — interruption does not become a safe retry

**Carried.** `test_f04_mqtt_reconnect.py::test_R7_a_broker_killed_mid_dispatch_is_interruption_not_refusal`
— real broker hard-killed mid-dispatch; outcome is *interrupted*, never *refused*.

---

## Causal mutations applied to the new trust mechanism

| Mutant | Change | Result |
|---|---|---|
| `M-R2-1_broker_username_to_client_id` | plugin reads `mosquitto_client_id` instead of `mosquitto_client_username` | **KILLED** — T1, T2, T5 fail |
| `M-R2-3_trusted_namespace_writable` | ACL grants devices `topic write f04/trusted/#` | **KILLED** — T1, T2, T3, T5 fail |
| `M-R2-2_explicit_deny_removed` | ACL deny line deleted | **no-op, not a survivor** — the ACL is default-deny, so deleting an explicit denial changes no behaviour. Recorded to avoid counting a non-mutation as a gap. |

No unrelated failure was counted as a kill: every kill above is in a control that names the
trusted-publisher mechanism, and each was re-run in isolation to confirm the failing node.

## Population accounting

| Set | Nodes | Status |
|---|---|---|
| Carried broker controls | 40 | re-executed this checkpoint, 0 failures |
| New T controls | 13 | new, 0 failures |
| **Broker population total** | **53** | **0 failures, 0 skips** |
| Isolated population | 153 | re-executed, 0 failures — **disjoint** from the broker set |

The 153 and the 40 were disjoint by module set in CP02-R1; the 13 new nodes live in one new
module (`test_f04_trusted_publisher.py`) that is not in either prior list, so disjointness is
preserved and the accounting is 153 + 40 + 13 = 206.
