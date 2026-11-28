"""Regenerate/check the explicitly partial diagnostic matrix, not authority."""
import os
import sys
import json
import re
from pathlib import Path
os.chdir(Path(__file__).resolve().parents[1])
meta=json.loads(Path('artifacts/metadata.json').read_text()); conf=json.loads(Path('config/model_config.json').read_text()); inv=json.loads(Path('docs/M3/M3_F_F02_B3_2_PARTIAL_CLIMATE_INPUT_INVENTORY.json').read_text()); rule1=json.loads(Path('docs/M3/M3_F_F02_B3_2_PARTIAL_RULE1_FIELD_INVENTORY.json').read_text()); raw=meta['selected_features']; stats=('mean','std','min','max','change','rate')
contracts={}
def contract(key,kind,unit,method='not established',category='measurement',condition='consumer dependent',source='unverified',tests=None):
 contracts[key]={'quantity':kind,'unit':unit,'category':category,'input_type':'finite scalar or typed evidence for assessment only','shape':'scalar unless specified by consuming path','method':method,'required_or_optional':condition,'source':source,'profile_transformation':'not established unless explicit in source evidence','time_scope_quality':'consumer-specific checks; physical freshness and commissioning not established','scientific_evidence':'legacy code contract only; physical compatibility not established','fixed_inventory':'see inventory V2; no additional source assumed','missing_incompatible':'consumer-specific missing/insufficient or rejected; no imputation','execution_restriction':'typed B3.1 evidence unavailable for execution; physical authority false','tests':tests or ['tests/test_f02_b3_2_matrix.py']}
for x in inv['features']:
 key=x['feature']; kind={'Tair':'air_temperature','Rhair':'relative_humidity','CO2air':'co2_concentration','Tout':'air_temperature','Rhout':'relative_humidity','Iglob':'irradiance'}.get(key); unit={'Tair':'°C','Rhair':'%RH','CO2air':'ppm','Tout':'°C','Rhout':'%RH','Iglob':'W/m²'}.get(key);contract(key,kind,unit,'training method unknown',condition='required per climate reading',source=x['fixed_inventory_observation'])
soil={'soil_moisture':('soil_vwc','%VWC'),'soil_temperature':('soil_temperature','°C'),'ec':('soil_ec','µS/cm'),'ph':('soil_ph','pH')}
for family in ('rule1','rule2'):
 for name,(kind,unit) in soil.items():contract(f'{family}.{name}',kind,unit,condition='optional to Rule 1; criterion-specific to Rule 2')
for n in ('nitrogen','phosphorus','potassium'):
 contract('rule1.'+n,'plant_available_'+n,'mg/kg',condition='optional; not a laboratory nutrient assay')
 contract('rule1.reported_'+n,'device_'+n,'mg/kg',method='device_reported_unverified',condition='optional device-reported reading, not plant-available laboratory assay')
 contract('rule2.'+n,'plant_available_'+n,'mg/kg',condition='optional; method dependent')
for key,kind,unit in [('rule3.air_temperature','air_temperature','°C'),('rule3.air_humidity','relative_humidity','%RH'),('rule3.outside_temperature','air_temperature','°C'),('rule3.outside_humidity','relative_humidity','%RH'),('rule3.co2','co2_concentration','ppm'),('rule3.lux','illuminance','lux'),('rule3.ppfd','ppfd','µmol/m²/s'),('rule3.ppfd_estimate','ppfd','µmol/m²/s'),('rule3.irradiance_estimate','irradiance','W/m²'),('rule3.dli','dli','mol/m²'),('rule4.soil_moisture','soil_vwc','%VWC'),('rule4.water_level','continuous_water_level','%'),('rule4.actual_flow_ml','water_volume','mL'),('rule4.flow','water_flow','mL/min'),('rule4.tank_state','tank_state','discrete_state')]:
 contract(key,kind,unit,method='experimental estimate' if key.endswith('_estimate') else 'not established',condition='consumer-specific; consult existing rule contract')
# Explicit patterns use path segments. Unknown fields fail closed; not a complete path inventory.
aliases=[]
def alias(consumers,pattern,feature):
 for consumer in consumers:
  # Generic greenhouse readings must never match nested Rule 1 soil fields.
  p = r'^(?!args\[0\]\.context\.soil_analysis\.).*' + pattern if consumer == 'greenhouse_request' and pattern.startswith('(?:^|\\.)') else pattern
  aliases.append({'consumer':consumer,'pattern':p,'feature':feature})
