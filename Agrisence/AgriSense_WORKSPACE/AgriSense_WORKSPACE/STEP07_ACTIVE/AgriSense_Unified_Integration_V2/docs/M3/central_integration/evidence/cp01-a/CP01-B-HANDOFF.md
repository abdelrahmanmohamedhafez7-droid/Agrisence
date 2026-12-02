# CENTRAL-INTEGRATION-CP01-B bounded handoff

**Status:** `PREPARED_NOT_AUTHORIZED_NOT_EXECUTED`  
**CP01-A source commit:** `7652f0c27e9624880f5c7b53d196f9df7a8a876c`  
**CP01-A source tree:** `d005143f96c76f3785cff8ad16ec7ea3986aeb19`  
**Runtime:** local recovery/preflight passed; bounded Central runtime approval requested.

This is a handoff, not CP01-B execution evidence. No backend pytest, A3 control,
application import, inference, serving, application DB operation, original strict
audit, integrated S4 acceptance, deployment, migration, merge, physical actuation,
or S5 action occurred in CP01-A.

## Entry and authorization

Use `CP01-B-handoff-commands.sh` literally only after Central separately sets
`CENTRAL_CP01_B_AUTHORIZED=APPLICATION_CAPABLE_EXECUTION_APPROVED` for this exact
source ancestry and recovered runtime. The script requires the current Arena HEAD
to descend from the source commit with only `docs/M3/central_integration/evidence/
cp01-a/**` descendants, verifies the exact 24-file source delta, checks the actual
remote execution ref, and refuses any unexpected DB, assignment or `/tmp` state.

The runtime root is:

- `A3_ROOT=/home/user/central-integration-cp01-a-runtime-d047b5b9`
- `AGRISENCE_RUNTIME_ROOT=/home/user/central-integration-cp01-a-runtime-d047b5b9/runtime`
- interpreter: `<runtime>/venv/bin/python` resolving to `<runtime>/python312/bin/python3.12`
- actual base/venv executable SHA-256: `a3f18ede5c06a53eaee9386a5a921bd2e49efefeb5b55a79f3ba2f6396030a75`
- 123-entry freeze SHA-256: `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`

This rebuilt identity differs from historical strict-audit pin
`22e49f7b3820887d0a008e9264776c184338fc66beb863a4a8c595466a452aed`.
No binary-equivalence or portable-deployment claim is made. Do not update historical
pins or invoke the original strict audit as a workaround.

## Execution targets and reconciliation

- A2 functional S4: 146 expected; historical 171 = 146 functional + 25 excluded
  DB-wrapper controls. Disease applies only to J3/J6.
- Shared workflows: 74 expected.
- S1: 265 expected; S2: 140 expected.
- Original S3: 49 suites and 3,795 expected proof cases.
- Separate A3 controls: 121 expected, not pytest collection items.
- Proposed full run: 7,804 collected / 7,803 passed / zero failed / zero errors /
  one established conditional skip. These are expectations, not forced totals.
  Retain legitimate additional collection and investigate every difference.

See `test-count-reconciliation.json` for the exact skip identity and overlap note.

## Q1–Q3 and control caveats

Q1 fail-closed post-state, Q2 suppressed application-capable launch, and Q3
canonical/private/owner/mode validation before allocation remain unchanged. Do not
remove import-order or DB guards.

`a3-control-boundary-review.md` records the actual subprocess boundaries. Some
negative controls deliberately use ordinary startup or direct execution to prove a
synthetic stand-in is causal; F03-P6 temporarily modifies and then restores the
private `.pth`. These are not reasons to call the entire suite suppressed. The
handoff requires exact `.pth` restoration, default DB absence, 121/121 results,
unique private assignments, and fail-closed wrapper/JUnit verdicts.

No inference or serving command is included. R2 serving-attestation controls use
synthetic records and are not serving evidence.

## Original S3 proof semantics and non-test authority

`s3-proof-handoff.json` preserves:

- exact ordered 49-file proof inventory and per-suite collected-name count/SHA-256;
- all G01/G02 groups and exact required node identities;
- all 22 condition/source/path/invariant/oracle bindings and original condition
  manifest;
- all 73 source identities, seven protected identities, nine consumers and ten
  coverage dimensions;
- Package-A A01–A06/N1–N7/auxiliary groups, numerical unresolved conditions and
  mapping SHA-256 `278124884fd4d76ab58d0b585917ab0600253960970bac736bb11f6c3f4f9eb5`;
- source hashes for 13 original reusable proof functions.

`cp01b_pure_proof_check.py` is a future evidence-only loader that AST-selects those
original constants and pure function definitions. It excludes audit `main`, child
launch, branch/runtime preflight, application/isolation imports and marker output.
Its static extraction compiles, but it was not executed in CP01-A. In CP01-B it must
verify the real JUnit, guarded isolation verdict, generator check, source identities,
condition bindings, G01/G02 groups and Package-A numerical groups—not merely a
“3,795 passed” count.

Even if those checks pass, stop for separate integrated-proof and S4 disposition.
Do not emit a fresh strict-completion marker. The original strict audit remains
pinned to another branch/runtime and owns a nested ordinary A1 runner; it is not
interchangeable with the Central A3-wrapped proof execution.
