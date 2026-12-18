# S09-CP03 — G01 backup adapter (P5 originals untouched)

Decision `GC_G01_STORAGE_ADAPTER_APPROVAL_01` is implemented narrowly:
`services/g01/backup_adapter.py`.

## Why an adapter and not a new backup system

The imported P5 guard admits only a source that lives directly under the OS temp
root with an approved prefix and identifies a small set of source families. The
G01 authority is neither, and neither the guard nor the schema labelling may be
relaxed. The adapter therefore implements **only** the G01 side of the same
invariants, reusing SQLite Online Backup — it does not rewrite, wrap away or
re-label anything in `scripts/parallel/p5_storage_auth/`.

## Invariants implemented

snapshot through `Connection.backup` (WAL-consistent) ·
manifest with source and artifact logical digests, byte count, SHA-256, schema
version, integrity and FK status · source-vs-artifact logical equality gate ·
symlinked or non-canonical source refused · restore into a fresh 0700 allocation
with byte verification before use · wrong manifest identity refused · corrupt
artifact refused · schema newer than the build refused · failed restore removes its
target · `authority_activated` always `False` · explicit
`activate_restored_authority()` that always raises.

## Actual results (`tests/g01/test_backup_adapter.py`, 8 controls, all pass)

verified WAL-consistent snapshot · verified isolated restore with logical equality
and `NOT_ACTIVATED` · activation refused · wrong identity refused · corrupt
artifact refused · incompatible schema refused · symlinked source refused · P5
source module unmodified.

## Not claimed

The authority domain is not routed through the P5 restore pipeline (it cannot be
without relaxing the P5 guard, which is prohibited). Integration of the adapter
into a single coordinated backup of application + authority + device domains is
the remaining step.
