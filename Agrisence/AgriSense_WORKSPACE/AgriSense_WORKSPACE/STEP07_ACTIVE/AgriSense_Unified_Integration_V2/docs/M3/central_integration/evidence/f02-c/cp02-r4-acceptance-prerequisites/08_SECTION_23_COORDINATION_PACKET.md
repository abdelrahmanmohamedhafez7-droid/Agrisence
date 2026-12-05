# SECTION 23 — Coordination packet · F02-C CP02-R4 + F03 CP01

Every value below was measured in this checkpoint on the qualified runtime. Nothing
accepted earlier is re-presented as newly executed.

```text
CHECKPOINT=F02_C_CP02_R4_ACCEPTANCE_PREREQUISITES + F03_CP01_COMMAND_LEDGER_DESIGN

ENTRY_HEAD=d434a1328521425a8d2be0de4591e35424f041f9
ENTRY_TREE=91f247621da9ec7ab10feadc6e16acf87964bba0
ACTUAL_REMOTE_ENTRY_HEAD=d434a1328521425a8d2be0de4591e35424f041f9
ENTRY_PARENT=eda2c847453f9ea821cffc5b0b5a97356b59b7c7

PUBLICATION_1_HEAD=b4b54f38e432ecb69f554bcdbc6debd0abb79c8e
PUBLICATION_1_TREE=78f26c36db4cd1862971b5578734562c9f984030
PUBLICATION_1_SCOPE=F02C_EXECUTABLE (22 paths)

PUBLICATION_2_HEAD=be1a2be004acbf92b0234e562f3e6480fe52d0ff
PUBLICATION_2_TREE=1be6cd2450167ce7a264bcfd2e9c9a54d4a6a329
PUBLICATION_2_SCOPE=F03_DESIGN (10 paths)

PUBLISHED_HEAD=be1a2be004acbf92b0234e562f3e6480fe52d0ff
PUBLISHED_TREE=1be6cd2450167ce7a264bcfd2e9c9a54d4a6a329
PUBLICATION_MECHANISM=EXISTING_GUARD_EXTENDED (single literal destination)
POST_PUBLICATION_VERIFICATION=REMOTE_HEAD_EQUALS_CANDIDATE
```

### On `PUBLISHED_HEAD` and this packet's own commit

`PUBLISHED_HEAD` above is the head reached by the two substantive commits -- the last
tree this packet *describes*. The commit that adds the packet text necessarily comes after
it, so `PUBLISHED_HEAD` can never equal the branch head at the moment you read this. That
is a self-reference, not a discrepancy, and the same thing happened to the R3 packet
(stated `b8002c23`, later superseded by `d434a132`, recorded additively in
`02_A05_RECONCILIATION.md` rather than by rewriting it).

The authoritative check is therefore not the literal above but a measurement:

```text
git ls-remote origin refs/heads/arena/b7904c38-agrisence
git log --format='%H %s' -4
```

Three commits follow `d434a132`, in this order, and all three are authorized:

```text
1  F02-C CP02-R4: executable acceptance prerequisites (A01-A04) + A05 reconciliation
2  F03 CP01: command ledger design (design only, 0 executable changes)
3  F02-C CP02-R4: section 23 coordination packet      <-- + this clarification commit
```

`PUBLICATION_1_HEAD` and `PUBLICATION_2_HEAD` remain exactly true and are unaffected --
they are the substantive content, and neither is rewritten by anything that follows.

## Commits — published separately, as instructed

```text
F02C_EXECUTABLE_AND_F03_DESIGN_ARE_SEPARATE_COMMITS=YES
F02C_EXECUTABLE_COMMITS=1
F03_DESIGN_COMMITS=1
MIXED_GROUP_COMMITS=0
```

The separation is enforced structurally, not by care. The extended guard classifies every
path of every candidate commit into `F02C_EXECUTABLE` or `F03_DESIGN` and **refuses** a
commit that spans both.

