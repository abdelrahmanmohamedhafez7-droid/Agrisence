# Team implementation roadmap

No target/live/physical permission is implied.

## T00 — Confirm as-built inventory and qualified wiring design

Owner: Embedded main/camera leads; qualified specialist where hardware applies. Depends on: initial approved requirements. Modules: M_CONFIG, C_CONFIG.

- Validate board/provisioning/binding configuration; Unresolved pin/identity inhibits drivers/output enable
- Independent camera provisioning and board config; Unresolved config no capture/connect

Test: missing config,revoked refs,revision mismatch tests; missing/foreign identity config tests. Return: source/tree/build identities, module tests and sanitized logs, unresolved decisions/defects, applicable gate evidence.

Acceptance: Independent scoped review of actual implementation and evidence; no missing prerequisites represented as success. Blockers: Unresolved hardware/identity/profile/toolchain decisions inhibit affected implementation execution; Target/device/live/physical steps require separate applicable approval. Scope: Development preparation only.

## T01 — Establish separate pinned firmware projects

Owner: Embedded main/camera leads; qualified specialist where hardware applies. Depends on: T00. Modules: M_HOST, S_TEST.

- Replace hardware with deterministic host adapters; Cannot load production credentials or enable physical HAL
- Pure deterministic host test adapters; Cannot connect to production or load keys

Test: isolation and fail-closed negative tests; isolation/negative controls. Return: source/tree/build identities, module tests and sanitized logs, unresolved decisions/defects, applicable gate evidence.

Acceptance: Independent scoped review of actual implementation and evidence; no missing prerequisites represented as success. Blockers: Unresolved hardware/identity/profile/toolchain decisions inhibit affected implementation execution; Target/device/live/physical steps require separate applicable approval. Scope: Development preparation only.

## T02 — Shared configuration diagnostics and identity

Owner: Embedded main/camera leads; qualified specialist where hardware applies. Depends on: T01. Modules: S_CONFIG, M_CONFIG, C_CONFIG, M_DIAG, C_DIAG.

- Validate board/provisioning/binding configuration; Unresolved pin/identity inhibits drivers/output enable
- Bounded indicators/diagnostics adapter; CP05 lifecycle pending; No blocking sound/light loop; report failures; no sensitive data
- Independent camera provisioning and board config; Unresolved config no capture/connect
- Camera heartbeat diagnostics; no actuator/indicator lifecycle ownership; Never persist JPEG/keys in diagnostics
- Pure config contracts; no identity storage; No credentials copied/shared; unresolved placeholders refused

Test: missing config,revoked refs,revision mismatch tests; queuepressure/redaction/nonblocking tests; CP05 indicators not completed; missing/foreign identity config tests; redaction/backpressure tests; template schema/negative tests. Return: source/tree/build identities, module tests and sanitized logs, unresolved decisions/defects, applicable gate evidence.

Acceptance: Independent scoped review of actual implementation and evidence; no missing prerequisites represented as success. Blockers: Unresolved hardware/identity/profile/toolchain decisions inhibit affected implementation execution; Target/device/live/physical steps require separate applicable approval. Scope: Development preparation only.

## T03 — Strict wire canonicalization and digest verification

Owner: Embedded main/camera leads; qualified specialist where hardware applies. Depends on: T02. Modules: S_WIRE, M_WIRE.

- Complete strict F01 serializer/validator explicitV3; Refuse oversized/nonfinite/malformed/noncanonical input; no content-only send
- Pure F01 models/strict parse/JCS/SHA helpers; No authority grant from parse success; no payload downgrade

Test: accepted CP02 portable vectors on chosen target; CP02 portable vectors on each toolchain. Return: source/tree/build identities, module tests and sanitized logs, unresolved decisions/defects, applicable gate evidence.

Acceptance: Independent scoped review of actual implementation and evidence; no missing prerequisites represented as success. Blockers: Unresolved hardware/identity/profile/toolchain decisions inhibit affected implementation execution; Target/device/live/physical steps require separate applicable approval. Scope: Development preparation only.

## T04 — Sensor acquisition and truthful telemetry

Owner: Embedded main/camera leads; qualified specialist where hardware applies. Depends on: T03. Modules: M_HAL, M_ACQUIRE, M_TIME.

