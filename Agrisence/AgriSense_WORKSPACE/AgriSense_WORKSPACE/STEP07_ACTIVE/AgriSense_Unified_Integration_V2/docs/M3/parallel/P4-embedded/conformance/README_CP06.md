# CP06 safe development verification

From repository root, using a Python 3.11 environment with `rfc8785==0.1.4` installed:

```sh
D=Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/parallel/P4-embedded
python "$D/conformance/verify_p4_development_package.py"
python "$D/conformance/verify_wire_to_reference_bridge.py"
python "$D/conformance/verify_integrated_embedded_package.py"
```

The latter two are subsets of the unified run, not additive counts. `--results PATH` is optional, use a scratch path to avoid changing evidence. Default only reads package/source/Git objects and executes finite inert checks. No prior campaign is rerun; historical evidence and optional prior execution (not requested) are separately reported. No build, flash, network service, broker, DB or hardware operation is provided. Required missing RFC8785 blocks dependency-bound cases (exit 2), never skips/passes them. Failed assertion exits 1. A pass is bounded development evidence only.

Portable kit: CP06_PORTABLE_VECTOR_KIT.md / CP06_PORTABLE_VECTOR_INDEX.json. Exact original bytes stay under ../vectors. Matrix/layers: CP06_CONFORMANCE_MASTER_MATRIX.json and CP06_VERIFICATION_LAYER_GUIDE.md. Synthetic mappings/scenarios: integration_reference/README.md and SCENARIO_MANIFEST.json. Future target and staged plans and null templates are in this directory. Evidence output and runtime identity are under ../evidence/CP06_*. Canonical runtime is pending; private CP02 runtime was reused locally, no dependency installation required.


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
