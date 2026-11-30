# CP01 Acceptance Record (A2 lane-local)

**Document class:** lane-local acceptance reference created during `A2-CP02`
bounded S4 implementation. Not a historical CP01 evidence file; does not modify
any accepted evidence.

## Central decision referenced

```text
A2_CP01_FULL_GATE=ACCEPTED_WITH_DOCUMENTED_LIMITATIONS
A2_CP01_EVIDENCE_FINALIZATION=CLOSED
CP01_TECHNICAL_EVIDENCE=ACCEPTED_WITHIN_BOUNDED_BASELINE_SCOPE
REMAINING_MATERIAL_CP01_BLOCKERS=NONE
A2_CP02=AUTHORIZED_BOUNDED_INDEPENDENT_S4_IMPLEMENTATION
```

Source: central engineering instruction authorizing CP02 (received in this
session), following independent review and central verification of both CP01
archives.

## Accepted archives (preserved unchanged, verified before CP02 work)

| Archive | Bytes | SHA-256 | Verification |
|---|---|---|---|
| `AGRISENSE_A2_CP01_R2_R2_EVIDENCE.zip` | 50812 | `439e71a38b1d0bb685d6f5529c27ac9f3a69568afbc954df9a79a8f53fdb2f7f` | 33/33 manifested files; archive integrity, CRC, path safety PASS (independent + central reviewers) |
| `AGRISENSE_A2_CP01_EVIDENCE_FINALIZATION_SUPPLEMENT.zip` | 19499 | `0033778ecf0a45828b3302eafb1c4df5e78c0d1183c63125c280d14577aeba67` | 6/6 manifested files PASS (independent + central reviewers) |

Local paths at time of CP02 entry (verify-only, not modified):
`/tmp/agrisence-a2/evidence-r2/AGRISENSE_A2_CP01_R2_R2_EVIDENCE.zip` and
`/tmp/agrisence-a2/evidence-finalization/AGRISENSE_A2_CP01_EVIDENCE_FINALIZATION_SUPPLEMENT.zip`.

## Retained accepted historical limitations (not reopened)

- Original standalone database before-state inventory (`db-state-before.txt`) unavailable.
- Detailed protected-after original record (`protected-after.txt`) unavailable.
- Complete historical literal invocation records unavailable (abbreviated manifest retained).
- Standalone historical post-hoc bidirectional isolation output unavailable (direct run logs retained).
- Standalone typo inventory file unavailable (R1 report §2.2 enumeration retained as equivalent).
- Newly computed transfer hashes do not independently establish historical byte identity of the recovered R1 workers.

```text
A2_ENV_002=DOCUMENTED_HISTORICAL_LIMITATION
INITIAL_DATABASE_FINGERPRINT=UNAVAILABLE
PREEXISTING_DATABASE_IMPACT=NOT_FULLY_PROVABLE
```

No CP01 historical investigation is reopened by CP02. No unavailable historical
record is reconstructed. No shared documentation or audit correction is
performed in A2 (A1 owns shared corrections).
