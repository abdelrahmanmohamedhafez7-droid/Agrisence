# CP01-R1 final qualification execution record

**Checkpoint:** `P7_CP01_R1_FINAL_QUALIFICATION`
**Date:** 2026-12-14 UTC
**Authorized execution ref:** `refs/heads/arena/f1a30657-agrisence`
**Local branch:** `arena/f1a30657-agrisence` (exact authorized branch; no switch or rename)
**Entry HEAD/tree/parent:** `3649cc69e16ecd49d80ca08a0bf806738a1f888f` / `f41eca13b8091dca88b2c2395d10127f47ee8036` / `e9f8ada7969c141a99df2984c30967f60226b2f1`
**Initial recovery index tree:** `e6c8dcbf1b2b9f2409141c9fc4c68660dd3def09`
**Candidate publication model:** precommit staged candidate; manifest and identity records are generated from final staged bytes. Publication occurs only after candidate-freeze gates; final ref readback is reported in the Directive 04 disposition.

## Recovery and historical evidence preservation

Directive 02's staged CP01 work and R1 additions were retained without restarting CP01. No reset, clean, branch switch, force-push, or destructive rewrite was used. The two exact unexpected three-byte ellipsis files were hash-preserved in `UNEXPECTED_PATHS_RECOVERY.md`, then removed; final allowlist validation covers only the three authorized roots.

The original CP01 test/mutation results and identity records remain historical. Six CP01 log/JUnit artifacts matched their original expected size, SHA-256, Git blob, and mode in `CP01_HISTORICAL_LOG_IDENTITY_CHECK.txt`. The original identity envelope was copied byte-for-byte to its `*_CP01_ORIGINAL.*` records before the active envelope was regenerated. CP01's original 22/22 suite and mutation result are not overwritten or conflated with R1.

The earlier R1 dependency-blocked attempt remains preserved at `r1-dedicated-suite.*`: 45 collected, 31 passed, 0 assertion failures, 14 setup errors, 0 skipped, exit 1 because the then-used interpreter lacked `rfc8785`. The even earlier runner-accounting attempt remains in `r1-attempt-01-*`. These runs are historical and explicitly superseded by the authorized final qualification below; their raw output has not been rewritten.

`git diff --cached --check HEAD` reported exactly three trailing-whitespace lines in the preserved raw mutation output: line 123 of `r1-attempt-01-mutation-probe.stdout.txt`, `r1-mutation-probe.log`, and `r1-mutation-probe.stdout.txt`. They are verbatim `unittest` output and were not normalized. The preserved prequalification patch's three original warning lines and the corresponding final patch warnings were also left byte-for-byte unchanged in their source evidence.

The original recovery sidecar `R1_RECOVERY_EXPORT.patch` is preserved byte-for-byte: 537,018 bytes, SHA-256 `c3a72514efc55ed55335dacfe360d4a26f36489cb9e11bb7557d1a8ce56d701b`. It independently reconstructs the prior prequalification staged tree `c075f14ec80ddc2c239918bc29abceec63604fed` from entry HEAD. Its three original trailing-whitespace warnings remain untouched. A separately named final-qualification recovery export is generated for the completed staged subject; both sidecars stay untracked and excluded from the candidate and manifest.

## Exact authorized dependency unblock

The only dependency unblocked was `rfc8785==0.1.4`, exactly as pinned in the P1 recovery lock. The owner-approved `rfc8785-0.1.4-py3-none-any.whl` was verified as 9,240 bytes with SHA-256 `520d690b448ecf0703691c76e1a34a24ddcd4fc5bc41d589cb7c58ec651bcd48` before installation. It was installed with `--no-index --no-deps` into `/tmp/p7-r1-final-qualification/venv`; no global install, unrelated package, dependency repin, substitute serializer, or canonical-runtime rebuild occurred.

Runtime identity is captured in `r1-final-qualification-runtime.txt` and dependency provenance in `r1-final-qualification-dependency.txt`: private interpreter `/tmp/p7-r1-final-qualification/venv/bin/python`, Python 3.11.2, Linux x86_64/glibc 2.36, `rfc8785` 0.1.4 imported from that venv. Classification is `BOUNDED_P7_PURE_PYTHON_DEVELOPMENT`, not canonical runtime qualification.

## Final dedicated CP01-R1 suite

Exact command from the active root, with bytecode writes disabled:

```sh
PYTHONDONTWRITEBYTECODE=1 /tmp/p7-r1-final-qualification/venv/bin/python scripts/parallel/p7_alerts_notifications/run_tests.py --junit docs/M3/parallel/P7-alerts-notifications/evidence/R1/r1-final-qualification.directive04.junit.xml
```

