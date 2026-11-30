# F02-B append-only progress

## 2026-11-26 — partial offline reference; durable ingestion not started

Independent F02-A design accepted; owner authorized isolated F02-B. Inspected current persistence, contracts, model feature configuration and sensor rules; added partial synthetic sensor reference arithmetic, non-authoritative versioned templates, preliminary compatibility evidence and focused tests. Did not implement the required startup/migration/replay coordination, and stopped before presenting any ingestion path as safe. See [evidence](M3_F_F02_B_DURABLE_INGESTION_EVIDENCE.md) for exact test outcomes, unresolved requirements and non-acceptance status. This record does not authorize physical use, new interfaces, F02-C or merge.

## 2026-11-26 — F02-B1 partial snapshot inspection and process lock

The owner authorized B1 only. Added a fail-closed offline quiescent-snapshot inspector and an unwired cooperating POSIX lock primitive, with synthetic, fixture-preservation, real-process lock and SQLite-backup experiments. The mandatory isolated provisioning, schema, IoT migration, version-1 reopen validation and coordinated startup path are **not implemented**. `F02_B1=PARTIAL_NOT_READY`; no F02 service may use these primitives as authorization or migration provenance. See [B1 evidence](M3_F_F02_B1_SQLITE_FOUNDATION_EVIDENCE.md) for exact tests, observed failure, unresolved requirements and deferred B3 findings SM-01–SM-05. No B2/B4/F02-C/F03 work was started.

## 2026-11-26 — F02-B1.2 executable schema candidate

Added the isolated connection-only IoT schema v1, transaction-owned installer, exact schema validation and real-SQL synthetic constraint/rollback tests. No provisioning, historical migration, startup wiring or runtime registry/ingest was implemented. See [B1.2 evidence](M3_F_F02_B1_2_SCHEMA_IMPLEMENTATION_EVIDENCE.md) for concrete tables, deviations, tests and limitations. `F02_B1_2=READY_FOR_INDEPENDENT_REVIEW`; B1.3 is not started and B1 as a whole is not accepted. SM-01–SM-05 remain deferred to B3.

## 2026-11-26 — F02-B1.3 isolated coordinator candidate

Corrected unreleased v1 DB-01/DB-02 resource-key and digest checks and added an explicit quiescent-only simulation provisioning/coordinator candidate, isolated source provenance, lifecycle records, fail-closed quarantine and real-process/fault tests. See [B1.3 evidence](M3_F_F02_B1_3_DATABASE_COORDINATOR_EVIDENCE.md) for commands, results, observed exploratory failures and operating limitations. `F02_B1_3=READY_FOR_INDEPENDENT_REVIEW`; B1 remains unaccepted. No live startup, ingestion, production migration, physical actuation, B2/B4/F02-C/F03 or B3 defect closure is implied.

## 2026-11-26 — bounded B1 accepted; B2 partial candidate

The owner accepted B1 as a bounded isolated quiescent simulation foundation; see [acceptance](M3_F_F02_B1_BOUNDED_ACCEPTANCE.md). Added an experimental managed exclusive lease and a limited pending-identity registry subset with transactional audit. The requested B2 registry, capabilities, binding, boot/session and cursor lifecycle are not complete; `F02_B2=PARTIAL_NOT_READY`. See [B2 evidence](M3_F_F02_B2_REGISTRY_AND_SESSION_EVIDENCE.md) for exact scope, tests and failure windows. B3/B4 and F02-C/F03 remain unstarted beyond the previously recorded partial B3 reference; no production/physical/merge authorization.

## 2026-11-26 — F02-B2.2 registry/binding candidate

Added an explicitly installed versioned registry extension without rewriting IoT v1, complete synthetic node/credential transitions, immutable revision metadata, canonical scope/capability bindings and transactional audit, plus owner-thread enforcement. See [B2.2 evidence](M3_F_F02_B2_2_REGISTRY_BINDING_CAPABILITY_EVIDENCE.md) for exact behavior, test results and limitations. `F02_B2_2=READY_FOR_INDEPENDENT_REVIEW`; B2 remains unaccepted and B2.3 has not started. No ingestion, physical or production work is implied.

## 2026-11-26 — F02-B2.3 executable lifecycle, legacy provenance blocker

Added synthetic boot/session/cursor operations, transactional authority invalidation, bounded owner-thread submissions, a versioned semantic-validation boundary and restart/fault/concurrency tests. A genuine migration blocker remains for already-extended B2.2 databases with unproven pre-extension audit or channel gaps; they fail closed rather than classifying missing evidence as historical. See [B2.3 evidence](M3_F_F02_B2_3_BOOT_SESSION_REPLAY_EVIDENCE.md) and [acceptance candidate](M3_F_F02_B2_ACCEPTANCE_CANDIDATE.md). `F02_B2_3=PARTIAL_NOT_READY`; `F02_B2=IN_PROGRESS_NOT_ACCEPTED`. No B3/B4/F02-C/F03 implementation or physical authorization is implied.

## 2026-11-26 — F02-B2.3-R1 bounded acceptance candidate