# Rule 1 and Rule 2 paths are anchored to actual payload/soil-result roots;
# identical leaf names in unrelated objects must not acquire soil semantics.
s1_ranges = {x['feature'].split('.')[-1]: x['code_range'] for x in rule1['features']}
registers = {name: (f'0x{i:04x}', 10 if i in (0, 1, 3) else 1)
             for i, name in enumerate(s1_ranges)}
for name, limits in s1_ranges.items():
 if name in ('salinity', 'tds'):
  contract('rule1.' + name, None, None, method='engineering unit unknown',
           condition='optional auxiliary field; missing reported')
 key = 'rule1.reported_' + name if name in ('nitrogen','phosphorus','potassium') else 'rule1.' + name
 contracts[key].update({
  'consumer':'rules.rule1_soil_analysis.analyze_soil, team_v1_2_4',
  'path':'measurements.' + name, 'code_range':limits,
  'required_or_optional':'optional for Rule 1; core preplanting completeness requires ph/ec/soil_moisture/soil_temperature',
  'source':'legacy client scalar or explicitly supplied raw-register fallback; not authenticated physical evidence',
  'method':'not established; NPK mode is an unverified caller claim' if name in ('nitrogen','phosphorus','potassium') else 'not established',
  'time_scope_quality':'timestamp default now; max_age_seconds default 1800; stale marked by Rule 1, physical provenance not established',
  'scientific_evidence':'pinned Rule1 legacy code; no physical register-map, method or calibration proof',
  'missing_incompatible':'missing in output; invalid range/nonfinite in invalid; typed evidence rejected or optional NPK excluded',
  'tests':['tests/test_f02_b3_2_s1.py'],
 })
 if name in ('salinity','tds'):
  contracts[key]['unit'] = None  # code output says sensor_unit, not an engineering unit
 contract('rule1.raw_' + name, None, None, category='legacy_raw_register',
          condition='optional raw fallback only when decoded field is absent',
          method='legacy divisor; not verified physical mapping')
 contracts['rule1.raw_' + name].update({'legacy_register':registers[name][0], 'legacy_divisor':registers[name][1],
    'legacy_signed_16bit_rule':name == 'soil_temperature', 'tests':['tests/test_f02_b3_2_s1.py']})
 for root in ('args\[0\]', 'payload', 'soil'):
  alias(['rule1'], rf'^{root}\.measurements\.{name}(?:\.value)?$', key)
  alias(['rule1'], rf'^{root}\.raw_registers\.{registers[name][0]}$', 'rule1.raw_' + name)
for name in ('salinity', 'tds'):
 contract('rule2.'+name, None, None, condition='optional informational auxiliary; unit unknown', category='auxiliary_measurement')
for name in ('ph','ec','soil_moisture','soil_temperature','nitrogen','phosphorus','potassium','salinity','tds'):
 contracts['rule2.'+name].update({'consumer':'rule2_comprehensive_v3 -> rules.rule2_comprehensive.assess_crop',
   'path':'soil_result.readings.'+name, 'source':'Rule 1 result; scalar data not independently authenticated',
   'required_or_optional':'core profile-dependent criterion' if name in soil else 'contextual informational only; not an NPK crop score',
   'time_scope_quality':'quality ok/good/None accepted by _soil_reading; stale/invalid not scored; Rule1 supplies timestamp',
   'method':'profile method list and EC/moisture method compatibility tables; not physical commissioning',
   'scientific_evidence':'rules/rule2_comprehensive.py, crop profile; no new thresholds',
   'missing_incompatible':'criterion insufficient, excluded or provisional as selected by existing code',
   'tests':['tests/test_f02_b3_2_s1.py']})
 for root in ('soil_result',):
  alias(['rule2'], rf'^{root}\.readings\.{name}(?:\.value)?$', 'rule2.' + name)

# The greenhouse adapter receives its Rule 1 soil payload under this exact
# request path, not under the separate Rule 3/4 readings namespace.
for name, (address, divisor) in registers.items():
 key = 'rule1.reported_' + name if name in ('nitrogen','phosphorus','potassium') else 'rule1.' + name
 alias(['greenhouse_request'], rf'^args\[0\]\.context\.soil_analysis\.measurements\.{name}(?:\.value)?$', key)
 alias(['greenhouse_request'], rf'^args\[0\]\.context\.soil_analysis\.raw_registers\.{address}$', 'rule1.raw_'+name)