- Bounded sensor HALs and raw frame evidence; Timeout invalidates sample; no arbitrary gas/light/volume conversion
- Schedule readings, mark quality/source instant; Missing omitted; stale time not refreshed; conflicting unknown
- Application UTC validity and monotonic deadlines; No UTC -> no eligible time-sensitive publish/command; safety still runs

Test: manual-based decode fixtures,timeouts,CRC,overflow/reboot fixtures; missing/stale/invalid/conflict tests; clock loss,jump,rollback,deadline tests. Return: source/tree/build identities, module tests and sanitized logs, unresolved decisions/defects, applicable gate evidence.

Acceptance: Independent scoped review of actual implementation and evidence; no missing prerequisites represented as success. Blockers: Unresolved hardware/identity/profile/toolchain decisions inhibit affected implementation execution; Target/device/live/physical steps require separate applicable approval. Scope: Development preparation only.

## T05 — Command admission resource isolation and local safety

Owner: Embedded main/camera leads; qualified specialist where hardware applies. Depends on: T04. Modules: M_COMMAND, M_SAFETY.

- Application command admission; no backend authority minting; Verify full wrapper,digest,target,resource,version,expiry,dedup; clock unknown or dependency open -> no live execution
- Independent local inhibit/cutoff and watchdog interface; Network not required for protection; unsafe/unavailable safety context inhibits; no universal actuator safe position assumed

Test: wrongtarget,expired,duplicate/conflict,reboot uncertainty tests; final state transitions CP04; disconnect/watchdog/brownout/sensorfault mock fault-injection. Return: source/tree/build identities, module tests and sanitized logs, unresolved decisions/defects, applicable gate evidence.

Acceptance: Independent scoped review of actual implementation and evidence; no missing prerequisites represented as success. Blockers: Unresolved hardware/identity/profile/toolchain decisions inhibit affected implementation execution; Target/device/live/physical steps require separate applicable approval. Scope: Development preparation only.

## T06 — Pump/window abstractions and recovery

Owner: Embedded main/camera leads; qualified specialist where hardware applies. Depends on: T05. Modules: M_PUMP, M_WINDOWS, M_PERSIST, S_STORAGE.

- Pump resource controller interface only; CP04 owns detailed transitions; Ineligible/uncertain never start/resume; cutoff via approved independent safety
- Separate a/b resource controllers, no implicit window; Unknown physical position stays unknown; no fallback resource; no blind motion
- Atomic integrity-checked identity/execution recovery storage; Corrupt/ambiguous journal blocks execution; never resume on reboot
- Abstract atomic secure-storage interface, no global mutable instance; Corruption explicit; secrets never plaintext examples

Test: mock HAL expiry,powerloss/cutoff interface tests; no physical operation; cross-resource,missing feedback,partial failure interfaces; transitions CP04; write interruption,corruption,rollback/wear-budget tests; fault-injection adapter tests. Return: source/tree/build identities, module tests and sanitized logs, unresolved decisions/defects, applicable gate evidence.

Acceptance: Independent scoped review of actual implementation and evidence; no missing prerequisites represented as success. Blockers: Unresolved hardware/identity/profile/toolchain decisions inhibit affected implementation execution; Target/device/live/physical steps require separate applicable approval. Scope: Development preparation only.

## T07 — Camera capture and bounded image handling

Owner: Embedded main/camera leads; qualified specialist where hardware applies. Depends on: T06. Modules: C_HAL, C_TIME, C_CAPTURE, C_JPEG, C_UPLOAD, C_PERSIST.

- Camera HAL with bounded buffer ownership; Allocation/timeout fault frees buffer,never fake JPEG
- Independent aware clock and monotonic deadlines; Unknown time inhibits time-sensitive capture eligibility
- Capture lifecycle interface; full contract CP05/G03 pending; No live capture consumer invented; expired/duplicate/foreign request no capture
- JPEG byte length and exact bytes SHA256 metadata; Invalid length/format/hash mismatch rejected; no buffer in diagnostics
- Future HTTPS upload adapter interface, NOT an endpoint; Blocked untilG03; buffer released on cancellation/expiry; transport success != durable receipt
- Camera recovery references and capture uncertainty; Unknown receipt stays unresolved; no resume/upload success by restart