Owner defined supported simulation migration A/B/C and explicitly excluded unverifiable already-extended D without authorizing fabrication or recovery. Hardened callback-free bounded owner results, lease/commit uncertainty and exact principal session revocation; verified supported paths, fail-closed D, focused and regression suites. See [R1 evidence](M3_F_F02_B2_3_R1_FINAL_CLOSURE_EVIDENCE.md), [migration policy](M3_F_F02_B2_SUPPORTED_MIGRATION_POLICY.md) and [bounded acceptance candidate](M3_F_F02_B2_FINAL_ACCEPTANCE_CANDIDATE.md). `F02_B2=READY_FOR_BOUNDED_INDEPENDENT_ACCEPTANCE`, not independently accepted; B3 remains partial offline reference, B4/F02-C/F03 unstarted and physical actuation/merge unauthorized.

## 2026-11-26 — B2 owner accepted; B3.1 partial executable work

Owner accepted bounded isolated B2; see [acceptance](M3_F_F02_B2_BOUNDED_OWNER_ACCEPTANCE.md). Added offline quality-aware calculations, candidate pinned profile catalog, B2 reference resolution and focused tests. The full B3.1 result contract, profile coverage, sensor domain hardening and closure are **not complete**; eight full-ML Rule 3 end-to-end tests failed in the minimal venv due to absent dependencies. See [B3.1 evidence](M3_F_F02_B3_1_SENSOR_MATHEMATICS_AND_CALIBRATION_EVIDENCE.md), [formula reference](M3_F_SENSOR_FORMULA_AND_UNIT_REFERENCE.md) and [lifecycle](M3_F_SENSOR_PROFILE_LIFECYCLE.md). `F02_B3_1=IN_PROGRESS_NOT_READY`; B3.2/B4/F02-C/F03 not started, physical calibration and actuation unauthorized, ML runtime exception open.

## 2026-11-26 — B3.1-R1 pure reference candidate

Extended the existing offline mathematics with explicit immutable source/quality/transform evidence, strict dimensional boundaries and typed sensor-specific reference calculations, and added focused and preservation regressions. See [R1 evidence](M3_F_F02_B3_1_R1_MATHEMATICS_CLOSURE_EVIDENCE.md) and the [formula addendum](M3_F_SENSOR_FORMULA_AND_UNIT_REFERENCE_R1_ADDENDUM.md). `F02_B3_1_R1=READY_FOR_INDEPENDENT_REVIEW` only for bounded pure mathematics; B3.1 remains in progress and SM-R03/SM-R08 profile authority/dispatch are open for R2. The recorded full-ML Rule 3 failures remain pending supported-runtime rerun; `M3-B-RUNTIME-EXCEPTION-001` remains open. No B3.2/B4, physical calibration or actuation was started.

### F02-B3.1-R2 partial offline guards — not acceptance-ready (2026-11-26)

Added conservative result, catalog status, fit, counter and MQ guard checks and adversarial regressions. The trusted managed B2 snapshot, comprehensive catalog lifecycle and closed dispatcher are not implemented; reviewer findings R09–R13 remain partial, not resolved. `F02_B3_1_R2=PARTIAL_NOT_READY`, `F02_B3_1=IN_PROGRESS_NOT_ACCEPTED`. See [R2 evidence](M3_F_F02_B3_1_R2_PROFILE_AND_DISPATCH_EVIDENCE.md), [lifecycle limits](M3_F_SENSOR_PROFILE_LIFECYCLE_R2.md), and [not-ready acceptance handoff](M3_F_F02_B3_1_FINAL_ACCEPTANCE_CANDIDATE.md). B3.2 and B4 remain not started; full ML failure and runtime exception remain open.

### F02-B3.1-R2-A bounded profile authority candidate (2026-11-26)

Added pinned immutable simulation profile history and retirement, managed B2 session/registry read-time resolution, and an executable synthetic BME280 reference slice. `F02_B3_1_R2_A=READY_FOR_INDEPENDENT_REVIEW`; B3.1 remains unaccepted. Pin deployment is operator-trusted and does not provide production anti-rollback or physical calibration. R2-B/R2-C, B3.2 and B4 are not started; prior ML failure remains open. See [R2-A evidence](M3_F_F02_B3_1_R2_A_PROFILE_AUTHORITY_EVIDENCE.md).

### F02-B3.1-R2-B partial executable dispatch (2026-11-26)

Added bounded registry-resolved BME/BH/synthetic Modbus normalization, synthetic Modbus profile schemas, PA-01/PA-02 candidate guards and offline fixed-branch arithmetic dispatch for all 16 R1 formulas. Full formula-specific pinned schemas and profile-authorized multi-input dispatch are not implemented: `F02_B3_1_R2_B=PARTIAL_NOT_READY`. See [R2-B evidence](M3_F_F02_B3_1_R2_B_FORMULA_DISPATCH_EVIDENCE.md). R2-C, B3.2 and B4 remain not started, and the earlier ML failure remains open.

### F02-B3.1-R2-B profile-schema closure candidate (2026-11-26)

Added versioned pinned synthetic reference policies and profile-authorized execution for the remaining R1 transformation families, with actual B2 sensor normalization retained. Matrix covers all sixteen identities; offline input authentication and PA-03 remain R2-C. `F02_B3_1_R2_B=READY_FOR_INDEPENDENT_REVIEW`; B3.1 is not accepted. See [closure evidence](M3_F_F02_B3_1_R2_B_CLOSURE_EVIDENCE.md). R2-C, B3.2 and B4 remain not started; the previous ML failure remains open.

