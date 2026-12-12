# Publication incident — a one-letter branch typo, and why nothing was lost

`PHASE_COMPLETED=false`, `CENTRAL_ENGINEERING_ACCEPTED=false`

Recorded because a reader comparing refs will see a divergent branch and could
reasonably conclude someone force-pushed over this checkpoint. That is not what happened.

## What a reader would see

```
refs/heads/arena/b7904c38-agrisence  ->  2abf60d   (this checkpoint)
refs/heads/arena/b7904c38-agrisense  ->  91ff1cf   (unrelated history, no common ancestor)
```

The two refs differ by **one letter**: `agrisence` vs `agrisense`.

## What happened

Pushes 1 and 2 of this packet used the correct ref `arena/b7904c38-agrisence`. The third
push command contained a typo — `arena/b7904c38-agrisense` — and was **rejected as a
non-fast-forward**. That rejection is the only reason nothing was damaged:

```
! [rejected]  HEAD -> arena/b7904c38-agrisense (fetch first)
```

Before diagnosing, I assumed a concurrent actor had moved the branch. That assumption was
wrong and was checked rather than acted on. `git ls-remote` showed the tip
`91ff1cf` is authored by the repository owner on **Dec 3**, exists under the misspelled
name, and shares **no common ancestor** with this line of work (`git merge-base` returns
nothing). It is a different workstream's branch that had always been there.

## Why nothing was lost

* The correct ref `arena/b7904c38-agrisence` still held `0ab962c` — pushes 1 and 2 intact.
* Push 3's commit `2abf60d` was never sent anywhere; it failed and stayed local.
* A force push, or "repairing" `agrisense` to match, would have **destroyed another
  workstream's branch**. Neither was done.

## Resolution

Re-pushed to the correct ref only, as a clean fast-forward:

```
0ab962c..2abf60d   HEAD -> arena/b7904c38-agrisence
```

`arena/b7904c38-agrisense` was **not** modified, restored or deleted, and
`git ls-remote` confirms it still reads `91ff1cf`.

## The rule this reinforces

The failure mode was not the typo. It was the first instinct — *treat the mismatch as an
obstacle to force past*. A rejected push is a question, not an interruption. The ref name
is part of the identity of the work; a push to a near-identical name is a push to someone
else's branch. Verify the ref, never force, and never "fix" a divergent ref you did not
create.
