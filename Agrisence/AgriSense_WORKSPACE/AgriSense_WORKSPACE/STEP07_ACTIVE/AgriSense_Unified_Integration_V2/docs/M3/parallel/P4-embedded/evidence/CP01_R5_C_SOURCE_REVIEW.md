# R5 C source review — in progress, NOT closure

Authority: immutable BASE ad0ee98dfd76346f7e0e341b0558d8a023cf08d3.
Published entry fdd67321e7bffdab9714f6bfab112d4431992c43 verified tree
16bac7ad134b9efcb8d2141010deaeb5580a10d1, parent dff2040d1ecea1bd6fc268325dc5c5875a872f2b.
Actual allocation had shallow BASE HEAD and all 56 P4 files untracked; every byte
matched publication and all 55 manifest entries verified before edits. History fetched;
local scoped recovery commit a741631 recreated the exact published tree, no branch switch.

## sensor_profile_catalog.py 297–376
ProfileAuthority is immutable operator-pinned configuration, not device-selected data
or a signature. Complete ordered document chain begins at revision 1 (maximum 100),
uses exact lowercase SHA256/file-name pins, excludes symlink/nonfiles, limits document
size to 1MB and parses duplicate/nonfinite values strictly. Old profiles cannot be
removed/rewritten; retired cannot reactivate. Binding is simulation_reference only,
synthetic/unverified, exact profile/model/input stage/digest; raw_only is excluded.
Logical environment/node/revision/channel cannot be ambiguous or rewritten across
history. Operator can still deliberately choose an older pinned chain: not rollback
protection against configuration authority. Historical lookup is not current authority.
Progress cursor after this group: line 377.

## sensor_profile_catalog.py 377–456
execute_reference requires active ReferencePolicy identity/digest and trusted-now
validity but explicitly does not authenticate inputs. resolve_registry owns one B2 read
transaction, rejects nested transaction, commits or rolls back. Internal resolver
requires managed Sessions, valid identifiers/scope/revision, owned transaction,
schema/boundary/replay validation, current principal binding and active matching
session/boot/credential. Joins require active deployment/tenant/plot/main-node/binding,
enabled channel and active telemetry grant. Exactly one channel is required. Inventory,
calibration_ref/profile id/version/digest, verification status, measurement kind/method,
input/output units/model/input stage and current profile validity must match pinned
configuration. This is a simulation authority snapshot, not physical calibration proof.
Snapshot construction continues beyond displayed range; do not infer remaining fields.
Progress cursor after this group: line 457.

## sensor_profile_catalog.py 457–536
Snapshot binds session/boot/credential, binding/session/boot creation timestamps,
configured sensor/input stage/profile digest/context and authority-document SHA.
normalize_registry is NOT ingestion. Trusted observation must equal fixture now,
follow binding/session/boot and satisfy profile validity; only ok/good quality.
Dispatch admits driver-compensated BME280 temperature/RH/pressure exact-unit conversion,
explicit synthetic count->count, approved BH1750 count decoding or exact-width Modbus
register tuple with profile encoding/coefficients/ranges. Other formula fails. No
ADC gas estimate, count->volume, lux->PPFD or inferred physical inventory is added.
Final transformation retains selected profile identity. Current VPD compatibility
entry delegates to SimulationMeasurementContext; its read-time evidence is not durable
authorization. That actual imported module is a dependency to follow, correcting old
recovery text that cautioned against assuming its existence. BME wrapper additionally
checks actual selected model/kind. Progress cursor: 537.

## sensor_profile_catalog.py 537–616
Closed offline dispatchers demand exact argument keys/version 1. They expose exact
units, compensated inputs, Modbus/BH decoding, supplied calibration, explicitly typed
light estimates; VPD, MQ resistance/experimental fit, classified same-boot delta,
calibrated pulse volume/flow, independent float interpretation, civil-day PPFD
integration and referenced linear/flow fitting. Names are arithmetic dispatch, not
registry authorization or physical approval. A supplied LightEstimateSpec must match
the requested estimate quantity; lux is not silently relabelled as radiation.
Each underlying mathematical guard must still be reviewed separately. Cursor: 617.

