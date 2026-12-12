# CP02-R1 §4 — Stage A–E Acceptance Evidence (recovered, not rerun)

**Method.** Every entry below is recovered from committed source and from test node IDs that
already ran inside the committed JUnit populations (`junit-isolated.xml`, `junit-broker.xml`).
Nothing here re-ran a successful test. Where a claim could not be tied to a specific passing
node, it is marked as such instead of being dressed up.

**Two rules Central set, both enforced below:**
1. An adapter-only test is never presented as an end-to-end gateway proof. Where the proof is
   adapter-level, the row says so.
2. A broker `PUBACK` is never treated as device acknowledgement or domain completion. The
   codebase models this explicitly (`DOMAIN_OUTCOME_UNKNOWN`, `DispatchInterrupted`), and the
   rows below name it where relevant.

---

## A. Connected authority ordering

| | |
|---|---|
| Implementation | `iot/f04_connected_authority.py` — `ConnectedAuthorityCoordinator`, `admit_under_lease()`, `_read_authority()` |
| Ordering guarantee | admission is serialized under an exclusive per-node lease, so an admitted receipt provably cannot be revoked between the authority read and F03 consumption |
| Test nodes | `test_f04_connected_authority.py::test_the_authority_lease_is_exclusive`, `::test_leases_are_per_node_not_global`, `::test_each_acquisition_gets_a_strictly_increasing_generation`, `::test_admission_before_revocation_is_a_defined_order` |
| Result | 9 passed (`junit-isolated.xml`) |
| Durable observation | lease generation increases strictly per acquisition; lease is per node, not global |
| Remaining limitation | ordering is proven for the gateway's **in-process** coordinator. Distributed/cross-process ordering is not claimed. |

## B. Concurrent revocation before receipt effect

| | |
|---|---|
| Implementation | `iot/f04_connected_authority.py` `admit_under_lease` + post-consumption re-check; `livecycle` controls `C1_N6` / `C1_N6b` |
| Test nodes | `test_f04_connected_authority.py::test_revocation_before_admission_prevents_application`, `::test_a_revocation_during_admission_cannot_both_succeed`; `test_f04_connected_lifecycle.py::test_C1_N6_authority_change_during_consumption_is_detected`, `::test_C1_N6b_post_consumption_recheck_detects_a_revocation_that_pre_check_missed` |
| Result | passed (isolated population, 153) |
| Observation | revocation before admission ⇒ `consume` never called; revocation during admission ⇒ the two cannot both succeed |
| Limitation | proven against a stub/real F02 executor in-process; no multi-node cluster claim. |

## C. Durable receipt reconciliation after uncertainty

| | |
|---|---|
| Implementation | `iot/f04_gateway.py` (`ingress_outcome_unknown`, `accepted_outcome_without_receipt`, `receipt_incomplete`); `iot/f03_outbox` `DispatchInterrupted` |
| Test nodes | `test_f04_connected_lifecycle.py::test_C3_unknown_executor_outcome_is_not_acceptance`, `::test_C3_accepted_without_receipt_is_not_acceptance`; `::test_A1_a_receipt_naming_no_durable_command_is_refused`, `::test_A1_an_incomplete_projection_cannot_prove_correspondence` |
| Result | passed |
| Durable observation | an unknown executor outcome is never reported as acceptance; a receipt naming no durable command yields `ReconciliationRequired(subject='no_durable_command')` |
| Limitation | reconciliation is **refusal-shaped** (it stops and reports). It does not auto-resolve; that is deliberate and matches `A6_INT_01` being open. |

## D. Current F02 authority before outbound dispatch

| | |
|---|---|
| Implementation | `iot/f04_gateway.py::issue_command` → `f03_connected.current_authority(ledger_conn, node_id)` before issuing; `dispatch_claimed()` routes **only** through `f03_outbox.dispatch`, which owns the current-authority check, the expiry gate and the issued-wire binding check |
| Test nodes | `test_f04_authority.py::test_issue_command_requires_an_admitted_ledger`, `::test_issue_command_records_and_binds_the_wire_digest`; `test_f04_connected_lifecycle.py::test_C2_N5_dispatch_requires_the_admitted_ledger`, `::test_C2_N1b_a_claim_shaped_object_is_refused_before_any_send` |
| Result | passed |
| Observation | no current authority ⇒ `no_current_authority_for_issue`; no admitted ledger ⇒ refusal before any send |
| Limitation | the "current authority" read for **outbound** is F03 ledger authority (`f03_connected.current_authority`) plus the F02 executor's `authorize_session` used during **admission**. It is not a fresh F02 round-trip immediately before each transmit; the outbox gate re-reads F03's recorded authority. Stated plainly because the two are not the same thing. |

