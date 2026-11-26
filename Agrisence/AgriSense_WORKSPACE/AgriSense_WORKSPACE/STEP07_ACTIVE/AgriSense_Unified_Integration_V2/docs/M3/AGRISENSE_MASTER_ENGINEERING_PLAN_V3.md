# AgriSense AI — Master Engineering & Delivery Plan
**Revision 3.0 | Proposed owner baseline | November 2026**

Repository: `abdelrahmanmohamedhafez7-droid/Agrisence` (private). This is the engineering companion to `AgriSense_Master_Proposal_Expanded_Final.docx`, not the dissertation and not a report of completed implementation. It extends the original M3-A execution plan without rewriting historical acceptance records. All new implementation is performed by Arena under owner authorization; ChatGPT is the independent reviewer. No merge, retarget, force-push or physical commissioning is implied by this document.

## 1. Starting point and preservation

Remote snapshot independently read for this plan:

| Branch / milestone | HEAD | Disposition |
|---|---|---|
| main | d80f903eb4d980c8e21d64447c31fc904f860a86 | Preserve |
| M2 / arena/38ada4cb-agrisence | a7393fbbf0e1d61daf8b308d69836b8fe2d71b92 | Historical baseline |
| M3-A / arena/m3-a-audit | 22df2cddf82983da3f7cce19b9931f2ebc56031b | Architecture and original plan |
| M3-B / arena/m3-b-ai-integration | ce12feb1718cd3b3f0ff87d8527be7682545a18c | Conditional software acceptance |
| M3-C / arena/m3-c-soil-nutrition | 687912b4789d5a66ea2ead97ef4d45e2d22942fe | Software accepted |
| M3-D / arena/m3-d-irrigation-simulation | 29defeb7d6d02a73d2b13d209cbf4ec9e5de364f | Software accepted |
| M3-E / arena/m3-e-ventilation-simulation | fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd | PR #6 OPEN/DRAFT, base 29defeb, not merged; CP03B published |
| Notebook delivery / arena/4b693cfa-agrisence | c47f4a9e3c4d49245865c98ec271d55f19ab5062 | Separate delivery, do not touch |

Active backend root: `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/`. Treat other archived workspace copies as historical unless the owner explicitly authorizes a change. Verify fresh remote state, assigned branch, exact source SHA and clean worktree before each checkpoint. Preserve original dirty checkout, local demo and notebook artifacts. If Arena's session is bound to another branch or cannot push, report the restriction; never circumvent it. Use a supported isolated workspace only if authorized. No reconstruction from guesses after a reset: restore from durable pushed checkpoints.

Existing building blocks (inspect/reuse before adding alternatives): `model_registry.json`, `agrisense/registry.py`, `agrisense/model_lifecycle.py`, `component_registry.json`, `services/core_component_registry.py`, `config/core_component_registry.json`, `config/workflow_graph.json`, `services/workflow_graph.py`, `models/crop_model_router.py`, `api/app.py`, `api/unified_workflow.py`, `services/persistence.py`, `iot/contracts.py`, `iot/adapters.py`, `services/vent_controller.py`, `services/vent_simulation.py`, common irrigation/pump services, `ARCHITECTURE_AND_COMPONENT_REPLACEMENT_GUIDE.md`, `docs/M3/M3_A_EXECUTION_PLAN.md`. Discover actual locations and callers at exact HEAD rather than assuming every historical document is current.

Historical evidence, not a fresh run: M3-B 808 passed/1 skipped/1 warning; M3-C 965/1/1; M3-D 1136/1/1. M3-E CP03B PR reports 226 focused (includes inherited smoke/persistence) and 1518 passed/1 skipped/1 failure with trusted-timezone test file excluded; NOT an unconditional full pass. Cucumber strict end-to-end assertion is a known open baseline issue; investigate independently, never weaken or skip to manufacture success. Windows demo verified native model inference and source blob integrity after LF restoration; stale release manifest and line-ending-sensitive Rule/LightGBM artifacts remain engineering defects. Disease demo accepted an RGB image with Anthracnose prediction confidence 0.9361; it did not establish field accuracy. No physical actuation has been accepted.

## 2. Product scope and non-negotiable design

Target: a small commissioned graduation-project prototype for open-field and greenhouse decision support, bounded irrigation and greenhouse dual-window control, automatic embedded image capture, alerts and user self-service. Flutter is the user interface; the engineering GUI is an independent client of the same backend, not another rule engine. The simulator is a separate environment using the same domain services and message contracts as real devices. Backend must run without an open Swagger page or an engineer manually calling endpoints. Human intervention remains necessary for installation, calibration, repairs and agronomic confirmation. No promise of production-grade or commercial agronomic validation.

Six supported journeys:

