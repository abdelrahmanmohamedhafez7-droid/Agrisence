# Directive 53 — Supervised MQTT Sender Qualification and Experimental Overlay Removal

**Date (UTC):** 2026-12-15  
**Branch:** `arena/803721a2-agrisence`  
**Parent Commit:** `90246413fd1697c2996300b49fad0ae4a7b979f3` (D52-B/C Durable Coupled Recovery)  
**Project Root:** `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2`

---

## 1. Executive Dispositions

| Control / Gate | Disposition | Basis |
|---|---|---|
| `SUPERVISED_MQTT_SENDER` | `QUALIFIED_TRACKED` | Promoted, hardened, and verified directly from tracked Git source (30 source/test files) |
| `EXPERIMENTAL_OVERLAY_REQUIRED` | `FALSE` | `git archive` clean-source qualification passed (`211/211`, `0` skipped) with preservation tarball deleted from sandbox |
| `MANDATORY_SENDER_SKIPS` | `0` | All `pytest.importorskip` guards removed across `tests/` (`0` matches repo-wide) |
| `MANDATORY_GATEWAY_SKIPS` | `0` | All D50/D52 coupled recovery & review suites execute mandatory real-broker paths |
| `WIRE_CAMPAIGN_QUALIFICATION` | `PASSED` | `27/27` (`10` early + `10` late + `6` original lost-PUBACK reps + `1` causal `DUP=false` mutation); `26/26` `0x32 -> 0x3a`, `140.0 mL` |
| `ENTRY_A06_BINDING` | `HONEST_MISMATCH_UNTOUCHED` | `tests/f04_a06_binding.py` untouched (still bound to rotated D51 runtime); D53 recovered runtime tuple reported to Central for separate A06 rebind |
| `OWNER_ACCOUNTING_COST_RESIDUAL` | `OPEN` | Explicitly preserved as open; out of D53 scope |
| `CONNECTED_STRESS_10000` / `HIST-382` / `CP03_ACCEPTANCE` | `DEFERRED_OPEN` | Explicitly deferred post-D53 pending Central authorization |

---

## 2. Entry State and Protected Anchor Preservation

At Directive 53 entry, the sandbox had rotated and the prior D51 runtime roots (`/home/user/p1-runtime-d51`, `/home/user/p1-broker-d51`) were absent. The working tree held the 22-file D48 sender candidate (`22/22` byte-identical to `d49-d48-sender-candidate-preservation.tar.gz`) plus the untracked failed D49 prototype test (`tests/test_f04_d49_actual_recovery.py`, excluded from Git).

All protected anchors remained **100% unmodified**:

| Protected Path | SHA-256 | Status |
|---|---|---|
| `iot/f01_contracts.py` | `2798037d7aad2626723f629da272a2e69f1ff33de180b95a8661a8f9b0a58452` | UNCHANGED |
| `tests/f04_a06_binding.py` | `f7ac05f993c42843330e732939e326eaedef30d9481ad311b8a00d05330329d2` | UNCHANGED (D51 binding; not self-rebound) |
| `iot/f03_owned_recovery.py` | `482900578de4a998b60c6a1159b84c9dc511f44feb26de2c3024cdbcbcb72759` | UNCHANGED |
| `iot/f02_database.py` | `01e42f16893bfdf92caf144f42f1ad105feaa45a649d532315dfba16d7f04268` | UNCHANGED |
| `iot/f03_schema.py` | `e16cf839e3e3e01f27fd5e02fd64c6704632536c40f896d7c3b7dad4410a9f3e` | UNCHANGED |
| `services/pump_simulation.py` | `483db59a2d0af6c672c2de83f9652f1d86e22f083890f60bf3535401a945c427` | UNCHANGED |
| `.../junit-d49-actual-recovery-initial.xml` | `2a27511f017dc7c9e9d424349e71f8a3ccad3fd56f849a04d45bdeace5c1f831` | UNCHANGED |
| `.../d49-d48-sender-candidate-preservation.tar.gz` | `a119c0e04a68838573b4bac370d848b6c994d2d6261b9022387f6b38eec364be` | UNCHANGED (historical preservation archive only; no longer required) |
| `.../d51-p1-r7f-export/export-manifest.json` | `6646385ea148d50a2ad72ccbcc564bb53283f66e2de59bed724466142c9cd80b` | UNCHANGED |

