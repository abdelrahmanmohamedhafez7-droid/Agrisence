# AgriSense AI V1 — Master Engineering & Integration Delivery Plan

**Revision 4.0 — proposed delivery companion to frozen Master Plan V3**  
**Prepared:** Sunday, 29 November 2026 (Cairo)  
**Target:** Tuesday, 1 December 2026, 10:00 AM Cairo time (planning assumption, not a guarantee)  
**Primary objective:** Complete the backend and all integration-facing software so externally developed Flutter and Embedded clients can connect with minimal changes. Preserve all original engineering, safety, scientific, and final acceptance requirements.

> This is a planning and handoff document, not an acceptance record or evidence of new implementation. It does not replace, modify, or waive `AGRISENSE_MASTER_ENGINEERING_PLAN_V3.md`. Owner authorization and independent review remain required at the existing gates. This local file has not been committed to GitHub. The companion Arena prompt authorizes only the next checkpoint (S3), plus planning/contract discovery; further implementation requires the appropriate authorization.

## 1. Executive decision and team responsibilities

The owner clarified that Flutter and Embedded/Firmware are being developed by other team members and are not yet finished. The backend must not wait for their source delivery, nor must Arena create duplicate client or firmware projects. Our deliverable is a modular, tested, reproducible, independently operating backend, together with authoritative integration contracts, staging/mock services, a simulator/engineering interface, and handoff instructions. We must be able to plug the team's clients into the verified backend after delivery. Actual client interoperability and physical commissioning cannot be certified until the relevant source, builds, devices, and evidence exist.

| Workstream | Responsibility | Acceptance boundary |
|---|---|---|
| Backend, AI, Rules, calculations, orchestration, IoT ingress/egress | Arena implements; ChatGPT independently reviews; owner authorizes | Complete actual functionality, no fabricated inputs, full tests, immutable evidence |
| Database, scheduler, camera backend, alerts, API and transport | Same backend workstream | Durable, scoped, authenticated behavior in approved deployment mode |
| Component extensibility and integration SDK/contracts | Backend workstream | Real install/replace/disable/remove/rollback tests; not only documentation |
| Engineering GUI and simulator | Backend workstream, reuse existing approved components or obtain location/framework approval | Independent engineering/test client sharing actual domain services; no physical execution |
| Flutter source and application | Flutter team | Backend provides contracts/mocks/staging; client team implements and proves actual client behavior |
| ESP32 and ESP32-CAM firmware, wiring, local protection | Embedded team | Backend provides protocols/fixtures/staging; team supplies code/builds and physical evidence |
| Physical commissioning | Owner + embedded team + qualified reviewers | Read-only first, verified safety and calibration before any actuator permission |
| Final release/merge | Owner decision after independent evidence | No implicit merge, release, or production/physical approval |

### 1.1 Two delivery gates, not one ambiguous claim

**Gate SW — Backend Software Ready for Integration.** All applicable backend milestones complete: S3–S5, B4, F02-C, F03–F05, G01–G06, backend/contract portions of M4-A/M4-B, and the applicable clean-install/security/deployment/release evidence of M5. Working staging or approved local LAN environment; actual models where supported; end-to-end simulated device events; stable versioned integration packages; independent operations without UI polling; component lifecycle demonstrations; no physical enablement. A candidate is not SW acceptance if required backend work, secure transport, deployment reproducibility, or contract validation is still missing. If a dependency on external teams cannot be exercised, mark the actual target-client evidence pending rather than claim tested interoperability.

**Gate FULL — Fully Integrated Prototype.** Gate SW plus actual Flutter and C/C++/ESP32 interoperability, client/firmware builds and tests (M4-A/B), physical bench/calibration/commissioning (M4-C), final end-to-end M5, approved operating scope and owner signoff. Hardware availability or a UI screenshot is not proof of integration. Physical operations remain disabled if prerequisites cannot be established with the fixed inventory.

Tuesday morning is the intended Gate SW target, not a deadline that changes Gate FULL requirements. A partial package may be useful for read-only integration but must be labeled honestly; no premature gate closure.

## 2. Source identity and recovery baseline

| Item | Exact identity / status |
|---|---|
| Repository | `abdelrahmanmohamedhafez7-droid/Agrisence` (private) |
| Active working branch | `arena/39adb68d-agrisence` |
| Remote HEAD independently read on Nov 29 | `8bda49e34da22f1fb0be1d74a26ed79f40c1e81b` |
| Tested S2 executable | `748fadca4e2cbc142f829d45a172f82e0ef6090c` |
| S2 deterministic midnight test-only commit | `c6427c068653b37ddd8440008648e497d3cd71fe` |
| Accepted S1 executable | `3f8b8bca701dc8350365e9d3b9b028e6fb112fc4` |
| Accepted S1 evidence | `e9c89f542f8423b7858ae0aeba5e131b7d0d7d84` |
| Accepted B3.1 | `4d7d5c9dac8763d3fefc293c66b0040f2cd7a582` |
| F01 bounded offline baseline | `8ddc0bb0122284fa7e4028e897dcb2fa98207e07` |
| Original dirty workspace | `fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd` — preserve |
| Separate notebook delivery | `arena/4b693cfa-agrisence`, `c47f4a9e3c4d49245865c98ec271d55f19ab5062` — do not touch |

Active backend root (all paths below relative to this root unless stated):

```text
Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/
```

The owner has not sent either prior resume or S3 implementation prompt. S2 is reviewer-recommended, **not yet owner-accepted on the remote branch**; S3 has not been started as an authorized slice. Sending the companion prompt records explicit bounded S2 acceptance and authorizes S3 only. Preserve historical branches, PRs and the dirty original checkout. Do not switch to archived workspace copies or the separate Agrisence notebook workstream. No force-push, destructive reset, retarget, merge or implicit branch creation.

### 2.1 Existing completed or bounded milestones

| Milestone | Actual state at baseline |
|---|---|
| M1/M2 | Existing models, backend and initial integration baseline; historical evidence retained |
| M3-A | Architecture audit and engineering plan |
| M3-B | Conditional AI/software integration; supported local model regression restored; runtime exception still open |
| M3-C | Soil, nutrient and crop suitability software |
| M3-D | Irrigation and pump simulation software |
| M3-E | Dual-window ventilation and simulation safety; CP06-2 regression recorded |
| F01 | Owner accepted offline structural simulation Gate A; v3 reference, legacy retained; actual C/C++/Dart/network/security gates open |
| F02-A | Durable ingestion design baseline |
| F02-B1 | Bounded managed SQLite foundation and schema |
| F02-B2 | Bounded device registry, bindings, capability grants, sessions, replay primitives |
| F02-B3.1 | Owner accepted bounded synthetic reference mathematics, not physical calibration |
| F02-B3.2-S1 | Owner accepted bounded soil/R1/R2/nutrition/texture compatibility |
| F02-B3.2-S2 | Reviewer recommends bounded climate/light/R3 acceptance; owner record pending |
| F02-B3.2-S3/S4/S5 | Earlier partial work exists, remaining implementation and acceptance pending |
| F02-B4 onward | Not started as authorized checkpoints; reuse existing historical services, not blanket claim of absence |

### 2.2 Latest historical evidence

On `748fadca4e2cbc142f829d45a172f82e0ef6090c`: 3,595 collected; **3,594 passed, 1 conditional skip, 1 warning, exit 0**; 148.34 s pytest time. S2 focused 299 passed; S1 focused 563 passed; historical eight Rule3 failures plus cucumber routing 9 passed; trusted-dose file 12 passed. S1 ledger 44 families, 413 concrete probes, 1,736 static profile leaves and dynamic profile grammar. S2 ledger 27 families, 16 Rule3 parameters, 219 path comparisons. These are scoped tested results, not percentages of project completion. The final evidence HEAD is 29 docs/evidence files beyond the executable. The earlier midnight failure and corrected separate test-only commit remain historical. The conditional absent-Ultralytics test is skipped when installed; real cucumber inference is separately exercised. Existing Starlette/httpx warning is recorded. No tests were rerun in preparing this plan.

