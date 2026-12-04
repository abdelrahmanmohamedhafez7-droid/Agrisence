# CP01-R2 — C02 execution and publication identity reconciliation

**CHECKPOINT** `F02_B4_CP01_R2_QUALIFIED_VERIFICATION`
**ADDITIVE RECORD** — no historical R1 file is modified, moved or rewritten.

## 1. Why this record exists

R1's final packet named `fb5d53b` as the executed candidate. Central established
that this attribution is wrong, and it is. The measurements below were taken
directly against the repository, not carried over from R1's narrative.

The R1 checkpoint produced its host-only results in the working tree, then
committed the executor carrier fix **in a later commit than the one the execution
record named**. That is the whole defect: the numbers were real, but the commit
they were attributed to did not contain the code that produced them.

## 2. The identities, measured

| Role | Commit | Tree | Contains executable source? |
|---|---|---|---|
| Historical initial candidate | `44fce63c6c6b18c6eef057b743207859ffb3e0de` | `b1f2797d1b20894bc0abe6cd180177ee25f0a02f` | yes — first R1 control set |
| **Actual final host execution candidate** | `cbdd0744cf7da03452c8c8d700a78ed2bd740c2a` | `acf1be67af7b9084194aa38c5df20ad70195d23d` | yes — the code that actually ran |
| Subsequent publication identity | `fb5d53bbca472a9d7c44a8e73caae5f4a4b2e54b` | `0fe924f70ae3da9f438469259194598de06dffed` | evidence-only delta on top |

## 3. Verified delta — and it is exactly what Central said

`44fce63 → fb5d53b` contains **nine** paths, and two of them are executable:

```text
iot/f02_b23_executor.py
tests/test_f02_b4_ingest.py
```

plus seven evidence/log paths.

`cbdd074 → fb5d53b` contains **seven** paths, and all seven are evidence:

```text
CP01-R1-CENTRAL-FINDINGS-AND-SCOPE.md
CP01-R1-EXECUTION-RECORD.json
SHA256-MANIFEST.json
executions/host-only/b12-regression.log.txt
executions/host-only/b3-neighbours.log.txt
executions/host-only/b4-focused.log.txt
executions/host-only/b4-focused.node-ids.txt
```

So the executor carrier fix — the change that makes `submit_ingest` pass the
carrier rather than unwrapping raw `bytes` — landed **after** `44fce63`. The R1
execution record names `44fce63` as `candidate_head`. The host transcripts at
`cbdd074` were therefore produced by source that `44fce63` does not contain.

**Corrected attribution:** the R1 host-only results belong to `cbdd074` /
`acf1be67`, and `fb5d53b` is a publication commit, not an executed candidate.

## 4. Focused population arithmetic, verified against the committed inventory

Directly counted from the committed
`executions/host-only/b4-focused.node-ids.txt`:

```text
FOCUSED_TOTAL_POPULATION=87
FOCUSED_FINAL_SELECTED=86
FOCUSED_FINAL_PASSED=86
FOCUSED_FINAL_DESELECTED=1
```

| File | Nodes in inventory |
|---|---|
| `test_f02_b4_ingest.py` | 40 (not 41 — the deselected guard is absent) |
| `test_f02_b4_r1_authority.py` | 17 |
| `test_f02_b4_r1_concurrency.py` | 11 |
| `test_f02_b4_r1_faults.py` | 10 |
| `test_f02_b4_r1_profile.py` | 5 |
| `test_f02_b4_r1_restart.py` | 3 |
| **total** | **86** |

The guard `test_repository_database_is_never_created_by_ingress` is **absent** from
the committed inventory (`grep` count 0). It is one node, so the total collected
population was 87 and the executed selection was 86.

**The deselected guard is not a passing test.** It is recorded as deselected and
unexecuted. It is *not* counted in the 86.

## 5. Contradictory fixture-isolation statement — corrected

R1's `CP01-R1-EXECUTION-RECORD.json` contained:

```json
"repository_default_database_created": false
```

That statement is **contradicted by R1's own incident report** in the same
checkpoint, which documents a database appearing at
`data/agrisense_state.sqlite3` (151552 B, 13 tables, 0 rows, sha256 `30bd040e…`)
as a consequence of importing `api.app` during the B3 neighbour run.

The correct statement is:

```text
REPOSITORY_DEFAULT_DATABASE_CREATED_DURING_R1=TRUE
CREATED_BY=import of api.app during the B3 neighbour regression run
```

The historical file is **preserved unchanged**. This record supersedes the claim
rather than editing the artifact that made it.

## 6. What this checkpoint does about it

- The R1 files stay exactly as published (`fb5d53b` is the immutable entry).
- R2 executions are bound to their own candidate, recorded separately.
- The guard is **not** deselected in R2; it runs, and run C04 establishes the
  clean import environment that lets it pass honestly.