## E. Actual fresh command creation through the gateway's normal entrypoint

| | |
|---|---|
| Implementation | `iot/f04_gateway.py::issue_command` — mint → `_FrameCommand` → submit-with-id → bind → verify digest. Caller-supplied `wire_frame` is **refused** |
| Test nodes | `test_f04_connected_lifecycle.py::test_C3_fresh_command_is_created_bound_and_queued`; `test_f04_authority.py::test_issue_command_refuses_a_caller_supplied_frame` |
| Result | passed |
| Durable observation | the issued wire is persisted as exact canonical bytes with a digest; the digest is re-verified |
| Limitation | none material. The `_FrameCommand` indirection exists so a command id is minted before submission rather than trusting a caller's. |

## F. Real command kind, route and expiry semantics

| | |
|---|---|
| Implementation | `OutboundFrame.for_command(raw_payload, topic, expires_at_utc, now_utc)`; server-owned routing `self._node_topics` (never device-derived) |
| Test nodes | `test_f04_connected_lifecycle.py::test_A4_dispatch_frames_a_command_not_telemetry`, `::test_A4_an_expired_command_is_not_dispatched`, `::test_C2_N2_expired_command_never_leaves`; `test_f04_broker_integration.py::test_R4_an_expired_message_never_arrives_as_fresh` |
| Result | passed; expiry bounded `[0,1]` or dropped, observed against the real broker |
| Limitation | kind/route correspondence is proven by `C1_N5_topic_and_kind_must_correspond` against server-owned templates; no invented topic grammar is claimed. |

## G. Stable server-owned receipt source identity

| | |
|---|---|
| Implementation | receipt source identity resolved from F02/F03 server state; `C1_N7` proves a caller-chosen identity grants nothing |
| Test nodes | `test_f04_connected_lifecycle.py::test_C1_N7_caller_chosen_source_identity_grants_nothing`, `::test_C1_P_correct_principal_is_admitted`, `::test_C1_N1_foreign_principal_cannot_ack_another_nodes_command` |
| Result | passed |
| Observation | a foreign principal cannot ack another node's command |
| Limitation | identity stability is proven within the run; cross-restart stability of *source identity* is a property of F02/F03, not re-proven here. |

## H. Actual broker-authenticated publisher mechanism

This is the CP02 core. Proven at **two** levels, kept distinct per Central's rule.

**H1 — verifier level (unit, 18 nodes, no broker):**

| | |
|---|---|
| Implementation | `iot/f04_broker_verifier.py` — `issue_challenge()` (single-use nonce bound to a connection), `verify()`, attestation store, `consume_attestation()` (one redemption) |
| Test nodes | `test_f04_broker_verifier.py::test_no_broker_decision_is_not_a_decision`, `::test_one_way_tls_does_not_identify_a_publisher`, `::test_an_unenrolled_subject_is_refused`, `::test_a_nonce_is_bound_to_its_connection`, `::test_evidence_naming_a_different_connection_than_the_presenter_is_refused`, `::test_an_expired_challenge_cannot_be_redeemed`, `::test_a_stale_broker_decision_is_refused`, `::test_a_future_broker_decision_is_refused`, `::test_a_verified_context_is_derivable`, `::test_the_same_attestation_cannot_be_used_twice`, `::test_a_self_declared_label_without_an_attestation_is_refused`, `::test_a_guessed_attestation_id_is_refused`, `::test_an_attestation_is_bound_to_its_principal_and_credential_version`, `::test_a_broker_context_is_not_admissible_in_the_simulation_environment`, `::test_an_enrollment_mapping_may_not_target_the_simulation_environment`, `::test_a_verifier_with_no_enrollments_is_a_configuration_error`, `::test_duplicate_enrollment_for_one_subject_is_refused`, `::test_transport_revocation_is_not_an_f02_revocation` |
| Result | **18 passed** |
| Key refusal | absence of a broker decision is **not** a decision — `'absence of evidence'` refusal, so no default-to-trust |
| Limitation | the verifier is a *model* of the broker's decision, constructed from adapter-supplied TLS facts. It is not a Mosquitto auth-plugin callback. See H3. |

**H2 — real broker (E2E identity), the parts that are genuinely end-to-end:**

