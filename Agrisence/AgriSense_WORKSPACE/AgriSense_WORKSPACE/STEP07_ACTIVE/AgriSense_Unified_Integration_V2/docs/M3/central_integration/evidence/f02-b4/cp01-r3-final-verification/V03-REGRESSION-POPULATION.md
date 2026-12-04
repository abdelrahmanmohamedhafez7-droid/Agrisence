# CP01-R3 — V03 actual regression population

**CHECKPOINT** `F02_B4_CP01_R3_FINAL_VERIFICATION`

## 1. R1's 288 is not transferred

Central's instruction is explicit and is followed: the R1 figure of 288 passes is
**not** attributed to the R2/R3 executable candidate. R1's own transcript preserved
the count but not the module list, so its composition is unrecoverable. No selector
is invented from an aggregate count.

## 2. How the affected population was derived

Not by guessing selectors from counts. The population was derived from the actual
ownership boundary of the change:

1. **What the candidate changes.** R2/R3 modify `iot/f02_b23_executor.py`
   (sealed ingress frame, sealing at submission, dispatch accepting only the
   sealed type) and `iot/f02_ingest.py` (profile applicability and authority
   failure propagation).
2. **Who imports that boundary.** A repository-wide search for
   `f02_b23_executor`, `f02_ingest`, `IngressBytes`, `SimulationExecutor` and
   `submit_ingest` across `tests/` returns the B4 modules plus exactly two
   B2.3 modules:
   `tests/test_f02_b2_3_r1.py` and `tests/test_f02_b2_3_sessions.py`.
3. **The B2.3 family** in the repository is exactly those two modules.

So the directly affected B1/B2/B2.3 population is the B2.3 family plus the B1/B2
modules that establish the database, schema, registry and managed-lease contracts
the executor relies on.

## 3. B1/B2 module inventory present in the repository

```text
tests/test_f02_b1_3_database.py
tests/test_f02_b1_preflight.py
tests/test_f02_b1_schema.py
tests/test_f02_b2_2_registry.py
tests/test_f02_b2_3_r1.py
tests/test_f02_b2_3_sessions.py
tests/test_f02_b2_managed_database.py
tests/test_f02_b2_registry_partial.py
```

Exact selected node identities and invocations are recorded as
`executions/v03-b12-population.node-ids.txt` and the corresponding transcripts once
executed on the qualified runtime.

## 4. B3 neighbour population

The applicable neighbour set, including the module R1 excluded:

```text
tests/test_f02_b3_1_sensor_math.py
tests/test_f02_b3_2_s1_r1.py
tests/test_f02_b3_2_s1_r2.py
tests/test_f02_b3_2_consumer_adapters.py
tests/test_f02_b3_2_feature_compatibility.py
```

## 5. Not required

A full S3/S4/S5 regression is **not** performed to close B4, per the assignment.
The S4/S5 baselines are preserved untouched as frozen references.
