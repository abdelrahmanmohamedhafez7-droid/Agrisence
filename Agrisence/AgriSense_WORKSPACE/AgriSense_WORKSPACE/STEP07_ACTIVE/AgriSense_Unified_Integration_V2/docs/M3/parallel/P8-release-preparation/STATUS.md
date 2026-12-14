# P8 release-preparation status — CP02-R1

**Checkpoint:** `P8_CP02_R1_CONFIGURATION_RESOURCE_AND_IDENTITY_CORRECTION`
**Disposition:** `CP02_R1_CORRECTION_CANDIDATE_PENDING_INDEPENDENT_CENTRAL_REVIEW`
**Execution ref:** `refs/heads/arena/21be6054-agrisence`
**Official P8 ref:** not advanced by CP02
**CP01:** bounded independent acceptance remains historical; accepted subject `1e7880fb94c1114c6f06cf39a3ba97c8210e618c`, tree `ffd2eb8742d01d342e68d797d6a7b5f9e9b4abc8`. Original manifest bytes/digest preserved in `evidence/P8-CP01/`.

## Delivered in this preparation candidate

- Source-linked M5 requirement reconciliation based on the independently verified Dec 11 Central master handoff; its CP02 identity is recorded separately without erasing CP01's historical unavailable-source observation.
- Distinct P1 documentation/evidence/executable identities; source-linked install template and read-only C02/C08 host preflight.
- Source-known configuration and placeholder-secret validator with loopback/local-only constraints and non-disclosing output.
- Local-only staging/security/provisioning design; storage/WAL-safe backup, monitoring/restart and rollback prerequisites; fail-closed future qualification gates.
- 19 focused synthetic/unit controls and 28 CP01 inventory-verifier regression tests, with actual interpreter/commands/node IDs/logs/JUnit, failed-attempt history and unrun scope recorded in `evidence/P8-CP02/`.

## Bounded result and limitations

- Current allocation is `/usr/bin/python3` 3.11.2, Linux x86_64/glibc 2.36. Read-only resource measurements show C02 thresholds and C08 starting disk floor passed at the observation; per-wheel C08 free space is unavailable because no wheel install was run. Overall resource preflight is `UNAVAILABLE`, not qualification.
- 19/19 focused CP02 unit controls and 28/28 CP01 inventory-verifier regressions passed. The initial test/runner failures are preserved with their corrections; see `TEST_EXECUTION_RECORD.json`.
- `HANDOFF_MANIFEST.json` inventories the CP02 candidate (78 listed files, 2 self/digest exclusions); `evidence/P8-CP02/manifest_identity.txt` carries its digest. It is not a final M5 release manifest.
- No install, native recovery, runtime qualification, model inference, broad backend regression, server/worker/broker start, secret lookup, database operation/restore, external connection, staging or deployment occurred.
- M5-01 remains blocked pending approved complete lock, clean install, exact native/model identity, real model/full tests and OS scope. M5-02 remains integration/owner pending for hosting/reachability, auth/TLS/ACL/secrets, data/DB/retention/RPO/RTO, restore, monitoring/restart and actual staging.
- P1 native Windows recovery, RT02/consuming-allocation qualification, F04/F05 and G01/G02 remain open. No full M5, Gate SW/Gate FULL, final release, production or physical acceptance claim is made.

## Authorization boundaries

CP02 is the only checkpoint currently authorized. CP03, native recovery, actual clean-host qualification, staging/deployment, central integration, merge and physical actuation remain unauthorized. The Central handoff's historical prompts do not change this boundary.

## Directive 04 / CP02-R1 correction result

- Corrected explicit configuration profiles, required guarded-startup values, strict type/value/placeholder/syntax checks and full source-linked key register. Secret values are neither emitted nor treated as verified credentials.
- Host measurements now include effective allocation-bounded RAM/CPU and cgroup observations; P1 C02/C08 floors are unchanged. Current R1 C08 per-wheel 768 MiB remains `UNAVAILABLE` / `NOT_EXECUTED`; no package installation was performed. Distribution/kernel observations do not generalize historical Debian qualification.
- Added actual local Git HEAD/tree/clean-worktree and exact artifact SHA-256 verification; CLI precedence prevents invalid config from being hidden by unavailable observations.
- R1 local CP02 controls: **26/26 passed**. Accepted CP01 regression: **28/28 passed**. Central's earlier CP02 18/19 run and later five static source assertions are distinct and are not reported as R1 suite evidence.
- The Dec 11 handoff remains unmodified; a sanitized literal-pattern public-repository sensitivity review found no credential/private-key/email indicators. This was a scoped scan, not a full security audit.
- CP02 manifest bytes/digest and CP01 history preserved. R1 awaits independent Central review. Official P8 remains unchanged; no CP02 acceptance, runtime qualification, staging or deployment claim.

Evidence: `evidence/P8-CP02-R1/`.
