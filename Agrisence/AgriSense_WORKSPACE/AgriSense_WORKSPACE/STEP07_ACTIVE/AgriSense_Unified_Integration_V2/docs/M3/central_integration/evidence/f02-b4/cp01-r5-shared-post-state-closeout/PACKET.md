# CP01-R5 — Shared post-state integrity and B4 closeout

**Entry:** `30b26252355baa5bc1670fae3148acb69c3255e9`, tree
`31c135bdd12f1e65faeeb8a9eb77c5e3d981ddfe`, parent
`938cbf84183160336fe46e9c97157e1f4c44112e`, measured from authenticated Git
objects and equal to the actual remote head. Worktree clean at entry.

**Executed candidate:** `3bb5c9f047732270b78500185eed8ce4a8dba877`, tree
`a8b5be345a90eca92f57e2937961233b34f3fd5d`. The tree was written **before** the
commit and before any evidence was authored, so the executed candidate is
identified by content, not reconstructed afterwards.

## Verdict

| Requirement | Result |
| --- | --- |
| Shared post-state defect | **CORRECTED** — non-creating identity authority |
| Causal refusals | **9 of 9 refused**, each with the right attribution |
| Normal and legitimate-write controls | **PASS**, exit 0 |
| Shared-tooling regression | **PASS** — 9 node ids, plus script and server paths |
| B4 / B12-B23 / B3 / V04 populations | **110 / 288 / 146 / 7**, zero failures |
| Runtime qualification | **123 entries, `75d305cf…`, pre == post** |
| Protected references | **10 of 10 identical** |
| Incident residue | **151552 bytes, `c03dbcc3…`, 13 tables, 0 rows** |

## The defect, precisely

`attest_application()` took its connection through `store._connect()`. Opening a
SQLite file creates it if absent. `validate_post_state()` required only that
`state.sqlite3` appeared in the assignment inventory. So a child that deleted its
assigned database was certified by a file the *certification itself* recreated.

R4 measured this at inode 1067234: gate-created size 0 → child saw 151552 →
after post-state, size 0 again. `PASS`, exit 0.

## The correction

Identity, not existence:

- **Non-creating inspection.** `O_RDONLY | O_NOFOLLOW`, no create flag, no
  `sqlite3.connect` on a normal path. A missing target stays missing.
- **Content validation without side effects.** `file:…?mode=ro&immutable=1`
  performs no journal recovery, takes no lock and never writes back. It yields
  `quick_check`, `page_count`, and schema object count.
- **Ordering.** `attest_application()` refuses an absent target *before* importing
  the application, so the import can no longer conceal the failure by creating the
  file.
- **Continuity with a real handle.** The startup identity is captured at
  `pytest_configure`, before any test body runs; the final identity comes from
  `fstat` on the retained descriptor, not from a path re-stat.
- **Page-count shrink is a refusal.** See below.
- **Parent independence.** `_parent_identify()` re-derives the identity and
  compares it; the child's verdict is never trusted.
- **Attribution.** Database refusals are reported before attestation-shape errors,
  so a deleted database is never mislabelled as a malformed record.

## The inode finding Central predicted

Central's requirement that a numeric `(device, inode)` comparison is insufficient
was confirmed empirically, not accepted on authority.

`test_c_delete_recreate` unlinks the assigned database and creates a fresh one at
the same path. The kernel returned **the same inode**:

| | inode | pages | size |
| --- | --- | --- | --- |
| startup | 1067323 | 37 | 151552 |
| final | 1067323 | 2 | 8192 |

`inode_changed` was `False`. Pure inode continuity would have certified this run.
The control is refused by `ASSIGNED_DB_PAGES_SHRANK` instead: successfully
committed pages are only ever appended, so a certified database can never be
smaller than the one the workload started from. A retained descriptor (or an
`flock`) was not available here because the workload and the certifier are the same
process at different times, and holding a descriptor open across a pytest session
would alter SQLite's locking behaviour — which Central forbade. Page-count
monotonicity is the reviewed equivalent that satisfies both constraints.

## What is deliberately not refused

- **Growth.** A writing workload adds pages; `normal-write` grows and passes.
- **A live journal or WAL.** A workload may legitimately hold one at session
  finish. Only an *abandoned* (dead) journal counts as an inspection artefact.
- **A gate-created file that a non-application control never initialized.** The
  `require_initialized` policy keeps this distinct from a destroyed database,
  rather than collapsing both into one refusal.

## Historical limitation, recorded

The R1–R4 path-identity attestation proved which path the store would use. It did
not prove the database at that path was still the workload's. Every earlier
acceptance that relied on post-state attestation alone carries that limitation.
This is a limitation of the instrument, not a re-opening of those results: the
populations were re-executed here and reproduce exactly.

## Boundaries

`iot/f02_ingest.py` and `iot/f02_b23_executor.py` are untouched by this checkpoint.
No schema, scientific, F01 or downstream change. The frozen A3 branch is unmodified.