for name in ('nitrogen','phosphorus','potassium'):
 contract('nutrition.structured_'+name, None, None, category='structured_nutrient_evidence',
          condition='optional; structured entry takes precedence over bare reading',
          source='caller-declared device or independent/lab; not authenticated',
          method='nutrient-specific semantics in rules/nutrition_assessment.py')
 contracts['nutrition.structured_'+name].update({'consumer':'rules.nutrition_assessment.assess_nutrition',
  'path':'soil.nutrients.'+name, 'input_type':'structured object, not a scalar',
  'scientific_evidence':'rules/nutrition_assessment.py validate_nutrient',
  'missing_incompatible':'typed fields unavailable; structured precedence must not be replaced by bare or raw input',
  'tests':['tests/test_f02_b3_2_s1_r1.py']})
 for root,consumer in [('args\[0\]', 'rule1'), ('soil','rule1'), ('payload','rule1'),
                        ('args\[0\]\.context\.soil_analysis','greenhouse_request')]:
  alias([consumer], rf'^{root}\.nutrients\.{name}(?:\.(?:value|unit|method|verification_status|timestamp|sample_reference|sample_depth|lab_extraction_method|source|reported_as))?$', 'nutrition.structured_'+name)
contract('texture.particle_size', None, None, category='soil_texture_evidence',
         condition='optional; sand/silt/clay fractions required together for classification',
         source='caller-declared; not verified laboratory evidence',
         method='rules.soil_texture.analyze_texture')
contracts['texture.particle_size'].update({'consumer':'rules.soil_texture.analyze_texture',
  'path':'soil.particle_size', 'input_type':'structured particle percentages and provenance',
  'missing_incompatible':'typed inputs unavailable; never extract or classify rejected evidence',
  'tests':['tests/test_f02_b3_2_s1_r1.py']})
# Explicit S1 metadata/context paths: these are not measurement quantities.
for field in ('timestamp','max_age_seconds','source','sensor_model','npk_mode','soil_type','growing_medium','environment','modbus'):
 key = 'rule1.context_'+field
 contract(key, None, None, category='source_metadata_or_context',
          condition='optional Rule 1 payload field; see pinned implementation for defaults',
          source='caller-declared, not authenticated')
 contracts[key].update({'consumer':'rules.rule1_soil_analysis.analyze_soil', 'path':field,
    'scientific_evidence':'rules/rule1_soil_analysis.py', 'tests':['tests/test_f02_b3_2_s1_r1.py']})
 for root,consumer in [('args\[0\]', 'rule1'), ('payload','rule1'), ('soil','rule1'),
                       ('args\[0\]\.context\.soil_analysis','greenhouse_request')]:
  alias([consumer], rf'^{root}\.{field}$', key)
for field in ('soil_moisture','soil_temperature','ec','ph','nitrogen','phosphorus','potassium','salinity','tds'):
 for attribute in ('unit','method','quality','source','timestamp','confidence'):
  key='rule2.reading_'+field+'_'+attribute
  contract(key, None, None, category='reading_metadata', condition='optional; criterion dependent',
           source='Rule 1 or caller-declared; never authority')
  contracts[key].update({'consumer':'rules.rule2_comprehensive.assess_crop',
    'path':'soil_result.readings.'+field+'.'+attribute,
    'scientific_evidence':'rules/rule2_comprehensive.py', 'tests':['tests/test_f02_b3_2_s1_r1.py']})
  alias(['rule2'], rf'^soil_result\.readings\.{field}\.{attribute}$', key)
for field in ('bulk_density_kg_m3','bulk_density_kg/m3','bulk_density_kg_per_m3',
              'bulk_density_g_cm3','bulk_density_g/cm3','bulk_density_g_per_cm3',
              'conversion_documented','conversion_basis'):
 key='rule2.moisture_'+field.replace('/','__per__')
 contract(key,None,None,category='conversion_prerequisite',
          condition='required for comparable gravimetric-to-volumetric conversion',
          source='caller-declared; existing Rule2 guards apply')
 contracts[key].update({'consumer':'rules.rule2_comprehensive._bulk_density_kg_m3/_conversion_documented',
    'path':'soil_result.readings.soil_moisture.'+field,
    'scientific_evidence':'rules/rule2_comprehensive.py NRCS SSIR45 documented basis',
    'tests':['tests/test_f02_b3_2_s1_r1.py']})
 alias(['rule2'], rf'^soil_result\.readings\.soil_moisture\.{field}$', key)
