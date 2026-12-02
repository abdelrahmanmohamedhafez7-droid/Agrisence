# A6-CP01 Isolated Feasibility Probes

Standard library only. No production application or storage imports. All
identities/resources/credentials are synthetic. Database files are created
only under a runner-created `0700` private temporary root and removed after
execution. No database or sidecar is committed.

## Layout

| Path | Purpose |
|---|---|
| `run_checks.py` | Authoritative isolated entry point with entry/post gates |
| `common/isolation.py` | Private root, containment, env, symlink/traversal, DB attestation, metadata-only observation |
| `common/ownership.py` | NUL-delimited complete Git ownership validation + real negative-control repos |
| `fixtures/legacy_schema.json` | DDL extracted from pinned source blobs (authoring time) |
| `fixtures/builders.py` | Nonempty synthetic legacy state and independent logical-record oracle |
| `storage/migration_experiment.py` | Isolated additive migration plans and invariants |
| `storage/interrupt_worker.py` | Deterministic pre-commit process-interruption helper |
| `authorization/model.py` | Isolated principal→resource decision boundary and denial reasons |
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
| C authorization | `AuthorizationFeasibilityTests` | Are server-trusted principal and client claims separated; are all 12 negative classes denied with no data/state effect? | F02 tenant/plot/node/credential/binding/grant/session model; A4 R12 limitation | `ISOLATED_AUTHORIZATION_FEASIBILITY`; no production auth strategy or certification |
| Isolation/ownership | `test_isolation_controls` | Do env, traversal, symlink, out-of-scope, sensitive artifacts, rename escapes fail closed? | A6 scope rules; real temporary Git repositories for controls | Does not replace Central review |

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
