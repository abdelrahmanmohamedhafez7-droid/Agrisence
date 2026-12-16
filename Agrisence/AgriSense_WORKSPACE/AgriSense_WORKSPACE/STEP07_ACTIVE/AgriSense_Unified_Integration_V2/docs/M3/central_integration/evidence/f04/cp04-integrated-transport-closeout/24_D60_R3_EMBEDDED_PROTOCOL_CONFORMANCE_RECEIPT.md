# D60-R3 Additive Embedded Protocol Conformance Receipt (§12)

- **Decision ID:** `F05_D60_R3_EXACT_RUNTIME_REBIND_01`
- **Authorization:** `EXACT_D60R2_REPLACEMENT_RUNTIME_ONLY`
- **Preserved Authoritative Supplement:** `16_D60_F05_EMBEDDED_PROTOCOL_SUPPLEMENT.md` (sha256 `04314a150ce681ea0b96c24a1dc7afa730f7eddc21d3f374e6990a6c71473f80`, unmodified)
- **Scope Boundary:** `BOUNDED_SOFTWARE_SIMULATION_NO_PHYSICAL_HARDWARE`
- **Interoperability & Physical Status:**
  - `TARGET_LANGUAGE_INTEROPERABILITY=PENDING`
  - `PHYSICAL_DEVICE_QUALIFICATION=PENDING`

## 1. Wire-Level & Runtime Conformance Verification on D60R2 Runtime

Executed live against `/home/user/p1-runtime-d60r2` (`C13=776c08005688841cf93d44dd8f023c27db8e0e01abf171eac6e1743ff35564ec`), `mosquitto` `2.0.23` + `f04_broker_auth_plugin.so`, `paho-mqtt` `2.1.0`, and `iot/f04_identity_forward.so` (`a045d491...`):

1. **Exact A06 Runtime Binding (`junit-d60r3-a06-rebind.xml`, `10 / 10 PASSED`):**
   - `tests/f04_a06_binding.py` (blob `3c855643...`, sha256 `4225d78de9d9923b31e642c5a776fc3d0ac876a0c172b43b139512b931b085f0`) verified `C01`–`C13` live identity, native libs, and fail-closed A06 refusal controls (`20_D60_R3_EXACT_A06_REBIND.md`).
2. **F05 Integrated End-to-End Campaign (`junit-d60r3-f05-integrated-campaign.xml`, `4 / 4 PASSED`):**
   - Verified `test_F05_01` through `test_F05_04` on live `iot/f04_domain_reconciliation.py` (blob `239c048a875497b7d5ad54f37881a841d22a007a`), proving:
     - MQTT TLS 1.3 mTLS broker wire contract (`QoS 1` / `QoS 2`, `dup`, `retain`),
     - Strict `measurement_source.verify()` ordering on connected pump stop receipts (`21_D60_R3_F05_INTEGRATED_CAMPAIGN.md`),
     - Anti-replay / conflicting logical observation rejection (`CONFLICTING_LOGICAL_OBSERVATION`),
     - Owner accounting and F04 domain reconciliation consistency.
3. **F01 E2R1 Canonical Wire Vector Pack (`tests/fixtures/f01_e2r1/positive.json`):**
   - Sha256: `116edfbb4aa10d2082e6faf486c20b68cd4aea55565a1cf6a0b9b1e82d12ce48` (`15,232` bytes, `17` canonical protocol vector groups) verified in `NON_F04_ORD_07` (`415 / 415 PASSED`, `junit-d60r2-non-f04-ord-07.xml`).
4. **F04 & F03 Protocol/Transport Regression Suite:**
   - All `16` F04 batches executed (`7` heavy batches `153 / 153 PASSED` + `9` ordinary batches with `0` unexpected failures), plus `tests/test_f04_d38_qos_repeated.py` (`4` negative QoS `DUP` reproduction probes preserved).

## 2. Preserved Governance & Boundary Constraints

- **No Physical Actuation / No Production Operation:** `BOUNDED_SOFTWARE_SIMULATION_NO_PHYSICAL_HARDWARE`; no hardware fieldbus/GPIO/serial/RF actuation code exists or executed.
- **No Target-Language Device Serialization Qualification Yet:** `TARGET_LANGUAGE_INTEROPERABILITY=PENDING` and `PHYSICAL_DEVICE_QUALIFICATION=PENDING` remain enforced until a downstream embedded target (e.g., C/C++/Rust/ESP32/STM32) executes cross-language wire vector & hardware-in-the-loop qualification against `16_D60_F05_EMBEDDED_PROTOCOL_SUPPLEMENT.md` and `tests/fixtures/f01_e2r1/positive.json`.
- **Preserved Governance Gates:** `A6_INT_01`, `B23`, `A5_R1_Q02`, `OWNER_ACCOUNTING_COST_RESIDUAL`, `P1_TO_P8=8_OF_8_BOUNDED`, `P5`, `C4_2_NIGHT_POLICY`, `RT02`, `A2`, `A4`, `A7`.