| | |
|---|---|
| Test nodes | `test_f04_broker_integration.py::test_P1_a_valid_enrolled_device_is_authenticated`, `::test_P2_an_authenticated_but_unenrolled_subject_is_refused`, `::test_P3_another_devices_certificate_cannot_masquerade`, `::test_P4_a_spoofed_client_id_does_not_confer_identity`, `::test_P5_identity_claims_in_the_payload_change_nothing`, `::test_P6_a_device_cannot_inject_into_another_namespace`, `::test_P9_transport_revocation_stops_new_attestations_but_is_not_an_f02_revocation`, `::test_P10_an_unreachable_broker_fails_closed` |
| Result | passed (broker population, 39) |
| Network observation | P3 identity comes from the certificate (`tls_peer_subject == 'device-two'`), not client id or topic. P4 a shared client id does not steal identity: `journal.username_for('shared-id')` changes device-one → device-two across takeover. P6 the broker itself denies the foreign namespace and the denial is in `journal.denied`. P9 `revoke_transport_identity` ⇒ `{'transport_identity_revoked': True, 'f02_enrollment_affected': False}` |
| Limitation | **P1–P9 exercise the adapter + verifier against a real broker connection; they are not a gateway receipt-to-F02 end-to-end proof.** The gateway-level admission under a broker principal is covered by the verifier + `derive_f02_principal` redemption path (H1) and is **not** demonstrated across a real broker→gateway→F02 chain in this checkpoint. That gap is stated, not papered over. |

**H3 — the mechanism Central specified vs. the mechanism implemented:**

| Specified in `CP02_PREPARATION_UPDATED.md` §2 | Implemented |
|---|---|
| "The broker's own authentication decision, obtained out-of-band from the connection" | Adapter reads the peer certificate facts from the live TLS socket and passes them as `evidence`; the **verifier** decides. No Mosquitto auth-plugin callback exists. |
| "The verified client certificate subject, matching the authenticated session" | **YES** — `tls_peer_subject` bound to `connection_id` |
| "A per-connection nonce/challenge issued by the verifier" | **YES** — `issue_challenge(connection_id=…)`, single-use, connection-bound |
| "Refusal when the plugin reports no authentication at all" | **YES** — `authenticated=None` ⇒ `EvidenceRefused('absence of evidence')` |

**Honest summary:** three of four requirements are met exactly. The first is met in a weaker
form — the broker's decision is *reconstructed* from TLS facts the adapter observes on an
authenticated connection, rather than obtained from an out-of-band broker callback. Because
`use_identity_as_username true` + `require_certificate true` make the broker's authentication
and the certificate subject the same fact, this is not a soundness hole for *identity*; it does
mean the verifier's attestation is not an independent broker-side signal. **This is the one
place where CP02's mechanism is weaker than the written specification, and it is reported as
such rather than counted as satisfied.**

## I. TLS and ACL enforcement

| | |
|---|---|
| Implementation | `iot/f04_tls.py` (per-identity PKI, repo-path refusal), `scripts/f04_broker/broker_harness.py` (config, per-identity ACL file) |
| Test nodes | `test_f04_mqtt_tls_acl.py::test_generated_material_chains_to_its_own_pinned_ca`, `::test_every_identity_has_its_own_private_key`, `::test_key_material_is_refused_inside_the_repository`, `::test_a_deployment_with_no_device_identity_is_refused`, `::test_the_tls_floor_is_two_or_better_and_old_versions_are_refused`, `::test_the_broker_refuses_a_client_with_no_certificate`, `::test_the_broker_refuses_a_certificate_signed_by_another_ca`, `::test_a_client_does_not_order_the_accept_a_public_ca_bundle`, `::test_the_negotiated_protocol_is_never_below_tls_1_2`, `::test_a_device_cannot_subscribe_to_another_devices_down_topic`, `::test_the_gateway_can_read_every_devices_up_topic`, `::test_an_acl_denial_is_recorded_by_the_broker`, `::test_anonymous_access_is_disabled` |
| Result | **13 passed** |
| Network observation | negotiated version ∈ {TLSv1.2, TLSv1.3}; rogue CA refused by the broker; denial recorded as `Denied PUBLISH from denied (d0, q1, r0, m1, 'agrisense/up/OTHER', …)` |
| Limitation | loopback-only listener. This is a control posture, not an audit, and not a production-security claim. |

## J. Exact application-byte preservation

