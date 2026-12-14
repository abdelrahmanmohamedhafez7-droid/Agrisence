# CP03 Central Adoption Proposal (source-pinned; UNAPPLIED)

**Checkpoint:** `P5_CP03_STORAGE_AND_MIGRATIONS`
**Classification:** `PROPOSED_BOUNDED_CANDIDATE` — **proposal only, nothing applied**
**Tested executable:** `9a3574907d6f5fbda2b65970f023cbfa4ec754b6` (tree `95f3f059d37357d9da7cc6c2de8ebb1f422481c1`)
**Proposal ticket:** `P5-ADOPT-03` (unapplied; requires owner + Central decision)

Per Directive 03 §20, no shared file is modified. This document is the
source-pinned proposal for any future adoption of the CP03 candidate storage
delta; it is **not** a production migration and **not** an approved schema.

## 1. Actual source schema (pinned)

| Source | Blob | Role |
|---|---|---|
| `services/persistence.py` | `18cba2a37597fe061242392793b1277768287f76` | GreenhouseStore, `PRAGMA user_version ≤ 2` |
| `iot/f02_database.py` | `8b72f6ee983b6c0a7baaf34632127228e80717f3` | F02 provisioning/quarantine |
| `iot/f02_schema.py` | `6cc8bef382b91b583f295f1449488cb0dea3a45c` | F02 exact v1 schema + validator |
| `iot/f02_managed_database.py` | `332447ef5b4af022474c04e4da261301982efcda` | F02 managed DB |
| `iot/f02_registry_extension.py` | `2aa19f6342e7fbb3b153567facf6a6ac8fa869ea` | `registry_extension/1` |
| `iot/f02_sessions.py` | `bcead1bf72989914e2ec3cb73ac03e0d02223b6f` | F02 sessions |
| `iot/f02_b23_validation.py` | `2b903ade4d8c38eb22248600f7573d428f75543c` | `b23_boundary/1` |
| `iot/f02c_schema.py` | `aa5e130f…` | F02-C schema |
| `iot/f02c_repository.py` | `f180e993…` | F02-C repository |
| `iot/f03_schema.py` | `076f9773…` | F03 ledger v9 schema + validator |
| `iot/f03_contracts.py` | `SCHEMA_VERSION=9` | F03 version authority |
| A6 acceptance | `400b2919…`, handoff `0b811b56…`, packet `738de8a2…` | accepted feasibility artifacts |

## 2. Proposed candidate delta (per family)

The CP03 candidate is **namespaced** (`c03_*`). The minimal shared-adoption
delta that would be required if adopted later is:

1. **GreenhouseStore** — legacy `light_samples` (unscoped, PK
   `(kind,timestamp_utc)`) → scoped `(kind, timestamp_utc, farm, plot)` with
   empty-scope defaults for legacy rows; additive `vent_legacy_reconciliation`
   ledger for blocked non-terminal legacy operations; version stamp `0/1 → 2`.
   Requires a `services/persistence.py` migration hook (currently absent).
2. **F02** — additive `c03_schema_meta` marker + immutable triggers, scoped
   views `c03_iot_node_scope` / `c03_iot_plot_scope`. Source tables untouched.
   Requires a `iot/f02_database.py` migration hook.
3. **F03** — additive `c03_schema_meta` marker + `c03_f03_ledger_scope` view.
   Requires a `iot/f03_schema.py` migration hook.
4. **CP02 candidate fixture** — rebuild `c02_membership` adding the composite
   crop FK, plus five `c03_c02_*` scope/unique indexes. Lane-local only.

## 3. Required shared paths (if adopted — NOT applied here)

- `services/persistence.py` — GreenhouseStore versioned migration entry point.
- `iot/f02_database.py` — F02 additive namespace migration.
- `iot/f03_schema.py` — F03 additive namespace migration.
- No shared path is touched by CP03; the above is a description of future work,
  not a patch. No new shared-migration framework is proposed.

## 4. Data mapping and migration order

1. Identify source family/version; refuse unknown/future/incompatible before any
   write.
