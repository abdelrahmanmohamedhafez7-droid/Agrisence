# D60-R4 CP02-B — Minimal Authorized Clock/STOP Correction & CLOCK01-CLOCK12 Qualification

- **Decision Authority:** `F05_D60_R4A_CONTINUOUS_RECOVERY_01` / **DIRECTIVE 60-R4** (`§§4-5, 11 CP02`)
- **Causal Baseline Parent:** `CP02-A` (`30_D60_R4_CLOCK_CAUSAL_BASELINE.md`)
- **Modified Authorized Production Files ONLY:**
  1. `iot/f03_contracts.py` (new blob `2bec8ce4...`, `sha256=68599714b9375f39ad6cf06eb344ebf7b7f1f2981ac7d46fec6832af9b45e132`)
     - `instant_sort_key(value)`: validates `value` via `require_utc_instant(value, name='instant')` and partitions `canonical[:-1]` on `'.'`, removing the trailing `'Z'` from whole-second strings before partitioning and refusing noncanonical/invalid timestamps with `F03ContractError`.
  2. `services/pump_simulation.py` (new blob `c6fa63cf...`, `sha256=594a99143943b7e7e75ad76bbd64a33ec10d28b347c5eb26b61be20c68616966`)
     - Added `_f03_utc_z(dt)` (`dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")`) while leaving `_utc_iso(dt)` (`+00:00`) intact for non-F03 `pump_simulation_*` domain tables.
     - Updated `admit_reserved_stop_publication` and `consume_reserved_stop_publication` to pass `now_iso = _f03_utc_z(now)` across the F03 comparison/admission/consumption boundary (`compare_instants`, `f03_outbox._authority_refusal`, `admitted_at_utc`, `consumed_at_utc`).

## CLOCK01-CLOCK12 Corrected Verification

- **Suite:** `tests/test_f04_d60_r4_clock_discriminators.py` (`18` pytest items covering `CLOCK01`–`CLOCK12`)
- **Receipt:** `junit-d60r4-clock-discriminators-corrected.xml` (`sha256=169a5db18d403f3f217019b0cc6ae638cc7bfb4d8bea7018bd2b384a039a4e1a`)
- **Result:** **`18 passed, 0 failed, 0 errors, 0 skipped` in `0.81s`** (`PYTHONDONTWRITEBYTECODE=1`, `-B`, `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`).
- **Pre-fix vs Post-fix Contrast:**
  - Pre-fix (`CP02-A`, `junit-d60r4-clock-discriminators-baseline-failure.xml` `bb91888e...`): `12 failed, 6 passed` (`CLOCK02`, `CLOCK03`, `CLOCK06`, `CLOCK07`, `CLOCK08[7]`, `CLOCK11`).
  - Post-fix (`CP02-B`, `junit-d60r4-clock-discriminators-corrected.xml` `169a5db1...`): `18 passed, 0 failed`.

## Preserved Out-of-Scope Finding (`iot/f03_clock.py:102`)

Post-fix live verification on `2026-12-11T12:00:08Z` -> `2026-12-11T12:00:08.500000Z` confirmed:
- `f03_clock.admit_outside_transaction(ledger, "2026-12-11T12:00:08.500000Z", ...)` returned `'2026-12-11T12:00:08.500000Z'`,
- **HOWEVER** `f03_clock.high_water(ledger)` remained `'2026-12-11T12:00:08Z'` because `iot/f03_clock.py:102` uses SQLite text `<=` (`trusted_high_water_utc <= ?`), where `'2026-12-11T12:00:08Z' <= '2026-12-11T12:00:08.500000Z'` evaluates to `0` (`'Z'` > `'.'`).
- Per §4, `iot/f03_clock.py` was NOT modified without explicit Central scope expansion; this exact additional scope requirement is preserved for General Central disposition.