---

## 3. Cold P1 Runtime Recovery and Entry A06 Honest Mismatch

Because the D51 runtime roots were lost to sandbox rotation, a fresh cold P1 runtime recovery was executed before qualification:

- **Recovery Run ID:** `p1-cold-runtime-recovery-d53-ab432279`
- **Verdict:** `COLD_RUNTIME_QUALIFIED` (`C01–C13` ALL PASS)
- **P1 Subject Commit:** `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` (tree `00fbfa90...`)
- **Recovered Roots (`0700`):**
  - `/home/user/p1-runtime-d53` (Python `3.12.12`, SQLite `3.50.4`, OpenSSL `3.0.20`, zlib `1.3.1`)
  - `/home/user/p1-broker-d53` (Mosquitto `2.0.23`, `f04_identity_forward.so` built at `C10`, Paho MQTT `2.1.0`)
- **C13 Composite Fingerprint:** `0466936d35c655b89dbc41751f294d8ca5741742b0db994977690b366863b449`
- **Binary SHA-256 Tuple (Reported to Central for Separate A06 Rebind Authorization):**
  - `mosquitto` (`2.0.23`): `690c9f2f23d1061023389a2b78da3b75ef982f9d533d26cd51b1fb4877ae7eb5`
  - `f04_identity_forward.so`: `a97bdb8b34978c1b4669d8e9635e70d6ec7dd2c5abc21b965d6a502092c37496`
  - Paho `client.py` (`2.1.0`): `5a3f0f73b344541828586a90f79a6beecb8e4396d8b81064bc2920c1a853618a`
- **Cold Export Directory:** `d53-p1-r7f-export/` (`800/800` files verified; `export-manifest.json` SHA-256 `21ebe8ded1a5138b8e861d3e3f482c6b2bb21ce500e2e98d2233548dbcddf357`)
- **Entry A06 Receipt:** `junit-d53-entry-a06-honest-mismatch.xml` (`10 tests, 5 failures, 0 errors, 0 skipped`, exit `1`, reporting `mandatory runtime absent` against the untouched D51 binding in `tests/f04_a06_binding.py`).

---

## 4. Promoted Supervised MQTT Sender Architecture and Hardening

### 4.1 Tracked Production Modules (`iot/`)

