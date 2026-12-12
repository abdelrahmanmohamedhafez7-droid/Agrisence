# F04 CP03 — Correlation and Reconciliation Closure: FINAL DETERMINATION

**Entry HEAD** `6ed7f10d8f9ae0d3e816dc0f57394e1d11c3d981` (tree `6a3d8cb4e7f5d7b711ab262081d6c10cd16ce52d`)
**Final HEAD** `5ebc7ccc3a722c7e0f7769ffc2ae38d6e7865afa`

**STATUS: `F04_CP03_FUNCTIONAL_CLOSURE_CANDIDATE`**
**`PHASE_COMPLETED=false`**
**`CENTRAL_ENGINEERING_ACCEPTED=false`**

---

## 1. Obligation-by-obligation determination

### (1) One server-owned coordinator reusing F03 preparation, ledger, dispatch reservation, issued-wire binding, domain links, receipt admission and inbox — **ESTABLISHED**

`DomainReconciliationCoordinator` is constructed once at **trusted Gateway construction**
and passed as `domain_domains`. There is no per-command parameter, so **no per-command
opt-out** exists on the integrated path. It reuses, and does not reimplement:

| Reused mechanism | Reuse |
|---|---|
| F03 preparation | `correlate` reads `f03_preparation_intent`; it never creates one |
| F03 ledger | command identity via `f03_ledger.get_command` |
| F03 dispatch reservation | unchanged; one adapter, one `outbox.dispatch` |
| issued-wire binding | unchanged `_OutboxTransportAdapter` re-read |
| domain links | `DomainLinkStore.record_intent` / `record_resolution` |
| receipt admission | unchanged; reconciliation runs strictly **after** `ordered['applied']` |
| F03 inbox | resume reads `f03_inbox.receipts_for` |

### (2) Genuine single-dispatch 12-step lifecycle — **ESTABLISHED**

R1 walks prepare → issue → claim → transmit → ACK → execution → result → durable domain
reconciliation through the **real loopback broker**, the real trusted-forwarding plugin,
`MqttTransport`, `ContinuousRuntime` and the gateway's own consumer. Exactly **one**
outbox attempt exists for the command; the correlation names the **prepared** operation,
not a second one. An ACK is asserted **not** to advance the domain to `confirmed`.

### (3) Mandatory partial-failure semantics — **ESTABLISHED**

| Required case | Control | Result |
|---|---|---|
| crash after possible transmission | R6 | `possibly_sent`, `retry_eligible=False`, row stays `CLAIMED`, domain un-advanced |
| crash after admitted receipt, before domain reconciliation | R7 | fresh coordinator resumes to `confirmed`; outbox row count **and** state unchanged |
| repeated post-restart reconciliation | R8 | three passes → exactly one `confirm` event, no version bump after the first |
| authority revocation | R9 | the uncertain attempt is never claimable again |
| missing/contradictory identity | R13 | four distinct pre-wire refusals, each naming its own cause; nothing durable written |
| domain-side stop ≠ device stopped | all | `physical_position_confirmed=False`; axes name the domain action only |

### (4) Complete pump **and both** window lanes through that seam — **ESTABLISHED**

Pump (R1, R12) and windows (**both** lanes, parametrized R4; honesty control R5). The
vent path is the five-step machine `acknowledge → movement_start → result_pending →
confirm`, driven by the service's own methods. Water conservation is read from the pump
service's own accounting (`uncertain_today_ml == 0` after a confirmed cycle); the window
equivalent asserts each lane owns its own operation and that the other lane has **zero**.

### (5) C01/C04 residuals — **ESTABLISHED**

* runtime duplicate projection (§5.1) — R10; `accepted` + `disposition='duplicate'` now
  moves `ingress_duplicate` while remaining an admission;
* malformed-message containment (§5.2) — R11; one poisoned frame no longer halts the
  loop, and the carrier-unavailable case still fails;
* lost ACK — R12; the result alone reaches `confirmed`, and the reconciler *walks* the
  acknowledgement rather than inventing one;
* lost result / in-flight restart — R7/R8.

### (6) C05 preserved, 10 camera controls not repeated — **ESTABLISHED**

`iot/f04_camera_node.py` unchanged since the G5 commit (`6c2dc29`); the 10 camera
controls are untouched and are **not** re-counted here.

### (7) Finite executable A5/A6 discharges on the actually reused mechanisms — **ESTABLISHED**

10 controls. Two were **not** discharges before this packet and were repaired
(`27_BATCH5_A5_A6_DISCHARGES.md`): a vacuous conservation predicate
(`X is None or True`) and a silently leaking connection cleanup. A6_1 is now
**mutation-proven** — leaking one connection makes it fail.

## 2. Mutations proving the controls are causally sensitive

| Mutation | Effect |
|---|---|
| remove `correlate`-before-wire from `dispatch_claimed` | R1 and R2 **fail** |
| leak one broker connection in A6_1 | A6_1 **fails** at line 271 |
| stash all Batch 1 changes, re-run the 3 trust failures | fail **identically** → pre-existing |

## 3. Final population

`tests/test_f04_*.py`, 30 files: **333 passed, 3 failed** in 1163.15 s.
`tests/test_f04_domain_reconciliation.py`: **14 passed** (R1–R13, both lanes parametrized).

### The 3 failures are pre-existing, out of allowlist, and NOT introduced here

`test_f04_trust_consumption.py::test_A3_...`, `::test_A3b_...`,
`test_f04_trusted_publisher.py::test_T5_...`.

They publish raw non-F01 bytes (`b'ORIGINAL-BYTES'`) and assert `transport.receive()`
returns them. The adapter refuses any payload that is not a structurally valid F01 v3
message (`iot/f04_mqtt_adapter.py:668`) — a **protected** boundary that
`22_PATH_ALLOWLIST_RECORDED.md` excludes from this packet. They fail identically with
the Batch 1 changes stashed, and they exercise none of the paths this packet changed.

**This is why the status is a CANDIDATE and not a closure.** A packet that claims full
functional closure while a stated-population test fails would be asserting something it
has not established. The remaining work is either (a) a Central decision that these two
files are permitted to amend their own fixture bytes, or (b) a protected-interface
amendment, which per the packet's own rule must be returned as a minimal proposal rather
than performed silently.

## 4. Protected paths — verified pristine after every batch

`git diff --stat HEAD` empty for: `iot/f01_contracts.py`, `iot/f03_domain.py`,
`iot/f03_outbox.py`, `iot/f03_ledger.py`, `iot/f03_prepare.py`,
`iot/f04_mqtt_adapter.py`, `iot/f04_mqtt_principal.py`, `iot/f04_main_node.py`,
`iot/f04_camera_node.py`, `services/pump_simulation.py`, `services/vent_simulation.py`.

Prior evidence `00_`–`21_` and `99_EVIDENCE_MANIFEST.txt`: **unmodified** (byte-for-byte
diff empty since entry).

## 5. Not claimed

Qualified runtime, connected physical capture, JPEG/upload/inference, physical
execution, dose or window-position authority, acceptance.

**`F04_CP03_FUNCTIONAL_CLOSURE_CANDIDATE`**
**`PHASE_COMPLETED=false`**
**`CENTRAL_ENGINEERING_ACCEPTED=false`**
