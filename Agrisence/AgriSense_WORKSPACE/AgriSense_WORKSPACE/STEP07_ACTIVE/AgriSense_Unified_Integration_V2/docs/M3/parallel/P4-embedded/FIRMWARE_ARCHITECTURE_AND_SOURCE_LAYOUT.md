# Two independent firmware projects — proposed team source layout
No target source tree or substitute firmware project is created in this package.
Team implements in its own repository after approvals. Exact intended boards verified
against pinned BOM: HW-620 ESP32-WROOM-32 DevKit V1 38-pin; HW-624 ESP32-CAM AI-Thinker+OV2640.

```text
firmware/main_node/     board config, HAL, acquisition, safety/control adapters
firmware/camera_node/   own config, camera HAL, capture/buffer/upload adapters
firmware/shared/        pure models/JCS/hash/config/test abstractions only
config/                sanitized schemas; provisioned secrets external
tests/                host vectors + target tests returned independently
docs/                 board review, driver/calibration/build/evidence records
```

```mermaid
flowchart LR
  Sensors --> MainHAL --> Acquisition --> Wire
  Wire --> MainTLS[Main TLS MQTT] --> Backend[Existing backend authority]
  Backend --> Admission --> Pump
  Admission --> WindowA
  Admission --> WindowB
  Safety --> Admission
  Safety --> Pump
  Safety --> WindowA
  Safety --> WindowB
```

```mermaid
flowchart LR
  CameraHAL --> Buffer --> JPEG[Length and byte SHA256]
  JPEG --> Upload[Future G03 upload adapter]
  Capture[Future approved capture ticket] --> CameraHAL
  CameraTLS[Independent camera TLS identity] --> Capture
  Upload --> Receipt[Future durable receipt owner]
```

Module matrix defines inputs/outputs/state/dependencies/config/failures/tests/source refs.
Main safety independent of backend availability, no AI/rules authority cloned onto MCU.
No shared credentials/boots/session/counters/resource state. CP04 defines detailed pump/
window transitions; CP05 defines camera/indicator lifecycles. CP03 supplies interfaces
and fail-closed boundaries only. Host design checks are NOT compiled firmware.