### R2-C partial — NOT READY (2026-11-26)
Added a managed, one-read-transaction current VPD slice with a narrow immutable evidence record, chained synthetic v5 scope policies, and RC-01/RC-02 boundary corrections. Historical capture, other trusted families, R09–R13 closure, complete PA-03 and changed-coefficient replacement remain open. See `M3_F_F02_B3_1_R2_C_INTEGRATION_CLOSURE_EVIDENCE.md` and `M3_F_F02_B3_1_FINAL_ACCEPTANCE_CANDIDATE_R2C.md`. Neither R2-C nor B3.1 is ready for acceptance; B3.2/B4 remain not started.

### R2-C shared context increment — NOT READY (2026-11-26)
Added managed, bounded context-owned current VPD, BH light estimate, captured-history experimental DLI and synthetic current linear slices. Preserved prior NOT READY evidence. MQ/flow/counter/switches/fits, full PA-03 and changed-coefficient replacement remain open. See `M3_F_F02_B3_1_R2_C_SHARED_CONTEXT_EVIDENCE.md`. B3.1 is not accepted; B3.2/B4 remain not started.

### R2-C Priority B bounded candidate (2026-11-26)
The shared context now covers synthetic MQ with managed ambient, fixed managed counter/flow and reference runs, uncommissioned independent switches, explicit binding/calibration replacement, DLI upstream-policy association and bounded result/history checks. See `M3_F_F02_B3_1_R2_C_PRIORITY_B_EVIDENCE.md` and `M3_F_F02_B3_1_BOUNDED_FINAL_ACCEPTANCE_CANDIDATE.md`. Independent review and owner acceptance remain pending; physical calibration, model compatibility/B3.2 and B4 remain future work. Historical NOT READY entries are preserved.

## F02-B3.1 owner acceptance and B3.2 partial investigation — 2026-11-26

Owner accepted B3.1 as bounded simulation/reference at `4d7d5c9dac8763d3fefc293c66b0040f2cd7a582`; see `M3_F_F02_B3_1_BOUNDED_OWNER_ACCEPTANCE.md`. B3.2 is **NOT READY**: a partial ten-feature climate inventory and investigation were recorded, but the integrated compatibility boundary, complete model/rule inventory, supported runtime, six-journey integration verification and required full regressions remain open. The eight former failing nodes were rerun in the unsupported minimal environment and all still failed due to missing pandas/LightGBM; `M3-B-RUNTIME-EXCEPTION-001` remains open. See `M3_F_F02_B3_2_SENSOR_MODEL_RULE_COMPATIBILITY.md`, `M3_F_F02_B3_2_RUNTIME_RESTORATION_EVIDENCE.md` and `M3_F_F02_B3_2_COMPATIBILITY_TEST_EVIDENCE.md`. B4, F02-C, F03, physical commissioning and actuation were not started.

## B3.2 executable continuation (partial, NOT READY)

A local CP06-compatible Python 3.12.12 runtime was reconstructed and real inference plus the previously failing nodes and full backend suite passed. Conservative evidence guards and partial workflow degradation behavior were implemented and tested. The feature matrix, comprehensive compatibility decisions and complete workflow integration are still missing, and the local environment is not a clean-host deployment proof. Exception `M3-B-RUNTIME-EXCEPTION-001` remains OPEN; B3.2 is **NOT READY**, not an acceptance candidate. B4 remains not started. See `M3_F_F02_B3_2_EXECUTION_CONTINUATION_EVIDENCE.md` and the build manifest.

## B3.2 compatibility closure continuation — still NOT READY

The retained local ML runtime passed preflight. Additional independent dimensional/method/quality/scope/time diagnostic fields, wrapper-aware window checks, soil-field partial inventory, archive digest checks, and typed optional-component failure handling were added. Final supported-runtime full suite: 3187 passed, one existing conditional skip, one warning, exit 0; exact eight prior ML failures and cucumber routing passed. This does not close FC-01–FC-05 or prove clean-host reproduction. B3.2 remains **NOT READY** with no acceptance candidate; `M3-B-RUNTIME-EXCEPTION-001` stays open. See `M3_F_F02_B3_2_CLOSURE_EVIDENCE.md` for individual dispositions and exact regression commands.

## B3.2 adapter integration continuation — still NOT READY

The existing preplanting and backend-adapter wrappers now assess and reject B3.1 evidence before verified component invocation; active Rule 2 v3 remains unchanged. The fixed direct monitoring Rule 1 path and independent Rule 4 path are guarded without changing selection semantics; Rule 5 has a corresponding pre-guidance guard. Legacy scalar outputs explicitly remain unverified. Six legacy journeys and typed-soil rejection cases were exercised. Full suite on the retained runtime: **3219 passed, 1 existing conditional skip, 1 warning, exit 0**. Complete field matrix, comprehensive consumer decisions, evidence-aware six-journey integration and clean-host replay remain open. No acceptance candidate; see `M3_F_F02_B3_2_CONSUMER_INTEGRATION_EVIDENCE.md`.