### 2.3 Runtime resume and release debt

- Local supported environment previously retained: Python 3.12.12, SQLite 3.50.4, zlib 1.3.1, OpenSSL 3.0.20, local GLVND, exact recorded package inventory. Last verified freeze SHA-256 `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`.
- Resume from current pushed SHA; verify local checkout identity, original dirty workspace fingerprints, all 26 protected scientific artifact digests, six registered component artifacts, owner inventory V2, registry and downstream Rule2. Run `bash scripts/f02_b3_2_runtime/runtime.sh --preflight` and pip check; reuse functioning runtime. Do not assume environment survived the pause.
- Preserve recorded Torch-first bootstrap, CPU/thread settings, private disposable test databases and exit-code capture. Never modify package metadata or hide failed tests. Rebuild only if necessary using documented commands, exact archive digests and retained supported dependencies.
- `M3-B-RUNTIME-EXCEPTION-001` remains open. Local success is not clean-host reproducibility. Verify fresh supported install, native dependency/artifact checks, actual inference and full regression before deployment; include Windows/Linux byte integrity where applicable. Resolve old runtime-manifest/line-ending concerns from V3 on evidence, not by regenerating expected hashes for unknown changes.
- An independent clean-runtime workstream can prepare verification in an isolated environment on an exact reviewed SHA, if authorized and supported; do not delete the functioning environment. It is not a substitute for final exact release verification.

## 3. Product scope and six journeys

The system is a bounded graduation-project prototype for open field and greenhouse decision support, camera disease guidance, independent irrigation and dual-window ventilation, automatic monitoring, alerts and history. It must work without Flutter or Swagger running. No medical/agronomic or commercial performance claims beyond verified evidence. No automatic pesticide/fertilizer prescriptions or physical commands from predictions.

| Journey | Environment / intent | Required processing | Independence and restriction |
|---|---|---|---|
| J1 | Open field / selected crop | R1 + weather context → R2 selected assessment | No auto actuation, climate forecasting or image requirement |
| J2 | Open field / recommendation | R1 + weather → R2 ranking | Coverage/missing criteria explicit, not probability of success |
| J3 | Open field / existing crop | Soil/nutrition/texture and weather; optional R4; optional disease/R5 | R4 only under applicable existing software simulation/advisory contract; no greenhouse prediction/ventilation |
| J4 | Greenhouse / selected crop | R1 + indoor/outdoor context → R2 | No auto commands before planting |
| J5 | Greenhouse / recommendation | R1 + observations/context → R2 ranking | No planting clearance from incomplete evidence |
| J6 | Greenhouse / existing crop | R1/nutrition/texture; climate→R3→vent; independent R4→pump; optional disease→R5; alerts/history | Each branch explicitly unavailable/degraded/available as appropriate; no hidden model fallback |

Current catalog: 18 open-field (cucumber, tomato, garlic, sweet potato, potato, pepper, eggplant, lettuce, onion, faba bean, strawberry, melon, watermelon, grapes, citrus, mango, guava, date palm), 9 greenhouse (cucumber, tomato, pepper, eggplant, lettuce, onion, strawberry, melon, watermelon). Wheat/maize archived. Climate and disease models only tomato/cucumber in current approved catalog. Valid profile structure is not scientific approval. Never substitute another crop model for an unsupported crop.

## 4. Target architecture and ownership boundaries

```text
External main ESP32           External ESP32-CAM            External Flutter
 sensors / local safety       capture / JPEG / heartbeat    user interface
        | MQTT / reviewed             | MQTT + HTTPS             | REST
        +-----------------------------+--------------------------+
                                      |
               versioned transport, schema, authentication & tenant scope
                                      |
                 raw event ingress / validated client request gateway
                                      |
            registry + channel bindings + profile/calibration authority
                                      |
                quantity normalization + feature compatibility layer
                                      |
                  workflow graph / model & rule adapters + registries
                        |                           |
            advisory results / history       pump + dual-window services
                        |                           |
             scheduler / camera / alerts      operations / ledger / outbox
                        +---------------------------+
                                      |
                        repository / durable storage / audit
                                      |
                engineering GUI / test clients / scoped projections

 Simulator -> same domain contracts and services -> isolated simulation environment
```

Target architecture; not a claim that all connections exist now. Current source inventory includes `model_registry.json`, `agrisense/registry.py`, `agrisense/model_lifecycle.py`, `component_registry.json`, `config/core_component_registry.json`, `services/core_component_registry.py`, `config/workflow_graph.json`, `services/workflow_graph.py`, `models/crop_model_router.py`, `preprocessing/feature_compatibility.py`, `api/app.py`, `api/unified_workflow.py`, `services/persistence.py`, `iot/`, `services/vent_controller.py`, `services/vent_simulation.py`, `services/rule4_simulation.py`. Discover actual current entry points; reuse them, do not duplicate business rules. No UI, firmware, or sensor may directly select a trusted principal, model authorization, safety policy, or active scientific release by passing a flag.

### 4.1 Stable contracts

Versioned canonical data: deployment/mode, tenant/farm/plot, node, capability, resource/channel, binding revision, boot/session, event ID/sequence, schema version, unit, method, time, source, quality, calibration/profile identity, compatibility disposition and model/rule versions. Separate raw claims from validated/normalized observations, eligibility and authorization. Preserve historical versions and units. Separate desired/requested/authorized states from measured/confirmed results. Transport DTOs map to domain contracts; no sensor-specific values leaked as universal quantities; client presentation cannot re-scale already normalized values. Use documented error envelopes and explicit unknown/unavailable states.

### 4.2 Modularity is a mandatory executable acceptance gate (G05 + G06)

The owner requires easy replacement of **any supported model, rule, sensor, profile, or adapter** without cascading changes to core orchestration or external clients. Compatible replacements must not require rewriting core services, workflow routes, UI, firmware protocol, or unrelated consumers. An incompatible quantity, changed inference signature, class mapping or safety contract requires a new reviewed adapter/contract/version; ease of replacement never means arbitrary plug-and-play scientific validity.

Existing foundations must be retained; do not create another registry, shadow workflow graph, parallel DB authority, or universal plugin loader. Use existing model/rule lifecycle and reviewed local plugins, graph and B2 binding/profile facilities. Audit actual callers including direct imports and legacy endpoints; correct bypasses at reviewed boundaries rather than silently changing active selections or pinned source. Signature-aware adapter verification already used by Rule3; preserve actual component identity through invocation and result validation. Keep trusted loading, permission checks, manifest digest checks and per-request/operation version selection coherent. No arbitrary user-supplied code execution/upload.

#### 4.2.1 Model lifecycle

1. Register immutable candidate version with artifact digest, runtime/dependencies, supported crops, input schema/order, shapes, units/methods, preprocessing, cadence/horizon, output labels/units/confidence semantics, quality and evidence status.
2. Verify artifact bytes and reviewed code, load the actual artifact in isolation; run contract/golden tests, negative cases and relevant real inference. Reject incompatible feature order, missing inputs, wrong labels, bad output/nonfinite values, unsupported crop, dependency or digest failure. Normalize outputs through adapters rather than change stable client projections without versioning.
3. Shadow/isolated test candidate; explicitly approve and atomically select compatible version (no implicit activation). Pin the selected version for each request/operation; historical results remain reproducible by identity. Reconcile incompatible in-flight operations before changes.
4. Check health and actual routing after activation. On failure, rollback through registry with recorded reason; if neither version is viable, explicit unavailable, independent components continue. Never silently fall back to an unrelated crop.
5. Disable/retire/remove only when dependencies, history, rollback and in-flight references permit; preserve version evidence and artifact retention policy. Never delete active/rollback/referenced versions.

