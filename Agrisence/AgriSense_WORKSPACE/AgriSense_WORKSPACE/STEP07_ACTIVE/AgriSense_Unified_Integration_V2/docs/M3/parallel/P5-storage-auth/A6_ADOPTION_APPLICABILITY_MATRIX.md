# A6 Adoption Applicability Matrix (A6_INT_01 over CP02 artifacts)

**Classification:** bounded verification; A6_INT_01 is **NOT** globally closed.
**Pins:** `A6_ACCEPTED_EXECUTABLE=400b2919049194a554a9699429a2dee397d61660`,
`A6_FINAL_HANDOFF=0b811b56c9562f3ae88758ce0630d3b4ad4f0a7c`,
`G01_DECISION_PACKET.md` blob `738de8a24ffca44f31e10f56493ef2d64bd38e22`,
`A5_A6_PREDICATES.md` blob `8442d3289bf11968e82d0f304a012ab25a8c5ea9`.
**A6_INT_01 status:** `OPEN_BLOCKING_APPLICABLE_REUSE` (unchanged).
**B23:** `B23_SPECIFIC_NEGATIVE_CAUSE = NOT_ESTABLISHED` (kept distinct; not
conflated with A6 reconciliation).

## Seven strict predicates (verbatim, not renumbered)

| # | Predicate |
|---|---|
| P1 | Authorized test-local exceptions only. |
| P2 | Every authoritative open failure fails. |
| P3 | Missing authoritative attestations fail. |
| P4 | Exact identity and outcome correspondence. |
| P5 | Duplicate, contradictory, malformed and unmatched records fail. |
| P6 | Every material invalid record affects the verdict. |
| P7 | Parent/child attribution and population conservation. |

## Applicability matrix — CP02 artifact kinds

`applicable` = a real CP02 enforcement control exercises the predicate on that
artifact kind; `n/a` = explicit not-applicable with reason (in
`cp02_a6_adoption.APPLICABILITY_MATRIX`).

| Predicate | case records | runner JSON | JUnit XML | causal campaign | revocation records | audit rows |
|---|---|---|---|---|---|---|
| P1 | applicable | applicable | applicable | applicable | n/a | n/a |
| P2 | applicable | applicable | applicable | applicable | applicable | applicable |
| P3 | applicable | applicable | applicable | applicable | applicable | applicable |
| P4 | applicable | applicable | applicable | applicable | applicable | applicable |
| P5 | applicable | applicable | applicable | applicable | applicable | applicable |
| P6 | applicable | applicable | applicable | applicable | applicable | applicable |
| P7 | applicable | applicable | applicable | applicable | applicable | applicable |

(P1 not-applicable reasons: revocation records have no test-local exception
surface; audit rows record decisions, not test exceptions.)

## Enforcement controls (`cp02_a6_adoption.run_enforcement_controls`)

Verified by `test_cp02_a6_adoption.py`:

- Positive: a clean attestation set passes all seven.
- P1: a declared `authorized_exception` is honored.
- P2: an authoritative open failure fails the verdict.
- P3: a missing attestation fails.
- P4: an identity/outcome mismatch fails.
- P5: a duplicate record id fails.
- P6: a material malformed record fails.
- P7: population mismatch and dangling parent attribution fail.

All negative controls fail the verdict; positive passes.

## Reconciliation of actual CP02 case records

`reconcile_actual_cp02_case_records` maps the 75 executed case records to
attestations (case name → expected/actual reason, `attested` iff one audit row,
grouped by control prefix `t01..t07`/`aux`). Result: **passed** (population 75,
group counts conserved, no P1..P7 violation). Tampering one record flips the
verdict and reports `P4`.

## Not closed by CP02

- `A6_INT_01` remains `OPEN_BLOCKING_APPLICABLE_REUSE` (Central determination).
- A6 `A6-D03..D07` remain owner-pending; `A6-G01..G17` identities preserved.
- B23-specific negative worker-cause probe is distinct and unchanged
  (`NOT_ESTABLISHED`).
- No production evidence; CP02 applicability is bounded to the candidate
  artifacts/runners/evidence.
