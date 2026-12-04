# Correction: the forbidden reference exists remotely

**This entry is additive. It does not rewrite the R4 record.**

## What R4 asserted, and why it was wrong

R4 stated:

> No reference was modified destructively, and the forbidden `agrisense` ref does
> not exist locally or remotely.

The second clause is **false**. It was derived from `git rev-parse --verify` on
local and remote-tracking refs. A missing local tracking reference does not
establish remote absence: the tracking ref is only created by a fetch that
mentions the ref, so its absence says nothing about the server.

## The actual authenticated remote observation

Queried directly with `git ls-remote --heads origin`:

```
91ff1cf386e38d273f0c7384ac6c4472c480eabb\trefs/heads/arena/b7904c38-agrisense
```

| Property | Value |
| --- | --- |
| Reference | `refs/heads/arena/b7904c38-agrisense` |
| Head | `91ff1cf386e38d273f0c7384ac6c4472c480eabb` |
| Present on the remote | **yes** |
| Modified by this checkpoint | **no** |

The containment identity is unchanged from the value Central fixed. The reference
was not deleted, rewritten, published to, merged, or otherwise touched.

## The guard, strengthened

The literal-reference guard is preserved. Its rule is now stated in terms that
cannot be satisfied by a local absence:

- Every absence claim must be backed by `git ls-remote` against the authenticated
  origin, never by a local or remote-tracking ref.
- The only publication target is `refs/heads/arena/b7904c38-agrisence`, matched as
  an exact literal string.
- `arena/b7904c38-agrisense` is forbidden and protected, and is not to be
  normalized, prefixed or inferred from the approved name.

## Verification in this checkpoint

`git ls-remote --heads origin` was run and all ten protected identities were
compared against their fixed values. Result: **10 of 10 identical**, including the
forbidden reference at `91ff1cf`. The protected set and the forbidden reference are
therefore both confirmed by authenticated remote observation, not by local state.

## Why this is recorded as a correction, not a retraction

The R4 conclusion that no reference was *modified* was correct: nothing was pushed
to it, and its head is the same commit Central had already recorded. What was wrong
was the *evidence* offered for absence, and the claim built on it. Recording the
distinction matters, because the same reasoning shortcut — "it is not in my local
refs, so it is not on the server" — would produce a false clean report in other
contexts too.
