# R5 causal control matrix

Every control ran through the **accepted launcher** with a **disposable**
assignment created for that run. No historical, owner or protected database was
ever referenced; the probes read only `AGRISENSE_DB_PATH` and its own directory.

`exit` is the enclosing process status returned by `a3_run.py` to its caller.

## The R4 false PASS, and its correction

| Control | Before correction | After correction |
| --- | --- | --- |
| assigned database deleted in a test body | `PASS`, child 0, **exit 0** | `ASSIGNED_DATABASE_REFUSED ['ASSIGNED_DB_ABSENT']`, **exit 5** |

The "before" row is `probes/pre-fix.delete.wrapper.log.txt` — a genuine
reproduction against a fresh disposable assignment, not a transcript of the R4
run. It recreates the R4 result exactly: gate-created size 0, wrapper `PASS`,
exit 0.

## Full matrix (after correction)

| # | Control | child | overall | **exit** | refusal |
| --- | --- | --- | --- | --- | --- |
| 1 | NORMAL_INITIALIZED_DATABASE | 0 | 0 | **0** | none — `PASS` |
| 2 | LEGITIMATE_DATABASE_WRITE | 0 | 0 | **0** | none — grows, `PASS` |
| 3 | ASSIGNED_DATABASE_REMOVED | 0 | 5 | **5** | `ASSIGNED_DB_ABSENT_PARENT` |
| 4 | ASSIGNED_DATABASE_REPLACED | 0 | 5 | **5** | `ASSIGNED_DB_INVALID_HEADER` |
| 5 | DELETE_AND_RECREATE_AT_SAME_PATH | 0 | 5 | **5** | `ASSIGNED_DB_PAGES_SHRANK` |
| 6 | ASSIGNED_DATABASE_TRUNCATED | 0 | 5 | **5** | `ASSIGNED_DB_EMPTY` |
| 7 | INVALID_DATABASE_CONTENT | 0 | 5 | **5** | `ASSIGNED_DB_UNREADABLE: DatabaseError` |
| 8 | SYMLINK substitution | 0 | 5 | **5** | `ASSIGNED_DB_SYMLINK` |
| 9 | HARDLINK substitution | 0 | 5 | **5** | `ASSIGNED_DB_UNREADABLE`, `ASSIGNED_DB_INODE_CHANGED` |

Rows 3–9 all have **child status 0** and produce a **nonzero enclosing exit**.
That is the requirement: a failing mandatory post-state is not rescued by a
successful pytest run. The 5 is `EXIT_POST_STATE`, produced by the parent, not
asserted by the child.

Row 7 is the same file under two readings: `store._connect()` in the attestation
reports `file is not a database`, and the identity inspector reports
`DatabaseError` from the immutable read-only connection. The refusal is attributed
to the database, not to a malformed record — attribution order was corrected
during this checkpoint for exactly that reason.

## Post-state and exit controls

| Control | child | overall | **exit** | reason |
| --- | --- | --- | --- | --- |
| MISSING_POST_STATE (child 3, writes none) | 3 | 3 | **3** | child failure propagated |
| INVALID_POST_STATE (child 0, malformed record) | 0 | 5 | **5** | `POST_STATE_INCOMPLETE` |
| CHILD_FAILURE_PROPAGATED (child 7) | 7 | 7 | **7** | child status preserved |

## Two workload classes, both certified

| Class | Path | Result |
| --- | --- | --- |
| pytest workload | `--mode pytest` | identity certified at `pytest_configure` and `pytest_sessionfinish` |
| non-pytest application workload | `--mode script` | launcher-synthesised record, 39 pages, 35 schema objects, `quick_check ok`, exit 0 |

A no-op script child that never creates its database is **refused**
(`ASSIGNED_DB_ABSENT_PARENT`), which is the correct reading: a run that leaves no
initialized database did not do the work it is being certified for.

## Controls that failed on first attempt, retained

Three controls did not behave as first written. Each is kept in the record because
the first result is evidence about the instrument, not noise to be tidied away.

1. **`invalid` reported `POST_STATE_ATTESTATION_INCOMPLETE`.** The identity
   refusal was evaluated *after* the attestation-shape check, so a corrupt
   database was mislabelled as a malformed record. Fixed by evaluating identity
   refusals first.

2. **`normal` regressed to `DB_IDENTITY_SIDECAR_CREATED`.** The guard's
   `sidecars()` helper returns the target *plus* its sidecars, so the database
   itself was counted as a sidecar. Separately, a live `-wal` is legitimate. The
   rule now tests abandonment (a dead journal), not presence, and never includes
   the target.

3. **`symlink` failed with child status 1.** The decoy database was outside the
   private acceptance root, so the pre-existing SQLite isolation audit hook
   refused the *test* before the post-state boundary was reached. Rewritten with a
   decoy created by plain file I/O outside the root, so the isolation layer has
   nothing to intercept and the post-state check is the authority under test. That
   first result stands as evidence that the isolation layer is still live.

## What these controls do not claim

No containment of a hostile process, and no database forensics. The probes are
in-process workload actions against their own disposable assignment. A deliberate
adversary with write access to the assignment directory is outside this scope and
was outside the scope Central set.
