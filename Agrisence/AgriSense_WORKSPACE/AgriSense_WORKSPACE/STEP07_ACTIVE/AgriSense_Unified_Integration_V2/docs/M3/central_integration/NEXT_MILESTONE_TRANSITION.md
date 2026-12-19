# Transition preparation — next governing integration and software-release milestone

**Purpose.** Hand the G01–G06 programme over in a state the next milestone can start from without
re-deriving anything, and without inheriting an undocumented assumption.

**Prepared at:** GC-G06 final bounded closeout, 2026-12-19 (UTC).
**Entry state:** `arena/92fe256e-agrisence` (canonical twin `arena/92fe256e-agrisense`), tip contains the
closeout below; the previous published entry was `343092b2`.

```
GATE_SW_ACCEPTED=FALSE   GATE_FULL_ACCEPTED=FALSE   TERM1_ACCEPTED=FALSE   PHYSICAL_ENABLEMENT=FALSE
```

---

## 1. What the next milestone inherits

| Item | Where it lives |
| --- | --- |
| bounded acceptance ledger (gates, identities, dependencies, obligations) | `docs/M3/central_integration/G01_G06_BOUNDED_ACCEPTANCE_LEDGER.md` |
| G06 closeout record (the five corrections, soak obligations, preservation statement) | `docs/M3/central_integration/evidence/g06/closeout/G06_BOUNDED_CLOSEOUT_RECORD.md` |
| A06 rebinding record + export + identity | `docs/M3/central_integration/evidence/g06/s02-cp01/**` |
| R1 qualification record (mandatory set, skips, reconciliation) | `…/s02-cp01/S02_R1_CP05_FINAL_QUALIFICATION.md` |
| JUnit evidence (mandatory, A06, reconciliation, closeout) | `…/s02-cp01/junit/*.xml` |
| G01/G02 acceptance records | `evidence/g01/central_acceptance/`, `evidence/g02/central_acceptance/` |
| G03 ledger + publication receipts | `evidence/g03/G03_S02R1_LEDGER.md`, `PUBLICATION_RECEIPT_S02R1.json` |
| G04/G05/G06 publication + closure registers | `evidence/g04/`, `evidence/g05/`, `evidence/g06/` |
| Trusted-adapter credential procedure (allocation-local, never printed) | `tests/trusted_adapter_support.py`, `tests/g06/test_g06_s02_r1_adapter_credential.py` |
| Boundary input-safety guards (frame usability) | `agrisense/images.py`, `services/g03/model.py`, `services/g03/lifecycle.py` |
| A06 consumer binding (identity data only) | `tests/f04_a06_binding.py` |

## 2. Closed — do not reopen without a newly demonstrated defect

- G01, G02: accepted. Their packets are historical and are not to be regenerated, relabelled or extended.
- G03 canonical A06: accepted **for the measured runtime and tested candidate**, scope-limited as recorded.
- G04, G05, G06: qualified and published; await Central's consolidated acceptance. Their evidence is not to be
  re-run to "make it current" — a stale-looking packet is not a defect.
- The S02-R1 reconciliation is complete: 43 failures, 43 accounted for, 0 outstanding.

A re-opening requires: a named failing control, the exact command, the observed output, and a statement of
which accepted guarantee it breaks. "It would be nicer if…" is not a defect.

## 3. Entry gates for the release milestone

The release milestone may not start its Go/No-Go until these are resolved or explicitly waived by Central:

1. `FRQ-SOAK-1..4` — the four wall-clock soak gates have **run and passed** on the release candidate
   (never inherited as skips, never inferred from R1).
2. `FRQ-RT-1` — a runtime reconstituted on the release host, rebound from **its own** measurements, with the
   A06 selectors at `10/10` on that instance. The R1 fingerprint is provenance, not an expectation.
3. External dependencies classified honestly per `DEP-CAM`, `DEP-ACT`, `DEP-FLT`, `DEP-PUSH`: either proven or
   stated as not claimed in the release notes.
4. Flags `GATE_SW_ACCEPTED` / `GATE_FULL_ACCEPTED` / `TERM1_ACCEPTED` / `PHYSICAL_ENABLEMENT` remain **FALSE**
   until Central sets them.

## 4. Recommended first actions, in order

1. Read the ledger (§2) and confirm the inherited evidence index resolves; report any broken path before
   doing anything else.
2. Establish the release-host runtime (cold recovery, 13.5 min) and record its measured identity **before**
   any test run; rebind only identity data.
3. Run the canonical A06 selectors on that instance; require `10 passed, 0 failed, 0 errors, 0 skipped`.
4. Run the mandatory set on that instance; require 0 failures and record any skip with its gate name.
5. Only then schedule the four soak gates, with their real wall-clock budgets.
6. Assemble the release packet: candidate commit/tree, identity block, JUnits, soak receipts, dependency
   classification, obligation closure table.

## 5. Standing prohibitions for the transition

No force push, no merge, no deployment, no physical actuation, no reopening of G-stages without a demonstrated
defect, no fabricated or inherited-as-passed results, no weakened assertions, no runtime binaries in Git, and no
reuse of an old fingerprint as a new expectation.

## 6. Handoff checklist for Central

| # | Item | State |
| --- | --- | --- |
| 1 | entry commit recorded and pushed to both canonical refs | ✔ |
| 2 | five corrected controls green, with JUnit | ✔ |
| 3 | directly affected regression modules green (806) | ✔ |
| 4 | soak gates recorded as obligations, not passes | ✔ |
| 5 | ledger published with exact identities and dependencies | ✔ |
| 6 | transition document published | ✔ |
| 7 | acceptance flags still false | ✔ |
| 8 | no historical evidence altered | ✔ (diff-verified before publication) |