| ID | Environment | Intent | Required processing and independence |
|---|---|---|---|
| J1 | Open field | Evaluate selected crop (`plant_selected_crop`) | R1 -> weather context -> R2 selected-crop assessment; no auto actuation or image/forecast requirement |
| J2 | Open field | Recommend crops (`recommend_crop`) | R1 -> weather -> R2 ranked advisory, coverage and missing criteria |
| J3 | Open field | Monitor existing crop | R1 where supplied, nutrition/texture, external weather; independent R4 irrigation; optional disease model -> R5; no climate forecasting/ventilation |
| J4 | Greenhouse | Evaluate selected crop | R1 + indoor observations + outdoor context -> R2; no automatic commands before planting |
| J5 | Greenhouse | Recommend crops | Same inputs, eligible crop ranking; report readiness limitations, not planting clearance |
| J6 | Greenhouse | Monitor existing crop | R1/nutrition/texture; supported crop climate model -> R3 -> vent controller; independently R4 -> pump controller; optional camera -> disease model -> R5; alerts and history |

Missing optional input blocks only the dependent feature. Unsupported model/crop is explicit; no silent substitute. Current catalog: 18 open-field (cucumber, tomato, garlic, sweet potato, potato, pepper, eggplant, lettuce, onion, faba bean, strawberry, melon, watermelon, grapes, citrus, mango, guava, date palm); 9 greenhouse (cucumber, tomato, pepper, eggplant, lettuce, onion, strawberry, melon, watermelon). Wheat/maize archived. Disease/climate models only tomato/cucumber. Rule 3 must not pretend forecast availability for other crops. Crop suitability is not model coverage or a probability of success.

Rules: R1 validates/normalizes soil, missingness, units and evidence; R2 eligibility and coverage-adjusted ranking, method-compatible criteria; R3 indoor climate factors and outdoor cooling/dehumidification opportunity, forecast advisory; R4 moisture and water safety, bounded dosing, verified accounting independent of disease/ventilation; R5 disease guidance, specialist confirmation, no chemical or actuator authorization. No fabricated NPK, fertilizer doses, severity or production thresholds. Keep `TRUSTED_PRODUCTION_CRITERIA` empty until explicit scientific/calibration approval. R3/R4 recommendations are not commands. A model prediction is not an authorization.

## 3. Architectural contracts — shared by all workstreams

```
Main ESP32 (sensors, pump, two windows, indicators, safety) <---> MQTT gateway
Camera ESP32-CAM (capture, status) <---> MQTT; JPEG uploads ---> HTTPS ingestion
                              |
                     FastAPI application services
          validation -> orchestration -> model/rule registries
                -> controllers -> authorization/operations
          telemetry, state, images, results, faults, outbox
                              |
              durable storage + background workers
                    /                       \\
          Flutter REST client           Engineering GUI REST client
                    ^                        ^
                    +---- event/status API --+
Simulator -> same typed contracts -> isolated simulation services/store
```

**Modularity requirements (not merely a folder layout)**
- Canonical, versioned input/output envelopes; unit/method, crop/stage, scope, timestamp, quality and provenance explicit. IDs and errors machine-readable. Separate domain services from transport, persistence and UI. Do not duplicate business rules in Firmware, Flutter or GUI; local safety is deliberately independent, bounded logic.
- Preserve existing registries. Inventory all actual invocation paths (including direct imports, legacy endpoints and controllers). Add compatible adapters only where gaps exist. Versioned immutable artifacts with checksums, capabilities, model runtime/preprocessing, class mapping, feature schema, output units, supported crops, release/evidence status. Register candidate -> verify manifest and actual load -> contract/golden tests -> shadow/isolated evaluation -> owner approval -> atomic activation -> health verification -> rollback. Active version pinned per request/operation; historic results retain actual versions. Never remove active, referenced or rollback artifacts; retire after dependency checks. No arbitrary code upload/execution from HTTP or user input; reviewed plugins only.
- Rules 1–4 existing core lifecycle and Rule 5 guidance lifecycle must remain compatible. A modification is a new reviewed version, not editing a pinned frozen artifact or regenerating its hash. Add new rule nodes through explicit typed contracts; graph validates allowed nodes, declared prerequisites, output/input schemas, scope, cycles, ordering, applicability, missing-data behavior, activation/rollback. Do not make safety interlocks editable graph nodes. Preserve six canonical plans and allow safe approved extensions. Existing optional-fields-absent behavior stays intact unless changed with explicit owner decision and regression evidence.
- Climate replacement must preserve feature order/time cadence/horizon or supply a new validated adapter and explicit contract version. Disease replacement must normalize confidence scale (0..1), label mapping and unknown/abstention semantics. No silent fallback to an unrelated model. Missing artifact or dependency is reported; independent branches still work. Model version changes do not silently invalidate prior operation authorization or historic records; reconcile active operations before incompatible activation.
- API contract: versioned OpenAPI, documented validation/errors/pagination/filtering; authenticated user/device identities bound server-side to farm/plot/resource. `farm`/`plot` alone are NOT authorization. Only server decisions issue bounded commands. Device acknowledgments are receipt, not proof of movement/delivery. Record evidence and command/version IDs. UI must distinguish requested, authorized, moving/running, confirmed, failed and unknown.
- Deployment modes: test fixtures, simulation, commissioned physical. Separate device namespaces, credentials, databases/storage or equally strong isolated boundaries, topics, UI badges and logs; no simulated telemetry may authorize physical movement. Hardware activation is server-side privileged and fail-closed, not a request flag. Default disabled. No mixing simulated and observed histories.