```text
GUARD_GROUP_CHECK_ACCEPTED=b4b54f38:F02C_EXECUTABLE:22_paths
GUARD_GROUP_CHECK_ACCEPTED=be1a2be0:F03_DESIGN:10_paths
GUARD_MIXED_COMMIT_CONTROL=REFUSED_EXIT_1
```

The mixing control was **not vacuous**. Two earlier attempts produced empty commits (the
staged blob already matched the parent) and were therefore refused for the wrong reason —
`changes nothing` rather than `MIXES publication groups`. The third attempt staged a
genuinely differing blob in each group, and the guard refused it with:

```text
commit aa3fd05e... MIXES publication groups ['F02C_EXECUTABLE', 'F03_DESIGN'];
F02-C executable and F03 design must be separate commits
```

The synthetic commit is on **no branch** (`git for-each-ref --contains` → 0); it was never
a publication candidate.

## Package A — executable F02-C corrections

```text
PRODUCTION_THRESHOLDS=NOT_AUTHORIZED
PHYSICAL_OPERATION=NOT_AUTHORIZED
```

```text
A01_EVENT_SPECIFIC_AUTHORITY=PASS            (2/4 controls discriminate)
A02_EXACT_HISTORICAL_ORIGIN=PASS             (1/4 — ambiguity control)
A03_SNAPSHOT_AND_CLAIM=PASS                  (COMBINED_READ_SNAPSHOT + INDEPENDENT_CLAIM_AUTHORITY, 1/4)
A04_DURABLE_POLICY_IDENTITY=PASS             (distinct-process control)
A05_RECONCILIATION=PASS                      (additive; R3 packet not rewritten)
```

Every correction was measured against its own pre-correction code and reverted to confirm
the control discriminates. A04 is the sharpest: a **no-op revert** makes the
distinct-process control fail by printing `ACCEPTED`, which is the defect the correction
exists to prevent.

```text
MEASURED_PRE_CORRECTION_F02C=170_passed
MEASURED_POST_CORRECTION_F02C=185_passed   (170 + 15 controls)
MEASURED_SHARED_B4_BOUNDARY=176_passed     (8 files importing the frozen ingress)
```

The 185 figure was **re-measured on the committed tree** immediately before publication
(`185 passed in 31.59s`), not carried forward from the working tree.

## A05 — additive, never rewriting

```text
R3_PACKET_REWRITTEN=NO
SUPERSEDED_PUBLISHED_HEAD=b8002c23e2547243abc4f2ccd49c0226b1ec9c4e
SUPERSEDING_HEAD=d434a1328521425a8d2be0de4591e35424f041f9
SUPERSEDING_PARENT=eda2c847453f9ea821cffc5b0b5a97356b59b7c7
PRESERVED=ACTUAL_WORKER_ENTRY_REFUSAL=OWNERSHIP_GATE
PRESERVED=B23_SPECIFIC_NEGATIVE_CAUSE=NOT_ESTABLISHED_BY_THAT_PROBE
```

## Package B — F03 CP01, design only

```text
F03_EXECUTABLE_SOURCE_CHANGES=0
F03_IMPLEMENTATION=NOT_AUTHORIZED
PUBLIC_HTTP_ROUTE=DEFERRED_TO_G01
GENERAL_ORCHESTRATION=DEFERRED_TO_G02
```

Eight documents. No table, function, migration or test was added; the two commits' F03
group contains only `.md` files and one `MANIFEST.json`.

```text
F03_IDENTITIES=6 (DEVICE/RESOURCE/COMMAND/OPERATION/ACK/RESULT_EVIDENCE)
F03_ACCEPTANCE_ROWS=15 (finite, causal; omissions stated with reasons)
F03_OPEN_DECISIONS=5 (D-1 ledger host, D-2 command_id minting, D-3 expiry clock,
                      D-4 retention, D-5 reconciliation trigger)
F03_CITED_SYMBOLS_VERIFIED=23/23 against source
```

The identity statement F03 must not soften: the windowless vent key
`vent_v1:["farm","plot"]` is the **legacy lane, not a window** — a vent command without an
explicit `"a"`/`"b"` must be refused, never defaulted.

