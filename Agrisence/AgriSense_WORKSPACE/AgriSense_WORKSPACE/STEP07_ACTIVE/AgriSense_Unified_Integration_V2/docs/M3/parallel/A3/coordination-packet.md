# A3 — Coordination Packet (A3-CP01 final finite closeout)

```
LANE=A3
CHECKPOINT=A3_CP01_FINAL_CLOSEOUT_PENDING_INDEPENDENT_AND_CENTRAL_REVIEW
A3_FINAL_CLOSEOUT=AUTHORIZED
SCOPE=SERVER_VALIDATOR_CONSISTENCY_RECOVERY_EVIDENCE_INTEGRITY_BINDING_ONLY

BASE_SHA=d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d
APPROVED_BRANCH=arena/eb780cb6-agrisence
CLOSEOUT_STARTING_HEAD=365f039f6a7fc55e6b18987a2fc6a246aefb5e7c (tree 725aae5b5230568baa032ecf974a8a9314822c61)

PRESERVATION_COMMIT=9d830b728791ece002da470e2c2a08e113719bc2 (item B; tree c3fd45ac28be962700c79184ac620fc7b5521d58)
ORIGINAL_RECOVERY_TRANSCRIPT=runtime-build.log 2,595,860 bytes / 11,466 lines
ORIGINAL_RECOVERY_TRANSCRIPT_SHA256=3e06963719459b379b9d39263a5a71c71e10726f71d3112df7383461449bff4b
ORIGINAL_RECOVERY_TRANSCRIPT_PUBLISHED=YES (unmodified, explicit named `git add -f`, evidence/closeout/recovery/)

RECOVERED_EXECUTABLE=/home/user/agrisence-a3/runtime/venv/bin/python -> runtime/python312/bin/python3.12
RECOVERED_EXECUTABLE_SHA256=3a411c3157e9884bae358f2298d1c6af299e6b17fbf387423cdd40aa6c4c471b
RECOVERED_EXECUTABLE_BYTES=31,457,256  CPYTHON=3.12.12 (main, Dec  1 2026 22:08:47) [GCC 12.2.0]  GLIBC=2.36
RECOVERED_FREEZE_SHA256=75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597 (123 entries, byte-identical)
RECOVERED_PTH_SHA256=2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224
LOCAL_RUNTIME_PREFLIGHT=PASS   PIP_CHECK_EXIT=0
INTERPRETER_BYTE_IDENTITY_WITH_ORIGINAL=NOT_CLAIMED (original native binary destroyed with the previous sandbox)
NEW_NATIVE_BUILD=NO (none performed; the runtime was reused at its exact identities)

TESTED_EXECUTABLE=697f140e8cdc3cb4715f5704aedce6ba84b636c0
TESTED_TREE=507a0e69fd0ba179fdcfffda11ed5e9a77b70d39
BEFORE_INTEGRITY_HEAD=697f140e8cdc3cb4715f5704aedce6ba84b636c0
BEFORE_INTEGRITY_TREE=507a0e69fd0ba179fdcfffda11ed5e9a77b70d39
AFTER_INTEGRITY_HEAD=697f140e8cdc3cb4715f5704aedce6ba84b636c0
AFTER_INTEGRITY_TREE=507a0e69fd0ba179fdcfffda11ed5e9a77b70d39
BEFORE==AFTER==TESTED=YES (snapshots byte-identical apart from snapshot_utc)
WORKTREE_STATUS=CLEAN at every capture

ACTUAL_LOCAL_HEAD=697f140e8cdc3cb4715f5704aedce6ba84b636c0 (this evidence commit; executable unchanged)
ACTUAL_REMOTE_HEAD=697f140e8cdc3cb4715f5704aedce6ba84b636c0 (verified with git ls-remote before and after the push)
REMOTE_MANIFEST_ENTRIES=104
REMOTE_MANIFEST_VERIFICATION=PASS (every listed path present on the remote tree with matching remote bytes;
                                   no missing, no unlisted file, no mismatch)

INCORRECT_BRANCH=arena/eb780cb6-agrisense
INCORRECT_BRANCH_EXPECTED_HEAD=f27007e37a91555530d006f1c78f50c3e5657d0b
INCORRECT_BRANCH_ACTUAL_HEAD=f27007e37a91555530d006f1c78f50c3e5657d0b
INCORRECT_BRANCH_PRESERVED=YES (unchanged; no push, fast-forward, merge, rebase, deletion or rewrite)

FULL_REGRESSION_DISPOSITION=RETAIN_ACCEPTED_R1_AND_R2_WITH_FOCUSED_CLOSEOUT_VERIFICATION
R1_TESTED_EXECUTABLE=30eba22772b9aa792f28ad3cd7b0ce26421bdf1c (6196 passed, 1 skipped, 1 warning)
R2_TESTED_EXECUTABLE=c41657bda0b4a71b4e25022982a78b8dd908a0d1 (89/89 controls)
NEW_COMPREHENSIVE_REGRESSION=NOT_PERFORMED   NEW_MODEL_INFERENCE=NOT_PERFORMED

MANDATORY_SAFETY_PREDICATES=ENFORCED (7/7 members, exact values; aggregate verdict not trusted)
PRAGMA_MAIN_ROW_CONSISTENCY=ENFORCED (exactly one well-formed main row; identity+path agreement)
FINITE_SERVER_CONTROLS=49/49 PASS   AGGREGATE_CONTROLS=121/121 PASS
ACTUAL_SERVER_CONFIRMATION=PASS (PIDs 34428 / 34435, both attestations valid, parent validated)
NONEMPTY_RECORD_RESTART_CONFIRMATION=PASS (150/150/150/28 before and after the restart)
PHYSICAL_ACTUATION=NONE; loopback + disposable private DB + synthetic measured-dose observation only

ENVIRONMENT=FRESH_ISOLATED_E2B_DEBIAN_12_X86_64_SANDBOX
IMAGE_CONTENT_DIGEST=UNAVAILABLE   PHYSICAL_HOST_ATTESTATION=UNAVAILABLE
GENERAL_WINDOWS_LINUX_PORTABILITY=NOT_ESTABLISHED
FIXED_PRIVATE_TMPDIR=ACCEPTED_WITHIN_DOCUMENTED_ISOLATED_SANDBOX_SCOPE

A3_FINAL_ACCEPTANCE=PENDING_INDEPENDENT_AND_CENTRAL_REVIEW
FINAL_COMBINED_RELEASE_RETEST=PENDING
SELF_APPROVAL=NOT_PERFORMED   INTEGRATED_RELEASE_READINESS=NOT_ASSERTED
```

