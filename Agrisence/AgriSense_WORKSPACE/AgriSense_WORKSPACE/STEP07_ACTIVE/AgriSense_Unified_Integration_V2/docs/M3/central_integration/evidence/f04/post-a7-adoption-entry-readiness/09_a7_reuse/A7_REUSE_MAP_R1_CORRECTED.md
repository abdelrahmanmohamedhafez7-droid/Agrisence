# 01 — A7 reuse surface — CORRECTED in R1 (EP-01 contained a false mechanical claim)

## What EP-01 asserted, and why it was wrong

EP-01 stated:

> "The A7 tree is built on a lineage that **predates F02-C and F03** — against the current
> candidate it shows `iot/f02_ingest.py`, `iot/f02c_*.py`, `iot/f03_*.py` as **deleted** …
> **Consequence:** the accepted A7 tree cannot be merged or cherry-picked."

**That was a tree-comparison artifact, not a merge-base-aware diff.** The correct comparison
is against the merge base, and it reverses the conclusion.

## The corrected analysis

```
merge_base(HEAD, f0ec82ad) = d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d
commits in mb..f0ec82ad   = 359
paths changed in mb..f0ec82ad = 2621
```

Classifying each of those 2621 paths against the current HEAD:

| Class | Count |
|---|---|
| already identical at HEAD | 0 |
| new relative to HEAD (purely additive) | **2621** |
| conflicting (exists at HEAD with different bytes) | **0** |
| deleted in the A7 range | **0** |

**No protected F02/F03 source is touched by the A7 range at all.** Verified directly:

```
iot/f02_ingest.py         merge-base=ABSENT   f0ec82ad=ABSENT   HEAD=8d42790c
iot/f02c_read.py          merge-base=ABSENT   f0ec82ad=ABSENT   HEAD=bd49046c
iot/f03_schema.py         merge-base=ABSENT   f0ec82ad=ABSENT   HEAD=076f9773
iot/f03_domain.py         merge-base=ABSENT   f0ec82ad=ABSENT   HEAD=1a7dddba
iot/f02_b23_executor.py   merge-base=62863d5b f0ec82ad=62863d5b HEAD=0e5c803f   ← HEAD-only change
iot/f02_b23_validation.py merge-base=2b903ade f0ec82ad=2b903ade HEAD=2b903ade   ← identical everywhere
```

Those files are absent at `f0ec82ad` because they **did not exist yet in that lineage** — A7 never
modified or deleted them. `f02_b23_executor.py` differs at HEAD because **HEAD changed it**
(`62863d5b → 0e5c803f`), not because A7 did.

## Direct merge simulation (read-only, no worktree change)

```
git merge-tree --write-tree --name-only HEAD f0ec82ad
  -> tree f41ad2f52bdca73beb99a0c7612d59de66307324
  -> conflicts: NONE
```

The merged tree preserves every protected blob byte-for-byte:

```
iot/f02_ingest.py         head=8d42790c  merged=8d42790c  PRESERVED
iot/f02_b23_executor.py   head=0e5c803f  merged=0e5c803f  PRESERVED
iot/f02_b23_validation.py head=2b903ade  merged=2b903ade  PRESERVED
iot/f02c_read.py          head=bd49046c  merged=bd49046c  PRESERVED
iot/f03_schema.py         head=076f9773  merged=076f9773  PRESERVED
iot/f03_domain.py         head=1a7dddba  merged=1a7dddba  PRESERVED
```

## Therefore, stated precisely

* A **whole-branch merge of A7 into HEAD is mechanically clean and would not alter any protected
  F02/F03 blob.** It is nonetheless **PROHIBITED by Central**, and it was not performed.
* A **selective cherry-pick of individual A7 commits is mechanically possible in principle** and
  is **not** ruled out by tree differences alone. It is also **prohibited** for this assignment.
* Nothing was merged, cherry-picked, imported or re-executed. No A7 source is referenced by path
  from any candidate file.

The distinction Central asked for is exactly this: *tree difference ≠ mechanical impossibility.*
EP-01 conflated the two. This document supersedes the corresponding paragraph in
`09_a7_reuse/04_A7_IMMUTABLE_REUSE_MAP.md`, which is retained unmodified as the historical record
of what EP-01 claimed.

## Identity verification (unchanged, still valid)

| Object | Resolved | Value |
|---|---|---|
| A7_EXECUTABLE | commit | `f0ec82adf501d39b0ef71a9ae18cc9ab891f0599` |
| A7_EXECUTABLE_TREE | tree | `a70c5fcdc7b9a133c53dd600ea491933be159c1d` |
| A7_EVIDENCE_BOUNDARY | commit | `a7de8a763346bc906e33dbd91cdc93593130db1d` |
| A7_INVENTORY_COMMIT | commit | `3d0ff90f46d808c4d4ac63bef7b026ac203b7be7` |
| A7_CERTIFIED_HEAD | commit | `e6238be926f1ea35b73d4f76ea0bab2b3039a66e` |
| FINAL_RESULT_SHA256 | measured | `2c2353c2…4e3ce9` (blob `a496aa6e`, 135146 bytes) |

F01 pins still match HEAD exactly (`04_f01_pin_check.json`):
validator `2798037d…`, v3 schema `5d3e43e9…`, vectors `2574c4c2…`.

## Reuse classification (unchanged)

(a) host-only campaign machinery — patterns only, not product code;
(b) broker-derived principal propagation (`a7_identity_forward.c`) — **reusable mechanism**, the
    only path to demonstrating that a Mosquitto candidate authenticates the publisher rather than
    merely accepting the connection;
(c) trusted-context 17-stage rejection vocabulary — **reusable stage design**;
(d) F01 validation/vector reuse — **directly reusable**, digest-pinned, pins verified;
(e) synthetic registry / policy fixtures — **NOT authority**, must never substitute for F02;
(f) transport profile mechanisms (`supported_profile`, ACL preflight, receiver, client) — reusable;
(g) certification/publication infrastructure — **not reusable**, and its consumed authorization
    must never be re-used.
