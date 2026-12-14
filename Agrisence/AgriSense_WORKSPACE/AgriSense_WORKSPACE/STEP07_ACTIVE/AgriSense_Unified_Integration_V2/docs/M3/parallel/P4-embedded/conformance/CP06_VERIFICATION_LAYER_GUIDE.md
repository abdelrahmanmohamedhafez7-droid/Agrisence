# CP06 verification layers

| Layer | What evidence can establish | What it cannot establish |
|---|---|---|
| L1_SOURCE_AND_PACKAGE_INTEGRITY | bytes, manifest, source pins, historical preservation | behavioral safety |
| L2_STRICT_WIRE_AND_CANONICALIZATION | actual pinned strict parsing and JCS | authenticated authority |
| L3_PINNED_BASE_COMPONENT_BEHAVIOR | finite source-backed component behavior | complete shared backend |
| L4_SYNTHETIC_HOST_COMPOSITION | explicit inert CP04/CP05 composition assertions | native target timing or physical effects |
| L5_TARGET_COMPILER_AND_DEVICE_CONFORMANCE | exact team build/vector/device evidence, pending | electrical/mechanical safety |
| L6_STAGED_SHARED_BACKEND_INTEROPERABILITY | approved exact shared source and observed broker/backend evidence, pending | physical delivery |
| L7_ELECTRICAL_MECHANICAL_AND_PHYSICAL_QUALIFICATION | independently qualified as-built measurements, pending | blanket project approval |

Statuses: EXECUTED_PASS / EXECUTED_FAIL are new actual checks; HISTORICAL_REUSED is cited accepted evidence, never added to CP06 counts; NOT_EXECUTED has no execution claim; BLOCKED names its dependency; NOT_APPLICABLE requires an explicit reason. Matrix rows distinguish fixture, execution method and actual observation. The synthetic layer cannot promote any M4/M5 gate. Gate IDs and meanings are copied from the accepted architecture register, not invented replacements.

Historical populations remain separate: CP01 628 Arena host; CP02 91 Arena / 28 Central; CP03 314 Arena / 312 unique / 22 Central; CP04 178 Arena / 177 Central / 17 controls; CP05 152 Arena / 151 Central / 23 controls. These campaigns are not rerun by default. Canonical runtime remains pending; an available private supplementary runtime is not canonical qualification.


## CP06 R2 targeted correction — R1 not accepted

P4-INT-01 was reproduced before editing with actual pinned F01: R1 repeated mapping created a new reference/journal, repeated the main handoff, lost main protection and camera refusal/clock history. Original R1 evidence is preserved unchanged as evidence of an unaccepted candidate, not retroactively corrected.

`Bridge` is now an explicitly initialized bounded **stateful synthetic session**. `initialize_main(context, clock)` and `initialize_camera(context, clock)` each initialize once. Raw validation, typed mapping and synthetic admission are separate stages: `main`/`camera` validate and map then return the existing owned reference plus claim; the caller invokes accepted `admit`. Mapping does not admit, capture, upload, reset clock or create journals. Missing state/context or a different context object raises MappingUnavailable. Context changes must be explicit on the existing inert predicates; they cannot replace state or remove obligations. No implicit reinitialization is permitted.

`restart_main()` / `restart_camera()` explicitly create a recovered accepted reference with the **same** journal, context and clock, then boot it using accepted recovery semantics. They do not replay output, capture or upload. Camera capture buffers remain absent on recovery. Main and camera have independent journals; explicitly separate Bridge instances are isolated test sessions, not simulated recovery. There is no global mutable session singleton. These in-memory objects are not real durable storage or the production integration architecture.

P4-INT-02 now cross-checks immutable accepted journey design and CP01 routing census: six IDs, exact environment/scenario/plan and rule applicability. Conditional irrigation and climate branches are independently supplied, and optional disease cannot grant control. Crop labels alone do not prove model support; only explicit synthetic registered/version evidence within the accepted census candidate scope produces conditional test applicability. Unsupported/unknown mapping remains pending, not a universal two-crop registry or a new agricultural engine.

P4-INT-03 uses structured PrerequisiteUnavailable versus IntegrityMismatch. Missing/unsupported RFC8785, missing Git executable/context/objects or worktree source block dependent cases with nonzero status; source tampering fails. No mock parser fallback. Independent package checks continue where meaningful. Private Python remains supplementary; canonical runtime pending.

