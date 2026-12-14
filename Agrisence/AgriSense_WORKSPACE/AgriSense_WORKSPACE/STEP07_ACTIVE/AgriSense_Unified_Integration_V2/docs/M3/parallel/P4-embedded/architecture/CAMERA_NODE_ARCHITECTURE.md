# camera_node implementation blueprint

Proposed modules; all target implementation and physical qualification pending.

## C_CONFIG — Independent camera provisioning and board config
Inputs: approved camera config. Outputs: immutable camera-only config.
Owned state: camera identity/credential refs. Dependencies: S_CONFIG.
Configuration: HW-624 revision,camera pin/memory config; no guessed addresses.
Failure: Unresolved config no capture/connect.
Verification: missing/foreign identity config tests.

## C_HAL — Camera HAL with bounded buffer ownership
Inputs: locally permitted capture ticket. Outputs: owned JPEG buffer or camera fault.
Owned state: capture buffer lease. Dependencies: C_CONFIG.
Configuration: approved actual board/PSRAM/driver/buffer budget.
Failure: Allocation/timeout fault frees buffer,never fake JPEG.
Verification: allocation/timeout/buffer lifecycle tests.

## C_TIME — Independent aware clock and monotonic deadlines
Inputs: approved clock synchronization. Outputs: ClockSnapshot.
Owned state: camera-only clock trust. Dependencies: C_CONFIG.
Configuration: approved clock settings.
Failure: Unknown time inhibits time-sensitive capture eligibility.
Verification: clock loss/rollback tests.

## C_CAPTURE — Capture lifecycle interface; full contract CP05/G03 pending
Inputs: authenticated authorized future capture request. Outputs: CaptureTicket/status candidate.
Owned state: bounded active capture identity. Dependencies: C_HAL, C_TIME, C_PERSIST.
Configuration: final G03 capture authority/lifecycle; CP05.
Failure: No live capture consumer invented; expired/duplicate/foreign request no capture.
Verification: host pending-adapter tests; no durableG03 claim.

## C_JPEG — JPEG byte length and exact bytes SHA256 metadata
Inputs: owned buffer and capture identity. Outputs: ImageDescriptor length/hash/type.
Owned state: buffer lease until adapter releases. Dependencies: C_HAL, S_WIRE.
Configuration: approved byte cap from final consumer contract.
Failure: Invalid length/format/hash mismatch rejected; no buffer in diagnostics.
Verification: byte-hash/length/memory bound tests.

## C_UPLOAD — Future HTTPS upload adapter interface, NOT an endpoint
Inputs: ImageDescriptor + approved future upload grant. Outputs: pending/durable receipt claim/unavailable.
Owned state: bounded transfer attempt. Dependencies: C_JPEG, C_TRANSPORT, C_PERSIST.
Configuration: G03 approved endpoint/auth/size/idempotency/receipt contract unresolved.
Failure: Blocked untilG03; buffer released on cancellation/expiry; transport success != durable receipt.
Verification: mock unavailable,expiry,duplicate/unknown upload tests; lifecycle CP05.

## C_TRANSPORT — Own TLS/MQTT identity,heartbeat and network supervision
Inputs: camera bytes/events. Outputs: transport classifications and heartbeat.
Owned state: camera connection/queues/counters. Dependencies: C_CONFIG, C_TIME, S_WIRE.
Configuration: independent own certificate/node/topic/version.
Failure: No shared main credentials/counters; no actuator path; bounded reconnect.
Verification: camera identity/reconnect/redaction tests.

## C_PERSIST — Camera recovery references and capture uncertainty
Inputs: camera config/session/capture journal metadata. Outputs: RecoveredState with no assumed upload success.
Owned state: camera-only secure references and bounded journal. Dependencies: S_STORAGE.
Configuration: schema/atomic/wear/integrity policy.
Failure: Unknown receipt stays unresolved; no resume/upload success by restart.
Verification: powerloss/corrupt/unresolved attempt tests.

## C_DIAG — Camera heartbeat diagnostics; no actuator/indicator lifecycle ownership
Inputs: camera errors/health. Outputs: sanitized bounded diagnostics.
Owned state: diagnostic ring. Dependencies: C_CONFIG.
Configuration: rate/budget/redaction settings.
Failure: Never persist JPEG/keys in diagnostics.
Verification: redaction/backpressure tests.