for name in ('nitrogen','phosphorus','potassium'):
 for root in ('structured_nutrients',):
  alias(['nutrition'], rf'^{root}\.{name}(?:\.(?:value|unit|method|verification_status|timestamp|sample_reference|sample_depth|lab_extraction_method|source|reported_as))?$', 'nutrition.structured_'+name)
for field in ('sand_pct','silt_pct','clay_pct','provenance'):
 alias(['texture'], rf'^args\[0\]\.particle_size\.{field}$', 'texture.particle_size')
# Active Rule 2 season/region and method declarations are context, not
# evidence of an observed quantity or authentication.
for field in ('month','farm_region','month_source','farm_region_source','farm_region_trusted',
              'planting_date','planting_intent','planting_date_source','planting_intent_validation'):
 key='rule2.context_'+field
 contract(key,None,None,category='season_region_context', condition='optional; application and lifecycle dependent',
          source='caller or configured farm context; not physical authentication')
 contracts[key].update({'consumer':'rules.rule2_comprehensive._season_region_block', 'path':'context.'+field,
  'scientific_evidence':'rules/rule2_comprehensive.py and services/preplanting_service.py',
  'tests':['tests/test_f02_b3_2_s1_r1.py']})
 alias(['rule2'],rf'^context\.{field}$',key)
for field in ('ph','ec','soil_moisture','soil_temperature'):
 key='rule2.method_'+field
 contract(key,None,None,category='measurement_method_declaration',condition='optional; criterion dependent',
          source='caller-declared method; physical verification not established')
 contracts[key].update({'consumer':'rules.rule2_comprehensive._criterion_soil', 'path':'measurement_methods.'+field,
  'scientific_evidence':'rules/rule2_comprehensive.py method tables', 'tests':['tests/test_f02_b3_2_s1_r1.py']})
 alias(['rule2'],rf'^measurement_methods\.{field}$',key)
for field in ('protocol','baud','parity','data_bits','stop_bits','slave_id'):
 key='rule1.modbus_'+field
 contract(key,None,None,category='legacy_protocol_metadata',condition='optional default metadata only',
          source='caller-declared; not verified device register documentation')
 contracts[key].update({'consumer':'rules.rule1_soil_analysis.analyze_soil', 'path':'modbus.'+field,
  'tests':['tests/test_f02_b3_2_s1_r1.py']})
 for root,consumer in [('args\[0\]','rule1'),('payload','rule1'),('soil','rule1'),
                       ('args\[0\]\.context\.soil_analysis','greenhouse_request')]:
  alias([consumer],rf'^{root}\.modbus\.{field}$',key)
for field,kind,unit in [('temperature_2m','air_temperature','°C'),
                        ('relative_humidity_pct','relative_humidity','%RH'),
                        ('precipitation_mm',None,None),('wind_speed_kmh',None,None),('time',None,None)]:
 key='rule2.forecast_'+field
 contract(key,kind,unit,category='external_forecast', condition='optional advisory forecast; validated per entry',
          source='weather provider or caller; unverified unless existing weather checks pass')
 contracts[key].update({'consumer':'rules.rule2_comprehensive._forecast_exposure_features',
  'path':'weather.hourly_forecast[].'+field, 'scientific_evidence':'services/weather_provider.py and rules/rule2_comprehensive.py',
  'tests':['tests/test_f02_b3_2_s1_r1.py']})
 alias(['rule2'],rf'^weather\.hourly_forecast\[\d+\]\.{field}$',key)
# Context-specific Rule2 inputs: configuration limits are not observations.
for field in ('growing_medium', 'soil_type', 'environment'):
 key = 'rule2.soil_context_' + field
 contract(key, None, None, category='structural_context', condition='optional; medium gates applicability',
          source='Rule1 soil_context; caller supplied, not authenticated')
 contracts[key].update({'consumer':'rules.rule2_comprehensive.assess_crop', 'path':'soil_result.soil_context.'+field,
                        'tests':['tests/test_f02_b3_2_s1_r2.py']})
 alias(['rule2'], rf'^soil_result\.soil_context\.{field}$', key)