## sensor_profile_catalog.py 617–696
ReferenceFitResult defaults model_eligible=false. Schema-3 ReferencePolicy contains
formula/version/context/classification/validity/evidence/roles/output/parameters/digest.
Closed roles/output tables distinguish decoded inputs, calibrated temperature,
estimated PPFD/irradiance/experimental gas, derived VPD/DLI/count/volume/flow/tank and
fit outputs. Experimental ppm is explicitly not a CO2 claim. Parameter dimensions use
exact value/unit keys and integer type where required. Policy begins by checking exact
schema, canonical digest, offline_reference context and internal synthetic evidence.
Cursor: 697 (policy validation continues).

## sensor_profile_catalog.py 697–776
Policy classes restrict light/gas to experimental, others synthetic/uncommissioned;
exact role kinds/units/stages and output semantics required. Calibration cannot change
measurement kind. Exact formula-specific parameter schemas carry dimensions and
reference instruments, spectrum, location/method pairing/skew, timezone/coverage,
ADC circuit topology, gas-fit domain, counter modulus/classification provenance,
flow pulses/L and bounded same-boot interval. Counter modulus capped at 2^53−1;
no guessed wrap. Reference flow roles must be distinct. Float configuration explicitly
requires commissioned=false, declared polarities/scope/skew/reference. Validity interval
must be nonempty. No physical commissioning is inferred. Cursor: 777.

## sensor_profile_catalog.py 777–856
Execution takes only roles plus formula-specific extras and constructs specs from
pinned parameters, never caller specs. Role record class is enforced, not duck typing;
kind/unit/stage/status must match and every source timestamp must lie in policy validity,
not future. Intervals must start/end inside validity and end by now. Calibration pairs
must match configured kind/units/method/location; DLI samples require exact source
profile identity/method. Calibration and divider explicitly reject adverse input
quality here; other mathematics retain their own guards pending separate review.
Flow uses supplied bounded interval/boot and pinned pulses/L, counter delta requires
approved classification. Fit returns ReferenceFitResult, not commissioning. Cursor:857.

## sensor_profile_catalog.py 857–870 (actual EOF); data_validator.py101–103
Float interpretation uses explicit noncommissioned config. Final derived result must
match policy output kind/unit/stage, final transformation formula identity, and
model_eligible must be false. Exact approved policy identity is attached only to final
step while preserving upstream evidence. No automatic model promotion. ProfileAuthority
297–870 now fully read without truncation. Earlier 218–296 remains to check separately.
Validator tail completes interval error formatting and returns feature_matrix; combined
with preserved R3 1–100, no additional validation/conversion is hidden past line100.
Next source group: catalog218–296, then missing sensor_math ranges and F02-C producer.

## sensor_profile_catalog.py 218–296
Exact binding key includes environment/tenant/farm/plot/node/revision/channel/inventory.
RegistryProfileSnapshot records units/method/status/profile and temporal/session lineage
but explicitly is not reusable ingestion authority. CurrentSourceBinding is trusted
harness role configuration; public CurrentIntegrationResult is read-time evidence,
default model_eligible=false. Constructing either public dataclass does not establish
managed authorization. Catalog218–870 source group complete; R3 preserves71–217.

## f02c_worker.py 1–160
Standalone projection worker imports no API and has no implicit policy. Internal UTC
clock is not user-controlled CLI evaluation instant. Schedule rejects nonnumeric/bool,
nonfinite, <0.05s, >86400s, invalid/unbounded max cycle counts (cap1M). Read-only
precondition validates private sandbox and installed extension before lease;
authoritative validation still occurs inside. Missing DB returns bounded refusal,
never creates replacement. Named policy requires registered effective identity;
absent means THRESHOLD_POLICY_UNAPPROVED. Durable identity refusal path begins with
its own lease, ordinary policy refusal must not escape and poison ownership. Test-only
commit-refusal seam has no CLI access. Repository/schema are transitive owners still
to follow. Cursor161.