Two F03 claims are deliberately **negative**, and both are stated so they cannot be
misread as promises: there is **no cross-database atomicity** (domain-first, ledger-second,
detectable orphan gap) and **no exactly-once claim** (at-least-once delivery, at-most-once
processing effect, possibly-never physical resolution).

## Runtime

```text
CPYTHON=3.12.12
SQLITE=3.50.4
OPENSSL=3.0.20
ZLIB=1.3.1
PYTEST=9.2.0
PLATFORM=Linux-6.1.158+-x86_64-with-glibc2.36
GLVND=NOT_EXERCISED_BY_THIS_CLOSURE
```

## Frozen B4 objects — unchanged

```text
iot/f02_ingest.py        = 8d42790ced6b202bf4705d02aaa2d951c66239d1
iot/f02_b23_executor.py  = 0e5c803facfc721f442f9ce03438d8a3cf6f5197
iot/f02_b23_validation.py= 2b903ade4d8c38eb22248600f7573d428f75543c
```

Verified at the **published head**, and again at the sandbox checkout after its branch ref
was fast-forwarded.

## Guard controls

```text
WRONG_SPELLING_CONTROL=6_refused_1_accepted
FORBIDDEN_SPELLING_REFUSED=YES (exact comparison, refs/heads/arena/b7904c38-agrisense)
FAST_FORWARD_CHECKED=YES
CHANGED_PATH_INVENTORY=ENFORCED (32 paths, all authorized)
FORCE_PUSH=STRUCTURALLY_UNAVAILABLE
```

## Protected refs

```text
PROTECTED_REFS_UNMOVED=10/10
```

A1 `41db190a`, A2 `73075c29`, A3 `2c3c4775`, A4 `40ed0c3f`, A5 `40e6eb71`, A6 `0b811b56`,
`CANONICAL_CENTRAL`@`41db190a`, A7 `d57dfd05`, parallel `a6`/`a7`/`s4`@`d57dfd05`, and the
unauthorized duplicate `arena/b7904c38-agrisense`@`91ff1cf3` — all measured fresh from
`git ls-remote`, all unchanged.

Observed but **not caused by this checkpoint**: `refs/pull/7/*` and
`refs/heads/arena/2992a1da-agrisence` moved between the baseline snapshot and the final
measurement. Those belong to a different actor's activity; this checkpoint pushed only
`refs/heads/arena/b7904c38-agrisence`.

## Working tree

```text
CERTIFICATION_WORKTREE=/home/user/r4-worktree (detached, clean at publication)
CLEAN_WORKTREE_AT_CERTIFICATION=YES
COMMITTED_TREE_RE_TESTED_BEFORE_PUBLICATION=185_passed
```

The sandbox checkout `/home/user/Agrisence` retains 11 pre-existing modifications that are
**not** from this checkpoint and were left alone; its branch ref was fast-forwarded to
`be1a2be0` and its index normalized with `git reset --mixed` (contents untouched). The
published tree is identical to the certified worktree tree.

## Housekeeping

One malformed artifact was removed before publication: an earlier junit invocation had
written a nested duplicate tree to
`.../AgriSense_Unified_Integration_V2/Agrisence/...` containing five stray junit copies,
one with a literal space in its name. All five were confirmed byte-distinct re-runs, none
were tracked by git, and the real `execution/` directory was verified intact afterwards.
`shared_b4_boundary.junit.xml` was regenerated because it was referenced by
`02_A05_RECONCILIATION.md` but absent.

## Status

```text
AWAITING=CENTRAL_DECISION_ON_CP02
F03_IMPLEMENTATION=NOT_AUTHORIZED
PRODUCTION_THRESHOLDS=NOT_AUTHORIZED
PHYSICAL_OPERATION=NOT_AUTHORIZED
PUBLIC_HTTP_ROUTE=DEFERRED_TO_G01
GENERAL_ORCHESTRATION=DEFERRED_TO_G02
```

Package A is complete and published. Package B is complete as design and published.
Nothing further was executed, and F03 implementation has not begun.
