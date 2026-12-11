# 07 — A5 / A6 reuse qualifications: actual findings, mechanisms, remaining predicates

Central: *"Return the actual EP-01 findings, exact proposed mechanisms and remaining causal
predicates. Do not mark implementation-stage obligations as closed merely because they were mapped."*

That instruction is followed literally below: each item is marked **CLOSED**, **MAPPED (not closed)**
or **OPEN**.

## A5_R1_Q02 — the corrected candidate-source-adoption proof

**Status: CLOSED as a reuse predicate. Central acceptance of the lane is PENDING, which is a
different thing and is not claimed.**

### The actual finding

The original R1 lane contained a **tautological comparison**: at
`evidence/cp01-b/r4-r3-r4-r3-s3-reconciliation/commands/candidate_source_adoption.py:348` a hash
was compared with itself, so the control could not fail. That is the defect the corrective run
exists to repair, and it is a real finding, not a formality.

### The corrected mechanism (exact)

* population: **74 source files**
* selection: **5 ADOPTED** + **1 ADDED** (`tests/_deterministic_clock.py`)
* generated cases: **74 → 3796**
* positives: **Q02-P1, Q02-P2, Q02-P3 all PASS**
* negatives: **N1–N5 all correctly REJECTED**
* binding blobs: `28e25d1d` (binding) and `02707fd6` (adoption)

### Why the reuse predicate is satisfied today, independently

The predicate exists to answer one question: *is the source that ran the source that was accepted?*
R1 answers it at the byte level, without relying on the A5 lane's own results:

```
git diff c3beeee0 HEAD -- iot tests       -> empty
iot/f01_contracts.py                      2798037d…8452  MATCH
contracts/f01/v3/message.schema.json      5d3e43e9…4648  MATCH
contracts/f01/vectors/v2/vectors.json     2574c4c2…5848  MATCH
iot/f02c_read.py                          bd49046c       MATCH (accepted R5 fee52a1a)
```

### Remaining causal predicate (OPEN, but not an F04 entry blocker)

Central acceptance of the A5 lane itself (`CENTRAL_ACCEPTANCE=PENDING`). That is a governance act,
not a technical control. It is **not** satisfied by this document and is not claimed to be.

## A6_INT_01 — worker entry refusal

**Status: MAPPED and carried as a residual. NOT closed.**

### The actual finding

```
ACTUAL_WORKER_ENTRY_REFUSAL     = OWNERSHIP_GATE
B23_SPECIFIC_NEGATIVE_CAUSE     = NOT_ESTABLISHED_BY_THAT_PROBE
```

The probe established *that* the worker entry is refused, and established that the refusal comes
from the ownership gate. It did **not** establish a B23-specific root cause. That distinction was
preserved rather than being flattened into "A6 verified the worker path".

### The A06 control in this packet is a different thing

Do not conflate two similarly-named things:

| | What it is | R1 status |
|---|---|---|
| **A6_INT_01** | A6 lane's worker-entry refusal probe | carried, `NOT_ESTABLISHED` for the specific cause |
| **A06** | Two F03 controls: qualified-runtime identity, and accepted-F02-C source unchanged | **PASS** — in EP-01 standalone, and again inside R1's 225-node population |

### Remaining causal predicate (OPEN)

Establishing a B23-specific negative cause for the worker entry. This is an implementation-stage
obligation and is **not** closed by anything in this packet. It does not gate F04's gateway work,
because F04 does not enter through the B23 worker path.

## What R1 did **not** do, stated to prevent over-claiming

* Did not re-run A5's 3796 cases. Cited from its own evidence.
* Did not re-run A6's worker probe. Cited, with its bound intact.
* Did not declare either lane accepted by Central.
* Did not convert "mapped" into "closed" anywhere.

## Obligations that remain, by owner stage

| # | Obligation | Stage | Closed? |
|---|---|---|---|
| O1 | Central acceptance of A5_R1_Q02 lane | governance | **NO** |
| O2 | B23-specific negative cause for worker entry | implementation | **NO** |
| O3 | A7 transport independently accepted for F04 use | governance + implementation | **NO** |
| O4 | G1–G10 controls exist and each has a killed mutant | implementation | **NO** |
| O5 | Schema version bump for F04 objects + refusal test | implementation | **NO** |
| O6 | `load_json` cwd predicate: harness startup assertion | implementation | **NO** (recommended mechanism in `../10_authority_map/`) |
| O7 | Night-time authorization observation (pre-existing) | investigation | **NO** (recorded in `../13_obligations/`) |
| O8 | Missing `test_B_nighttime_ventilation_is_not_forced_open` referenced by docstring | housekeeping | **NO** |