## f02c_worker.py161–240
Durable identity verification catches PolicyError inside its lease for a clean normal
close; ownership ProvisioningError yields explicit refusal. evaluate_once resolves
policy, creates cycle UUID/internal canonical now, prechecks then verifies usable
policy against durable registry before projecting. ManagedSimulation requires B2.3
history authority and extension connection. BEGIN IMMEDIATE encloses high-water read,
evidence selection and projection writes; any backward clock move, zero grace, flags
regression. Transaction remainder not yet inferred. Cursor241.

## f02c_worker.py241–320
All simulation-environment nodes evaluated; cycle audit and monotonic high-water
advance commit together via managed._commit. Regression writes cycle anomaly without
lowering high-water. On exception rollback attempted and result refused, not success.
Node liveness selects telemetry/heartbeat independently with per-candidate authority;
regression forces UNKNOWN/CLOCK_REGRESSION. Otherwise projects from accepted receipt
time and current authority. Durable liveness contains tenant/session/boot lineage.
No heartbeat implies measurement freshness. Cursor321.

## f02c_worker.py321–400
Heartbeat device claim joins originating accepted event, exact active boot/binding/
session/credential; chooses receipt time then boot/sequence, stores originating
identity rather than restamping current. Per-channel authority withdrawal precedes
clock anomaly; revoked/disabled becomes UNAVAILABLE even on regression. Regression
withdraws current availability without refreshing source/receipt times or erasing
last-known history. Candidate query receives exact authority+channel subject. Claim
absence does not itself delete an older row here; read-side checks remain essential.
Cursor401.

## f02c_worker.py401–480
Freshness projection writes selected event/boot/sequence/time/value/unit/binding/
quality/verification/profile; last-known separately retains exact boot/sequence and
latest attempt status/time, plus policy/evaluation identity. It does not promote last
known to current. Absent subjects withdrawn even under clock regression without
erasing authorized observation history or advancing time. CLI explicit synthetic policy
is optional; default activates no numeric thresholds. Worker interval is projection
schedule, NOT a universal MCU sensor reporting cadence. Cursor481.

## f02c_worker.py481–502 (EOF)
CLI emits each cycle summary, stops with exit3 on refused cycle; one-shot exits after
one, bounded repeated schedule honors max_cycles and sleeps configured interval.
Interrupt exits0. No HTTP, physical side effects, or hidden model invocation. Full
worker1–502 now reviewed, but repository/schema functions and read-side validation
are not established solely by this producer review. Next incomplete source group:
sensor_math_reference missing ranges1–489,754–938,986–1111, then F02-C contract/read
and their transitive repository/schema owners, feature/model-specific compatibility.

## sensor_profile_catalog.py1–70; sensor_math_reference.py1–80
Catalog closed formulas are data identities, never Python expression dispatch. Hash
is sorted JSON without digest, finite-only, not a signature or calibration certificate.
Profile fields explicitly retain units, coefficients/applicability, validity, verification/
commissioning, uncertainty/evidence and optional register encoding. Together with
preserved R3 71–217, all catalog lines are covered (no new tests).
Math is offline, not ingestion/model authorization. Numeric helper rejects bool,
nonnumber, overflow/nonfinite; timestamps must be timezone-aware and UTC-representable.
Legacy Quantity defaults model_eligible=false, retains stage/provenance/profile,
quality/source units/time/raw evidence/transformations. Runtime allowed stages include
converted/derived beyond its Literal annotation: annotation alone is not the guard.
Initial validation accepts source qualities ok/stale/fault/unknown/unsupported, not
F01 good; do not infer seamless vocabulary conversion. Validation continues past80.
Exact next cursor: sensor_math_reference.py81.

## sensor_math_reference.py81–160
Quantity preserves immutable provenance/raw evidence/source units/stages; explicitly
rejects model_eligible != false. Calibrated/estimated requires paired profile ID/version.
Legacy Coefficients permits only synthetic/experimental, nonzero dimensionally typed
factor, matching offset units/range/validity. Profile applicability requires matching
kind/input unit/value range and trusted now. exact_convert only decoded input avoids
double scaling, uses enumerated same-quantity conversions, not arbitrary equivalence.
Cursor161; remaining branches still require reading.