## B3.2 matrix-driven checkpoint — still NOT READY

Added an explicitly partial versioned diagnostic field matrix with reproducible engineered feature ordering, connected subset path mappings, distinct native lux and estimate diagnostics, narrow optional Rule1 typed-NPK exclusion, and public simulation/ventilation guards. Full supported-runtime regression: **3228 passed, 1 existing conditional skip, 1 warning, exit 0**. Complete 11-family contracts, comprehensive consumer mapping and six evidence-aware journeys remain open. `M3-B-RUNTIME-EXCEPTION-001` remains open; no B3.2 acceptance candidate, physical authority or B4. See `M3_F_F02_B3_2_MATRIX_INTEGRATION_EVIDENCE.md`.

## B3.2 S1 soil and suitability — partial, NOT READY

Focused only on Rule 1 and active Rule 2 v3: added nine code-grounded Rule 1 measurement/register records, narrower diagnostic paths, EC exact-conversion classification, service scope/time diagnostics, and direct optional nutrient isolation in monitoring. Full supported-runtime suite: **3285 passed, 1 existing conditional skip, 1 warning, exit 0**. Structured optional nutrient isolation, complete Rule 2 v3 field/path inventory, backend soil mappings and full S1 journey variations remain open; no S1 or B3.2 acceptance candidate. Other slices remain untouched. See `M3_F_F02_B3_2_S1_SOIL_AND_SUITABILITY_EVIDENCE.md`.

## B3.2 S1-R1 structured nutrient continuation — partial, NOT READY

The identified preplanting structured-NPK blocker now isolates typed evidence without numeric extraction or bare/raw promotion. Monitoring no longer re-enters original nutrient/texture payloads; matching raw fallbacks are suppressed in assessed copies, while unrelated soil work continues. The two cited unmapped paths and additional S1 metadata paths were addressed. Final focused suite **452 passed**; full supported-runtime suite **3340 passed, 1 existing conditional skip, 1 warning, exit 0**. Direct greenhouse-backend optional isolation, complete active Rule 2/soil field/path contracts and all journey combinations remain open. S1 and B3.2 remain NOT READY; no acceptance candidate. See `M3_F_F02_B3_2_S1_R1_CLOSURE_EVIDENCE.md`.

### F02-B3.2-S1-R2 — partial checkpoint, NOT READY

Starting `7392fcb196f3d6d47993402ab3f05165f20b0f88`, retained R1 and added assessed optional soil isolation at the valid direct greenhouse backend, raw-only N/P/K and optional salinity/TDS isolation, exact targeted Rule 2 context/current-weather/configured-profile-bound mappings, and a representative finite ledger with explicit gaps. Focused 479 passed; full 3367 passed, 1 existing conditional skip, 1 warning, exit 0. Twenty-six science artifacts, six core digests, registry and hardware inventory verified unchanged; local runtime preflight and pip check passed. S1, the complete ledger and contextual coverage remain NOT READY; S2–S5 and B4 not started. See `M3_F_F02_B3_2_S1_R2_CLOSURE_EVIDENCE.md` for exact reproductions, limitations, logs, and statuses. No physical authority, actuation, acceptance candidate or merge.

### F02-B3.2-S1-R3 — deterministic coverage progress; NOT READY

Start `25bd1c24b7c214f2b4d4165591f67ce8176a7d38`. Schema-vocabulary/profile-generated mappings, non-measurement dispositions, independent profile-leaf and mutation checks, six-journey isolation and existing moisture-policy diagnostics added. Final focused 519 passed (1 warning); preflight, generator, package freeze, 26 science hashes and six registered artifact digests passed. Two validator-supported dynamic profile path examples remain unmapped and the independent S1 ledger is incomplete. Per the final-regression precondition, the full suite was not run for R3; R2 full remains historical. S1 and B3.2 NOT READY; S2–S5/B4 not started. See `M3_F_F02_B3_2_S1_R3_CLOSURE_EVIDENCE.md`. No physical actuation or merge.

### F02-B3.2-S1-R4 — dynamic profile progress; NOT READY

Starting `c38996522e0f50ca3a3cb9a59ac348a80395b263`, actual-profile tuple resolution and finite grammar cover dynamic Rule 2 crop/stage/period identities, preserve checked-in profile paths, and reject typed configuration before the active v3 wrapper; metadata classifications and unverified history diagnostics were extended. Focused 547 passed, 1 warning; generator, runtime, package freeze, 26 science artifacts and six registered component hashes passed. Full regression intentionally deferred: the independent finite cross-boundary S1 ledger and remaining applicable diagnostic/journey axes are incomplete. S1 and B3.2 NOT READY; S2–S5/B4 not started; no physical authority or merge. See `M3_F_F02_B3_2_S1_R4_CLOSURE_EVIDENCE.md`.

### F02-B3.2-S1-R5 — bounded software ready for independent review