| Module | Role | Key D53 Hardening |
|---|---|---|
| `iot/f04_mqtt_lifecycle.py` | Single network-owner thread (`f04-mqtt-network-owner`) owning Paho `loop()`, connect/reconnect rendezvous, and deterministic shutdown | Promoted from candidate; cleaned stale prototype docstring |
| `iot/f04_sender_fence.py` | Assignment-bound cooperative sender fence binding an admitted F03 owner to a single effecting transport until confirmed `close()` | Promoted intact; verified by `SUP15` causal bypass mutation |
| `iot/f04_gateway_supervision.py` | Contained whole-gateway process supervisor with Linux x86-64 seccomp filter blocking fork/clone/exec descendants | Promoted intact; verified by `SUP01–SUP15` |
| `iot/f04_supervised_gateway.py` | Actual gateway entry point executed inside the supervised child process | Promoted intact; verified by `SUP13`, D44, D50, D52 |
| `iot/f04_mqtt_adapter.py` | Hardened `MqttTransport` integrating single network owner, sender fence, MID reservation/exhaustion budget, and fail-closed lifecycle | Added Section 5/6 hardening: `last_delivery_state` / `pending_puback_mids` / `pending_suback_mids` / `reconnect_session_lost` properties; `_fail_pending_pubacks()`; all-5-callback (`on_connect`, `on_disconnect`, `on_publish`, `on_subscribe`, `on_message`) closed/generation guards; reconnect `session_present=False` fail-closed retirement & waiter wake; `close()` callback detachment & waiter retirement; failed `subscribe()` MID retirement; `LifecycleStopped` -> `MqttPrePublishRefused`; 0-arg `_cancel_suback_waiters()` compatibility; static expiry/MQTT311 checks ordered before `authorize()` |
| `iot/f04_gateway.py` | Gateway dispatch & outbox adapter enforcing single effecting broker carrier and durable 5-state delivery classification | Added explicit durable delivery states (`DELIVERY_STATE_DEFINITELY_REFUSED_BEFORE_SEND`, `DELIVERY_STATE_SENT_UNACKNOWLEDGED`, `DELIVERY_STATE_ACKNOWLEDGED`, `DELIVERY_STATE_POSSIBLY_SENT`, `DELIVERY_STATE_DISPATCH_FAILED_UNKNOWN`) on `dispatch_claimed()` results with zero application auto-resend; guarded `self._gateway is not None` in standalone `_OutboxTransportAdapter` |

### 4.2 Overlay Removal and Historical Test Reconciliation

- Removed all 4 `pytest.importorskip` lines from `tests/test_f04_d50_actual_review.py` and `tests/test_f04_d52_durable_coupled_recovery.py` (`grep -rn importorskip tests/` returns zero matches).
- Reconciled 5 historical pre-D43/pre-D45 test files (`test_f04_d42_transport_fence_gap.py`, `test_f04_mqtt_adapter.py`, `test_f04_mqtt_reconnect.py`, `test_f04_ttl01.py`, `test_f04_restart_recovery.py`) to operate through bound gateway/adapter contexts, scoped `f04-diagnostic` ACLs, or the explicitly permitted `UnavailableTransport` non-network port without weakening any production fence or single-carrier guard.
- Excluded the failed D49 prototype test (`tests/test_f04_d49_actual_recovery.py`) from Git while preserving its historical failure receipt (`junit-d49-actual-recovery-initial.xml`).

---

## 5. Qualification Matrix Traceability

Every canonical Directive 53 control family is covered on the exact final tracked source without renaming or weakening any control:

