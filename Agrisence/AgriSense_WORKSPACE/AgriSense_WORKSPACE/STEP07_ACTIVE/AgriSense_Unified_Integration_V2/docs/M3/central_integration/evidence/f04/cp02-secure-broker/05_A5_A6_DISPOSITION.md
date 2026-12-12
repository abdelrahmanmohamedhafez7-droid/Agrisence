# CP02-R1 §3 — A5/A6 Applicable-Reuse Predicates: Disposition

**Supersedes** `06_A5_A6_APPLICABILITY.md` where the two differ, because this document is
built from the **authoritative** requirement texts rather than from the CP01 summaries:

- `docs/M3/central_integration/evidence/f04/preparation/02_CENTRAL_DECISIONS_AND_REUSE_QUALIFICATIONS.md`
  — defines the three separate residuals and states explicitly that conflating `A6_INT_01`
  with F02-C worker evidence would let F04 claim reconciliation evidence it never produced.
- `docs/M3/central_integration/evidence/f04/post-a7-adoption-entry-readiness/10_authority_map/05_authority_map.md` §5.4
  — the authoritative reconciliation of both gates.
- `docs/M3/central_integration/evidence/f04/cp02-secure-broker/` — CP02-R1 evidence.

**CP02 does not claim historical A6 closure, and does not reopen A5 or A6 campaigns.**

---

## 1. The two predicates, as authoritatively defined

| Predicate | Authoritative definition | Applies to |
|---|---|---|
| `A5_R1_Q02_REUSABLE_WRAPPER_FAIL_CLOSED_REQUIRED_BEFORE_REUSE` | The reusable wrapper is not yet fail-closed; reuse is blocked until it is. Its *reuse question* — "is the adopted source the one that ran?" — was **answered yes** by the corrective run (74 sources → 5 ADOPTED + 1 ADDED, 74 → 3796 generated cases, Q02-P1…P3 PASS, N1…N5 correctly rejected, binding blob `28e25d1d`, adoption `02707fd6`). Central acceptance of that **lane** is `PENDING`. | F04, before any reuse of that wrapper |
| `A6_INT_01_STRICT_RECONCILIATION_BEFORE_REUSE` | Strict reconciliation is a precondition of reuse, not an optional step. `ACTUAL_WORKER_ENTRY_REFUSAL=OWNERSHIP_GATE` stands; `B23_SPECIFIC_NEGATIVE_CAUSE` is **not established** by that probe. | F04 integration checkpoint |

The authority map already reconciled both as *reuse-qualified with residuals carried forward
rather than closed*, and recorded neither as an F04 entry blocker. **CP02 does not overturn
that, and does not extend it.**

## 2. The six mechanisms Central asked CP02 to identify

### 2.1 Process containment

| | |
|---|---|
| Where | `scripts/f04_broker/broker_harness.py`: `subprocess.Popen([mosquitto, '-c', config], cwd=directory)`, `stop()` (terminate → wait → kill, then **proves the listener is gone** by reconnecting), `kill_hard()` (SIGKILL, no clean shutdown) |
| Evidence | `stop()` returns `{'stopped': True, 'exit_code': …, 'port_released': True}` only after a connection attempt to the port fails; `kill_hard()` returns `{'killed': True}` and is exercised by `test_f04_mqtt_reconnect.py::test_R7_a_broker_killed_mid_dispatch_is_interruption_not_refusal` |
| Post-run observation | `pgrep mosquitto` → 0 after every population run (verified repeatedly this stretch) |
| Limitation | the broker process is contained; the harness does **not** create a PID namespace or cgroup. Containment is process-level and verified by port release + process count, not by kernel isolation. |

### 2.2 Database ownership

| | |
|---|---|
| Where | every population runs with an **explicitly assigned store**: broker tests use per-test `tmp_path`; the F02 population uses `AGRISENSE_DB_PATH` (documented override, `api/app.py:416`); F04 isolated tests use per-test temp ledgers via `ledger_conn` |
| Evidence | `junit-f02-isolated-contract.xml` — 53 passed with the default path **not** created; `02_F02_FAILURE_ROOT_CAUSE.md` §7 |
| Limitation | `api/app.py` constructs its store at import, so an **unassigned** process touching `api.app` always creates the default database. CP02 does not fix that (out of allowlist); it is reported to Central. |

