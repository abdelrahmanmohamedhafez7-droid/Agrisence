# CP04 targeted correction — BLOCKED, not a final acceptance

Directive 05 entry: `72f23bf90bee5f4e4ff78526ad5ff6a1535b457b`.
Original source pins: `cp04_restore.py` blob `833a7e36521631781657f5a721cb08e24147702e`, SHA256 `032f0cc8a59ccccf8ca5e97c3469842897667c694e74ff458ed73bb8057f3164`; `cp04_backup.py` blob `0b012bd137bcdd544ee1571e94b71357347eb95c`, SHA256 `e255d1892b0e96aab79cb458847bb38f55241b92699fd0d34564e2a4dc96c370`.
Original reproduction and runnable source are in `evidence/CP04-correction/01_original_defect_reproduction.txt` and `repro_original_defect.py`.

## Candidate increment and test results

Candidate code commit `90cfddbd6d862af9dab0260db54ab2d5f6063f1e` adds a versioned SQLite header marker, a common authorization gate, Option A refusal of self-declared divergent reconciliation, and structural-only F02/F03 classification. A fresh equal-current snapshot permits Carol and continues to deny Bob when Bob was already revoked. Pending restored snapshots deny the nine supported protected operations and emit matching denial audits. F02 lease and F03 current-authority refusal were exercised. No production policy is approved.

At that commit the full lane returned **308 passed**, including the two new causal controls and existing CP04 causal campaign, before the additional post-activation regression test existed. Raw receipt: `evidence/CP04-correction/03_full_lane_pytest.txt`. This is not a final lane result and does not establish correction completion.

## Blocking security failure

The equal-current marker records a past comparison, not a live guarantee about the independent current database. Starting from equal source and backup, activate the restore, revoke Bob on the source, and perform the same `op_detail` against both. The current source returns `DENY_MEMBERSHIP_REVOKED`, but the restored copy returns `ALLOW` and the protected record. Thus a later authoritative revocation can be bypassed and the no-cached-authority requirement is not established. The exact intentionally failing test is `tests/parallel/p5_storage_auth/test_cp04_correction_post_activation.py::test_current_revocation_after_equal_current_activation_is_enforced`; actual run exit 1, **1 failed**, raw output `evidence/CP04-correction/04_post_activation_security_failure.txt`.

The header marker also assumes a trustworthy current source and an independently protected fixture lifecycle; it is not a cryptographic defense against a trusted process with unrestricted SQLite access. The code is a development candidate, **not a safe production restore gate**.

## Next action and outstanding work

Design and implement a bounded mechanism that prevents authorization based on a stale activation comparison when current authority changes, including appropriate concurrency/linearization or a proven authority handover/fencing mechanism. Do not treat a caller-supplied "current" source or a single previous digest as a durable live authority guarantee. Add a passing actual-operation test for the reproduced failure, including concurrent revocation and restart, and rerun the affected tests, full lane, CP04 runner and causal campaigns. Re-evaluate F02/F03 applicability. Only after all mandatory correction gates pass proceed to Directive 05 Part B, CP05 closure matrix, full final regression and handoff.

No final CP05 regression, final handoff, bounded acceptance, integrated acceptance, production approval, or General Central approval is claimed. No merge has been performed.