Result: **45 collected; 45 passed; 0 failures; 0 errors; 0 skipped; runner process exit 0**. Fresh stdout, zero-byte stderr, and JUnit are preserved at `r1-final-qualification.directive04.stdout.txt`, `.stderr.txt`, and `.junit.xml`; exact byte counts and SHA-256 values are recorded in `r1-final-qualification-execution.txt`. The 45 consist of the original 22 CP01 tests plus 23 R1 tests. No test was weakened or skipped.

The first capture's calling `functions.bash` tool reported exit 1 even though the explicit captured runner exit, stdout summary, and JUnit all reported 0. This discrepancy is disclosed, not hidden. A second direct runner invocation independently returned process and shell exit 0, with 45 passed and zero failure/error/skip counts; its outputs and hashes remain under `/tmp/p7-r1-final-qualification/exit-discrepancy-check/` so the first final capture and preserved historical outputs were not overwritten. See `r1-final-qualification-exit-reconciliation.txt`.

## Causal mutation controls and unchanged source

The two prior causal campaigns were verified against the unchanged final executable source and reused without mutating the candidate again. Their baseline, intended mutant, and restored JUnit counts were checked individually; original/restored adapter and seam hashes match the current source, and the runner hash also matches the restoration record. Both campaigns passed the intended sequence: baseline PASS → intended assertion-failing mutant → byte-identical restore → restored target PASS.

1. `candidate_identity`: `test_adapter.AdapterTests.test_candidate_key_matches_contract_vector`; intended candidate-vector assertion failure.
2. `trusted_scope`: `test_r1_seams.R1ScopeTests.test_each_scope_dimension_mismatch_is_rejected`; intended `farm_id` mismatch assertion failure.

The preserved mutation log SHA-256 is `1c8bd58dd1e1507fcd74e956d0459aeae22ce5b1fd172b248bea1ce6dcd84bb3`. These two narrow controls do not establish complete suppression, durable deduplication, or authentication behavior; see `r1-final-qualification-causal-controls.txt`.

Original F01 and F02-C Git blobs were independently verified unchanged in both index and worktree: `iot/f01_contracts.py` blob `33b3d6330de56f6df14e97790a25e30c21a0f45f`, `iot/f02c_contracts.py` blob `c5f32c298fcb751c91b5522e0ab1188ce060d0f5`. No accepted shared F01/F02-C source was modified.

## Authoritative control map and phase boundaries

Directive 04 §5 supplies the authoritative lane-specific definitions for P7-T01–T13. They are now mapped in `REQUIREMENT_MATRIX.csv` and `R1_SOURCE_COVERAGE_MATRIX.md` to the actual CP01/R1 test nodes, partial seam coverage, and explicit gaps. No T row is called a full-control pass. In particular, the two T13 mutation controls are narrow candidate-key and `farm_id` comparison mutants.

CP02 lifecycle work remains pending and unauthorized. CP03 outbox/retry/backoff/restart, CP04 interface/per-node indicator/buzzer work, and CP05 final regression remain pending. External/integrated services/provider and physical qualification were not performed. No production authority, Central integration, merge/PR, live notification, inference, MQTT, or physical actuation is claimed or performed.

## Upstream dispositions

P1-04's direct General Central record at pinned ref `ad830a796473485dc0ca9c15db4dd8ba842e5fb4` is accepted prospectively for its pinned current P1 state only; historical promotion actor/authorization/owner approval remain unestablished and retroactive authorization is not asserted. P1-05's CP09 validation/matrix pass and report candidate-ready for independent acceptance; its separate final acceptance remains pending. P4 CP08 acceptance is bounded to its handoff; project, physical, merge, G03/G04/F05 remain pending. A4 candidate-specific acceptance, general reusable-runner qualification, A5_R1_Q02, and A6_INT_01 remain distinct gates. Exact records and blobs are in `r1-final-qualification-p1-dispositions.txt`.

The Dec 11 source checksum remains verified at 235,553 bytes and SHA-256 `3013e429f08edce9bbd54e3af6df6c496fab397c91abd821700dc06fe8219904`; no additional owner upload is requested.

## Candidate finalization and disposition

The active manifest, active identity envelope, docs-only identity, scripts/tests subtree identities, payload tree, manifest SHA sidecar, allowlist report, and recovery-export check are regenerated from the final staged candidate and independently checked file-by-file. The recovery sidecars are excluded. Detailed values are in `HANDOFF_MANIFEST.json`, `evidence/CP01/EXECUTABLE_IDENTITY.txt`, `evidence/CP01/PUBLISHED_IDENTITIES.txt`, and `evidence/R1/R1_MANIFEST_VERIFICATION.txt`.

At candidate freeze, commit/push had not yet occurred; publication is a separate authorized step after all gates pass. Independent Central acceptance remains pending and no self-approval or full P7/G04 acceptance is claimed. **Exact next acceptance action:** `INDEPENDENT_CENTRAL_FINAL_CP01_REVIEW`. Do not start CP02.