## 4. Hardware baseline v2 (owner/team-provided intended BOM)

Record as new version; preserve original `docs/M3/OWNER_HARDWARE_INVENTORY_V1.json` byte-for-byte. Quantity/intended role only, not a datasheet, installed inventory or calibration certificate.

| Part | Quantity | Intended role |
|---|---:|---|
| ESP32-WROOM-32 DevKit V1 38-pin | 1 | Main sensor/control node |
| ESP32-CAM AI-Thinker + OV2640 | 1 | Color image node |
| BME280 | 1 | Indoor T/RH/pressure |
| ZTS-3002 7-in-1 RS485 | 1 | Soil moisture/temp/EC/pH/device-reported NPK |
| BH1750 | 1 | Lux |
| MQ-135 | 1 | Raw air-quality indicator, NOT calibrated CO2 |
| YF-S401 | 1 | Flow pulses; calibrate actual flow/volume |
| Float switch | 2 | Low/high level discrete, never invented tank % |
| R385 DC 12V pump | 1 | Bounded irrigation |
| 5V single-channel relay | 1 | Pump switching |
| SG90 servo | 2 | Window A and Window B |
| MAX3485 RS485-TTL 3.3V | 1 | Soil bus interface |
| Red/green/yellow LED | 1 each | Fault/healthy/confirmed image upload |
| Active 5V buzzer | 1 | Local critical alarm |
| 2N2222 | 1 | Buzzer driver candidate |
| 12V 5A supply | 1 | Power candidate, load/peak verification required |
| XL4015 buck converter | 2 | Separate 5V control/servo supply branches |
| FTDI USB-TTL | 1 | Camera programming, verify logic/power |
| 220 ohm resistor | 3 | LED current limiting candidate |
| 1k ohm resistor | 1 | Transistor base candidate |
| Jumper wires, breadboard | set / 1 | Low-current prototyping only |
| 6mm ID hose, connectors | ~2m / 2–4 | Verify actual fittings/flow |
| IP65 enclosure, camera mount | 1 each | Protection/mounting; validate ingress and heat |

Engineering additions **not yet confirmed purchased**: independent position feedback for each window (candidate 4 limit switches), appropriate white lighting, fuses, inductive-load suppression, safe terminals/wiring, emergency disconnect, mechanical stops; possibly GPIO expander or different actuator after pin/power/load review; true CO2 sensor and external measurements if needed for real climate contract. Do not assume SG90 torque adequate or 12V/5A supply sufficient. Confirm exact modules, levels, startup/boot strap behavior, ADC/Wi-Fi compatibility, pulse noise, relay ratings, power margins, water isolation, no high-current loads through breadboard. Mains work only by qualified person. Resolve whether windows act in group/sequentially; each has independent identity and state even when group demand shared. No assumption that sending PWM equals position feedback.

**Feature compatibility gate:** cucumber ten raw features Tair, Rhair, CO2air, VentLee, Ventwind, Tout, Rhout, Windsp, Rain, Iglob; six readings spaced five minutes, 10-minute prediction horizon, existing 122 engineered features. Verify exact training definitions for vent/wind/rain/radiation etc. MQ-135 raw gas response ≠ CO2 ppm; BH1750 lux ≠ Iglob W/m² or verified PPFD; one BME280 cannot observe two locations; weather API requires freshness/location/units and cannot automatically prove local hazards. Neither servo angle nor limit switch label establishes training-feature encoding. Preserve unknown/unsupported state; explicit fallback/blocked paths, not fabricated inputs. Tomato temperature persistence fallback, CatBoost diagnostic only; GRU RH; cucumber native LightGBM/XGBoost/ExtraTrees ensemble. Disease: tomato EfficientNet-B0 10 classes (development/validation blocked), cucumber EfficientNet-B0 + YOLO11n selective fusion 6 classes (external validation pending). No retraining, silent weight replacement, held-out test rerun/tuning without separate approved protocol. Color JPEG from OV2640, backend RGB conversion and existing per-model preprocessing. Validate camera-domain performance using independent non-reserved test data and qualified labels; do not assume model confidence = correctness. Fixed camera only observes its field of view.

## 5. Dependency-ordered engineering checkpoints

Checkpoint IDs below are new plan identifiers unless already recorded. A checkpoint is a bounded deliverable with targeted tests, durable commit, pushed evidence and reviewer disposition. Design/implementation can overlap only across isolated authorized branches with stable contracts. Do not launch all checkpoints in one Arena prompt. Gate names do not imply completed work.

### M3-E — dual-window ventilation and safety (current critical path)