| Control Family | Coverage Scope | Primary Test Modules & Cases | Verified Receipt |
|---|---|---|---|
| **Section 5 (5-State Durable Delivery + Zero Auto-Resend)** | All 5 durable delivery states (`DEFINITELY_REFUSED_BEFORE_SEND`, `SENT_UNACKNOWLEDGED`, `ACKNOWLEDGED`, `POSSIBLY_SENT`, `DISPATCH_FAILED_UNKNOWN`), zero application resend, fail-closed `possibly_sent` | `test_f04_d53_supervised_sender_qualification.py::test_sec5_all_five_durable_delivery_states_and_zero_auto_resend`, `test_f04_transport_outcome_07.py`, `test_f04_restart_recovery.py::test_G6_17_*` | `junit-d53-sender-qualification-verified.xml`, `junit-d53-isolated-clean-source-verified.xml` |
| **`W01–W10` (Network Owner, MID Budget, Session Continuity, Concurrent Late ACKs)** | Single network owner (`W01–W03`), live reconnect `session_present=True` continuity & `session_present=False` fail-closed (`W04`), MID reservation & exhaustion (`W05`, `W09–W10`), partial MID reuse & concurrent late PUBACK/SUBACK (`W06–W08`) | `test_f04_d40_network_owner.py`, `test_f04_d41_owner_rendezvous.py`, `test_f04_d42_candidate_connect_guard.py`, `test_f04_d47_mid_exhaustion.py`, `test_f04_d48_mid_budget.py`, `test_f04_d53_supervised_sender_qualification.py::test_sec5_w06_w07_w08_*`, `::test_sec6_w04_*` | `junit-d53-sender-qualification-verified.xml`, `junit-d53-isolated-clean-source-verified.xml` |
| **`SUP01–SUP15` (Whole-Gateway Process Supervision & Sender Fence)** | Process containment, seccomp descendant denial (`SUP12`), readiness ordering & invalid config refusal (`SUP13`), assignment-bound fence & rival transport refusal, causal sender-fence bypass mutation (`SUP15`), single effecting broker carrier & diagnostic ACL isolation | `test_f04_d43_sender_fence.py`, `test_f04_d43_supervised_prototype.py`, `test_f04_d44_supervised_gateway.py`, `test_f04_d45_alternative_sender.py`, `test_f04_d45_diagnostic_acl.py`, `test_f04_d53_supervised_sender_qualification.py::test_sup12_*`, `::test_sup13_*`, `::test_sup15_*` | `junit-d53-sender-qualification-verified.xml`, `junit-d53-isolated-clean-source-verified.xml` |
| **`H01–H10` (Handoff, Authority, Lease, Clock, Concurrency, Expiry)** | Real-broker stop handoff lease ordering (`H03`), clock regression refusal before publish (`H05`), authority revoke/stale refusal before publish (`H06`), concurrent dispatch serialization (`H08`), causal expiry mutation (`H10`), TTL01 pre-publish boundary | `test_f04_d43_sender_debug.py`, `test_f04_ttl01.py`, `test_f04_connected_lifecycle.py`, `test_f04_d53_supervised_sender_qualification.py::test_h03_*`, `::test_h05_*`, `::test_h06_*`, `::test_h08_h10_*` | `junit-d53-sender-qualification-verified.xml`, `junit-d53-isolated-clean-source-verified.xml` |
| **`SHT01–SHT12` (Shutdown, Callback Retirement, Lifetime Interlock, Fork Safety)** | Bounded close & clean teardown (`SHT01–SHT06`), old-callback retirement & `close()` waking blocked PUBACK waiter (`SHT07–SHT08`), lifetime ownership interlock & inherited-transport post-`fork()` refusal (`SHT09–SHT10`), child death & SIGKILL containment (`SHT11–SHT12`) | `test_f04_d41_owner_rendezvous.py`, `test_f04_d44_supervised_gateway.py`, `test_f04_d53_supervised_sender_qualification.py::test_sec6_sht07_sht08_*`, `::test_sht09_sht10_*` | `junit-d53-sender-qualification-verified.xml`, `junit-d53-isolated-clean-source-verified.xml` |
| **`Q01–Q12` (Real-Broker QoS 1 Wire & End-to-End Accounting)** | `10` early PUBACK losses (`Q02`), `10` late PUBACK losses (`Q01`), `6` original lost-PUBACK repetitions (`Q03`), raw TLS wire `0x32 -> 0x3a` (`DUP=true`), `APPLICATION_RESEND_COUNT=0`, `STOP_EFFECT_COUNT=1`, `CONFIRMATION_COUNT=1`, `140.0 mL` exact accounting, causal wire `DUP=false` mutation (`Q10`) | `test_f04_d40_mqtt_wire.py`, `test_f04_d53_supervised_sender_qualification.py::test_q03_*`, `::test_q10_*`, `test_f04_normal_receiver_reconcile.py` | `junit-d53-wire-campaign-verified.xml`, `junit-d53-sender-qualification-verified.xml` |
| **`OWN-R01–R16` + D50 Review + D52 Coupled Recovery** | Read-only review boundary, 15-step durable coupled recovery across F03/F02/owner stores, 7/7 `SIGKILL` crash/restart points, zero mandatory skips | `test_f03_d50_review_boundary.py`, `test_f04_d50_actual_review.py`, `test_f03_d52_coupled_guard_standalone.py`, `test_f04_d52_durable_coupled_recovery.py` | `junit-d53-isolated-clean-source-verified.xml` |

