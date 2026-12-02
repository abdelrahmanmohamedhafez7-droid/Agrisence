# Inventory transition focused control: retained failure

- Candidate `de1ff5a116dffea1d3ff09832679a2683e126c58`, tree `a26416f73ccb5e895a5d7fa8fafeccc85d8507c2`.
- Generator check passed; isolated focused run **4 passed, 1 failed**. JUnit SHA-256 `c4b18880af246cfb14bd4c9d0d0ba15cb0ba80dea58d4d44c5463d3b1b8dbb44`.
- `test_condition_source_callsite_and_proof_references_resolve` hard-coded the previous `UNESTABLISHED`/`BOUNDED_ONLY` Rule2 inventory state and failed on the authorized accepted finite-domain transition to `COMPLETE`. This was a test-state mismatch, not a passing result or production regression. A subsequent committed candidate replaces it with explicit accepted-grammar, exact 192/20 counts, non-measurement container contract and G02-06/G02-07 proof-node checks; the new candidate requires separate execution.
- Approved isolated executable, libcrypto and freeze matched; child isolation PASS, seven protected hashes unchanged, checkout DB and sidecars absent; wrapper exit 1, tee exit 0. Historical evidence retained.
