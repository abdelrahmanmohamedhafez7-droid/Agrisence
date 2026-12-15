# Source-derived data model overview

**Pinned source subject:** CP03 accepted P8 source at `629ea02f6af32b5ebeeaf288c84c258a7fed4a95`. Table and column inventory is generated in `DATA_MODEL_SOURCE.json`; field-level dictionary is `DATA_DICTIONARY.md`. Source identities include Git blobs, SHA-256 and byte counts.

## Separate storage boundaries

The generated inventory contains 58 table definitions across four distinct code/schema areas:

- `services/persistence.py`: 22 statically extracted backend `GreenhouseStore` CREATE TABLE literals. This is a bounded source-literal subset, not a fully initialized or validated application schema; dynamic migrations, `ALTER TABLE`, runtime branches and columns not represented by those literals may be omitted.
- `iot/f02_schema.py`: 22 tables defining an isolated simulation registry, binding, event and observation model. F02 requires caller-owned SQLite connection and explicitly does not open a path or provide all runtime authority by itself.
- `iot/f02c_schema.py`: 6 tables for derived liveness/channel freshness, device claim, evaluation cycles, immutable policy registry and metadata. This projection extension is separate from telemetry/event truth.
- `iot/f03_schema.py`: 8 tables for the explicitly assigned command/operation ledger, outbox, attempts, current authority, inbox, preparation intents and metadata. The F03 fixture-only development environment is not the final deployment profile.

The four groups are not one production database. Their shared-looking identifiers do not establish cross-file SQL foreign keys. The CP03 synthetic rehearsal fixture uses its own private schema and is not included in these source-derived counts.

## Entity diagrams

- [`diagrams/L_F02_registry_ingest_model.mmd`](diagrams/L_F02_registry_ingest_model.mmd) — conceptual registry-to-event/observation flow for F02. Consult the DDL and FK data in `DATA_MODEL_SOURCE.json` for exact constraints; Mermaid links summarize conceptual grouping and are not a machine-generated complete FK diagram.
- [`diagrams/M_F02C_projection_model.mmd`](diagrams/M_F02C_projection_model.mmd) — derived status projection group. Projected claims do not become device authority.
- [`diagrams/N_F03_command_ledger_model.mmd`](diagrams/N_F03_command_ledger_model.mmd) — ledger/outbox/inbox groups; selected relations are conceptual correlations, not implied foreign-key constraints.
- [`diagrams/K_backup_restore_rollback.mmd`](diagrams/K_backup_restore_rollback.mmd) — proposed operational storage/restore boundary, not current schema.

All catalogs were obtained by importing only schema-definition modules that have no path-opening code at module scope, and executing the exact F02/F02-C/F03 DDL in ephemeral `sqlite3.connect(':memory:')` connections. The backend schema catalog was derived with Python AST string-literal inspection and individually executed only in an in-memory SQLite connection; no `GreenhouseStore` object was constructed. This establishes extractability of the listed DDL, not semantic correctness, migration safety, production database completeness or data migration compatibility.