2. Validate exact source shape with the accepted validators (unchanged).
3. Single-transaction migration: additive objects/marker, legacy projection
   (light_samples), reconciliation ledger (greenhouse), membership rebuild
   (cp02), index/trigger/view creation.
4. Verify conservation (schema/version identity, inventory, counts, canonical
   digests, FK/integrity), fail-closed; rollback on any failure.
5. Commit; idempotent repeat returns `already_applied`.

Ordering is per-database independent; no cross-database transaction is
proposed (A6-G14 cross-domain coordination remains an owner decision).

## 5. Preconditions

- `PRAGMA foreign_keys=ON` (enforced precondition).
- Explicit UTC `applied_at_utc`.
- Source schema matches the pinned accepted shape (greenhouse `user_version ≤ 2`;
  F02 exact v1 + validated extensions; F03 v9; CP02 corrected fixture).
- No dangling foreign keys (`foreign_key_check` clean).

## 6. Version compatibility

| Family | Accept | Refuse (before write) |
|---|---|---|
| greenhouse_store | `user_version` 0/1/2 | `> 2` (future), unknown shape |
| f02_iot | `f02_iot/1`, `user_version=2`, validated extensions | marker version ≠ 1, shape drift, invalid extension |
| f03_command_ledger | `f03_command_ledger/9` | version ≠ 9, shape drift |
| cp02_candidate_fixture | corrected fixture | unknown shape |

## 7. Backup prerequisites (CP04 scope, owner decision)

This proposal does **not** define a backup/RPO/RTO policy (A6-D09, A6-G13).
Before any production adoption, a WAL-consistent backup and restore policy must
be approved and CP04 must verify backup/restore and further historical audit
controls. P5-T10 remains primarily CP04 scope.

## 8. Failure behavior, rollback and safe forward repair

- Fail-closed; no destructive repair; no silent fixup.
- Rollback on any fault/constraint/conservation failure (single transaction).
- **Safe forward repair:** legacy non-terminal operations that cannot be
  advanced automatically are recorded in `vent_legacy_reconciliation` with a
  reason and preserved status (blocked pending explicit reconciliation), never
  silently rewritten. Explicit reconciliation is an owner decision.

## 9. Trust-history preservation

Immutable audit rows, record histories, revocation/status state, immutable
domain events and provenance are preserved digest-for-digest (see
`CP03_DATA_CONSERVATION.md` §5). Adoption must not rewrite or resurrect any
authority or history.

## 10. API / P2 compatibility implications

- No P2 route (`D-G01-*`) is implemented; `P2_DISCREPANCY_REGISTER.md`
  discrepancies remain (roles P2-D-04, session/user identity P2-D-05/06, crop
  session P2-D-08, error envelope P2-D-10, USER-scope P2-D-11).
- The CP03 candidate is internal/lane-local; it does not promote any P2 mock
  contract or the P2 error envelope.
- IR-03 (proposed G01 HTTP surface) remains draft-only.

## 11. P6 / P7 / G02 dependencies

Storage adoption is a prerequisite for any shared API that persists G01 data.
P6/P7/G02 consumers may import the leaf vocabulary only for review
(`INTERFACE_REGISTER.md` IR-06/IR-07); no consumer may treat CP03 as an
implemented authority.

## 12. Remaining production decisions (owner/Central — pending)

- `A6_INT_01` remains `OPEN_BLOCKING_APPLICABLE_REUSE` (not closed);
  `B23_SPECIFIC_NEGATIVE_CAUSE` remains `NOT_ESTABLISHED` (kept distinct).
- Storage consolidation of the coexisting SQLite authorities (A6-G16/G14).
- Migration/rollback maintenance policy (A6-D10, A6-G12).
- Backup/RPO/RTO (A6-D09, A6-G13 — CP04).
- Human identity/membership/role model (A6-G01/G02/G03) and ownership records
  (A6-G04/G05).

## 13. Explicit non-application

No shared path is patched. This proposal is unapplied; adopting any part
requires the owner + General Central decision and its own authorised
checkpoint/evidence. CP03 claims no production migration, no Central approval,
no G01 integrated acceptance.