### 2.3 Authoritative connection opening

| | |
|---|---|
| Where | `iot/f04_mqtt_adapter.py` — mutual TLS with a pinned CA, `minimum_version = TLSv1_2`, loopback-only host refusal, MQTT 5 CONNECT carrying `SessionExpiryInterval` only on the 5 path |
| Evidence | `test_f04_mqtt_adapter.py::test_adapter_refuses_a_non_loopback_host`, `::test_adapter_refuses_an_unpinned_ca`, `::test_adapter_connects_over_mutual_tls_and_negotiates_modern_tls`, `::test_adapter_does_not_conflate_mqtt_versions`; plus the 3.1.1 path separation (mutant `S1` kills a revert) |
| Limitation | connection *opening* is authenticated; the adapter does not itself decide authority. |

### 2.4 Connection attestation

| | |
|---|---|
| Where | `iot/f04_broker_verifier.py` — `issue_challenge(connection_id)` single-use nonce bound to a connection; `verify(evidence, nonce, presented_connection_id)`; attestation store; `consume_attestation()` one redemption |
| Evidence | 18 passing nodes, notably `test_no_broker_decision_is_not_a_decision` (absence ⇒ refusal), `test_the_same_attestation_cannot_be_used_twice`, `test_evidence_naming_a_different_connection_than_the_presenter_is_refused`, `test_a_stale_broker_decision_is_refused`, `test_a_future_broker_decision_is_refused` |
| Redemption path | `iot/f04_principal.py::derive_f02_principal` requires **four** simultaneous facts: a verifier installed in this process, an attestation id that verifier issued, not yet redeemed, and the broker environment (never `sim`) |
| Limitation | **the attestation is not an out-of-band broker callback.** The adapter observes TLS facts on an authenticated connection and the verifier decides. With `use_identity_as_username true` + `require_certificate true` the broker's authentication and the certificate subject are the same fact, so identity is sound — but it is a reconstructed decision, not an independent broker-side signal. This is the one place CP02 is weaker than `CP02_PREPARATION_UPDATED.md` §2 specifies. |

### 2.5 Evidence reconciliation

| | |
|---|---|
| Where | `ReconciliationRequired(ReconciliationCharge(...))` with distinct subjects: `f02_authority_unavailable`, `no_durable_command`, `authority_moved_inside_lease`, `persisted_issue_wire_digest_mismatch`, `persisted_issue_wire_unreadable`, `{field}_missing_from_projection` |
| Evidence | `test_f04_connected_authority.py::test_ambiguous_authority_is_non_retryable_reconciliation` (asserts `subject == 'f02_authority_unavailable'`, `reconciliation_required is True`, `retry_eligible is False`); `test_f04_connected_lifecycle.py::test_A1_a_receipt_naming_no_durable_command_is_refused` |
| Causal proof | mutant `A2_absent_executor_guard` disabled the guard ⇒ the test fails because authority becomes `OrderingRefused` (a clean-looking rejection) instead of reconciliation |
| Limitation | reconciliation **refuses and reports**; it does not auto-resolve. That is deliberate. |

### 2.6 Parent/child population accounting

| | |
|---|---|
| Where | `f03_domain_link` intent-before-call / resolution-after-call, `reconcile(resolve_links=...)` bound to the command's deterministic event identity |
| Evidence | inherited unchanged from F03; `test_f04_reuse_predicates.py` enforces `iot/f03_ledger.py` blob `c7f87495` and `iot/f03_outbox.py` blob `4b8340b9` — CP02 did not touch either |
| Limitation | **CP02 did not extend population accounting.** CP01-R1 already recorded that test-node conservation is not connection-population conservation, and CP02 does not change that. No parent/child accounting claim is made for connections. |

## 3. Disposition table