## What changed in this closeout

Three authorised actions, nothing else (`evidence/closeout/executable-difference-closeout.txt`):

1. **A1** — `a3_serve.py::validate_server_attestation` now enforces all seven mandatory
   safety members with their exact values instead of trusting the aggregate `verdict`.
2. **A2** — it now requires exactly one well-formed `main` row in the reported
   `PRAGMA database_list`, identical in `seq` and path to `SQLITE_PRAGMA_MAIN` and equal to
   the expected disposable database that `DB_ENV_VALUE`/`APP_DB_PATH`/`STORE_DB_PATH` name.
3. **Controls** — 32 new finite parameterized partitions in `a3_controls_r2.py`; retained
   R2-06 accepts the member-level reason its mutation now correctly produces.

Plus item B (preservation) and item C (documentation identity correction). The producer was
not modified, no accepted guarantee was weakened, and no other file changed.

## Where the evidence is

| Path | Contents |
|---|---|
| `closeout-findings-resolution.md` | the full closeout record (A, B, C) with actual values |
| `r2-findings-resolution.md` | R2 record, now carrying the corrected chronology of its two integrity snapshots |
| `evidence/closeout/recovery/` | published runtime records: original build transcript, identity, environment, retained integrity procedure |
| `evidence/closeout/integrity-closeout-before.txt`, `-after.txt` | the same-executable integrity pair taken either side of the focused verification |
| `evidence/closeout/control-suite-closeout.json` | 121/121 partitions |
| `evidence/closeout/backend-restart-closeout.json` + `server-attestations/` | the two actual server processes and their attestations |
| `evidence/closeout/logs/` | raw runner logs for the controls and the server scenario |
| `evidence/closeout/executable-difference-closeout.txt` | the diff that proves the common pytest boundary is unchanged |
| `evidence/closeout/execution-commands.txt` | literal commands and observed exits |
| `evidence-manifest.sha256` | 104 file digests, verified against the remote tree |

## Open items for the reviewers

* `A3_FINAL_ACCEPTANCE` and `FINAL_COMBINED_RELEASE_RETEST` remain **PENDING** — this packet
  claims no approval.
* The retained environment limitations above stay as recorded; none was reopened.
* `RT02` and `M3-B-RUNTIME-EXCEPTION-001` keep their original requirements; A1 active, A2
  frozen, A4 deferred. No migration, deployment or physical actuation was performed.

## Evidence map

| Claim | Artifact |
|---|---|
| Entry identities, both refs, divergence, F06 facts | `evidence/r2/entry-gate.txt` |
| Sandbox reset, 82-file survivor reconciliation, fast-forward recovery | `evidence/r2/workspace-reset-and-survivors.txt` |
| Runtime absence at R2 entry | `evidence/r2/runtime-absence-probe.txt` |
| Runtime rebuild: 11 archives, batches, identity, freeze, linkage, preflight, `.pth` | `evidence/r2/runtime-rebuild-r2.txt` |
| Serving-process attestations (both phases) | `evidence/r2/server-attestations/*.json` |
| Initial start, probes, durable write, restart, retrieval, shutdown, persistence | `evidence/r2/backend-restart-r2.json`, `evidence/r2/logs/serve-r2-final.log` |
| 89-control suite, R2 partitions | `evidence/r2/control-suite-r2.json`, `evidence/r2/logs/controls-r2-final.log` |
| R1→R2 executable scope | `evidence/r2/executable-difference.txt` |
| Protected integrity before/after | `evidence/r2/integrity-r2-before.txt`, `evidence/r2/integrity-r2-after.txt` |
| Literal commands and exits | `evidence/r2/execution-commands.txt` |
| Per-item reasoning | `r2-findings-resolution.md`; R2-P1 blocker history in `r2-identity-and-blocker.md` |

## Boundaries honoured

* Only `docs/M3/parallel/A3/**` and `scripts/f02_b3_2_runtime/parallel_a3/**` were written.
* No application, test, requirement, registry, scientific artifact, shared runtime script,
  `.gitignore`, historical evidence, A1/A2/A4 path or V3/V4 document was modified.
* No PR, merge, reset, force-push, history rewrite, migration, deployment or actuation; no
  new remote branch; nothing published to the incorrect branch.
* The R1 results remain attributed to `30eba22` and are not presented as R2 executions.