# _extract_weather_temperature accepts these exact nested forms.
for outer in ('air_temperature_c','air_temperature','temperature_2m','temperature','current_temperature','current'):
 for inner in ('air_temperature_c','temperature_2m','value'):
  alias(['rule2'], rf'^weather\.{outer}\.{inner}$', 'rule2.weather_temperature')
# Enumerate profile paths present in the checked-in profile rather than giving
# arbitrary nested keys sensor semantics. Values are *bounds*, not readings.
profile_data = json.loads(Path('config/profiles_dynamic_draft.json').read_text())
for crop_id, crop_profile in sorted(profile_data['crops'].items()):
 for environment, env in sorted(crop_profile.get('environments', {}).items()):
  for measurement, spec in sorted(env.get('measurements', {}).items()):
   if measurement not in ('ph','ec','soil_moisture','soil_temperature') or not isinstance(spec, dict):
    continue
   for bound in ('min','max'):
    if bound not in spec:
     continue
    key = 'rule2.profile_' + measurement + '_' + bound
    if key not in contracts:
     contract(key, None, None, category='profile_threshold', condition='conditional on crop/environment criterion',
              source='configured profile bound; not a measurement or physical evidence')
     contracts[key].update({'consumer':'rules.rule2_comprehensive._criterion_soil',
                            'scientific_evidence':'existing profile; no new threshold',
                            'tests':['tests/test_f02_b3_2_s1_r2.py']})
    alias(['rule2'], rf'^args\[0\]\.crops\.{re.escape(crop_id)}\.environments\.{re.escape(environment)}\.measurements\.{measurement}\.{bound}$', key)
# Greenhouse/air observations and open-field current temperature consumed by
# active Rule2 v3. Exact roots reflect the early service and registry wrappers.
for name, kind, unit in [('air_temperature','air_temperature','°C'),
                         ('air_humidity','relative_humidity','%RH'),
                         ('co2_ppm','co2_concentration','ppm'),
                         ('dli_mol','dli','mol/m²/day')]:
 key = 'rule2.'+name
 contract(key, kind, unit, condition='greenhouse only; profile and stage/daypart dependent',
          source='caller observation; no verified physical provenance', method='not established')
 contracts[key].update({'consumer':'rule2_comprehensive_v3 -> rules.rule2_comprehensive.assess_crop',
   'path':'environmental_observations.'+name, 'scientific_evidence':'rules/greenhouse_observations.py and existing crop profiles',
   'missing_incompatible':'absent, invalid, wrong quality or missing stage/daypart is unscored',
   'tests':['tests/test_f02_b3_2_s1.py']})
 for root in ('environmental_observations',):
  alias(['rule2'], rf'^{root}\.{name}(?:\.value)?$', key)
contract('rule2.weather_temperature','air_temperature','°C',
         condition='open-field criterion, greenhouse external advisory only',
         source='weather provider or caller; verified freshness and provenance required by existing weather service')
contracts['rule2.weather_temperature'].update({'consumer':'rule2_comprehensive_v3 -> _weather_criterion',
  'scientific_evidence':'rules/rule2_comprehensive.py and services/weather_provider.py',
  'missing_incompatible':'missing, stale, invalid or unverified not scored; legacy numeric provisional only',
  'tests':['tests/test_f02_b3_2_s1.py']})
for root in ('weather',):
 for key in ('air_temperature_c','air_temperature','temperature_2m','temperature','current_temperature'):
  alias(['rule2'], rf'^{root}\.{key}(?:\.value)?$', 'rule2.weather_temperature')
for name,feature in [('lux_series','rule3.lux'),('ppfd_series','rule3.ppfd'),('dli','rule3.dli'),('air_temperature','rule3.air_temperature'),('air_t','rule3.air_temperature'),('air_humidity','rule3.air_humidity'),('air_rh','rule3.air_humidity'),('outside_temperature','rule3.outside_temperature'),('outside_t','rule3.outside_temperature'),('outside_humidity','rule3.outside_humidity'),('outside_rh','rule3.outside_humidity'),('co2','rule3.co2')]:
 alias(['rule3','greenhouse_request','ventilation'],rf'(?:^|\.){name}(?:\[\d+\])*(?:\.value)?$',feature)
