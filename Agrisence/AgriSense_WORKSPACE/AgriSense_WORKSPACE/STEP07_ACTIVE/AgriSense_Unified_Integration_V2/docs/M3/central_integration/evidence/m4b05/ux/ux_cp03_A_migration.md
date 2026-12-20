# UX-CP03-A — the additive persistence extension, and what the owner must do

## What was added

One table, `sensor_observations`, created inside the same SQLite allocation the domain
already uses (`AGRISENSE_DB_PATH`), from `services/observations.py`:

```sql
CREATE TABLE IF NOT EXISTS sensor_observations (
  observation_id   TEXT PRIMARY KEY,
  farm             TEXT NOT NULL,
  plot             TEXT NOT NULL,
  observed_at      INTEGER NOT NULL,   -- the instant the farm observed the sample
  received_at      INTEGER NOT NULL,   -- the instant this host accepted it
  sequence         INTEGER NOT NULL,
  origin           TEXT NOT NULL,      -- field_sensor | synthetic_demo | unspecified
  values_json      TEXT NOT NULL,      -- per feature, numbers only
  units_json       TEXT NOT NULL,      -- the canonical unit the merger validated
  provenance_json  TEXT NOT NULL,      -- per feature: field_sensor | external_provider
  created_at       INTEGER NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_sensor_observations_instant
  ON sensor_observations (farm, plot, observed_at);
CREATE INDEX IF NOT EXISTS ix_sensor_observations_window
  ON sensor_observations (farm, plot, observed_at, observation_id);
```

## Why no schema-version bump

`services/g01/identity.py` owns `SCHEMA_VERSION` because its migrations are ordered steps
that must not be replayed out of order. This table is not one of those: it is additive and
idempotent, created with `CREATE … IF NOT EXISTS` on every open of the store the application
already opens. An existing runtime database gains the table on first start and keeps every
row it had. Nothing is rewritten, nothing is dropped, nothing is back-dated. `GreenhouseStore`
still opens and migrates exactly as before; this module only adds a table beside it.

## What the owner does on a real machine

1. Stop the service.
2. Copy the database file (`$AGRISENSE_DB_PATH`) as a backup. The change is additive, but a
   backup is what makes "additive" a fact rather than a claim.
3. Start the service. The table appears on first open.
4. Confirm the read surface answers: `GET /api/v1/observations?farm=…&plot=…&hours=6` with a
   session token, and confirm `state` is `EMPTY` on a farm that has never ingested — an empty
   history must answer EMPTY, never a zero-valued reading.

## Rollback

Drop the table, or restore the backup. Nothing else references it; a service running the
older code simply never reads it, and ingestion keeps working because the write is wrapped so
that a ledger failure can never reject a reading the buffer already accepted.

## What it deliberately does not do

- It does not migrate, copy or reinterpret the six-sample climate buffer. That buffer stays
  exactly where it was — in memory, per farm/plot, discarded on a cadence break.
- It does not back-fill history from logs, from provider data, or from anything else. A
  history that begins when the owner starts ingesting is the only history this produces.
- It does not store a reading the ingestion path rejected, and it does not store a reading
  that names no farm and plot (the legacy unscoped buffer keeps working, unstored).
