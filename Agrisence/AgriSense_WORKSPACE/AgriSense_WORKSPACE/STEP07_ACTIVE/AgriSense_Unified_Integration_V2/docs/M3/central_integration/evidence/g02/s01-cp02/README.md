# GC-G02 S01 CP02 — real domain workers

## Topology

```
operator / schedule store            standalone worker (no HTTP, no GUI, no API import)
        |                                        |
        +--> g02_job (pending) --claim--> handler --+--> accepted domain service
                                                          |
                                     F02-C projection  |  Rule 4 advisory  |  P6 camera contract
```

| family | handler | accepted service | effect | idempotent |
| --- | --- | --- | --- | --- |
| `monitoring.projection` | `handlers.monitoring_projection` | `iot.f02c_worker.evaluate_once` | liveness/freshness/claim rows | yes (recomputation) |
| `soil.irrigation.advisory` | `handlers.irrigation_advisory` | `services.rule4_simulation.simulation_irrigation_decision` | advisory decision (`pump_on=False`, `automatic_actuation=False`) | yes |
| `camera.capture.request` | `handlers.camera_capture` | P6 contract surface (`services/g02/camera.py`) | durable capture request | yes |
| `climate.ventilation.advisory` | — | — | **blocked `HANDLER_NOT_INSTALLED`** | n/a |

### Monitoring and the F02 ownership topology

`evaluate_once` takes `ManagedSimulation` (exclusive). The supervised gateway holds an
executor for its lifetime and its executor exposes only typed ingress — by design.
So:

* sandbox free ⇒ the worker runs the accepted projection and records a receipt;
* sandbox owned ⇒ the handler returns `deferred/OWNER_BUSY`; the job goes to
  `retry_wait` with that code, the attempt is visible, and the worker's health becomes
  `degraded` with `no successful job in the last cycle`. A recurring refusal can never
  masquerade as autonomous monitoring.

### Honest dependency representation

`camera.consumer_state()` reads `AGRISENSE_G03_CAMERA_CONSUMER`; unset ⇒ `UNAVAILABLE`.
The job still records a scoped request with distinct capture and inference identities,
then blocks with `CAMERA_CONSUMER_UNAVAILABLE`. No image, no inference result, no
fabricated receipt — and the irrigation job in the same cycle still completes
(`test_the_camera_dependency_is_absent_and_does_not_block_irrigation`).

### No actuation

Nothing in G02 commands a pump, a window or a dose confirmation. Rule 4 is invoked in its
software-only simulation mode and the resulting advisory carries
`automatic_actuation=False` and `pump_on=False`; the accepted pump lifecycle stays the
only path to a physical operation, and G02 does not call it.
