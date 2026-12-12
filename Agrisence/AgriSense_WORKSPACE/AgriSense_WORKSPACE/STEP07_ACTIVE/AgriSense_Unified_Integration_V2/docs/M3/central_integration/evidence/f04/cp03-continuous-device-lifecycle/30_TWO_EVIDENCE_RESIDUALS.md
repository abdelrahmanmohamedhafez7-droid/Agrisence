# CP03 — the two bounded evidence residuals

`PHASE_COMPLETED=false`, `CENTRAL_ENGINEERING_ACCEPTED=false`

**Entry HEAD** `1dd78b828bb0893c1049e28e84e5b14f781ea12d`

---

## Residual 1 — duplicate accounting

### The correction
The accepted Gateway pairing is preserved exactly: `outcome='accepted'` with
`disposition='duplicate'`. What was wrong was the inference drawn from it. "Accepted"
means the boundary **processed** the delivery; it does not mean a new durable fact
appeared. A QoS1 redelivery is processed and creates nothing.

### The separation
`RuntimeCounters` now answers the two questions with two counters, neither derived from
the other:

| Counter | Meaning |
|---|---|
| `ingress_processed` | deliveries handled — duplicates included |
| `ingress_newly_admitted` | deliveries that became a **new durable fact** |

`ingress_admitted` is retained as the accepted-disposition count so no existing reader's
meaning changes, and `ingress_duplicate` is unchanged.

### The proof (R14)
Two real network deliveries of the **same** ACK, drained one at a time (publishing both
before draining would measure batching, not deduplication):

* durable receipt delta = **1** (`f03_inbox.receipt_count` before/after);
* the second delivery's `applied.outcome == 'duplicate'`, `reason == 'IDENTICAL_REPLAY'`;
* the first delivery's `applied.outcome != 'duplicate'`;
* both resolved to the **same** `receipt_id` — a redelivery is the same receipt;
* no second application effect (`receipts_acknowledged == 1` on both drains).

R15 asserts the counter families directly, including that a refusal advances neither.

## Residual 2 — A6, stated at its real boundary

### What Central corrected
`test_A6_1` proves **broker connection** conservation and leak detection from the
broker's own journal. It is **not** `A6_INT_01` managed-SQLite open-call reconciliation.
Those are different populations observed by different authorities. `test_A6_1` now says
so in its own docstring rather than leaving the reader to infer otherwise.

### The attribution error this checkpoint nearly repeated
My first attempt at this residual "discharged" `A6_INT_01` by executing the A06 suite
(`tests/test_f02_b3_2_s3_r18_a06.py`, 12 nodes) and requiring all 12 to pass. That was
**wrong**, and a historical control caught it:
`test_f04_reuse_predicates.py::test_the_a06_file_is_not_cited_as_a6_evidence_in_cp02`
failed with *"A06 is two F03 controls, not A6 strict reconciliation."*

It is right, and it is the tripwire CP01 installed after making this exact mistake.
`C4_A5_A6_CORRECTED_MAP.md` records the correction: the A06 file contains pump-runtime
authority, representability and concurrent-policy controls. Verified directly — it has
**zero** occurrences of `reconcil`, `attestation`, `parent/child` or `population`. A
passing A06 run proves the pump-runtime policy behaves; it proves nothing about
unmatched attestations, contradictory records or population conservation.

The control was **not** adjusted, and its assertion was not weakened. The incorrect
claim was removed instead.

### The disposition, preserved unchanged
`A6_INT_01_STRICT_RECONCILIATION_BEFORE_REUSE` = **`OPEN_BLOCKING_APPLICABLE_REUSE`**,
exactly as `C4_A5_A6_CORRECTED_MAP.md` records. Nothing in this checkpoint discharges it,
and no substitute is offered.

### Why the open disposition does not block CP03
Scoped, not convenient. `A6_INT_01` is a *reuse* gate. CP03 does not reuse the A6
reconciliation mechanism: it adds no attestation consumer, reads no reconciliation
record and counts no connection population. `test_A6_1` counts **broker** connections —
a mechanism CP03 *does* rely on and therefore had to verify — but it is not, and is not
presented as, SQLite open-call reconciliation.

The disposition becomes blocking only if a later checkpoint consumes A6 reconciliation
records. It is recorded here so that determination is made from evidence.

### What CP03 establishes in its place
Its own predicates, by its own causal controls: the three historical trust failures
(§`29_`), and the duplicate accounting in Residual 1. These are **not** offered as A6
closure.

### A dependency prerequisite — unrelated to A6, recorded because it was found
The A06 suite could not previously be collected here: `api.app` imports 8 modules
declared in `requirements-unified.txt` but absent from the environment
(`python-multipart`, `Pillow`, `uvicorn`, `pandas`, `scipy`, `scikit-image`,
`opencv-python-headless`, `requests`). They were installed into the **existing**
interpreter — no rebuild, no new runtime; Python remains `3.11.2` at `/home/user/rt`.
This removes an environment exclusion from the wider population. It does **not** upgrade
A06's evidential weight: the suite runs and passes 12/12, and remains what it always
was — two F03 pump-runtime controls, not A6 reconciliation.

## Results

| Run | Result |
|---|---|
| R14, R15 | **2 passed** in 67.12 s |
| `test_f04_a5_a6_discharge.py` (A5 4, A6 5, C06 boundary) | **11 passed** in 7.47 s |
| `test_f04_a5_a6_discharge.py` + `test_f04_reuse_predicates.py` after correction | **15 passed** in 5.55 s |
