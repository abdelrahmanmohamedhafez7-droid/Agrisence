# Independent artifact verification

**Verdict: 16 / 16 verified, 0 mismatches, 0 missing.**

## What was verified

`ARTIFACTS.md` lists 16 artifacts with repository-relative paths, byte sizes and SHA256
digests. Each entry was checked by reading the bytes **back out of the published commit**
(`git show fce3064c:<path>`) rather than from the worktree, comparing both the recorded size
and the recorded digest.

| check | result |
|---|---|
| entries in the inventory | 16 |
| resolvable at `fce3064c` | 16 |
| size matches | 16 |
| SHA256 matches | 16 |
| **mismatches** | **0** |

## Why this verdict is published separately

The verdict is committed *after* the artifacts it judges, at a later commit, so it cannot be
part of its own subject. `ARTIFACTS.md` and this file are excluded from the inventory by
construction.

## Two corrections this verification actually caught

Recording these because a verification that has never found anything has not been tested:

1. **Path identity was wrong.** The first inventory used paths relative to the
   `STEP07_ACTIVE` checkout instead of the repository root, so `git show <commit>:<path>`
   resolved nothing. An inventory whose paths do not resolve verifies nothing; it was
   regenerated with repository-relative paths rather than papered over.
2. **One digest described a superseded file.** The packet index was corrected after the first
   inventory was computed, so `03_SECTION10_PACKET.md` no longer matched its recorded digest
   (2226 recorded vs 2382 actual). The inventory was recomputed over the final bytes. The
   intermediate result was 15/16 — recorded here rather than silently overwritten.

## Bound

This verifies that the published artifacts are the bytes the inventory describes. It does not
verify their scientific content; that is what `01_CORRESPONDENCE.md` and the JUnit evidence
are for, and their claims are bounded there.