#### 4.2.2 Rule and workflow lifecycle

- Preserve active R1 `team_v1_2_4`, R2 `rule2_comprehensive_v3` (rollback v2), R3/R4 `team_v1_2_4` at baseline. R5 existing guidance lifecycle separately. Edit as new reviewed immutable version, not overwrite pinned file/hash. Register, preflight, contract test, isolated activation, real consumer execution, rollback and retirement. Include actual R1–5 coverage; no lifecycle bypass via direct call.
- New rule/node: typed input/output contract, declared dependencies, supported journey/crop/stage, failure/optional behavior, ordering, permission and safety class. Graph validates missing prerequisites, incompatible schema, duplicate/unknown nodes, cycles, scope, unsafe order, and atomic graph activation/rollback. Existing six journeys and independent branches remain valid. Safety interlocks are not freely editable workflow nodes.
- Keep output identities and component version provenance in historical results; no retroactive recomputation as if old result used new code. Incompatible configuration requires explicit version/adapter and review. Non-actuating candidate tests only.

#### 4.2.3 Sensor, channel and profile lifecycle

1. Register model/capability/channel identity; document actual quantity, native encoding (registers/ADC/pulses/switch), unit, acquisition method, range, quality, expected cadence/location, physical limitations. Do not infer physical manufacturer specs from software fixtures. Establish supported versioned decoding/calibration and uncertainty policy with explicit commissioning status.
2. Bind channel to canonical quantity and consumer roles with exact scope, node, revision, method/profile pins; retain old profile bytes, digest and binding history. Use accepted B2 lifecycle and B3.1 reference calculations.
3. For replacement: validate candidate contract and calibration in isolated simulation, new binding/profile revision, invalidate old session as required, reconnect/re-resolve new authority, test changed coefficients and output while old result remains unchanged. Required sensor loss must block dependent inference/control; optional sensor suspend/removal affects only dependent branch. Never substitute guessed values or grant authority through old session.
4. For removal: explicit disable/suspend/revoke/retire lifecycle as appropriate; dependency impact and safe unavailable state; retain historical observations, tombstones and references. Reintroduce with reviewed identity/revision/session, not unauthorized reactivation.
5. Same quantity with different unit can use an approved exact conversion; different quantity/method needs explicit validated transformation and consumer acceptance. A synthetically correct formula is not a field calibration or model eligibility proof.

Existing B3.1 synthetic replacement evidence: fixture revision 7/profile 1 input 20 -> 41, revision 8/profile 2 -> 61; old session invalid, historic 41 intact, optional BH channel suspension leaves temperature available. This is not yet G05 full system replacement acceptance or physical commissioning.

#### 4.2.4 Adapter/transport, database and client replacement

- Versioned REST and device message contracts decouple external clients. Add compatible fields or explicit negotiated new versions; never silently downgrade or change semantics. Adapter conformance test against stable positive/negative fixtures. Replace broker or gateway only after proof of trusted publisher identity, TLS/ACL, reconnect/replay semantics and same domain paths. No client-specific duplicated backend.
- Repository interfaces and reviewed migrations preserve one authority for domain state; database-engine replacement is not currently approved. SQLite is approved for isolated simulation; PostgreSQL remains candidate pending owner decision, nonempty migration/parity, backup and rollback evidence. Do not claim generic database portability without tests.
- Flutter team renders stable projections and uses documented commands; embedded team produces device messages and enforces independent local safety. Replace clients independently with contract conformance; no client rule/calibration copy. App/firmware version changes may require adapter negotiation, not modification of frozen AI algorithms.

#### 4.2.5 Executable acceptance matrix (mandatory, proposed test requirements)

| ID | Demonstration | Required outcome |
|---|---|---|
| MOD-01 | Register candidate model, wrong digest/feature/class/shape/runtime rejection | Active version and history unchanged on failure |
| MOD-02 | Actual compatible model candidate activation → real routing → rollback | Same stable client envelope, actual version recorded, no unrelated fallback |
| MOD-03 | R1–R5 compatible reviewed candidate version and actual consumer routing | Valid output, checksum, explicit selection, rollback; protect pinned original |
| MOD-04 | Add test rule node/dependency, reject cycle, incompatible input, unsafe order | Six existing journeys unaffected; graph rollback; no editable safety bypass |
| MOD-05 | Sensor changed calibration/binding/version via real ingestion and consumer boundary | New correct diagnostic/result, historical evidence unchanged, old session rejected |
| MOD-06 | Suspend/remove optional sensor; required sensor missing | Independent components continue; dependent components explicitly unavailable, no fake data |
| MOD-07 | Attempt remove active, rollback, referenced artifact or unsafe binding | Refused; preserve audit/history; safe retirement tested |
| MOD-08 | Change transport/client adapter using same versioned fixtures | Same domain service results, unknown/version mismatch rejects, no hidden downgrade |
| MOD-09 | Concurrent activation / in-flight requests / rollback / restart | Consistent version per operation, no corrupted history, no authority promotion |
| MOD-10 | Replacement with missing dependency or incompatible quantity | Fail closed only dependent component, required safety inputs block operation |
| MOD-11 | Permission, scope, simulation vs physical boundaries | Untrusted users cannot register/activate/delete or cross scopes; no physical effects |
| MOD-12 | Stable integration snapshots before/after compatible replacement | No required change to unrelated API, client, transport, workflow or persistence contract |

Use reviewed test candidates in an isolated registry/store, genuine real artifacts where applicable, explicit synthetic fixtures otherwise. No unreviewed scientific release promotion. For each MOD record actual commands, tests, before/after versions/digests, changed files, history, failure behavior, rollback and evidence. If a replacement is only demonstrated at mathematical reference level, record that limited scope, not end-to-end success.

## 5. Fixed hardware and scientific boundary

Use only owner inventory V2; no new purchases or additions authorized. Inventory describes intended uncommissioned equipment, not an installation certificate.

| Item | Quantity | Canonical role / explicit limitation |
|---|---:|---|
| ESP32-WROOM-32 DevKit V1 38-pin | 1 | Main node; exact pins/electrical review by embedded team |
| ESP32-CAM AI-Thinker + OV2640 | 1 | Color JPEG image node |
| BME280 | 1 | T/RH/pressure; one device cannot independently observe indoor/outdoor simultaneously |
| ZTS-3002 7-in-1 RS485 | 1 | Soil moisture/temp/EC/pH/NPK reported; exact register map and method not physically established |
| BH1750 | 1 | Illuminance lux, not measured PPFD or global irradiance |
| MQ135 | 1 | Gas-response indicator, not verified CO2 ppm |
| YF-S401 | 1 | Pulse count, flow/volume after calibrated coefficient |
| Float switches | 2 | Independent low/high discrete state; not continuous tank percentage |
| R385 DC 12V pump | 1 | Irrigation actuator; command not confirmed volume |
| 5V relay | 1 | Pump switching, exact rating/polarity review |
| SG90 servos | 2 | Independent window A/B commands, not confirmed positions |
| MAX3485 RS485-TTL 3.3V | 1 | Soil bus bridge, exact module verification |
| LEDs red/green/yellow | 1 each | Fault, healthy/fresh, durable image receipt |
| Active 5V buzzer + 2N2222 | 1 each | Local critical alert; driver verification |
| 12V 5A supply, XL4015 | 1, 2 | Power candidates; verify load/peak and separate branches |
| FTDI, resistors, wiring, breadboard, hose, enclosure/mount | V2 quantities | Programming/prototyping/mechanical roles; no high-current load on breadboard |

