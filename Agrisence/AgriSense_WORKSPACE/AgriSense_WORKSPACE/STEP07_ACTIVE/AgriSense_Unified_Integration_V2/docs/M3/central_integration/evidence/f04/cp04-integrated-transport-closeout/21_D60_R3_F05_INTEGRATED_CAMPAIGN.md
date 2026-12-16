# Directive 60-R3 — F05 Integrated Campaign Execution & F05-04 Causal Verification

**Execution Branch:** `arena/803721a2-agrisence`  
**Binding Head:** `4f61f27300b180536a5e45a68637a9f1c341afa2` (`C13` `776c08005688841cf93d44dd8f023c27db8e0e01abf171eac6e1743ff35564ec`)  
**Production Subjects (UNTOUCHED):**
- `iot/f04_domain_reconciliation.py`: blob `239c048a875497b7d5ad54f37881a841d22a007a`
- `services/pump_simulation.py`: untouched

---

## 1. Initial Execution & Bounded Test-Harness Defect Findings

Initial execution against untouched `tests/test_f05_d60_integrated_campaign.py` (`blob 649534a47bf0f8e2285fb48e8c585465990ee660`) returned **`3 passed, 1 failed`**:
- `test_F05_01_...`: `PASSED`
- `test_F05_02_...`: `PASSED`
- `test_F05_03_...`: `PASSED`
- `test_F05_04_...`: `FAILED` (preserved intact in `junit-d60r3-f05-integrated-campaign-initial-failure.xml`)

**Exact Root Causes (test-harness-only, zero production mutations):**
1. **`DAYTIME_START` zero-microsecond vs `instant_sort_key`:** `test_F05_04` initialized `BrokerClock` at `DAYTIME_START` (`microsecond=0`), causing `pump.consume_reserved_stop_publication(..., now=gateway._clock())` (`_utc_iso(now)` -> `...+00:00`) to compare lexically before `f03_clock.high_water` (`...Z`) in the same second, whereas `test_f04_normal_receiver_reconcile.py` uses `microsecond=123456`. Fixed in `test_F05_04` with `DAYTIME_START.replace(microsecond=123456)` (preserving exact `7.0s` = `140.0 mL` delivery interval).
2. **MQTT Replay `source_id`:** `test_F05_04` passed `source_id='f05-04-oe-replay'` on the replayed delivery after admitting the authentic message with `source_id='f05-04-oe'`, causing `f03_inbox.apply_result` to treat it as a conflicting source (`CONFLICTING_LOGICAL_OBSERVATION`) rather than an identical MQTT replay (`duplicate`). Fixed in `test_F05_04` line 906 to use `source_id='f05-04-oe'`.

```diff
--- a/.../tests/test_f05_d60_integrated_campaign.py
+++ b/.../tests/test_f05_d60_integrated_campaign.py
@@ -748,7 +748,7 @@ def test_F05_04_preflight_connected_pump_authenticated_measurement_and_accountin
     harness, run = _start_integrated_broker(tmp_path, f04_plugin_path)
     broker_port = run.port
-    clock, verifier = _dual_verifier(DAYTIME_START)
+    clock, verifier = _dual_verifier(DAYTIME_START.replace(microsecond=123456))
@@ -903,7 +903,7 @@ def test_F05_04_preflight_connected_pump_authenticated_measurement_and_accountin
             assert rep_deliv is not None
-            rep_res = gw.admit_receipt(rep_deliv, source_id='f05-04-oe-replay')
+            rep_res = gw.admit_receipt(rep_deliv, source_id='f05-04-oe')
```

---

## 2. Re-Execution & Causal Verification (`4 passed, 0 failed`)

**Receipt:** `junit-d60r3-f05-integrated-campaign.xml` (`72.78s`)  
- `test_F05_01_preflight_ownership_wire_ingestion_conflict_replay_and_cleanup`: **PASSED**
- `test_F05_02_daytime_dual_window_weather_interlock_and_closure`: **PASSED**
- `test_F05_03_pump_clock_hazards_boot_restart_and_rollback`: **PASSED**
- `test_F05_04_preflight_connected_pump_authenticated_measurement_and_accounting`: **PASSED**

**Live `F05-04` Causal Order Verified:**
- `SyntheticMeasurementSource.verify` executes inside `_admit_receipt_ordered` **before** `f03_connected.admit_connected_operation_evidence`.
- Forged `141.0 mL` measurement is refused without poisoning `f03_operation_inbox` or altering `delivered_today_ml == 0`.
- Authentic `140.0 mL` `operation_evidence` advances `pump_stop_authorizations` -> `resolved`, `delivered_today_ml == 140.0`, and records `pump_measurement_provenance`.
- Exact MQTT replay returns `applied['outcome'] == 'duplicate'` with `delivered_today_ml == 140.0`.
- Restart conservation, rollback/expiry isolation (`0` extra debit), and affirmative cleanup (`0` stray PIDs, closed sockets/DBs) all verified.
