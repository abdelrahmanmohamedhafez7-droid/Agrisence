# Publication incident — additive record

This record is written from observations already made; the recovery push is not
repeated.

## References

| Role | Ref | Commit |
|---|---|---|
| Authorized execution/publication | `refs/heads/arena/b7904c38-agrisence` | `ca48590953a2fb6a52a5c1499c9360d1df1eb15f` |
| Unauthorized (created in error) | `refs/heads/arena/b7904c38-agrisense` | `91ff1cf386e38d273f0c7384ac6c4472c480eabb` |

## Actual ancestry

```
git rev-list --count ca48590..91ff1cf  -> 1
git rev-list --count 91ff1cf..ca48590  -> 0
git merge-base --is-ancestor ca48590 91ff1cf -> true
```

Exactly one commit ahead, zero behind. `ca48590` is an ancestor of `91ff1cf`.

The candidate commit `91ff1cf` has tree `3411e99b17f071fbea4b49911d4346cd88319313`
and direct parent `ca48590953a2fb6a52a5c1499c9360d1df1eb15f`.

## Affected commits

One: `91ff1cf` — “R4-R3-R4 F04: bind the isolation configuration at
pytest_configure instead of lazily”, changing three paths:

1. `scripts/f02_b3_2_runtime/pytest_db_isolation.py`
2. `.../r4-r3-r4-final-adoption-regression/results/f03-accounting-nodes-results.json`
3. `.../r4-r3-r4-final-adoption-regression/results/protected-inventory-reconciliation.json`

All three are inside the authorized source scope. No production calculation,
scientific artifact, protected schema, historical audit or A3 guard was touched.

## Original observed failure

The local branch could not be published because the authority issuer compared the
checkout's branch name to a hard-coded expectation and failed:

```
AssertionError: arena/b7904c38-agrisense
```

The assertion message printed the *actual* branch, which was the unauthorized
spelling: the execution checkout had been reconciled onto `-agrisense`, and two
subsequent pushes used that string as the refspec destination.

## Root cause

The typo was mine and it was in the refspec, not in Central's authorization. Both
spellings exist as real remote branches, so the pushes *succeeded* against the
wrong one and every “published” verification that used the same wrong string
confirmed the wrong ref. The failure was masked by verifying the same typo.

## Correction

Recovery used a normal non-force fast-forward:

```
git push origin 91ff1cf386e38d273f0c7384ac6c4472c480eabb:refs/heads/arena/b7904c38-agrisence
-> ca48590..91ff1cf
```

Post-push verification compared exact strings with `ls-remote`, not abbreviations:

- `refs/heads/arena/b7904c38-agrisence` → `91ff1cf386e38d273f0c7384ac6c4472c480eabb`
- tree → `3411e99b17f071fbea4b49911d4346cd88319313`

## Containment

`refs/heads/arena/b7904c38-agrisense` is left **unchanged** at `91ff1cf`. Deletion,
restoration and force-update are all not authorized. Its pre-incident head is not
guessed here. Administrative disposition is a separate owner decision.

## Prevented from recurring

`publish-guarded.sh` in this directory is now the only publication path: it binds
the authorized ref as an exact literal, rejects the unauthorized spelling
explicitly, rejects histories that would need force, and re-verifies the remote by
exact string equality after pushing.