| Predicate | Disposition | Basis |
|---|---|---|
| `A5_R1_Q02` reuse question ("is the adopted source the one that ran?") | **NOT_APPLICABLE_WITH_SOURCE_AND_EXECUTION_EVIDENCE** | Authority map §5.4: answered yes at byte level; `git diff c3beeee0 HEAD -- iot tests` empty. CP02 re-verified the mechanism: all 13 protected blobs MATCH, enforced by `test_f04_reuse_predicates.py::test_a5_relevant_blobs_are_unchanged_by_cp02` (5 passed). CP02 introduces **no** reuse of that wrapper, so no new obligation attaches. |
| `A5_R1_Q02` lane Central acceptance | **OPEN_BLOCKING_APPLICABLE_REUSE** (governance act, not evidence) | Authority map §5.4 records PENDING. CP02 does not claim it. It blocks **nothing in CP02**; it blocks the lane's own acceptance. |
| `A6_INT_01` strict reconciliation *as a precondition* | **VERIFIED_WITH_CAUSAL_EVIDENCE for the mechanisms CP02 uses** (§2.4–2.6), **OPEN_BLOCKING_APPLICABLE_REUSE for the full predicate** | CP02 implements and causally proves refusal-shaped reconciliation with distinct non-retryable subjects, and mutant `A2` proves the guard is load-bearing. It does **not** establish unmatched-attestation completeness or contradictory-record reconciliation across a real broker→F02 chain. |
| Broker-authenticated delivery (the CP02 capability itself) | **VERIFIED_WITH_CAUSAL_EVIDENCE**, with the §2.4 caveat | 39 real-broker nodes, 0 skips; mutants S1/S3/S4 kill the ACL and protocol branches. |
| Real broker→F02 end-to-end admission (item K) | **VERIFIED_WITH_CAUSAL_EVIDENCE** | Closed in CP02-R1 by `test_f04_broker_to_f02_chain.py::test_K1_*`, mutation-verified by `K_attestation_redemption` and `K2_environment_gate`. See `04_STAGE_A_E_ACCEPTANCE_EVIDENCE.md` §K. |

## 4. What the open predicates actually block

Being precise, because "open" is useless without a consequence:

| Open item | Blocks exactly this | Does **not** block |
|---|---|---|
| ~~Item K — unbroken broker→F02 chain~~ | **CLOSED.** The chain now exists and is asserted on the gateway outcome plus the F02 database. | — |
| `A6_INT_01` full predicate | Reuse of F04's reconciliation as **established applicable reuse** for downstream work. | F04's internal correctness, which is proven for the refusal paths constructed |
| `A5_R1_Q02` lane acceptance | The lane's own closure paperwork. | Everything in CP02 — CP02 reuses nothing from that wrapper |

## 5. Why CP02 does not reuse the historical A6 reconciliation mechanism

Central asked that this be proven from source and execution flow, not asserted.

The historical `A6_INT_01` residual concerns **worker entry refusal** — specifically that
`ACTUAL_WORKER_ENTRY_REFUSAL=OWNERSHIP_GATE` and `B23_SPECIFIC_NEGATIVE_CAUSE` is not
established by that probe. That is a question about the **F02-B23 worker's ownership gate**.

CP02 never enters that path. Proof from execution flow:

1. `Gateway.__init__` constructs `ConnectedAuthorityCoordinator(executor=…)`.
2. Inbound admission calls `admit_under_lease(...)`, which calls
   `executor.authorize_session(principal, session_id, claimed_node=…)` — the **F02 sessions
   authority read**, not a worker submission.
3. The only path that submits work into F02's worker is
   `executor.submit_ingest(...)` in `f04_gateway.py:359`, reached **after** structural
   validation and **after** admission.
4. `tests/test_f04_broker_integration.py` and `tests/test_f04_mqtt_*.py` never call
   `submit_ingest` against the real broker at all — the broker population stops at the
   adapter/verifier boundary.

So CP02 does not reuse the A6 mechanism; it does not reach it. The reconciliation CP02 uses is
`ReconciliationRequired` at the **authority/bridge** boundary, which is a different construct
from the worker's ownership gate. Deleting the claim that "CP02 satisfies A6" is the correct
move, and this is why §3 marks the full predicate OPEN rather than partially satisfied.

## 6. Explicit non-claims

- No historical A6 closure is claimed.
- No A5 lane acceptance is claimed.
- No parent/child **connection**-population conservation is claimed.
- No claim that a passing positive control proves all unmatched attestations are rejected.
- No claim that a broker PUBACK is device acknowledgement or domain completion.
- No claim that the verifier's attestation is an independent broker-side signal (§2.4).
- No claim of production security from a loopback harness.