## sensor_math_reference.py161–240
Exact conversion accepts enumerated EC/VWC/illuminance/pH/device NPK identities with
nonnegative/percentage/pH/absolute-zero bounds; device mg/kg remains device kind, not
laboratory nutrients. VPD math has narrow −40..85°C and0..100RH domain, not accuracy.
Register decoder needs explicit signed 16-bit input plus profile, fit needs >=2 varying
reference pairs, calibration only decoded. BH1750 rejects saturated65535, requires
MTreg31..254 and declared mode/raw_counts, returns lux only. PPFD estimate begins
with explicit positive factor/zero offset/profile; not exact conversion. Cursor241.

## sensor_math_reference.py241–320
Light estimates retain experimental stage/profile and preserve source provenance.
Legacy DLI delegates Rule3 integration, explicit single UTC day, no invented intervals.
MQ divider requires positive circuit values and0<vout<vc; gas fit disabled by default,
experimental arithmetic only, never CO2. Flow requires positive supplied pulses/L and
duration, safe integer count<=2^53−1, finite nonunderflow result. Counter delta refuses
unknown boot/reset/decrease without consistent confirmed single-wrap/modulus; floats
need explicit polarity and boolean values, contradictory states unknown, never percent.
Cursor321.

## sensor_math_reference.py321–400
Legacy paired VPD accepts canonical normalized temperature/RH, conservatively retains
worst quality and both evidence chains; this function alone lacks current registry
pair authorization. Independently configured float interpretation returns uncommissioned
before assigning physical states. Civil-day integration derives DST-aware UTC bounds
from local date/timezone, requires unique in-day PPFD instants, positive gap and valid
coverage. Long DST days are interval-wise integrated with Rule3 quality/trapezoid
logic rather than forcing24h. No extrapolation or inferred missing PPFD. Cursor401.

## sensor_math_reference.py401–489
Civil-day output explicitly model_eligible=false. Modbus arithmetic requires width16/32,
signedness, byte/word order, exact tuple words0..65535, nonzero scale and raw/decoded
ranges; result uncommissioned and raw words retained, not a supplied ZTS register map.
Reference fit needs >=3 distinct well-conditioned pairs, nonzero slope and retains
residuals/RMSE/input range/reference/profile; fit quality not field commissioning.
SwitchReading carries quality/polarity/commissioning/time; TankState defaults pump
unauthorized; adverse quality or uncommissioned inputs cannot authorize pumping.
Legacy helpers are explicitly not quality/ingestion authority. Next strict interface
490–753 already reviewed in preserved R3; next missing range754.

## sensor_math_reference.py754–833
Strict light estimates require supported normalized lux, explicit experimental positive
spectrum coefficient and range; adverse quality yields unsupported with reason/evidence,
not a valid estimate. Strict daily PPFD series bounded2..10000, single-source exact
timestamp and consistent deployment/node/channel/location/sensor/method/profile/stage/
transform chain; strictly increasing observations, no mixed histories. Returns separate
coverage_acceptable and complete (full seconds/no excluded intervals), with retained
all sources and transformation input-index mapping. Derived supported DLI is still not
model eligibility. DividerContext fields start at824 and continue. Cursor834.

## sensor_math_reference.py834–913
Divider strict MQ135 requires calibrated ADC source, declared series topology/load/
supply/attenuation/divider/reference and same deployment; no raw ADC->ppm shortcut.
This helper's own checks do not enforce supply/load time/location/quality; downstream
gas calculation and policy restrictions must not be conflated with helper guarantees.
GasFit experimental with explicit R0/slope/fit evidence and ratio/concentration/ambient
ranges. Gas result requires actual divider lineage, valid paired ambient quality,
location/deployment/skew/environmental domain, returns experimental_gas_concentration
ppm, not CO2. FlowCalibration begins with positive supplied K/profile and bounded
integer pulse range; status check follows. Cursor914.

