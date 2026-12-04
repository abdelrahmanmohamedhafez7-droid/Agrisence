# R6 finite causal controls

Every control ran through the corrected launcher on a **disposable Central-owned
assignment**. No historical, owner or protected database was referenced.

Replacement controls install **valid, quick_check-clean SQLite databases**, so a
refusal can only be causal to object identity — never to a corrupt header or
garbage bytes.

## The matrix

| # | Control | child | overall | **exit** | refusal |
| --- | --- | --- | --- | --- | --- |
| 1 | NORMAL_INITIALIZED_DATABASE | 0 | 0 | **0** | none |
| 2 | LEGITIMATE_DATABASE_WRITE | 0 | 0 | **0** | none |
| 3 | LEGITIMATE_PAGE_COUNT_SHRINK (74→38, VACUUM) | 0 | 0 | **0** | none |
| 4 | ASSIGNED_DATABASE_REMOVED | 0 | 5 | **5** | `ASSIGNED_DB_UNLINKED_DURING_WORKLOAD`, `…_ABSENT_AFTER_WORKLOAD` |
| 5 | VALID_DATABASE_REPLACEMENT | 0 | 5 | **5** | `ASSIGNED_DB_UNLINKED_DURING_WORKLOAD`, `…_REPLACED_AFTER_WORKLOAD` |
| 6 | DELETE_RECREATE_SMALLER_DATABASE | 0 | 5 | **5** | `…_REPLACED_AFTER_WORKLOAD` |
| 7 | DELETE_RECREATE_EQUAL_OR_LARGER_DATABASE | 0 | 5 | **5** | `…_REPLACED_AFTER_WORKLOAD` |
| 8 | TRUNCATED_DATABASE | 0 | 5 | **5** | `ASSIGNED_DB_EMPTY` |
| 9 | INVALID_DATABASE_CONTENT | 0 | 5 | **5** | `ASSIGNED_DB_UNREADABLE: DatabaseError` |
| 10 | SYMLINK_SUBSTITUTION | 0 | 5 | **5** | `…_SYMLINK_AFTER_WORKLOAD`, `…_REPLACED_AFTER_WORKLOAD` |
| 11 | HARDLINK_SUBSTITUTION | 0 | 5 | **5** | `…_REPLACED_AFTER_WORKLOAD` |
| 12 | MISSING_CONTINUITY_AUTHORITY | — | — | refused | `MISSING_CONTINUITY_AUTHORITY` |
| 13 | MISSING_POST_STATE | **3** | 3 | **3** | child failure propagated |
| 14 | INVALID_POST_STATE | **0** | 5 | **5** | `POST_STATE_INCOMPLETE` |
| 15 | CHILD_FAILURE_PROPAGATION | **7** | 7 | **7** | preserved |

Rows 4–11 all have **child status 0** and produce a **nonzero enclosing exit**.
The 5 is `EXIT_POST_STATE`, produced by the parent, not asserted by the child.

## Causal attribution — identity, not page count, not corruption

Controls 5/6/7 are the ones Central asked for: a **valid** database is installed at
the assigned path, and the refusal is `…_REPLACED_AFTER_WORKLOAD`. The refusal
survives whether the substitute is smaller (6) or larger (7) than the original,
which is exactly why page count cannot be the authority.

Control 3 is the counterweight: the file legitimately shrinks from 74 to 38 pages
by VACUUM and **passes**. A shrink is not a replacement.

Control 12 was exercised both directly and through the authority. Directly:

```
acquired            : False
error               : ASSIGNED_DB_ABSENT_AT_HANDSHAKE
continuity ok       : False
violations          : ['MISSING_CONTINUITY_AUTHORITY']
target still absent : True
```

The last line matters: the inspector refused the absence **and left the file
absent**. It did not create what it was inspecting — the original R5 defect.

## Missing post-state vs child failure — kept distinct

Central required that a child status of 3 or 7 is not evidence of a zero-exit child
being refused for a missing post-state. They are recorded separately:

- row 13: child exits **3**, writes no post-state → exit 3, attributed to the child.
- row 14: child exits **0**, writes a malformed post-state → exit **5**,
  `POST_STATE_INCOMPLETE`. This is the zero-exit refusal.
- row 15: child exits **7** → exit 7, preserved, not converted.

No claim is made that all negative controls had child status zero; the table gives
each child's actual status.

## Failures on first attempt, retained

Three controls did not behave as first written. Each first result is kept because
it is evidence about the instrument.

1. **`symlink` failed with child status 1** — the decoy database was outside the
   private acceptance root, so the pre-existing SQLite isolation audit hook refused
   the *test* before the post-state boundary was reached. That first result stands
   as proof the isolation layer is still live. Rewritten with a decoy authored by
   plain file I/O in the run tmpdir, so the post-state authority is what refuses.

2. **`symlink`/`hardlink` then failed as `ASSIGNMENT_CONTENT_UNEXPECTED`** — the
   decoy was placed inside the assignment directory, which must contain only the
   database and its sidecars. Moved to the run tmpdir.

3. **`_decoy()` raised `TypeError: backup() argument 'target' must be
   sqlite3.Connection`** — my mistaken use of the backup API. Rewritten to build the
   file in a temporary directory and move it.

A fourth first-attempt failure belongs to F05 rather than here: setting
`A3_CONTROLLED_RESTART` without the single-use token produced
`CONTROLLED_RESTART_NOT_AUTHORISED` with `token_present: False`. That is the guard
working; the token must be written by the owning process and must name the exact
database.

## Scope

No malicious-process containment and no database forensics. The probes are
in-process workload actions against their own disposable assignment.