No additional BME, NDIR CO2 sensor, radiation/wind/rain sensor, feedback switches or electrical accessories are assumed available. Historical V3 lists possible engineering additions as unconfirmed; those are not approved in this owner-directed scope. Missing safety feedback, protection, power/mechanical evidence may block physical commissioning. Record exact unmet prerequisite; do not purchase, invent feedback or bypass it. Qualified team verifies electrical and mechanical safety.

### 5.1 Measurement mathematics and compatibility

| Family | Existing reference contract / required behavior |
|---|---|
| BME | Driver-compensated °C, %RH, pressure; Pa/100 = hPa or approved kPa conversion; retain method/profile/time/scope |
| Soil | Decode documented signedness/byte order/register scale+offset; EC µS/cm /1000 = dS/m; VWC fraction ×100 = %; pH unchanged; NPK reported mg/kg distinct from laboratory plant-available evidence; no guessed salinity/TDS unit |
| Light | BH1750 count conversion under exact mode/MTreg profile; native lux; PPFD estimate = k_par×lux only explicit experimental coefficient; estimated irradiance distinct from Iglob; no hidden double scaling |
| DLI | Time-integrated PPFD/1e6, mol/m²/day; accepted trapezoid/coverage policy, no incomplete day marked complete. Distinguish B3.1 civil-day policy from frozen Rule3 90%/no rejected interval policy |
| VPD | Reference FAO 0.6108·exp(17.27T/(T+237.3))·(1−RH/100); frozen R3 0.61094·exp(17.625T/(T+243.04))·(1−RH/100); air estimate not leaf VPD |
| MQ | Rs = RL·(Vc/Vout−1); calibration-specific Rs/R0 and log fit only under bounded experimental policy; no calibrated CO2 claim |
| Flow | K = reference pulses/reference litres; V_ml = 1000N/K; flow_ml/min = 60000N/(K·dt_s); distinguish rate/volume/pulses, counter rollover/reset/boot/profile/time; no unverified K |
| Floats | Commissioned polarity per independent low/high switch; below/between/above/contradiction/unknown; no 0/50/100% fabricated |
| Servo/pump | Command, receipt, operation result and independent physical evidence distinct; unknown not safe or confirmed |

Accepted B3.1 synthetic objects remain non-model-eligible/non-actuating; they are not B4 authorization tokens. Physical model input requires real verified source/method/calibration and approved consumer compatibility. Legacy scalar behavior is retained explicitly unverified and isolated from physical authorization.

### 5.2 Frozen model contract

Climate raw order: `Tair,Rhair,CO2air,VentLee,Ventwind,Tout,Rhout,Windsp,Rain,Iglob`. Six chronological readings, nominal 300s ±6s, horizon 10 min. Tomato CatBoost 120 scaled engineered inputs (diagnostic), primary temperature persistence, humidity GRU 6×10 plus inverse scaling. Cucumber 122 inputs: 60 raw + 2 cyclical + 6 ten-feature statistic groups (d1/d3/d5/mean/std/slope); native LightGBM/XGBoost/ExtraTrees mean delta. Unknown vent/wind units and training rain encoding remain unknown. No fabricated wind/rain/CO2/radiation/outdoor readings, no silent zero-fill. Disease: tomato EfficientNet-B0 10 classes, RGB 224 preprocessing; cucumber EfficientNet-B0 + YOLO11n selective fusion 6 classes, actual resize/pad/detector and confidence mappings from artifacts. Both retain external camera-domain validation limitations. No retraining or held-out tuning in this plan.

## 6. Remaining backend milestones — dependency-ordered execution

Every checkpoint is independently reviewed on exact source. Existing earlier implementation must be reused. The following is a roadmap, not blanket authorization to implement every stage now. The companion prompt authorizes S3 only. Separate approval for subsequent milestones and branch ownership is required. Design/contract preparation can overlap when isolated and explicitly authorized. Preserve all applicable V3 acceptance obligations.

### 6.1 Complete F02-B3.2 — compatibility

| Checkpoint | Deliverable | Acceptance evidence / stop condition |
|---|---|---|
| S3 | Irrigation moisture/method, calibrated flow, actual volume vs rate, two floats vs tank percentage, Rule4, simulation, dose/state, ventilation and dual-window/weather/position contracts | Independent finite ledger; real verified signature and nested path tests; typed evidence identity/diagnostics; valid legacy cases; no tank % invention, no physical authority, no authoritative simulation write; required safety fail closed, independent branches; full committed regression |
| S4 | Disease model and image preprocessing contracts, active crop/version routing, input MIME/decode/dimensions/RGB transforms, label/confidence scale, selective fusion, Rule5 guidance | Real frozen tomato and cucumber inference; corrupt/unsupported images and crops, missing optional model, model/version mismatch, invalid internal errors propagate; no invented diagnosis or treatment; actual Rule5 boundary and workflow independence; full committed regression |
| S5 | Consolidate all eleven compatibility families and actual six journeys; integrate finite independent ledgers and applicability tests; resolve FC01–FC05 and RT01–RT02 with exact scope | Complete supported field/path matrix incl. active and rollback contracts; positive dimensional diagnostics separate from physical authority; all wrappers, scope/time/quality/profile and missing/degraded cases; real model and rule regressions; protected hashes; local runtime verification; clean-host debt resolved or separately explicitly open, never deployment-ready until closed; bounded candidate + owner acceptance |

S3 implementation detail: inspect `rules/rule4_dynamic.py`, `rules/backend_adapter.py`, `services/rule4_simulation.py`, `services/vent_controller.py`, pump and vent services, `api/app.py`, `api/unified_workflow.py`, profiles and contracts. Use the existing generated matrix `config/f02_b3_2_feature_contracts.json`, its generator and `preprocessing/feature_compatibility.py`. Use the active digest-verified signature for Rule4 positional/keyword/mixed input classification as in S2; no change to pinned rules. Map actual nested Reading/Result/state, configuration and safety fields. Current Rule4 tank-percent comparison must remain blocked/unavailable with discrete float-only evidence. Do not redesign scientific threshold or tank policy; a switch-native policy would require a separately reviewed version. Vent controller distinguishes historical vs current trusted simulated position, reconciliation, faults and independent A/B identity. Missing commissioned feedback cannot enable motion. Assess weather current evidence separately from forecast. No duplicate controller architecture. Test applicable six journeys and actual scalar/typed boundaries.

S4 implementation detail: actual `agrisense` model and guidance registries, existing image validation and disease endpoint/multipart workflow; verify exact frozen preprocessing and selective fusion rather than approximate. ESP32-CAM image receipt does not imply inference successful. Invalid requests and unexpected failures must not be hidden as normal model absence. No new camera capture transport in S4; G03 owns that integration.

S5 ledger FC01: actual field/model/rule inventory, versions, shapes and semantics; FC02: independent compatibility axes and explicit outcomes; FC03: common boundary prevents typed-to-legacy numeric bypass; FC04: source/scope/time/profile consistency; FC05: actual six journeys and independent degradation. RT01 archive verification tests previously exercised; RT02 clean-host verification remains separate until proven. Use actual original B3.2 requirements in historical evidence, not narrower shorthand. No fabricated inputs and no physical execution.

### 6.2 F02-B4 — atomic telemetry/heartbeat ingress

Dependency: B3.2 acceptance and relevant prior design/owner decisions. Scope is trusted **in-process isolated simulation v3** telemetry/heartbeat, not production network ingress, operation evidence, commands or image upload. Reuse managed B1 database, B2 grants/session/replay state and B3.1/B3.2 contracts. Use exact design `docs/M3/M3_F_F02_A_DURABLE_IOT_PERSISTENCE_DESIGN.md` plus later accepted B1/B2 policies, resolve any remaining decisions before implementation.

