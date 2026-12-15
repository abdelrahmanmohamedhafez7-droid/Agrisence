# CP04 WAL Snapshot Policy

**Checkpoint:** `P5_CP04_BACKUP_RESTORE_HISTORY_AND_AUDIT` (Directive 04 §12, P5-T10)
**Classification:** `PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_BACKUP_RESTORE_POLICY`
**Interface version:** `p5-cp04-interface/0.1.0`

## 1. Policy statements

- `WAL_BACKUP_POLICY = sqlite_online_backup_from_pinned_read_snapshot_no_checkpoint_forced`
- `SNAPSHOT_LINEARIZATION_POLICY = first_read_of_reader_transaction_committed_rows_before_included`

The backup uses the SQLite supported online backup API (`Connection.backup`)
taken from a **pinned read snapshot** on a dedicated reader connection. The
reader transaction's **first read** defines the snapshot linearization point:
rows committed **before** it are included; rows committed **after** it and
uncommitted transactions are NOT included. No checkpoint is forced solely to
avoid testing WAL behavior, and no uncontrolled copy of the live main DB file is
made.

## 2. Why the pinned snapshot (and not a plain file copy)

In WAL mode committed rows can live in the `-wal` sidecar until a checkpoint. A
plain read of the main database file (or an `immutable=1` read) misses those
committed rows — the control proves this directly
(`immutable_read_misses_wal_row = true`). The pinned-snapshot online backup sees
exactly the committed rows at the linearization point.

## 3. Demonstrated real WAL behavior (`control_wal_snapshot_linearization`)

The control does **not** mock WAL: it runs on a real WAL-mode subject and
records all of the following (`evidence/CP04/09_cp04_runner.json`):

| Property | Observed | Meaning |
|---|---|---|
| `journal_mode` | `wal` | real WAL subject |
| `committed_uncheckpointed_change_in_wal` | `true` | a committed row (`wal-user`) lives only in the `-wal` sidecar (autocheckpoint off, main file size unchanged) |
| `immutable_read_misses_wal_row` | `true` | an `immutable=1` main-file read does NOT see `wal-user` |
| `progress_hook_fired` | `true` | the backup's progress hook fires mid-copy; a competing writer commits `wal-during` **during** the backup and an uncommitted `BEGIN IMMEDIATE` transaction is held open and rolled back |
| `artifact_contains_only_pinned_committed_rows` | `true` | the artifact's `c02_user` set equals the 16 rows committed **before** the snapshot (`alice..zoe` + `wal-user`) |
| `artifact_excludes_after_during_uncommitted` | `true` | `wal-user` included; `wal-during` (committed during), `wal-after` (committed after), `wal-uncommitted` (never committed) all excluded |
| `source_keeps_committing_writers` | `true` | the source retains the later commits (`wal-during`, `wal-after`) and never saw `wal-uncommitted` |
| `source_unchanged_by_backup` | `true` | the backup did not modify the source |

## 4. Snapshot semantics under competing writes

The backup's snapshot is the transaction snapshot established at the reader's
first read. Writers that commit after that first read (`wal-during`, `wal-after`)
do not appear in the artifact, even though they are durable in the source. The
open uncommitted transaction (`wal-uncommitted`) is excluded because it never
committed. Because the manifest snapshot identity and the artifact bytes both
derive from the same pinned snapshot, they cannot disagree; a field-for-field
comparison (`snapshot_view(artifact) == snapshot`) is enforced and raises
`BackupIntegrityError` on any divergence.

## 5. Managed F02 subjects / lease boundary

A managed F02 sandbox provisioned under the accepted lease (`.f02-provision.json`
present) is **refused** at the backup boundary (`BackupSourceError`): live
backup of a managed sandbox is unsupported by the accepted source boundary and
would bypass an active lease or open a second participating writer. The control
`control_managed_f02_lease_boundary_respected` demonstrates the refusal and that
an **independent disposable copy** fixture validates against the accepted
`iot.f02_schema.validate_schema`. Recorded limitation, not a workaround.

## 6. Artifact normalization

After the online backup, the artifact is normalized to a self-contained
`journal_mode=DELETE` file (`sqlite_journal_mode` in the manifest) and any
`-wal`/`-shm` sidecars are removed, so the restored artifact is a single private
file with a verified SQLite header, integrity and clean foreign keys.

## 7. Non-claims

- Not a production scheduling/retention/RPO/RTO policy (A6-D09 owner-pending).
- Not production backup of any owner database; subjects are disposable `/tmp`
  fixtures only.
- Not a claim about durability beyond the SQLite online-backup semantics
  demonstrated here.
- No checkpoint is forced to hide WAL behavior; the WAL properties are exercised
  directly.
