# D46 — partial exclusion work; EXPERIMENTAL_NOT_ACCEPTED

## ENTRY_VERIFICATION
Entry execution commit `35b85ccb599dd91e3a5105231a6392e3461fadb8`, tree `72443519c913bd9f754f887dac8dc80ee76926dd`, parent `752a92cafa6bcc9d8017e35081f42397593f16ed`. Sender archive/member identities and working sender files were checked against the D45 preservation record. No cumulative patch was applied.

## RUNTIME_SURVIVAL
D46 entry A06 receipt `junit-d46-entry-a06.xml`: 10 passed on the surviving authorized runtime. This is entry verification, not final integrated A06. Broker/plugin/Paho were rehashed at entry; no runtime was rebuilt.

## CANDIDATE_PRESERVATION
D45 archive `d45-gateway-experimental-not-accepted.tar.gz`, SHA256 `6a4b886619dfacc83516252fb1a9bc7bde246c30209dc51f9d5df5754172c3f7`, 26 manifest-verified members, remains preserved. The dirty sender candidate remains unpublished. The new F02 interruption test uses that dirty gateway candidate; its exact test source is preserved as `d46-gateway-f02-interruption-test.py.txt` (SHA256 `9687dd196598e7536e3d29360bf2924720e50444c6f1d46fbe45d6609ef86cc5`). It is not the final integrated subject.

## ACTUAL_WRITER_EXCLUSION
Experimental `iot/f03_owned_recovery.py` takes the existing F03 then F02 nonblocking cooperating flocks, opens explicit non-creating distinct regular-file SQLite stores, obtains `BEGIN IMMEDIATE` on F03, F02, then owner, and validates schemas and integrity while those reservations are held. A separate actual `PumpSimulation.transition` protective writer was blocked while the reservations were held and completed after release. Independent F03 and F02 SQLite writer reservations were likewise blocked and then acquired after release. A busy owner store caused bounded refusal and released the earlier flocks. Missing/aliased/wrong identities were refused, without creating the missing database. A held-lock logical token changed after a protective owner mutation; it is deliberately NOT a complete review or authority token. Read-only mode on exposed review connections is an accidental-write guard, not a malicious-code security boundary.

These tests use explicitly constructed disposable store configuration, not a verified production configuration resolver. The module has no runtime caller or authorization and does not alter an ownership baseline. Its identity and exclusion checks assume the documented private owner-controlled directories and do not fence arbitrary same-UID malicious code. Full supported-consumer lock ordering, exact configured identity relationship, crash protocol and external artifact consistency remain unqualified.

`junit-d46-three-store-exclusion-retry.xml`: 28 passed across the focused exclusion, journal admission, F03 interlock, inspection and disposable-review tests on the isolated subject identified below. The first `junit-d46-three-store-exclusion.xml` had 27 passes and one failing test: the missing-store test incorrectly expected `FileNotFoundError`, whereas the existing safe path validator correctly wraps it as `SnapshotRejected`. The test expectation was corrected, and the failure receipt is preserved. Earlier 3/25/26-pass partial receipts are preserved and overlap; do not add their counts.

## CROSS_STORE_REVIEW
OPEN. Neither the logical token nor schema/integrity validation establishes the required two-pass exact review, complete configured-store binding, F02 authority, lineage, attempts/outbox, owner provenance, confirmations, accounting, F04 artifacts, possible-send state or sender quiescence. No request or caller-supplied configuration is trusted as authority.

The actual disposable supervised gateway stall/death control was extended to check BOTH ordinary admission gates. In `junit-d46-gateway-f02-interruption.xml`, 2 tests passed on the dirty candidate: after an actual PUBLISH, simulated-device processing and confirmed gateway death, F03 ACTIVE admission was refused, F02 `ManagedSimulation` also refused its interrupted `managed_runtime`, and the F03 outbox remained CLAIMED without a sent timestamp. A normal-stop control also passed. The F02 active record contains an opened timestamp and generation, not a clean close and published fingerprint. Consequently an F03-only baseline transition cannot satisfy ordinary restart; the safe exact F02 recovery transition and its durability/authority must be designed and proven jointly, not silently repinned. This result does not settle whether the actual message was delivered exactly once or authorize recovery.

## TRUSTED_AUTHORIZATION_IMPLEMENTATION
OPEN. No assignment-specific trusted authority registry, one-use externally signed authorization, or second-pass trusted revalidation has been implemented. Existing D42 signatures are TEST-only and do not confer authority.

## DURABLE_JOURNAL_IMPLEMENTATION
OPEN. Existing D45 ordinary-admission interlock only checks `f03-reviewed-recovery-journal/1`; no durable intent/completion writer, consumption, fsync protocol, size-limit writer or coupled F02/F03 crash protocol exists.

## ACTUAL_RECOVERY_IMPLEMENTATION
OPEN. No recovery executor, ownership transition, bypass or automatic stale-owner admission exists.

## ACTUAL_POPULATED_RECOVERY_RESULT
NOT RUN: no authorized recovery exists. No real takeover, production data, physical actuation or real signing key used.