Start `fe8b79a44ff893a9b4d9525e1dc891e9969dd3fb`. Existing S1 ledger extended to 44 finite family rows, six journey records and three explicit non-applicable boundaries; independent expected-family and 413 concrete path probes, mutation/collision checks and retained R4 profile grammar/corpus tests pass. Fixed direct texture context and two existing injected-weather alias classifications without changing scalar or scientific policy. Final committed executable state `3f8b8bca701dc8350365e9d3b9b028e6fb112fc4`: focused 563 passed, full backend 3451 passed/1 existing conditional skip/1 warning; runtime preflight, 26 science hashes, six component digests, freeze and protected state pass. S1 READY FOR INDEPENDENT REVIEW only; B3.2 NOT READY pending other slices, clean-host runtime exception open, B4 not started. See `M3_F_F02_B3_2_S1_R5_CLOSURE_EVIDENCE.md`. No physical actuation, PR or merge.

### F02-B3.2 S1 owner acceptance — bounded software only

Owner accepted S1 executable `3f8b8bca701dc8350365e9d3b9b028e6fb112fc4` and evidence HEAD `e9c89f542f8423b7858ae0aeba5e131b7d0d7d84` as bounded software compatibility, and authorized S2 only. No physical calibration, scientific approval, device authentication, model eligibility or actuation follows. See `M3_F_F02_B3_2_S1_OWNER_ACCEPTANCE.md`; historical NOT READY evidence is retained.

### F02-B3.2 S2 climate/light checkpoint — incomplete

The owner-accepted bounded S1 remains unchanged. S2 consumer inventory and direct climate-buffer typed-evidence identity guards were added; registered Rule3 positional measurement/context mappings remain reproducibly incomplete. The committed-state full backend regression had one reproducible midnight-dependent trusted-dose test failure, documented without modifying irrigation; a later full confirmation on the same executable commit passed 3486 tests with the existing skip and warning. See `M3_F_F02_B3_2_S2_CLIMATE_AND_LIGHT_EVIDENCE.md` and its logs for exact tested SHAs, exclusions, counts and integrity evidence. S2 is **not ready**; S3–S5 and B4 remain pending.

### F02-B3.2 S2-R1 — ready for independent bounded software review

The previously incomplete Rule3 input classifications now use the digest-verified active signature; the independent finite ledger, actual boundaries, typed-window source continuity and workflow regressions are covered. The authorized deterministic trusted-dose midnight test correction is a separate test-only commit. On final executable `748fadca4e2cbc142f829d45a172f82e0ef6090c`, focused S2 299 passed, accepted S1 563 passed, historical nine passed, and full regression 3594 passed/1 existing conditional skip/1 warning (exit 0). See `M3_F_F02_B3_2_S2_R1_CLOSURE_EVIDENCE.md` for scope, past failures, exact commands and protected-state evidence. This is review readiness only, not physical authority; S3–S5 and B4 remain pending.

### F02-B3.2 S2 owner acceptance and V4 delivery plan

Owner accepts S2 within bounded software compatibility at executable `748fadca4e2cbc142f829d45a172f82e0ef6090c`, evidence HEAD `8bda49e34da22f1fb0be1d74a26ed79f40c1e81b`; see `M3_F_F02_B3_2_S2_OWNER_ACCEPTANCE.md`. Owner authorizes S3 only, plus recording the supplied V4 plan and read-only integration discovery. V4 is preserved verbatim as `AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md` (SHA-256 `61d2ec028e679c510829ae94fa23d1e3908950b1aa62ece0f74900b754b1309d`); its presence does not confer milestone acceptance. S4/S5 and B4 are not authorized. Historical failures remain; clean-host runtime exception remains open; no physical authority is granted.

### F02-B3.2 S3 — partial, NOT READY

After runtime loss, restored the local verified Python 3.12.12 environment and exact historical package freeze; clean-host exception remains open. A bounded independent Rule4 signature/path oracle and digest-verified adapter binding were added; protected rules and selections remain unchanged. On committed executable `4d700e3`, accepted S1 selection 563, S2 selection 299, historical nine, trusted-dose 12, partial S3 129, irrigation/vent regression 297 and full 3633 passed/1 conditional skip/1 warning. Complete S3 cross-boundary ledger, typed representation and required journey/flow/float/vent safety-axis evidence remain open with concrete repros. S3 and B3.2 NOT READY, S4/S5 unauthorized, B4 NOT_STARTED; no physical authority. See `M3_F_F02_B3_2_S3_IRRIGATION_AND_VENTILATION_EVIDENCE.md` and read-only `M3_F_F02_B3_2_INTEGRATION_DISCOVERY.md`.

### F02-B3.2 S3-R1 bounded partial completion (S3 NOT READY)

Owner accepted S2 bounded compatibility and authorized S3-R1 only at `753951b3e0e8a37f218df8eed572a4a9a12426a0`. Executable checkpoints `a015d66a0c51a9b63dd8077ce012fb9d51da5d5a` and `b050c952dda0494306aa88779827f179a632675b` expand irrigation/water/vent diagnostics, actual boundary guards and independent tests without changing protected rules or physical authority. On `b050c95`, full backend: 3715 passed, 1 skipped, 1 warning; earlier S1/S2/S3, historical nine, trusted-dose, 297 irrigation/vent, B3.1 and boundary selections also passed. These passes do not establish closure. `M3_F_F02_B3_2_S3_R1_CLOSURE_EVIDENCE.md` records exact commands, the corrected exploratory test failure, finite-oracle limitations and reproducible open defects: vent initialization evidence unmapped/unretained, tank-unit ledger category, and a swallowed unexpected simulation-ledger error. S3 remains NOT READY; S4 independent review pending and unauthorized, S5/B4 not started, F02-B3.2 pending S4/S5, physical actuation not authorized; clean-host runtime exception remains open.

