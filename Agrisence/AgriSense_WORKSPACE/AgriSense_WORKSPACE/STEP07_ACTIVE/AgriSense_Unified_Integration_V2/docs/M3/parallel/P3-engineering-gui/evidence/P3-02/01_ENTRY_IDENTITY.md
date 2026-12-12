# P3-02 — Entry identity and verification

**Recorded:** 2026-12-12
**Checkpoint:** `P3-02_UX_AND_ARCHITECTURE`

## Repository

| Item | Value |
|---|---|
| Repository | `abdelrahmanmohamedhafez7-droid/Agrisence` |
| Remote URL | `https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git` |
| Local branch | `arena/596f9a6f-agrisence` |
| Worktree at entry | clean (`git status --porcelain` empty) |

## Entry identity (as authorized)

| Item | Authorized value | Observed value |
|---|---|---|
| Expected entry head | `0b8f9c17e5c90bed00f4ff51e4ec4d19bae105ce` | `0b8f9c17e5c90bed00f4ff51e4ec4d19bae105ce` |
| Expected entry tree | `a466ca7cf98862e4736a1e7d8bb75a59e74266a9` | `a466ca7cf98862e4736a1e7d8bb75a59e74266a9` |
| Expected entry parent | `a0e7e1724b1fc9335b2d8a74cf9fd5c296db11a9` | `a0e7e1724b1fc9335b2d8a74cf9fd5c296db11a9` |
| Immutable base | `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` | ancestor of entry (verified) |

Commands:

```
git fetch origin refs/heads/parallel/p3-engineering-gui:refs/remotes/origin/entry-verify
git rev-parse refs/remotes/origin/entry-verify        -> 0b8f9c17e5c90bed00f4ff51e4ec4d19bae105ce
git rev-parse refs/remotes/origin/entry-verify^{tree} -> a466ca7cf98862e4736a1e7d8bb75a59e74266a9
git rev-parse refs/remotes/origin/entry-verify^       -> a0e7e1724b1fc9335b2d8a74cf9fd5c296db11a9
git merge-base --is-ancestor ad0ee98… entry-verify   -> exit 0
git rev-list --count ad0ee98…..entry-verify          -> 7
```

The seven commits from the immutable base are:

```
0b8f9c17 docs(p3): record R1 gate results
a0e7e172 docs(p3): note R1 readback was recorded in a follow-up commit
23e7461c docs(p3): record R1 publication readback
4d8bfc85 docs(p3): correct discovery safety boundaries and recovery contract
2be24d27 P3-01 record later inventory observation
78ff42d6 P3-01 record publication readback
260abc8f P3-01 discovery and capability matrix
```

All are linear; there is no merge commit.

## Manifest verification

`HANDOFF_MANIFEST.json` at the entry contains 21 entries. Every entry was
recomputed from the published commit's blobs with `git cat-file` and SHA-256:

```
entries=21 mismatches=[]
self-excluded=True
```

## R1 validator at the entry

```
python3 docs/M3/parallel/P3-engineering-gui/evidence/P3-01-R1/validate_p3_01_r1.py
exit=0  ->  31/31 checks passed (this is the entry-time revision; the validator was
later extended with scope, completeness and negative-control checks and is
reported at 41/41 in 05_FOCUSED_VALIDATION.md)
```

## Remote inventory at the entry

`git ls-remote --heads origin` returned **30 heads**, including
`refs/heads/parallel/p3-engineering-gui` at the entry head; **0 tags**.