| Checkpoint | Implementation/deliverable | Acceptance evidence |
|---|---|---|
| E-PLAN | Publish this plan, inventory v2, requirements/decision register, old-to-new crosswalk; inspect existing architecture and report discrepancies; docs-only | Exact base/HEAD, old files unchanged, no runtime/flags changed, owner/reviewer ratify plan |
| CP03C-A | Close current boundary gaps: raw bool/string coercion (versions/values), trust projection after unknown/failure, foreign-scope error mapping, consistent time snapshot, read-only expiry semantics; targeted fixes only | Positive/negative boundary tests, old lifecycle and persistence regressions, no bypass |
| CP03C-B | Dual-window schema and migration: greenhouse demand shared, window identity separate; additive migration of single-vent records, historical event/operation IDs, versions, references preserved; explicit legacy mapping/unknown for second window; per-resource locks and group policy | Migration from real legacy schema with nonempty history, restart, no fabricated second-window state, rollback/recovery plan; partial failure and concurrency |
| CP04A | Persistent manual override: actor/reason, scope/window/group, expiry/release, version, conflict precedence. Explicit double opt-in; no unsafe overrides; no fake stop of in-flight movement; fresh evaluation on release | Activation/release/replay/restart/expiry/start interlocks, independence of windows, no auto queue replay, scope isolation |
| CP04B | Hazard/fault matrix: heat/cold/RH/weather, stale/missing, mismatch/jam, loss of feedback, communication, conflict precedence; desired vs authorized vs reported state; local protection requirements for future firmware | Table-driven scenarios, unknown stays unknown, no blind retry/open/close, actual movement never assumed; no physical transport |
| CP05 | Wire shared controller into unified climate monitoring and cycle routes, preserve legacy advisory response and independent R4/R5; expose group and per-window state and proposal | Tomato/cucumber real-inference six-sample traces, explicit operation lifecycle only, failure branches, no preplant/open-field vent, scope/expiry/manual tests |
| CP06 | Full regression, real model runtime and release integrity check, acceptance docs and M3-F handoff | Exact tested SHA, raw logs, no excluded mandatory suites, known cucumber and timezone issues investigated/closed or explicitly blocked; no physical approval |

Implementation details to preserve: CP03B already has initialize/evaluate/create/transition/get operation/get state routes; extend without duplicate authority. States awaiting_ack -> acknowledged -> moving -> result_pending -> confirmed, terminal failed/expired/cancelled. Evidence after start and pending event, pre-motion failure retains credible prior state, post-motion unknown unless independently reconciled. Weather interlock, reason-specific hysteresis/dwell/anti-chatter and trusted timezone intact. Existing provisional timing values are not hardware limits. M3-E acceptance is software-only. New physical schema must not map historical single-window confirmation to both windows. Group partial success/failure visible, do not let aggregate command imply two results. Revisit confirmed-state trust bug before relying on it. If migration cannot be proven, stop and request design decision, not reset database.

### M3-F — IoT, device identity and durable transport simulator

| Checkpoint | Deliverable | Acceptance evidence |
|---|---|---|
| F01 | Contract freeze v1+: device registry (main, camera, sensor, pump, window A/B, indicators); ownership, capability and enrollment, auth; MQTT/HTTPS topic/API definitions; persistence design/ADR; API mocks for UI/Firmware | Schema validation and negative fixtures; scoped identity, revocation, version compatibility; approved broker/security/DB choice or explicit local simulation fallback |
| F02 | Durable telemetry and heartbeat ingestion, quality/method/freshness, boot/session ID + sequence, server time, calibration provenance, separate raw/normalized data; status worker | Multi-device and multi-farm replay/stale/out-of-order/reboot; no default fabricated readings; restart; device-offline detection without user polling |
| F03 | Durable command ledger, per-resource desired/reported state, transactional outbox, expiry, ack/retry/reconciliation, exact event identity; connect pump and both vents through existing services | Lost/duplicate/late ACK, duplicate delivery, stale commands, conflict, broker loss, server restart, partial window failure; command receipt ≠ result |
| F04 | Continuous bidirectional software simulation, MQTT broker candidate (e.g. Mosquitto), transport adapters, camera command stub, local interlock simulator; no physical connection | Repeatable scheduled telemetry/commands/feedback across reconnect, fault injection, no actuation; same domain path as future real gateway |
| F05 | Integration/release gate and handoff | Full regression, contract fixtures, transport traces, security tests, independent acceptance |

MQTT candidate with TLS/ACL, per-device credentials, topics scoped by trusted server registration; QoS 1 duplicates expected, never promise exactly-once actuation. Never retain executable stale commands. HTTPS for JPEG; REST for client apps; FCM for push. Device boot/reconnect must reconcile before enabling control. Local hardware watchdog and independent stop bounds required later, not inferred from simulator. No insecure TLS bypass or embedded shared passwords. Determine actual topic/transport contract through ADR before firmware integration. 

### M3-G — storage, automation, embedded-camera backend, six journeys

