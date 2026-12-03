# Existing-runtime qualification policy — prospective correction

CHECKPOINT=CENTRAL_CP01_B_R4_R1_R2_EXISTING_RUNTIME_QUALIFICATION

## Policy correction

The prior `candidate_runtime_preflight.py` made seven historical native SHA-256 values a mandatory identity gate. That was incorrect for the four candidate outputs explicitly authorized by Central: a source-built interpreter, libcrypto, libGL and libGLX need not be byte-identical to historical builds. The recorded historical values remain comparison evidence, not acceptance pins.

The four Central-authorized observations are **anchors to remeasure**, not values to copy into a PASS report. The exact existing files must be hashed again. Any difference from those observations is a blocker. No binary may be repaired, rebuilt, substituted, or selected from another attempt to force a match. libssl, SQLite, zlib, the `.pth` file, and all other fixed requirements retain their exact required identities.

A matching candidate fingerprint set is only one layer. It is not runtime qualification. The entire independent list in `qualification-policy-v2.json` must pass, including source provenance, actual archive/build attribution, ELF/SONAME/linkage, suppressed startup, exact `.pth`, live package state, live dependencies, CPU-only/CUDA state, OpenCV/GL compatibility, and re-entry. Only then may a fresh, candidate-bound application authority be measured. Historical binary equivalence remains `NOT_ESTABLISHED`.

## Source provenance review

The immutable Git object for build source `85b6b11d64d56d188874e53611535b3c0f3f8594` exists locally and resolves to tree `883e149939b452d4dd2dbead3a7a164edcb1c597`. The four tracked runtime recipes in that commit match the reviewed historical digests, including the corrected 64-character `build-python.sh` digest. The R4 entry is an ancestor of the build-source commit.

This proves the immutable candidate source and recipe bytes, but **does not independently prove which bytes the missing runtime process consumed**. The clean detached checkout, attempt marker, source-archive manifest and full build transcript for the R4-R1 attempt are absent in this sandbox. The existing publication retains their previously reported hashes and source identity, but a digest string without the artifact cannot be rechecked. The malformed original `build-python.sh` pin is preserved and is not retroactively treated as passed. Therefore source-attribution qualification is currently blocked; runtime probes must not start until the exact runtime root and attributable originals are available.

## Reviewed prior procedures (read-only)

- `arena-fresh-continuation/execution/procedure/qualify-native-candidate.py`: useful static/runtime qualification structure; its literal `$ATTEMPT_ROOT` and old `checkout-parent/checkout` assumptions require adaptation. It has no R4-specific candidate anchors and is not executed here.
- `.../finalize-native-candidate.py`: prior finalization checks bind to old attempt-002 HEAD/tree, runtime identity and historical authority files; must not be run or reused.
- `.../run-runtime-reentry.sh`: prior reentry sets loader path before startup and records gates, but hardcodes the earlier attempt's paths, runtime root and previous build context; must not be run against this candidate.
- `.../run-authorized-stages.sh`, `.../r2_application-stages.sh`, and the R4-S3 control-only `stage_protocol.py`/`stage_driver.py` were reviewed as design inputs only. Existing source proves an `errexit` propagation defect: a failing `test` in an `&&` list can be exempt from `errexit`, after which an unconditional stage marker writes zero. A new revision will represent producer, logger, wrapper, verifier, postcondition, stage and enclosing exits separately and derive success only from all required zero/pass observations.

No historical script was executed. No app source or canonical proof test was changed. No A1 filesystem path was spoofed. No runtime reconstruction or application execution occurred.

## Current disposition

The exact existing attempt root and its runtime/evidence descendants are absent. The qualification policy is corrected in this additive revision, but this does not create the runtime or prove source attribution. Continue non-application-only policy/harness work; do not start interpreter, pip, framework, application, DB or test processes. Runtime-only reentry is blocked until the same existing runtime and original attributable evidence survive in an authorized workspace.
