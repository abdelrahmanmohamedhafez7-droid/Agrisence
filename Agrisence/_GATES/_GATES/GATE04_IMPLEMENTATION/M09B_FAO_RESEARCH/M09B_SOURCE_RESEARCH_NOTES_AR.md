# AgriSense M09B — FAO EcoCrop Research Extraction (Not an agronomic approval)

**Date:** 18 November 2026. This is a **software research record**, not a qualified Egypt field profile, and not new eligibility for Rule2. No previous crop is altered.

## Direct FAO datasheets used

| Crop ID | Scientific taxon in FAO | FAO EcoCrop sheet ID | FAO direct source |
|---|---|---:|---|
| wheat | Triticum aestivum | 2114 | https://ecocrop.apps.fao.org/ecocrop/srv/en/dataSheet?id=2114 |
| maize | Zea mays | 2175 | https://ecocrop.apps.fao.org/ecocrop/srv/en/dataSheet?id=2175 |
| potato | Solanum tuberosum | 1971 | https://ecocrop.apps.fao.org/ecocrop/srv/en/dataSheet?id=1971 |
| pepper | Capsicum annuum | 618 | https://ecocrop.apps.fao.org/ecocrop/srv/en/dataSheet?id=618 |
| eggplant | Solanum melongena | 1965 | https://ecocrop.apps.fao.org/ecocrop/srv/en/dataSheet?id=1965 |
| lettuce | Lactuca sativa **var. capitata only** | 1313 | https://ecocrop.apps.fao.org/ecocrop/srv/en/dataSheet?id=1313 |
| onion | Allium cepa | 364 | https://ecocrop.apps.fao.org/ecocrop/srv/en/dataSheet?id=364 |
| faba_bean | Vicia faba | 2146 | https://ecocrop.apps.fao.org/ecocrop/srv/en/dataSheet?id=2146 |

## How measurements were transcribed

- `temperature`: row **Temperat. requir.**, optimal and absolute boundaries, in degrees C. The individual FAO sheets do not name a day/night time basis or specific crop stage. Do not compare directly to a particular hourly reading as a scored rule.
- `soil_ph`: row **Soil PH**, optimal and absolute values; there is no stated soil extraction medium, laboratory method, or sensor calibration. Do not apply them as sensor thresholds.
- `rainfall`: row **Rainfall (annual)**, optimal and absolute annual totals in mm. **Do not** compare with a 7-day forecast, daily rainfall, or irrigation water amount.
- `crop_cycle`: row **Crop cycle**, minimum/maximum days. Not a validated regional planting calendar or maturity forecast.

The FAO EcoCrop dataset was discontinued around 2015 and the data are global estimated requirements with uneven evidence; the CGIAR data hub warns against interpreting these values as field-trial validated. Sources:

- https://www.fao.org/land-water/resources/tools/databases/ecocrop/en
- https://cgiar-climate-data-hub.github.io/catalog/ecocrop/

**Important data quality caution:** FAO eggplant sheet includes implausible/misaligned latitude and altitude fields. These are *not* copied into the research extract. Only the clearly labelled temperature, pH, annual rainfall, and crop cycle rows are included. An agronomist still needs to confirm the crop-specific profiles for Egypt, region, cultivar, season, units, and measurement methods.

## What M09B explicitly does not do

- Does not add candidates to `config/profiles_dynamic_draft.json`.
- Does not set `can_recommend=true` or change Rule2 scoring or plant authorization.
- Does not introduce a weather suitability engine, automatic greenhouse irrigation, physical device commands or simulation actions.
- Does not claim that EcoCrop optimal ranges describe irrigation/sensor **EC**, NPK or nutrient deficiency.
- Does not imply that lettuce variety *capitata* applies to all lettuce.
- Does not introduce Disease Severity.

## Next step after M09B succeeds

M09C: map verified **measurement methods and Egypt-specific seasonal/region data** into staged crop profiles; design coverage-aware Rule2 multi-crop ranking with **no false confidence** and clearly documented source-specific calibration rules, then run Gate05 acceptance tests. No rule/profile should become field-approved merely because these research-only records exist.