Test: allocation/timeout/buffer lifecycle tests; clock loss/rollback tests; host pending-adapter tests; no durableG03 claim; byte-hash/length/memory bound tests; mock unavailable,expiry,duplicate/unknown upload tests; lifecycle CP05; powerloss/corrupt/unresolved attempt tests. Return: source/tree/build identities, module tests and sanitized logs, unresolved decisions/defects, applicable gate evidence.

Acceptance: Independent scoped review of actual implementation and evidence; no missing prerequisites represented as success. Blockers: Unresolved hardware/identity/profile/toolchain decisions inhibit affected implementation execution; Target/device/live/physical steps require separate applicable approval. Scope: Development preparation only.

## T08 — Indicator lifecycle and safe faults

Owner: Embedded main/camera leads; qualified specialist where hardware applies. Depends on: T07. Modules: M_DIAG, C_DIAG.

- Bounded indicators/diagnostics adapter; CP05 lifecycle pending; No blocking sound/light loop; report failures; no sensitive data
- Camera heartbeat diagnostics; no actuator/indicator lifecycle ownership; Never persist JPEG/keys in diagnostics

Test: queuepressure/redaction/nonblocking tests; CP05 indicators not completed; redaction/backpressure tests. Return: source/tree/build identities, module tests and sanitized logs, unresolved decisions/defects, applicable gate evidence.

Acceptance: Independent scoped review of actual implementation and evidence; no missing prerequisites represented as success. Blockers: Unresolved hardware/identity/profile/toolchain decisions inhibit affected implementation execution; Target/device/live/physical steps require separate applicable approval. Scope: Development preparation only.

## T09 — Host and target conformance

Owner: Embedded main/camera leads; qualified specialist where hardware applies. Depends on: T08. Modules: S_TEST, M_HOST.

- Replace hardware with deterministic host adapters; Cannot load production credentials or enable physical HAL
- Pure deterministic host test adapters; Cannot connect to production or load keys

Test: isolation and fail-closed negative tests; isolation/negative controls. Return: source/tree/build identities, module tests and sanitized logs, unresolved decisions/defects, applicable gate evidence.

Acceptance: Independent scoped review of actual implementation and evidence; no missing prerequisites represented as success. Blockers: Unresolved hardware/identity/profile/toolchain decisions inhibit affected implementation execution; Target/device/live/physical steps require separate applicable approval. Scope: Development preparation only.

## T10 — Prepare gated staged integration

Owner: Embedded main/camera leads; qualified specialist where hardware applies. Depends on: T09. Modules: M_TRANSPORT, C_TRANSPORT.

- Separate MQTT/TLS connection/session and bounded communication; Disconnect no authority; unknown send is not retry-safe; no trusted-prefix publish
- Own TLS/MQTT identity,heartbeat and network supervision; No shared main credentials/counters; no actuator path; bounded reconnect

Test: TLS failure,QoS duplicate,reconnect/backpressure tests; camera identity/reconnect/redaction tests. Return: source/tree/build identities, module tests and sanitized logs, unresolved decisions/defects, applicable gate evidence.

Acceptance: Independent scoped review of actual implementation and evidence; no missing prerequisites represented as success. Blockers: Unresolved hardware/identity/profile/toolchain decisions inhibit affected implementation execution; Target/device/live/physical steps require separate applicable approval. Scope: Preparation only; later stage explicitly blocked until shared/owner/qualified approval.

## T11 — Prepare gated bench and commissioning

Owner: Embedded main/camera leads; qualified specialist where hardware applies. Depends on: T10. Modules: M_SAFETY.

- Independent local inhibit/cutoff and watchdog interface; Network not required for protection; unsafe/unavailable safety context inhibits; no universal actuator safe position assumed

Test: disconnect/watchdog/brownout/sensorfault mock fault-injection. Return: source/tree/build identities, module tests and sanitized logs, unresolved decisions/defects, applicable gate evidence.

Acceptance: Independent scoped review of actual implementation and evidence; no missing prerequisites represented as success. Blockers: Unresolved hardware/identity/profile/toolchain decisions inhibit affected implementation execution; Target/device/live/physical steps require separate applicable approval. Scope: Preparation only; later stage explicitly blocked until shared/owner/qualified approval.
