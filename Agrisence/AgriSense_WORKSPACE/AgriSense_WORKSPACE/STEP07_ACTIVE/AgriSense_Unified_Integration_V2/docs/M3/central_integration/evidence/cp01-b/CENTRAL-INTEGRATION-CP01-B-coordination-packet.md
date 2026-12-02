# CENTRAL-INTEGRATION-CP01-B coordination packet

**Disposition:** `BLOCKED_RUNTIME_IDENTITY_BEFORE_APPLICATION_EXECUTION`  
**Executed subject:** `0644da84d2b874e100bd260b2bfea3dd93be2399`  
**Executed tree:** `619d2022628421a0ae584aa7116c48908cde10d4`  
**Branch:** `arena/d047b5b9-agrisence`  
**Integrated S4 acceptance:** `NOT_ESTABLISHED`  
**S5 / merge / deployment:** `NOT_AUTHORIZED_NOT_ENTERED`

## Executive result

CP01-B did not reach A3 controls, application pytest, proof execution, real-model
inference, or application database operations. The resumed sandbox lacked the
external CP01-A runtime/evidence directories. The exact committed CP01-A archive
and build commands were used to restore the canonical private runtime, but the
mandatory native identity gate rejected the rebuilt interpreter and libcrypto.
No application-capable stage was started.

This is a blocked execution record, not an S4 acceptance, a new historical strict
completion, or a claim of runtime binary equivalence.

## Reentry state discrepancy and recovery

The first reentry found HEAD and the local branch ref at A1 foundation
`41db190a46bd7427c0077035df8d13c0ceb34a22`; the required commit object was absent,
and the earlier CP01-A changes appeared as modified/untracked files. The authorized
remote execution ref still identified the exact required commit.

A bounded fetch retrieved only `refs/heads/arena/d047b5b9-agrisence`. A complete
comparison then verified all **3,133 expected blobs**, file modes, and all **220**
untracked paths against the required published tree: zero missing files, zero
content mismatches, zero mode mismatches, and zero unexpected untracked paths.
A mixed reset moved only the local branch ref and index to the required commit;
it did not check out, delete, clean, or overwrite working-tree files. The resulting
HEAD/tree and clean status matched the required subject.

## Static gates that passed

- Exact linear ancestry: CP01-B evidence subject -> CP01-A source -> CP00 -> foundation.
- Remote execution ref exactly matched the required subject before testing.
- Exact **24/24** source payload identities.
- Exact **126/126** protected identities.
- Exact **26/26** scientific paths unchanged from frozen A4.
- CP00 committed preservation checksums: **147 entries plus the manifest itself**.
- CP01-A committed published checksums: **55 entries plus the manifest itself**.
- Static S3 handoff: **49 suites / 3,795 cases**, 73 source identities,
  22 conditions, nine consumers, ten coverage dimensions, and 13 pinned reusable
  proof-function identities. These are static checks, not proof execution.
- Default repository DB and sidecars remained absent by metadata-only checks.
- Parent `AGRISENSE_DB_PATH` and `AGRISENCE_DB_PATH` remained absent.
- `/tmp/a3-tmp`, `/tmp/agrisence-a3-control-protected`, the canonical control
  result, and the CP01-B runtime output directory remained absent at the stop.

## Runtime restoration and failed identity gate

The original external runtime root was absent and no known verified copy existed.
The committed CP01-A commands fetched and verified all 11 source archives, created
the Python 3.11 build-tool environment, and completed the runtime build with exit
zero. The build's own local preflight passed. This did not establish CP01-B approval.

The subsequent independent CP01-B reentry stopped at native hashes, before its
suppressed/native startup, pip, freeze, or runtime-preflight stages:

| Identity | Approved CP01-A SHA-256 | Rebuilt candidate SHA-256 | Result |
|---|---|---|---|
| `runtime/python312/bin/python3.12` | `a3f18ede5c06a53eaee9386a5a921bd2e49efefeb5b55a79f3ba2f6396030a75` | `6ff6ba36ba29535e67d083e50302b97a986470c5bc12a9563494306caba55eb7` | mismatch |
| `runtime/venv/bin/python` (same content) | `a3f18ede5c06a53eaee9386a5a921bd2e49efefeb5b55a79f3ba2f6396030a75` | `6ff6ba36ba29535e67d083e50302b97a986470c5bc12a9563494306caba55eb7` | mismatch |
| `runtime/deps/lib64/libcrypto.so.3` | `4731c326145bf6dec2a050e56c606f890c9648d0de4939db8aa16253c410bbc8` | `6d4d8f97c6d2785d356106599c978b88aa1770ac65e978f9f158ada261568595` | mismatch |

The `.pth`, libssl, libsqlite3, zlib, libGL, and libGLX checks matched. A separate
metadata-only comparison, which did not invoke the rebuilt interpreter, found the
same **123** approved package name/version entries and zero differences. The actual
freeze output was not accepted or executed as a CP01-B gate after the native stop.

## Required Central decision

Choose exactly one recovery path before any A3 control or application test:

1. **Preferred:** restore the original approved runtime content with interpreter
   SHA-256 `a3f18ede5c06a53eaee9386a5a921bd2e49efefeb5b55a79f3ba2f6396030a75`
   and libcrypto SHA-256 `4731c326145bf6dec2a050e56c606f890c9648d0de4939db8aa16253c410bbc8`;
   or
2. Explicitly approve the rebuilt CP01-B candidate with interpreter SHA-256
   `6ff6ba36ba29535e67d083e50302b97a986470c5bc12a9563494306caba55eb7` and
   libcrypto SHA-256 `6d4d8f97c6d2785d356106599c978b88aa1770ac65e978f9f158ada261568595`
   for this exact committed subject, followed by fresh linkage, suppressed startup,
   dependency, actual freeze, `.pth`, and runtime-preflight verification.

No CP01-A pin or historical evidence may be rewritten for option 2. Approval must
be a new CP01-B runtime decision; binary equivalence to CP01-A or historical A1
must not be claimed.

## Prepared orchestration, not executed

The private commands include a corrected application-stage runner and composed S3
verifier. They were syntax/static checked only. The composed verifier statically
extracted 13 pinned pure proof functions plus their private helper by hash-checked
AST selection, without executing audit startup or `main`. Its full evaluation and
its disposable-mutation rejection test remain unexecuted because the runtime gate
stopped earlier.

The prepared runner enforces fresh canonical `$A3_ROOT/evidence/control-suite.json`,
121/121 controls before application tests, unique guarded assignments, producer and
verifier exits, JUnit/log checks, mandatory post-state, `.pth` restoration, focused
test gates, complete S3 semantics, and a final full-regression gate. None of those
application-capable actions occurred.

## Execution accounting

- A3 controls executed: **0 / 121**.
- Application pytest invocations: **0**.
- Focused disease/workflow/S1/S2 cases executed: **0**.
- S3 proof cases executed: **0 / 3,795**.
- Full regression executed: **no**.
- Real tomato/cucumber inference: **none**.
- Application database operations: **none**.
- Original strict audit startup/main: **not invoked**.
- New `STRICT_COMPLETION=PASS`: **not emitted**.
- Production, imported implementation/test, original audit, CP00, or CP01-A tracked
  evidence modifications: **none**; this packet adds only `cp01-b/**` evidence.

Stop here for Central's runtime decision. Do not enter S5.
