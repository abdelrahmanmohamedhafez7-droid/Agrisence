# Target compiler and device test plan — NOT_EXECUTED

Two separate deliverables are required: external main firmware and external camera firmware. This repository supplies neither final target project. Create a separate build/result and vector-result record for each, using the null templates; do not infer board, framework, compiler flags, pin, resolution, JPEG quality, buffer or memory guarantees. Actual source/tree, exact board revision, toolchain, lock and commands must be provided by the responsible embedded team. No flash/build command can be specified before that source and environment exist.

The future order is **HOST_CONFORMANCE → TARGET_BUILD → TARGET_VECTOR_EXECUTION → DISCONNECTED_OUTPUT_BENCH → APPROVED_STAGED_INTEROPERABILITY → QUALIFIED_PHYSICAL_COMMISSIONING**. This is a dependency order, not permission to execute any later stage.

1. Verify host package and pins, then independent review of exact team sources and design bindings.
2. Reproducibly compile each project in its qualified locked toolchain. Record command transcripts, compiler/library versions, warnings, artifact and map hashes. A compiled binary alone is not vector conformance.
3. Execute original raw byte vectors and JCS-only probe in each actual parser/library. Record exact rejection layer/category, canonical bytes/digest, and logs. Identify unsupported applicable behavior explicitly, not by skipping a failure.
4. Only with separate approval, use disconnected outputs to test watchdog, cancellation, parser failure, memory-pressure behavior, reset/recovery and persistence-fault handling. Record actual flash/RAM/heap/stack and timing measurements, not invented thresholds. Confirm nonblocking indicators/camera do not starve independent protection.
5. Only after shared/identity/contract gates, observe permitted staged broker/backend interactions with redacted logs and exact source/artifact hashes.
6. Only after electrical/mechanical/calibration/as-built/cutoff acceptance, independently qualify physical operation. No physical effect is inferred from relay state, QoS, quality flags or result claims.

Each stage requires an owner decision, evidence and independent acceptance before advancement. Host conformance, supplementary TTL-01 acceptance, or a template does not enable hardware outputs. No stage was executed here beyond finite host checks.