## sensor_math_reference.py914–938
Flow calibration only synthetic/uncommissioned. K reference needs safe positive pulse
count/volume. flow_measurement requires supported integer count and calibration range,
positive interval and last observation exactly at end; two-input delta additionally
checks first time and boot evidence. Single-source count cannot independently prove
a physical same-boot run merely from caller boot_id. Outputs mL and mL/min derived
with supplied calibration/interval provenance, not delivered water authorization.
R3 preserves939–985. Next missing986.

## sensor_math_reference.py986–1065
CalibrationPoint requires independent good decoded input/reference. Referenced fit
bounds immutable points3..10000, distinct observation instants, same quantity/deployment/
location, configured skew and invariant sensor/channel/method/profile context across
pairs; retains reference instrument and residual evidence. Rule3 diagnostic delegates
frozen formula after strict pairing, distinct from generic FAO56 arithmetic. Flow run
is offline description, not approval, requires separate pulse/reference identities and
nonempty interval/skew. Reference flow begins with exact pulse/volume types/units,
good qualities and distinct source roles. Cursor1066.

## sensor_math_reference.py1066–1111 (EOF)
Reference flow binds deployment/location/channel identities, observation interval and
pair skew; explicit independent volume L/mL normalizes for fitted K. This remains
synthetic_or_unverified fitting evidence. BME accepts compensated driver output only,
not Bosch raw ADC; temperature−40..85°C, RH0..100%, pressure30..110kPa limits are
mathematical domain checks, not physical certification. Legacy exception wrapper
normalizes malformed-input/math errors into MeasurementRejected, does not turn legacy
helpers into trusted evidence. All previously missing math ranges now reviewed;
R3 strict490–753/939–985 retained without duplicate execution. Next exact source
cursor: iot/f02c_contracts.py1 (then missing182–411,590–595; R3 other ranges retained).

## f02c_contracts.py1–55
Pure projection mechanism, no file opening/mutation. Numerical test policy is explicitly
synthetic, production thresholds unapproved. LivenessONLINE/DEGRADED/OFFLINE/UNKNOWN
is separate from channelFRESH/STALE/UNAVAILABLE/UNKNOWN. Bounded reason codes include
policy/authority/time/normalization/raw-only/ambiguous order/scope failures; supported
normalization is not by itself freshness. R3 covers56–181. Next missing182.

## f02c_contracts.py182–261
Reviewed literal digest seed binds synthetic policy identity/version to effective
configuration independently of constructing object. Public mapping read-only; explicit
registration mutates private seed only if no conflict. Process-local registration not
cross-process authority. Durable simulation registry stores digest/qualification/
approval and is consulted by worker; durable adoption function begins only for usable
policy and caller-owned transaction. Cursor262.

## f02c_contracts.py262–341
Durable adoption compares reviewed seed when present, existing digest or inserts new
identity; enforcement reads digest plus qualification/approval and refuses mismatch or
missing row. Synthetic example online60/degraded180/channel300soil120temp600co2/*240,
future grace30/source age3600/evaluation30 seconds are labelled simulation thresholds,
not production sensor timing mandates. No field acceptance follows approved=true on
synthetic_simulation. Timestamp parser begins requiring aware parseable time. Cursor342.

## f02c_contracts.py342–411
UTC-aware time parsed semantically; only projection-owned timestamps canonicalized
fixed microseconds for safe SQL order. Accepted source timestamps never rewritten or
lexically sorted. Liveness order: usable policy, active authority, receipt presence,
future/negative age refusal, then online/degraded/offline bounds. Device claim never
substitutes for server receipt liveness. R3 preserves412–589. Next missing590–595.

## f02c_contracts.py590–595
Compatibility _eligible delegates unchanged to _eligibility, no permissive fallback.
Together with preserved R3 ranges, complete contracts source coverage now established.
C is still OPEN: read-side current authorization/selection and transitive repository/
schema/measurement-context + feature/model compatibility are essential unread source,
not future implementation debt. First exact next cursor: iot/f02c_read.py1.
