# A7-CP01-R1-G01 evidence reconciliation

Additive, evidence-only. Nothing here is a new execution, a new measurement or a correction of history.

## Scope and entry state

Entry HEAD was `9e9bab68993451aaa09f754048a5ea2ba8116492`, tree `cfed168937fb89b01a19d8e16c08ed2e7c30cfc1`, parent `1937222e0a02c1e356be558e373df91ab9ed3f49`; 40 commits and 224 A7-only cumulative paths from baseline `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d`, 0 out-of-scope. The previously assigned private checkout and runtime did not survive, so a fresh ordinary private clone of the published branch was made for this read-only work. Every previously reported temporary path was absent: the executed checkout, the reconstructed runtime, the successful focused run root, the qualification-probe root, the failed-candidate run root, the run-root-refusal location, the earlier private checkout and runtime, and the provisioner's root pointer. See `entry_verification.json`; no runtime was reconstructed and nothing was re-executed.

Published evidence and source manifests were verified from committed objects: `r1_g01_runtime_recovery` 8/8 files and manifest `417234e4…0e8d`; `r1_g01_process_identity` 6/6 and `27c3f83d…da64`; `r1_supported_configuration` 16/16 and `1fd7d0cc…832f`. All four executed source files are byte-identical at HEAD and at candidate `4c53989`.

## Findings

**E01 — historical post-execution integrity: UNAVAILABLE_WITH_EXPLICIT_INVENTORY.** `execution.json` carries only `integrity.repo_pre` and `integrity.runtime_pre`. The post-execution lines existed in the private run root, which is gone. They cannot be copied from the pre-execution record, and current branch cleanliness is not historical evidence, so the record stays `HISTORICAL_POST_EXECUTION_RECORD=UNAVAILABLE`. Surviving corroboration is the immutable published manifest, the recorded control outcomes and exits, and the published negative traceback.

**E02 — runtime fingerprints: PARTIALLY_RECONCILED_WITH_UNRESOLVED_DIGEST_DOMAIN.** The three values live in different digest domains, and this is established from the procedures that produced them, not assumed:

* `0e962762…3b784` is the plain SHA-256 of the `identity_freeze.json` file, measured before and after execution. Covered by the wrapper's `sha256sum`/`cmp` pair.
* `455d4751…62e8` is the SHA-256 of the sorted `sha256sum` listing over all regular files under `toolchain/`, `plugin/` and `pylib/` — a hash of hashes that depends on relative paths and file count.
* `a063bb48…0da` appears only in `README.md` prose. No generating command, aggregation rule or preimage was published, and it matches no published file digest.

So they should not be expected to agree, and none is preferred. Only the first is a digest of a named artifact. None can be recomputed because the runtime root is gone. The README's unqualified wording ("frozen … 9 native/archive files and 511 Python files, identity SHA-256 a063bb48…, reproduced identically before and after") conflates the freeze-record digest with the inventory aggregate; that wording is a documentation limitation, not a detected identity mismatch, and this package leaves the historical README untouched.

**E03 — failed attempts: PARTIALLY_RECOVERED_WITH_EXPLICIT_LIMITATIONS.** The run-root refusal (exit 65, before any broker), the `d3f5fd2` run with 12 passed / 2 failed (positive-only `KeyError`, transient replacement `argv` race), and the corrected `4c53989` run are documented only narratively in the earlier README; their transcripts, `controls.json`, tracebacks and exits did not survive. The one genuine recovery is source-level: `recovered/d3f5fd2_to_4c53989_source_correction.diff`, generated from committed Git objects (2 files, +11/−3, no secret patterns). It shows the fixes, not the observed failures, and no failure is attributed to the corrected candidate.

**E04 — build and execution record completeness: PARTIALLY_RECOVERED_WITH_EXPLICIT_LIMITATIONS.** Recovered from committed sources: provisioner blob and digest, both archive digests, compiler/make/Python/host identities, seven native artifact digests, twelve observed distributions, private import locations, TLS 1.3 cipher capabilities, the qualification-probe summary, the fourteen control statuses and durations, all recorded exits, and the published isolation listing. Lost: the provisioner transcript with build flags and per-step exits, download/checksum command output, pip install output and wheel provenance, the original freeze input, and the probe's own pytest/isolation output. The source-based recovery procedure (`../G01_RUNTIME_RECOVERY.md`) remains the durable bootstrap; it is not an execution transcript and not an automatically fail-closed bootstrap, and the pins plus `RECORD` digests are not a transitive lock.

## Screening

This package contains no credentials, keys, synthetic passwords, tokens, runtime binaries, archives, environments, databases or owner data. The recovered diff was screened for secret patterns (none found). All JSON here is derived from committed artifacts and states the file's own limitations; it contains no new claims about observed execution.

## Limits

No artifact was re-measured, no fingerprint recomputed, no test or broker started, and no runtime reconstructed. Historical binary equivalence and full transitive reproducibility remain unproven and are not asserted here. G01's accepted technical result is unchanged; this package addresses evidence completeness only.