| Checkpoint | Deliverable | Acceptance evidence |
|---|---|---|
| G01 | Database schema and repository layer from F01; expand existing SQLite safely; selected final SQL engine compatibility/migrations; auth, users/farms/plots/crop sessions, tenant isolation | Real nonempty migration, foreign keys/indexes/transactions, restore test, cross-tenant access rejected, no two competing authoritative states |
| G02 | Durable scheduler/event workers and automation mode, scoped cadence buffer, periodic climate/soil/rule execution, capture schedule, status monitoring; recover jobs and reconcile on restart | No Swagger/manual polling required, concurrency/duplicate jobs safe, missing model/sensor isolated, clear simulation state |
| G03 | Embedded-camera upload/capture jobs, ID/scope/time/source binding, size/type/quality checks, retries, image storage and inference job, R5 guidance, event correlation and upload receipt | Real JPEG through same disease adapter, duplicate upload dedupe, wrong device/crop rejected, upload failure vs inference failure separated, no image fabricated, no unknown disease claim |
| G04 | Central fault/alert engine, deduplicated incidents, severity, ack/resolution, notification outbox/FCM adapter, per-device LED/buzzer intent; alerts independent of user app being open | Low tank/no flow/unknown window/offline/bad reading/camera fail/disease cases, notification provider fail/retry, ack not resolution, red/green/yellow behavior, no alert storm |
| G05 | Component replacement hardening across registries/graph/clients (Section 3), SDK/contracts and simulator/GUI support | Install candidate model and rule, contract failure rejected, activate compatible reviewed version, rollback, dependency/cycle failure, old results unchanged; no changes to frozen science artifacts |
| G06 | Six journeys integration acceptance and staging release | Real model inference where supported, J1–J6 positive/negative, auth/scope, offline/restart/independent branches, end-to-end simulation pump + 2 windows + camera + alerts, full regression |

**Storage design**: current SQLite is durable irrigation/light/vent simulation persistence. Preserve it while extending. Decision: propose PostgreSQL for concurrent final backend, SQLite for local development/tests if parity proven; MySQL remains an alternative if team chooses. F01 records ADR (engine, migration strategy, concurrency, storage, hosting, backups); do not change database engine without owner approval. Use one source of truth for each state. Tables/entities: users, membership/roles, farms, plots, crop_sessions, devices/capabilities, sensor/calibration records, telemetry, weather observations, model/rule/profile versions, prediction/evaluation runs, image metadata, capture jobs, operations/events, desired/reported state, water ledger, alerts/notification outbox/delivery attempts, audit log. Unique constraints + transactional mutations + optimistic concurrency; immutable event evidence, timestamp UTC with trusted farm timezone, retention/size policy, authenticated access, backup/restore and migrations. Keep image bytes in protected file/object storage with hashes and references; reports generated from history. Never store tokens/passwords in logs/repo. Physical and simulation histories isolated. If SQL engine changes, do not discard existing data or claim migration passed with empty DB only.

**Automation**: periodic background jobs run even when clients closed; heartbeat watchdog is server worker plus device-local safety later. Persistent event state, retry/backoff, dedup and recovery; notify when confirmed and send recovery notification only upon evidence. Red LED means fault/unsafe, green only required local healthy/fresh status, yellow nonblocking 2-second pulse after backend durable upload receipt (not model accuracy), buzzer critical fault with mute distinct from resolution. Two floats infer below-low/between/above-high or contradictory/unknown based on commissioned polarity; not continuous percentage. Fault isolation: camera failure never disables independent safe irrigation or vent; missing climate input never blocks otherwise valid R4. User messages describe detected symptom and troubleshooting, not guessed root cause. App notifications depend on delivery/permissions/connection, local alarm remains independent.

### M4-A — firmware development (can prepare early after F01 contract freeze)

| Checkpoint | Deliverable | Acceptance evidence |
|---|---|---|
| A01 | Hardware schematic, pin map, power budget, component exact manuals, network/bootstrap and safety design; confirm independent feedback and additions; separate camera/main projects | Reviewed board variant and pin constraints, safe defaults and electrical review; unresolved items marked not commissioned |
| A02 | Main controller C/C++ firmware: drivers with typed outputs for BME280, RS485 soil, BH1750, MQ-135 raw, flow pulse, two floats; calibration configuration, time/identity and MQTT telemetry | Reproducible PlatformIO/ESP-IDF or Arduino-ESP32 build (ADR), host tests/driver mocks, stale/fault quality, reboot/sequence; no guessed registers or pin map |
| A03 | Main controller pump/dual-window state machines, local independent runtime/flow/tank/endstop/interlock checks, watchdog, manual emergency stop, LEDs/buzzer; safe boot/reconnect | Host/fault tests and compiled firmware, fail-safe before network, duplicate/expired/foreign command rejection, no uncontrolled restart, no fake feedback |
| A04 | Camera firmware: OV2640 color JPEG, PSRAM/config, capture schedule/on demand command with IDs, HTTPS upload/receipt, bounded retry and optional offline queue, heartbeat | Reproducible build for exact camera board, host/adapter tests; malformed command rejected, network/upload failure, no secrets in binary defaults; no disease inference on MCU |
| A05 | Firmware packages and commissioning instructions, versioned config, provisioning/reset/recovery, USB/FTDI steps, bench test checklist | Clean builds, hashes, dependency versions, test logs; actual flashing/physical acceptance deferred until hardware ready |