R2 results use new `evidence/CP06_R2_*` paths only. Original checks and six R1 mutation intents remain, with explicit initialization and source-linked journey checks. Eleven new wire/session regressions, one journey discriminator, eight prerequisite controls, five defect-class mutations and one journey mutation exercise corrected boundaries. Targeted subsets are not additive to unified totals.

SC01–04/final shared source/canonical runtime/G03/G04/F05 remain pending. TTL-01 supplementary accepted only; device absolute expiry mandatory. Target build NOT_EXECUTED; target/live/physical NOT_ESTABLISHED. CP06 acceptance false; CP07 unauthorized. No production source/model change, real device/broker/upload/actuation, remote write or publication permission.


## CP06 R3 — finite synchronous lifecycle and classification closure

R1 and R2 remain unaccepted historical candidates; their evidence is unchanged. R2's returned raw mutable models survived bridge restart, allowing old-generation activity and journal mutation. The actual R2 reproduction and a real-Git whitespace misclassification reproduction are preserved in `evidence/CP06_R3_R2_DEFECT_REPRODUCTION.json` before source changes.

### Supported public ownership boundary

The bounded host tool has one current operational generation per node per explicit Bridge session. `initialize_main/camera`, `main/camera`, `main_state/camera_state`, and `restart_main/camera` expose **OperationalHandle**, never an unguarded mutable model. Mappings return **MappedOperation** with session, node and generation provenance. `admit` rejects a retired/foreign mapped operation even on the current handle. Captured bound methods, camera capture/upload/receipt and indicator-notify paths check generation at invocation, not merely when looked up.

Restart retires the previous generation **before** transition, preserves the existing journal and qualified clock, constructs the accepted model and applies its boot/recovery semantics, then publishes only the current generation. Failed transition leaves old handles retired and no active owner; explicit later recovery may be attempted. `fail_next_restart(node)` is a deterministic inert test fixture, not a production failure-injection interface. All earlier generations remain retired after repeated restarts. Main/camera and separate test sessions are independent.

`handle.snapshot()` returns detached diagnostic copies, including generation/active state, request history, journal/state and identity tokens. Identity tokens compare synthetic object continuity only, not durable-media identity. Diagnostic data is not an operational reference. Public fixture views permit only bounded context/clock, journal-write-failure, sample and upload-outcome configuration; each view is generation guarded and has no model methods. Journal entries, HAL requests and other diagnostic collections are detached copies. Synthetic camera→indicator notification is guarded before passing the private accepted Camera to the accepted indicator method; the raw Camera is never returned.

This is a **synchronous finite host lifecycle guard**, not a Python security sandbox, concurrency design, firmware dispatcher or durable persistence implementation. Private-object tampering/reflection is outside scope. Direct standalone accepted-model tests are not the public integration-session interface. No structural validation result supplies agricultural authority, local safety, recipient proof or final shared acceptance.

### Verification classification

Git retrieval and verification are no longer conflated. Required repository and immutable object prerequisites are explicitly probed. Missing Git/context/object/source remains PrerequisiteUnavailable (BLOCKED); a source/hash mismatch remains IntegrityMismatch (FAILED). After prerequisites, a nonzero verification command raises VerificationFinding with actual exit code and stdout/stderr. In particular, real `git diff --check` whitespace findings are FAILED, not unavailable. Aggregate CLI exits: failures→1; blocks without failures→2; all passed→0. No arbitrary Git diagnostic-string parsing selects prerequisite status.

The new finite real-Git test creates a scratch baseline and actual trailing whitespace. Supplementary CLI controls retain the eight R2 prerequisite cases and run clean/dirty/missing-entry whitespace controls using real Git output, not mocked nonzero codes. Targeted subsets and supplementary CLI runs are never added to the unified unique count.

All R3 results are new `evidence/CP06_R3_*` records. CP01–CP05 accepted artifacts/models and R1/R2 evidence remain byte-identical. SC01–04/final shared source/canonical runtime/G03/G04/F05 remain pending. TTL-01 supplementary accepted only; device absolute expiry mandatory. Target build NOT_EXECUTED; target/live/physical NOT_ESTABLISHED. CP06 acceptance false; CP07 unauthorized; no remote write or physical/network service operation.
