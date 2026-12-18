# GC-S10 — final return to General Central

Branch `arena/92fe256e-agrisence`, non-force. No merge, no deployment, no physical
actuation, no authority activation, no protected-ref advancement.

| identity | value |
|---|---|
| entry head (as received) | `5711ff15a8960334999325c7b516cd37855af524` |
| checkout content at CP00 | byte-identical to `5711ff15` (tree `65065b16…`), local pointer was stale at the F05 base |
| tested executable head | `29ed5b7d66ea7443d9a94b710e7ab59599199528` |
| tested executable tree | `5d8c631c6dcca9fc99d525c9247fd9c686680db8` |
| final published head | fixed by the push readback |

## Section 9 ledger

```
ENVIRONMENT_SURVIVAL=REPOSITORY_RECOVERED_FROM_PUBLISHED_REF
REPOSITORY_RECOVERED_FROM_PUBLISHED_REF=TRUE (no content lost; verified byte-identical)
PREVIOUS_RUNTIME_SURVIVAL=ABSENT (all three p1s04 roots missing)
PREVIOUS_C13_IDENTITY_VERIFIED=FALSE (payload gone; not claimed by measurement)

REPLACEMENT_RECOVERY_REQUIRED=TRUE_BUT_NOT_STARTED
REPLACEMENT_TARGETS_STARTED=0
REPLACEMENT_LAST_STAGE=NONE
REPLACEMENT_C13_FINGERPRINT=NONE
REPLACEMENT_EXPORT_VERIFIED=FALSE
REPLACEMENT_A06_RESULT=NOT_EXECUTED
   reason: the accepted P1 controller needs its locked archives/wheels and a
   CPython 3.12.12 base; neither exists in this allocation. Spending the single
   conditional replacement on a target that cannot reproduce the tuple would buy
   nothing. GC_S10_SINGLE_REPLACEMENT_IF_CONFIRMED_LOST_01 remains unconsumed.

DEVICE_ACTUAL_AUTHENTICATED_POSITIVE=EXECUTED_THROUGH_THE_ACCEPTED_F04_VERIFIER
   (challenge -> TransportEvidence -> verify() -> single-use attestation -> admission)
DEVICE_LIVE_TLS_BROKER_LEG=NOT_EXECUTED (no broker binary, no Paho, install prohibited)
DEVICE_ACTUAL_CAPABILITY_SCOPE=ENFORCED (authoritative farm/plot from the live F03
   authority + G01 binding; declared scope must equal it; hand-built label refused)
DEVICE_REVOCATION_ENFORCEMENT=ENFORCED (revocation, supersession, credential rotation,
   single-use attestation, durable binding revocation)

BACKUP_DATABASE_FAMILY_REFUSAL=EXACT (version + table set + normalized DDL)
BACKUP_FOREIGN_KEY_REFUSAL=TRUE (pinned source and artifact)
AUTHORITY_ALLOCATION_PROVENANCE=ENFORCED (private 0700 owned canonical dir + marker;
   restored artifact cannot become live by configuration)
RESTORED_AUTHORITY_ACTIVATION_REFUSAL=TRUE (unconditional; asserted without 'or True')

MIGRATION_DURABLE_SNAPSHOT_SET=TRUE (in-allocation snapshots + fsynced journal v2)
MIGRATION_ACTUAL_INTERRUPTION_RECOVERY=PASS (separate process died after a committed
   domain; every domain restored to its pre-migration logical digest)
MIGRATION_RECOVERY_FAILURE_CLOSED=TRUE (missing/corrupt snapshot -> durable block,
   allocation refused at the application boundary)

COORDINATED_ALL_DOMAIN_BACKUP=PASS (application, g01-authority, f02-registry, f03-ledger)
COORDINATED_VERIFIED_RESTORE=PASS (isolated, exact membership, no activation)
LOGICAL_HISTORY_CONSERVATION=PASS (revoked + active bindings, audit count, app rows)

A6_ACTUAL_CONNECTION_COVERAGE=NOT_EXTENDED (new snapshot/backup/restore/recovery opens
   are still direct; reconciler conserved, not redesigned)
A6_NATIVE_QUALIFICATION=FALSE
A6_INT_01=IMPLEMENTED_CANDIDATE_HOST_TESTED_NOT_NATIVE_QUALIFIED
A5_R1_Q02=NOT_QUALIFIED

CROP_SESSION_OWNERSHIP=IMPLEMENTED (schema v7, membership-derived, lifecycle, audited)
NESTED_RESOURCE_ISOLATION=ENFORCED (id is never a scope claim; cross-tenant 403)
S06_AFFECTED_NONPASS_DISPOSITION=PARTIAL (class E reproduced and named: ML runtime
   absent from this host; classes C and F remain open; no failure list fabricated)
A6_G01_G17_LEDGER=UNCHANGED_FROM_S08 (A06 MET; A6_INT_01 open)
R25_G01_DISPOSITION=DEVICE_AUTHENTICITY_AND_STORAGE_CORRECTED; COORDINATED_BACKUP_AND
   CROP_SESSIONS_DELIVERED; A6_INT_01 AND A5_R1_Q02 OPEN
R25_G02_RESIDUAL=OPEN

G01_INTEGRATED_QUALIFICATION=FALSE (no native runtime)
G01_CANDIDATE_READY_FOR_CENTRAL_REVIEW=TRUE

TESTED_EXECUTABLE_HEAD=29ed5b7d66ea7443d9a94b710e7ab59599199528
TESTED_EXECUTABLE_TREE=5d8c631c6dcca9fc99d525c9247fd9c686680db8
FINAL_PUBLISHED_HEAD=recorded in PUBLICATION_RECEIPT.md (docs-only successor of the tested head)
FINAL_PUBLISHED_TREE=recorded in PUBLICATION_RECEIPT.md
PROTECTED_REFS_UNCHANGED=TRUE (main d80f903e, arena/b7904c38 3649cc69, arena/803721a2 cf6ec596)
PUBLICATION_VERIFIED=TRUE (authenticated ls-remote readback; see PUBLICATION_RECEIPT.md)

G01_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW
G01_AUTHORITY_ACTIVATED=FALSE
PHYSICAL_ENABLEMENT=FALSE
GATE_SW_ACCEPTED=FALSE
GATE_FULL_ACCEPTED=FALSE
```

