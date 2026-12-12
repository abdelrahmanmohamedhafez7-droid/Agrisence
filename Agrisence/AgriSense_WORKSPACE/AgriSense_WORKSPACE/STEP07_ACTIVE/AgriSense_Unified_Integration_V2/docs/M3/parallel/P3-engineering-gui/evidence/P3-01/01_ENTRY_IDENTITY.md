# P3-01 Entry Identity Record

Checkpoint `P3-01_DISCOVERY_AND_CAPABILITY_MATRIX`.
Recorded before any edit, from the live local checkout and from authenticated
`origin` reads. All commands were run in `/home/user/Agrisence`.

## 1. Authenticated repository identity

| Item | Observed value | Expected (assignment) | Match |
|---|---|---|---|
| Remote URL (`git remote -v`) | `https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git` | `https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git` | yes |
| Repository owner/name | `abdelrahmanmohamedhafez7-droid/Agrisence` | same | yes |
| Local branch | `arena/596f9a6f-agrisence` | Arena-generated branch (never published) | yes |
| Local HEAD | `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` | `EXPECTED_ENTRY_HEAD=ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` | yes |
| HEAD tree | `2857740bc8733b6db5336f855138c854a476c451` | `EXPECTED_BASE_TREE=2857740bc8733b6db5336f855138c854a476c451` | yes |
| HEAD parent | `a3ee12cd525292a9c8678ed53597bb0321155aba` | `EXPECTED_BASE_PARENT=a3ee12cd525292a9c8678ed53597bb0321155aba` | yes |
| Parent tree | `8266ead88135dbf63b3da55c2f2a125e250a373e` | not pinned | n/a |

## 2. Worktree status

* `git status --porcelain=v1` → **empty output** (no tracked modifications, no
  untracked files) at entry.
* `git ls-files` → **4,705 tracked paths**.
* The checkout is a **shallow** repository at entry
  (`git rev-parse --is-shallow-repository` → `true`); `.git/shallow` contained
  `ad0ee98…` and `d80f903…`, so `HEAD^` was initially unresolvable.
* Recovery action (non-destructive): `git fetch --deepen=1 origin` added the
  missing parent object. Afterwards `.git/shallow` contains only
  `a3ee12cd525292a9c8678ed53597bb0321155aba`; `HEAD^` resolves correctly.
  No history was rewritten, reset, or force-pushed.

## 3. Ancestry

`git merge-base --is-ancestor ad0ee98dfd76346f7e0e341b0558d8a023cf08d3 HEAD`
→ exit `0`. The working HEAD is a linear descendant of the pinned base.

## 4. Remote readback at entry

`git ls-remote --heads origin` returned **29 heads**. The designated target
resolved to the exact expected object:

```
ad0ee98dfd76346f7e0e341b0558d8a023cf08d3  refs/heads/parallel/p3-engineering-gui
```

## 5. Protected reference identities at entry

| Reference | Observed SHA | Expected | Match |
|---|---|---|---|
| `refs/heads/main` | `d80f903eb4d980c8e21d64447c31fc904f860a86` | `MAIN_EXPECTED=d80f903…` | yes |
| `refs/heads/arena/b7904c38-agrisence` | `d62fd8313f1ff9d566c381ac1e784a943cdc9d33` | `GENERAL_CENTRAL_LAST_OBSERVED=d62fd831…` | yes |
| `refs/heads/arena/ab4efc72-agrisence` (A4 final handoff) | `40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9` | `A4_FINAL_HANDOFF=40ed0c3f…` | yes |
| `refs/heads/arena/2992a1da-agrisence` (A7 certified final) | `e6238be926f1ea35b73d4f76ea0bab2b3039a66e` | `A7_CERTIFIED_FINAL=e6238be9…` | yes |

No tags exist on the remote (`git ls-remote --tags origin` → 0 lines).

## 6. Dependency objects fetched

| Object | Kind | Resolution |
|---|---|---|
| `a3ee12cd525292a9c8678ed53597bb0321155aba` | commit (base parent) | fetched by `--deepen=1` |
| `40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9` | commit (A4 final handoff) | fetched from `refs/heads/arena/ab4efc72-agrisence` |
| `884d0ad769297132d64eda3f93afd378e87b37f2` | commit (A4 tested candidate, parent of A4 final) | present locally as A4 parent |
| `e6238be926f1ea35b73d4f76ea0bab2b3039a66e` | commit (A7 certified final) | fetched from `refs/heads/arena/2992a1da-agrisence` |
| `f0ec82adf501d39b0ef71a9ae18cc9ab891f0599` | commit (A7 executable candidate) | not fetched; not consumed (no A7 re-execution) |
| `dd0b05dd8c8dafb9057603d67d5ed5d7bf791ae3` | blob (V4 plan) | already present at base |
| `fcd4ba2314a0c6f4c7cea2cb14d1d98d820bb1a3` | blob (hardware inventory V2) | already present at base |

## 7. Worktree hygiene during discovery

A private scratch directory `.p3scratch/` was created inside the checkout for
reading the A4 tree extracted from the immutable A4 commit. It is excluded from
Git tracking via `.git/info/exclude` (a local, untracked file) and is **not**
part of any commit. `git status --porcelain=v1` remained empty at every
post-setup checkpoint.
