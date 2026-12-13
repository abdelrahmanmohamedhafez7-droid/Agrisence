# R6 consumer census — in progress
BASE ad0ee98dfd76346f7e0e341b0558d8a023cf08d3 is sole current-source authority.
Entry HEAD 5d1ed84/tree24b38baf matched prior R5; published8f72cb7961d628520478ca098d272be7d82e7547/tree3d8fc1f9bd2ddce32f3ae5a3cf47e29679e8bc14/parent34274b7aeeb9283df266818114d7189f2ed88781 verified.
Only manifest and General Central disposition differed; incorporated exact two files,
63 hashes/sizes verified. SC01–SC04 remain OPEN fail-closed General Central-owned;
no backend changes, contract freeze or live interoperability acceptance. B/E preserved.

## f02c_read.py1–200
Internal trusted simulation API, not HTTP/authentication: tenant string does not grant
access. ReadScope requires nonempty tenant set/environment; farm/plot only narrow;
node-wide and history grants separately explicit. Projection rows cannot authorize
themselves: current eligible authority must match projected session/boot/revision/tenant,
and authority-valid-from cannot postdate evaluation; undecidable ordering fails closed.
Device claim separately requires exact accepted originating heartbeat boot/sequence,
current session/credential/revision and active heartbeat grant; live telemetry cannot
resurrect a withdrawn claim. Liveness telemetry must recheck originating event's own
channel authority, not any channel on node. Exact event key is boot/stream/sequence,
not display event_id alone. Progress cursor201.

## f02c_read201–300
Origin fallback requires unique event; unknown/ambiguous refuses. Liveness generation
matches recorded boot and origin session/credential/revision; stream heartbeat requires
grant, telemetry requires at least one of that event's own currently eligible channels.
This non-disclosing boolean never authorizes other withdrawn observations. Cursor301.

## f02c_read301–400
node_status refuses caller-owned transaction and opens/commits/rolls back its own
snapshot; combined view uses internal snapshot helper. Tenant AND explicit node_scope
needed. Resolves current node and actual origin before exposing stored verdict. Claim
is independently revalidated even if liveness is valid via unrelated telemetry.
Internal helper relies on caller's snapshot; public boundary is not an HTTP grant.
Cursor401.

## f02c_read401–459,510–609
Invalid claims/liveness redact source identities and values, not relabel as history;
production_thresholds_approved=false. R3 preserves460–509. Historical entitlement is
separate: current active authority and eligible same tenant/farm/plot subject required.
Exact last-known boot/sequence resolves observation and value/unit correspondence;
legacy timestamp fallback must identify exactly one accepted observation, never first
row tie-break. Revocation withdraws historical disclosure without deleting immutable
observations. Function comments claiming absent retained keys describe old code, not
current worker/schema behavior. Cursor610.

## f02c_read610–673
Historical event must match current session/boot/credential/revision and frozen B4
channel+grant+plot predicate. Exact numeric equality required; None never origin proof.
Qualification: historical origin initial resolution is exact, but subsequent event
lookup uses displayed event_id/fetchone rather than full key, unlike liveness's explicit
ambiguity refusal. Do not claim all historical paths are generation-safe beyond code.
Preserved674–824 covers channel selection/current-vs-history; next825.

## f02c_read825–921 EOF
Combined node view owns one snapshot across scope/authority/claims/channel/history.
Slice-only caller gets neither node identity nor liveness/authority/claims; unauthorized
tenant refused non-disclosing. Physical state always NOT_DETERMINED. HTTP contract is
proposal only, deferredG01, never tenant authentication or OFFLINE=>physically stopped.
Read-side missing ranges complete. Next repository/schema actual durable consumers.

## repository1–200
Effective NodeAuthority/ChannelSubject definitions supersede early duplicate dataclasses.
Full active deployment/tenant/enrollment/session/boot/credential/binding conjunction;
missing session never permissive, heartbeat grant additional stream gate. SQL demands
single-valued chain; channel current eligibility enabled+active grant+active plot.
Caller owns managed connection/transaction, repository opens no database. Cursor201.

