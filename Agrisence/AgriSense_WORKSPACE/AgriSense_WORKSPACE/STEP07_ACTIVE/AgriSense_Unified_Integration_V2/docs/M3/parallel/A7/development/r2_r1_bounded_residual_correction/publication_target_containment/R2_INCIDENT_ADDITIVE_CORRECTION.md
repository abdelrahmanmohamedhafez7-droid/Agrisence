# Publication-target containment — additive correction to the R2 incident note

Status: `CONTAINMENT_RECORDED / STRAY_REF_UNCHANGED / DELETION_NOT_AUTHORIZED`.

This is an **additive** correction. It does not modify, replace or re-interpret
`development/r2_end_to_end_residual_policy/R2_PUBLICATION_INCIDENT.md`, which stays exactly as
published.

## 1. What the earlier note got wrong

The earlier note said both tips were identical at the time of writing. That was true only for the
moment of the corrective push. It is **outdated** as a description of the current remote state:
after the subsequent evidence-publication commit, the approved ref moved ahead and the stray ref
did not follow. Central is correct that the two tips are no longer identical.

## 2. Verified remote identities at entry to this assignment

Measured with `git ls-remote` against the authenticated origin
`https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git`:

```
APPROVED_REF        refs/heads/arena/2992a1da-agrisence
APPROVED_REF_HEAD   ec40f678f59d83355daeaeedef7867e540249a71     (matches Central exactly)

STRAY_REF           refs/heads/arena/2992a1da-agrisense
STRAY_REF_HEAD      1cabc3467dbad731953261027defbb72712413ab     (matches Central exactly)
```

Spelling distinction, restated because it is the whole incident:

| ref | suffix | status |
|---|---|---|
| `arena/2992a1da-agrisence` | **agrisence** | approved execution **and** publication branch |
| `arena/2992a1da-agrisense` | **agrisense** | unauthorized stray created by a misspelled push |

`1cabc34` is the direct **parent** of `ec40f67`, so the stray ref contains no commit that is not
already in the approved ancestry. Confirmed by ancestry test rather than by reading the note:

```
git merge-base --is-ancestor 1cabc34 ec40f67   -> true (parent)
git rev-list --count 1cabc34..ec40f67          -> 1
git rev-list --count ec40f67..1cabc34          -> 0
```

## 3. Containment actions actually taken

* No write, push, rename, force-update or delete was issued against the stray ref.
* No broad branch cleanup was performed.
* Every publication in this assignment targets the literal string
  `refs/heads/arena/2992a1da-agrisence` and is preceded by the identity checks in section 4.

```
STRAY_REFERENCE_DELETION=NOT_AUTHORIZED_NOT_PERFORMED
STRAY_REFERENCE_WRITES=NOT_AUTHORIZED_NOT_PERFORMED
```

The deletion remains an owner-authorized conditional operation outside this assignment.

## 4. Publication gate used for every push in this assignment

Each publication is refused unless all of the following hold. The actual measured values are
recorded in `publication_gate.json` next to this note.

1. repository root is the private continuation checkout;
2. `origin` fetch/push URL equals the expected origin;
3. symbolic branch is literally `arena/2992a1da-agrisence`;
4. destination ref is literally `refs/heads/arena/2992a1da-agrisence`;
5. the expected approved remote HEAD equals the measured approved remote HEAD;
6. `HEAD` descends from that remote HEAD (fast-forward, non-force);
7. every changed path is inside the A7 write scope;
8. the stray ref still equals its recorded value.

Post-push, the returned SHA is reconciled against the intended `HEAD`, and the stray ref is
re-measured to prove this assignment did not mutate it.
