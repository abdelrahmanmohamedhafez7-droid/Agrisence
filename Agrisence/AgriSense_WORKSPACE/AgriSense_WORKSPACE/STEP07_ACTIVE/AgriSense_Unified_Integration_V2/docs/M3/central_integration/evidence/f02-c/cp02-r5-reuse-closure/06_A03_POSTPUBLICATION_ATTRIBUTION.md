# A03 — Post-publication attributed execution

Status: **COMPLETE.** Executed against the published candidate, after publication, from a
clean checkout of the published commit.

## Why this file exists, and what it corrects

The R4 prepublication run was, at the time it was written, the only execution evidence.
Presenting it as postpublication certification would be false: it ran before the object it
described existed on the remote. This record is the execution that happened *after*
publication, against the published object.

It also corrects two defects in the first version of this packet:

**The first `attribution.json` was a prepublication record.** It was produced in the
working tree before `1a8c4b5b` was pushed, then committed as if it were the postpublication
run. The `worktree_status` field made the discrepancy discoverable — two untracked evidence
directories — but the record did not say so itself. It has been re-run against a clean
detached worktree and now carries the identity of a commit that already existed on the
remote when the run began.

**The first `06_A03_POSTPUBLICATION_ATTRIBUTION.md` was never committed.** It was written
in the attribution worktree (`/home/user/r5-published`) and lost when the evidence group
was assembled from the wrong tree. The packet therefore shipped without the document that
explains its own numbers. This is that document, and it is committed with the run it
describes.

**The F03 population was 40 nodes, not 57.** The evidence packet published the B07 matrix
as an executable artifact while the attribution harness still ran only
`test_f03_cp02_isolated.py`. The harness would now *refuse* that run: it compares the
observed node set against a pinned 57-node requirement and raises `AttributionFailure` on
drift. The reconciling run is the one recorded below.

## Published candidate (measured, not transcribed)

    HEAD    8d2a05d3d9f8c9f69f0774d3292b978da540f529
    tree    036acc39b2d8a90f626b490c8b5d737af5650863
    parent  453c4ef693e0560c43870a5070176268a43f531d

The remote head was read with `git ls-remote` before the checkout was created, and the
value in this document was taken from the record the run produced, not retyped.

Predecessors in the published chain, unchanged by this run:

    1a8c4b5b  F03 CP02: isolated command ledger, inbox and transactional outbox
    fee52a1a  F02-C CP02-R5: reuse-boundary corrections A01 and A02
    cd1bca5b  entry head

Note the publication order, because it is the point of A03: `1a8c4b5b` (the executable)
was pushed **before** the run that certifies it, and `8d2a05d3` (this evidence) was pushed
after. The executable candidate / evidence boundary / final publication identities are
three separate objects, as required.

## Execution environment

```
python      3.12.12
sqlite      3.50.4
pytest      9.2.0
runtime     /home/user/agrisence-a3/runtime
```

The surviving qualified runtime was reused. No rebuild was performed for this checkpoint.

## Attribution method

The published commit was materialised into a fresh detached worktree at
`/home/user/r5-published`. At run time:

* `git rev-parse HEAD` there = the published candidate;
* **zero source files modified** — `git status` reported changes only inside the evidence
  directory where the harness and its inputs were placed, and
  `git diff --stat -- '*/iot/*' '*/tests/*' '*/services/*'` was empty. The source that
  executed is therefore byte-identical to the source that was published;
* the harness and its pinned node set were supplied as *inputs* and hashed before the run:

        a41389fddb85…  attributed_execution.py
        c37300eeda83…  required-f02c-r5-nodes.txt

The required node sets are inputs, fixed in the packet before the run. They are never
derived from the JUnit the run produces; a harness that reads its own output back as its
expectation certifies nothing.

## Populations and outcomes

| population | required | ran | failures | errors | skipped | producer exit |
|---|---|---|---|---|---|---|
| F02-C (4 files) | 192 | 192 | 0 | 0 | 0 | 0 |
| F03 CP02 (2 files) | 57 | 57 | 0 | 0 | 0 | 0 |

F03 is `test_f03_cp02_isolated.py` (40) plus `test_f03_b07_matrix.py` (17). Node-set
comparison found no missing and no extra nodes in either population.

Enclosing exit: **0**.

## Post state, read back from the durable store

A fresh isolated ledger was provisioned and the full happy path exercised through the real
modules — submit → claim → dispatch → ACK → result:

```
submission_outcome  recorded
dispatch_outcome    dispatched
ack_outcome         applied
result_outcome      applied
adapter sends       1
fixture operations  1
schema objects      11
```

## Preserved verbatim from R4 — unchanged by this run

```
ACTUAL_WORKER_ENTRY_REFUSAL=OWNERSHIP_GATE
B23_SPECIFIC_NEGATIVE_CAUSE=NOT_ESTABLISHED_BY_THAT_PROBE
```

Neither was re-probed. This checkpoint changed no worker entry protocol and no B23
control, so re-running the probe could only produce a different measurement of an
unchanged system.

## Scope not re-run

The 972-node population, the 35-mutant campaign and the 176-node shared set were **not**
re-executed. The 176-node shared B4 set was run once during Package B development as a
regression check and passed; it is not claimed as A03 evidence.

## What this does not certify

* It does not certify physical device behaviour. No device was contacted.
* It does not certify connected domain operation integration:
  `REAL_DOMAIN_OPERATION_INTEGRATION=NOT_AUTHORIZED`.
* It does not certify CP02 as milestone acceptance. Completion is not acceptance; that
  remains Central's to grant.
* It does not certify that the packet containing this sentence is itself published. It is
  written before the commit that publishes it, so it cannot know that commit's hash, and
  it does not claim to.

## Artifacts

```
execution/attribution.json      machine-readable record, status ATTRIBUTED
execution/f02-c.junit.xml       real JUnit, 192 nodes
execution/f03-cp02.junit.xml    real JUnit, 57 nodes
expected/required-f02c-r5-nodes.txt   pinned before the run
```

Producer `.log` files are generated alongside these and are excluded by the repository's
`*.log` ignore rule. They are reproducible from the harness, which is committed.
