# D60-A General Central Formal F04 Bounded Acceptance Record

**Decision ID:** `F04_GENERAL_CENTRAL_BOUNDED_ACCEPTANCE_01`
**Authorized Branch:** `arena/803721a2-agrisence`
**Accepted Subject Baseline (D59-C):** `308d44d1eddab4a88d91e177b78a6927c2065b35` (`tree=ab3412494e562e1928dc0996660d97d34934a17b`, `parent=f1bcc8ce5acb90e9ea8c02f65c01d4b2da5bbc75`).
**Protected References Verified Untouched:**
- `arena/b7904c38-agrisence`: `3649cc69e16ecd49d80ca08a0bf806738a1f888f`
- `main`: `d80f903eb4d980c8e21d64447c31fc904f860a86`
- Historical dirty workspace `/home/user/Agrisence`: `a3d19838a21d3171170545d561fcf727a41a894f` (`147` dirty paths preserved untouched)

---

## 1. Formal General Central F04 Dispositions

| Gate / Phase | Disposition |
|---|---|
| `D58_A` | `ACCEPTED` |
| `D58_B` | `ACCEPTED_BOUNDED` |
| `D58_C` | `ACCEPTED_BOUNDED` |
| `D58_D` | `ACCEPTED_WITH_D59_RECONCILIATION` |
| `D59_A` | `ACCEPTED_BOUNDED` |
| `D59_B` | `ACCEPTED_BOUNDED_WITH_EXPLICIT_CORRECTIONS` |
| `D59_C` | `ACCEPTED_WITH_CENTRAL_SCOPE_DECISION` |
| `F04_CP01` | `ACCEPTED` |
| `F04_CP02` | `ACCEPTED` |
| `F04_CP03` | `ACCEPTED` |
| `F04_CP04` | `ACCEPTED_BOUNDED` |
| `F04_ACCEPTED` | **`TRUE`** (`F04_ACCEPTANCE_SCOPE=BOUNDED_SOFTWARE_SIMULATION`, `F04_REIMPLEMENTATION_REQUIRED=NO`) |
| `PUMP_CLOCK_CONSISTENCY` | **`OPEN_REQUIRED_BEFORE_F05_ACCEPTANCE`** |
| `F05_ENTRY` | **`AUTHORIZED`** (`CHECKPOINT=F05_IOT_INTEGRATION_GATE`) |
| `F05_ACCEPTED` | **`FALSE`** |
| `CENTRAL_PROMOTION` | **`DEFERRED`** |

**Scope & Non-Claim Boundary:** This acceptance covers the demonstrated secure continuous transport, actual authenticated Mosquitto broker paths, owner authorization, supervised sender, durable coupled recovery, pump lifecycle, daytime dual-window simulation, camera stub, restart conservation, and accepted controls within their demonstrated and preserved qualified scopes. It does **not** certify arbitrary divergent-clock pump behavior, physical hardware actuation, production deployment, or full downstream G01–G06 integration, and grants **no** blanket waiver of any applicable F05 requirement.

---

## 2. Entry Verification & Fresh A06 Identity Gate (`D60-A`)

- **Runtime & Broker Prefixes:** `/home/user/p1-runtime-d57`, `/home/user/p1-broker-d57`, `/home/user/p1-evidence-d57`.
- **Transient Pytest Bytecode Cache Cleanup:** Prior to running the D60-A A06 gate, 38 transient `*.cpython-312-pytest-9.2.0.pyc` assertion-rewrite cache files written inside `/home/user/p1-runtime-d57/venv/lib/python3.12/site-packages/{anyio,tensorflow,torch}/__pycache__/` (`mtime Dec 15 22:25–22:26`, generated when `isolated_pytest.py` ran without `PYTHONDONTWRITEBYTECODE=1`) were removed without modifying any package, library, binary, or source file. All D60 `pytest` and `isolated_pytest.py` invocations export `PYTHONDONTWRITEBYTECODE=1` to prevent re-creating cache files inside the fingerprinted runtime.
- **Fresh A06 Receipt (`junit-d60-a06-entry.xml`):**
  - `tests/test_f03_cp03_entry.py::test_A06_runtime_identity_is_the_qualified_one` + `tests/test_f04_d40_a06_binding.py` -> **10 passed, 0 failed, 0 errors, 0 skipped** (`27.53s`), verifying live `C13_FINGERPRINT=f6b3cdf783e4d764e65c68bdb23c9d4f4c755d88cfd5f47492a5a1706c152ee6` and `A06_BINDING_BLOB=a0ddc6071c9699fd7a40af7a65571ca4c92dc2f8`.
