# main_node implementation blueprint

Proposed modules; all target implementation and physical qualification pending.

## M_CONFIG — Validate board/provisioning/binding configuration
Inputs: approved config and secure references. Outputs: immutable per-boot config snapshot.
Owned state: config revision. Dependencies: S_CONFIG.
Configuration: HW-620 revision,approved pin map,profile/binding/credential references.
Failure: Unresolved pin/identity inhibits drivers/output enable.
Verification: missing config,revoked refs,revision mismatch tests.

## M_HAL — Bounded sensor HALs and raw frame evidence
Inputs: bus/ADC/pulse/switch events. Outputs: RawSample or DriverFault; never nominal replacement.
Owned state: driver buffers; boot-scoped pulse counter. Dependencies: M_CONFIG.
Configuration: exact manuals/registers/scaling/address/polarity/driver timeouts.
Failure: Timeout invalidates sample; no arbitrary gas/light/volume conversion.
Verification: manual-based decode fixtures,timeouts,CRC,overflow/reboot fixtures.

## M_ACQUIRE — Schedule readings, mark quality/source instant
Inputs: RawSample and clock snapshot. Outputs: MeasurementCandidate or omitted channel+diagnostic.
Owned state: per-channel last observation. Dependencies: M_HAL, M_TIME.
Configuration: approved independent acquisition budgets.
Failure: Missing omitted; stale time not refreshed; conflicting unknown.
Verification: missing/stale/invalid/conflict tests.

## M_TIME — Application UTC validity and monotonic deadlines
Inputs: approved sync and monotonic source. Outputs: ClockSnapshot{utc?,trust,uncertainty,monotonic}.
Owned state: sync status. Dependencies: M_CONFIG.
Configuration: approved clock source and tolerance; unresolved until team approval.
Failure: No UTC -> no eligible time-sensitive publish/command; safety still runs.
Verification: clock loss,jump,rollback,deadline tests.

## M_WIRE — Complete strict F01 serializer/validator explicitV3
Inputs: bound measurement/receipt candidates. Outputs: complete envelope bytes + content and raw SHA256.
Owned state: no authority state. Dependencies: S_WIRE, M_TIME.
Configuration: explicit protocol/deployment and current binding.
Failure: Refuse oversized/nonfinite/malformed/noncanonical input; no content-only send.
Verification: accepted CP02 portable vectors on chosen target.

## M_TRANSPORT — Separate MQTT/TLS connection/session and bounded communication
Inputs: complete bytes,approved CA/key refs. Outputs: delivery event/transport unknown; no physical completion.
Owned state: MQTT connection/session-present; network queues. Dependencies: M_CONFIG, M_WIRE, M_PERSIST.
Configuration: approved own topics,MQTT literal/version,CA+hostname,backoff limits.
Failure: Disconnect no authority; unknown send is not retry-safe; no trusted-prefix publish.
Verification: TLS failure,QoS duplicate,reconnect/backpressure tests.

## M_COMMAND — Application command admission; no backend authority minting
Inputs: complete received command,clock/session,binding,execution journal. Outputs: EligibleCommand ticket or refusal.
Owned state: no physical driver state. Dependencies: S_WIRE, M_TIME, M_PERSIST, M_SAFETY.
Configuration: approved final shared issuance/SC01–04 and TTL-01 gates.
Failure: Verify full wrapper,digest,target,resource,version,expiry,dedup; clock unknown or dependency open -> no live execution.
Verification: wrongtarget,expired,duplicate/conflict,reboot uncertainty tests; final state transitions CP04.

## M_PUMP — Pump resource controller interface only; CP04 owns detailed transitions
Inputs: EligibleCommand,local safety,current journal. Outputs: requested safe controller action+truthful state claim.
Owned state: pump resource state; never shared with windows. Dependencies: M_COMMAND, M_SAFETY, M_PERSIST.
Configuration: reviewed physical output polarity/load/feedback and authorization.
Failure: Ineligible/uncertain never start/resume; cutoff via approved independent safety.
Verification: mock HAL expiry,powerloss/cutoff interface tests; no physical operation.

## M_WINDOWS — Separate a/b resource controllers, no implicit window
Inputs: EligibleCommand scoped to a/b,local feedback. Outputs: separate requested output+reported evidence.
Owned state: two independent resource states. Dependencies: M_COMMAND, M_SAFETY, M_PERSIST.
Configuration: approved mechanism/limits/feedback; no guessed PWM angle.
Failure: Unknown physical position stays unknown; no fallback resource; no blind motion.
Verification: cross-resource,missing feedback,partial failure interfaces; transitions CP04.

## M_SAFETY — Independent local inhibit/cutoff and watchdog interface
Inputs: local hazard inputs,clock health,task health. Outputs: SafetyPermit or latched inhibit.
Owned state: reviewed local interlock state. Dependencies: M_CONFIG.
Configuration: approved physical safety plan,independent cutoff,watchdog budgets.
Failure: Network not required for protection; unsafe/unavailable safety context inhibits; no universal actuator safe position assumed.
Verification: disconnect/watchdog/brownout/sensorfault mock fault-injection.

## M_PERSIST — Atomic integrity-checked identity/execution recovery storage
Inputs: config refs,boot/cursors,operation journal intents. Outputs: RecoveredState or ExplicitUncertainty.
Owned state: main-only storage; no camera state. Dependencies: S_STORAGE.
Configuration: secure storage and wear policy; schema version.
Failure: Corrupt/ambiguous journal blocks execution; never resume on reboot.
Verification: write interruption,corruption,rollback/wear-budget tests.

## M_DIAG — Bounded indicators/diagnostics adapter; CP05 lifecycle pending
Inputs: fault/health events. Outputs: nonblocking indicator request and sanitized diagnostics.
Owned state: bounded diagnostic ring. Dependencies: M_CONFIG.
Configuration: approved LED/buzzer pin/polarity; diagnostic rate limits.
Failure: No blocking sound/light loop; report failures; no sensitive data.
Verification: queuepressure/redaction/nonblocking tests; CP05 indicators not completed.

## M_HOST — Replace hardware with deterministic host adapters
Inputs: test vectors,synthetic input,clock/fault injection. Outputs: logs/assertions,never GPIO.
Owned state: isolated test context. Dependencies: S_TEST, M_HAL.
Configuration: host-only target; outputs disconnected contract.
Failure: Cannot load production credentials or enable physical HAL.
Verification: isolation and fail-closed negative tests.