for consumers,name,feature in [(['rule4','irrigation','rule4_simulation','greenhouse_request'],'soil_moisture','rule4.soil_moisture'),(['rule4','irrigation','rule4_simulation'],'moisture','rule4.soil_moisture'),(['rule4','irrigation','rule4_simulation','greenhouse_request'],'water_level','rule4.water_level'),(['rule4','irrigation','rule4_simulation','greenhouse_request'],'actual_flow_ml','rule4.actual_flow_ml')]:
 alias(consumers,rf'(?:^|\.){name}(?:\.value)?$',feature)
for consumer in ('rule3','rule4','rule4_simulation'):
 alias([consumer],r'^args\[3\](?:\.value)?$', 'rule3.air_temperature' if consumer=='rule3' else 'rule4.soil_moisture')
 alias([consumer],r'^args\[4\](?:\.value)?$', 'rule3.air_humidity' if consumer=='rule3' else 'rule4.water_level')
# Exact generated engineering labels describe implementation order, not training provenance.
tomato=[f'window[{row}].{feature}' for row in range(6) for feature in raw]+[f'{feature}_{stat}' for feature in raw for stat in stats]
cucumber=[f'window[{row}].{feature}' for row in range(6) for feature in raw]+['time_sin','time_cos']+[f'{stat}.{feature}' for stat in ('d1','d3','d5','mean','std','slope') for feature in raw]
assert len(tomato)==120 and len(cucumber)==122
# S1 documentation remains explicitly incomplete until every consumed nested
# field and journey has executable coverage. No other family's status changes.
s1 = {
 'disposition':'PARTIAL',
 'components':{'rule1':'team_v1_2_4','rule2':'rule2_comprehensive_v3',
               'rollback_rule2':'rule2_comprehensive_v2', 'historical_rule2':'team_v1_2_4',
               'monitoring_rule1':'direct rules.rule1_soil_analysis.analyze_soil'},
 'rule1_fields': {name: {'measurement_path':'measurements.'+name, 'raw_register_path':'raw_registers.'+registers[name][0],
   'legacy_divisor':registers[name][1], 'code_range':limits,
   'engineering_unit':None if name in ('salinity','tds') else limits['unit'],
   'execution':'legacy scalars only; typed evidence unavailable; no physical authority'} for name,limits in s1_ranges.items()},
 'rule1_context': {
  'timestamp':'ISO8601 timezone required; default current time; >5s future raises; max_age_seconds marks stale',
  'max_age_seconds':'finite nonnegative; defaults 1800 seconds',
  'source':'caller value defaults ZTS-3002; not source verification',
  'sensor_model':'caller value defaults ZTS-3002; not a device identity proof',
  'npk_mode':'ec_derived_placeholder, device_reported_unverified, independent_sensor, lab_tested; caller claim only',
  'soil_type':'optional descriptive context, no sensor inference',
  'growing_medium':'optional context; service validates crop/environment media',
  'environment':'optional Rule 1 context; service requires open_field or greenhouse',
  'modbus':'caller-supplied metadata/default only; not a verified physical map'},
 'rule2': {
  'soil_criteria':['ph','ec','soil_moisture','soil_temperature'],
  'auxiliary_context':['nitrogen','phosphorus','potassium','salinity','tds'],
  'sources':['rules/rule2_comprehensive.py','components/team_rule2/rule2_comprehensive_v3/rule2_comprehensive_v3.py',
             'rules/greenhouse_observations.py','services/weather_provider.py','rules/nutrition_assessment.py','rules/soil_texture.py'],
  'method_notes':'EC saturated paste comparable; 1:1, 1:2 and substrate pour-through provisional; gravimetric moisture requires documented conversion and bulk density; unknown is not physical proof',
  'context_notes':'crop/environment/media eligibility; greenhouse stage/daypart observations; outdoor weather source/time/location; season, region, lifecycle and planting context use existing code',
  'coverage':'partial: nested profile, weather, nutrition, structural fields and complete executable path coverage outstanding'},
}
# Finite reviewed-so-far ledger: representative rows only, not a claim that
# every dynamic read or journey axis is covered. Explicit gaps remain open.
s1_ledger = []
def ledger(consumer, family, representation, requirement, existing_contract, decision, boundary, test, gap):
 s1_ledger.append(dict(consumer=consumer, family=family, representation=representation,
     required_optional_conditional=requirement, existing_contract=existing_contract,
     compatibility_decision=decision, boundary=boundary, executable_test=test, remaining_gap=gap))
