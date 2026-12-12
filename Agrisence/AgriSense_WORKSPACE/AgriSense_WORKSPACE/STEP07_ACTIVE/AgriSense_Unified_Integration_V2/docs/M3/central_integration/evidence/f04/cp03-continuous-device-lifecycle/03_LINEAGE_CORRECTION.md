# F04 CP03 — Lineage Correction

**Why this file exists.** The first attempt at this checkpoint was built on the wrong base and
could not have been published. Disclosing it is cheaper than letting a reader discover the
salvage tag and wonder what it is.

---

## What went wrong

G0 concluded `CASE_C_WITH_SURVIVING_WORKTREE_CONTENT` and fetched the published entry
`a349807e` into the local repository — but the **local branch itself was never moved onto it**.
It remained at `a3d19838`, the branch base, which is an ancestor of the entry but does not
contain any CP02 work. CP02 existed only as untracked worktree content.

The G0/G1 commits were therefore made on `a3d19838`, producing a tree in which:

- the CP02 evidence directories, plugin source, build script and T controls were **absent from
  the tree** (present on disk, invisible to Git);
- the five F04 modules were committed as **new files** rather than as modifications of the
  published versions.

That branch could never fast-forward onto `refs/heads/arena/b7904c38-agrisence`: it and the
published entry share the ancestor `a3d19838` and then diverge.

## What was done about it

1. **Nothing discarded.** The four commits were tagged `cp03-salvage-f6c043fd` and a full diff
   was written to the recovery area before anything moved.
2. `git reset --soft a349807e` moved the branch pointer onto the published entry with the
   worktree untouched. HEAD then resolved to tree `4ac042a8`, the published tree, exactly.
3. The worktree already held the correct published CP02 content (G0 had verified this
   byte-for-byte), so the CP03 edits re-staged cleanly on top.
4. Two categories of accidental staging were removed:
   - **historical `.log` evidence** — restored to their published bytes. Those files are
     CP01-era evidence and must not be touched by CP03.
   - **recovery bundles** — unstaged; they are delivery artifacts, not repository content.
5. A stray blank line introduced into `iot/f04_transport.py` while reverting an abandoned
   approach was removed by restoring the published file. `f04_transport.py` ends up **unchanged**
   by CP03.
6. The commit was made with parent `a349807e` — verified — and the whole population re-run on
   that lineage.

## Result

| | Value |
|---|---|
| Commit parent | `a349807e1f85bc34b624d0bf5b34d6dfa5cd2010` — the published entry |
| Changed files vs entry | **10** (5 modules, 4 evidence docs, 1 JUnit) |
| Historical logs | unmodified |
| Re-verified populations | 153 + 63 + 225 + 382 + 53 = **876**, 0 failures, 0 skips |
| Default repository database | absent |
| Surviving broker processes | none |

## The generalisable lesson

A recovery procedure that *fetches* the entry but does not *move the branch onto it* leaves the
work on a lineage that cannot be published. `git merge-base --is-ancestor <entry> HEAD` is the
one command that catches it, and it was not run until after the commits existed. It is run now.