- Accept exact raw bytes and server-owned trusted simulation context; expected `f01-msg/3.0` explicitly selected, never wire-selected/downgraded; strict raw JSON/JCS/SHA verification and kinds limited to telemetry/heartbeat. Legacy versions remain separate offline/compatibility paths.
- Start authorized serialized transaction (`BEGIN IMMEDIATE` under existing managed coordinator). Re-read deployment, principal/credential, node, boot/session, binding revision, capability and current scope grants. Reject mixed unauthorized plot/channel or stale/retired context before dedup; no scope enumeration. Require consistent cursor history. Preserve exact raw bytes, immutable event identity, source observation and trusted receipt time separately.
- Replay key (deployment/node/boot/stream/sequence) plus event ID and content digest. Exact authorized duplicate returns original durable receipt without freshness refresh. Conflicting digest/ID, ID reused under another key, old sequence reject. New sequence above cursor records gaps and accepts atomically; initial sequence policy per accepted design; safe integer exhaustion, no wrap.
- Transactionally persist event, every observation or heartbeat, applicable normalization and immutable profile snapshot, gap, audit and cursor. Never partially accept a frame. Verify quantity/method/profile/grant; unsupported inputs are explicit unknown/unavailable, not fabricated. Typed register tuples, switch pairs and counter intervals require explicit reviewed representation; do not silently use generic numeric fields as their replacement.
- A durable receipt follows successful commit only; rollback on any partial failure, injected commit failure, lost response, process restart, concurrent writers/revocation, duplicate after restart. Preserve historical domain records. B3.1 synthetic evidence is not authority. No power-loss durability claim without actual tests.

Acceptance: actual raw-byte ingress tests for cross-tenant/environment/node/session/binding/channel, revoked identities, boot tombstones, sequence first/gap/max/conflicts, duplicate no refresh, atomicity at each write, concurrent races, restart/replay, lost response, precise raw evidence and profile snapshot; complete relevant regressions and owner review before F02-C. Keep physical disabled.

### 6.3 F02-C — durable freshness, recovery and status worker

Dependency: B4. Implement independent status worker on durable accepted receipts, not user polling. Distinguish device claimed state from server liveness; online/degraded/offline/unknown and per-channel freshness. Trusted clock and applicable approved thresholds, source timestamp vs server receipt, late data never overwrites newer eligible projection, duplicate never refreshes. Clock regression/future claims, stale sessions/bindings, reboots, restart recovery, worker races and idempotent transition handling. Expose scoped state, no assumption offline means pump stopped. Review scheduling/lease/outbox/clock policies before implementing. Tests use deterministic time, boundary cases, concurrency and no UI. Separate from G02 broader orchestration.

### 6.4 F03 — command ledger and transactional outbox

Dependency: F02 acceptance and reviewed command/operation design. Reuse pump and dual-window services rather than copy their state machines. Device and resource identities separate, pump resource `v1:[farm,plot]`, windows `vent_v1:[farm,plot,"a"|"b"]`, no legacy windowless default. Server-owned authorization, typed intent/limits, exact command/event correlation, expiry, no replay of expired executable command, durable inbox/outbox, idempotent ACK and operation evidence, retries and restart reconciliation. Receipt != physical outcome; delivered volume and position require qualified independent evidence. Distinguish desired, authorized, acknowledged, running/moving, confirmed, failed and unknown; unknown delivery/stop cannot authorize another unsafe operation. Scoped transactions and reconciliation across domain boundaries; no claim of cross-DB atomicity. Preserve existing simulation/domain accounting and trusted-dose tests.

Acceptance: duplicate/lost/late ACK, expired/conflicting command, broker outage, retry/reconnect, old boot/session, partial window failure, stale operation, restart at each commit/dispatch boundary, no duplicate irreversible effect, scope isolation and no simulation→physical authority. Do not send actual physical commands.

### 6.5 F04 — continuous transport simulator and secure gateway integration

Dependency: F03 + separately reviewed transport and principal propagation design. Build continuous bidirectional simulated node clients using real versioned contracts and domain paths: telemetry/heartbeat, command/ACK/result, main node, camera command stub, local interlock/fault simulation; reconnect and repeatable scenarios. Candidate MQTT Mosquitto only if trusted publisher principal propagation (or reviewed equivalent) is proven; per-device credentials, scoped ACL, TLS, no shared credentials, no executable retained stale commands, QoS1 duplicates expected. HTTP/HTTPS camera upload and REST client contracts are distinct from MQTT. F01 offline validation is not network authorization. Do not expose an insecure mock as production; if secure transport remains blocked, report it and retain explicit isolated simulation, no SW-ready claim for transport. Actual ESP32 interoperability later.

Acceptance: automated transport trace, malformed/foreign/auth failures, reconnect, boot/version negotiation/no downgrade, expiry and dedup, local interlocks/faults, no actuation, continuous backend operation with clients closed. Same domain services as approved future gateway; no alternate rule engine.

### 6.6 F05 — IoT integration gate

Complete F01–F04 traceability, exact protocol versions, fixtures and security tests; nonempty persistence/restart/rollback/replay; full regression including real models and all accepted slices. Independent reviewer and owner decide bounded IoT acceptance. Supply verified message examples for external firmware team, clearly label simulation vs physical. Actual target-language and device evidence remains open until supplied. No merge or physical authorization.

### 6.7 M3-G — autonomous backend and complete application-facing services

| CP | Deliverable (reuse existing services) | Required acceptance |
|---|---|---|
| G01 | Expand reviewed repository/storage layer; users/roles/membership, farms/plots/crop sessions, device ownership, auth and authorization, histories, migrations, backup/restore | Nonempty migration, FK/unique/index/transaction constraints, tenant isolation incl. IDOR and revoked access, restore and downgrade protections, one state authority, no secrets. SQLite local simulation policy; no unapproved PostgreSQL migration |
| G02 | Durable scheduler/workers for climate windows, soil/rules, scoped monitoring, automation modes, capture jobs/status, restart/reconcile, backoff and dedup | No manual Swagger/API polling or open Flutter needed; concurrent/duplicate jobs safe; scoped cadence; missing model/sensor isolates branch; worker health, deterministic tests and restart recovery |
| G03 | Camera capture scheduling/on-demand, capture/job IDs, authenticated device/scope/time/crop, streamed JPEG size/type/quality checks, protected image storage with hash, durable receipt and independent inference job, real model+R5 | JPEG size limit per F01 15 MiB, verify actual bytes/metadata/digest; duplicate upload dedup, invalid/wrong device/crop, restart/retry, upload receipt != inference success, no invented image or diagnosis; storage retention/access review |
| G04 | Central faults/incidents/alerts, severity, dedup, ack vs resolution, notification outbox/delivery retries, FCM candidate integration and registration/revocation, LED/buzzer intents | Low tank/no flow/unknown vent/offline/invalid reading/camera/model/disease failures; no alert storm, recovery requires evidence, provider failure visible. Red fault/unsafe, green required healthy/fresh, yellow 2s nonblocking after durable upload receipt not inference; buzzer critical/mute not resolution. Real external push provider delivery only if configured and tested |
| G05 | Full component replacement hardening as section 4.2: model, rule, sensor/profile, graph, adapter, client and dependent contracts | MOD-01–12 executable evidence; replace and rollback actual version, independent optional removal, incompatible/cyclic changes rejected, audit/history intact, no physical operation; no new architecture or unreviewed code upload |
| G06 | Complete J1–J6 and staging acceptance across actual AI/rules, IoT, persistence, automation, camera, alerts, GUI and external API contract | Real inference where supported, positive/negative and degraded behavior, auth/scope, offline/restart, end-to-end simulated pump and both windows/camera/alerts, replacement/regression evidence, full suite. Actual Flutter and MCU tests deferred only if sources unavailable and explicitly marked pending |