ledger('rules.rule1_soil_analysis.analyze_soil','numeric measurements and raw registers',
       'legacy scalar; typed direct/nested/raw','optional in Rule1; four core for preplanting',
       'RANGES and legacy fallback; no physical register verification','typed optional excluded, core rejected',
       'service and greenhouse adapter before Rule1','tests/test_f02_b3_2_s1_r2.py',
       'all journey and method axes not yet demonstrated')
ledger('rules.rule2_comprehensive.assess_crop','soil context and profile bounds',
       'soil_result context; configured crop/environment min and max','conditional on active profile',
       'allowed_media and measurement criteria','typed input rejected; thresholds not observations',
       'preplanting_service.evaluate_crops','tests/test_f02_b3_2_s1_r2.py',
       'profile metadata, methods, weather provenance and other reads incomplete')
ledger('rules.rule2_comprehensive._extract_weather_temperature','current weather temperature',
       'weather root or accepted nested current dictionary','conditional open-field criterion',
       'existing extractor and weather eligibility','typed input rejected, not physical proof',
       'preplanting early guard and evaluate_crops','tests/test_f02_b3_2_s1_r2.py',
       'complete nested provenance and forecast contextual mapping incomplete')
ledger('rules.nutrition_assessment.assess_nutrition','structured N/P/K','structured declarations and bare readings',
       'optional; structured entry takes precedence','validate_nutrient source/method rules',
       'typed entry unavailable with retained identity; no silent fallback',
       'preplanting/monitoring assessed copy','tests/test_f02_b3_2_s1_r1.py',
       'all conflict and metadata combinations need review')
ledger('rules.soil_texture.analyze_texture','particle size','sand/silt/clay and provenance',
       'optional; all fractions required to classify','analyze_texture existing classifications',
       'typed entry unavailable; no invented values','preplanting/monitoring assessed copy',
       'tests/test_f02_b3_2_s1_r1.py','all provenance combinations need review')
ledger('services.preplanting_service.evaluate_preplanting','preplanting soil',
       'request soil and weather','conditional on requested journey',
       'registry Rule1 and active Rule2; no control execution',
       'optional excluded; core evidence rejected','preplanting request boundary',
       'tests/test_f02_b3_2_s1_r1.py','cross-product of applicable axes incomplete')
ledger('api.unified_workflow._result','monitoring soil','request soil',
       'conditional monitoring journey','fixed direct Rule1, no Rule2',
       'optional excluded; core evidence rejected','monitoring assessed copy',
       'tests/test_f02_b3_2_s1_r1.py','cross-product of applicable axes incomplete')
ledger('rules.backend_adapter.evaluate_request','greenhouse soil',
       'request soil plus independent Rule3 and optional Rule4','soil optional; required greenhouse context retained',
       'existing Rule1/Rule3/Rule4, no nutrition/texture execution',
       'optional excluded; required/nonsoil typed evidence rejected',
       'before greenhouse_request guard','tests/test_f02_b3_2_s1_r2.py',
       'full independent status and all scope/method axes incomplete')
m={'schema':'f02-b3-2-feature-contracts/1','status':'PARTIAL_NOT_COMPLETE_NOT_AUTHORITY', 'limitations':['Only explicitly listed aliases are integrated; nested configuration, all rule paths, disease preprocessing and full workflows remain unverified.','Model-derived names document current code order, not proof of opaque training semantics.','No field grants model, device or physical authority.'], 'raw_climate_order':raw,'climate_window':conf['input'], 'tomato_catboost_code_order':tomato,'cucumber_ensemble_code_order':cucumber,'rule1_numeric_fields':[x['feature'] for x in rule1['features']], 's1_soil_and_suitability':s1, 's1_coverage_ledger':s1_ledger, 'family_dispositions':{'soil_and_suitability':'PARTIAL', 'overall':'PARTIAL'}, 'contracts':contracts,'path_aliases':aliases}
output = json.dumps(m, indent=2, ensure_ascii=False) + '\n'
path = Path('config/f02_b3_2_feature_contracts.json')
if sys.argv[1:] == ['--check']:
 if path.read_text(encoding='utf-8') != output:
  raise SystemExit('partial matrix differs from generated output')
elif not sys.argv[1:]:
 path.write_text(output, encoding='utf-8')
else:
 raise SystemExit('usage: generate_f02_b3_2_partial_matrix.py [--check]')
