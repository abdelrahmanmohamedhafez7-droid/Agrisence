# P8 bounded release-preparation status — Directive 09

**Current disposition:** `P8_BOUNDED_RELEASE_PREPARATION_COMPLETE_PENDING_INDEPENDENT_CENTRAL_REVIEW`. Part 0 safe recovery and Part A CP04 finite closeout passed. The bounded CP05 handoff candidate `e604992266f8b2ab1b2f5ddacdd062c8679dc5b1` was authenticated and read back with all 375 manifest paths verified; official P8 remains unchanged. CP04/CP05 formal acceptance, M5, Gate SW/FULL, runtime qualification, production release, deployment, merge/tag, Central integration, and physical commissioning are not claimed.

## Identity and protection

- Session execution ref: `refs/heads/arena/21be6054-agrisence`. Recovered entry subject: commit `c1bcc253974691e0118d96453bb81d928b82bd27`, tree `06e34ade1f0dfcc29470429c3631a31d57b8ba5c`, parent `c9a8f9515e1dad7ab8e7bb6a2be3d4e55c204c62`.
- Official P8 ref `refs/heads/parallel/p8-m5-release-preparation` remains at `629ea02f6af32b5ebeeaf288c84c258a7fed4a95`; no advancement is authorized.
- Safe recovery record: [D09 recovery attestation](evidence/P8-CP04/directive-09-attempt-04/D09_RECOVERY_ATTESTATION.json). It documents the separate isolated worktree, exact subject, file preservation and read-only ref checks.

## Directive 09 closeout

- CP04's historical attempt-12 result remains historical. Directive 09 runs, including initial incomplete environment attempts, are separately retained under `evidence/P8-CP04/directive-09-attempt-*/`; nothing was overwritten.
- Part A record: [D09 CP04 closeout](evidence/P8-CP04/directive-09-attempt-07/D09_CP04_CLOSEOUT.json). All predicates passed, including authenticated readback of candidate `f1b8e9b15865ae616d792c2380109dce220e585e`; its fresh validation report and logs are adjacent. This gate authorizes only bounded CP05 documentation/handoff work.
- CP05 artifacts: [bounded handoff](CP05_BOUNDED_HANDOFF.md), [subset manifest](CP05_BOUNDED_HANDOFF_MANIFEST.json), [closeout record](evidence/P8-CP04/directive-09-attempt-10/D09_CP05_CLOSEOUT.json). Final candidate manifest identity is tracked by the excluded active-manifest receipt; the verified CP05 package subject is recorded above and in the D09 CP05 closeout.
- Authenticated final package readback is recorded in [active manifest identity receipt](evidence/P8-CP04/ACTIVE_MANIFEST_IDENTITY.json) after publication.

## Preserved limits

All nine owner decisions remain pending: `FINAL_DATABASE_ENGINE`, `BACKUP_STORAGE_LOCATION`, `BACKUP_ENCRYPTION_AND_KEY_CUSTODY`, `BACKUP_RETENTION`, `RPO`, `RTO`, `ACTUAL_BACKUP_SCHEDULE`, `PRODUCTION_RESTORE_AUTHORIZATION`, and `DEPLOYMENT_PROFILE`. Separate final release/deployment, merge/tag, external target access and physical commissioning approvals also remain pending. No owner DB, package installation, native-runtime recovery, staging, production deployment, physical actuation, or Central integration is performed. Arena Python is not qualified as the P1 runtime.

The prior Directive 07 snapshot is preserved verbatim as `historical_directive_07_record` in `STATUS.json`; historical accepted CP01–CP03 executable files and evidence are unchanged.


The machine-readable CP05 record is [D09_CP05_CLOSEOUT.json](evidence/P8-CP04/directive-09-attempt-10/D09_CP05_CLOSEOUT.json); it records the Part A authorization basis and leaves final package readback pending until authenticated remote verification.
