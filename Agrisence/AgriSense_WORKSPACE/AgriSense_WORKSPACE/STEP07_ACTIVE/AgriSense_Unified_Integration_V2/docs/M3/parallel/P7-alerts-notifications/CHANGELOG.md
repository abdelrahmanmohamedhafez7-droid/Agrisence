# P7 G04 Alerts & Notifications changelog

## 2026-12-14 — CP01-R1 recovery and initial dependency-blocked attempt

- Continued the existing `arena/f1a30657-agrisence` execution branch from entry `3649cc69e16ecd49d80ca08a0bf806738a1f888f`; did not restart CP01 or begin CP02.
- Added `scripts/parallel/p7_alerts_notifications/r1_seams.py`: five independent scope-claim dimensions are compared only against a separately supplied synthetic fixture context; versioned F01/F02-C evidence proposals remain `unverified_authority`, nonpersistent, and non-dispatchable. No event kind, tenant authority, freshness threshold, recovery, lifecycle, route, provider, worker, or actuation was added.
- Added 23 R1 adversarial test methods and two fail-and-restore causal mutation campaigns. Both campaigns achieved baseline pass, intended assertion failure, byte-identical source restoration, and restored-target pass. The standard-library JUnit runner now records `subTest` failures accurately.
- Initial full dedicated discovery measured 45 tests (22 original CP01 plus 23 R1). That pre-unblock attempt had 31 passes, 0 assertion failures, 14 setup errors, 0 skips, exit `1`; all errors arose because `/usr/bin/python` lacked `rfc8785` at `iot/f01_contracts.py:20`. This is preserved as a historical blocker, not a pass, and is superseded by the later Directive 04 final qualification.
- Preserved the first pre-runner-fix attempt and the dependency-blocked attempt, including stdout, stderr, JUnit, exit codes, runtime identity, mutation outputs, and source hashes under `evidence/R1/`. Historical CP01 logs and their existing SHA-256/Git-blob identities were checked against the original manifest and remain byte-identical.
- Verified the supplied Dec 11 handoff at 235,553 bytes and SHA-256 `3013e429f08edce9bbd54e3af6df6c496fab397c91abd821700dc06fe8219904`; kept the earlier unsuccessful repository/Drive searches as historical evidence. The ten-family source-coverage/acceptance crosswalk is separate from Directive 04’s later authoritative P7-T01–T13 definitions.
- Reconciled upstream scope precisely: P1-04's General Central adjudication is accepted prospectively for its pinned P1 state only; P1-05 CP09 remains pending independent acceptance. P4 CP08's bounded handoff is accepted while project/physical/merge acceptance and G03/G04/F05 remain pending. A4's P12 result is candidate-specific accepted with qualifications; general reusable-runner qualification, A5_R1_Q02, and A6_INT_01 remain separate applicable reuse gates. None is closed or adopted by analogy here.
- Archived the two unexpected three-byte ellipsis paths under `evidence/R1/UNEXPECTED_PATHS_RECOVERY.md`, then removed them from the workspace. Final changed paths remain within the three authorized P7 roots.
- Regenerated the recovery-time identity/manifest envelope from the then-current staged candidate. These identities were subsequently extended with final qualification evidence under Directive 04; that prequalification recovery patch and its historical bytes remain preserved.

## 2026-12-14 — Directive 04 final CP01-R1 qualification

- Unblocked only the P1-pinned `rfc8785==0.1.4` wheel, after verifying the approved 9,240-byte artifact SHA-256 `520d690b448ecf0703691c76e1a34a24ddcd4fc5bc41d589cb7c58ec651bcd48`; installed it with `--no-index --no-deps` into the isolated private venv outside the repository. No repin, global install, substitute, or canonical-runtime qualification.
- Ran the dedicated R1 suite with `PYTHONDONTWRITEBYTECODE=1`: **45 passed, 0 failures, 0 errors, 0 skipped; runner exit 0**. Fresh stdout/stderr/JUnit and dependency/runtime captures are recorded under `evidence/R1/r1-final-qualification-*`.
- The initial test-capture tool exit discrepancy was retained and independently resolved by a second direct invocation that also exited 0 with 45/45; see `r1-final-qualification-exit-reconciliation.txt`.
- Reused both causal mutation campaigns only after verifying restored source identities against the unchanged adapter/seam/runner and checking baseline/mutant/restored JUnit results. Both intended mutants failed, and both byte-identical restores passed.
- Mapped Directive 04 §5’s authoritative P7-T01–T13 definitions to exact test nodes, partial seam results, and limits. No whole-control pass is inferred. CP02 remains unauthorized; CP03, CP04, CP05, and integrated/external/physical qualifications remain pending or not performed as scoped in the matrix.
- Updated active scoped records and regenerated the manifest/identity envelope for the passing candidate. The prequalification recovery patch remains unchanged; a separate final-qualification patch is maintained outside both the staged candidate and manifest.
- Independent Central final CP01 acceptance remains pending. Exact next action: `INDEPENDENT_CENTRAL_FINAL_CP01_REVIEW`.

## Historical CP01 — isolated candidate adapter and bounded evidence

- CP01 added the pure non-dispatchable adapter, 22 standard-library tests, runner, and one candidate-key mutation campaign. The original dedicated suite passed 22/22 after exact source restoration on the recorded substitute runtime. Preserve `evidence/CP01/CP01_EXECUTION_RECORD.md`, `RECOVERY_AND_RESTORE_RECORD.md`, original JUnit/logs, and CP01 identity files as historical evidence; R1 does not rewrite those execution results.
- At the initial CP01 scope check, the Dec 11 handoff was not mounted and repository/Drive searches were unsuccessful. `evidence/CP01/DEC_11_SCOPE_CHECK.md` preserves that historical record and now records the later checksum-verified local source; the former unresolved disposition is superseded.

## Current gate

The dedicated CP01-R1 suite passed 45/45 in the specifically authorized bounded Python development runtime. Independent Central final CP01 review remains pending; no full P7-T control pass, canonical runtime qualification, CP02 execution, production operation, Central integration, live delivery, merge/PR, or physical qualification is claimed or performed. `CP02_AUTHORIZED=false`.
