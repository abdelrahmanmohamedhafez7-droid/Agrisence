# D60-R4 CP03 — Connected F05 Campaign (Whole-Second & Fractional-Second)

- **Decision Authority:** `F05_D60_R4A_CONTINUOUS_RECOVERY_01` / **DIRECTIVE 60-R4** (`§§6, 11 CP03`)
- **Pre-fix Whole-Second Failure Parent:** `CP02-A` (`junit-d60r4-f05-04-whole-second-baseline-failure.xml` `d53da4ac...`)
- **Corrected Production Parent:** `CP02-B` (`4c17c1a4432f88e2713cdeb1d89633d87395c830`)
- **Broker Runtime:** `/home/user/p1-broker-d60r4a` + `/home/user/p1-runtime-d60r4a` (`d60r4a`, `C13=1d320717...`)

## Campaign Execution (`tests/test_f05_d60_integrated_campaign.py`)

- **Test File `sha256`:** `a71e5932654870da7e8c751013ad93db1cb8bf13fc4792c80d2661825e80f10e`
- **JUnit Receipt:** `junit-d60r4-f05-integrated-campaign.xml` (`sha256=a55d3e68c82b8b53830010f29b10c841957a1d6933e70d99587bc88326ca36af`)
- **Outcome:** **`5 passed, 0 failed, 0 errors, 0 skipped` in `75.80s`** (`STRAY_MOSQUITTO=0`).

### Predicate Summary
1. `test_F05_01_preflight_ownership_wire_ingestion_conflict_replay_and_cleanup` — **PASSED**
2. `test_F05_02_daytime_dual_window_weather_interlock_and_closure` — **PASSED**
3. `test_F05_03_pump_clock_hazards_boot_restart_and_rollback` — **PASSED**
4. `test_F05_04_preflight_connected_pump_authenticated_measurement_and_accounting` (`DAYTIME_START`, `microsecond=0`, restored unmasked whole-second clock) — **PASSED** (previously failed on unmodified source with `stop_publication_gate_closed` / `handoff clock is behind the durable F03 high-water`)
5. `test_F05_04_fractional_second_clock_connected_pump_authenticated_measurement_and_accounting` (`microsecond=123456`) — **PASSED**

- `measurement_source.verify` runs strictly before `f03_connected.admit_connected_operation_evidence` in `iot/f04_gateway.py:822-849` and is exercised live in both `F05-04` variants (forged negative wire rejection + authentic `140.0 mL` confirmed delivery).
- `F05_ACCEPTED` remains `FALSE`, `CENTRAL_PROMOTION=DEFERRED`, `SUCCESSOR_ACTIVATION=NOT_YET`.
