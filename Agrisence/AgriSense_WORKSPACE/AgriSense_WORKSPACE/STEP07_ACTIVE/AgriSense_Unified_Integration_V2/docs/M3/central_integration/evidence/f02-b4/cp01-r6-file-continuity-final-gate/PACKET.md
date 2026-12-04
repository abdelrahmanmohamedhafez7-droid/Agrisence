# CP01-R6 — File continuity and the final B4 gate

**Entry:** `66c0c6f689c0990b33f8beee49c80ca5583234ce`, tree
`dfb8b6a7d21644c900155337d77a20cafac99cac`, parent
`6ead4299c3828dd4c67e838b957b6d6906ff2e94`, measured from authenticated Git
objects and equal to the actual remote head. Worktree clean at entry.

**Executed candidate:** `5eefb28e8e79cdedf6a807e0b985705389afa4fe`, tree
`fdaf4d4d5c8cd83254adc005e0cc89e71ac22d38`. The tree was written **before** the
commit and before any evidence was authored.

## F01 — page-count monotonicity is rejected, and why

Central's finding was correct and is reproduced here on the project's own runtime
rather than accepted on authority:

| | Central (3.46.1) | This checkpoint (3.50.4) |
| --- | --- | --- |
| INITIAL_PAGE_COUNT | 92 | 11 |
| AFTER DELETE + VACUUM | 2 | 2 |
| QUICK_CHECK | ok | ok |
| INODE | same file | **23043 → 23043** |

A `VACUUM` shrinks a file in place. A replacement may be equal or larger. Page
count is therefore **content evidence**, never identity evidence. The R5 rule is
removed and is not replaced by a size threshold.

The legitimate-shrink control confirms the practical consequence: a workload that
VACUUMs from **74 → 38 pages** on an untouched file now **PASSES**. Under R5 it
would have been refused as a replacement.

## F02 — actual retained object identity

```
parent                                    child (launcher)
  │
  ├─ spawn ──────────────────────────────► gate passes, creates DB
  │                                          publishes {run, assigned, dev, ino}
  │                                          blocks (bounded 30 s)
  ├─ observes creation
  ├─ open(O_RDONLY|O_NOFOLLOW) ──┐
  ├─ fstat → retained identity   │  ← held for the whole workload lifetime
  ├─ acknowledgement ────────────────────► child proceeds
  │                                          workload runs
  ├─ wait
  ├─ continuity verdict (fstat on the retained fd vs the current entry)
  ├─ content verdict (bound to the retained object)
  ├─ release, once, recorded
```

`os.fstat` on the **retained descriptor** describes the object the assignment
created. A path re-stat describes whatever the path holds now; the two are
compared, not conflated.

**Locking compatibility.** A read-only descriptor is not an SQLite connection and
acquires no lock. It cannot deadlock a writer, block a VACUUM, or influence
journal/WAL behaviour, and nothing the workload owns is closed — the descriptor
belongs to the parent process. Central's instruction not to conflate a file
descriptor with `flock` or an SQLite lock is honoured: no lock is taken.

**Why the handshake is required.** The gate creates the database *inside* the
child, so a parent that simply opened the path first would find nothing. The
rendezvous binds the actual run, assignment and `(dev, ino)`; a contradictory or
absent acknowledgement prevents execution on both sides. The child is reaped on
every path, including timeout.

## F03 — truly non-creating final attestation

`store._connect()` is no longer the certification authority. Final certification
reads through descriptors that cannot create anything:

- content header and size: `O_RDONLY|O_NOFOLLOW`, no create flag;
- structural read: `mode=ro&immutable=1`, which performs no journal recovery, no
  locking and no write-back;
- identity: `fstat` on the retained descriptor, which was opened before the
  workload ran.

`immutable=1` is used **only** after continuity has established that the path
still names the retained object, so it cannot present a stale view of a swapped
file. A live journal or WAL at session finish is legitimate and is not refused;
only an abandoned (dead) journal is treated as an inspection artefact. Nothing is
checkpointed, repaired or altered to obtain attestation.

The parent enforces the predicates independently: continuity, then the declared
attestation, then content. A child's own verdict is never accepted as authority,
and a child certifying a different object than the parent retained is refused with
`CHILD_CERTIFIED_A_DIFFERENT_OBJECT`.

## F05 — compatibility restored, and the reason it broke

R5 refused every script child that wrote its own post-state, because those children
carry no database-identity record. That was a genuine regression: it broke **17 of
121** accepted A3 controls.

The correct rule is that `db_identity` is **optional** but the parent's retained
handle is **mandatory**. A child therefore never self-certifies; absent an identity
record, continuity rests entirely on the descriptor the parent opened before the
workload and never closed.

| | controls | passed | failed |
| --- | --- | --- | --- |
| R5 entry (baseline) | 121 | 104 | **17** |
| R6 | 121 | **121** | **0** |

A second, separate defect was found while restoring this: **script mode never
performed post-gate database creation at all.** Only the pytest branch called
`create_assigned_database_after_gate`. Script mode therefore had no created object
to certify. It now performs the same creation, authorised through the authority's
own single-use restart token — the environment variable alone is not enough, and
must not be, as the first attempt proved (`CONTROLLED_RESTART_NOT_AUTHORISED`).

## Populations

Executed once, through the corrected authority, on the candidate identity above.

| Population | Tests | Failed | Errors | Skipped | handshake | continuity | fd leaked |
| --- | --- | --- | --- | --- | --- | --- | --- |
| b4 | **110** | 0 | 0 | 0 | acked | ok | no |
| b12/B2.3 | **288** | 0 | 0 | 0 | acked | ok | no |
| b3 neighbours | **146** | 0 | 0 | 0 | acked | ok | no |
| v04 (7 exact node ids) | **7** | 0 | 0 | 0 | acked | ok | no |

The nine-node `r3-controls` set is **not** run as a separate population: all nine
are already inside the 110-node b4 set, and re-running them would double count.

## Historical limitation

The R1–R5 path-identity attestation proved which path the store would use. It did
not prove the database at that path was still the workload's. R5's page-count rule
was an attempt to close that gap and was invalid. Both statements are recorded; no
historical acceptance is retroactively reopened, and every figure above is a fresh
R6 execution.

## Boundaries

`iot/f02_ingest.py` and `iot/f02_b23_executor.py` are untouched
(`8d42790c…`, `0e5c803f…`). No schema, scientific, calibration, F01 or downstream
change. The frozen A3 branch and PR #7 are unmodified.
