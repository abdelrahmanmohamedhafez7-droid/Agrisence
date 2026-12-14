# P8 release-preparation changelog

## Directive 04 — P8 CP02-R1 (current correction candidate)

- Added explicit local-preparation/future-staging configuration profiles, mandatory guarded-attestation settings, strict type/range/placeholder/shell-syntax validation, non-disclosing secret controls, and a complete source-linked key register.
- Bound resource observations to host and cgroup allocation (effective RAM/CPU), retaining the exact P1 C02/C08 floors and C08 per-wheel `UNAVAILABLE` without installation.
- Added actual local Git HEAD/tree/clean-worktree and exact artifact SHA-256 checks plus deterministic result precedence so invalid config cannot be hidden by unavailable resources.
- Updated source-consistent guide/interface docs; preserved the original CP02 manifest and all CP01 history.
- Local evidence: 26/26 CP02/R1 focused controls and 28/28 CP01 regression controls passed. Central’s earlier CP02 18/19 test run and five static assertions are not represented as an R1 test pass.
- Published candidate awaits independent review; no CP02 acceptance, runtime qualification, staging, deployment or official P8 advancement is claimed.

## Directive 03 — `P8_CP02_REPRODUCIBLE_INSTALLATION_AND_STAGING` (historical candidate)

- Added source-linked install/staging preparation, placeholder config template, read-only P1-floor preflight, config validation, local-only security/provisioning design, backup/restore and monitoring/restart/rollback prerequisites, and fail-closed staging gates.
- Pinned P1 documentation and executable identities separately; recorded backend source interface findings and current allocation measurements without qualifying a runtime.
- Independently verified and preserved the supplemental Dec 11 handoff for CP02; reconciled M5-01..05 requirements while retaining CP01's historical unavailable-source observation.
- Recorded 19 focused CP02 controls and 28 CP01 regression tests, exact commands/node IDs/logs/JUnit, initial failed attempts and unrun populations.
- No package installation, recovery, runtime qualification, model execution, service/database/network action, staging, deployment, integration, merge, official P8 update or physical actuation.
- CP02 candidate awaits independent Central review; CP03 remains unauthorized.

## Directive 02 — CP01 R1 (historical)

CP01 R1 corrected duplicate-node and trusted repository identity validation, recovered seven omitted logs, preserved the pre-R1 candidate snapshot, and published the candidate and follow-up receipt only to the execution ref. The bounded suite passed 28 tests. Independent Central later granted bounded CP01 acceptance for subject `1e7880fb94c1114c6f06cf39a3ba97c8210e618c`. Its immutable manifest and digest remain preserved under `evidence/P8-CP01/`; see `INDEPENDENT_ACCEPTANCE.json`. CP01 did not accept runtime, M5, integration, deployment or release.
