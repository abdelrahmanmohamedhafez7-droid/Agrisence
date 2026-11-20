# P4A — Existing Simulation-Only Software Loop Acceptance

**Scope:** read-only Windows acceptance tests only. It does not install a new endpoint, modify any project source file, enable real ESP32, validate sensor calibration, or establish a link with the teammate's independent simulator.

## What gets exercised

1. In-process `SimulatedESP32Adapter` receives six synthetic telemetry frames under a controlled replay clock (five-minute cadence). This happens **inside the test driver only**.
2. The test driver translates *the same synthetic, already model-named* ten measurements to the existing `/api/v2/readings/scoped` simulation source. No installed adapter performs this transformation, and it is NOT validated for physical sensor units.
3. Existing `/api/v2/workflow/scoped/decision-bundle` is invoked for cucumber and tomato, open field and greenhouse, with external weather **mocked**. Real provider connection was separately verified in P1B.
4. Existing M10C virtual `execute-noop` endpoint and M10B `query` return a correlated snapshot acknowledgement. It does not compute irrigation or climate dynamics, modify readings, or feed agronomic state back into the decision.
5. Replay, alternate scopes, disabled endpoints, bad telemetry, and actuator attempts are rejected or isolated.

## Still outstanding after a PASS

- A production-quality source-to-feature bridge with fully verified units, timestamps, quality flags, source identifiers and calibration. `VentLee`, `Ventwind` and some external features have unverified training units in existing mapping.
- Integration with the teammates' actual simulation runtime, state evolution and documented bidirectional feedback, if provided.
- Never interpret the no-op ACK as evidence that a physical pump or an actual irrigation simulator executed.
- Keep hardware disabled and do not issue planting/irrigation/treatment clearance.

A P4A PASS shows compatibility of **existing software interfaces** using a synthetic test harness, not completed real simulator integration.