### F02-B3.2 S3-R2 — partial, NOT READY (2026-11-26)
Executable `d5ccedcb3e17cc206f65d7e544feff20890bee8e`: bounded vent-initialization, tank metadata, independent irrigation error sanitization and selected climate-predictor defect fixes, expanded actual-boundary and B3.1 tests. Final full regression 4085 passed, 1 skipped, 1 warning; all requested focused selections and generator check passed. See `M3_F_F02_B3_2_S3_R2_CLOSURE_EVIDENCE.md` and `evidence/f02-b3-2-s3-r2/` for exact commands and unmodified historical evidence. S3 remains NOT READY: 425/528 finite-ledger descriptions generic; six-journey and full consumer-chain proof incomplete; reproduced greenhouse cycle storage-error leak/misclassification, malformed trusted location fallback and invalid persisted numeric policy acceptance remain open. No independent acceptance, S4/S5, B4, physical actuation or merge is authorized.

### F02-B3.2 S3-R3 — partial, NOT READY (2026-11-30)
After recovering the exact local runtime, strict trusted timezone resolution was shared across irrigation, pump and vent; cycle, ventilation, pump and confirmed-dose unexpected failures were narrowed/sanitized; persisted pump policies are validated before use and reconciliation. Tested executable `65eb931c6e286f1d726a919e04644923fd678b0d`; full regression 4230 passed, 1 skipped, 1 warning, exit 0; see `M3_F_F02_B3_2_S3_R3_CLOSURE_EVIDENCE.md` for final results and precise limitations. The finite ledger has 398/528 generic rows, and actual flow/float consumer-chain and six-journey proof are incomplete. S3 NOT READY, independent review before S4 still required; S4/S5/B4, physical actuation and merge not authorized.

### F02-B3.2 S3-R4 — partial, NOT READY
At executable `19a745caf143d32902f68ece7720325324782cc9`, full backend regression passed 4260 with 1 conditional skip and 1 warning. R4 added independently checked water-source container contracts (35 rows), joined managed synthetic flow and separate trusted accounting proof, managed switch rejection and six-journey read-only/unavailability evidence. There remain 363/528 generic ledger rows; the full independent family/binding oracle and a joined calibration/profile or source/scope rejection/accounting case are unfinished. S3 is NOT READY; see `M3_F_F02_B3_2_S3_R4_CLOSURE_EVIDENCE.md`. Independent review is required before S4; S4/S5/B4 and physical actuation remain unauthorized.

### F02-B3.2 S3-R5 partial checkpoint — NOT READY

R5 baseline `b527f558a7493e245b8950089d184229e50f4d72`; tested executable `05d89d49d1c3b76682a3fef2d2635ffd739d4d6a`. Managed wrong pin/source/scope joined S3/accounting proof completed; direct simulation, direct greenhouse, direct water and pump-policy explicit family checkpoints and bounded independent oracles added. Generic rows reduced 363 to 282; 362 rows remain without explicit family and full supported unmapped/ambiguous totals are unestablished. Strict audit fails as intended. Full suite at current executable: 4327 passed, 1 conditional skip, 1 warning; focused selections and integrity checks recorded in `M3_F_F02_B3_2_S3_R5_CLOSURE_EVIDENCE.md` and `evidence/f02-b3-2-s3-r5/`. R01–R07 remain incomplete, R08 bounded verification retained; no S4 authorization or requirement waiver. Remaining B1/B2/B3/B4 and whole-consumer independent oracle must be completed before review readiness.

### S3-R6 interim checkpoint (NOT READY)
Workflow and pump families, historical ventilation subgroup families and partial lifecycle climate/initialization families have focused bounded verification; latest executable `73e842b611831621ff8f9009992012c20ae9192a`. Historical descriptive inventory has 24 generic/24 unassigned lifecycle rows; supported missing/ambiguity and whole-consumer semantic coverage remain unestablished. See `M3_F_F02_B3_2_S3_R6_CLOSURE_EVIDENCE.md` and R6 checkpoint logs for exact blockers and test evidence. No final R6 full regression or strict completion; no S4 authorization.

### S3-R6 resumed interim checkpoint (NOT READY)
At executable `3b2d79c`, all 528 historical ledger rows have families but supported-path and semantic completeness remain unestablished. Vent lifecycle and controller historical paths now have bounded bidirectional checks; selected simulation and vent structured grammar, including delimiter-bearing and legacy targets, is independently exercised. New R6 interim strict audit: bounded 958 passed, but `STRICT_COMPLETION=FAIL` (exit 1) due to explicit outstanding grammar and whole-consumer obligations. Latest broader focused run: 1446 passed, one warning. No final full R6 regression has run. See `M3_F_F02_B3_2_S3_R6_CLOSURE_EVIDENCE.md` and checkpoint logs for exact blockers, failed exploratory runs, runtime and integrity evidence. No S4 authorization.

