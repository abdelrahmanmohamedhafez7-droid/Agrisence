# CP06-R6 Evidence Survival Audit

- **Checkpoint:** P1-04-CP06-R6-FINALIZE
- **Execution branch:** `arena/fc6ee1ee-agrisence`
- **Audit time:** 2026-12-12T22:45:18Z (UTC)
**Classification:** absence/continuity audit only; this file is not an R6 stage receipt, qualification result, or substitute for any missing artifact.

## Result

The reported R6 evidence root `/tmp/p1-cp06-r6-evidence` was **absent** when checked. The exact reported source checkout, qualified runtime root, broker root, preflight report paths, and prior controller-process log paths were also absent. The process-output service returned `not_found` for all three previously reported run IDs. No R6 evidence files could be inventoried, hashed, secret-scanned, copied, or independently verified in this turn. No replacement `final-verification.json`, `resume-idempotence.json`, `stage-receipt-retention-gap.json`, stage receipt, attempt journal, qualification output, or C11 failure receipt has been created.

The absence check was performed before any fetch, checkout movement, or workspace alignment. The primary workspace path was read-only confirmed as `/home/user/Agrisence`. No recovery, resume, runtime build, package install, broker build, model inference, or R6 target mutation was performed.

The prior-session-listed runtime and broker paths in the table below are CP06-R4 temporary paths, not a recovered R6 target binding. Both were absent. Because R6 `target.json` is absent, there is no surviving authoritative R6 runtime/broker path to probe; no substitute path was inferred.

## Exact paths checked

| Path | Result |
|---|---|
| `/tmp/p1-cp06-r6-evidence` | ABSENT |
| `/tmp/p1-cp06-r6-source-bf8be024da552d4455674273b5379ebc194d198a` | ABSENT |
| `/tmp/p1-cp06-r4-runtime.RR3QScP0` | ABSENT |
| `/tmp/p1-cp06-r4-broker.gtcuSz2w` | ABSENT |
| `/tmp/p1-cp06-r6-live-c01-c07.json` | ABSENT |
| `/tmp/p1-cp06-r6-initial-survival.json` | ABSENT |
| `/tmp/p1-cp06-r6-helper-controls.json` | ABSENT |
| `/tmp/p1-cp06-r6-evidence/preflight/c11-retry-preflight.json` | ABSENT |
| `/tmp/arena-workspace/procs/runtime-recovery-qualification-c439a23f/{out.log,exit}` | ABSENT |
| `/tmp/arena-workspace/procs/runtime-idempotence-verification-15a7833c/{out.log,exit}` | ABSENT |
| `/tmp/arena-workspace/procs/cp06-r6-resume-d382ad92/{out.log,exit}` | ABSENT |

The file-presence check found the three specifically required summary paths—`final-verification.json`, `resume-idempotence.json`, and `stage-receipt-retention-gap.json`—absent with the entire evidence root. Their previous-turn reported contents and hashes are not available as raw files here. The original failure receipt `C11.previous-1797112234116696118.json` is absent, so its SHA-256 cannot be recalculated in this audit. No digest is asserted here.

## Prior conversation statements (not independently verified here)

Before this directive, the assistant reported that two same-target `resume --cold` invocations exited zero, C01–C13 passed, the second invocation reused C11/C12 at fingerprint `ef8ab5fca50f0a814f9b421965b49d055d610038ca5a1afeb2005b3254b7f0ec`, the first C11 failure was preserved, and detailed initial C08/C10 records had been replaced with compact REUSE receipts. These are recorded only as prior narrative claims. The raw stage receipts, exact C11 failure bytes/hash, successful run exits, and idempotence journals were not present for independent verification during this audit; none of those claims is upgraded to raw evidence by this file.

## Handling and limitations

- **Raw R6 evidence inventoried:** 0 files (root absent).
- **Raw R6 evidence copied:** 0 files.
- **Secret/private-key screening of R6 files:** not possible because no files were present; no R6 material was published or redacted.
- **Evidence root survival:** FAIL / NOT AVAILABLE.
- **C01–C13 raw receipt verification:** NOT POSSIBLE.
- **C11 original failure SHA-256:** NOT RECALCULABLE; receipt absent.
- **Runtime/broker live read-only verification:** NOT POSSIBLE; roots absent.
- **No missing receipt or digest has been reconstructed or fabricated.**

The prior CP06-R2 through CP06-R5 local artifacts are separate historical evidence, not replacements for R6. They must remain distinct and must not be used to fill R6 evidence gaps. Any further action is limited to preserving available local historical artifacts, inspecting the published source, and implementing the authorized source-level receipt-retention correction and synthetic controls. P1-04 acceptance remains unadjudicated by this audit.
