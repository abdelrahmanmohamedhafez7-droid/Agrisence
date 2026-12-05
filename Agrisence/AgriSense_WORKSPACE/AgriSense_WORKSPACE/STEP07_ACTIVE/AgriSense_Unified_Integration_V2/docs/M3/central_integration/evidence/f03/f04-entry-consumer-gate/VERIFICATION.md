# Independent artifact verification

**Verdict: 17 / 17 verified, 0 mismatches, 0 missing.**

Each entry in `ARTIFACTS.md` was checked by reading the bytes back out of the published
commit `0b3c9bb5` (`git show 0b3c9bb5:<path>`), not from the worktree, comparing both the
recorded byte size and the recorded SHA256.

| check | result |
|---|---|
| entries in the inventory | 17 |
| resolvable at `0b3c9bb5` | 17 |
| size matches | 17 |
| SHA256 matches | 17 |
| **mismatches** | **0** |

## Why published separately

This verdict is committed after the artifacts it judges, so it cannot be part of its own
subject. `ARTIFACTS.md` and `VERIFICATION.md` are excluded from the inventory by construction,
so the manifest never contains its own digest.

## Historical note carried forward

In the previous checkpoint the first inventory used paths relative to the `STEP07_ACTIVE`
checkout rather than the repository root and failed to resolve at all (originally reported
16/16 against nothing), then one digest described a superseded file (15/16). Those findings
and their corrections are preserved as history in
`.../f03/integrated-lifecycle-reuse-gate/VERIFICATION.md` and are not rewritten. This
inventory uses repository-relative paths from the outset.

## Bound

This verifies that the published artifacts are the bytes the inventory describes. It does not
verify their scientific content; that is what `01_CORRESPONDENCE.md` and the JUnit evidence
are for, and their claims are bounded there.
