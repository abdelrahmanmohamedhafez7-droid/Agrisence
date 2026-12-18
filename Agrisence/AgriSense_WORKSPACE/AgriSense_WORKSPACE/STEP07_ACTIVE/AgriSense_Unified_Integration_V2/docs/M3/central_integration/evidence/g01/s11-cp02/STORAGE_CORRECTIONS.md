# S11-CP02 — D01 type-preserving conservation, D02 actual maintenance exclusion

Both of Central's reproductions are now refusals/distinctions in the code, with 11
executed controls in `tests/g01/test_maintenance_exclusion.py`.

## D01 — `_logical_digest` reused the wrong serializer

Central's isolated result: `BLOB_TEXT_DIGEST_COLLISION=TRUE`, because
`json.dumps(..., default=str)` renders `b'x'` and the TEXT `"b'x'"` identically.

The coordinator **no longer has a serializer of its own**. `_logical_digest()` now
delegates to `services.g01.backup_adapter.canonical_digest`, the type-preserving
representation already implemented for the backup adapter: every value carries a
type tag (`int`/`real`/`text`/`blob`/`null`), rows are ordered by their canonical
encoding, and the database's `user_version` is part of the digest, so the schema and
version identity are covered as Central required. The journal schema moved to
`g01-migration-journal-v3` so a v2 journal cannot be compared against the new
representation.

Controls: BLOB vs its TEXT spelling differ; `1`, `1.0`, `'1'`, `b'1'`, `None` produce
five distinct digests; a `user_version` change changes the digest; the coordinator's
digest equals the backup adapter's digest for the same database (one serializer).

## D02 — momentary quiescence is not exclusion

Central: `_assert_quiescent()` acquired `BEGIN IMMEDIATE`, rolled it back and closed,
and a normal committed write followed immediately (`WRITE_AFTER_QUIESCENCE_CHECK=
ALLOWED`). A lock file that real operations never consult proves nothing.

The maintenance protocol is now bound to the **actual open boundaries**:

* `maintenance_lease` registers the owning pid per allocation;
* `maintenance_owner_of(path)` walks up to the nearest allocation under a live
  maintenance lock (the F03 ledger lives in a subdirectory, so the immediate parent is
  not enough);
* `assert_not_under_maintenance(path)` refuses every non-owner open;
* that predicate is called from `ManagedSqliteOpener.managed_connection` — the single
  funnel used by the application store, the G01 authority and the F02 registry — and
  from `iot.f03_schema.admit_owned`, the F03 ownership boundary.

So a normal write cannot slip past a maintenance admission merely because the
database looked idle a moment earlier; the maintenance owner keeps exactly the access
it needs to finish, and a **dead** holder (crashed process) is reclaimed rather than
wedging the allocation.

Withdrawal/closure is preserved: an interrupted migration whose recovery cannot verify
missing or corrupt snapshots writes the durable block, and the application boundary
(`allocation_provenance`) refuses to open that allocation at all.

Controls: write after a quiescence check refused; G01 identity enrollment refused for
the whole window and identical call succeeding afterwards; F03 `admit_owned` refused;
owner keeps access; dead holder does not block forever; migration and coordinated
backup/restore still work; blocked recovery leaves the authority closed.