Storage entities: users/roles/memberships, farms/plots/crop sessions, nodes/capabilities/channels/bindings/sessions, calibration/profile history, immutable events/observations, weather, model/rule/graph versions, predictions/evaluations, capture jobs/images, operations/outbox/desired/reported state, water ledger, alerts/delivery attempts/audit. Keep trusted farm timezone and UTC instants distinct. No migration on original protected data; test representative nonempty copies and versioned backup. WAL-aware consistent backup, restore in isolation, security rollback/revocation/replay history checks, supervised re-enrollment if trust history cannot be established. Confirm deployment, retention, RPO/RTO and final engine with owner rather than guess. Do not add two competing authoritative stores.

## 7. Integration delivery packages — no waiting for external code

Our task is backend-side readiness. The external team's project source is not currently present in the verified backend Git tree (1,882 entries, no pubspec.yaml/Dart or PlatformIO/Arduino source identified). This does not establish absence from their repositories or machines. Do not create a duplicate project or implement their screens/drivers without explicit approval. Use the following interface deliverables to work independently, and share versioned packages early as checkpoints close.

### 7.1 Flutter integration package (M4-B backend-facing deliverables)

Produce a versioned, machine-readable and human-readable handoff derived from actual accepted routes/response contracts. Do not invent routes or claim proposed mocks are live. Include:

| Package item | Content / proof |
|---|---|
| OpenAPI + endpoint inventory | Exact method/path/version, parameters, request/response schemas, auth/scopes, errors, pagination/filtering, status semantics and implemented vs planned status |
| Typed DTO/contract fixtures | JSON schemas, validated examples for all six journeys, onboarding/device enrollment, calibration status, dashboard/history, report, climate/soil, irrigation, vents A/B, capture/image/inference, alerts, automation, safe command/status and errors |
| Mock/staging | Versioned REST mock v2 reference reconciled with actual supported routes; clearly marked fixtures vs live backend; test client can exercise actual staging independent of Flutter; no fake successful response on unavailable capability |
| Auth/session | Login/session/token lifecycle, user membership/farm/plot access, denied/cross-scope examples; no hardcoded production credentials; device enrollment separate from UI claims |
| State mapping | Unknown/missing/stale/degraded/unavailable/unsupported, model version/coverage/quality/provenance, desired vs authorized vs confirmed, upload vs inference, no unauthorized controls, error/retry handling |
| Setup and integration | Base URL configuration for approved staging/LAN, connectivity and certificates, environment separation, sample curl/Python contract client, step-by-step runbook and test accounts provisioned securely; no manual rule recomputation in app |
| Push/alerts | Device registration/revocation, alert list/ack/mute/resolution and optional provider contract; local alarm distinct from push delivery; real provider tests only if authorized/configured |
| Conformance | Positive/negative fixture runner, contract/version diff checks, tenant isolation, independent client integration tests; Dart-target tests when client source/toolchain arrives |

Proposed artifact package `deliverables/integration/flutter/` or approved equivalent: versioned OpenAPI JSON, schemas, examples, mock runner/config, contract runner, integration README, status/feature mapping, exact backend release manifest and changelog. Final paths to be agreed at relevant checkpoint; do not create a competing API implementation. No private credentials in any package.

M4-B01: discover client source/ownership once available, verify actual current app contract and reconcile. B02: external team's onboarding/login/farms/plots/device setup. B03: external dashboards/all six journeys/camera/history. B04: controls, automation, notifications/help. B05: engineering GUI remains our responsibility. B06: actual Flutter build, widget/integration tests and staging trace when the team supplies the app. We provide backend fixtures/endpoints for B02–B04 immediately as they mature; don't claim screens completed, builds green or interoperability proven in their absence.

### 7.2 Embedded integration package (M4-A backend-facing deliverables)

Authoritative contracts and integration harness for main ESP32 and ESP32-CAM. Use accepted F01 reference v3, explicitly preserve legacy versions as designed; no silent wire-selected version or protocol downgrade. Distinguish actual raw message support and future transport semantics. Package must reflect real backend behavior and not assume hardware pin map/registers.

| Package item | Content / proof |
|---|---|
| Device identity | Main/camera, deployment/node/channel/capability/resource IDs, binding revision, boot/session, enrollment/revocation, server-side ownership and scopes |
| MQTT contracts | Reviewed topic map and TLS/ACL/principal propagation, version negotiation, telemetry, heartbeat, command, ACK, operation result, expiry and reconciliation; actual approved topics, not guessed strings |
| Canonical measurements | Per-sensor quantities/native encodings, unit, method, calibration/profile identity, time, quality/status, unknown and unsupported; typed Modbus/register, pulse interval/counter and independent switch semantics only when explicit reviewed contract exists |
| Wire conformance | Strict UTF-8 JSON, bounded integer/length, JCS/SHA-256, UTC timestamps, exact raw/normalized evidence, reference vectors and negative cases; Python/Node results distinguished from actual C/C++/ESP32 tests |
| Camera | Capture ID/scope/device/version, JPEG upload HTTPS contract, actual size/hash/MIME, receipt, retry/idempotency, inference status, no on-MCU inference requirement |
| Safety/feedback | Pump, window A/B separate resource and command/result identities, local safety independent of network; expiry/dedup, no unknown position or measured delivery inference, reboot/reconnect reconciliation, indicators semantics |
| Simulator & staging | Runnable main-node and camera stubs with same contracts, scheduled input, reconnect/reboot/fault/duplicate/delayed cases; sample command/receipt/results, logs and conformance scripts; physical mode disabled |
| Handoff | Approved provisioning/network runbook, required board information and firmware evidence checklist, secret provisioning outside repo, exact release identity |

F01 structural constraints include explicit v3 selection, UTF-8 JSON <=65,536 bytes, no duplicate keys/nonfinite/invalid Unicode, safe integers, aware UTC-representable timestamps, RFC8785 JCS/SHA over content, bounded fields. Verify exact version schema and fixture set rather than re-implement from this summary. Camera actual byte limit per approved contract. Never derive physical authority from caller metadata.

M4-A01: team supplies exact board/pin/power/wiring review, independent feedback and unconfirmed hardware limitations. A02: external drivers (BME280, RS485, BH1750, MQ raw, flow, floats), calibration configuration/telemetry. A03: external local pump/window safety and watchdog/state machine, no uncontrolled restart. A04: external ESP32-CAM capture/upload/retry/heartbeat. A05: actual compiled packages and safe flashing/provisioning checklist. Backend provides verified interface package and simulation to these checkpoints. Actual target C/C++/ESP32 build and real board compatibility remain team-dependent acceptance gates, not waived.

### 7.3 Engineering GUI and simulator (M4-B05)

Discover/reuse actual existing engineering interface; if absent, agree new location/framework (lightweight web client candidate) before implementation. Independent user-facing Flutter and engineering tools share the same backend, services and contracts. GUI should support separate read-only real-data view vs isolated simulator; J1–J6 scenario presets; editable explicitly synthetic sensor/image inputs; actual model inference option; version/registry/compatibility diagnostics; command/event timeline; camera/fault/reconnect tests; simulation-only reset/restart; export evidence. No shadow calculations or real actuation from simulator. Build/test and recorded demonstration without manual Swagger. G05 component diagnostics and G06 full workflow proof included.

### 7.4 Handoff interface freeze and change control

At every accepted milestone, update a single contract manifest with version, source SHA, implemented/proposed capabilities, migration notes, compatibility impact, test fixtures and dependent clients. External teams should target accepted versions, not moving development head. Backward-compatible additions allowed only with documented semantics; breaking changes need explicit version and adapter, conformance tests and owner approval. Provide clear no-data/error/disabled responses instead of guessing unavailable inputs. Do not freeze a production protocol based on offline simulation acceptance alone.

## 8. M4-C and M5 — complete original delivery gates

### 8.1 M4-C physical integration (after hardware and team source/builds available)