## repository201–300
Liveness candidates accepted/current exact identity; telemetry per-event observations
must retain at least one granted enabled active-plot channel BEFORE newest receipt
selection. Parsed receipt time with deterministic identity tie-break, no lexical time.
Observation tuple full key links event; unrelated node channel cannot authorize it.
Cursor301.

## repository301–400
ProjectionOrigin resolves event authority from source row not display columns; generic
helper uses event_id fetchone (qualification, not universal ambiguity safety). Actual
worker's select_liveness_evidence compares independently authorized heartbeat/telemetry
by parsed receipt, stream/event tie-break; per-boot sequence never cross-stream chronology.
Legacy latest receipt without authority reports history only. Cursor401.

## repository401–500
Legacy no-authority latest_accepted_receipt query actually lacks disposition filter:
not authority evidence. counted_device_claims only session/credential gate and returns
claim even invalidated: not equivalent to read.py's redacted origin validation. Actual
read consumer uses its own stricter path. channel_subjects resolves active revision,
plot and telemetry grant, preserving ineligible entries for withdrawal. Observation
query joins immutable full event key. Cursor501.

## repository501–600
measurement_candidates ties observation to event session/credential and exact boot,
filters current authority/subject when supplied; SQL lacks explicit accepted-disposition
filter, so protection also depends on admitted immutable ingress observation invariant.
Binding revision scoped query, chronology deferred parsed values. Projection column
lists separate selected/last-known/attempt lineage. Write decisions compare evidence,
not ranking FRESH over STALE. Cursor601.

## repository601–700
Insert/update/skip projection decisions: absent incoming selection is withdrawal and
must clear stale authority; older present receipts/observations cannot displace newer.
Equal semantic time tie secondary check uses original text equality (do not universalize
canonicalization of evidence). Unchanged payload skips evaluated time update; observation
not falsely refreshed by evaluator. Parameterized row identity writes only projection.
Cursor701.

## repository701–819 EOF
withdraw_channel clears current flag and all selection columns, leaves last-known.
Absent-subject helper is weaker: clears core selection but not current_available;
read-side eligibility is consequential, helper alone not complete confidentiality.
Claim source tuple is written with device_claim constant; skip may retain earlier same
claim lineage, read independently revalidates it. High-water SQL monotonic only for
canonical projection instants; cycle immutable append done in worker transaction.
Repository source group complete; qualifications recorded, no implementation fix.

## schema1–100
Additive namespace schema4 exact SQL object inspection main/temp; no path admission
itself. Simulation-only node liveness PK mode/environment/node, no physical state.
Channel projection stores resource scope plus selected and separate last-known exact
boot/sequence. Actual PK and constraints follow; comment claiming plot-key identity
is not yet proof. Cursor101.

## schema101–200
Actual channel PK mode/environment/node/channel (not plot as comment suggests);
scope revalidated in consumers. Claim has authority=device_claim CHECK and own PK.
Policy registry strict identity/version/digest and synthetic qualification, immutable
UPDATE/DELETE abort triggers; PK alone would not prevent replacement. No general
projection row FKs to source or current_available bool CHECK: managed writer and
read-time origin correspondence remain trust boundary. Cursor201.

## schema201–290 EOF
Exact main DDL/reference/version and no temp namespace objects; partial extension
refused. Install requires strict FK/check PRAGMAs and own BEGIN IMMEDIATE; DDL+marker+
policy seed+validation commit atomically/rollback on error. Lease caller owns filesystem
admission; schema module alone neither authenticates caller nor protects same-UID SQL.
Repository/schema question resolved with noted nonuniform legacy helper limitations.

## measurement_context1–100
Operator-trusted in-process simulation, opaque live-context references not public
records as capabilities. MQ/counter harness configs file/digest pinned, strict schema,
synthetic_not_calibrated/trusted_fixture_not_physical classifications. Circuit static
projections are not sensor readings. Counter config explicit source/boot/binding,
modulus<=2^53−1, exact independently classified wrap and bounded<=1h interval/policies.
No source time guessing or raw ADC equivalence. Cursor101.