### S3-R7 interim checkpoint (NOT READY)

At executable/audit checkpoint `9f90663277167cfbc81d8a8c53c8cf5e85baa620`, corrected reproduced non-string simulation mapping-key and ventilation-vs-Rule2 diagnostic misclassifications; bounded actual-selector, four-layout/precedence and separate frozen Rule3-file checks added. Broad focused runs 1462 and 1522 passed; strict audit runs R6+R7 bounded tests (1102 passed) but explicitly fails on four unestablished obligations. Protected integrity and retained runtime preflight pass. The independent all-nine semantic/carrier and complete dynamic grammar/ambiguity proofs, strict completion and final exact-SHA regressions remain open. S3 remains NOT READY, no S4 authorization; see `M3_F_F02_B3_2_S3_R7_CLOSURE_EVIDENCE.md` for individual R01–R08 and precise limits.

### S3-R8 partial acceptance crosswalk (NOT READY)

At tested executable/audit `8cfde14770391f01b7d9be85bddaccf7fbb8e097`, independently verified finite direct simulation and modern/legacy ventilation profile grammars, added aggregate/mutation and seven-consumer historical alias bijection checks, and extended strict audit to R1/R5/R6/R7/R8 pinned mandatory collections with skip/failure detection. Audit establishes the two finite grammar obligations but **fails** on whole-nine semantics/carriers and complete supported-path/ambiguity obligations. Full backend **5575 passed, 1 skipped, 1 warning**, exit 0; all specified focused selections, generator and protected integrity pass. Exact remaining alias and semantic paths, individual R01–R08 dispositions and commands are in `M3_F_F02_B3_2_S3_R8_CLOSURE_EVIDENCE.md`. S3 remains NOT READY; no S4/S5/B4 or physical actuation authorization.

### S3-R9 bounded progress (NOT READY)

At tested executable/audit `3caebeae07b6e8547cd00ad13fa8412773f0ccdf`, independently accounted two direct-guard-only simulation positional aliases and 96 greenhouse shared aliases against 150 representative S1/S2 paths; added bounded evidence/carrier mutations and representative actual entry probes across all nine. Strict audit pins 63 R9 tests and required groups but **fails** on complete all-nine semantics/carriers and complete supported-path/ambiguity obligations. Full regression 5638 passed, 1 skipped, 1 warning; focused selections, generator and corrected protected/original integrity checks pass. See `M3_F_F02_B3_2_S3_R9_CLOSURE_EVIDENCE.md` and `evidence/f02-b3-2-s3-r9/`. S3 remains NOT READY; no acceptance, S4/S5/B4 or physical actuation is authorized.

### S3-R10 individual consumer progress (NOT READY)

At tested executable/audit `e9aacc28827426d0756fe9cad07047ab6de956a1`, finite `pump_policy` and direct `water_source` software contracts are established pending independent review with explicit literal-domain/intersection, scalar, carrier and mutation evidence. Corrected actual typed Result provenance/scope leaks and fail-open non-finite water freshness, plus malformed policy scalar errors. Simulation profile Result provenance defect also corrected, but whole simulation and six other consumer proofs remain incomplete. Strict audit pins the individual proofs and fails on both global obligations; full regression 6031 passed, 1 skipped, 1 warning. See `M3_F_F02_B3_2_S3_R10_CLOSURE_EVIDENCE.md` for all nine dispositions, exact remaining work, audit, regressions and integrity. S3 NOT READY; no S4/S5/B4 or physical actuation authorized.

### F02-B3.2 S3-R11 — partial / NOT READY

Reviewer-reproduced malformed pump scope aliases absent resource in policy/create/transition; candidate fix `b61e05d` validates before database access, preserves explicit None and existing identities, with 48 baseline failed rejection cases and 1328 focused passing. R5 documented legacy normalization; potential breaking behavior requires independent review and owner/versioning decision under V4; no silent approval or migration claimed. Rule4 simulation candidate `6979831` fixes reproduced falsey reference-clock fallback and explicit None freshness disabling stale legacy readings; 534 focused passed. This is not complete Rule4 simulation proof. Direct water is independently accepted only in tested finite direct software scope. Strict global all-nine/carrier and supported-path/intersection obligations remain open; S3 NOT READY and S4 unauthorized. See `M3_F_F02_B3_2_S3_R11_CLOSURE_EVIDENCE.md` and `evidence/f02-b3-2-s3-r11/` for exact status, results, compatibility qualification and queue.

Final R11 executable `69798316159af541e19821d0ca4000629159539f`: full suite 6101 passed/1 skipped/1 warning; R11 70, R10 policy 173, R10 393 and all requested retained selections passed. Generator passed; strict audit 2213 bounded tests passed but completion FAIL, exit 1, with both global obligations unestablished. Integrity and original dirty checkout fingerprints unchanged; detailed commands and timings in the R11 evidence directory. This is a partial review checkpoint, not S3 completion.

### F02-B3.2 S3-R12 — partial / NOT READY