Firmware is real source compiled to binary, flashed onto each board only in commissioning. Backend decides within approved policy; firmware independently enforces safety and reports actual measured result. Hardware team assembles and tests under supervision; Arena can implement code, docs, simulator/builds, not physically connect or certify a circuit remotely. No GPIO/relay/servo execution via Arena's software test environment.

### M4-B — Flutter and engineering GUI (parallel after F01)

| Checkpoint | Deliverable | Acceptance evidence |
|---|---|---|
| B01 | Discover actual existing Flutter/GUI sources and status; reuse agreed project, do not overwrite teammate work. Shared OpenAPI examples, generated/typed client or validated hand-written client, mock server, auth contract, error/state mappings | Compatibility with current routes and mock fixtures; no hardcoded credentials; owner approves UI scope |
| B02 | Flutter onboarding: login/account, farms/plots, environment + intent, crop/stage, device enrollment/setup and calibration/status checklist | Widget/contract tests; user cannot enroll other user's device; offline/error/resume states |
| B03 | Flutter dashboards and all six journeys; soil/weather/crop results, model availability, camera capture/history, climate/irrigation/vent state, reports | Every supported workflow via real backend staging; confidence/coverage/provenance visible; no fake success or unknown treated as normal |
| B04 | Safe control UI, automation settings, manual override, operation progress and independent window state, notifications/FCM/history/ack/mute and help | Authz, unsafe controls disabled, command not confirmation, stale/offline handling, push registration/revocation, accessibility and basic usability |
| B05 | Engineering GUI / prototype: select real-data read-only or isolated simulator, scenario presets J1–J6, editable synthetic inputs, actual model inference option, component version diagnostics, command/events timeline, camera/fault injection, restart/reset only simulation | GUI and Flutter share services; no shadow rules; simulation controls cannot touch real devices; reproducible scripted demo with no required Swagger |
| B06 | App/GUI release candidate | Builds, widget/integration tests, real staging client traces, screenshot evidence, installation/runbook; independent review |

If no existing Flutter or GUI code is present in the authorized workspace, report and agree a new location/branch; never create a conflicting project silently. UI design, mocks and typed contracts may advance without finalized hardware; real-client acceptance depends on G06. GUI platform/framework remains an explicit decision (reuse current if viable; lightweight web client candidate). No separate copied backend for prototype.

### M4-C — physical bench, calibration and staged integration (human-assisted)

| Checkpoint | Deliverable | Acceptance evidence |
|---|---|---|
| C01 | Safe bench power/logic and separate node boot, flashing/provisioning; outputs disconnected/default disabled | Owner/embedded team measurements and wiring review; no load until verified |
| C02 | Real sensors, float polarity, water flow calibration, soil register/method evidence, indoor/outdoor sources, exact feature compatibility | Calibration records with units/ranges/timestamps; unsupported inputs remain unavailable; dry/no-water interlock test |
| C03 | Camera setup and independent labeled color samples, lighting/framing/focus; automated capture/upload, one-leaf scope; evaluate model performance | Captured images and inference traces; independent data, accuracy/abstention/confusion where supported; no use of frozen held-out for tuning |
| C04 | Commission pump with bounded low-risk test loads, local cutoff, flow mismatch/dry-tank, actual delivered-volume reconciliation; each window separately with independent feedback, end limits, mechanical load and partial failure | Measured runtime/flow/positions, stop tests, disconnect/power interruption, no unconfirmed movement; safety approval before next stage |
| C05 | Physical transport and app integration read-only then one actuator at a time, controlled authorized operations, finally bounded automatic policy if approved | Device auth, live telemetry, measured results, local protection with backend unavailable, safe startup, no old command replay |
| C06 | Integrated prototype acceptance | All six journeys appropriate to mode, real camera and monitoring, faults/alerts, safe manual/auto and recovery; evidence signoff owner + reviewer + hardware/agr. specialists where required |

No automatic physical authorization until thresholds/electrical/mechanical and runtime reproducibility gates close for the exact commissioned setup. If no scientifically approved threshold exists, demonstrate advisory and explicitly bounded supervised hardware test separately, not normal autonomous farming. Do not silently mark research profiles verified. A missing feedback sensor blocks confirmed-position automation; missing calibrated model features blocks dependent forecast or uses documented validated fallback only. Safety takes priority over demo completeness.

### M5 — release, reproducibility, deployment and dissertation evidence

| Checkpoint | Deliverable | Acceptance evidence |
|---|---|---|
| 5.01 | Release engineering, dependency lock and Windows/Linux byte-stable artifacts (see Section 6), build/runtime packages | Fresh install, pip check, manifest verification, real models, entire regression on supported systems |
| 5.02 | Security/privacy/backup, operational deployment decision (local gateway/LAN or hosted), authenticated services, secrets/provisioning and monitoring | Authorization tests, TLS/ACL, restore drill, retention, background worker/restart, reachable endpoints from actual devices and app |
| 5.03 | Final end-to-end UAT and fault injection; measured performance, long-run/restart tests | J1–J6, component replacement/rollback, simulation and physical labeled separately; app and GUI; pump/two windows/camera/alerts; user self-service without engineering console |
| 5.04 | Dissertation handoff + release runbook, install/config docs, evidence matrix, final inventory/diagrams/ERD/API, demo script and limitations | Evidence tied to exact source, model/firmware/client versions, documented open limitations, actual metrics not invented; no unsupported citations/results |
| 5.05 | Independent final acceptance and owner delivery decision | Release manifest, artifact integrity, test reports, commissioned scope and blockers, explicit merge/tag/deployment authorization if desired |