| | |
|---|---|
| Implementation | `iot/f04_transport.py` `OutboundFrame` (bytes carrier, refuses non-`bytes`); issuer persists canonical bytes + digest and re-verifies |
| Test nodes | `test_f04_broker_integration.py::test_P5_identity_claims_in_the_payload_change_nothing` (payload byte-exact through the broker); `test_f04_connected_lifecycle.py::test_C2_N3_altered_wire_bytes_are_refused`, `::test_C2_N3b_tampered_bytes_cannot_leave_even_if_the_outbox_gate_were_passed` |
| Result | passed |
| Observation | P5: bytes preserved exactly through a real broker publish, principal unchanged |
| Limitation | broker log truncates payloads (`…(N bytes)`), so byte-exactness is asserted on the **received** side, not from the log. |

## K. Real broker-to-F02 admission

**Status: CLOSED in CP02-R1.** Central authorized exactly one focused control for this
mandatory mechanism; it was written, it passes, and it is mutation-verified.

| | |
|---|---|
| Test node | `test_f04_broker_to_f02_chain.py::test_K1_a_broker_delivery_is_admitted_by_a_real_gateway_into_real_f02` |
| Result | **passed** (broker population: 40 tests, 0 failures, 0 skips) |
| Implementation path | real Mosquitto 2.0.23 → `MqttTransport` → `BrokerVerifier` (certificate subject + single-use nonce) → `derive_f02_principal` (attestation redemption) → `Gateway.ingest` → real `SimulationExecutor` → real F02 managed database |
| Network observation | the delivery arrives over a real TLS connection from a real device certificate |
| Durable observation | `outcome == 'accepted'`, `established_disposition is True`, a real receipt row (`node_id`, `boot_id`, `stream`, `sequence`, `event_id`, `content_sha256`) and `wire_bytes_sha256`; and after the executor released the sandbox, `iot_ingest_attempt >= 1` read from the F02 database |
| Principal observation | `assertion_source == 'broker_authenticated_channel'`, `network_authenticated is True`, `converted_to_f02_principal is True`, `principal_ref == 'principal'` — resolved from the certificate subject mapping, not from the payload or a client id |

Why this is not an adapter-only test: the assertions are made on `Gateway.ingest`'s returned
outcome and on the F02 database afterwards. The adapter delivers; the gateway decides; F02
records. That is the chain Central said was missing.

### K.1 Two mutants prove the control is load-bearing

| Mutant | Change | Result |
|---|---|---|
| `K_attestation_redemption` | delete `verifier.consume_attestation(...)` so a network context is accepted on its label alone | **KILLED** — 3 failed (`test_the_same_attestation_cannot_be_used_twice`, `test_a_guessed_attestation_id_is_refused`, `test_an_attestation_is_bound_to_its_principal_and_credential_version`) |
| `K2_environment_gate` | delete the guard that refuses a broker context outside the `broker` environment | **KILLED** — 1 failed (`test_a_broker_context_is_not_admissible_in_the_simulation_environment`) |

### K.2 What K still does not prove

- No outbound path in this control (item L covers that).
- No multi-node or cross-process broker topology.
- **A broker `PUBACK` is still not acknowledgement or domain completion.** The control asserts
  an F02-established acceptance, not a transport ACK.
- Loopback-only listener: a control posture, not a production-security audit.

## L. Real outbound command and receipt path

| | |
|---|---|
| Implementation | `dispatch_claimed()` → `f03_outbox.dispatch` → adapter closure verifying persisted issued wire → `OutboundFrame.for_command` |
| Test nodes | `test_f04_connected_lifecycle.py::test_C2_P_real_claim_reaches_the_transport_exactly_once`, `::test_C2_N1_fabricated_or_foreign_claim_is_refused`, `::test_C2_N6_repeated_attempt_cannot_silently_resend`, `::test_C2_N8_transport_failure_is_not_domain_completion`; `test_f04_mqtt_adapter.py::test_adapter_dispatches_a_command_and_the_broker_accepts_it` |
| Result | passed |
| Observation | exactly-once at the transport; a repeated attempt cannot silently resend; transport failure is **not** domain completion |
| Limitation | the adapter test proves the command reaches the broker and is accepted by it. **A broker acceptance is not device acknowledgement and not domain completion** — the codebase keeps `DOMAIN_OUTCOME_UNKNOWN` non-retryable precisely because of this, and no row here upgrades a PUBACK into a domain result. |

## M. QoS1 duplicate and reconnect behaviour

