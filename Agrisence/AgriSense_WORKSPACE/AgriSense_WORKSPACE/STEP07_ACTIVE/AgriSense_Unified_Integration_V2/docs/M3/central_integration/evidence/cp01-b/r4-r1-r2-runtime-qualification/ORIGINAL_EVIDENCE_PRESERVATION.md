# Existing-runtime survival and evidence-preservation checkpoint

CHECKPOINT=CENTRAL_CP01_B_R4_R1_R2_EXISTING_RUNTIME_QUALIFICATION

## Immediate result

At the requested existing attempt root, the root itself, `a3-runtime`, `a3-runtime/runtime`, and `a3-runtime/evidence` were all absent at inspection. The originally cited runtime build transcript, build exit file, both private candidate-runtime reports, source-archive manifest, and native-linkage output were therefore not available for fresh hashing, ownership inspection, permission inspection, or byte-level preservation. No absent file was recreated, and no runtime was searched for elsewhere or substituted.

`runtime-survival.json` records the actual absence, current authorized branch/remote identity, exact historical source head/tree, current corrective execution base, surviving published digests, and the distinction from the older `arena-fresh-continuation` attempt. That older attempt's published sanitized build transcript and qualification artifacts remain in place and verify against their existing manifest, but they are **not** evidence for the 85b6b11 R4-R1 build and were not copied as if they were.

## Surviving R4-R1 publication

The existing `r4-r1-actual-verification/` subtree remains unchanged from the required continuation head and its `PUBLISHED_SHA256SUMS` verifies. It contains the build-plan/progress records, corrected candidate-runtime policy control record, the first and corrected private report digests, exact native observations as previously measured, runtime-freeze/build-tool-freeze identities, the malformed 63-character recipe-pin finding, and the no-application-execution boundary. These are screened published observations; they do not replace the missing original transcript/report bytes.

Recorded current-attempt values retained by those published records include build command exit 0, build transcript digest `212441460757cdc6977402a92bf203e3d1bf9e1f8d07a04ae074d6a5779b1bb3`, first/corrected candidate report digests `6a78512a1ed5e346845984954588a4c01f9aabfd2bb236a1e9199733e2ada016` and `9fb2519db3a5f4984e66b7c2b8ae32944a2f23548f69e04ec12152bb29c66771`, and native-linkage digest `eca9032e4f0990268a8fcfdc922a47c453f47cff4467894f03d18df4200b4e07`. The last corrected report had four mandatory digest failures (interpreter, libcrypto, libGL, libGLX); the qualified native candidate was rejected. These historical failures remain unchanged.

## Preservation boundary

No binaries, archives, virtual environments, native libraries, caches, databases, models, credentials, authority secrets, or private keys are tracked. The available screened historical derivative subtree was checksum-verified in place. The new evidence records the unavailable current attempt explicitly rather than fabricating original outputs or inferring successful provenance from a digest string.

Runtime-only qualification cannot proceed without the exact surviving existing runtime and attributable original build evidence. Do not reconstruct it: `ADDITIONAL_RUNTIME_RECONSTRUCTIONS=0`. Do not start application code or tests. Continue only feasible non-application policy, source-review, and harness-control work within this new evidence subtree.