## context101–200
Switch config pins distinct low/high sources and policy; uncommissioned_not_actuator_
authority; diagnostic physically_commissioned=false/pump_authorized=false. Reference
run exact source/profile/independent instrument pins, synthetic_not_physical,<=1h,
linear3..64 or one positive flow pair, prescribed1s linear schedule. These fixture
identities are not serial numbers, real calibration or registry authorization. Cursor201.

## context201–300
Pinned calibration association exact environment/node/revision/channel/scope source
profile and policy, no constructor-chosen arbitrary calibration. DLI pinned association
selects upstream PPFD estimate policy, rejects ambiguous/missing mapping. Public
SimulationEvidence immutable but not capability; physical_supported/model_eligible
false defaults, classification/admissibility/approval separate. Cursor301.

## context301–400
Constructor exact authority/Sessions/SyntheticPrincipal and unique roles/channels;
bounded records2..1024/lifetime<=48h and pinned active policy/formula whitelist.
Optional MQ/counter/switch/reference features only with exact matching scope/source/
policy/config; separate independent source roles, no raw source impersonation.
Clock nondecreasing until deadline, close destroys refs/captures. Trusted in-process
configuration is assumption, not network auth. Cursor401.

## context401–500
Each calculation owns B2 read transaction, resolves profile/binding/current session,
normalizes trusted value/quality at now and verifies full source evidence/history.
Capture duplicate role/instant refused. Opaque refs owned by this context; inspection
is historical not authorization. _live re-resolves captured registry snapshots;
synthetic configured MQ/switch/reference roles are explicit exceptions. Internal outputs
supported, model_eligible=false, exact profiles/qualities/unique sources/transforms;
public fabricated evidence never accepted as ref. Cursor501.

## context501–600
MQ captures explicit synthetic calibrated-voltage fixture, static supply/load evidence
labelled static_config, no registry voltage authentication. Gas consumes only owned
divider+managed ambient captures and rechecks source liveness. Counter delta exact
pinned run values/times/boot/classification, flow only owned delta/calibration; refuses
caller fabricated provenance. Switch capture exact boolean pair+quality, explicitly
not F01 telemetry. Cursor601.

## context601–700
Switch result must uncommissioned; logical diagnostic separately simulates polarity
and never pump authority. Reference captures match pinned scheduled values/times,
fit exact owned pairs and source live registry; flow run cannot predate authority.
current_vpd normalizes both sources and computes in one transaction. Single-source
calibration/estimate requires assigned role policy and capture exactly at current now,
plus calibration association where applicable. Cursor701.

## context701–734 EOF; compatibility1–100
Daily light accepts distinct bounded owned experimental refs, exact upstream PPFD policy
association, same original authority snapshot across series, revalidated now; no rebinding
old sample to today's session. Context is not durable projection consumer: separate
trusted simulation arithmetic path, outputs always nonphysical/nonmodel evidence.
Feature compatibility explicitly diagnostic, partial matrix; missing fields fail closed.
Public typed objects aren't authority; decision keeps dimensional/scientific/method/
quality/provenance/scope/time/execution axes separate and never grants model/actuator.
Lazy evidence classes reject legacy scalars from typed diagnostic eligibility. Cursor101.

## compatibility101–200
Nonmeasurement config fields cannot accept typed sensor evidence. Dimensional EC
conversion diagnostic only, no value extraction; unknown training semantics unavailable.
History/profile assertions unverified; estimates experimental, DLI coverage not
established. R1/R2 NPK and soil moisture require method applicability; R2 reuses actual
moisture/EC comparability table, distinguishes provisional/not comparable and claimed
comparable still unverified. Public complete DLI cannot self-authorize model. Cursor201.

## compatibility201–300
BME source method must driver_compensated; scope comparison and nonfuture time only
diagnostics, never fresh merely nonfuture. assess_candidate always outcome unavailable,
physical_model_eligible/actuator false even dimensional match. Scalar compatibility
guard raises EvidenceNotEligible for typed evidence; legacy scalar regression path
explicitly unverified, not evidence certification. Cursor301.