## CRASH_TRANSITION_RESULTS
OPEN: durable transition crash controls have not run.

## DURABLE_REPLAY_RESULTS
OPEN: no durable coupled replay/consumption exists.

## SUPPORTED_POST_RECOVERY_ADMISSION
OPEN: no actual authorized recovery or ordinary restart succeeded.

## OWN_R01_TO_R16_DISPOSITIONS
OPEN, not individually qualified; partial exclusion and refusal controls above do not establish the complete OWN campaign.

## SENDER_IMPLEMENTATION
D45 experimental sender remains preserved dirty/unpublished, not fully qualified. No new sender deployment or sender acceptance claimed.

## SUP_H_SHT_W_DISPOSITIONS
SUP01–SUP15, H01–H10, SHT01–SHT12 and W01–W10 remain OPEN as a completed campaign. Prior focused results and failures are preserved in D44/D45 records.

## DIAGNOSTIC_ACL_SCOPE
Prior D45 ACL result applies to the temporary configured mTLS broker/diagnostic identity, not all clients or production deployment and not malicious Python isolation.

## FINAL_WIRE_CAMPAIGN
OPEN: D40 ten early/ten late/six original wire passes were on an earlier candidate, not the required final integrated subject.

## Q01_TO_Q12_DISPOSITIONS
OPEN; no final Q01–Q12 campaign established.

## CAUSAL_WIRE_MUTATION
OPEN; queue bypass alone is not causal wire mutation proof.

## CONNECTED_RECOVERY_STRESS
OPEN on the final subject. D39 maxima in earlier reports do not include owner accounting and initial index construction.

## EXACTLY_ONCE_ACCOUNTING
OPEN for the required supervised interruption, authorized recovery, restart and end-to-end accounting campaign.

## FINAL_A06_RESULT
OPEN; entry A06 is not a final integrated A06.

## FROZEN_F01_BLOB
`iot/f01_contracts.py` remains blob `33b3d6330de56f6df14e97790a25e30c21a0f45f`; no change intended.

## HISTORICAL_SKIP_DISPOSITION
The previously skipped original F02-C identity node was run after fetching its exact accepted source commit. `junit-d46-f02c-original-source-identity.xml`: 1 passed; expected and observed blob `bd49046c25428c68000b8a4a0eb7e54a4c84f573`. The original skipped receipt is retained; this is not final runtime A06.

## HISTORICAL_CONSERVATION
HIST-382 substantive conservation OPEN. Historical passing identities and AST counts alone do not establish equivalence.

## FULL_REGRESSION_READINESS
OPEN. The 28-test focused suite is not a full disjoint regression or acceptance campaign.

## TESTED_EXECUTABLE_HEAD/TREE
Isolated exclusion tests ran on base commit `35b85ccb599dd91e3a5105231a6392e3461fadb8` with the two source/test files overlaid; resulting Git tree `ebf2810ab71716ec192d6fe58410e59e68a77ecd`. SHA256 module `f70978ba11af5209c6adcc2f417e1b457e098a72bd64ab6a311654e93396ce72`; test `bb6ccc100ac1b9fb661c76b8771fb77352527427c16f55e20bb9946ed0b2191e`. Gateway F02 test ran on the separate dirty candidate, not this tree. Entry A06 and original identity test were separate subjects.

## PUBLISHED_EXECUTION_HEAD/TREE/PARENT
See authenticated execution commit and parent reported at publication; this document and receipts are additional evidence-only tree entries beyond the tested two-file overlay. Sender candidate not published.

## AUTHENTICATED_READBACK
See publication readback; no detached HEAD pushed and no branch other than the session execution branch changed.

## PROTECTED_CENTRAL_HEAD
Central `arena/b7904c38-agrisence` was `3649cc69e16ecd49d80ca08a0bf806738a1f888f` at entry; no merge or Central promotion authorized.

## CLOSED_OBLIGATIONS
The entry runtime A06 check and previously skipped original F02-C byte-identity node have passing receipts on their stated subjects. The individual three-store exclusion controls described above passed; these are partial technical controls, not the full D46 ownership obligation.

## OPEN_OBLIGATIONS
D46-A complete review/authorization/durable writer/actual populated recovery and crash controls; D46-B sender qualification and publication; D46-C final integrated campaigns, causal mutation, stress, exactly-once, historical conservation and disjoint regression. CP03 acceptance and Central promotion remain OPEN.

## EXACT_REMAINING_BLOCKERS
Implement a trusted configured assignment relationship and complete held-connection cross-store review, actual quiescence/death proof, external TEST-key signature and fresh second-pass validation; solve crash-safe coupled F02 active-record/fingerprint and F03 ownership/journal transition without rewriting business history; implement/fsync strict bounded journal intent, audit and atomic one-use consumption with safe interruption handling; prove positive disposable recovery and ordinary restart plus adversarial/crash/replay OWN controls. Then qualify the preserved sender and run the specified final integrated wire, causal, stress, accounting, runtime and historical campaigns. No result in this report substitutes for these obligations.
