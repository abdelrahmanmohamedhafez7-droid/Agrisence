# Team return guide

Provide two complete independent projects, not just binaries or screenshots. Populate TEAM_RETURN_MANIFEST_TEMPLATE.json and one TEAM_BUILD_METADATA_TEMPLATE.json per exact project/build. Inventory every returned file with size/SHA256, revision, qualification and evidence. Use TEAM_DELIVERABLE_MATRIX.json and TEAM_ACCEPTANCE_CHECKLIST.json; record unexecuted, failed and blocked checks explicitly.

- both complete firmware source projects
- source revisions and reproducible build instructions
- dependency locks and board/framework/compiler metadata
- build binary and map hashes
- as-built inventory and approved wiring pin/bus map
- per-channel calibration/method/profile evidence
- 45 raw vector results and separate JCS probe
- local safety independent protection and recovery tests
- camera capture upload receipt and indicator tests
- measured memory timing queues and watchdog observations
- sanitized diagnostics and unresolved defects
- authorized qualification evidence only

No placeholder is evidence. Never log credentials/private keys or actual images in general diagnostics. Return redacted correlation/time-trust/exception records and defect reproductions. Independent acceptance is scoped: build success is not target parser conformance, and no host/device claim proves delivered water, observed position, real durable bytes or physical safety.