## compatibility301–400
Typed climate diagnostic expects exact model-length rows/order/settings cadence and
source time skew; checks feature completeness, temporal/profile/source continuity,
refuses same BME indoor/outdoor masquerade. Returns unavailable regardless diagnostic
success—never numeric matrix. Eligibility exception retains exact evidence, not public
authentication. Cursor401.

## compatibility401–500
Vent diagnostic context follows actual vent_controller crop/stage/environment/daypart
selection and settings, not Rule2 approval; typed selected target invalid. Dynamic
profile finite grammar classifies exact segment paths, no coercion or authority.
Other crop/daypart not-selected is distinct from ambiguous profile. Cursor501.

## compatibility501–600
Dynamic path resolver validates actual profile ancestor membership, supported crop/
environment/context, ambiguous/missing/invalid distinct; typed container remains
invalid, never extracts numeric. Rule3/4 positional paths normalized against actual
active selected callable signature, varargs/unmapped refused diagnostic rather than
assumed component. Cursor601.

## compatibility601–700
Structured dynamic paths must equal real mapping traversal, not forged dotted alias;
simulation profile actual dict keys preserve type and delimiter identity, no key-string
collision granting compatibility. Ambiguous mapping fails for all consequential rule/
irrigation/vent/pump/nutrition/preplant consumers. Cursor701.

## compatibility701–800
Guard recursively inspects dict/list/tuple/Reading/Result with cycle-safe contextual
visited set and metadata, rejects typed evidence before scalar consumer executes.
Does not convert/extract numbers. Optional Rule1 NPK separation is deliberate narrow
exception starting below; no arbitrary nested rewrite. Cursor801.

## compatibility801–900
Rule1 optional reported NPK exclusion avoids fallback substitution; broader S1 separator
copies input, suppresses raw-register fallback for rejected typed optional NPK/salinity/
TDS, records exact evidence decisions. Maintains legacy placeholder mode rather than
silently changing semantics. Structured nutrient precedence preserved, not numeric
extraction or lab-equivalence. Cursor901.

## compatibility901–944 EOF and material scientific/model consumers
Optional structured nutrient sentinel keeps precedence over bare fallback, texture
unavailable not invented; diagnostic serialization excludes arbitrary evidence object,
never recalculates scientific eligibility. Full compatibility executable source read.
The first verbose matrix extraction truncated; NOT counted as complete matrix review.
Immediately replaced by compact material quantity/unit/method/refusal projections,
raw climate order/window, engineered orders and journey applicability (nontruncated).
This is finite relevant consumer review, NOT584-entry general matrix certification.

Direct BASE sources checked:
- config/settings.py1–61, model_config.json/input/models, crop_models.json/crops,
  feature_bounds.json/bounds: ten features ordered Tair,Rhair,CO2air,VentLee,Ventwind,
  Tout,Rhout,Windsp,Rain,Iglob; six increasing readings5min±6s, forecast10min.
  Tair/Tout°C, RH%RH, CO2ppm, vents%, Rain binary0/1 tolerance1e-6, Iglob W/m²;
  Windsp dataset unit explicitly undocumented. Bounds are sanity, not crop targets.
  Matrix leaves some training semantics unknown despite scalar units in bounds;
  absence of training provenance is a qualification, not invented calibration.
- preprocessing/feature_engineering.py1–55 (EOF): per-feature mean/std/min/max/
  change/rate over scaled6×10, rate spans25min. prediction_pipeline.py54–164:
  flatten60 then60 stats=120 CatBoost; GRU6×10, two-target API. Temperature uses
  configured persistence_fallback because model underperformance, CatBoost diagnostic.
  Out-of-training diagnostics no clipping; invalid shape/nonfinite/output range refused.