| CP | Actual team/owner verification required |
|---|---|
| C01 | Safe bench power/logic, separate main/camera boot, exact board wiring and provisioning with outputs disconnected/default disabled; reviewed electrical limits and qualified team |
| C02 | Actual sensors, register/method/units/polarity, flow calibration, scope/timestamps/quality and feature compatibility, no invented quantities; dry/no-water interlock |
| C03 | Independent labeled color camera images, lighting/framing/focus, real capture/upload/inference, model limitations and abstention; no held-out tuning |
| C04 | Supervised bounded pump/load test, local cutoff and measured volume, flow/dry tank faults; each window separately, end limits/mechanical evidence, independent position, partial failure and power/disconnect stop evidence |
| C05 | Authenticated physical transport and app read-only first; one actuator at a time only after specific approved safety gates; actual command/receipt/result and independent local protection during backend outage |
| C06 | Integrated prototype acceptance, all applicable journeys, camera, faults/alerts, safe control, restart/recovery and owner/independent/hardware specialist evidence |

Fixed inventory may not support complete physical eligibility for all climate features or autonomous actuation. No approved extra sensors or feedback mechanisms. If electrical/mechanical safety, verified feedback or agronomic thresholds are missing, keep affected physical operations disabled and report advisory or approved supervised demonstration scope. No remote certification of a circuit, no GPIO execution in Arena. Tuesday connection should begin safely, not imply authorization to energize loads.

### 8.2 M5 release and dissertation evidence

| CP | Software delivery portion (before Gate SW) | Remaining actual integrated portion (Gate FULL) |
|---|---|---|
| 5.01 | Reproducible supported clean install, lock and artifact hashes, native libraries, actual real inference/full tests, Windows/Linux integrity where supported, versioned release packages | Exact firmware/client release builds and target compatibility |
| 5.02 | Approved local/LAN/hosted deployment, secure auth/TLS/ACL, secrets/provisioning, scoped storage, backup/restore, worker monitoring/restart, staging accessibility | Actual reachability/auth from ESP32 and Flutter, commissioned deployment safeguards |
| 5.03 | J1–J6, simulated IoT and faults, replacement/rollback, long-run/restart, actual backend performance logs, GUI and REST contract tests | Real devices/app, safe approved physical operations, real feedback and measured results |
| 5.04 | Install/config/runbook, architecture/ERD/API, inventory, demo instructions, evidence matrix, limits and actual metrics | Final real integration evidence and dissertation (no unverified claims) |
| 5.05 | Exact backend integration candidate manifest and independent review; owner decides bounded readiness | Final owner release/merge/tag/deployment decision on full verified prototype |

## 9. Schedule, critical path and workstream isolation

The owner's deadline is Tuesday morning. Assuming Sunday 29 Nov 18:33 Cairo start and Tuesday 1 Dec 10:00, the planning window at the earlier estimate was about 39.5 elapsed hours. This document does not claim current time or work remaining is measured precisely. Earlier rough estimates assumed one engineer/agent and reused existing work; actual duration depends on Arena session limits, runtime survival, defects and review. No guaranteed finish, no promise of background work, no expectation of continuous human work without rest. Checkpoint evidence takes precedence over target time.

| Backend work | Indicative engineering effort (not elapsed guarantee) |
|---|---:|
| S3, S4, S5 | 7–12 h |
| B4, F02-C | 7–13 h |
| F03, F04, F05 | 11–19 h |
| G01, G02, G03, G04 | 13–23 h |
| G05, G06 | 5–9 h |
| M5 backend release | 5–9 h |
| **Sequential backend subtotal** | **48–85 h** |

These are initial judgement ranges, not empirical predictions. Integration package preparation and GUI may require additional effort unless already incorporated in milestone work. Actual Flutter/firmware implementation is outside our execution scope; external availability is unknown. Clean-host runtime can add substantial effort. The deadline is aggressive even without writing external app/firmware. The total project including physical work cannot be promised for Tuesday.

### 9.1 Dependency path and legitimate acceleration

```text
Resume → S2 owner record → S3 → S4 → S5 → B4 → F02-C → F03 → F04 → F05 → G01..G06 → SW release
                              |                 |                   |             |
      Independent contract / GUI preparation using accepted versioned fixtures (authorized isolation)
      Independent clean-host runtime / deployment preparation (authorized isolation)
      External Flutter and firmware work continues independently; no waiting for source
                                   ↓
      Integrate/test packages against final exact accepted backend → Gate SW
      Actual client/firmware interoperability + C01–C06 + final M5 → Gate FULL
```

G workstreams can overlap only where their required contracts and data ownership are fixed and there is explicit authorization: schema/repository and auth design, GUI/contract preparation, camera/alerts designs, runtime verification. Integration of actual executable G changes still follows dependencies and independent checkpoints. Do not allow two writers to mutate shared registry, schema, workflow or API contracts in conflict. If only one Arena session is supported, do not assume parallel agent availability; execute sequentially, reuse tests and avoid duplicate analysis. Owner approves any new branch/worktree or independent contributor; no bypassing Arena restrictions. ChatGPT can inspect/review available repository evidence; it has not started another implementation agent.

| Target window | Backend priority | Independent preparation (only authorized) |
|---|---|---|
| Sunday evening | Resume, S2 acceptance, S3, begin S4 if reviewed | Contract inventory and integration-package skeleton; identify actual GUI/runtime requirements |
| Monday morning | Finish B3.2 S4/S5, B4 | Prepare versioned fixtures/staging instructions; isolated clean-runtime verification |
| Monday daytime | B4, F02-C, F03 depending on review | Contract package updates and G design preparation on non-conflicting scopes |
| Monday evening | F04/F05 then G, as gates actually close | Backend client conformance, GUI, camera and alert preparation against accepted contracts |
| Tuesday before connection | Complete remaining accepted G/release work if feasible; exact status and safe handoff | Package tested interfaces, exact versions and remaining blockers; no fake green status |

This is a prioritization calendar, not an assertion that the sequential critical path fits. At deadline, if Gate SW incomplete, produce a versioned **partial/read-only integration handoff** with exactly verified interfaces, actual blockers and the next checkpoint. Leave unverified control disabled. Do not skip tasks to meet a label. A complete plan remains in force after Tuesday if work remains.

## 10. Checkpoint execution, acceptance and evidence discipline

1. Verify expected SHA, ancestry, exact active root and checkout; restore only from durable commits. Read relevant original design and acceptance evidence. Check protected state and functioning runtime. Do not run tests with shared mutable production DB.
2. Build finite actual field/contract inventory first; independent expected-vs-actual path/category oracle, real boundary probes, mutation tests; avoid adding individual aliases in endless revisions or treating function existence/counts as coverage. Cover all relevant supported representations and explicit non-applicability. Shared helper comprehensively tested once plus actual entry-point proof; no gratuitous Cartesian products.
3. Implement minimal bounded changes; reuse existing helpers, actual registries, adapters, graph and DB. Focused tests while coding; commit meaningful work and push promptly; never edit a protected artifact or re-pin to accept unknown drift. If a genuine blocker, preserve actual repro and open disposition.
4. At required gate run full regression once on final committed executable SHA, even if blocker remains (label checkpoint result rather than acceptance). Verify old accepted regression selections, all affected new tests, real inference, startup/import order where applicable; S5/F05/G06/M5 consolidated suites per existing requirements. Do not conceal existing skip/warning, historical failures or interrupted runs. No unexplained new exclusion, tolerance loosening or xfail to pass. Record exact commands, versions, counts, duration, exit codes and database isolation.
5. Verify before/after package freeze, pip check, 26 protected scientific hashes, six core component digests, active/rollback selection, downstream Rule2, owner inventory and dirty checkout fingerprints. Any authorized new candidate remains separate version; protected originals unchanged. Evidence-only commit references tested source; independent reviewer checks diff and raw evidence. Do not attribute historical result to altered source.
6. Classify every bounded contract obligation: `IMPLEMENTED_AND_VERIFIED`, `EXPLICIT_UNAVAILABLE_HANDLING_VERIFIED`, `NOT_APPLICABLE_WITH_REASON`, or `INCOMPLETE_WITH_REPRODUCTION`. Correct unavailable handling can close a bounded compatibility obligation without physical commissioning; it does not close actual deployment or commissioning requirements. An incomplete required software obligation blocks acceptance.
7. Owner approves each milestone/next scope; no automatic merge or release. Keep acceptance record append-only. Track exact known blockers rather than reopening accepted work without reproducible regression.

