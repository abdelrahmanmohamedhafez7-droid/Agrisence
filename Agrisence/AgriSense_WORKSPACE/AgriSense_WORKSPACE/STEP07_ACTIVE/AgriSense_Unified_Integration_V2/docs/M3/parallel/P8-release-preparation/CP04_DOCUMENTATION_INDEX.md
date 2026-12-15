# CP04 documentation index and evidence boundary

**Baseline:** CP03 formal bounded acceptance of P8 subject `629ea02f6af32b5ebeeaf288c84c258a7fed4a95`; see `evidence/P8-CP03-R1/INDEPENDENT_CENTRAL_FORMAL_ACCEPTANCE.md`. Earlier pending statements are preserved as historical records. This index/package does not claim P5/P6/P7, F04/F05, G02/G03/G04, M4, client/firmware or central runtime integration.

## Engineering package

- [Current backend architecture](CURRENT_BACKEND_ARCHITECTURE.md) and [source identity register](ARCHITECTURE_SOURCE_REGISTER.json).
- [Complete CP04 candidate path/hash manifest](CP04_CANDIDATE_MANIFEST.json); its own digest and authenticated post-publication ref readback are recorded in the explicit identity receipt after publication.
- [Target integrated architecture](TARGET_INTEGRATED_ARCHITECTURE.md); current/target diagram text is under `diagrams/`.
- [Source-derived data-model overview](DATA_MODEL_OVERVIEW.md), [machine-readable schema inventory](DATA_MODEL_SOURCE.json), [data dictionary](DATA_DICTIONARY.md), and F02/F02-C/F03 ER diagrams L–N.
- [API/interface/transport register](API_AND_INTERFACE_REGISTER.md) and [AST-derived route inventory](API_ROUTE_INVENTORY.json).
- [Scientific/model/rule inventory](SCIENTIFIC_MODEL_RULE_INVENTORY.md).
- [CP04 test reconciliation](CP04_TEST_RECONCILIATION.md) and [per-node test inventory](CP04_TEST_INVENTORY.json).
- [J1–J6 templates](J1-J6_QUALIFICATION_TEMPLATES.md), [MOD-01–12 G05 matrix](MODULARITY_MOD01-MOD12_QUALIFICATION_TEMPLATE.md), and [final integrated G01–G06/M5 qualification form](FINAL_INTEGRATED_QUALIFICATION_TEMPLATE.md).
- [Operations runbook](OPERATIONS_RUNBOOK.md); [academic outline and demonstration plan](ACADEMIC_REPORT_AND_DEMONSTRATION_PLAN.md); [material-claim traceability matrix](CLAIM_TRACEABILITY.md).

## Claim and evidence semantics

`SOURCE_IMPLEMENTED` means source presence at the exact recorded commit; `HISTORICAL_EVIDENCE` and `BOUNDED_LANE_ACCEPTED` preserve prior lane scope; `SYNTHETIC_FIXTURE_VERIFIED` means disposable test-only data; `PROPOSED_INTEGRATION`, `PENDING_CENTRAL_INTEGRATION`, `NOT_EXECUTED` and `NOT_QUALIFIED` are not completed features. Static source extraction, documentation structure tests and traceability checks do not establish correctness of every prose claim, scientific validity, runtime behavior, production safety or whole-system qualification. Any future claim that cannot be tied to exact source or execution evidence must stay qualified.

## CP04 acceptance status and limitations

CP04 documentation and validator are a candidate preparation package. The fresh passing test and inventory report is `evidence/P8-CP04/attempt-12/CP04_VALIDATION_REPORT.json` (see exact logs/JUnit hashes in that report). An earlier attempt's failed import is retained at the top level of `evidence/P8-CP04/`; it was corrected and is not hidden. The package-wide static review is limited to the checks stated in each report. A documentation test pass means required files, selected cross-references, source-object digests, source-derived table/route counts and required qualification IDs were structurally consistent. It is not a semantic or peer review of all prose.

No CP04 central integration, production/runtime qualification, final M5 acceptance, deployment, merge or physical validation. CP05 is not authorized. The nine owner decisions remain pending exactly as named in the final qualification template and operations runbook.


## Directive 09 closeout and bounded handoff

- [Safe environment recovery attestation](evidence/P8-CP04/directive-09-attempt-04/D09_RECOVERY_ATTESTATION.json).
- [D09 CP04 finite-closeout record](evidence/P8-CP04/directive-09-attempt-07/D09_CP04_CLOSEOUT.json) and fresh test/inventory outputs are retained by attempt under `evidence/P8-CP04/directive-09-attempt-07/`. The failed/incomplete D09 attempts remain preserved separately.
- The CP04 candidate manifest and all 370 listed paths were re-read from the authenticated execution ref; the official P8 ref remained unchanged. The [CP05 bounded handoff](CP05_BOUNDED_HANDOFF.md) and [manifest](CP05_BOUNDED_HANDOFF_MANIFEST.json) are now prepared under the conditional authorization. The final package receives a separate manifest/readback receipt.
- CP05 is not authorized before every Part A predicate passes and the CP04 candidate/readback evidence is published. The [D09 CP04 closeout record](evidence/P8-CP04/directive-09-attempt-07/D09_CP04_CLOSEOUT.json) records that complete gate and its authenticated readback; only the bounded CP05 scope may proceed. The phrase “CP05 is not authorized” describes the pre-gate state, not the current post-gate authorization.