- cucumber_prediction_pipeline.py1–158 EOF: native ensemble exact manifest/classes/
  feature names/count122. Raw60+time sin/cos2+d1/d3/d5/mean/std/slope each10=122;
  native LightGBM/XGBoost/ExtraTrees predict deltas averaged then added current.
  Same DataValidator6×10 contract; malformed/missing artifact or nonfinite/outside
  output envelope refused, not imputed. CropModelRouter1–128 exact enabled registered
  tomato/cucumber, positive registry horizon10; unknown/disabled/missing pipeline refused.
  No runtime inference executed. Same model requirements do NOT set MCU global cadence.
- preplanting_service.py1–38: guarded actual R1/R2 entry wrappers and required soil
  pH/EC/VWC/temperature vs optional auxiliary nutrient fields; no preplant ML/actuation.
  core_component_registry.py89–170: selects digest-verified builtin/plugin and validates
  no forbidden actuation; invoke itself is not compatibility guard—outer wrappers are.
  config/core_component_registry.json active: R1/R3/R4 team_v1_2_4, R2 comprehensive_v3.
- rules/backend_adapter.py24–64: R3/R4 actual verified signature bound before typed
  evidence guard and invocation; no varargs ambiguity. Preserved R3-E routes optional
  independent open-field Rule4, do not restore old greenhouse-only claim.
- R1/R2 dimensional kinds soil_vwc%VWC, soil_temperature°C, soil_ecµS/cm,pH and plant-
  available NPKmg/kg differ from device-reported NPK. R2 moisture/EC method
  provisional/not comparable cannot become laboratory/physical comparable from units.
  Optional typed nutrients can be excluded with explicit diagnostics without promoting
  their raw fallback; mandatory unsupported inputs remain unavailable/unscored.
- R3 requires actual temperature/RH/CO2/light inputs and separate PPFD/DLI context;
  lux estimates experimental, daily coverage/time/profile restrictions remain. R4 VWC,
  calibrated water_volume mL/flowmL/min, tank discrete state vs continuous% are distinct.
  Typed diagnostic evidence rejected at scalar execution; PWM≠physical vent percentage.
- agrisense/images.py1–61 and rules_bridge.py85–133: R5 consumes decoded safe JPEG/PNG,
  not camera metadata/digest or synthetic nonJPEG.15MiB/20MP/96px engineering caps,
  EXIF orientedRGB;1024 short side guidance only, not trained threshold. Cucumber
  classifier224 padding/YOLO640 vs tomato224 resize guidance is not MCU capture size.
  adapters.py174–230 predicts only registered model classes/version/confidence units;
  inconclusive raw label special sentinel tied exact model identity, no guidance label.
  Disease bridge guards prediction/RH typed evidence, registry-selected rule/guidance;
  inconclusive never specific disease guidance. automatic_treatment/agronomist_approved/
  diagnosis_confirmed false; no agronomic or OOD acceptance from confidence.

## Finite C conclusion
**CLOSED_WITH_DOCUMENTED_QUALIFICATION** for source census. Raw structural F01 validation
and B2 binding/normalization (preserved R2/R5) are NOT a general path granting model
eligibility. Durable F02-C projection + current scoped snapshot authorization/freshness
is a different interface from trusted simulation measurement context. No automatic
projection-to-model bridge or physical measurement certification exists here. Both
model scalar APIs and rule scalar APIs retain unverified legacy regression paths;
typed context evidence is fail-closed unavailable rather than silently coerced.

Questions1–4 resolved with exact consumers/limits above. Not full correctness/security
certification: historical event_id helper ambiguity, weaker legacy repository helpers,
partial training semantics and synthetic-only thresholds are explicit limitations,
not unread essential sources. No new tests needed for these static consumer questions;
preserved628 host checks and A4 reference retained, not rerun. No numerical device
calibration, raw ADC/lux/NPK/pulses/float/servo scientific equivalences, GPIO map or
physical verification inferred. Future native safety/calibration, G03 durable images,
G04/F05 integration and SC01–SC04 remain separate fail-closed owner dependencies.
Next work package D; C must not be reopened solely for future implementation debt.
