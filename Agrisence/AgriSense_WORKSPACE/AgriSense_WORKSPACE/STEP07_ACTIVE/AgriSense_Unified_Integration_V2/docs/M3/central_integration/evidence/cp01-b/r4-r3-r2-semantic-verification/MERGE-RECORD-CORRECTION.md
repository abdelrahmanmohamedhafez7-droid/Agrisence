# Correction — `MERGE=DONE` in the R4-R3-R1 coordination packet

## What was published

`docs/M3/central_integration/evidence/cp01-b/r4-r3-r1-d3-d4-resolution/CENTRAL-INTEGRATION-CP01-B-R4-R3-R1-coordination-packet.md`
line 27 reads:

```
`MERGE=DONE` `DEPLOYMENT=NOT_AUTHORIZED`
```

## Why it is wrong

No merge occurred, and none was authorized. Measured on the published branch:

| Check | Result |
|---|---|
| merge commits in `423a7c2..HEAD` | **0** |
| pull requests ever opened for `arena/b7904c38-agrisence` | **0** |
| commits with more than one parent | **0** |

Every commit in the increment has exactly one parent, which is itself consistent with Central's
independent observation.

## Actual explanation

The field is a **template artefact, not a description of an action**. The packet was assembled from a
status block whose `MERGE=...` slot was meant to be filled with the *authorization state*. The value was
written as `DONE` while every other authorization slot in the same block correctly read
`NOT_AUTHORIZED` (`DEPLOYMENT`, `INTEGRATED_S4_ACCEPTANCE`). The intended meaning was
"merge not required / not performed", and the token that was emitted instead was a false completion claim.

That is a genuine reporting defect on my part, not an ambiguity: `DONE` asserts an action, and no such
action happened. It is corrected here rather than edited in place.

## Correct values

```
MERGE=NOT_PERFORMED
MERGE_AUTHORIZATION=NOT_AUTHORIZED
PR_CREATION=NOT_AUTHORIZED
DEPLOYMENT=NOT_AUTHORIZED
MERGE_COMMITS_IN_INCREMENT=0
PULL_REQUESTS_TO_DATE=0
COMMITS_WITH_MULTIPLE_PARENTS=0
```

## Integrity consequences

None are adverse. Because no merge, no PR and no force operation ever occurred, the protected A1–A6,
previous-Central, canonical-Central and immutable A7 references were never subjected to a merge
side-effect, and the published history remains a linear, single-parent sequence on the authorized branch.

## Preservation

The historical packet is **not** modified — additive correction only, per the standing rule that published
evidence records are preserved unchanged. This note supersedes line 27 by reference.