## 6. Known technical debt and release gates (track now, resolve at earliest relevant CP)

- `M3-B-RUNTIME-EXCEPTION-001` remains OPEN: isolated Arena environment OpenCV dependency mismatch; Windows pip check pass is not global closure. Clean reproducible supported install, dependency check, real inference and complete tests required before deployment/physical commissioning. Freeze pins after evidence; no monkeypatch of package metadata or silent skip.
- Cucumber strict end-to-end test and excluded trusted-timezone test file: verify exact baseline and failing assertion, inspect code/numerical tolerance and real inference. Repair actual defect or obtain documented scientifically/engineering justified decision with regression; do not broaden tolerance just to pass. Full suite `python -m pytest tests tests_disease -q` (plus new test directories) without unexplained exclusions at closure. CP06 must not be declared green before evidence.
- Windows CRLF changes affected core rule checksums and native LightGBM loading; demo temporarily restored original Git bytes after validation. Add narrow `.gitattributes` policy for integrity-sensitive artifacts and tests across checkout modes (no mass newline rewrite). Preserve original frozen artifact bytes/checksums. Release manifest stale relative to development source; define versioned release manifest generated from exact tested packaging, distinguish development integrity from release acceptance. Never modify expected digest solely to accept unknown changed data. Verify actual release bytes and compare full source tree.
- Existing `models_loaded` flags and scoped buffer health semantics need review for accurate model-specific/device-specific status, not a global health claim. Lazy loading safe under concurrency; runtime failures explicit. Fix as targeted separate checkpoint if confirmed.
- Existing soil/profile/scientific gaps: provisional thresholds, NPK method distinction, USDA texture, calibrated VWC, true external conditions, CO2/PPFD/Iglob/vent training semantics. Preserve research limitations in UI/report and automation eligibility. No automatic chemical treatment.

## 7. Parallel execution — how Arena and team can work without collisions

Critical path: E-PLAN -> CP03C -> CP04A/B -> CP05/06 -> F gates -> G integration -> physical acceptance -> M5. After F01 contracts are reviewed, firmware (A01–A05), Flutter/GUI (B01–B06) and storage design can be prepared on isolated authorized branches in parallel with F/G, using versioned fixtures. They integrate only after dependencies verified. Before F01, allow documentation, mock design and hardware inventory/pin feasibility studies, not incompatible runtime changes. If only one Arena session/branch is supported, execute sequentially in small checkpoints; never create another branch by bypassing the session. New branches explicitly approved and based on accepted exact head; no implicit merges. Owner/team work already in progress must be discovered before any edits. Documentation team uses agreed proposal and evolving evidence pack, not development logs as final results.

Each Arena prompt includes one checkpoint ID; expected branch/base SHA; allowed files/scope; prohibited changes; deliverable; tests; stop criteria. Agent must inspect source before coding. Push a small normal commit promptly after targeted tests to avoid workspace reset loss; expensive full suite can follow on exact source with separate evidence commit. Do not claim a green suite if only focused tests passed. Do not change unrelated accepted baselines. No unbounded agent loop. If reset, report missing files and restore from pushed head; no destructive reset of owner's original worktree. If user provides hardware measurements, store safe non-secret evidence with owner approval.

### Common definition of done (applies to every CP)
1. Scope and exact source identity known; actual diff minimal and justified; accepted historical branches/evidence/frozen models unchanged unless separately authorized as a new version.
2. Positive, negative, boundary and relevant regression tests; commands, exit codes, counts/skips/failures, environment and exact SHA. Mock vs actual inference vs physical evidence explicitly separated. Full regression required at milestone gates; targeted tests between gates to keep progress efficient.
3. API/contracts/docs and any schema migration/rollback notes updated; dependencies and limitations documented; no secrets. Source plus durable evidence available remotely. CI where configured; absent CI not described as passed.
4. Independent reviewer checks actual remote SHA, files/diffs, tests/evidence and safety behavior. Owner acceptance required for milestone advancement, new branch or scope decision; merge never implicit. If a CP fails, give one targeted correction prompt, not a broad rewrite.
5. Evidence package: checkpoint, base/head, changed paths, tests and raw logs (use tracked `.txt` if `.log` ignored), versions/hashes of affected artifacts, test environment, open findings, rollback/restore steps, explicit physical-enabled false until commissioning. Commit source before large tests; evidence-only commit references tested source SHA. No generated bulky binaries/datasets in repo without approved delivery path.

## 8. Final acceptance checklist (product-level)

