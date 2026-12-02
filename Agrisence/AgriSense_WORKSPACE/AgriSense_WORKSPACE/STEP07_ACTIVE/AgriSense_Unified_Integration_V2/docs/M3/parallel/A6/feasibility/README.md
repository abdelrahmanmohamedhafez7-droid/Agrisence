# A6-CP01 Isolated Feasibility Probes

Standard library only. No production application or storage imports. All
identities/resources/credentials are synthetic. Database files are created
only under a runner-created `0700` private temporary root and removed after
execution. No database or sidecar is committed.

## Layout

| Path | Purpose |
|---|---|
| `run_checks.py` | Authoritative isolated entry point with entry/post gates |
| `common/isolation.py` | Fail-closed protected-state entry gate, validated private destinations, complete connection boundary, hardlink/sidecar controls, open-event and attestation accounting, metadata-only observation |
| `common/ownership.py` | NUL-delimited complete Git ownership validation + real negative-control repos |
| `fixtures/legacy_schema.json` | DDL extracted from pinned source blobs (authoring time) |
| `fixtures/builders.py` | Nonempty synthetic legacy state and independent logical-record oracle |
| `storage/migration_experiment.py` | Isolated additive migration plans and invariants |
| `storage/interrupt_worker.py` | Deterministic pre-commit process-interruption helper |
| `authorization/model.py` | Isolated principal→resource decision boundary, finite operation allowlist, exact resource key and grant purpose |
| `tests/` | 45 selected unittest cases |

## Probe matrix

| Area | Tests | Engineering question | Source relationship | Limits |
|---|---|---|---|---|
| B1 historical preservation | `test_storage_feasibility.HistoricalPreservationTests` | Do complete ordered historical records survive additive migration and reopen? | Actual `services/persistence.py` + `iot/f02_schema.py` DDL; non-terminal legacy vent op | Synthetic data only; not real owner-data compatibility |
| B2 constraints | `ConstraintTests` | Do FK/unique/scope/ownership/delete restrictions reject invalid writes and leave state unchanged? | F02 composite FKs, `iot_plot` scope, immutable/no-delete triggers; PROPOSED shadow FKs | Shadow G01 constraints are proposed, not production |
| B3 rollback/interruption | `TransactionRollbackTests`, `ProcessInterruptionTests` | Do application failure and abnormal pre-commit exit avoid partial durable migration? | `BEGIN IMMEDIATE` + explicit commit/rollback conventions | No physical power-loss claim; OS exit is not a power fault |
| B4 idempotence/compatibility | `MigrationIdempotenceTests` | Is repeated plan application a no-op? Are future/partial states rejected? | `user_version=2` idempotent reopen; `iot_schema_meta` CHECK=1 | No production migration registry touched |
| B5 backup/restore | `BackupRestoreTests` | Is online backup into a different private path logically equivalent and usable? | `sqlite3.Connection.backup`, WAL-aware source comments | No production RPO/RTO/policy |
| B6 concurrency | `ConcurrencyTests` | How do independent connections behave under bounded lock waits and stale auth? | SQLite serialized writes; `ManagedSimulation` is a separate production mechanism | Not universal race-freedom or coordinator equivalence |
| C authorization | `AuthorizationFeasibilityTests`, `ExactResourceAuthorizationTests`, `NonVacuousTenantAndIdorTests` | Are server-trusted principal and client claims separated; are negative classes denied with no data/state effect; are Window A/B and grant purposes exact? | F02 tenant/plot/node/credential/binding/grant/session model; A4 R12 limitation | `ISOLATED_AUTHORIZATION_FEASIBILITY`; no production auth strategy, credential verification, session authority or certification |
| R01 isolation/ownership | `test_isolation_controls`, `RunnerBoundaryCausalTests` | Do protected-state presence, unsafe evidence destinations, symlink/dangling/hardlink aliases, attestation failures and post-gate failures fail closed? | Actual runner gate/finalization boundaries; real temporary Git repositories | Bounded private-root model; no universal race resistance or production sandbox claim |
| R02 ownership | `CompositeTenantOwnershipTests` | Does the authoritative composite node/tenant relationship reject non-colliding cross-tenant ownership? | `iot_node UNIQUE(mode,environment,node_id,tenant_id)` | PROPOSED shadow schema only |
| R04 migration state | `CompleteMigrationStateTests` | Is `already_applied` granted only after complete structural and marker validation? | Declared experimental DDL metadata and normalized DDL | No production migration registry change |

## Runtime invocation

```bash
python3 -I -S -B feasibility/run_checks.py \
  --repo-root <repo> --evidence-dir <private-dir> \
  --expected-head <candidate> --expected-tree <tree>
```

The runner imports only the A6 package, blocks production package imports,
requires a clean committed candidate, validates ownership and protected Git
objects, creates a private root, records actual `PRAGMA database_list`, runs
exactly 45 tests, and fails the enclosing exit on any mandatory post-check
failure.

## R1 execution and accounting notes

- Historical CP01 authorization count was **15**, storage 24, and
  isolation/ownership 6 (45 total). The earlier narrative count of 14 was
  inaccurate and is corrected here without rewriting historical evidence.
- Historical CP01 connection attestations did not cover every applicable
  connection. R1 routes fixture creation, reopen, concurrency, backup
  destination, restored verification, child-process and constraint opens
  through one common validated/attested boundary. Independent open-event
  records are reconciled with persisted attestations; path count is not used
  as connection count.
- The preliminary CP01 default-database metadata observation was distinct
  from authoritative execution observations. R1 adds a fail-closed entry gate
  and mandatory post-execution gate around the actual runner.
- The subprocess interruption experiment is not physical power-loss
  certification. Isolated runtime CPython 3.11.2 / SQLite 3.40.1 differs from
  the accepted production reference CPython 3.12.12 / SQLite 3.50.4.
- Authorization experiments do not prove production credential/session
  authentication or integrated coordinator equivalence. Production G01
  implementation and integration remain dependency-gated.