---

## 6. Connected Wire Campaign Verification

Executed on exact final tracked source (`IOT_TREE=bf93b652bd30f1feca97b41a2617be88ced7e34d`, `TESTS_TREE=18ad3aff236fdceac7cda8ba0895dfe9aa94edd2`) against real Mosquitto 2.0.23 + `f04_identity_forward.so` + Paho 2.1.0:

- **Receipt:** `junit-d53-wire-campaign-verified.xml` (`27 tests, 0 failures, 0 errors, 0 skipped`, `333.519s`, SHA-256 `71d1a9cc8b77ed5568ed64adc8aec712479e8e67e8d81e8b42da0d0711ef858f`)
- **Breakdown:**
  - `10/10` early PUBACK losses (`test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[0..9]`)
  - `10/10` late PUBACK losses (`test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[0..9]`)
  - `6/6` original lost-PUBACK scenario repetitions (`test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[0..5]`)
  - `1/1` causal wire `DUP=false` mutation (`test_f04_d53_supervised_sender_qualification.py::test_q10_causal_wire_mutation_detects_missing_dup_flag`)
- **Measured Wire & Domain Invariants across all 26 Positive Repetitions:**
  - Raw TLS `socket_send` header progression `0x32 (dup=False, gen=0)` -> `0x3a (dup=True, gen=1)` with identical `mid` and canonical application payload: **`26 / 26`**
  - `application_publishes == 1` (`APPLICATION_RESEND_COUNT=0`): **`26 / 26`**
  - `device_stop_effects == 1` (`STOP_EFFECT_COUNT=1`): **`26 / 26`**
  - `broker_session_present == True`: **`26 / 26`**
  - `accounting_delta_ml == 140.0` (`EXACT_CONFIRMED_ACCOUNTING_ML=140`): **`26 / 26`**

---

## 7. Isolated Clean-Source Qualification (Overlay Removal Proof)

To prove zero hidden dependency on any working-tree file or preservation tarball:

1. Extracted `git archive 549bc7399e5e1900f0cfb83898d8d9555724fa03` (the exact staged 30-file D53 source/test tree: `iot` tree `bf93b652bd30f1feca97b41a2617be88ced7e34d`, `tests` tree `18ad3aff236fdceac7cda8ba0895dfe9aa94edd2`) into an isolated temporary directory `/tmp/d53-clean-source-verify`.
2. Verified `tests/test_f04_d49_actual_recovery.py` is **absent** from the archive.
3. Explicitly **deleted** `d49-d48-sender-candidate-preservation.tar.gz` inside `/tmp/d53-clean-source-verify` so nothing could read or unpack it.
4. Executed all 24 D40–D53 sender, review, D52 coupled recovery, D53 qualification, and reconciled historical F04 suites with `PYTHONPATH` rooted strictly inside `/tmp/d53-clean-source-verify`.
5. **Result (`junit-d53-isolated-clean-source-verified.xml`):**
   - **`211 passed, 0 failed, 0 errors, 0 skipped` in `334.220s`**
   - SHA-256: `1f70873edf15ea0d688a19f7e3862a30c885741fc789e1dc84d002ae2af178e7`
   - `MANDATORY_SENDER_SKIPS=0`
   - `MANDATORY_GATEWAY_SKIPS=0`
   - `EXPERIMENTAL_OVERLAY_REQUIRED=FALSE`

---

## 8. Evidence Receipts and Source Inventory

### 8.1 D53 JUnit XML Receipts (`docs/M3/central_integration/evidence/f04/cp03-continuous-device-lifecycle/`)