### 10.1 Required progress record at every gate

- Checkpoint, exact starting SHA, final executable SHA, final evidence SHA, branch and ancestry.
- Scope and changed paths; actual implemented/unavailable/not-applicable/incomplete dispositions; full dependency/contract coverage and executable evidence.
- Targeted and full tests on exact executable, test environment, skips/warnings, errors, raw logs and checksums.
- Model/rule/calibration/graph/API/transport/DB version changes, registry integrity, historical state protection; rollback/recovery procedure.
- Real vs simulation vs mock results distinctly labeled; no physical enabled status without separate approval.
- Remaining dependencies, blocker reproductions, updated delivery forecast and next authorized task.

Proposed append-only plan path in repo: `docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md`. Preserve frozen V3 byte-for-byte. If Arena cannot access this supplied file, report rather than invent its contents. Continue appending progress to `docs/M3/M3_F_F02_B_PROGRESS.md` and new checkpoint evidence. Do not commit copies of secrets, large generated binaries or original protected data.

## 11. Final delivery acceptance checklist

- [ ] Gate SW: all required backend milestones complete and independently accepted; B3.2 integrated compatibility with finite field ledger, real inference and independent degraded outcomes.
- [ ] Durable raw/normalized telemetry, heartbeat, device identity, binding/session/replay, trusted receipts, recovery/freshness worker, tenant isolation, backup/restore.
- [ ] Durable scoped command/ACK/operation lifecycle, expiry, retry, reconciliation and independent pump/A/B, no duplicate effects; approved secure transport verified with continuous simulator.
- [ ] All six journeys use actual models/rules/controllers as applicable; no preplant control; no unsupported crop fallback or invented measurement; optional failures isolated.
- [ ] Backend runs autonomously with Flutter/Swagger closed; scheduler, workers, monitoring, camera, history, alerts and provider outcomes appropriately tested.
- [ ] Camera durable receipt, protected actual JPEG, real model/R5 where supported, explicit unknown/unsupported and no treatment automation.
- [ ] MOD-01–12: actual replacement, addition, removal, rollback, wrong contract rejection, no dependency breakage, scope/permission and history preserved.
- [ ] Versioned integration packages for external Flutter and firmware, complete real endpoint/schema/topic inventory, examples, mocks, test harness, staging and runbooks; no secrets or fake live success.
- [ ] Engineering GUI and simulator share domain services and isolate simulated state; tested scenarios and no physical capability from simulator.
- [ ] Clean supported installation, resolved runtime exception for deployment, dependency/artifact checks, secure staging, migrations/restore, performance/restart and exact full regression; release manifest/source identity and limitations.
- [ ] Gate FULL: actual Flutter/GUI builds and client interoperability, C/C++/ESP32 build/conformance, physical safety, calibration, real camera, staged integration and approved physical operation scope, M5 final evidence.
- [ ] Independent acceptance and explicit owner release/merge decision; no hidden blocker or historical result relabeled.

## 12. Open decisions and blockers

| ID | Decision / blocker | Required handling |
|---|---|---|
| D1 | Dual windows independent identity and group demand | Preserve accepted policy and legacy history; actual feedback and mechanical confirmation later |
| D2 | Final DB engine and hosting | SQLite isolated simulation preserved; production engine/cutover explicitly approved with parity, migration/backup evidence |
| D3 | MQTT/gateway publisher principal propagation and provisioning | No insecure fallback; reviewed secure transport or explicit simulation-only limitation |
| D4 | Exact board/pin/power/firmware stack | External embedded team must supply; no guessed wiring |
| D5 | Feedback and electrical protection absent/unconfirmed | No unapproved purchases; affected physical scope blocked until qualified evidence |
| D6 | CO2/irradiance/PPFD/outdoor/vent/wind/rain feature semantics | Keep explicit unknown/unavailable, no fabricated inputs; compatible replacement under reviewed contract only |
| D7 | Actual Flutter and embedded source/readiness, GUI location/framework | Teams own source; backend can supply interface package now; actual target tests pending; GUI scope/location approval if absent |
| D8 | Scientific thresholds, calibration and operating policy | No unverified release promotion; `TRUSTED_PRODUCTION_CRITERIA` remains empty until approval |
| D9 | FCM, protected image storage, retention/operational deployment | Owner-reviewed provider/hosting choices, credentials external, actual tests; explicit unavailable when not configured |
| D10 | Branch strategy / merge / final release | Owner explicit approval; historical work untouched |
| D11 | Clean host runtime / `M3-B-RUNTIME-EXCEPTION-001` | Mandatory fresh supported deployment verification, not satisfied by local preflight |
| D12 | Tuesday schedule | Planning constraint only; report actual verified software scope; never waive gates |

## 13. Source basis and references

All repository links below are pinned to the independently read baseline. Private repository access is required. This plan is a synthesis of the original roadmap, recorded accepted checkpoints, owner clarification and proposed execution discipline, not a new experimental report.

- [Verified branch HEAD](https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence/commit/8bda49e34da22f1fb0be1d74a26ed79f40c1e81b)
- [Frozen Master Engineering Plan V3](https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence/blob/8bda49e34da22f1fb0be1d74a26ed79f40c1e81b/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V3.md)
- `docs/M3/M3_F_F01_OWNER_BASELINE_ACCEPTANCE.md`, `M3_F_F01_E2_R1_FINAL_CONTRACT_EVIDENCE.md`, `M3_F_F02_A_DURABLE_IOT_PERSISTENCE_DESIGN.md`, `M3_F_F02_B_PROGRESS.md`
- `docs/M3/M3_F_F02_B3_1_BOUNDED_OWNER_ACCEPTANCE.md`, `M3_F_F02_B3_1_SENSOR_REPLACEMENT_AND_INTEGRATION_GUIDE.md`, `M3_F_F02_B3_2_S1_OWNER_ACCEPTANCE.md`, `M3_F_F02_B3_2_S2_R1_CLOSURE_EVIDENCE.md` and exact regression logs
- `docs/M3/OWNER_HARDWARE_INVENTORY_V2.json`, `ARCHITECTURE_AND_COMPONENT_REPLACEMENT_GUIDE.md`, `config/workflow_graph.json`, `config/core_component_registry.json`, `config/f02_b3_2_feature_contracts.json`
- `docs/M3/M3_E_EPLAN_CROSSWALK_AND_DECISION_REGISTER.md` for historical acceptance boundaries; `M3_F_F02_B3_2_RUNTIME_BUILD_COMMAND_MANIFEST.md` and runtime scripts for restoration.

No source code, GitHub records, actual runtime or test results were modified by preparation of this document. The current local Arena environment must be verified on resume. The proposal includes a target time selected for planning, rough effort ranges, and an executable modularity acceptance matrix to operationalize existing V3 requirements. These are planning choices, not evidence of completed work.

## 14. Immediate next action

Attach this plan to Arena with the companion resume/S2 acceptance/S3 prompt. The owner has not sent the earlier prompt; do not run two separate resume/implementation instructions. Verify retained runtime, record bounded S2 acceptance, complete only S3, record this plan without modifying V3, push exact evidence and stop for independent review. Then authorize S4 and subsequent gates in sequence. Prepare independent integration contracts and GUI scopes in the appropriate authorized workstreams; do not wait for Flutter/Embedded source and do not start duplicate client projects.
