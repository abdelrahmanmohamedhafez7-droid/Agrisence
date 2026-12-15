# P8 final closeout status — Directive 10

**Current disposition:** `P8_FINAL_CLOSEOUT_INCOMPLETE_PENDING_PUBLICATION_AND_AUTHENTICATED_READBACK`. The authoritative 19-predicate specification has been restored and verified. The current regression now passes 153/153 unique nodes, including the exact 15 required negative cases and three exact causal controls. Structured M5/G/J/MOD/external-gate coverage, current documentation validation, inventory validation, synthetic WAL rehearsal and accepted-executable comparison pass. The final canonical manifest has now been rebuilt and audited (446 files, exact membership, regular-file Git-mode identities, sizes, hashes and justified exclusions); the current audit receipt is in `ACTIVE_MANIFEST_IDENTITY.json`. The remaining exact predicates are final non-force publication and authenticated readback. No complete `PASS` gate record is issued until those observations are recorded.

## Verified recovery and authority

- Entry subject: `e01edbd7de927e13286c5a7b3eb094ceae62bb1e`, tree `74f08cfdf48a30657c35a60ef3c061f237658eec`, parent `bed7b9bb2b515396a950d196f28fa4ee71792f80`.
- Session execution ref: `refs/heads/arena/21be6054-agrisence`; repository `abdelrahmanmohamedhafez7-droid/Agrisence` (ID `1465939392`). Official P8 must remain `629ea02f6af32b5ebeeaf288c84c258a7fed4a95`.
- The original checkout's 5,858 active-root files were byte-verified against its pre-closeout recovered entry snapshot `c1bcc253974691e0118d96453bb81d928b82bd27`; its pre-existing dirty overlay remains untouched and uncleaned. Current session-ref identities and exact publication receipts are under `ACTIVE_MANIFEST_IDENTITY.json`.
- Authoritative predicate specification: `evidence/P8-CP05-FINAL/P8_Directive_10_Authoritative_Predicates.md`, 10,226 bytes, SHA-256 `4cae818ca26541039c57e546784f257be9b412c05219f5e44df16485ab8dec62`.

## Bounded test and validation results

- Regression: **153/153 unique**, 0 failures, 0 errors, 0 skips: CP01 28 + CP02-R2 37 + CP03-R1 62 + original CP04 8 + new negative 15 + new causal 3. Exact IDs and JUnit are in `FINAL_REGRESSION.json`, `FINAL_CONTROLS.junit.xml` and `regression-final/`.
- Synthetic backup/restore: PASS for private disposable SQLite WAL fixture only; no owner DB or operational restore.
- Production inventory verifier: PASS; 118 pinned source records, 15 execution subjects, 11 assertions, five M5 requirements, 153 unique tests and 15 explicit exclusions.
- Documentation/matrix validator: PASS for 47 matrix requirements, P8-T01–T11 mappings, 62 source identities, 15 exclusions and explicit false acceptance flags.
- Accepted executable comparison: PASS; CP01 4/4, CP02 8/8 and CP03 13/13 existing Python files are unchanged relative to their accepted subjects.
- Latest complete canonical manifest audit passes; final authenticated readback is pending for the new candidate.

## Acceptance boundaries

All integrated G01–G06, J1–J6, MOD-01–12, M5 execution, owner decisions, Central review/adoption, Gate SW/FULL, runtime/model/client/firmware, staging, hardware, production, and physical work remain pending or unexecuted. `CP04_FORMAL_ACCEPTANCE=FALSE`, `CP05_FORMAL_ACCEPTANCE=FALSE`, `M5_ACCEPTED=FALSE`, `GATE_SW_ACCEPTED=FALSE`, `GATE_FULL_ACCEPTED=FALSE`. The final receipt must reproduce all 19 original predicate identifiers individually and only mark those supported by the revised exact published subject as PASS.

`NO_INSTALLATION=TRUE` · `NO_NATIVE_RECOVERY=TRUE` · `NO_OWNER_DATABASE_ACCESS=TRUE` · `NO_MERGE=TRUE` · `NO_PRODUCTION=TRUE` · `NO_PHYSICAL_ACTUATION=TRUE`.
