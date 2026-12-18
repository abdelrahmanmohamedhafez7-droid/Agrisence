# S11-CP05 — qualification and return

Host population (replacement host venv, CPython 3.11.2, SQLite 3.40.1):
`tests/g01/` + 10 adjacent suites -> **414 passed**, 0 failures, 0 errors, 0 skips
(`junit-g01-s11-host.xml`). `tests/g01/` alone: **286 passed**. The 11 new controls are
the D01/D02 corrections.

## Required results

```
REPLACEMENT_TARGETS_STARTED=1
REPLACEMENT_LAST_COMPLETED_STAGE=C04
REPLACEMENT_C13_VERIFIED=FALSE
REPLACEMENT_A06_RESULT=NOT_EXECUTED

TYPE_PRESERVING_CONSERVATION=PASS
MAINTENANCE_ACTUAL_EXCLUSION=PASS

A6_ACTUAL_CONNECTION_COVERAGE=PARTIAL (every managed open now carries the maintenance
   exclusion predicate; the new snapshot/backup/restore/recovery opens are still
   direct and are not yet observed by the A6 population)
A6_NATIVE_QUALIFICATION=FALSE
A6_INT_01=IMPLEMENTED_CANDIDATE_HOST_TESTED_NOT_NATIVE_QUALIFIED
A5_R1_Q02=NOT_QUALIFIED

DEVICE_ACTUAL_CONNECTED_POSITIVE=NOT_EXECUTED (requires the recovered broker client
   and C10; the verifier-attested host positive from S10 is conserved)
DEVICE_CAPABILITY_SCOPE_ENFORCEMENT=ENFORCED (host, unchanged from S10)

G01_AFFECTED_NATIVE_TEST_RESULT=NOT_EXECUTED (no C13 yet)
S06_AFFECTED_NONPASS_DISPOSITION=PARTIAL (class E requires the scientific stack that
   C08 installs; classes C and F open; nothing relabelled)
A6_G01_G17_LEDGER=UNCHANGED_FROM_S08
R25_G01_DISPOSITION=STORAGE_DEFECTS_D01_D02_CLOSED; A6_INT_01 AND A5_R1_Q02 OPEN
R25_G02_RESIDUAL=OPEN

G01_INTEGRATED_QUALIFICATION=FALSE
G01_CANDIDATE_READY_FOR_CENTRAL_REVIEW=TRUE
```

`G01_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW`, `PHYSICAL_ENABLEMENT=FALSE`,
`GATE_SW_ACCEPTED=FALSE`, `GATE_FULL_ACCEPTED=FALSE`.

## Precise remaining obligations

1. Finish C05–C13 on `/home/user/p1s10-runtime` (resume the same target).
2. Verify the C13 fingerprint and export manifest, then apply
   `GC_S10_CONDITIONAL_REPLACEMENT_A06_REBIND_01` to the verified literals only and run
   the ten-node A06 collection.
3. Execute the affected G01 population natively, then the connected MQTT/mTLS device
   positive and the crop-routing suite with the real scientific stack.
4. Extend A6 observation to the snapshot/backup/restore/recovery opens.