## What changed, in one paragraph each

**Device authenticity.** A label is no longer enough: admission re-enters the accepted
F04 verifier boundary and requires an installed verifier plus a one-time,
environment-bound attestation for that exact context. A hand-built context that merely
claims a broker channel is refused, a replay is refused, and the positive now executes
through the verifier. The live TLS broker leg is not executed and not claimed.

**Backup.** D01–D04 are closed with executed refusal controls: exact family identity,
foreign-key refusal, no zero-version restore, mandatory trusted manifest identity, and
allocation provenance that also stops a restored artifact becoming live.

**Migration.** Detection became recovery: durable in-allocation snapshots, a fsynced
journal, an exclusive lease, per-database quiescence, restore-then-verify, and a
durable closure when anything is missing or corrupt. Proven with a real separate
process dying after a committed domain.

**Coordinated backup.** One manifest over all four domains with exact membership and
per-domain identities, an isolated verified restore, and no activation.

**Crop sessions.** The requirement Central rechecked is implemented as the minimum:
persisted identity, membership-derived ownership, lifecycle, nested selection and
cross-tenant refusal, with no scheduling behaviour and no second farm/plot authority.

## Honest blockers

1. No native qualification — the qualified runtime is gone from this allocation and a
   replacement cannot reproduce the accepted tuple with what is present. Zero of the
   one authorized replacement target was consumed.
2. The live broker/TLS carrier is not executable here, so the device positive proves
   the verification and admission boundary, not a real broker connection.
3. A6/A5 are not advanced: the reconciler is conserved, the new paths are not yet
   observed by it, and neither A6_INT_01 nor A5_R1_Q02 is natively qualified.
4. S06 classes C and F remain open; class E is named rather than excused.