| File | Tests | Failures | Errors | Skipped | Time | SHA-256 |
|---|---:|---:|---:|---:|---:|---|
| `junit-d53-entry-a06-honest-mismatch.xml` | 10 | 5 | 0 | 0 | 0.469s | `98317471ee6fa8ece19b99903caf2638af108d4b565c298a997a53f7c4af3bb3` |
| `junit-d53-sender-qualification-initial.xml` | 16 | 4 | 0 | 0 | 101.207s | `890c516dba213bb2e9d5c73253d4f60ccd636f437b4d3170165980254f005454` |
| `junit-d53-sender-qualification-verified.xml` | 20 | 0 | 0 | 0 | 107.325s | `86828e302518987bd966409dff1fc3b97bf76de60ac55a308d3f8fd727cf5876` |
| `junit-d53-wire-campaign-verified.xml` | 27 | 0 | 0 | 0 | 333.519s | `71d1a9cc8b77ed5568ed64adc8aec712479e8e67e8d81e8b42da0d0711ef858f` |
| `junit-d53-isolated-clean-source-verified.xml` | 211 | 0 | 0 | 0 | 334.220s | `1f70873edf15ea0d688a19f7e3862a30c885741fc789e1dc84d002ae2af178e7` |

*(Note: `junit-d53-sender-qualification-initial.xml` is preserved honestly as the pre-cleanup Run 1 receipt; the 4 initial failures were test-harness setup defects—shared owner DB across Sec 5 cases, shared `BrokerHarness` in `SUP15`, global `BrokerVerifier` reuse across `_normal_run` calls, and uppercase `'ACTIVE'` vs `'active'` in `SHT09`—subsequently fixed in `test_f04_d53_supervised_sender_qualification.py`.)*

### 8.2 Tracked Source & Test Files (30 Files)