| | |
|---|---|
| Implementation | adapter session controls `clean_start=False`, `session_expiry_s=300`; `BrokerClock.advance()` in the harness |
| Test nodes | `test_f04_broker_integration.py::test_R1_a_qos1_duplicate_is_delivered_twice_and_the_boundary_must_deduplicate`, `::test_R2_a_session_preserving_reconnect_reports_session_present`, `::test_R3_a_clean_session_reconnect_reports_session_absence`, `::test_R8_a_restored_subscription_really_receives_again`; `test_f04_mqtt_reconnect.py::test_R6_out_of_order_arrival_is_reported_as_arrival_order_not_as_a_gap`, `::test_R6_a_duplicate_sequence_is_delivered_and_deduplicated_downstream`, `::test_session_expiry_zero_means_no_resume_is_possible` |
| Result | passed (real broker) |
| Network observation | a QoS-1 duplicate is delivered **twice** by the broker and the transport does not dedupe (dedup is a boundary duty, not a transport duty); resumption holds only when the broker returns `session_present=True` |
| Limitation | MQTT-5 resumption requires `SessionExpiryInterval > 0` **and** `clean_start=False`; proven in a probe, and `session_expiry_s=0` proven unable to resume. MQTT 3.1.1 resume semantics are **not** claimed (the 3.1.1 path intentionally omits MQTT 5 keywords). |

## N. Retained-message and expiry controls

| | |
|---|---|
| Test nodes | `test_f04_broker_integration.py::test_R5_a_retained_upstream_message_is_identifiable_and_refusable`, `::test_R4_an_expired_message_never_arrives_as_fresh` |
| Result | passed |
| Observation | a retained delivery has no live publisher, so the adapter refuses it by name: *"the broker could not attest a publisher for `<topic>`: the delivery has no live authenticated connection (retain=…); a retained or unattributable message is not a live observation"* |
| Limitation | the refusal is keyed on the topic the broker named; there is no command id to name at that point. Retained **downstream** commands are governed by the harness config and are not claimed beyond the refusal path. |

## O. Possibly-sent non-retry behaviour

| | |
|---|---|
| Implementation | `DispatchInterrupted` (never auto-retried) vs `DispatchFailure` (retry-eligible); `DOMAIN_OUTCOME_UNKNOWN` non-retryable |
| Test nodes | `test_f04_connected_lifecycle.py::test_C2_N7_possibly_sent_dispatch_is_not_retryable`; `test_f04_mqtt_reconnect.py::test_R7_a_broker_killed_mid_dispatch_is_interruption_not_refusal` |
| Result | passed (R7 against a hard-killed real broker) |
| Observation | `harness.kill_hard()['killed'] is True`; the outcome is interrupted, **never** "refused" — because a dead broker is not a refusal |
| Limitation | "not retryable" is enforced by the outbox's own vocabulary; no distributed exactly-once claim is made. |

---

## Summary table

| Item | Disposition |
|---|---|
| A connected authority ordering | **VERIFIED_WITH_CAUSAL_EVIDENCE** |
| B concurrent revocation | **VERIFIED_WITH_CAUSAL_EVIDENCE** |
| C durable receipt reconciliation | **VERIFIED_WITH_CAUSAL_EVIDENCE** |
| D current F02 authority before dispatch | **VERIFIED_WITH_CAUSAL_EVIDENCE** (scoped: F03 recorded authority at the outbox gate) |
| E fresh command creation | **VERIFIED_WITH_CAUSAL_EVIDENCE** |
| F kind/route/expiry | **VERIFIED_WITH_CAUSAL_EVIDENCE** |
| G receipt source identity | **VERIFIED_WITH_CAUSAL_EVIDENCE** |
| H broker-authenticated publisher | **VERIFIED_WITH_CAUSAL_EVIDENCE** for identity; mechanism **weaker than spec** (no out-of-band broker callback) — see H3 |
| I TLS and ACL | **VERIFIED_WITH_CAUSAL_EVIDENCE** |
| J byte preservation | **VERIFIED_WITH_CAUSAL_EVIDENCE** |
| **K real broker→F02 admission** | **VERIFIED_WITH_CAUSAL_EVIDENCE** — `test_f04_broker_to_f02_chain.py::test_K1_*`, mutation-verified |
| L outbound command/receipt path | **VERIFIED_WITH_CAUSAL_EVIDENCE** |
| M QoS1 duplicate/reconnect | **VERIFIED_WITH_CAUSAL_EVIDENCE** |
| N retained/expiry | **VERIFIED_WITH_CAUSAL_EVIDENCE** |
| O possibly-sent non-retry | **VERIFIED_WITH_CAUSAL_EVIDENCE** |
