# Finite strict-wire → inert reference bridge

`bridge.py` loads the actual BASE `iot/f01_contracts.py` only after checking BASE bytes/blob/SHA256 against source pins and worktree bytes. It requires actual RFC8785 0.1.4. No api.app import or backend/device/network adapter exists. `suite.py` runs finite new `cases.py` cases. Missing dependency is exit 2 / blocked. Assertion failure is exit 1. Success exit 0 establishes only the assertions in results.

## Field mapping and provenance

Raw bytes → actual `validate_message` with explicit simulation deployment and configured protocol → typed validated object → accepted CP04 `Command` or CP05 `CaptureClaim`. No invalid raw can enter mapping. Only V3 command and capture_request have this adapter; other kinds remain structural-only unless a case explicitly calls correlation. Command ID, operation ID/version, resource key, intent/parameters, content SHA256, absolute expires_at, node/boot/session/binding, mode/environment/protocol are copied, not inferred. Credential and local authority/safety context are explicit synthetic sidecars: F01 structure does not supply those semantics. Camera resource is also an explicit synthetic sidecar. Missing credential/resource raises MappingUnavailable. No default identity alias or default authority is supplied.

Original capture fixture boot/session differs from the accepted CP05 simulated identity. Positive camera cases explicitly derive a new synthetic frame and recompute its JCS digest; they never rewrite or relabel the original vector. This is not proof original camera wire is authorized. `camera_wire`, `capture_fixture`, `main_context`, `camera_context`, journey helpers and indicator aggregation are CP06-only synthetic/proposed fixtures. All clocks are synthetic; NOW is fixed 2026-01-02T10:00Z, not trusted wall time. Journal is inert memory, not a durability guarantee. Upload adapter handoff/refusal/receipt claims never contact G03 or store actual JPEG bytes.

ACK correlation uses actual pinned BASE correlation but does not complete execution. PUBACK ≠ ACK ≠ result ≠ durable receipt ≠ independent operation evidence ≠ physical effect. Structural acceptance does not grant agricultural authority, local safety eligibility, replay protection across real storage, or durable admission. Run commands are documented in ../README_CP06.md. No GPIO, serial, broker, database, real camera/pump, or firmware invocation.

## R1 negative-control intents (retained in R2)

Six finite in-memory adapter mutations: authority override, camera/main identity alias, A/B resource alias, expiry replacement, preplant authorization, and notice-over-fault. Each must fail its named causal assertion; unrelated exceptions are failures, not successful controls. Accepted model files are never edited.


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