- **Target Clock-Consistency File Confirmed Untouched at Entry:** `iot/f04_domain_reconciliation.py` blob `832610c4e2495e368f24e41a3db3bc23129086c9`.

---

## 3. Exact Central Evidence Corrections to D59 Reports

All original D58 and D59 reports, JUnit XMLs, and candidate records remain preserved unchanged. The following five formal Central corrections apply to the interpretation of D59-B evidence:

### Correction A — Daytime Window Control (`test_D59_daytime_window_ab_isolation_and_interlock_qualification`)
- **What D59 actually proves:**
  - Fixed daytime scenario clock (`2026-12-11T12:00:00Z`).
  - Controller `evaluate_vent_decision` hold evaluation at `26.5 °C` (note: that hold evaluation uses Window A's projected state).
  - Separate actual Window A and Window B command identities (`win_a`, `win_b`).
  - Crossed-result identity refusal (`window='a'` `_window_result_body` inside a `window='b'` result envelope).
  - Window A confirmed `open` while Window B remains `closed`, followed by subsequent independent Window B confirmation (`open`).
- **Correction:** The actual D59 test subsequently issues `open` commands for **both** Window A and Window B and does **not** execute a rain-triggered closure on Window A. That D59 control must **not** be cited as proof of an actual rain-triggered closure.
- **Recovered Prior Weather/Interlock Evidence & F05 Control Plan:** Existing weather-hazard / interlock blocking and emergency closure are covered in `tests/test_m3_e_vent_controller.py` (`hazard_state="adverse"`, `test_unknown_weather_hazard_state_blocks_movement`), `tests/test_m3_e_real_workflow_lifecycle.py`, `tests/test_m3_e_vent_api_integration.py`, `tests/test_m3_e_climate_cycle_vent.py`, and `tests/test_f04_dual_window.py`; additionally, an end-to-end daytime adverse-weather/rain interlock closure assertion is scheduled in the F05 integrated campaign (`D60-C`).

### Correction B — Real Broker Refusal (`test_D59_autonomous_concurrent_emission_and_acl_vs_identity_refusal`)
- **What D59 actually does:** Publishes device-two traffic (`cp04-d59-acl-probe`) to the main node topic (`agrisense/up/{NODE}`) and inspects the Mosquitto denial journal (`denied` / `not authorised`), then publishes a foreign `principal_id` payload (`wrong-device`) on device-two's own permitted topic (`agrisense/up/{ACL_DEVICE}`).
- **Correction:** The actual gateway counter asserted is **`ingress_refused`** (not `receipts_refused`), and no asserted numeric MQTT v5 reason code (`135`) is claimed from that test because the test checks the broker denial journal entry rather than capturing a PUBACK reason code from the broker.

### Correction C — Cleanup Evidence
- **Correction:** Explicit `try ... finally` teardown blocks are cleanup implementation, **not** by themselves affirmative proof of zero surviving resources. Reuse accepted D44, D53, and P1 cleanup evidence for historical qualification, and require affirmative post-test process, thread, socket, listener, and ownership checks in the final F05 integrated campaign (`D60-C`).

### Correction D — Original `C4-1`, `C4-2`, and `C4-3` Definitions
- **`C4-1` (`ACCEPTED_BOUNDED`):** End-to-end real transport, authenticated device identity, and actual F01/F02/F03 paths.
- **`C4-2` (`DAYTIME_SCOPE_ACCEPTED_NIGHT_POLICY_OPEN`):** Nighttime ventilation policy question must be resolved before any acceptance relying on nighttime window movement; daytime scope is accepted without policy mutation.
- **`C4-3` (`SATISFIED_G01_TO_G06_NOT_LAUNCHED`):** G01–G06 must remain unlaunched during F04. (`C4-3` is **not** a restart test; restart conservation belongs to Requirement G/J and F05 persistence controls.)

### Correction E — Pump Measurement Scope (`D51`, `D52`, `D44`)
- **What `tests/test_f04_d50_actual_review.py::test_d51_actual_confirmed_lifecycle_review_and_external_signature` proves:** Real connected `RUN` and `STOP`, actual durable receiver measurement frame, actual MQTT publication and admission, `measurement_confirmed`, `delivered_ml == 140.0`, and exact reviewed accounting `140/1` — executed using an explicit preflight development seam.
- **Correction:** That D51 measurement predicate is valid within its seam scope, but it is **not** a new complete preflight-enforced F05 scenario. `D52` recovery evidence (`test_d52_positive_coupled_recovery_restart_and_audit_chain`) and `D44` supervised gateway evidence (`tests/test_f04_d44_supervised_gateway.py`) remain independently qualified within their scopes and are **not** conflated into one execution that did not occur.
