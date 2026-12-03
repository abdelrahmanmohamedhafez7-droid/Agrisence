# F04 — deterministic diagnostics: prepared, blocked on trusted timezone

Preparation parses production files with Python AST only; it imports no app modules and executes no app methods. The actual production signatures, four pump ledger CREATE TABLE schemas (operations, events, policies and cycles) and source SHA-256 values, trusted config path/hash/content, exact nine historical failed node IDs, and required actual-capture fields are in `proposals/F04_Diagnostic_Preparation_Context.json`.

The production sources expose `_trusted_farm_timezone(farm)`, `PumpSimulation._local_day(ts, tz)`, `PumpSimulation._usage_today_and_lifetime(conn, resource_key, now, tz, *, exact_authorization=False)`, `load_farm_locations(path=None, *, strict=False)`, and `trusted_farm_timezone(farm)`. The supported source policy validates configured timezone names using `ZoneInfo`; the smoke-test factory uses farm identity `al_zahra` in historical test fixtures. These facts do not establish an actual trusted configured timezone.

**Exact blocker:** the current authoritative `config/farm_locations.json` has `farms: {}`. Therefore there is no trusted timezone for `al_zahra` (or any farm). No timezone is inferred from Giza, coordinates, a display label, the machine zone, or a historical test fixture. The compiler raises `trusted farm timezone unavailable: configured farm map is empty` and writes no fabricated case set.

When Central supplies/pins a real farm entry and trusted timezone, the preparation code independently constructs:

- a same-local-day case with two distinct confirmation timestamps, exact daily usage and lifetime total; and
- a midnight-crossing case with confirmations on opposite sides of local midnight, asserting each event's local date, daily partition and lifetime total independently.

`validate_actual_capture` rejects missing observations and compares actual trusted timezone, local dates, daily usage and lifetime usage against the case semantics. A complete future capture must include the entire required field list in the JSON context: actual timestamped operation/confirmation rows, policy/dose decisions, direct+HTTP+workflow results, before/after SQLite hashes and A3 assignment path. No case has been invoked against the app. Source signatures and deterministic case designs are not behavioral evidence.

All nine historical failed node IDs remain listed in the JSON. Their former classification remains preliminary/unresolved; no causes are represented as established, no historical failures are re-labeled as passes, and the overall S3 failure count is preserved elsewhere in the package.