Owner approves bounded R11 development safety corrections, not deployment/actuation/migration/S4/merge. Actual caller investigation found scoped workflow plus explicit nested None selecting an unscoped policy; candidate `73e676b` corrects it and an accounting malformed-scope 500 classification. Actual valid-network structured freshness causal proof and targeted simulation overflow/boolean-carrier corrections in `6a1e5b3`; separate owner/compatibility review remains open for the new boolean tightening. R12 versioned compatibility record explicitly leaves external negotiated handoff/adapter unestablished. Direct water remains independently accepted only in its bounded direct software scope; policy review and remaining consumers incomplete; both global strict obligations remain open. See `M3_F_F02_B3_2_S3_R12_CLOSURE_EVIDENCE.md` and `evidence/f02-b3-2-s3-r12/`.

Final R12 executable `6a1e5b3fdb5c0609264a7a93e8b8d7ad6c7d01f9`: full suite **6196 passed, 1 skipped, 1 warning**; R12 95, R11 70, R10 393 and all required retained selections pass; generator passes. Strict audit 2308 bounded tests pass, but completion FAIL exit 1 because both global obligations remain unestablished. Runtime/protected hashes and original dirty-workspace fingerprints match baseline. This is a partial checkpoint; not S3 completion.

### F02-B3.2 S3-R13 — partial, NOT READY

Owner approved the bounded R12 literal-boolean and unrepresentable-numeric development corrections, not release or an acceptance waiver. Policy has a bounded internal versioned conformance fixture pending independent review; external client interoperability remains untested. Actual upstream feedback flag coercion defects were reproduced and corrected before DB access at `2f434f5`. A partial Rule4 simulation arithmetic and proof checkpoint `5f61ee5` fixes finite-derived overflow under that approval but records two strict xfails for positive amounts/runtimes rounded to zero: separate owner compatibility decision required; no consumer/global closure. Exact final-executable regression, strict audit, unresolved queue, version boundaries, integrity and coordination are in `M3_F_F02_B3_2_S3_R13_CLOSURE_EVIDENCE.md`. S3 remains NOT READY; stop for independent review before S4.

### F02-B3.2 S3-R14 — partial, NOT READY

Owner-authorized zero-representation correction makes both R13 strict xfails ordinary passes, preserving conservative precision and provisional non-actuation. Real workflow/pump service/HTTP SQLite checks block both cases; a separate shared Result profile-provenance traversal bypass was reproduced and context-sensitively fixed. A further pre-existing binary scaling defect was reproduced: `0.8999999999999999` can become a 0.9 mL advisory and software-only reservation above existing daily/cycle limits. Separate compatibility/safety disposition and correction are required; passing reproductions are not acceptance. Strict audit retains both global obligations and a new explicit over-limit blocker. Full exact executable `1390a15f65fd1f7a1043e4ecd971e919b23fddcb`: 6535 passed, one skipped, zero xfails, one warning; strict FAIL. Policy and direct water remain reviewer-accepted bounded. Detailed R01–R08, runtime recovery, queue and A2/A3/A4 Coordination Packet: `M3_F_F02_B3_2_S3_R14_CLOSURE_EVIDENCE.md`. No physical actuation, release, merge or S4.

### S3-R15 bounded numerical checkpoint — NOT READY, review required

Executable `4b018351af0fb73f35a1cac3e5205c7dc0857e69` implements exact-rational post-representation guards at advisory and reservation, authoritative exact-row authorization sums, conservative policy conversion/update handling, and exact confirmation hard caps after actual reproductions; flow tolerance stays separate. The original R14 nodes are mandatory safety checks and original R13 zero nodes remain ordinary. Full scope, exact test results, previously uncovered confirmation/policy cases, limitations and A2–A4 handoff are in `M3_F_F02_B3_2_S3_R15_CLOSURE_EVIDENCE.md`. No individual simulation/global completion is claimed; strict audit remains FAIL on two global obligations and external client interoperability remains untested.

### S3-R16 numerical authority checkpoint — NOT READY

Executable `26de598ddc1777afa47a894812bbcbb699407c1e` corrects two actually reproduced paths under the owner's bounded semantics: workflow advice based on a rounded historical ledger and confirmation of an above-cap original integer rounded down before its hard-cap check. Actual SQLite lifecycle, direct/HTTP tests, positive controls and independent omissions are recorded in `M3_F_F02_B3_2_S3_R16_CLOSURE_EVIDENCE.md`. Public accounting display remains unchanged; workflow policy/cycle/usage now share one read snapshot. Full numerical-domain/accounting proof, individual simulation and global S3 acceptance remain open. No physical actuation or merge.

### S3 R17 partial checkpoint — not ready

R17 bounded evidence checkpoint `e985d6db10dd55d2ea94a7144d13706b7a744a84` extends the existing acceptance crosswalk and strict manifest. Exact SQLite accounting partitions and original flow conversion were investigated; flow-consistency original integer semantics remain blocked with actual reproduction and no demonstrated hard-cap exceedance. Package A, subsequent consumer closures and global numerical/mapping/carrier proofs remain incomplete. Strict audit at the checkpoint had 2,836 bounded passes but overall FAIL (three unresolved obligations); final R17 comprehensive regression not run. See `M3_F_F02_B3_2_S3_R17_CLOSURE_EVIDENCE.md` for precise pending IDs, runtime/integrity, and A2/A3/A4 handoff. No physical actuation, S4, or merge authorized.
