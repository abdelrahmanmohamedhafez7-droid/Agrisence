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

### The authoritative mechanism, executed
`A6_INT_01` is discharged by the **A06 suite** — the mechanism CP01 recorded as
`VERIFIED (existing)`, whose predicates are: authorized test-local exceptions only;
every authoritative open failure fails; missing authoritative attestations fail; exact
identity + outcome correspondence; duplicate/contradictory/malformed/unmatched records
fail; every material invalid record affects the verdict; parent/child attribution and
population conservation.

New control `test_A6_INT_01_the_authoritative_reconciliation_suite_is_executed_here`
runs that suite as a real subprocess and requires **`12 passed`** — asserted explicitly,
because a suite that collects nothing can still exit zero.

### A dependency prerequisite, recorded honestly
The A06 suite could not previously be collected in this environment: `api.app` imports
8 modules declared in `requirements-unified.txt` but absent from the environment
(`python-multipart`, `Pillow`, `uvicorn`, `pandas`, `scipy`, `scikit-image`,
`opencv-python-headless`, `requests`). They were **installed into the existing
interpreter** — no rebuild, no new runtime, Python still `3.11.2` at `/home/user/rt`.
Before this, the suite's absence was an environment exclusion; it is now executed.

## Results

| Run | Result |
|---|---|
| R14, R15 | **2 passed** in 67.12 s |
| `test_f04_a5_a6_discharge.py` (A5 4, A6 5, A6_INT_01, C06 boundary) | **11 passed** in 7.47 s |
| A06 suite (authoritative A6_INT_01) | **12 passed** in 0.94 s |
