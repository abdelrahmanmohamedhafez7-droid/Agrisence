# Driver-to-measurement implementation contract
Use MEASUREMENT_BINDING_MATRIX.json row-by-row. All15 simulator labels/units are
reference vocabulary ONLY; no physical channel assigned. Actual manual, bus address,
register, scale, polarity, coefficients and approved profile remain unresolved.

| Driver group | Raw interface to implement/test | Cannot infer |
|---|---|---|
| BME280 | bounded bus sample+decode error/time; native unit preserved | outdoor value from indoor sensor; pressure model feature |
| ZTS-3002/MAX3485 candidate | raw frame+CRC/protocol/register evidence against exact manual; missing/timeout/error explicit | soil depth/labNPK/method equivalence or guessed registers |
| BH1750 | illuminance raw sample in reviewed lux contract | PPFD/DLI/Iglob or model eligibility |
| MQ-135 | ADC configuration+raw count; no gas concentration claimed | calibrated CO2ppm |
| YF-S401 | boot-scoped counter/interval, overflow/reset detection | delivered litres or pump completion |
| Floats | independent logical samples; verified polarity/debounce | continuous percentage |
| Camera | bounded bytes/length/JPEG metadata/SHA; independent camera identity | durable receipt/inference without G03 |

F01 reading is channel_id,value(numeric notbool),unit,quality,observed_at,provenance.
Simulation bool-unit float values are numeric; typed raw discrete input is not a JSON
boolean wire value. No reading object may be emitted without a numeric value merely
to describe a fault: omit unavailable measurement and publish diagnostics separately.
Hardware error/stale/conflict must not become default healthy sample. DegradedObservation
and accepted C distinguish omitted,stale,fault,unknown; no fabricated nominal value.

Backend active binding includes farm/plot/inventory ref/measurement type/native and
canonical unit/method/profile id+version/verification/telemetry flags. Binding is server
owned. Native typed registers/pulse/switch provenance needs explicit approved physical
contract, not new fields squeezed into F01. F02 generic normalization exact_units is
narrower than offline math reference; conversion helper availability grants no authority.
Durable projection/current vs last-known vs device claim are distinct. Source observed,
wire sent and trusted received/evaluated clocks differ; duplicates cannot refresh age.

R1 soil measurements need approved method/soil context, not solution ppm substituted
for soil mass/mass. R2 suitability depends on valid soil/crop/location, not sensor brand.
R3 greenhouse light/VPD/nutrient contexts remain typed and method-gated; optional nutrient
exclusion is not proof of adequacy. R4 scope/water source/moisture/state authorities
independent of REST simulation fields; accounting not pulse conversion. R5 uses actual
camera-domain JPEGs and registry model coverage, not sensor scalar substitution; no MCU AI.

Climate feature order and crop/feature counts/cadence/horizon are in machine matrix
from immutable model_config and accepted C. Six10 raw input, tomato120/cucumber122
engineered features do not mean all channels exist or are model-eligible. No fictitious
CO2/radiation/wind/rain/outdoor/vent encoding. Actual acquisition/publish scheduling is
team-approved independently; model sampling window is not universal MCU rate.

## Accepted C typed reference constraints (not direct wire extensions)
Register SourceEvidence raw tuple[int,...] each0..65535,unit register; explicit16/32bit
RegisterSpec signed/byte/word order,dimensional scale/offset,limits,variant/method/profile.
No concrete register address/scale supplied by this package. Counter typed count<=2^53-1;
delta same source/profile/boot,increasing time,explicit modulus/wrap evidence. Reset/
ambiguous/crossboot deltas refused. Typed float_switch bool-or-None requires independent
polarity/scope/skew/commissioning; F01 reading value is still numeric. Generic ADC is
not a supported reviewed SourceEvidence raw branch just because simulator raw_adc exists.
Reference math outputs explicitly non-model-eligible; scientific transforms/profile
authority and actual ingress remain separate. Source: accepted CP01_R3_SCIENCE_AND_FRESHNESS_
CENSUS raw_representations,completed by R5/R6 C evidence; not reopened here.
