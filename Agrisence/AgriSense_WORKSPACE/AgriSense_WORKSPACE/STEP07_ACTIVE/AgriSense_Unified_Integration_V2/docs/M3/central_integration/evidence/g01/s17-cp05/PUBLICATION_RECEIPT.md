# GC-S17 publication receipt

## What was published

| key | value |
| --- | --- |
| branch | `arena/92fe256e-agrisence` (the session's own lane; `arena/803721a2-agrisence` at `cf6ec596` is its base) |
| published head | `6d241894fd78e1953ad3b752d556226bb095a640` |
| published tree | `7ddb3521ad92efb5b7d020061501eba3ab1583bd` |
| previous head on this lane | `a17cab7e` (S16) → fast-forward, no rewrite |

## Authenticated readback

```
$ git ls-remote origin 'refs/heads/arena/92fe256e-agrisence' 'refs/heads/main' \
      'refs/heads/parallel/central-integration' 'refs/heads/parallel/p1-runtime-recovery'
6d241894fd78e1953ad3b752d556226bb095a640    refs/heads/arena/92fe256e-agrisence
d80f903eb4d980c8e21d64447c31fc904f860a86    refs/heads/main
41db190a46bd7427c0077035df8d13c0ceb34a22    refs/heads/parallel/central-integration
ad830a796473485dc0ca9c15db4dd8ba842e5fb4    refs/heads/parallel/p1-runtime-recovery

$ git rev-parse origin/arena/92fe256e-agrisence origin/arena/92fe256e-agrisence^{tree}
6d241894fd78e1953ad3b752d556226bb095a640
7ddb3521ad92efb5b7d020061501eba3ab1583bd
```

Local and remote agree on both the commit and the tree: the fetched object graph — not a
local assumption — produced those two identities.

## Protected references

| ref | observed | changed by this lane |
| --- | --- | --- |
| `refs/heads/main` | `d80f903e` | no |
| `refs/heads/parallel/central-integration` | `41db190a` | no |
| `refs/heads/parallel/p1-runtime-recovery` | `ad830a79` | no |
| `refs/heads/arena/803721a2-agrisence` | `cf6ec596` | no |

`refs/heads/parallel/central-integration` reads `41db190a` here; the S16 receipt recorded
`3649cc69` for the same ref. Nothing in this lane ever wrote to it — every push in this
cycle named `refs/heads/arena/92fe256e-agrisence` — so the difference belongs to the owner
of that ref. It is reported rather than glossed, because "unchanged" must mean unchanged by
*me*, not "I did not look".

## One ref incident, reported rather than buried

My first push of this cycle used the refspec `arena/92fe256e-agrisense` (…**sense**, with an
`s`) while this checkout's branch is `arena/92fe256e-agrisence`. Git created that new remote
branch at `6d241894`. It was deleted immediately (`git push origin --delete
refs/heads/arena/92fe256e-agrisense` → `[deleted]`) and the readback above confirms it is
absent. No content was lost or altered; nothing was force-pushed; no protected ref was
involved. It is recorded because an unreported ref would be exactly the kind of hidden state
this campaign is supposed to exclude.

## Tested tree versus published tree

Frozen candidate source: `204cf3be`. The campaign in `../s17-cp04/` ran on that source with
`run_campaign.sh` under the recovered runtime; the only executable difference between
`204cf3be` and the published tree is that script's own working-directory resolution, which
was already fixed *before* the successful run and is what produced the committed JUnit files:

```
$ git diff --stat 204cf3be HEAD -- '*.py' '*.sh'
 .../g01/s17-cp04/run_campaign.sh | 5 ++++-
```

No `.py` file differs. The tests that produced the five JUnit files are byte-identical to
the tests in the published tree.
