# CP04 mock-only control and local safety handoff
Start at safety/COMMAND_ADMISSION_CONTRACT.md; source-backed vocabulary is CP02 unchanged.
Local pump and independent A/B window transitions are proposed INTERNAL_REFERENCE_ONLY.
Tables separate guard,durableidentity,abstractHAL request,nextstate and uncertainty.

```mermaid
flowchart LR
  Parsed[Previously validated F01 claim] --> Authority[Backend authority and target binding]
  Authority --> Eligibility[Local clock expiry safety and shared gates]
  Eligibility --> Reservation[Atomic local reservation]
  Reservation --> Mock[Fake HAL list append ONLY]
  Safety[Independent local supervisor] --> Protection[Local protection requirement]
  Mock --> Claims[Reported claims not physical confirmation]
```

No actual output driver exists. Defaultconfig refuses; expressly synthetic fixtures may
exercise satisfied gate predicates without closingSC01–04/TTL01 or authorizing aphysical
resource. Scopeofproof: deterministic hostdesignoracle only,not productionfirmware,
wireparser rerun,backend replacement,broker/runtimeintegration or safetycertification.
No exactly-once physical guarantee; no pulsevolume/tankpercent/PWMposition inference.
Detailed camera/indicator lifecycle CP05 is outside this checkpoint.