- [ ] J1–J6 correctly route to actual components with correct inputs, missing-data and unsupported-crop behavior, no preplant auto actuation, independent irrigation/disease/vent branches.
- [ ] Replace a compatible reviewed model and rule, rewire an approved dependency safely, reject incompatible/cyclic changes, roll back without corrupting history or unsafe active operations. Registry operations accessible to authorized maintainer only, not arbitrary end user.
- [ ] Device onboarding and scoped authentication; both ESP32 nodes exchange messages; complete telemetry-to-result lifecycle; duplicate/late/restart/reconnect and local safety tested.
- [ ] Actual database migrations, data isolation, operation accounting, image history and alert history survive restart; tested backup/restore; no duplicate irreversible effect.
- [ ] Independent per-window feedback and partial failure, pump measured delivery and both float states; bounds/safety, actual sensor calibration, confirmed feature compatibility; no assumptions about unknown positions or water volume.
- [ ] Embedded camera takes color images automatically/on request; durable receipt/metadata, actual model prediction plus R5; validation on camera-domain samples; no automated pesticide authorization.
- [ ] Automatic faults and notifications without user polling; local LEDs/buzzer, acknowledged vs resolved, connectivity recovery; no blanket guarantee of push receipt.
- [ ] Flutter full onboarding and six journeys, monitoring, safe controls, reports and alerts; engineering GUI/simulation separate data and no ability to actuate physical device from simulator.
- [ ] Reproducible clean supported installation, full test suite, exact release manifest, Linux/Windows where supported; no concealed runtime blockers.
- [ ] User can run a commissioned prototype from documented installation and normal app UI; no manual developer API calls for ordinary operation; hardware limitations/approved operating scope clear. Any unapproved physical capability remains disabled and explicitly reported.
- [ ] Graduation evidence pack maps requirements -> design -> implementation -> actual tests; proposal remains conceptual, dissertation contains only verified results. Owner controls final merge/release.

## 9. Open decisions to resolve in their checkpoints (not blockers for E-PLAN)

| Decision | Proposed default / needed proof | Gate |
|---|---|---|
| D1 dual-window mapping/group strategy | Separate physical identity, conservative migration; group demand, independent state and partial failure; owner approve exact strategy | CP03C-B |
| D2 persistence engine | PostgreSQL candidate, preserve SQLite; team/owner decision and migration proof | F01/G01 |
| D3 broker/provisioning/network | MQTT TLS + HTTPS, local LAN first candidate; hosting and auth design review | F01 |
| D4 firmware stack and pins | PlatformIO/Arduino-ESP32 candidate, exact board variants/electrical review | A01 |
| D5 actuator feedback/electrical additions | Four limit switches or equivalent; lighting, electrical protections, actual loads; owner approves purchases | A01/C04 |
| D6 model-feature measurement compatibility | True CO2/outside/radiation etc. if justified; verify contracts, explicit unavailable/fallback otherwise | F01/C02 |
| D7 GUI framework, Flutter source and ownership | Discover actual sources, reuse; no overwriting teammate work | B01 |
| D8 operational thresholds/validation | Agronomist and local calibration, explicit policy approval; otherwise simulation/advisory/supervised demo only | C04/C05 |
| D9 alerts/push/storage deployment | FCM candidate, protected image storage, tested local/cloud deployment | G03/G04/5.02 |
| D10 final branch/merge strategy | Existing stacked draft chain preserved; owner explicitly decides integration and release | 5.05 |

## 10. First action: E-PLAN (documentation-only, no feature code)

On current assigned M3-E branch at expected `fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd`, Arena should inspect current repository and original execution plan; publish a copy of this plan under `docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V3.md` relative to active backend root, publish `OWNER_HARDWARE_INVENTORY_V2.json` alongside existing V1 as proposed inventory, and add a concise checkpoint/crosswalk and decision register (may be one companion document). Preserve original plan/acceptance records, frozen artifacts, source code, migrations, tests, UI and dependencies. Review actual paths and identify inconsistencies; do not silently rewrite this scope or claim a new implementation. V2 inventory is not active hardware config. Verify JSON syntax, docs consistency, changed-file allowlist and remote commit. One normal commit/push to assigned branch only if permitted; PR #6 stays draft. No CP03C/CP04A implementation until reviewer confirms plan and owner accepts. If unable to receive the file or push, report blocker and exact current SHA; no substitute branch or invented evidence. Subsequent prompts will address the next CP only.

## 11. Source basis and limitations

- Owner's expanded 46-page master proposal (English), particularly sections 3.4, 4.1–4.12 and appendices C–V, and updated hardware inventory screenshots in conversation; new engineering requirements explicitly confirmed by owner/team.
- Remote PR #6 and branches fetched for this plan; exact code baseline `fb77eb6`. Original `docs/M3/M3_A_EXECUTION_PLAN.md`, `ARCHITECTURE_AND_COMPONENT_REPLACEMENT_GUIDE.md`, `config/workflow_graph.json`; M3-B/C/D acceptance records and M3-E contract/PR evidence reviewed in prior project work. Old handover is historical, not latest state.
- This is a proposed engineering plan, not tests newly run, hardware datasheet verification, deployment approval, timetable or a claim that all requested capabilities are completed. Estimates and design choices require proof at relevant gates. No modifications have been made to GitHub by the reviewer.
