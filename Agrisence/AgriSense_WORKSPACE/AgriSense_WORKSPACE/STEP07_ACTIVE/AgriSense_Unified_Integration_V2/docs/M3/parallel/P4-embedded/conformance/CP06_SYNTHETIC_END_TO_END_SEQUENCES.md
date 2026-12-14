# Synthetic end-to-end development sequences

Not a deployed end-to-end system. Each step is qualified in the paired JSON.

## startup_telemetry
1. **pinned_source**: Read exact F01 structure and accepted identity/binding design; no sensor validity inferred
2. **synthetic_fixture**: Boot inert main/camera; no recovered output replay
3. **proposed_flow**: Report quality/freshness/calibration provenance distinctly; unavailable values stay unavailable
4. **pending_shared**: Authenticate full wrapper and final consuming projection
5. **physical_qualification**: Actual channel binding/calibration and watchdog observations required

## irrigation_intent_local_admission
1. **pending_shared**: Backend domain authority proposes operation-scoped intent only for eligible existing crop
2. **pinned_source**: Strict raw validation copies absolute expiry and correlation
3. **synthetic_fixture**: Explicit authority then local safety/resource/identity/clock/storage eligibility
4. **host_result**: ACK is claim; mock handoff does not confirm pump/water delivery
5. **physical_qualification**: Independent calibrated water evidence and actual cutoff remain required

## independent_pump_protection_report
1. **synthetic_fixture**: Independent protection latches before new command; restart preserves veto
2. **proposed_flow**: Local emergency must not depend on network, clock, journal success or new stop intent
3. **pending_shared**: Report fault separately from operation delivery evidence
4. **physical_qualification**: Independent electrical cutoff and safe load response remain unqualified

## windows
1. **pinned_source**: A/B bindings and resource-scoped intent remain separate
2. **synthetic_fixture**: No blind resume; stale identity/expiry/refusal prevent handoff
3. **proposed_flow**: Do not invent universally safe closure direction or infer position from PWM
4. **physical_qualification**: Travel, obstruction, independent feedback and as-built interlocks required

## capture_upload
1. **pinned_source**: Strict V3 capture request lacks credential/resource authority
2. **synthetic_fixture**: Explicit camera sidecar and derived identity then reserve/capture claim
3. **host_result**: Upload handoff/unknown/refusal are not durable receipt
4. **pending_shared**: G03 actual byte correlation, persistence and admission still pending
5. **physical_qualification**: Real camera memory/timing/JPEG behavior not established

## receipt_indicator
1. **synthetic_fixture**: Own eligible capture and byte hash/length correlate trusted receipt claim
2. **host_result**: Synthetic durable claim may yield notice, never diagnosis or command
3. **synthetic_fixture**: Critical/unavailable dominates healthy or receipt notice; mute is not fault resolution
4. **pending_shared**: G03/G04 receipt/fault authority and final source required
5. **physical_qualification**: Physical LED/buzzer polarity/rating, nonblocking update and safety interactions require qualified evidence

## network_restart
1. **synthetic_fixture**: Definite upload refusal remains refused despite reconnect/late contradictory receipt
2. **synthetic_fixture**: Clock rollback cannot renew expiry/health; missing state not safety evidence
3. **host_result**: Separate main execution and camera receipt journals; restart no output replay
4. **pending_shared**: QoS/PUBACK not exactly-once or durable operation evidence
5. **physical_qualification**: Actual watchdog, reset/power-loss and storage-fault observations required

PUBACK ≠ ACK ≠ result ≠ durable receipt ≠ independent operation evidence ≠ physical effect. No preplant actuation, open-field windows, blanket night ban or disease-driven control. Backend owns agricultural decision authority; firmware owns independent local safety. Only actual supported tomato/cucumber disease registry applicability is acknowledged. No MQ135→CO2, lux→PPFD/DLI/Iglob, pulses→litres, floats→tank%, PWM→position, indoor→outdoor or device NPK→lab conversion is authorized.
