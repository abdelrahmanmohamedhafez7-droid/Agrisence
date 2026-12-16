# D60-R4 CP02-A — Causal Baseline Reproduction (Unmodified Production Source)

- **Decision Authority:** `F05_D60_R4A_CONTINUOUS_RECOVERY_01` / **DIRECTIVE 60-R4** (`§§3-4`)
- **Base Commit (Unmodified Production Source):** `d60b0a041dbee060e22999a4ea9cf2ace61438b8` (`CP01-B`)
- **Unmodified Production Files Inspected:**
  - `iot/f03_contracts.py` (git blob `7276cc8e...`, `sha256` preserved before any edit)
  - `services/pump_simulation.py` (git blob `6c25f05b...`, `sha256` preserved before any edit)

## 1. Exact Dual Causal Defect Confirmed Live

1. **Defect 1 — `iot/f03_contracts.py:281-295` (`instant_sort_key` / `compare_instants`):**
   - `instant_sort_key` executes `body, _, frac = value.partition('.')` on a canonical `Z` instant WITHOUT validating `value` via `require_utc_instant` and WITHOUT stripping the trailing `'Z'` when `'.'` is absent.
   - For `'2026-12-11T12:00:08Z'`, `partition('.')` yields `body = '2026-12-11T12:00:08Z'` (trailing `'Z'` retained) and `frac = '000000'`.
   - For `'2026-12-11T12:00:08.000000Z'` or `'2026-12-11T12:00:08.123456Z'`, `partition('.')` yields `body = '2026-12-11T12:00:08'` (trailing `'Z'` absent from `body`) and `frac = '000000'` or `'123456'`.
   - Because `'2026-12-11T12:00:08Z' > '2026-12-11T12:00:08'`, `compare_instants('2026-12-11T12:00:08Z', '2026-12-11T12:00:08.000000Z') == 1` (not `0`), `compare_instants('2026-12-11T12:00:08Z', '2026-12-11T12:00:08.000001Z') == 1` (false inversion), and `instant_sort_key` accepts noncanonical/invalid strings instead of raising `F03ContractError`.
   - Consumers audited: `iot/f03_clock.py:94`, `iot/f03_inbox.py:110,441`, `iot/f03_ledger.py:357,489`, `iot/f03_outbox.py:424,632`, `iot/f03_prepare.py:297`, `iot/f03_reconciliation.py:118,233`, `iot/f04_gateway.py:1820-1866`, `iot/f04_domain_reconciliation.py:1094-1096`, `iot/f04_recovery_index.py:38-40` (SQLite deterministic expression-index UDFs `f04_instant_body_v1` / `f04_instant_fraction_v1`).

2. **Defect 2 — `services/pump_simulation.py:128-130, 2328, 2373` (`_utc_iso` `+00:00` leaked across F03 handoff/admission boundary):**
   - `services/pump_simulation.py:_utc_iso` formats `now` as `+00:00` (used by general `pump_simulation_*` SQLite domain tables).
   - `admit_reserved_stop_publication` (`line 2328`) and `consume_reserved_stop_publication` (`line 2373`) pass `_utc_iso(now)` (`'...+00:00'`) into `compare_instants(now_iso, high_water)`, `f03_outbox._authority_refusal(ledger, now_utc=now_iso, ...)`, and persisted `admitted_at_utc` / `consumed_at_utc` (which `iot/f04_gateway.py:1866` later passes to `compare_instants`!).
   - Because `'2026-12-11T12:00:08+00:00'` has `'+'` (ASCII 43) `<` `'Z'` (ASCII 90) at index 19 (vs `'2026-12-11T12:00:08Z'`), when `now.microsecond == 0` (`DAYTIME_START = 2026-12-11T12:00:08+00:00`), `compare_instants(now_iso, high_water)` returns `-1` even when `now == high_water`!
   - Live connected `F05-04` at `DAYTIME_START` (`microsecond=0`) failed at `services/pump_simulation.py:2377` with `PumpSimulationError('handoff clock is behind the durable F03 high-water')`, wrapped by `iot/f04_gateway.py:1823-1824` as `stop_publication_gate_closed`.

## 2. Preserved Causal Baseline Receipts

1. **Connected `F05-04` Whole-Second (`microsecond=0`) Baseline Failure:**
   - Receipt: `junit-d60r4-f05-04-whole-second-baseline-failure.xml`
   - `sha256`: `d53da4acfbc3df246093cda4185d167b5dd56a326a166bebf2e145862d742209`
   - Outcome on unmodified `d60b0a04...`: `1 failed in 2.85s` (`stop_publication_gate_closed` at `test_f05_d60_integrated_campaign.py:835`; inner `PumpSimulationError('handoff clock is behind the durable F03 high-water')` at `services/pump_simulation.py:2377`).
2. **`CLOCK01-CLOCK12` Discriminators Baseline Failure:**
   - Test suite: `tests/test_f04_d60_r4_clock_discriminators.py`
   - Receipt: `junit-d60r4-clock-discriminators-baseline-failure.xml`
   - `sha256`: `bb91888ed9fd23ac45b4e144d04b1c04f545c5a7c6cea44790e30833cecbaa6c`
   - Outcome on unmodified `d60b0a04...`: `12 failed, 6 passed in 0.91s` (`CLOCK02`, `CLOCK03`, `CLOCK06`, `CLOCK07`, `CLOCK08[7]`, `CLOCK11` genuinely failed; `CLOCK01`, `CLOCK04`, `CLOCK05`, `CLOCK09`, `CLOCK10`, `CLOCK12` passed).

## 3. Additional Pre-Mutation Audit Observation (`iot/f03_clock.py:102`)

Static inspection under §4 step 6 identified an out-of-initial-scope SQL text comparison in `iot/f03_clock.py:99-103`:
```sql
UPDATE f03_ledger_meta SET trusted_high_water_utc=?
WHERE component='f03_command_ledger'
AND (trusted_high_water_utc IS NULL OR trusted_high_water_utc <= ?)
```
When advancing from a whole-second `Z` instant (`'2026-12-11T12:00:08Z'`) to a same-second fractional instant (`'2026-12-11T12:00:08.500000Z'`), SQLite text comparison evaluates `'2026-12-11T12:00:08Z' <= '2026-12-11T12:00:08.500000Z'` as `0` (`'Z'` > `'.'`), so `UPDATE` matches `0` rows silently. Under §4, `iot/f03_clock.py` is NOT modified without explicit Central scope expansion; this evidence is preserved separately for post-correction verification and Central review.
