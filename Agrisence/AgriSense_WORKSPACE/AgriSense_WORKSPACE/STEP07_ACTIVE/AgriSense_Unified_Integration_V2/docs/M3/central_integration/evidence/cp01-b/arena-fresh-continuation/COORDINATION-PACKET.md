# Central Arena failed-execution preservation

CHECKPOINT=CENTRAL_ARENA_FAILED_EXECUTION_PRESERVATION

## Mapping and actual subject
Origin is the specified Agrisence repository. Current branch `arena/b7904c38-agrisence` is at mapping base `bca1ad5a580492f15c9b2f5df672aeb0fb3bbe0d` / tree `02e27b48fe8f5a55002bbac0138ade87658ce58e`; local worktree was clean before this evidence addition. At initial `ls-remote`, the new remote branch was absent; previous Central `arena/d047b5b9-agrisence` existed at the required base. The attempted application checkout was instead branch `arena/d047b5b9-agrisence`, HEAD `9055dcc85cfc237aa731f6503ed47337d3965b81`, tree `0c1d851b5517dcd974e79872b1def0e6c497fcc6`. These identities are retained distinctly. Execution preceded this newly issued mapping approval because the earlier owner-authorized attempt-002 workflow and fresh authority cycle explicitly named that prior branch and actual checkout. The then-existing checkout/runtime/reentry chain was bound to 9055dcc, and an earlier remote-descendant gate described bca1ad5 as a descendant with additive R3 handoff evidence. This checkpoint is not retroactive certification and no authority was rewritten.

## Runtime survival and qualification
`runtime-survival.json` records actual roots, permissions, ownership and checkout identity. The existing runtime remains at `$ATTEMPT_ROOT/a3-runtime/runtime`; it was not reconstructed, moved, repaired, or copied into Git. Runtime records preserve source archive verification, build log and outcome, native hashes/linkage, startup/dependency qualification, exact 123-entry freeze, pip check, preflight/reentry, and runtime identity. Interpreter SHA-256 `4ee8ea57af758bec77b79f29724aee25eb8861e4211d85feea6d99da277bf4d6`; libcrypto SHA-256 `ee324053b32eb29a4f77aba31f17505bd36ab07ada87207d5edb934f6ee1bad8`; package freeze SHA-256 `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`. Recorded runtime qualification gates passed before authorized dispatch.

## Outcomes (PASS / FAIL / NOT_RUN / NOT_ESTABLISHED)
- Fresh execution authority, pre-dispatch and just-in-time assertions: PASS. Authority explicitly states integrated S4 was not self-authorized.
- A3 controls PASS 121/121; focused S1 PASS 265/265; focused S2 PASS 140/140; shared workflows PASS 74/74; focused S4 PASS 146/146 only. Integrated S4 acceptance remains NOT_ESTABLISHED and NOT_AUTHORIZED.
- Frozen-model inference attestation PASS for 3 named Cucumber and 2 named tomato real-inference nodes; not integrated acceptance.
- S3 FAIL: 3,795 collected; 3,778 passed; 17 failed; zero skipped/errors; pytest exit 1. Sanitized full JUnit and transcript are preserved; full failure inventory at `failures/failure-inventory.json`. The artifact `s3-proof-cases.stage-exit` says `0`, but is not a passing stage result: the preserved stage script writes that marker after a conditional test expression that does not propagate the nonzero producer/verifier result. The authoritative producer exit is `1`, wrapper verdict is `FAIL`, and verifier exit is `1`; all are retained.
- Guarded wrapper FAIL; child exit 1. A3 post-state attests app/store/env/PRAGMA DB path agreement and A3 mandatory gate/startup/launch PASS; it does not prove that backend `pytest_db_isolation` or its audit hook ran. Composed verifier FAIL; execution-issues report FAIL (3 issues); enclosing runner FAIL (exit 1). Generator check PASS ran after S3 and is separately attested. Full regression NOT_RUN because the enclosing runner returned nonzero before that stage.
- Protected-state pre-run/per-stage observations are recorded PASS (126 protected paths; category inventory includes 27 scientific manifest/artifact identities); actual execution checkout remained clean at its exact subject when observed. No scientific artifact was modified. No missing downstream status is inferred.

## Failure classification and screening
Reported preliminary split retained: 9 behavioral/accounting discrepancies, 7 harness/isolation setup failures, 1 historical A1 runtime-path assumption mismatch. The nine are not called confirmed production defects; causes remain unresolved. All classifications await Central review. Original failed outcome is unchanged.

Published artifacts are screened derivatives: absolute sandbox paths normalized and execution-authority nonce redacted. `redaction-map.json` connects original artifact digests/sizes to sanitized derivative digests/sizes. JUnit failure nodes, assertion text and tracebacks remain. Runtime binaries/native build outputs/venvs, model copies, databases and sidecars, caches, credentials/private keys and owner data were excluded. `source-inventory.json` records relevant source identities and original accepted A1 proof references; historical records are not represented as fresh execution results. `SHA256SUMS` covers every published file except itself.

No implementation, scientific equation, persistence behavior, test expectation, plugin activation or environment requirement changed. No test was rerun, runtime reconstructed, or integrated execution restarted.

INTEGRATED_S4_ACCEPTANCE=NOT_AUTHORIZED
S5=NOT_STARTED
MERGE=NOT_AUTHORIZED
DEPLOYMENT=NOT_AUTHORIZED
SCIENTIFIC_ARTIFACT_MODIFICATION=NOT_AUTHORIZED
PROTECTED_DATABASE_MIGRATION=NOT_AUTHORIZED
PHYSICAL_ACTUATION=NOT_AUTHORIZED
ADDITIONAL_TEST_EXECUTIONS=0
ADDITIONAL_RUNTIME_RECONSTRUCTIONS=0
TRACKED_EXECUTABLE_MODIFICATIONS=0