| Action | Path (under `AgriSense_Unified_Integration_V2/`) | SHA-256 |
|---|---|---|
| M | `iot/f04_gateway.py` | `deb06902e845295e643fae6018f5423ea507ed4125457f753435ec89699410bd` |
| A | `iot/f04_gateway_supervision.py` | `eee647abbca9cd0acf4bd38aaedf1398e72e59f427a543511702196f1de71766` |
| M | `iot/f04_mqtt_adapter.py` | `03ed90f1b058dff584ce055dfb167d53ee3959617a8608baf1aeff30986a3e1a` |
| A | `iot/f04_mqtt_lifecycle.py` | `58f6405a6fb565388a064276ca3b58109371ba8de7c0f5e458c669c32c7c40b3` |
| A | `iot/f04_sender_fence.py` | `bac0cf8359a62adcce4f5e711bec36424a799843b99eb8ece54b696beaa3d090` |
| A | `iot/f04_supervised_gateway.py` | `11373f8fd61b23769592bee98d008c84e5ce607aa2df8da428d8a8af42561c11` |
| A | `tests/f04_d43_supervised_fixture.py` | `05d34919b14485a53b1eaea241f746bb8aceafa407b0f974ad3eebad33e57df4` |
| A | `tests/f04_d44_connected_support.py` | `8f492dc62026850be5b26367aff6afc30d78b0bfa0f29d6a82cdb9cfdb37c4cb` |
| A | `tests/test_f04_d40_mqtt_wire.py` | `cdaff8a2e99dca05478de0560b0fce47929542cd25d699738061f9aba72673df` |
| A | `tests/test_f04_d40_network_owner.py` | `e3085f57418746912289b33ebbf9c0200f0506065d7aa4c1ffaab12283ca426e` |
| A | `tests/test_f04_d41_owner_rendezvous.py` | `fe6e15f1c76b102e08d19722b23cd1fac9884609d72880bdcea301838ecdc80f` |
| A | `tests/test_f04_d42_candidate_connect_guard.py` | `fa9ad01d623922f66be27caef23f21970cc83371267d5b728566d7a6a804f564` |
| M | `tests/test_f04_d42_transport_fence_gap.py` | `02515ab93f8c1ea8aa454138ec898a73c0f49e718bf0385516087df3f4bf3300` |
| A | `tests/test_f04_d43_sender_debug.py` | `b16430b952d772ca29e773df8035f626c2d69e4bf70230dbe8297ef3ac0ebc85` |
| A | `tests/test_f04_d43_sender_fence.py` | `c052ed3a09c4c28d32b2974b0453bb4959cf5176257257a19625741d5d9579f0` |
| A | `tests/test_f04_d43_supervised_prototype.py` | `39c653c3edf0f7a97402af39585356d05a135af83f8f19fc9a1cd29c1c4e5927` |
| A | `tests/test_f04_d44_supervised_gateway.py` | `9687dd196598e7536e3d29360bf2924720e50444c6f1d46fbe45d6609ef86cc5` |
| A | `tests/test_f04_d45_alternative_sender.py` | `6ef2c3397f6b91a010edc06f3dabfff53bbbf91fa65610f7fd618f04108b2f94` |
| A | `tests/test_f04_d45_diagnostic_acl.py` | `41ff28e0837b4e8ccedf3540fb20c1eabf726d0349ee4ea17d7a654498e58d3c` |
| A | `tests/test_f04_d47_mid_exhaustion.py` | `1698ecab55e5f789380ee575281dc470a117e595315462ccc373dc839d007473` |
| A | `tests/test_f04_d48_mid_budget.py` | `d4daee786d1dad8c9d442ceb18fa239206eb057f28010258246a846e581ad7ee` |
| M | `tests/test_f04_d50_actual_review.py` | `55c0a174cfd5c03fcfc80dd57e6639e5f5b30254d139971304bd1c439bbc0eed` |
| M | `tests/test_f04_d52_durable_coupled_recovery.py` | `be1be6338c10c54b6da33a6d3f3acfded752b25d2715211fdb6115c831538551` |
| A | `tests/test_f04_d53_supervised_sender_qualification.py` | `2df1f74afe0e03c5923820ef82f881692d9f05589cc966ba5c0ab219b8e7131d` |
| M | `tests/test_f04_mqtt_adapter.py` | `787c1a430e7ce2b07946b7ee0ab259ebb6f07d4460e6f01ee9e28930df56f716` |
| M | `tests/test_f04_mqtt_reconnect.py` | `e72bb1a9ea692c923b92a08c56d9b571cfa5bf556f45508e2453685928161115` |
| M | `tests/test_f04_normal_receiver_reconcile.py` | `ea803cdb30f9cb7a6bd6b5d8fb6999b0ba184d3b3d4f7c18737f3f520a6ee6c2` |
| M | `tests/test_f04_restart_recovery.py` | `f1e21fe1b3ba44a2ca644b63430b1c1a3ee2e02800dc59ed5846e9d71419c80a` |
| M | `tests/test_f04_transport_outcome_07.py` | `34a75df352a79bd123c1089e4bb78d35a4e6647e271c55822ad7b80b6fa44e2d` |
| M | `tests/test_f04_ttl01.py` | `ae54d657c7e3f615d5cc4c90f0396d6313100057589a4dd9f328bd517f781fff` |

---

## 9. Deferred Items (Explicitly Retained as OPEN Post-D53)

The following items remain explicitly **OPEN** and are NOT claimed closed by Directive 53:

1. **Central A06 Runtime Rebinding:** Updating `tests/f04_a06_binding.py` to the D53 recovered runtime tuple (`0466936d...`) requires separate Central authorization.
2. **Connected Stress Campaign:** `10,000` commands under strict caps (`10/64/64/10` — `test_f04_d37_connected_stress.py`).
3. **`HIST-382` and `OWNER_ACCOUNTING_COST_RESIDUAL=OPEN`:** Preserved open pending dedicated directive.
4. **Final Integrated A06, Disjoint Full Regression, CP03/F04/F05 Acceptance, and Central Promotion:** Deferred until post-rebind integrated qualification.
