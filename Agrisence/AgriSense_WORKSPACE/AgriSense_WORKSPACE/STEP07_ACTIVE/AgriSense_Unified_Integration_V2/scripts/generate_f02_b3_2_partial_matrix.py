"""Regenerate/check the explicitly partial diagnostic matrix, not authority."""
import os
import ast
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
  alias([consumer], rf'^{root}\.nutrients\.{name}(?:\.value)?$', 'nutrition.structured_'+name)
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
# Entry value is nutrient evidence; its unit/method/provenance/basis fields
# are metadata and cannot themselves become physical observations.
for name in ('nitrogen','phosphorus','potassium'):
 alias(['nutrition'], rf'^structured_nutrients\.{name}(?:\.value)?$', 'nutrition.structured_'+name)
 for field in ('unit','method','verification_status','timestamp','sample_reference',
               'sample_depth','lab_extraction_method','source','reported_as',
               'measurement_basis','medium_context'):
  key='nutrition.metadata_'+name+'_'+field
  contract(key,None,None,category='nutrient_metadata',condition='optional or required by nutrient mode',
           source='caller declaration; no independently authenticated provenance')
  contracts[key].update({'consumer':'rules.nutrition_assessment.validate_nutrient',
    'compatibility_role':'non_measurement','contract_group':'D_provenance_quality',
    'validation':'validate_nutrient and _supporting_evidence',
    'missing_incompatible':'missing or malformed metadata prevents applicable eligibility',
    'tests':['tests/test_f02_b3_2_s1_r4.py']})
  for root,consumer in [('args\[0\]','rule1'),('soil','rule1'),('payload','rule1'),
                        ('args\[0\]\.context\.soil_analysis','greenhouse_request'),
                        ('structured_nutrients','nutrition')]:
   alias([consumer],rf'^{root}\.nutrients\.{name}\.{field}$' if consumer != 'nutrition'
         else rf'^{root}\.{name}\.{field}$',key)
for field in ('sand_pct','silt_pct','clay_pct'):
 alias(['texture'], rf'^args\[0\]\.particle_size\.{field}$', 'texture.particle_size')
contract('texture.provenance',None,None,category='texture_provenance',condition='optional caller declaration',
         source='caller declaration, never system-verified')
contracts['texture.provenance'].update({'consumer':'rules.soil_texture.analyze_texture',
 'compatibility_role':'non_measurement','contract_group':'D_provenance_quality',
 'validation':'analyze_texture provenance labels', 'missing_incompatible':'unverified user supplied',
 'tests':['tests/test_f02_b3_2_s1_r4.py']})
alias(['texture'],r'^args\[0\]\.particle_size\.provenance$','texture.provenance')
# analyze_texture reads these declared context strings independently of particle
# fractions; they are not measurements and never establish a soil source.
for field in ('soil_type','growing_medium'):
 key='texture.context_'+field
 contract(key,None,None,category='structural_context',condition='optional texture/medium context',
          source='caller-declared, not physical proof')
 contracts[key].update({'consumer':'rules.soil_texture.analyze_texture',
   'compatibility_role':'non_measurement','contract_group':'E_applicability_context',
   'validation':'existing label and medium normalization',
   'missing_incompatible':'unknown or absent context is not inferred',
   'tests':['tests/test_f02_b3_2_s1_r5.py']})
 alias(['texture'],r'^args\[0\]\.'+field+'$',key)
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
    # Validator-supported interpretation can change between range and
    # one-sided threshold without turning the bound into an observation.
    key = 'rule2.profile_' + measurement + '_' + bound
    if key not in contracts:
     contract(key, None, None, category='profile_threshold', condition='conditional on crop/environment criterion',
              source='configured profile bound; not a measurement or physical evidence')
     contracts[key].update({'consumer':'rules.rule2_comprehensive._criterion_soil',
                            'scientific_evidence':'existing profile; no new threshold',
                            'tests':['tests/test_f02_b3_2_s1_r2.py']})
    alias(['rule2'], rf'^args\[0\]\.crops\.{re.escape(crop_id)}\.environments\.{re.escape(environment)}\.measurements\.{measurement}\.{bound}$', key)
# Generate schema-backed configuration families, bounded to crop/environment
# names and stages present in the approved profile. Unknown keys never match.
# Vocabulary reflects profile_validator and actual Rule2 criterion reads; it is
# separate from sensor observations and does not authenticate configuration.
profile_vocab = {
 'measurement_method': ('methods', 'methods_matric_potential'),
 'measurement_applicability': ('media',),
 'measurement_provenance': ('reference_ids', 'review_status', 'status'),
 'measurement_descriptor': ('unit', 'interpretation', 'review_note', 'note', 'honesty',
                            'calibration_requirement', 'methods_capacitance_calibration_required',
                            'methods_gravimetric_evidence_required', 'anchor_provenance'),
 'measurement_threshold': ('value','tolerance','critical_min','critical_max','stress_min',
                           'stress_max','good_min','good_max'),
}
profile_list_fields = {'methods','methods_matric_potential','media','reference_ids'}
for family, fields in profile_vocab.items():
 key = 'rule2.profile_' + family
 contract(key, None, None, category='profile_' + family, condition='conditional on configured crop/environment',
          source='configured profile, not an observation')
 contracts[key].update({'consumer':'rules.rule2_comprehensive._criterion_soil',
  'compatibility_role':'non_measurement', 'contract_group':'D_scientific_configuration',
  'input_type':'profile field; type and validation depend on field',
  'missing_incompatible':'profile-specific validation or insufficient criterion; never imputed',
  'tests':['tests/test_f02_b3_2_s1_r3.py']})
for group in ('applicability','metadata','weather_threshold','weather_metadata','air_threshold','environmental_threshold'):
 key='rule2.profile_'+group
 contract(key,None,None,category='profile_'+group,condition='conditional on configured crop/environment',
          source='configured profile, not an observation')
 contracts[key].update({'consumer':'rules.rule2_comprehensive.assess_crop',
  'compatibility_role':'non_measurement',
  'contract_group':'E_applicability_context' if group=='applicability' else ('F_descriptive_advisory' if group in ('metadata','weather_metadata') else 'D_scientific_configuration'),
  'input_type':'profile field; type and validation depend on field',
  'missing_incompatible':'profile-specific validation or insufficient criterion; never imputed',
  'tests':['tests/test_f02_b3_2_s1_r3.py']})
for field in ('min','max'):
 for measurement in ('ph','ec','soil_moisture','soil_temperature'):
  key='rule2.profile_'+measurement+'_'+field
  if key in contracts:
   contracts[key].update({'compatibility_role':'non_measurement','contract_group':'D_scientific_configuration'})
profile_meta_scalar = ('id','display_name','scientific_name','category','lifecycle','planting_season',
                       'enabled','data_status','frost_sensitive','archived_legacy')
profile_meta_list = ('aliases','preferred_months','supported_regions')
for crop_id, crop_profile in sorted(profile_data['crops'].items()):
 crop_root = r'^args\[0\]\.crops\.' + re.escape(crop_id)
 for field in profile_meta_scalar:
  alias(['rule2'],crop_root + r'\.metadata\.' + field + '$','rule2.profile_metadata')
 for field in profile_meta_list:
  alias(['rule2'],crop_root + r'\.metadata\.' + field + r'\[\d+\]$','rule2.profile_metadata')
 alias(['rule2'],crop_root+r'\.supported_environments\[\d+\]$','rule2.profile_applicability')
 for environment, env in sorted(crop_profile.get('environments', {}).items()):
  root=crop_root+r'\.environments\.'+re.escape(environment)
  alias(['rule2'],root+r'\.allowed_media\[\d+\]$','rule2.profile_applicability')
  for measurement, spec in sorted(env.get('measurements', {}).items()):
   if measurement not in ('ph','ec','soil_moisture','soil_temperature') or not isinstance(spec,dict): continue
   path=root+r'\.measurements\.'+re.escape(measurement)+r'\.'
   for family, fields in profile_vocab.items():
    for field in fields:
     suffix=r'\[\d+\]' if field in profile_list_fields else ''
     alias(['rule2'],path+field+suffix+'$','rule2.profile_'+family)
  # Weather criteria are configured temperature bands, never observations.
  if isinstance(env.get('weather'),dict):
   path=root+r'\.weather\.temperature_c\.'
   for field in ('optimal',): alias(['rule2'],path+field+r'\[\d+\]$','rule2.profile_weather_threshold')
   for field in ('stress_min','stress_max'): alias(['rule2'],path+field+'$','rule2.profile_weather_threshold')
   for field in ('unit','note','review_note'): alias(['rule2'],path+field+'$','rule2.profile_weather_metadata')
   alias(['rule2'],path+r'source_ids\[\d+\]$','rule2.profile_weather_metadata')
  req=env.get('environmental_requirements',{})
  if isinstance(req,dict):
   for stage, periods in sorted(req.get('air',{}).items()):
    if not isinstance(periods,dict): continue
    for period in sorted(periods):
     if period not in ('day','night'): continue
     path=root+r'\.environmental_requirements\.air\.'+re.escape(stage)+r'\.'+period+r'\.'
     for metric in ('t','rh'): alias(['rule2'],path+metric+r'\[\d+\]$','rule2.profile_air_threshold')
   for criterion in ('co2_ppm','dli_mol'):
    if criterion not in req: continue
    for field in ('min','max','good_min','good_max','high_quality_min'):
     alias(['rule2'],root+r'\.environmental_requirements\.'+criterion+r'\.'+field+'$', 'rule2.profile_environmental_threshold')
# Finite grammar for dynamic profile identities. Placeholders are validated
# against actual structured containers by the existing compatibility guard;
# these are not wildcard string aliases and cannot authenticate a profile.
dynamic_profile_grammar = []
def profile_family(segments, feature):
 dynamic_profile_grammar.append({'segments':segments, 'feature':feature,
                                 'boundary':'rule2', 'execution':'typed evidence unavailable'})
crop=['crops','$crop']
env=crop+['environments','$environment']
# Finite dictionaries read by the profile validator and delegated evaluator.
# A declared container feature is diagnostic, never a wildcard descendant.
rule2_containers = (
 (['crops'],'crops'), (crop,'crop'), (crop+['metadata'],'metadata'),
 (crop+['environments'],'environments'), (env,'environment'),
 (env+['measurements'],'measurements'),
 *((env+['measurements',name],'measurement_spec') for name in ('ph','ec','soil_moisture','soil_temperature')),
 (env+['weather'],'weather'), (env+['weather','temperature_c'],'temperature_profile'),
 (env+['environmental_requirements'],'requirements'),
 (env+['environmental_requirements','air'],'air'),
 (env+['environmental_requirements','air','$stage'],'air_stage'),
 (env+['environmental_requirements','air','$stage','$period'],'air_period'),
 *((env+['environmental_requirements',name],'environmental_spec') for name in ('co2_ppm','dli_mol')),
 (['reference_registry'],'reference_registry'), (['reference_registry','$reference'],'reference'),
)
for parts,name in rule2_containers:
 feature='rule2.profile_container_'+name
 if feature not in contracts:
  contract(feature,None,None,category='structural_context',condition='existing declared profile object',
           source='caller-declared structural context; not authentication')
  contracts[feature].update({'consumer':'rules.profile_validator.validate_profiles; rules.rule2_comprehensive.evaluate_crops',
                             'compatibility_role':'non_measurement', 'rule2_container_diagnostic':True,
                             'input_type':'profile object; typed evidence rejected',
                             'execution_restriction':'no physical model eligibility or actuator authority'})
 profile_family(parts,feature)
for field in profile_meta_scalar:
 profile_family(crop+['metadata',field], 'rule2.profile_metadata')
for field in profile_meta_list:
 profile_family(crop+['metadata',field], 'rule2.profile_metadata')
 profile_family(crop+['metadata',field,'$index'], 'rule2.profile_metadata')
profile_family(crop+['supported_environments'],'rule2.profile_applicability')
profile_family(crop+['supported_environments','$index'],'rule2.profile_applicability')
profile_family(env+['allowed_media'],'rule2.profile_applicability')
profile_family(env+['allowed_media','$index'],'rule2.profile_applicability')
for measurement in ('ph','ec','soil_moisture','soil_temperature'):
 base=env+['measurements',measurement]
 for bound in ('min','max'):
  profile_family(base+[bound], 'rule2.profile_'+measurement+'_'+bound)
 for family, fields in profile_vocab.items():
  for field in fields:
   profile_family(base+[field], 'rule2.profile_'+family)
   if field in profile_list_fields:
    profile_family(base+[field,'$index'], 'rule2.profile_'+family)
weather=env+['weather','temperature_c']
for field in ('optimal',):
 profile_family(weather+[field],'rule2.profile_weather_threshold')
 profile_family(weather+[field,'$index'],'rule2.profile_weather_threshold')
for field in ('stress_min','stress_max'): profile_family(weather+[field],'rule2.profile_weather_threshold')
for field in ('unit','note','review_note'): profile_family(weather+[field],'rule2.profile_weather_metadata')
profile_family(weather+['source_ids'],'rule2.profile_weather_metadata')
profile_family(weather+['source_ids','$index'],'rule2.profile_weather_metadata')
for metric in ('t','rh'):
 profile_family(env+['environmental_requirements','air','$stage','$period',metric], 'rule2.profile_air_threshold')
 profile_family(env+['environmental_requirements','air','$stage','$period',metric,'$index'], 'rule2.profile_air_threshold')
for criterion in ('co2_ppm','dli_mol'):
 for field in ('min','max','good_min','good_max','high_quality_min'):
  profile_family(env+['environmental_requirements',criterion,field],'rule2.profile_environmental_threshold')
profile_family(['schema_version'],'rule2.reference_metadata')
for field in ('title','publisher','url','year','section','method','verified_by','verified_at','verified','description','source_type','review_note'):
 profile_family(['reference_registry','$reference',field],'rule2.reference_metadata')
# Source and quality metadata are not physical quantities. Explicit fields
# correspond to weather_scoring_eligible and forecast-entry validation.
for family, fields, root in (
 ('current_metadata',('status','unit','unit_verified','unit_source','source','provider','fetched_at','freshness_s','reason','usable_for_scoring'),r'weather\.'),
 ('provenance',('source','provider','fetched_at','freshness_seconds','units','unit_verified','unit_source','farm','plot','location_source','error'),r'weather\.provenance\.'),
 ('forecast_metadata',('timestamp','temperature_2m_unit','temperature_unit','precipitation_unit','precipitation_mm_unit','precipitation_amount_unit','humidity_unit','relative_humidity_unit','relative_humidity_2m_unit','humidity_2m_unit','wind_speed_unit','wind_speed_kmh_unit','wind_unit','wind_speed_ms_unit','wind_speed_10m_unit'),r'weather\.hourly_forecast\[\d+\]\.')
):
 key='rule2.weather_'+family
 contract(key,None,None,category='weather_'+family,condition='optional; existing weather validation applies',
          source='caller/provider claims; not authentication')
 contracts[key].update({'consumer':'services.weather_provider.weather_scoring_eligible' if family!='forecast_metadata' else 'services.weather_provider._validate_hourly_forecast_entries',
  'compatibility_role':'non_measurement','contract_group':'C_provenance_metadata',
  'input_type':'metadata; field-specific validation in existing consumer',
  'tests':['tests/test_f02_b3_2_s1_r3.py']})
 for field in fields: alias(['rule2'],'^'+root+field+'$',key)
# Weather subfields are advisory measurements, with unknown semantics where
# no approved B3.1 quantity exists. Unit declarations are metadata.
for canonical, names, kind, unit in (
 ('humidity',('relative_humidity_pct','relative_humidity_2m','humidity'),'relative_humidity','%RH'),
 ('precipitation',('precipitation_mm','precipitation','precipitation_amount'),None,None),
 ('wind',('wind_speed_kmh','wind_speed_ms','wind_speed','wind_speed_10m'),None,None),
 ('temperature',('temperature',),'air_temperature','°C'),
):
 key='rule2.weather_field_'+canonical
 contract(key,kind,unit,category='external_weather_observation',condition='optional advisory; weather validation applies')
 contracts[key].update({'consumer':'services.weather_provider.weather_subfields_validated',
  'contract_group':'A_physical_measurement','tests':['tests/test_f02_b3_2_s1_r3.py']})
 for name in names:
  if canonical != 'temperature': alias(['rule2'],r'^weather\.'+name+'$',key)
  # existing exact forecast names already have their own mappings
  if name not in ('relative_humidity_pct','precipitation_mm','wind_speed_kmh','precipitation_amount'):
   alias(['rule2'],r'^weather\.hourly_forecast\[\d+\]\.'+name+'$',key)
for field in ('humidity_unit','relative_humidity_unit','relative_humidity_2m_unit','humidity_2m_unit',
              'precipitation_unit','precipitation_mm_unit','precipitation_amount_unit',
              'wind_speed_unit','wind_speed_kmh_unit','wind_unit','wind_speed_ms_unit','wind_speed_10m_unit'):
 alias(['rule2'],r'^weather\.'+field+'$','rule2.weather_current_metadata')
for field in ('stage','period'):
 key='rule2.observation_'+field
 contract(key,None,None,category='structural_context',condition='greenhouse stage/daypart dependent')
 contracts[key].update({'compatibility_role':'non_measurement','contract_group':'E_applicability_context',
                        'consumer':'rules.rule2_comprehensive._air_criterion_stage/_air_criterion_period'})
 alias(['rule2'],r'^environmental_observations\.'+field+'$',key)
for name in ('air_temperature','air_humidity','co2_ppm','dli_mol'):
 for field in ('quality','unit'):
  key='rule2.observation_metadata'
  if key not in contracts:
   contract(key,None,None,category='reading_metadata',condition='optional observation metadata')
   contracts[key].update({'consumer':'rules.greenhouse_observations.inspect_observation',
                          'compatibility_role':'non_measurement','contract_group':'C_provenance_metadata'})
  alias(['rule2'],r'^environmental_observations\.'+name+r'\.'+field+'$',key)
for field in ('mismatch_reason','caller_intent'):
 alias(['rule2'],r'^context\.planting_intent_validation\.'+field+'$', 'rule2.context_planting_intent_validation')
# Actual weather service carries the same effective location in two known
# places. These are scope/provenance metadata, not sensor observations.
for root in (r'weather\.effective_location\.',r'weather\.provenance\.effective_location\.'):
 for field in ('latitude','longitude','region','source'):
  alias(['rule2'],'^'+root+field+'$', 'rule2.weather_provenance')
# Rule2 wrapper positional profile and keyword context (not measurements).
for field in ('environment','target_crop','stage','period'):
 key='rule2.selection_'+field
 contract(key,None,None,category='selection_context',condition='conditional on invocation')
 contracts[key].update({'consumer':'rules.rule2_comprehensive.evaluate_crops',
                        'compatibility_role':'non_measurement','contract_group':'E_applicability_context'})
 alias(['rule2'],'^'+field+'$',key)
for field in ('completeness','status','rule'):
 key='rule2.soil_result_metadata'
 if key not in contracts:
  contract(key,None,None,category='soil_result_metadata',condition='optional Rule1 result context')
  contracts[key].update({'consumer':'rules.rule2_comprehensive._classify_fields',
    'compatibility_role':'non_measurement','contract_group':'C_provenance_metadata'})
 alias(['rule2'],r'^soil_result\.'+field+'$',key)
for field in ('mode','independent_measurement','warning'):
 alias(['rule2'],r'^soil_result\.npk_interpretation\.'+field+'$', 'rule2.soil_result_metadata')
for field in ('ph','ec','soil_moisture','soil_temperature','nitrogen','phosphorus','potassium','salinity','tds','timestamp'):
 alias(['rule2'],r'^soil_result\.invalid\.'+field+'$', 'rule2.soil_result_metadata')
alias(['rule2'],r'^weather\.current$', 'rule2.weather_temperature')
# Validator reference registry: only identifiers present in approved data and
# the fields explicitly checked by the validator, not arbitrary metadata.
contract('rule2.reference_metadata',None,None,category='reference_metadata',
         condition='profile validator checks reference IDs and declared verification evidence')
contracts['rule2.reference_metadata'].update({'consumer':'rules.profile_validator.validate_profiles',
 'compatibility_role':'non_measurement','contract_group':'C_provenance_metadata'})
alias(['rule2'],r'^args\[0\]\.schema_version$', 'rule2.reference_metadata')
sys.path.insert(0, str(Path.cwd()))
from rules.profile_validator import EVIDENCE_FIELDS
reference_fields=set(EVIDENCE_FIELDS) | {'verified','description','source_type','review_note'}
for reference_id in sorted(profile_data.get('reference_registry',{})):
 root=r'^args\[0\]\.reference_registry\.'+re.escape(reference_id)+r'\.'
 for field in sorted(reference_fields): alias(['rule2'],root+field+'$', 'rule2.reference_metadata')
# Existing context and profile metadata are not unidentified training columns.
contracts['rule2.forecast_time'].update({'compatibility_role':'non_measurement','contract_group':'C_provenance_metadata'})
for key, item in contracts.items():
 if item['category'] in ('source_metadata_or_context','reading_metadata','season_region_context',
                          'measurement_method_declaration','legacy_protocol_metadata','structural_context'):
  item.update({'compatibility_role':'non_measurement',
               'contract_group':'E_applicability_context' if item['category'] in ('structural_context','season_region_context') else 'C_provenance_metadata'})
# Preplanting consumes capability and selector fields outside Rule2's argument
# names. Generate exact contextual paths from the existing capability schema;
# caller declarations remain advisory and are not measured evidence.
from services.greenhouse_structural_context import CAPABILITY_FIELDS
for field,spec in sorted(CAPABILITY_FIELDS.items()):
 key='preplanting.capability_'+field
 contract(key,None,None,category='structural_context',condition='optional greenhouse advisory only',
          source='caller-declared; no equipment or physical capability assumed')
 contracts[key].update({'consumer':'services.greenhouse_structural_context.validate_greenhouse_capability',
   'compatibility_role':'non_measurement','contract_group':'E_applicability_context',
   'input_type':spec['kind'], 'validation':'CAPABILITY_FIELDS and _check',
   'missing_incompatible':'absent capability is not assumed; malformed rejected',
   'tests':['tests/test_f02_b3_2_s1_r4.py']})
 alias(['preplanting'],r'^args\[0\]\.greenhouse_capability\.'+re.escape(field)+'$',key)
for field in ('environment','target_crop','soil_type','growing_medium','stage','period',
              'farm','farm_name','plot','plot_name','weather_source','weather_region',
              'weather_latitude','weather_longitude','month','farm_region','planting_date','planting_intent'):
 key='preplanting.context_'+field
 contract(key,None,None,category='structural_context',condition='conditional service context',
          source='caller-declared context; scope comparison is not authentication')
 contracts[key].update({'consumer':'services.preplanting_service.evaluate_preplanting',
   'compatibility_role':'non_measurement','contract_group':'E_applicability_context',
   'validation':'existing service selectors and validators',
   'tests':['tests/test_f02_b3_2_s1_r4.py']})
 alias(['preplanting'],r'^args\[0\]\.'+field+'$',key)
for field in ('ph','ec','soil_moisture','soil_temperature'):
 alias(['preplanting'],r'^args\[0\]\.measurement_methods\.'+field+'$', 'rule2.method_'+field)
# Field-specific expected types and legacy behavior for generated families.
profile_validation = {
 'measurement_method': ('nonempty string list element','validator requires nonempty methods list'),
 'measurement_applicability': ('string list element','validator checks measurement media against allowed media'),
 'measurement_provenance': ('reference string/list element or status string','reference IDs checked against registry; unknown status warned'),
 'measurement_descriptor': ('string descriptor','interpretation validated; remaining descriptive fields passed through'),
 'measurement_threshold': ('finite number','scoring uses existing criterion interpretation and anchors'),
 'applicability': ('nonempty string list element','supported environment and media checked by validator/assess_crop'),
 'metadata': ('string, boolean, or integer list element by field','validator checks id/display name/enabled; season/region use existing metadata'),
 'weather_threshold': ('finite number or numeric list element','existing weather criterion; missing requirement insufficient'),
 'weather_metadata': ('string or reference list element','descriptive metadata; no observation inferred'),
 'air_threshold': ('finite numeric two-element bounds','profile validator checks day/night temperature and RH pairs'),
 'environmental_threshold': ('finite number','profile validator checks min/max; criterion missing is insufficient'),
}
for family, (expected_type, validation) in profile_validation.items():
 item=contracts['rule2.profile_'+family]
 item.update({'input_type':expected_type,'validation':validation,
              'missing_incompatible':'existing validator/criterion handles missing or malformed; typed evidence rejected',
              'unit':None})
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
 if name in ('lux_series','ppfd_series','air_temperature','air_humidity','outside_temperature','outside_humidity','co2'):
  alias(['greenhouse_request'],rf'^args\[0\]\.readings\.{name}(?:\[\d+\])*(?:\.value)?$',feature)
# Real Rule3 signature is bound and positional roots normalized at runtime.
# Explicit anchored families keep arbitrary unrelated fields unmapped.
for name,feature in [('air_t','rule3.air_temperature'),('air_rh','rule3.air_humidity'),
                     ('outside_t','rule3.outside_temperature'),('outside_rh','rule3.outside_humidity'),('co2','rule3.co2')]:
 alias(['rule3'],rf'^{name}(?:\.value)?$',feature)
alias(['rule3'],r'^ppfd_series(?:\[\d+\]\[1\])?(?:\.value)?$','rule3.ppfd')
# Preserved legacy classification-only path used by the existing matrix tests.
alias(['rule3'],r'^args\[0\]\.readings\.lux_series\[\d+\]\.value$','rule3.lux')

def rule3_nonmeasurement(key,category):
 contract(key,None,None,category=category,condition='consumer-specific metadata/configuration')
 contracts[key]['compatibility_role']='non_measurement'
 contracts[key]['contract_group']='S2_rule3_non_measurement'

for name,category in [('crop','applicability_context'),('stage','applicability_context'),
 ('local_dt','timestamp'),('now','timestamp'),('ppfd_log','scientific_configuration'),
 ('profile_file','scientific_configuration'),('soil_status','advisory_context')]:
 key='rule3.context_'+name;rule3_nonmeasurement(key,category)
 root='soil_result.status' if name=='soil_status' else name
 alias(['rule3'],r'^'+re.escape(root)+r'$',key)
for field in ('temp_10m','rh_10m'):
 key='rule3.forecast_'+field;rule3_nonmeasurement(key,'derived_prediction')
 alias(['rule3'],rf'^forecast\.{field}$',key)
 alias(['greenhouse_request'],rf'^args\[0\]\.config\.forecast\.{field}$',key)
for field in ('readable','healthy','state','last_changed_at'):
 key='rule3.device_'+field;rule3_nonmeasurement(key,'timestamp' if field=='last_changed_at' else 'device_declaration')
 alias(['rule3'],rf'^devices\.(?:vent|fan)\.{field}$',key)
 alias(['greenhouse_request'],rf'^args\[0\]\.config\.devices\.(?:vent|fan)\.{field}$',key)
for field in ('unit','timestamp','method','quality','source'):
 key='rule3.reading_'+field;rule3_nonmeasurement(key,'timestamp' if field=='timestamp' else 'reading_metadata')
 alias(['rule3'],rf'^(?:air_t|air_rh|outside_t|outside_rh|co2)\.{field}$',key)
 alias(['rule3'],rf'^ppfd_series\[\d+\]\[1\]\.{field}$',key)
 alias(['greenhouse_request'],rf'^args\[0\]\.readings\.(?:air_temperature|air_humidity|outside_temperature|outside_humidity|co2|ppfd_series\[\d+\]|lux_series\[\d+\])\.{field}$',key)
key='rule3.ppfd_sample_time';rule3_nonmeasurement(key,'timestamp')
alias(['rule3'],r'^ppfd_series\[\d+\]\[0\]$',key)
key='rule3.ppfd_sample';rule3_nonmeasurement(key,'light_series_container')
alias(['rule3'],r'^ppfd_series\[\d+\]$',key)
key='rule3.device_context';rule3_nonmeasurement(key,'device_declaration')
alias(['rule3'],r'^devices\.(?:vent|fan)$',key)
alias(['greenhouse_request'],r'^args\[0\]\.config\.devices\.(?:vent|fan)$',key)
for field in ('input_unit','output_unit','conversion','lux_to_ppfd_factor','spectrum_profile','status','calibration_reference','warning','samples_converted'):
 key='rule3.light_info_'+field;rule3_nonmeasurement(key,'scientific_configuration')
 alias(['rule3'],rf'^light_conversion_info\.{field}$',key)
# Whole typed containers are rejected too, without calling them measurements.
for name,category in [('forecast','derived_prediction'),('devices','device_declaration'),('soil_result','advisory_context'),('light_conversion_info','scientific_configuration')]:
 key='rule3.context_'+name;rule3_nonmeasurement(key,category);alias(['rule3'],rf'^{name}$',key)
 if name in ('forecast','devices'):
  alias(['greenhouse_request'],rf'^args\[0\]\.config\.{name}$',key)
for request_path,target in [('context.crop','crop'),('context.stage','stage'),('context.local_datetime','local_dt'),('now','now'),('config.ppfd_log','ppfd_log'),('profile_file','profile_file')]:
 alias(['greenhouse_request'],r'^args\[0\]\.'+re.escape(request_path)+r'$','rule3.context_'+target)

# Bounded S3 ledger: actual pinned Rule4 signature and directly read fields.
# The independent oracle is transcribed separately in test_f02_b3_2_s3_rule4.py.
for idx,feature in [(3,'rule4.soil_moisture'),(4,'rule4.water_level')]:
 alias(['rule4_simulation'],rf'^args\[{idx}\](?:\.value)?$',feature)
rule4_categories = {
 'crop':'applicability_context','stage':'applicability_context','medium':'applicability_context',
 'moisture':'measurement','water_level':'measurement','dose':'dose_configuration','state':'irrigation_state',
 'method':'applicability_context','now':'timestamp','profile_file':'scientific_configuration',
 'max_age_s':'safety_configuration','tank_max_age_s':'safety_configuration','tank_unit':'safety_configuration',
 'low_tank_pct':'safety_configuration','actual_flow_ml':'measurement','flow_tolerance_pct':'safety_configuration',
 'require_flow_feedback':'safety_configuration'}
rule4_measurements={'moisture':'rule4.soil_moisture','water_level':'rule4.water_level','actual_flow_ml':'rule4.actual_flow_ml'}
s3_rule4_parameters=[]
def rule4_context(key,category):
 contract(key,None,None,category=category,condition='consumer-dependent; typed evidence rejected')
 contracts[key]['compatibility_role']='non_measurement'
for name,category in rule4_categories.items():
 feature=rule4_measurements.get(name,'rule4.context_'+name)
 if name not in rule4_measurements: rule4_context(feature,category)
 alias(['rule4'],rf'^{name}$',feature)
 s3_rule4_parameters.append({'parameter':name,'semantic_category':category,'feature':feature,
     'disposition':'PARTIAL_PENDING_INDEPENDENT_REVIEW', 'source':'rules/rule4_dynamic.py:greenhouse_irrigation_decision'})
for name in ('moisture','water_level'):
 alias(['rule4'],rf'^{name}\.value$',rule4_measurements[name])
for field in ('unit','timestamp','method','quality','source'):
 key='rule4.reading_'+field
 rule4_context(key,'timestamp' if field=='timestamp' else 'reading_metadata')
 alias(['rule4'],rf'^(?:moisture|water_level)\.{field}$',key)
for root,fields in [('dose',('dose_ml','wait_s','max_cycle_ml','max_daily_ml','max_run_s','flow_ml_per_min','min_response_pct')),('state',('daily_used_ml','cycle_used_ml','irrigating','last_dose_time','last_dose_ml','prev_moisture_vwc_pct'))]:
 for field in fields:
  category=('timestamp' if field=='last_dose_time' else ('dose_configuration' if root=='dose' else 'irrigation_state'))
  key='rule4.'+root+'_'+field
  rule4_context(key,category)
  alias(['rule4'],rf'^{root}\.{field}$',key)
# Rule4 dose/state fields describe declared configuration and accounting, not sensors.
for field, unit in [('dose_ml','mL'),('wait_s','s'),('max_cycle_ml','mL'),('max_daily_ml','mL'),('max_run_s','s'),('flow_ml_per_min','mL/min'),('min_response_pct','%VWC')]:
 contracts['rule4.dose_'+field]['unit']=unit
for field, unit in [('daily_used_ml','mL'),('cycle_used_ml','mL'),('last_dose_ml','mL'),('prev_moisture_vwc_pct','%VWC')]:
 contracts['rule4.state_'+field]['unit']=unit
# S3-R1: exact supported path roots; unrelated names remain unmapped. The
# independent oracle lives in tests, not in these generator declarations.
s3_contract_coverage = []
# R5 explicit finite family resolver.  An assignment is made at row creation,
# not inferred from prose or retroactively renamed. Unassigned rows keep the
# historic generic descriptions and remain explicitly partial. Adding a family
# requires a consumer/path assignment and actual independent boundary evidence.
def _policy_family(name):
 authority='audited simulation policy change only; hard safety fields are server-governed, never physical authority'
 evidence='tests/test_f02_b3_2_s3_r5.py::test_pump_policy_contract_oracle; tests/test_m3_d_pump_simulation.py::test_policy_change_is_explicit_and_audited'
 shared=dict(quantity=None, authority_restriction=authority,
  source_method_profile_time_quality_scope='caller-declared simulation configuration, not a sensor or physical calibration; scope normalized per _norm_scope',test=evidence)
 if name in ('max_daily_ml','max_cycle_ml','max_run_s','nominal_flow_ml_per_min'):
  units={'max_daily_ml':'mL','max_cycle_ml':'mL','max_run_s':'s','nominal_flow_ml_per_min':'mL/min'}
  return dict(shared,contract_family='pump_policy_positive_operational_limit',representation='finite int or float, excluding bool',unit=units[name],
    applicability='required keyword-only operational limit',validation='finite numeric value strictly greater than zero',
    missing_behavior='missing argument fails binding; invalid value rejects before reconciliation')
 if name=='tolerance_pct':
  return dict(shared,contract_family='pump_policy_tolerance',representation='finite int or float, excluding bool',unit='%',
    applicability='optional, defaults when None',validation='finite numeric value in inclusive range 0 to 100',
    missing_behavior='None selects existing default; invalid value rejects before reconciliation')
 if name=='event_id':
  return dict(shared,contract_family='pump_policy_event_identity',representation='nonempty string',unit=None,
    applicability='required keyword-only change event identity',validation='nonblank string, stripped before audit',
    missing_behavior='missing argument fails binding; blank or non-string rejects before reconciliation')
 if name=='reason':
  return dict(shared,contract_family='pump_policy_change_reason',representation='nonempty string',unit=None,
    applicability='required for a policy change despite default None',validation='nonempty stripped reason is recorded in audit',
    missing_behavior='missing or empty reason rejects before reconciliation')
 if name in ('farm','plot'):
  return dict(shared,contract_family='pump_policy_resource_scope',representation='optional string or None',unit=None,
    applicability='optional resource-key component; independent farm/plot values',validation='provided value must be a nonblank string, stripped and lowercased before resource lookup',
    missing_behavior='missing or None selects absent component; blank or non-string rejects before reconciliation; no physical scope is authenticated')
 if name=='now':
  return dict(shared,contract_family='pump_policy_change_time',representation='aware datetime or ISO timestamp string',unit=None,
    applicability='optional trusted simulation service time',validation='supplied timestamp must parse and include timezone',
    missing_behavior='None uses server UTC clock; invalid or naive timestamp rejects before reconciliation')
 return None

def _water_family(path):
 # Exact finite branch vocabulary from resolve_water_source; no wildcard path.
 # The direct resolver does not itself authenticate sensor provenance.
 path=path.replace(r'\.', '.')
 common=dict(authority_restriction='declared source; no physical verification or actuation authority',
  source_method_profile_time_quality_scope='caller declaration, explicit quality and timestamp checked by selected source branch; source itself is not authenticated',
  test='tests/test_f02_b3_2_s3_r5.py::test_water_source_contract_oracle; tests/test_m3_d_water_source.py')
 containers={
  'water_source':('object selecting tank, network or alternative','resolver returns unknown for missing/non-object; callers may instead use documented water_level'),
  'water_source.type':('literal tank, network or alternative','missing or unsupported type returns unknown'),
  'water_source.tank':('object required when type is tank; exactly one level_pct or float_switch key','missing/non-object or both/neither evidence branches return unknown'),
  'water_source.tank.level_pct':('object required for continuous tank branch; value, unit, timestamp and quality checked by resolver','missing/non-object or invalid field returns unknown, stale, faulted or unavailable as applicable'),
  'water_source.tank.float_switch':('object required for discrete tank branch; state, polarity, timestamp and quality checked by resolver','missing/non-object or invalid field returns unknown, stale, faulted or unavailable as applicable'),
  'water_source.network':('object required when type is network; availability, timestamp and quality checked by resolver','missing/non-object or invalid field returns unknown, stale, faulted or unavailable as applicable'),
  'water_source.alternative':('object required when type is alternative; name, availability, timestamp and quality checked by resolver','missing/non-object or invalid field returns unknown, stale, faulted or unavailable as applicable'),
 }
 if path in containers:
  valid,missing=containers[path]
  return dict(common,contract_family='water_source_container',representation='object or discriminator string as specified',quantity=None,unit=None,
    applicability='conditional structured water source; branch selected by explicit type',validation=valid+'; typed B3.1 evidence rejected without extraction',missing_behavior=missing)
 parts=path.split('.')
 if len(parts)>=3 and parts[0]=='water_source':
  group='.'.join(parts[1:-1]);name=parts[-1]
  if group not in ('tank.level_pct','tank.float_switch','network','alternative'):return None
  details={
   'value':('finite numeric 0..100, strictly above the effective low-tank threshold','missing/invalid/low level -> unknown or unavailable; no percentage inferred','finite number excluding bool','continuous_water_level','%'),
   'unit':("explicit '%' string",'missing or other unit -> unknown, never converted','string',None,None),
   'timestamp':('timezone-aware ISO timestamp or datetime, within configured age and future slack','missing/invalid/future -> unknown; stale -> stale','aware datetime or ISO timestamp string',None,None),
   'quality':("explicit 'ok' or 'healthy'",'missing or unsuitable quality -> faulted','string',None,None),
   'source':('retained as declared provenance, not authenticated','missing source does not itself block the existing resolver','declared value; no type validation in resolver',None,None),
   'state':("'open' or 'closed'",'missing/invalid -> unknown','string',None,None),
   'polarity':("'closed_when_sufficient' or 'closed_when_low'",'missing/invalid -> unknown; never inferred','string',None,None),
   'availability':('explicit source-specific availability state','unavailable/unknown/faulted or invalid -> no positive availability','string',None,None),
   'name':('nonempty identity in SUPPORTED_ALTERNATIVE_NAMES','missing/unsupported -> unknown','string',None,None),
  }
  allowed={'tank.level_pct':('value','unit','timestamp','quality','source'), 'tank.float_switch':('state','polarity','timestamp','quality','source'), 'network':('availability','timestamp','quality','source'), 'alternative':('name','availability','timestamp','quality','source')}
  if name not in allowed[group]:return None
  validation,missing,representation,quantity,unit=details[name]
  return dict(common,contract_family='water_source_'+group.replace('.','_')+'_'+name,representation=representation,quantity=quantity,unit=unit,
   applicability=('optional declared provenance' if name=='source' else 'required for positive evidence')+' when '+group+' branch is selected',
   validation=validation+'; typed B3.1 evidence rejected without extraction',missing_behavior=missing)
 if path=='now':
  return dict(common,contract_family='water_source_reference_time',representation='aware datetime or None',quantity=None,unit=None,
   applicability='optional reference time; selected-source freshness comparison',validation='None selects UTC now; supplied reference must be an aware datetime',
   missing_behavior='None selects UTC server time; invalid reference returns unknown')
 if path=='tank_max_age_s':
  return dict(common,contract_family='water_source_freshness_limit',representation='finite non-negative int or float, excluding bool',quantity=None,unit='s',
   applicability='optional, default 600 seconds',validation='finite non-negative numeric age limit required for freshness comparison',
   missing_behavior='omitted uses 600 seconds; invalid limit returns unknown')
 if path=='low_tank_pct':
  return dict(common,contract_family='water_source_low_threshold',representation='finite int or float excluding bool, or None',quantity=None,unit='%',
   applicability='optional; validated only for tank branch',validation='None normalizes to zero; finite numeric value in range 0 inclusive to 100 exclusive',
   missing_behavior='omitted uses 5 percent; invalid threshold returns unknown for tank')
 return None

def _sim_irrigation_family(path):
 # Direct simulation only; these are not lifecycle policy or caller-claim contracts.
 p=path.replace(r'\.', '.')
 common=dict(source_method_profile_time_quality_scope='unverified caller/simulation context; no physical calibration or commissioning established',
  authority_restriction='direct software simulation advisory only; never physical actuation or authoritative delivery',
  test='tests/test_f02_b3_2_s3_r5.py::test_simulation_contract_oracle; tests/test_p1_regression_weather_rule4_simulation.py::test_simulation_invalid_state_rejected')
 if p.startswith('water_source'):
  return _water_family(path)
 rootread={'moisture(?:.value)?':('soil_vwc','%VWC','required Reading; finite numeric value, VWC-compatible unit, matching method, acceptable quality and fresh timestamp','missing, stale or incompatible reading blocks_sensor'),
           'water_level(?:.value)?':('continuous_water_level','%','conditional legacy Reading; finite 0..100, explicit percent unit and fresh acceptable quality','missing or incompatible legacy tank reading blocks_tank; structured water_source may be used instead')}
 if p in rootread:
  quantity,unit,validation,missing=rootread[p]
  return dict(common,contract_family='simulation_'+p.split('(')[0]+'_reading',representation='rules.common.Reading with finite numeric value',quantity=quantity,unit=unit,
   applicability='required for decision' if p.startswith('moisture') else 'conditional when no structured water source',validation=validation,missing_behavior=missing)
 if p.startswith(('moisture.','water_level.')):
  root,field=p.split('.',1)
  entries={
   'unit':('nonempty string; moisture must be accepted VWC/fraction unit; legacy tank requires percent','missing or incompatible unit blocks corresponding sensor gate'),
   'timestamp':('aware ISO timestamp or datetime; nonfuture and within configured age','missing, invalid, stale or future time blocks corresponding sensor gate'),
   'method':('moisture method must equal selected method; legacy tank method is not checked','missing or mismatched moisture method blocks sensor; tank method not required'),
   'quality':('None, ok or good accepted by check_reading','other quality blocks corresponding sensor gate; Reading defaults to ok'),
   'source':('declared source included in result data_sources; not authenticated or validated','None is allowed; no physical provenance established'),
  }
  if field not in entries:return None
  val,missing=entries[field]
  return dict(common,contract_family='simulation_reading_metadata_'+field,representation='Reading metadata attribute',quantity=None,unit=None,
   applicability='conditional on '+root+' Reading',validation=val,missing_behavior=missing)
 dose_values={
  'dose_ml':('required finite positive number in mL','missing or invalid dose rejects the simulation decision','mL'),
  'wait_s':('required finite non-negative number in seconds','missing or invalid wait rejects the simulation decision','s'),
  'max_cycle_ml':('required finite positive cycle limit in mL','missing or invalid limit rejects the simulation decision','mL'),
  'max_daily_ml':('required finite positive daily limit in mL','missing or invalid limit rejects the simulation decision','mL'),
  'max_run_s':('required finite positive run limit in seconds','missing or invalid limit rejects the simulation decision','s'),
  'flow_ml_per_min':('required finite positive configured flow in mL/min','missing or invalid flow rejects the simulation decision','mL/min'),
  'min_response_pct':('optional finite percentage between 0 and 100 inclusive','invalid value rejects; absent value uses existing 0.5 default','%VWC'),
 }
 if p=='dose':
  return dict(common,contract_family='simulation_dose_object',representation='mapping',quantity=None,unit=None,applicability='required',
   validation='mapping with six required finite limits and optional min_response_pct, validated by _validate_dose_config',missing_behavior='missing/non-mapping/incomplete or invalid fields produce insufficient_data')
 if p.startswith('dose.') and p[5:] in dose_values:
  validation,missing,unit=dose_values[p[5:]]
  return dict(common,contract_family='simulation_dose_'+p[5:],representation='finite int or float excluding bool',quantity=None,unit=unit,
   applicability='optional' if p.endswith('min_response_pct') else 'required',validation=validation,missing_behavior=missing,
   test='tests/test_f02_b3_2_s3_r3.py::test_independent_dose_contract_oracle')
 state_values={
  'daily_used_ml':('finite nonnegative number, default zero','invalid produces state_invalid; omitted uses zero','mL'),
  'cycle_used_ml':('finite nonnegative number, default zero','invalid produces state_invalid; omitted uses zero','mL'),
  'irrigating':('boolean, default false','invalid produces state_invalid; omitted uses false',None),
  'last_dose_time':('when supplied, aware datetime no later than now','invalid produces state_invalid; None means no prior dose',None),
  'last_dose_ml':('when last_dose_time is supplied, finite positive number','missing/invalid with prior dose produces state_invalid; not required without prior dose','mL'),
  'prev_moisture_vwc_pct':('when last_dose_time is supplied and wait passed, finite number 0..100','missing/invalid after prior dose produces state_invalid; not required without prior dose','%VWC'),
  'cycle_active':('boolean; checked before hysteresis','omitted defaults false; invalid returns state_invalid; caller declaration is not authoritative persisted state',None),
 }
 if p=='state':
  return dict(common,contract_family='simulation_state_object',representation='mapping',quantity=None,unit=None,applicability='required',
   validation='mapping validated by _state_valid; directly supplied simulation state is a claim',missing_behavior='non-mapping produces state_invalid; defaults exist for selected missing fields')
 if p.startswith('state.') and p[6:] in state_values:
  validation,missing,unit=state_values[p[6:]]
  return dict(common,contract_family='simulation_state_'+p[6:],representation='state value as specified',quantity=None,unit=unit,
   applicability='conditional on direct simulation state and prior-dose status',validation=validation,missing_behavior=missing)
 misc={
  'crop':('crop_selector','string',None,'required','crop must be enabled for requested environment in profile','unknown crop returns insufficient_data'),
  'stage':('stage_selector','string',None,'required','nonempty stage; checked against configured environment stages where available','missing or unmatched configured stage returns insufficient_data'),
  'medium':('medium_selector','string',None,'required','nonempty medium; checked against allowed_media when declared and selected simulation profile','missing or incompatible medium returns insufficient_data'),
  'method':('method_selector','string',None,'required keyword','nonempty method selects simulation profile and must match moisture Reading method','missing or incompatible method returns insufficient_data or blocked_sensor'),
  'now':('reference_time','aware datetime',None,'optional','defaults to UTC now; supplied value must be timezone-aware datetime','invalid or naive time returns insufficient_data'),
  'profile_file':('crop_profile_file','path',None,'optional','passed to existing crop profile loader; no new profile authority','absent uses existing profile path; loader failures are not successful decisions'),
  'max_age_s':('moisture_freshness','number of seconds','s','optional','finite nonnegative age limit required; None cannot disable freshness','invalid or None limit causes blocked_sensor; omitted uses existing default'),
  'tank_max_age_s':('tank_freshness','number of seconds','s','optional','finite nonnegative age limit required; legacy Reading uses check_reading and structured source uses resolver','omitted uses existing default; invalid or None freshness blocks tank'),
  'tank_unit':('tank_unit','string',None,'conditional','legacy tank mode requires explicit percent unit','missing or non-percent blocks legacy tank; not required for structured source'),
  'low_tank_pct':('low_tank_threshold','number of percent','%','optional','legacy tank comparison requires finite numeric 0 inclusive to 100 exclusive; structured resolver uses its own threshold rules','invalid blocks or returns insufficient_data; default is 5'),
  'actual_flow_ml':('delivered_volume_feedback','nonnegative finite number','mL','conditional after prior dose','_flow_feedback_check compares reported volume against last dose and tolerance','missing allowed unless feedback required; invalid or out of tolerance gives flow_fault'),
  'flow_tolerance_pct':('flow_tolerance','finite percentage','%','conditional on feedback','_flow_feedback_check accepts 0..100 inclusive','default 15; invalid value faults when feedback checked'),
  'require_flow_feedback':('feedback_requirement','boolean',None,'optional','boolean required; used in conditional after prior dose','default false; invalid value returns insufficient_data; true with absent feedback gives flow_fault'),
  'simulation_profiles':('simulation_profiles','nonempty mapping',None,'required','direct selected profile must match medium/method, percent unit and ordered finite thresholds','missing/empty raises Rule4SimulationError; no matching or invalid threshold returns insufficient_data'),
  'environment':('environment_selector','profile environment name',None,'optional','crop and medium are selected against requested environment profile; stage checked where available','default greenhouse; unsupported crop/environment returns insufficient_data'),
 }
 if p in misc:
  family,representation,unit,applicability,validation,missing=misc[p]
  return dict(common,contract_family='simulation_'+family,representation=representation,quantity='water_volume' if p=='actual_flow_ml' else None,
   unit=unit,applicability=applicability,validation=validation,missing_behavior=missing)
 return None

def _greenhouse_irrigation_family(path):
 prefix=r'args\[0\].'
 p=path.replace(r'\.', '.')
 if not p.startswith(prefix):return None
 p=p[len(prefix):]
 common=dict(source_method_profile_time_quality_scope='caller-declared request context; no physical verification, persistence or calibration established',
  authority_restriction='direct greenhouse adapter is an advisory decision layer, not authoritative delivery or physical actuation',
  test='tests/test_f02_b3_2_s3_r5.py::test_greenhouse_contract_oracle; tests/test_f02_b3_2_s3_rule4.py')
 d01_shared='; tests/test_f02_b3_2_s3_r20_d01.py::test_d01_independent_greenhouse_water_and_state_contract_oracle; tests/test_f02_b3_2_s3_r20_d01.py::test_d01_all_typed_evidence_rejected_at_water_and_state_paths'
 d01_water='; tests/test_f02_b3_2_s3_r20_d01.py::test_d01_actual_water_level_defaults_domain_and_rule4_intersection'
 d01_state='; tests/test_f02_b3_2_s3_r20_d01.py::test_d01_actual_last_dose_state_wait_response_and_invalid_intersections'
 if p.startswith('readings.'):
  rest=p[len('readings.'):].split('.')
  if rest[0] not in ('soil_moisture','water_level') or len(rest)>2:return None
  kind='soil_vwc' if rest[0]=='soil_moisture' else 'continuous_water_level'
  unit='%VWC' if rest[0]=='soil_moisture' else '%'
  field=rest[1] if len(rest)==2 else 'reading'
  data={
   'reading':('reading','object or Reading','optional input; required for applicable irrigation gate','finite numeric value and nonempty unit via _reading/check_reading; selected rule imposes additional unit/method/age checks','missing reading remains None; invalid supplied reading raises ValueError',kind,unit),
   'value':('value','finite int or float excluding bool','required if reading supplied','finite numeric value by _validate_sensor_reading; Rule4 may apply stricter range','missing or invalid value raises ValueError',kind,unit),
   'unit':('unit','nonempty string','required if reading supplied','nonempty unit by check_reading; Rule4 checks VWC-compatible or percent unit','missing or empty unit raises ValueError; incompatible rule unit blocks',None,None),
   'timestamp':('timestamp','aware datetime or ISO timestamp','optional at adapter boundary','supplied timestamp must be aware and no more than five seconds in future; Rule4 checks freshness','missing allowed in adapter; Rule4 can block missing or stale time',None,None),
   'method':('method','declared method','optional at adapter boundary','forwarded to Reading; Rule4 compares moisture method with selected context','missing allowed in adapter; mismatched moisture method blocks Rule4',None,None),
   'quality':('quality','quality string or None','optional, defaults ok','check_reading accepts None, ok or good','missing defaults ok; unacceptable quality raises ValueError',None,None),
   'source':('source','declared source','optional, defaults sensor','forwarded as declared source without authentication','missing defaults sensor; no physical provenance is established',None,None),
  }
  if rest[0]=='water_level':
   data['method']=('method','declared method','optional at adapter boundary','forwarded to Reading; legacy tank check does not compare water-level method','missing or mismatched water-level method is accepted; moisture method gate applies only to soil_moisture',None,None)
  if field not in data:return None
  family,rep,app,val,miss,quantity,unit=data[field]
  test=common['test']+(d01_shared+d01_water if rest[0]=='water_level' else '')
  return dict(common,contract_family='greenhouse_reading_'+rest[0]+'_'+family,representation=rep,quantity=quantity,unit=unit,applicability=app,validation=val,missing_behavior=miss,test=test)
 if p in ('context.medium','context.moisture_method'):
  name=p.split('.')[-1]
  return dict(common,contract_family='greenhouse_irrigation_context_'+name,representation='string context',quantity=None,unit=None,
   applicability='conditional on Rule4 execution',validation='forwarded to registered Rule4 profile and method gates',missing_behavior='absent or incompatible context yields Rule4 insufficiency if evaluated')
 if p=='config.irrigation':
  return dict(common,contract_family='greenhouse_irrigation_config',representation='mapping or None',quantity=None,unit=None,applicability='optional',
   validation='None skips Rule4; non-None must be a mapping',missing_behavior='missing skips Rule4; non-object raises ValueError')
 prefix='config.irrigation.'
 if not p.startswith(prefix):return None
 p=p[len(prefix):]
 if p in ('dose','state'):
  return dict(common,contract_family='greenhouse_'+p+'_object',representation='mapping or None',quantity=None,unit=None,applicability='conditional on irrigation configuration',
   validation='adapter _require_object accepts None as empty mapping; registered Rule4 applies its own '+p+' checks when reached',missing_behavior='missing becomes empty mapping; invalid non-object raises ValueError')
 if p.startswith(('dose.','state.')):
  sim=_sim_irrigation_family(p)
  if sim is None:return None
  sim=dict(sim);sim['contract_family']='greenhouse_'+p.replace('.','_')
  sim['source_method_profile_time_quality_scope']=common['source_method_profile_time_quality_scope']
  sim['authority_restriction']=common['authority_restriction']
  sim['test']=common['test']
  sim['validation']='if registered Rule4 reaches this field: '+sim['validation']
  sim['missing_behavior']='after adapter defaults, if Rule4 reaches field: '+sim['missing_behavior']
  if p=='state.last_dose_time':
   sim['representation']='nullable/omittable aware datetime or ISO-8601 timestamp with offset'
   sim['applicability']='conditional on a prior-dose state in an applicable Rule4 request'
   sim['validation']='adapter accepts an aware datetime or parses an ISO-8601 timestamp with timezone when supplied; Rule4 requires the parsed time to be no later than now'
   sim['missing_behavior']='omitted or None means no prior dose; malformed/naive input raises ValueError; future aware time yields state_invalid'
   sim['test']=common['test']+d01_shared+d01_state
  return sim
 fields={
  'tank_unit':('tank_unit','string',None,'conditional','forwarded to Rule4; legacy tank gate requires explicit percent','missing or incompatible unit blocks legacy tank if gate reached'),
  'low_tank_pct':('low_tank_threshold','number','%','optional','forwarded to Rule4; legacy comparison requires finite 0 inclusive to 100 exclusive','default 5; invalid threshold prevents decision if gate reached'),
  'flow_tolerance_pct':('flow_tolerance','number','%','conditional after prior dose','forwarded to Rule4 feedback check, which accepts finite 0..100 inclusive','default 15; invalid tolerance faults when feedback checked'),
  'require_flow_feedback':('feedback_requirement','boolean-like flag',None,'optional','forwarded to Rule4; considered after previous dose','default false; absent feedback faults when required and feedback check reached'),
  'actual_flow_ml':('delivered_volume_feedback','number','mL','conditional after prior dose','forwarded to Rule4 as reported volume feedback, not measured flow rate','missing permitted unless feedback is required; invalid feedback faults when checked'),
 }
 if p in fields:
  family,representation,unit,applicability,val,miss=fields[p]
  return dict(common,contract_family='greenhouse_'+family,representation=representation,quantity='water_volume' if p=='actual_flow_ml' else None,
   unit=unit,applicability=applicability,validation=val,missing_behavior=miss)
 return None

def _workflow_irrigation_family(path):
 # WorkflowRequest validation precedes the evaluate-only boundary in the
 # supported HTTP workflow. Neither client state nor declared feedback is
 # persisted or promoted into a trusted confirmed-dose event by this path.
 p=path.replace(r'\.', '.')
 prefix=r'args\[0\].'
 if not p.startswith(prefix):return None
 p=p[len(prefix):]
 shared=dict(source_method_profile_time_quality_scope='caller declaration; not authenticated calibration, physical source, or confirmed delivery; scope resolved against WorkflowRequest',
  authority_restriction='evaluate-only; no pump command, lifecycle transition, reservation, event or accounting write',
  test='tests/test_f02_b3_2_s3_r6.py::test_workflow_family_oracle; tests/test_m3_d_safety_contracts.py::test_workflow_evaluate_uses_policy_wait_s_not_caller_value')
 if p.startswith('water_source'):
  item=_water_family(p)
  if item is None:return None
  item=dict(item);item.update(source_method_profile_time_quality_scope=shared['source_method_profile_time_quality_scope'],authority_restriction=shared['authority_restriction'],test=shared['test'])
  item['applicability']='structured branch used by simulation after request schema checks; legacy production Rule4 receives no structured source directly'
  item['validation']='WorkflowRequest checks exclusive source shape; when simulation reaches resolver: '+item['validation']
  item['missing_behavior']='request permits legacy water_level instead; if selected simulation branch is evaluated: '+item['missing_behavior']
  return item
 roots={'moisture(?:.value)?':('soil_moisture','soil_vwc','%VWC','required moisture object with numeric value','missing/non-object/non-numeric yields insufficient_data; later Rule4 rejects bool, nonfinite, stale or incompatible input'),
  'water_level(?:.value)?':('water_level','continuous_water_level','%','conditional legacy reading object with numeric value when no structured source','missing/non-object/non-numeric yields insufficient_data without structured source; incompatible input blocks tank gate')}
 if p in roots:
  family,quantity,unit,validation,missing=roots[p]
  return dict(shared,contract_family='workflow_'+family+'_reading',representation='mapping with value; guard also traverses typed Reading before workflow validation',quantity=quantity,unit=unit,applicability='required for moisture; legacy water level conditional on absent structured water source',validation=validation,missing_behavior=missing)
 if p.startswith(('moisture.','water_level.')):
  root,field=p.split('.',1)
  attrs={
   'unit':('unit string','raw unit or empty string; Rule4 requires compatible VWC or percent', 'omitted/false unit becomes empty; incompatible unit blocks Rule4'),
   'timestamp':('aware ISO string or datetime','parsed ISO timestamp if string; supplied datetime must have tzinfo; Rule4 enforces valid aware, fresh and nonfuture time','None remains absent; malformed/naive raises input error; absent or stale blocks relevant Rule4 gate'),
   'method':('method declaration','forwarded to Reading; Rule4 compares soil moisture method to selected context', 'missing defaults None; mismatch blocks moisture gate; tank method not checked'),
   'quality':('quality declaration','forwarded to Reading; Rule4 check_reading accepts None, ok or good','missing defaults ok; unacceptable quality blocks relevant gate'),
   'source':('source declaration','forwarded to Reading; not verified or authenticated','missing defaults sensor; no physical provenance established')}
  if field not in attrs:return None
  rep,val,miss=attrs[field]
  return dict(shared,contract_family='workflow_reading_'+field,representation=rep,quantity=None,unit=None,applicability='when '+root+' reading is used',validation=val,missing_behavior=miss)
 if p=='dose':
  return dict(shared,contract_family='workflow_dose_object',representation='nonempty mapping',quantity=None,unit=None,applicability='required decision input',validation='nonempty mapping required; Rule4 validates effective dose after applicable server policy override',missing_behavior='missing, empty or non-object yields insufficient_data')
 if p.startswith('dose.'):
  name=p[5:]; base=_sim_irrigation_family(p)
  if base is None:return None
  base=dict(base);base.update(source_method_profile_time_quality_scope=shared['source_method_profile_time_quality_scope'],authority_restriction=shared['authority_restriction'],test=shared['test'],contract_family='workflow_dose_'+name)
  if name=='dose_ml':
   base['validation']='caller dose amount is passed to Rule4 and must be finite positive when evaluated; simulation policy initialization also validates it'
   base['missing_behavior']='missing/invalid caller dose prevents a valid evaluated decision'
   base['test']=shared['test']+'; tests/test_f02_b3_2_s3_r19_c01.py::test_c01_exact_family_metadata_and_bidirectional_actual_bindings; tests/test_f02_b3_2_s3_r19_c01.py::test_c01_exact_contract_oracle_rejects_metadata_mutations; tests/test_f02_b3_2_s3_r19_c01.py::test_c01_wrong_static_binding_is_detected_by_oracle; tests/test_f02_b3_2_s3_r19_c01.py::test_c01_all_typed_carriers_reject_at_exact_actual_workflow_path; tests/test_f02_b3_2_s3_r19_c01.py::test_c01_valid_dose_ml_controls_actual_evaluate_only_output; tests/test_f02_b3_2_s3_r19_c01.py::test_c01_missing_or_invalid_dose_ml_cannot_yield_valid_decision'
  elif name in ('wait_s','min_response_pct'):
   base['validation']='simulation uses server-governed default or policy, treating caller value as numeric conflict claim; production Rule4 receives and validates caller dose field'
   base['missing_behavior']='simulation permits omitted claim but nonnumeric claim raises input error; production Rule4 handles missing or invalid dose field'
  else:
   base['validation']='simulation uses effective server policy or first-operation validated dose; persisted-policy conflict comparison treats caller value as numeric claim; production Rule4 validates caller dose field'
   base['missing_behavior']='first-operation policy initialization and production Rule4 require valid field; persisted-policy caller claim may be omitted, nonnumeric claim raises input error'
  return base
 if p=='state':
  return dict(shared,contract_family='workflow_state_claim',representation='mapping or None',quantity=None,unit=None,applicability='optional untrusted client claim',validation='supplied state must be mapping; last_dose_time must parse as timezone-aware when present',missing_behavior='absent claim allowed; non-object raises input error; invalid time returns insufficient_data; never replaces stored state')
 if p.startswith('state.'):
  name=p[6:]; base=_sim_irrigation_family(p)
  if base is None:return None
  unit=base['unit'];quantity=None
  if name in ('daily_used_ml','cycle_used_ml'):val='compared via float with persisted or simulated authoritative usage; conversion failure becomes ignored conflict';miss='missing comparison value defaults zero; never reduces authoritative usage'
  elif name=='last_dose_time':val='if present parse ISO timestamp or datetime with non-None timezone offset; compare with persisted state';miss='absent allowed; malformed or naive time returns insufficient_data'
  else:val='carried in client claim only; not applied to authoritative decision state or independently validated here';miss='absent allowed; never used to bootstrap or reset persisted accounting'
  return dict(shared,contract_family='workflow_state_claim_'+name,representation='untrusted claim value',quantity=quantity,unit=unit,applicability='optional state claim',validation=val,missing_behavior=miss)
 misc={
  'medium':('medium','nonblank string',None,'required','profile-selected medium forwarded to actual Rule4','missing/blank produces insufficient_data; incompatible profile prevents decision'),
  'moisture_method':('moisture_method','nonblank string',None,'required','selected method forwarded to Rule4 for comparison against moisture reading','missing/blank produces insufficient_data; mismatch blocks sensor'),
  'farm':('scope_farm','optional nonblank string',None,'optional','request-level scope resolves with block scope and rejects mismatch; passed to store and policy lookup','absent may inherit request scope or remain unscoped; blank/non-string rejected by WorkflowRequest'),
  'plot':('scope_plot','optional nonblank string',None,'optional','request-level scope resolves with block scope and rejects mismatch; passed to store and policy lookup','absent may inherit request scope or remain unscoped; blank/non-string rejected by WorkflowRequest'),
  'tank_unit':('tank_unit','string',None,'conditional','forwarded to Rule4 for legacy tank; selected unit must be percent','omitted defaults percent; incompatible unit blocks legacy tank'),
  'low_tank_pct':('low_tank_claim','numeric claim','%','optional','simulation uses effective server policy and compares numeric claim; production passes converted caller threshold to registered Rule4','omitted uses server default; nonnumeric supplied claim raises input error when compared or used'),
  'tank_max_age_s':('tank_freshness_claim','numeric claim','s','optional','simulation uses effective server policy and compares supplied claim; production call does not pass this value','omitted allowed; nonnumeric simulation claim raises input error'),
  'actual_flow_ml':('delivered_volume_claim','finite nonnegative volume','mL','conditional after prior dose','forwarded as volume feedback to Rule4; never a measured flow rate or confirmed accounting','absent allowed unless feedback required; invalid or out-of-tolerance value faults if feedback checked'),
  'require_flow_feedback':('feedback_requirement','boolean or None',None,'optional','literal boolean validated before forwarding; feedback check matters after prior dose','omitted or None defaults false; invalid claim rejected; absent volume faults when required'),
  'simulation':('simulation_opt_in','literal boolean or None',None,'optional','WorkflowRequest requires both simulation and simulation_confirmed true for simulation; direct internal block uses bool coercion','absent/None treated as not requested; nonboolean or inconsistent opt-in rejected by WorkflowRequest'),
  'simulation_confirmed':('simulation_confirmation','literal boolean or None',None,'conditional for simulation','WorkflowRequest enforces consistent literal double opt-in; _independent_rule4 relies on that request validation','absent/None allowed only without simulation true; mismatched flags rejected by WorkflowRequest'),
 }
 if p in misc:
  family,rep,unit,app,val,miss=misc[p]
  test=shared['test']
  if p=='require_flow_feedback':
   test += '; tests/test_f02_b3_2_s3_r19_c01.py::test_c01_exact_family_metadata_and_bidirectional_actual_bindings; tests/test_f02_b3_2_s3_r19_c01.py::test_c01_exact_contract_oracle_rejects_metadata_mutations; tests/test_f02_b3_2_s3_r19_c01.py::test_c01_competing_static_binding_is_rejected_by_actual_resolver; tests/test_f02_b3_2_s3_r19_c01.py::test_c01_all_typed_carriers_reject_at_exact_actual_workflow_path; tests/test_f02_b3_2_s3_r19_c01.py::test_c01_invalid_raw_feedback_flag_is_rejected_before_storage; tests/test_f02_b3_2_s3_r19_c01.py::test_c01_feedback_default_and_actual_previous_dose_dependencies'
  return dict(shared,contract_family='workflow_'+family,representation=rep,quantity='water_volume' if p=='actual_flow_ml' else None,unit=unit,applicability=app,validation=val,missing_behavior=miss,test=test)
 return None

def _pump_create_family(path):
 p=path.replace(r'\.', '.')
 shared=dict(source_method_profile_time_quality_scope='caller declaration, not authenticated physical calibration or delivery; resource scope normalized by pump service',
  authority_restriction='software-only lifecycle; authorization is recomputed and constrained by server policy and simulated ledger, never physical actuation',
  test='tests/test_f02_b3_2_s3_r6.py::test_pump_create_family_oracle; tests/test_m3_d_pump_simulation.py')
 if p.startswith('irrigation.water_source'):
  item=_water_family(p[len('irrigation.'):])
  if item is None:return None
  item=dict(item);item.update(source_method_profile_time_quality_scope=shared['source_method_profile_time_quality_scope'],authority_restriction=shared['authority_restriction'],test=shared['test'])
  item['applicability']='conditional structured source supplied to server recomputation; source identity binds simulated operation'
  item['validation']='when structured source reaches the resolver: '+item['validation']
  item['missing_behavior']='legacy water_level may be supplied instead; resolver branch: '+item['missing_behavior']
  return item
 if p.startswith('irrigation.'):
  short=p[len('irrigation.'):]
  item=_workflow_irrigation_family(r'args\[0\].'+short)
  if item is None:return None
  item=dict(item);item.update(source_method_profile_time_quality_scope=shared['source_method_profile_time_quality_scope'],authority_restriction=shared['authority_restriction'],test=shared['test'])
  if short in ('moisture(?:.value)?','water_level(?:.value)?'):
   item['contract_family']='pump_create_'+('moisture' if short.startswith('moisture') else 'water_level')+'_reading'
   item['representation']='mapping with numeric nonboolean value and timezone-aware timestamp'
   item['validation']='server _reading_from_block checks object, nonboolean numeric value and aware timestamp; Rule4 checks finite value, compatible unit, freshness and quality'
   item['missing_behavior']='missing/invalid moisture rejects; absent legacy water level allowed only with structured source; invalid supplied reading rejects'
  elif short.startswith(('moisture.','water_level.')):
   field=short.rsplit('.',1)[-1];item['contract_family']='pump_create_reading_'+field
   attrs={'unit':('declared unit, forwarded; selected Rule4 requires VWC-compatible or percent unit','missing/false becomes empty; incompatible unit blocks Rule4'),
    'timestamp':('aware ISO timestamp or datetime required by _reading_from_block; Rule4 checks freshness and future time','missing, malformed or naive timestamp rejects creation'),
    'method':('forwarded method; Rule4 matches moisture against selected method','missing/mismatched moisture method blocks Rule4; tank method not checked'),
    'quality':('forwarded quality; Rule4 accepts None, ok or good','missing or None becomes ok; unacceptable quality blocks Rule4'),
    'source':('declared source forwarded to Reading, not authenticated','omitted defaults sensor; no physical provenance established')}
   item['validation'],item['missing_behavior']=attrs[field]
  elif short=='dose':
   item.update(contract_family='pump_create_dose_object',validation='nonempty mapping required; server resolves policy, overrides safety and operational constraints before simulation decision',missing_behavior='missing, empty or non-object rejects recomputation; missing persisted policy with existing history fails closed')
  elif short.startswith('dose.'):
   name=short[5:];item['contract_family']='pump_create_dose_'+name
   if name=='dose_ml':item['validation']='Rule4 validates caller dose amount as finite positive before server recomputed result bounds authorization';item['missing_behavior']='missing or invalid dose rejects recomputation'
   elif name in ('max_daily_ml','max_cycle_ml','max_run_s','flow_ml_per_min'):
    item['validation']='first operation requires finite positive operational limit; persisted policy supersedes caller value; active cycle budget cannot widen'
    item['missing_behavior']='missing or invalid first-operation limit rejects; persisted valid policy supplies effective limit'
    if name=='max_run_s':
     item['test'] += '; tests/test_f02_b3_2_s3_r21_d02.py::test_d02_independent_actual_create_limit_oracle; tests/test_f02_b3_2_s3_r21_d02.py::test_d02_contract_oracle_rejects_row_alias_and_semantic_mutations; tests/test_f02_b3_2_s3_r21_d02.py::test_d02_audit_gate_requires_exact_nodes_and_non_skipped_cases; tests/test_f02_b3_2_s3_r21_d02.py::test_d02_actual_first_operation_limit_bounds_reservation; tests/test_f02_b3_2_s3_r21_d02.py::test_d02_existing_policy_overrides_absent_or_conflicting_caller_limit; tests/test_f02_b3_2_s3_r21_d02.py::test_d02_missing_or_invalid_first_operation_limit_fails_closed_without_writes; tests/test_f02_b3_2_s3_r21_d02.py::test_d02_all_typed_evidence_rejected_at_actual_create_limit'
   else:
    item['validation']='caller value is overwritten with effective server policy or documented first-operation safety default before Rule4'
    item['missing_behavior']='absent caller value allowed; malformed persisted policy fails closed'
  elif short=='state' or short.startswith('state.'):
   name=short[6:] if short.startswith('state.') else ''
   item.update(contract_family='pump_create_state_claim'+('_'+name if name else ''),representation='untrusted caller claim',validation='client state is ignored for decision; simulated-ledger projection is authoritative and caller fields are not independently validated',missing_behavior='absent allowed; claim cannot bootstrap or reset the ledger')
  elif short=='actual_flow_ml':item['contract_family']='pump_create_delivered_volume_claim'
  elif short in ('medium','moisture_method'):
   item['contract_family']='pump_create_'+short
   item['validation']='nonblank string required; server recomputation uses it to select profile and check the moisture reading'
   item['missing_behavior']='missing or blank rejects creation; incompatible profile or method prevents positive decision'
  else:item['contract_family']='pump_create_'+short
  return item
 roots={
  'event_id':('event_id','nonblank string',None,'required','stripped event identity; canonical intent identifies replay','missing/blank rejects; conflicting replay rejects; identical replay returns duplicate'),
  'farm':('farm_scope','optional nonblank string',None,'required keyword, may be None','resource_key validates supplied scope before trim/lower normalization','None creates absent scope; blank or non-string rejects before persistence'),
  'plot':('plot_scope','optional nonblank string',None,'required keyword, may be None','resource_key validates supplied scope before trim/lower normalization','None creates absent scope; blank or non-string rejects before persistence'),
  'crop':('crop','nonblank string',None,'required','stripped and used to select simulation profile and canonical intent','missing/blank rejects; disabled or unsupported crop prevents positive decision'),
  'stage':('stage','nonblank string',None,'required','stripped and used to select stage/profile and canonical intent','missing/blank rejects; inapplicable stage prevents positive decision'),
  'environment':('environment','literal string',None,'required','exact open_field or greenhouse','missing/other value rejects before transaction'),
  'simulation':('simulation','literal boolean',None,'required true for mutation','must be literal True alongside simulation_confirmed','absent or any non-True rejects before transaction'),
  'simulation_confirmed':('simulation_confirmed','literal boolean',None,'required true for mutation','must be literal True alongside simulation','absent or any non-True rejects before transaction'),
  'now':('time','aware datetime or ISO string',None,'optional','_now parses aware datetime/ISO for trusted event ordering','None uses server UTC; malformed/naive rejects before transaction'),
  'payload':('payload','optional metadata payload',None,'optional','stored as payload or empty mapping; excluded from canonical create fingerprint and never decision authority; record serialization requires JSON-compatible values','absent/false becomes empty mapping; metadata cannot change authorization or replay identity'),
  'irrigation':('irrigation','nonempty mapping',None,'required','server recomputes from actual decision inputs, policy and ledger','missing/empty/nonmapping rejects; no caller decision is directly authorized'),
 }
 if p in roots:
  family,rep,unit,app,val,miss=roots[p]
  return dict(shared,contract_family='pump_create_'+family,representation=rep,quantity=None,unit=unit,applicability=app,validation=val,missing_behavior=miss)
 return None

def _pump_transition_family(path):
 p=path.replace(r'\.', '.')
 common=dict(source_method_profile_time_quality_scope='declared simulation event context and scope; synthetic or unverified provenance is not physical calibration',
  authority_restriction='software-only pump lifecycle; simulated confirmation is not a trusted physical confirmed-dose event',
  test='tests/test_f02_b3_2_s3_r6.py::test_pump_transition_family_oracle; tests/test_m3_d_pump_simulation.py')
 if p.startswith('evidence.water_source'):
  item=_water_family(p[len('evidence.'):])
  if item is None:return None
  item=dict(item);item.update(source_method_profile_time_quality_scope=common['source_method_profile_time_quality_scope'],authority_restriction=common['authority_restriction'],test=common['test'])
  item['applicability']='start when authorized source is structured; optional stop/fail observation; not a confirm-delivery field'
  item['validation']='start requires matching authorized source identity and available fresh source under persisted policy; stop or fail may record source fault; resolver: '+item['validation']
  item['missing_behavior']='start rejects missing/invalid structured source when required; stop/fail apply their distinct optional evidence handling; resolver: '+item['missing_behavior']
  return item
 legacy={
  'water_level':('legacy_level','mapping',None,None,'fresh legacy source required at start for legacy authorization; optional at stop','_legacy_level_ok checks value/unit/quality/time against persisted policy','missing/invalid start evidence rejects; adverse supplied stop evidence may fail operation'),
  'water_level.value':('legacy_level_value','finite number excluding bool','%', 'continuous_water_level','required for valid legacy start or supplied stop observation','0..100 inclusive and strictly above persisted low threshold','missing, invalid or low value makes legacy evidence unavailable'),
  'water_level.unit':('legacy_level_unit','percent string',None,None,'when legacy level is used','percent unit, stripped and case normalized','omitted defaults percent; other unit makes legacy evidence unavailable'),
  'water_level.quality':('legacy_level_quality','quality string',None,None,'required for valid legacy evidence','explicit ok or healthy after stripping and lowercasing','missing or unacceptable quality makes legacy evidence unavailable'),
  'water_level.timestamp':('legacy_level_timestamp','aware datetime or ISO timestamp',None,None,'required for valid legacy evidence','aware time within server policy age and at most 60 seconds in future','missing, invalid, stale or too-future time makes legacy evidence unavailable'),
  'water_level.source':('legacy_level_source','caller declaration',None,None,'optional metadata in evidence object','not checked by _legacy_level_ok and not authenticated','absent allowed; no source provenance established'),
 }
 evidence={
  'delivered_ml':('delivered_volume','finite positive numeric excluding bool','mL','water_volume','required on confirm','positive finite volume compared with immutable authorization, reservation and policy hard caps','missing/invalid rejects; excess or inconsistent delivery faults rather than physical confirmation'),
  'flow_ml_per_min':('flow_rate','finite positive numeric excluding bool','mL/min','water_flow_rate','required on confirm','positive finite reported rate checked against recorded duration and delivered volume under policy tolerance','missing/invalid rejects; inconsistent or unresolvable rate faults or gives insufficient evidence'),
  'quality':('confirm_quality','string',None,None,'required on confirm','explicit ok after stripping and lowercasing','missing or other value rejects confirmation'),
  'timestamp':('confirm_timestamp','aware datetime or ISO timestamp',None,None,'required on confirm','must be no earlier than one second before latest event and no later than configured future grace','missing, invalid, naive, too old or future rejects confirmation'),
  'calibration_provenance':('confirm_provenance','string',None,None,'required on confirm','synthetic_fixture or unverified; synthetic_fixture requires synthetic literal true','missing, blank or other provenance rejects; no physical calibration established'),
  'synthetic':('confirm_synthetic','literal boolean',None,None,'required true for synthetic_fixture provenance','synthetic_fixture requires literal true; unverified does not require this flag','missing or non-true with synthetic_fixture rejects confirmation'),
  'execution_duration_s':('confirm_duration','finite nonnegative numeric excluding bool','s',None,'optional on confirm','when supplied compare to recorded start-stop duration within ten percent; recorded duration and authorized runtime govern decision','missing allowed; invalid or inconsistent duration rejects; insufficient recorded duration cannot confirm'),
  'reason':('event_reason','nonblank string',None,None,'required fail; optional cancel','fail requires stripped nonblank reason; cancel uses supplied stripped reason or default','missing/invalid fail reason rejects; cancel defaults cancelled'),
 }
 if p.startswith('evidence.'):
  key=p[len('evidence.'):]; spec=legacy.get(key) or evidence.get(key)
  if spec is None:return None
  family,rep,unit,quantity,app,val,miss=spec
  item=dict(common,contract_family='pump_transition_'+family,representation=rep,quantity=quantity,unit=unit,applicability=app,validation=val,missing_behavior=miss)
  if key=='delivered_ml':
   item['test'] += '; tests/test_f02_b3_2_s3_r22_d03.py::test_d03_independent_actual_confirm_volume_contract_oracle; tests/test_f02_b3_2_s3_r22_d03.py::test_d03_audit_gate_requires_exact_nodes_and_non_skipped_cases; tests/test_f02_b3_2_s3_r22_d03.py::test_d03_contract_oracle_rejects_mapping_semantics_and_manifest_mutations; tests/test_f02_b3_2_s3_r22_d03.py::test_d03_actual_valid_delivery_confirms_and_persists_original_evidence; tests/test_f02_b3_2_s3_r22_d03.py::test_d03_missing_or_invalid_delivery_rejects_without_mutation; tests/test_f02_b3_2_s3_r22_d03.py::test_d03_delivery_scope_version_metadata_and_replay_intersections; tests/test_f02_b3_2_s3_r22_d03.py::test_d03_all_typed_evidence_rejected_at_delivery_path_before_database; tests/test_f02_b3_2_s3_r22_d03.py::test_d03_delivery_on_cancel_is_not_a_confirmed_delivery; tests/test_f02_b3_2_s3_r22_d03.py::test_d03_nonfinite_delivery_http_is_controlled_422; tests/test_f02_b3_2_s3_r22_d03.py::test_d03_delivery_error_normalization_omission_recreates_http_500'
  return item
 roots={
  'operation_id':('operation_id','nonblank string','required','operation must exist; stored authorization and scoped resource must match','missing/blank/unknown rejects'),
  'event_type':('event_type','literal event name','required','one of acknowledge, start, stop, confirm, fail or cancel; permitted transition depends on current state','missing/unsupported or invalid state transition rejects'),
  'event_id':('event_id','nonblank string','required','stripped event id and canonical intent support idempotent replay','missing/blank or conflicting reuse rejects; identical replay returns duplicate'),
  'expected_version':('expected_version','positive integer excluding bool','required','must equal current version for a new transition','missing/invalid or stale version rejects'),
  'now':('time','aware datetime or ISO timestamp','optional','_now parses aware time; event ordering checked against recorded state','None uses UTC clock; malformed/naive or out-of-order time rejects'),
  'farm':('farm_scope','optional nonblank string','conditional','provided scope validated before normalization and compared to stored resource; scoped operations require both farm and plot','None allowed for absent legacy scope; malformed or mismatched supplied scope rejects'),
  'plot':('plot_scope','optional nonblank string','conditional','provided scope validated before normalization and compared to stored resource; scoped operations require both farm and plot','None allowed for absent legacy scope; malformed or mismatched supplied scope rejects'),
  'simulation':('simulation','literal boolean','required true','literal True alongside simulation_confirmed required for every mutation','missing or non-True rejects before transaction'),
  'simulation_confirmed':('simulation_confirmed','literal boolean','required true','literal True alongside simulation required for every mutation','missing or non-True rejects before transaction'),
  'evidence':('evidence','event-specific mapping or None','conditional','start and confirm require specific evidence; fail requires reason; stop/cancel have distinct optional evidence','missing or incompatible evidence rejects when required; no physical confirmation is inferred'),
 }
 if p in roots:
  family,rep,app,val,miss=roots[p]
  return dict(common,contract_family='pump_transition_'+family,representation=rep,quantity=None,unit=None,applicability=app,validation=val,missing_behavior=miss)
 return None

def _ventilation_family(path):
 # Only the four controller-required climate readings and advisory forecast;
 # other ventilation families remain unresolved until independently examined.
 p=path.replace(r'\.', '.')
 common=dict(source_method_profile_time_quality_scope='Reading metadata is caller-declared simulation context; neither source label nor quality authenticates a physical device or calibration',
  authority_restriction='read-only simulation movement eligibility and forecast warning only; no command or physical safety verification',
  test='tests/test_f02_b3_2_s3_r6.py::test_vent_climate_family_oracle; tests/test_m3_e_vent_controller.py::test_forecast_and_outside_inputs_nonfinite_fail_safe')
 roots={
  'air_t':('indoor_temperature','temperature','°C','indoor', '-10..60 °C'),
  'air_rh':('indoor_humidity','relative_humidity','%RH','indoor','0..100 %RH'),
  'outside_t':('outdoor_temperature','temperature','°C','outdoor','-20..60 °C'),
  'outside_rh':('outdoor_humidity','relative_humidity','%RH','outdoor','0..100 %RH')}
 for root,(family,quantity,unit,where,bounds) in roots.items():
  if p==root+'(?:.value)?':
   age='600' if where=='indoor' else '1800'
   return dict(common,contract_family='vent_'+family+'_reading',representation='rules.common.Reading with finite nonboolean numeric value',quantity=quantity,unit=unit,
    applicability='indoor required for assessment; outdoor conditional on proposed movement',
    validation='controller validates '+bounds+', '+age+' second freshness, exact unit, explicit ok/good quality and allowed declared provenance',
    missing_behavior='missing, invalid, stale or incompatible evidence cannot authorize affected simulation movement')
  if p.startswith(root+'.'):
   field=p[len(root)+1:]
   details={
    'unit':('nonempty exact unit string','must be '+unit+' for this reading','missing or incompatible unit makes reading unavailable'),
    'timestamp':('aware datetime or ISO timestamp','required fresh timestamp; maximum age '+('600' if where=='indoor' else '1800')+' seconds','missing, invalid, future or stale time makes reading unavailable'),
    'method':('declared method','forwarded to Rule3 Reading; controller supplies no methods restriction','missing method is not rejected by the controller reading validator'),
    'quality':('quality string','explicit ok or good for controller eligibility; unlike shared check_reading None is not eligible','missing or other quality makes reading unavailable'),
    'source':('declared source label','normalized source must be synthetic_fixture, user_declaration, provider_estimate or station_observation','missing or unsupported source makes reading unavailable; label does not authenticate a source')}
   if field not in details:return None
   rep,val,miss=details[field]
   return dict(common,contract_family='vent_climate_reading_'+field,representation=rep,quantity=None,unit=None,applicability=where+' reading metadata',validation=val,missing_behavior=miss)
 if p=='weather_safety' or p.startswith('weather_safety.'):
  name=p[len('weather_safety'):].lstrip('.')
  values={
   '':('object','mapping',None,None,'explicit weather safety object required for simulation movement eligibility','missing or invalid object blocks weather eligibility'),
   'provenance':('provenance','literal provenance label',None,None,'explicit synthetic_fixture, user_declaration, provider_estimate or station_observation','missing or invalid provenance blocks weather eligibility'),
   'hazard_state':('hazard_state','literal hazard state',None,None,'explicit clear, adverse or unknown hazard state; only clear is eligible','missing, invalid, adverse or unknown blocks weather eligibility'),
   'quality':('quality','literal quality',None,None,'explicit ok or good quality','missing or invalid quality blocks weather eligibility'),
   'timestamp':('timestamp','aware datetime or ISO timestamp',None,None,'timezone-aware timestamp, not future and no more than 1800 seconds old','missing, invalid, future or stale timestamp blocks weather eligibility'),
   'scope':('scope','mapping',None,None,'explicit farm/plot object matching the normalized request scope','missing, invalid or mismatched scope blocks weather eligibility'),
   'scope.farm':('farm','optional nonblank scope string',None,None,'normalized farm scope must match normalized request farm','omitted or None is allowed only when request farm is unscoped; invalid or mismatched farm blocks weather eligibility'),
   'scope.plot':('plot','optional nonblank scope string',None,None,'normalized plot scope must match normalized request plot','omitted or None is allowed only when request plot is unscoped; invalid or mismatched plot blocks weather eligibility'),
   'wind_speed_m_s':('wind','finite nonnegative number excluding bool','m/s','wind_speed','optional finite numeric diagnostic in [0, 200] m/s','absent allowed; invalid or out-of-range value blocks weather eligibility'),
   'rain_mm':('rain','finite nonnegative number excluding bool','mm','rainfall','optional finite numeric diagnostic in [0, 1000] mm','absent allowed; invalid or out-of-range value blocks weather eligibility')}
  if name not in values:return None
  family,rep,unit,quantity,val,miss=values[name]
  return dict(common,contract_family='vent_weather_'+family,representation=rep,quantity=quantity,unit=unit,
   applicability='required for simulation movement eligibility except optional wind/rain diagnostics',validation=val,missing_behavior=miss,
   source_method_profile_time_quality_scope='explicit caller-declared provenance, quality, timestamp and normalized farm/plot scope; no physical verification',
   authority_restriction='declared simulation safety input; never physical weather verification or actuation authority',
   test='tests/test_f02_b3_2_s3_r6.py::test_vent_weather_family_oracle; tests/test_f02_b3_2_s3_r3.py::test_independent_weather_contract_oracle')
 if p=='reported_state' or p.startswith('reported_state.'):
  suffix=p[len('reported_state'):].lstrip('.')
  # Values are service projection data, not independently authenticated public
  # claims. A no-history projection returns before deeper validation.
  fields={
   '':('object','mapping or None','internal state projection','state/quality validation, confirmed-history, active-command and trust contradiction checks','missing/non-object blocks; missing history marked explicitly and cannot authorize ordinary movement'),
   'reported_state':('state','state literal','required for projection','validate_reported_state accepts open, closed or unknown','missing/invalid blocks; unknown cannot authorize movement'),
   'reported_quality':('quality','quality literal','optional in projection','validate_reported_quality checks quality; unknown and uncertain block ordinary movement','omitted defaults unknown; invalid or untrusted quality blocks movement'),
   'last_transition_at':('transition_time','aware datetime or ISO timestamp','optional if initialization confirmed','validate_timestamp and reject future time; state age supports dwell checks','missing without initialization produces explicit missing-history status'),
   'last_command_attempt_at':('attempt_time','aware datetime or ISO timestamp','optional with history','when reached, validate timestamp and reject future time','missing allowed; malformed or future value blocks projection'),
   'initialization_confirmed':('initialized','boolean or None','optional','when present must be boolean; true supplies explicit initialization history','omitted/None becomes false; false without transition time marks missing history'),
   'awaiting_reconciliation':('reconciliation_flag','boolean or None','optional with history','when reached must be boolean; true denotes pending reconciliation','absent defaults false; malformed value blocks projection'),
   'active_command_stale':('stale_flag','boolean or None','optional with history','when reached must be boolean; true implies pending reconciliation','absent defaults false; malformed value blocks projection'),
   'active_ventilation_reasons':('reasons','list of strings or None','optional with history','when reached each reason must be temperature_cooling or humidity_dehumidification','None allowed; malformed or unsupported list blocks projection'),
   r'active_ventilation_reasons\[\d+\]':('reason_item','string','optional indexed reason','when reached must be temperature_cooling or humidity_dehumidification','unsupported reason blocks projection'),
   'active_command':('command','mapping or None','optional with history','when reached object requires nonblank command_id; presence blocks ordinary movement; status influences trust contradiction','absent allowed; malformed command blocks projection'),
   'active_operations':('operations','list of mappings or None','optional with history','when reached list entries must be mappings; nonempty list blocks ordinary movement and status affects trust','absent becomes empty; malformed list blocks projection'),
   'position_trusted':('trusted','boolean or None','optional with history','when reached boolean claim checked for contradictions with position, history and active operations','absent derives a conservative position distinction; contradictory true claim blocks projection'),
   'last_confirmed_reported_state':('historical','historical position value','optional historical display','_apply_position_distinction retains value as historical, without independent type validation','None falls back to known reported position for historical display only'),
   'legacy_reconciliation_pending':('legacy_pending','truthy value','optional internal interlock','used as boolean condition in legacy reconciliation gates, without separate type validation','absent defaults false; truthy claim may block eligibility'),
  }
  if suffix in fields:
   family,rep,app,val,miss=fields[suffix]
  else:
   import re as _re
   match=_re.fullmatch(r'active_command\.(command_id|event_id|version|status)',suffix)
   listmatch=_re.fullmatch(r'active_operations\\\[\\d\+\\\]\.(command_id|event_id|version|status)',suffix)
   if not match and not listmatch:return None
   field=(match or listmatch).group(1)
   if match and field=='command_id':
    family='command_id';rep='nonblank string';app='when active command supplied and validation reaches it';val='active_command command_id must be a nonblank string';miss='missing or blank command id blocks projection'
   elif field=='status':
    family='operation_status';rep='operation status value';app='when active command or operation supplied';val='status is used by position-trust contradiction checks; not independently validated as a status enum here';miss='missing/unsupported status contradicts trusted-current claim and is not inferred'
   else:
    family='operation_'+field;rep='internal operation metadata';app='when active command or operation supplied';val='metadata is retained in projection or carried in active list; no independent field validation at this controller boundary';miss='missing metadata is not used as authorization proof'
  return dict(common,contract_family='vent_projection_'+family,representation=rep,quantity=None,unit=None,applicability=app,validation=val,missing_behavior=miss,
   source_method_profile_time_quality_scope='internal service projection with scoped state/history; caller assertion is not authenticated current position',
   authority_restriction='read-only controller projection; historical position and trust claims never authorize physical actuation',
   test='tests/test_f02_b3_2_s3_r6.py::test_vent_projection_family_oracle; tests/test_m3_e_vent_controller.py')
 if p=='rule3_result' or p.startswith('rule3_result.'):
  suffix=p[len('rule3_result'):].lstrip('.')
  fields={
   '':('result','rules.common.Result, mapping or None',None,None,'optional internal service assessment','None invokes registered Rule3; supplied Result is converted to dict and minimal payload shape is checked','unavailable, malformed or failed Rule3 assessment blocks decision'),
   'rule':('rule_identity','declared rule identifier',None,None,'optional metadata on internal result','not independently checked by _validate_rule3_payload','missing does not independently block minimal payload validation'),
   'status':('status','status value',None,None,'required in supplied internal result','key must exist; copied to decision without independent enum validation in _validate_rule3_payload','missing key blocks Rule3 payload; presence is not approval'),
   'missing':('missing','iterable metadata',None,None,'optional missing-input diagnostics','converted with list when decision is built; no separate element validation in _validate_rule3_payload','omitted defaults empty list; non-iterable conversion fails assessment'),
   'reasons':('reasons','iterable metadata',None,None,'optional diagnostic reasons','converted with list when decision is built; no separate element validation in _validate_rule3_payload','omitted defaults empty list; non-iterable conversion fails assessment'),
   'references':('references','reference metadata',None,None,'optional result provenance metadata','guard traverses Result references; controller payload validator does not validate references','missing accepted by minimal payload validator; no authenticated scientific provenance implied'),
   'data_sources':('data_sources','source metadata',None,None,'optional result source metadata','guard traverses Result data_sources; controller payload validator does not authenticate sources','missing accepted by minimal payload validator'),
   'details':('details','mapping',None,None,'required internal assessment details','must be mapping with targets and factors mappings','missing or malformed details blocks Rule3 assessment'),
   'details.targets':('targets','mapping',None,None,'required internal assessment targets','must contain temperature and humidity two-element lists; temperature compared with profile targets','missing or malformed targets blocks Rule3 assessment'),
   'details.factors':('factors','mapping',None,None,'required internal assessment factors','must be mapping; copied into decision and read for temperature/humidity demand','missing or malformed factors blocks Rule3 assessment'),
   'details.forecast':('forecast','internal forecast context',None,None,'optional assessment output','copied from Rule3 details without separate controller validation','missing yields None; internal forecast is not physical safety authority'),
   'details.factors.temp':('factor_temp','internal Rule3 factor',None,None,'optional factor within assessment','used as Rule3 temperature demand context; no separate scalar schema imposed by payload validator','missing remains absent from factors; downstream assessment behavior governs'),
   'details.factors.rh':('factor_rh','internal Rule3 factor',None,None,'optional factor within assessment','used as Rule3 humidity demand context; no separate scalar schema imposed by payload validator','missing remains absent from factors; downstream assessment behavior governs'),
   'details.forecast.temp_10m':('forecast_temperature','internal forecast value','°C','temperature','optional assessment output','guard traverses nested value; copied in internal Rule3 forecast without separate controller validation','missing remains absent; not current measured evidence'),
   'details.forecast.rh_10m':('forecast_humidity','internal forecast value','%RH','relative_humidity','optional assessment output','guard traverses nested value; copied in internal Rule3 forecast without separate controller validation','missing remains absent; not current measured evidence'),
  }
  for name in ('missing','reasons','references','data_sources'):
   fields[name+r'\[\d+\]']=(name+'_item','result metadata element',None,None,'optional indexed result metadata','guard traverses list items; no separate element schema imposed by controller payload validation','absent list items are not fabricated')
  for name,unit,quantity in (('t','°C','temperature'),('rh','%RH','relative_humidity')):
   fields['details.targets.'+name+r'(?:\[\d+\])?']=('target_'+name,'two-element list or indexed member',unit,quantity,'required assessment target pair','target must be a two-element list; temperature pair is compared to profile and used for policy','missing or wrong pair shape blocks assessment; malformed elements are not a valid target')
  if suffix not in fields:return None
  family,rep,unit,quantity,app,val,miss=fields[suffix]
  return dict(common,contract_family='vent_rule3_'+family,representation=rep,quantity=quantity,unit=unit,applicability=app,validation=val,missing_behavior=miss,
   source_method_profile_time_quality_scope='internal Rule3 assessment, its diagnostic metadata and profile-derived target context; not authenticated measurements',
   authority_restriction='internal assessment is advisory; controller independently checks measurements, weather, profile and position; no physical actuation',
   test='tests/test_f02_b3_2_s3_r6.py::test_vent_rule3_family_oracle; tests/test_m3_e_vent_controller.py')
 context={
  'crop':('crop','nonblank string','required eligibility context','normalized lowercase and matched to enabled crop greenhouse profile','missing, blank, disabled or absent crop blocks decision'),
  'stage':('stage','profile stage key','required eligibility context','must occur in selected greenhouse air profile with day/night target shape','missing or unconfigured stage blocks decision'),
  'environment':('environment','literal string','optional, default greenhouse','controller eligibility requires exact greenhouse environment','non-greenhouse blocks vent decision; no open-field actuator'),
  'local_dt':('local_time','aware datetime or ISO timestamp','required','parsed and required aware; selects day or night profile targets','missing, malformed or naive local time raises contract/parse error'),
  'reference_now':('reference_time','aware datetime','optional','provided clock must be an aware datetime; used for freshness and projection checks','None uses UTC now; invalid or naive clock raises contract error'),
  'farm':('farm_scope','optional nonblank string','optional','validate_scope strips and lowercases provided string; used for resource and weather scope','None allowed for unscoped request; blank or nonstring raises contract error'),
  'plot':('plot_scope','optional nonblank string','optional','validate_scope strips and lowercases provided string; used for resource and weather scope','None allowed for unscoped request; blank or nonstring raises contract error'),
  'window':('window','optional window identity','optional','validate_window accepts a, b or legacy after normalization','None selects legacy/aggregate context; invalid or blank window raises contract error'),
  'soil_result':('soil_result','internal result or None','optional Rule3 context','forwarded only when controller invokes Rule3; controller does not independently validate soil result structure','absent allowed; delegated assessment determines its effect'),
  'ppfd_log':('ppfd_log','declared log mode','optional','accepted by controller signature but not forwarded in its _rule3_result invocation','omitted defaults 24h; controller does not use supplied mode in its Rule3 call'),
  'profile_data':('profile_data','internal profile mapping or None','optional internal context','used for crop/stage and settings when provided; otherwise profile is loaded; structured typed paths resolved by existing profile grammar','missing loads configured profile; malformed or unavailable profile blocks eligibility; not a public approval'),
  'profile_file':('profile_file','internal path or None','optional internal context','used by profile loader and forwarded to registry Rule3 call; not a public policy override','None uses existing default profile; unavailable or malformed profile blocks assessment'),
 }
 if p in context:
  family,rep,app,val,miss=context[p]
  return dict(common,contract_family='vent_context_'+family,representation=rep,quantity=None,unit=None,applicability=app,validation=val,missing_behavior=miss,
   source_method_profile_time_quality_scope='request eligibility/scope or internal assessment context; selected profiles and registry remain authoritative for their own contracts',
   authority_restriction='read-only simulation controller; context and profiles are not physical approval or actuation',
   test='tests/test_f02_b3_2_s3_r6.py::test_vent_context_family_oracle; tests/test_m3_e_vent_controller.py')
 if p=='co2(?:.value)?':
  return dict(common,contract_family='vent_co2_reading',representation='rules.common.Reading with finite nonboolean numeric value',quantity='co2_concentration',unit='ppm',applicability='optional Rule3 assessment input when controller invokes registry',
   validation='Rule3 check_reading requires ppm, value 0..10000, acceptable quality and timestamp no older than 900 seconds; crop CO2 limits also required',missing_behavior='missing, stale, invalid or unsupported CO2 produces insufficient Rule3 factor; not a vent position proof')
 if p.startswith('co2.'):
  field=p[len('co2.'):]
  attrs={'unit':('unit string','exact ppm unit required by Rule3','missing or incompatible unit produces insufficient CO2 factor'),
   'timestamp':('aware datetime or ISO timestamp','Rule3 requires nonfuture timestamp within 900 seconds','missing, invalid, future or stale time produces insufficient CO2 factor'),
   'method':('method metadata','Rule3 check_reading does not provide a methods restriction','omitted method alone does not fail CO2 reading'),
   'quality':('quality metadata','Rule3 check_reading accepts None, ok or good','other quality produces insufficient CO2 factor'),
   'source':('declared source','forwarded as a data-source label, not authenticated','missing source is not physical provenance')}
  if field not in attrs:return None
  rep,val,miss=attrs[field]
  return dict(common,contract_family='vent_co2_'+field,representation=rep,quantity=None,unit=None,applicability='conditional on CO2 reading and invoked Rule3',validation=val,missing_behavior=miss)
 if p==r'ppfd_series(?:\[\d+\]\[1\])?(?:.value)?':
  return dict(common,contract_family='vent_ppfd_series_reading',representation='series of (aware datetime, Reading) pairs or indexed Reading value',quantity='ppfd',unit='µmol/m²/s',applicability='optional Rule3 light assessment when controller invokes registry',
   validation='Rule3 DLI requires at least two timestamp/Reading pairs, accepted PPFD unit and valid 0..3000 readings; only valid covered intervals contribute',
   missing_behavior='missing or malformed series gives insufficient light; lux is not directly substituted; incomplete coverage is not final light judgment')
 if p.startswith(r'ppfd_series\[\d+\]\[1\].'):
  field=p.rsplit('.',1)[-1]
  attrs={'unit':('PPFD unit string','Rule3 requires one of the accepted PPFD unit spellings, never raw lux','missing/incompatible unit makes DLI unavailable'),
   'timestamp':('Reading timestamp metadata','DLI uses the pair timestamp; check_reading is called without a max-age requirement','Reading timestamp is not independently required for DLI interval validation'),
   'method':('Reading method metadata','check_reading is called without a methods restriction','missing method alone does not reject a DLI interval'),
   'quality':('Reading quality metadata','check_reading accepts None, ok or good for interval endpoints','unacceptable quality rejects the affected interval'),
   'source':('declared source metadata','source may be included in Rule3 data-source labels but is not authenticated','missing source is not physical provenance')}
  if field not in attrs:return None
  rep,val,miss=attrs[field]
  return dict(common,contract_family='vent_ppfd_'+field,representation=rep,quantity=None,unit=None,applicability='indexed Reading metadata in optional PPFD series',validation=val,missing_behavior=miss)
 if p==r'ppfd_series\[\d+\]\[0\]':
  return dict(common,contract_family='vent_ppfd_sample_time',representation='aware datetime',quantity=None,unit=None,applicability='each timestamp in a supplied PPFD pair',
   validation='Rule3 DLI requires aware datetime for each pair, sorts samples, rejects invalid/duplicate/overlong intervals and requires at most one-day span',missing_behavior='missing or naive timestamp makes DLI unavailable; rejected intervals reduce coverage')
 if p=='light_conversion_info' or p.startswith('light_conversion_info.'):
  field=p[len('light_conversion_info'):].lstrip('.')
  names={'':'object','input_unit':'input_unit','output_unit':'output_unit','conversion':'conversion','lux_to_ppfd_factor':'factor','spectrum_profile':'spectrum','status':'status','calibration_reference':'calibration_reference','warning':'warning','samples_converted':'samples'}
  if field not in names:return None
  return dict(common,contract_family='vent_light_info_'+names[field],representation='internal light conversion metadata'+(' mapping or None' if not field else ' field'),quantity=None,unit=None,
   applicability='optional context forwarded only when controller invokes Rule3',
   validation='forwarded to Rule3 result.details.light_conversion without independent controller or Rule3 validation of this metadata field',
   missing_behavior='absent metadata allowed; declaration does not establish a valid conversion coefficient, physical calibration or independent evidence',
   source_method_profile_time_quality_scope='internal conversion diagnostic; possible upstream estimates are not authenticated or calibrated by the controller',
   authority_restriction='diagnostic metadata only; never physical conversion approval, safety or actuation',
   test='tests/test_f02_b3_2_s3_r6.py::test_vent_optional_light_family_oracle; tests/test_m3_e_vent_controller.py')
 if p=='policy':
  return dict(common,contract_family='vent_policy_override',representation='mapping or None',quantity=None,unit=None,applicability='optional internal service override',
   validation='merged with documented default policy; profile targets overwrite any supplied open/close thresholds; complete policy checked by validate_policy',
   missing_behavior='None uses provisional defaults plus profile targets; non-object or invalid effective policy blocks decision')
 if p.startswith('policy.'):
  name=p[len('policy.'):]
  deadline=('acknowledgment_deadline_s','movement_deadline_s','result_deadline_s')
  dwell=('min_open_dwell_s','min_closed_dwell_s','min_transition_interval_s','anti_chatter_interval_s')
  if name in deadline: spec=('deadline','finite positive number excluding bool','s','strictly positive finite number','missing override uses default; invalid value blocks effective policy')
  elif name in dwell:spec=('timing','finite nonnegative number excluding bool','s','finite number greater than or equal to zero','missing override uses default; invalid value blocks effective policy')
  elif name=='hysteresis_band_c':spec=('hysteresis','finite nonnegative number excluding bool','°C','finite nonnegative band no greater than profile-derived open/close gap','missing override uses default; invalid band blocks effective policy')
  elif name in ('open_temperature_c','close_temperature_c'):spec=('profile_threshold_override','any supplied value','°C','supplied value overwritten by actual Rule3 profile target before policy validation','omitted or supplied value does not alter profile threshold')
  elif name=='version':spec=('version','version string',None,'must equal current VENT_SIMULATION_POLICY_VERSION','missing override uses default; invalid version blocks effective policy')
  elif name=='control_enabled':spec=('control_disabled','literal false',None,'must remain literal False','missing override uses default false; non-False blocks effective policy')
  elif name in ('simulation','simulation_confirmed'):spec=('simulation_flag','literal true',None,'must be literal True in effective provisional policy','missing override uses default true; non-True blocks effective policy; this is not lifecycle opt-in')
  elif name=='status_allowed':spec=('status_allowed','literal true',None,'if present must be literal True','missing override uses default true; non-True blocks effective policy')
  elif name=='states_supported':spec=('states','list of strings',None,'must be exactly [open, closed] in that order','missing override uses default; incompatible list blocks effective policy')
  elif name==r'states_supported\[\d+\]':spec=('state_item','string in ordered list',None,'effective list must be exactly [open, closed] in that order','invalid element or order blocks effective policy; missing override uses default')
  else:return None
  family,rep,unit,val,miss=spec
  item=dict(common,contract_family='vent_policy_'+family,representation=rep,quantity='temperature' if name in ('open_temperature_c','close_temperature_c') else None,unit=unit,applicability='conditional internal service policy override',validation=val,missing_behavior=miss,
   source_method_profile_time_quality_scope='internal provisional policy; crop/stage profile supplies targets; policy is not sensor, physical approval or authenticated user declaration',
   authority_restriction='read-only simulation policy, not lifecycle caller authorization or physical actuation',test='tests/test_f02_b3_2_s3_r6.py::test_vent_policy_family_oracle; tests/test_m3_e_vent_controller.py::test_inconsistent_policy_cannot_authorize')
  if name=='hysteresis_band_c':
   item['test'] += '; tests/test_f02_b3_2_s3_r23_d04.py::test_d04_independent_actual_hysteresis_contract_oracle; tests/test_f02_b3_2_s3_r23_d04.py::test_d04_audit_gate_requires_exact_nodes_and_non_skipped_cases; tests/test_f02_b3_2_s3_r23_d04.py::test_d04_contract_oracle_rejects_mapping_metadata_and_domain_mutations; tests/test_f02_b3_2_s3_r23_d04.py::test_d04_invalid_hysteresis_overrides_block_actual_decisions_without_actuation; tests/test_f02_b3_2_s3_r23_d04.py::test_d04_default_and_profile_gap_bound_control_hysteresis_policy; tests/test_f02_b3_2_s3_r23_d04.py::test_d04_open_position_holds_inside_actual_profile_hysteresis_band; tests/test_f02_b3_2_s3_r23_d04.py::test_d04_release_boundary_is_inclusive_and_band_specific; tests/test_f02_b3_2_s3_r23_d04.py::test_d04_actual_forecast_remains_diagnostic_across_hysteresis_intersections; tests/test_f02_b3_2_s3_r23_d04.py::test_d04_actual_humidity_demand_is_not_cleared_by_temperature_band; tests/test_f02_b3_2_s3_r23_d04.py::test_d04_all_typed_evidence_classes_rejected_at_policy_band_before_evaluation; tests/test_f02_b3_2_s3_r23_d04.py::test_d04_nested_typed_carriers_are_rejected_at_actual_policy_input'
  return item
 if p=='forecast':
  return dict(common,contract_family='vent_forecast',representation='mapping or None',quantity=None,unit=None,applicability='optional early warning',
   validation='when supplied _validate_forecast accepts usable finite temperature and/or humidity fields with bounded ranges',missing_behavior='missing, invalid or empty forecast is unavailable; measured conditions remain independent')
 if p in ('forecast.temp_10m','forecast.rh_10m'):
  is_t=p.endswith('temp_10m');bounds='-10..60' if is_t else '0..100'
  return dict(common,contract_family='vent_forecast_temperature' if is_t else 'vent_forecast_humidity',representation='finite int or float excluding bool',quantity='temperature' if is_t else 'relative_humidity',unit='°C' if is_t else '%RH',applicability='optional forecast field',
   validation='finite numeric prediction in '+bounds+' inclusive; early warning only',missing_behavior='absent field allowed if other usable forecast exists; invalid value makes forecast unavailable')
 return None

def _vent_lifecycle_family(path):
 # These inputs occur only at create, start and read-only safety assessment;
 # the mutation boundaries additionally require literal double opt-in and
 # recompute the controller against scoped persisted state.
 p=path.replace(r'\.', '.')
 identity={
  'event_id':('event_identity','nonblank string','all mutating lifecycle methods','initialize/create/transitions reject reserved timeout: prefix; override activation/release use a separate nonblank event validator; event identity participates in method-specific replay fingerprints','missing or blank rejects; conflicting reuse rejects, identical supported replay is idempotent'),
  'operation_id':('operation_identity','operation identifier','operation transitions and read-only safety assessment','transitions require nonblank trimmed string and ownership by normalized resource; assessment looks up supplied identity and checks resource and in-flight status','missing or foreign operation is rejected; assessment does not itself trim or explicitly validate the identifier'),
  'expected_version':('expected_version','positive integer, excluding booleans','operation transitions and override release only','strict positive integer; checked against persisted version with method-specific replay and optimistic transition behavior','missing, boolean, string, nonpositive or stale version rejects; reconciliation may legitimately precede some version conflicts'),
  'farm':('farm_scope','optional nonblank string','all lifecycle methods','normalized by trim/lower; operation resource key uses structured farm/plot/window encoding; override release matches stored farm/plot/scope','None is accepted; blank or non-string rejects, mismatched resource cannot be borrowed'),
  'plot':('plot_scope','optional nonblank string','all lifecycle methods','normalized by trim/lower; operation resource key uses structured farm/plot/window encoding; override release matches stored farm/plot/scope','None is accepted; blank or non-string rejects, mismatched resource cannot be borrowed'),
  'window':('window_scope','optional lane string; explicit override scope string','all lifecycle methods','normal lifecycle accepts None, legacy, a or b; override activation/release require explicit a, b or group; normalized by trim/lower','None is legacy lane outside override methods; absent/invalid override scope or invalid lane rejects; a and b stay isolated'),
  'simulation':('simulation_opt_in','literal boolean true','mutating lifecycle methods only; not a safety-assessment parameter','both simulation and simulation_confirmed must be literal True before lifecycle mutations','missing, false or truthy nonboolean rejects; no physical actuation follows'),
  'simulation_confirmed':('simulation_confirmed_opt_in','literal boolean true','mutating lifecycle methods only; not a safety-assessment parameter','both simulation and simulation_confirmed must be literal True before lifecycle mutations','missing, false or truthy nonboolean rejects; no physical actuation follows'),
  'now':('reference_time','timezone-aware datetime or ISO timestamp','all lifecycle methods','provided now is parsed and requires timezone offset; otherwise server UTC time is used','None uses current server UTC; malformed or naive supplied time rejects'),
 }
 if p in identity:
  family,rep,app,val,miss=identity[p]
  return dict(contract_family='vent_lifecycle_'+family,representation=rep,quantity=None,unit=None,applicability=app,validation=val,missing_behavior=miss,
   source_method_profile_time_quality_scope='declared simulation identity and scope; server checks persisted ownership, version and method-specific replay',
   authority_restriction='software-only lifecycle context; no physical actuation or authentication is implied',
   test='tests/test_f02_b3_2_s3_r6.py::test_vent_lifecycle_identity_oracle; tests/test_m3_e_vent_simulation.py; tests/test_m3_e_vent_dual_window.py')
 create={
  'crop':('create_crop','nonblank string','trimmed; lowercased in create replay fingerprint, passed into controller recomputation','missing or blank rejects before reconciliation; unknown profile may leave decision unavailable'),
  'stage':('create_stage','nonblank string','trimmed; lowercased in create replay fingerprint, passed into controller recomputation','missing or blank rejects before reconciliation; unsupported stage may leave decision unavailable'),
  'environment':('create_environment','exact open_field or greenhouse string','requires exact accepted environment before reconciliation; forwarded to controller','missing, non-string or other value rejects; no coercion'),
  'desired_state':('create_desired_state','optional open or closed string','if provided validates desired state and must agree with server-derived recommendation or applicable override','None permits server-derived recommendation; invalid or incompatible request rejects rather than overriding recomputation'),
  'manual_override_id':('create_override_id','optional nonblank override identifier','when supplied resolves persisted active, unexpired and scope-covering override inside create transaction; lookup strips identifier','None selects automatic path; invalid or foreign override rejects when reached; earlier reconciliation may already have occurred'),
 }
 if p in create:
  family,rep,val,miss=create[p]
  return dict(contract_family='vent_lifecycle_'+family,representation=rep,quantity=None,unit=None,applicability='create_operation only',validation=val,missing_behavior=miss,
   source_method_profile_time_quality_scope='declared request context bound to scoped persisted state and server-recomputed decision',
   authority_restriction='simulation-only request or override reference, never physical actuation or authenticated operator proof',
   test='tests/test_f02_b3_2_s3_r6.py::test_vent_lifecycle_create_context_oracle; tests/test_m3_e_vent_override_authority.py')
 confirmation={
  'reported_state':('confirm_state','open or closed string','validate reported state and reject unknown before ownership/reconciliation; success requires matching desired state','invalid or unknown rejects; valid mismatched state persists failed operation and uncertain/unknown position'),
  'reported_quality':('confirm_quality','ok, uncertain or unknown string','validates reported quality; only ok may confirm','invalid quality rejects; valid non-ok quality persists failed operation and uncertain/unknown position'),
  'evidence_timestamp':('confirm_time','timezone-aware datetime or ISO timestamp','parse aware time before ownership; confirmation checks not future and not before valid movement-start or result-pending timestamps','missing, malformed or naive time rejects; future or incompatible lifecycle timestamps persist failed operation and uncertain/unknown position'),
  'provenance':('confirm_provenance','nonblank declared string','strip and require nonblank before ownership; successful confirmation requires membership in explicitly labeled simulation provenance set','missing or blank rejects; nonallowed declared provenance persists failed operation and uncertain/unknown position'),
 }
 if p in confirmation:
  family,rep,val,miss=confirmation[p]
  return dict(contract_family='vent_lifecycle_'+family,representation=rep,quantity=None,unit=None,applicability='confirm_result only after simulated result pending',validation=val,missing_behavior=miss,
   source_method_profile_time_quality_scope='caller-declared simulated result bound to owned operation, its scoped version and recorded movement timeline',
   authority_restriction='simulated confirmation and audit evidence only; never proof of physical movement, calibration or actuation',
   test='tests/test_f02_b3_2_s3_r6.py::test_vent_lifecycle_confirmation_oracle; tests/test_m3_e_vent_simulation.py')
 actions={
  'requested_position':('override_position','open or closed string',None,None,'activate_override only','exact desired-state validation; override requests are still subject to hard safety at operation creation','missing or invalid position rejects before activation'),
  'operator':('override_operator','declared nonblank bounded string',None,None,'activate_override and release_override','activation requires trimmed nonblank operator within provisional length; release validates it only when provided','missing activation operator or invalid supplied release operator rejects; missing release operator allowed'),
  'reason':('action_reason','string',None,None,'activate_override, fail_operation and cancel_operation','activation requires trimmed nonblank bounded text; failure requires trimmed nonblank text; cancellation accepts any string or None','missing/blank activation or failure reason rejects; cancellation may omit reason or provide blank string'),
  'duration_s':('override_duration','finite nonboolean number','s','duration','activate_override only','positive duration at most configured provisional simulation maximum; creates expiry timestamp','missing, boolean, nonfinite, nonpositive or above maximum rejects'),
  'override_id':('release_override_id','nonblank string',None,None,'release_override only','trimmed identifier; persisted active, unexpired override must match normalized farm, plot and explicit scope and expected version','missing, invalid, foreign, inactive or stale-version override cannot be released'),
  'evidence':('failure_evidence','optional value',None,None,'fail_operation only','canonicalized for failure audit and replay, recursively removing freshness_seconds; no independent physical-evidence validation','None or other falsey values become empty mapping; declared failure evidence is not confirmation'),
 }
 if p in actions:
  family,rep,unit,quantity,app,val,miss=actions[p]
  item=dict(contract_family='vent_lifecycle_'+family,representation=rep,quantity=quantity,unit=unit,applicability=app,validation=val,missing_behavior=miss,
   source_method_profile_time_quality_scope='declared simulation context, scoped persisted override or operation and its method-specific replay',
   authority_restriction='software-only override or failure audit; operator declarations are not authentication and no physical actuation is authorized',
   test='tests/test_f02_b3_2_s3_r6.py::test_vent_lifecycle_action_oracle; tests/test_m3_e_vent_override_lifecycle.py; tests/test_m3_e_vent_simulation.py')
  if p=='duration_s':
   item['test'] += '; tests/test_f02_b3_2_s3_r24_d05.py::test_d05_independent_actual_duration_contract_oracle; tests/test_f02_b3_2_s3_r24_d05.py::test_d05_audit_gate_requires_exact_nodes_and_non_skipped_cases; tests/test_f02_b3_2_s3_r24_d05.py::test_d05_contract_oracle_rejects_method_mapping_and_metadata_mutations; tests/test_f02_b3_2_s3_r24_d05.py::test_d05_method_scope_and_duration_path_intersections_are_exact; tests/test_f02_b3_2_s3_r24_d05.py::test_d05_missing_duration_is_a_required_method_argument; tests/test_f02_b3_2_s3_r24_d05.py::test_d05_actual_duration_domain_is_bounded_and_checked_before_database; tests/test_f02_b3_2_s3_r24_d05.py::test_d05_unrepresentable_integer_duration_is_a_controlled_rejection; tests/test_f02_b3_2_s3_r24_d05.py::test_d05_expiry_boundary_is_exact_and_preserves_activation_history; tests/test_f02_b3_2_s3_r24_d05.py::test_d05_a_b_group_identity_and_legacy_noncoverage_remain_separate; tests/test_f02_b3_2_s3_r24_d05.py::test_d05_all_typed_evidence_rejected_at_duration_before_database; tests/test_f02_b3_2_s3_r24_d05.py::test_d05_nested_typed_evidence_rejected_without_scalar_alias_promotion'
  return item
 init={
  'state':('initial_state','open or closed string','required initialization state','validate_reported_state followed by explicit rejection of unknown','missing, invalid or unknown state rejects before persistence'),
  'quality':('initial_quality','ok or uncertain string','optional initialization quality','validate_reported_quality and reject unknown','omitted defaults ok; invalid or unknown rejects before persistence'),
  'initialization_evidence':('initial_evidence','mapping','required synthetic initialization context','mapping with nonblank provenance and synthetic or synthetic_fixture literal true','missing/non-object or invalid evidence rejects before persistence'),
  'initialization_evidence.provenance':('initial_provenance','nonblank string','required initialization evidence','nonblank declared provenance; it is not an authenticated calibration','missing/blank provenance rejects synthetic initialization'),
  'initialization_evidence.synthetic':('initial_synthetic','boolean flag','conditional initialization evidence','at least one of synthetic or synthetic_fixture must be literal true','if neither flag is literal true initialization rejects'),
  'initialization_evidence.synthetic_fixture':('initial_synthetic_fixture','boolean flag','conditional initialization evidence','at least one of synthetic or synthetic_fixture must be literal true','if neither flag is literal true initialization rejects'),
 }
 if p in init:
  family,rep,app,val,miss=init[p]
  return dict(contract_family='vent_lifecycle_'+family,representation=rep,quantity=None,unit=None,applicability=app,validation=val,missing_behavior=miss,
   source_method_profile_time_quality_scope='declared synthetic initialization, scoped to a single lifecycle resource; no physical position is verified',
   authority_restriction='simulation-only initialization is not a physical position confirmation or actuation authorization',
   test='tests/test_f02_b3_2_s3_r6.py::test_vent_initialization_family_oracle; tests/test_f02_b3_2_s3_r2.py::test_initialization_typed_evidence_rejected_before_mutation_and_reconciliation')
 item=_ventilation_family(path)
 if item is None or not p.startswith(('air_t','air_rh','outside_t','outside_rh','weather_safety')):return None
 item=dict(item)
 item['contract_family']='vent_lifecycle_'+item['contract_family'][len('vent_'):]
 item['applicability']='create/start revalidation and read-only in-flight safety assessment only; '+item['applicability']
 item['source_method_profile_time_quality_scope']='unverified declared simulation input bound to lifecycle resource scope; fresh controller assessment is recomputed from persisted state'
 item['authority_restriction']='software-only lifecycle; declared evidence is not physical measurement, weather verification or actuation authority'
 item['test']='tests/test_f02_b3_2_s3_r6.py::test_vent_lifecycle_climate_oracle; tests/test_m3_e_vent_simulation.py'
 if p=='weather_safety':
  item['validation']='create/start require nonempty object; controller validates weather eligibility in create/start and safety assessment'
  item['missing_behavior']='missing/non-object create/start rejects; absent or invalid assessment weather is not movement-eligible'
 elif p.endswith('.method'):
  item['validation']='controller does not impose method restriction; canonical replay for Reading omits method while mapping serialization retains present keys'
  item['missing_behavior']='missing method alone does not reject controller reading; method is not physical provenance'
 return item

def _s3_family_assignment(consumer,path):
 if consumer=='pump_policy':return _policy_family(path)
 if consumer=='water_source':return _water_family(path)
 if consumer=='rule4_simulation':return _sim_irrigation_family(path)
 if consumer=='greenhouse_request':return _greenhouse_irrigation_family(path)
 if consumer=='irrigation':return _workflow_irrigation_family(path)
 if consumer=='pump_create':return _pump_create_family(path)
 if consumer=='pump_transition':return _pump_transition_family(path)
 if consumer=='ventilation':return _ventilation_family(path)
 if consumer=='vent_lifecycle':return _vent_lifecycle_family(path)
 return None

def s3alias(consumer,path,feature,category,entry,unit=None,representation='scalar or documented object'):
 if feature not in contracts:
  contract(feature,None,unit,category=category,condition='see actual consumer validation',source='declared or simulated; not verified physical evidence')
  if category != 'measurement': contracts[feature]['compatibility_role']='non_measurement'
 alias([consumer],'^'+path+'$',feature)
 assignment=_s3_family_assignment(consumer,path)
 if assignment is None:
  assignment={'representation':representation,'unit':unit or contracts[feature].get('unit'),
   'applicability':'conditional on this exact entry point and path',
   'validation':'legacy input follows '+entry+' validation; B3.1 typed evidence rejected without extraction',
   'source_method_profile_time_quality_scope':('caller-declared or internal simulation context; not authentication or physical calibration; '+contracts[feature].get('method','not established')),
   'missing_behavior':'existing '+entry+' handles missing/invalid; typed evidence unavailable',
   'test':'tests/test_f02_b3_2_s3_r1.py'}
 row={'consumer':consumer,'path_pattern':'^'+path+'$','feature':feature,'category':category,'entry_point':entry}
 row.update(assignment)
 row['disposition']='PARTIAL_PENDING_INDEPENDENT_REVIEW'
 s3_contract_coverage.append(row)
# Rule4 simulation argument roots and workflow block are separate actual paths.
sim='services.rule4_simulation.simulation_irrigation_decision'
workflow='api.unified_workflow._independent_rule4'
# The workflow's guard receives the entire irrigation object positionally.
# This exact source root is distinct from its existing nested S3 row families.
contract('s3.irrigation_block',None,None,category='structural_context',
         condition='optional workflow irrigation object',source='caller declaration; not authority')
contracts['s3.irrigation_block'].update({'consumer':workflow,'compatibility_role':'non_measurement',
 'input_type':'irrigation object; typed evidence unavailable',
 'execution_restriction':'no physical model eligibility or actuator authority'})
alias(['irrigation'],r'^args\[0\]$','s3.irrigation_block')
for consumer,prefix,entry in [('rule4_simulation','',sim),('irrigation',r'args\[0\]\.',workflow),('pump_create',r'irrigation\.','services.pump_simulation.PumpSimulation.create_operation')]:
 for name,feature in [('moisture','rule4.soil_moisture'),('water_level','rule4.water_level'),('actual_flow_ml','rule4.actual_flow_ml')]:
  s3alias(consumer,prefix+name+(r'(?:\.value)?' if name != 'actual_flow_ml' else ''),feature,'measurement',entry)
 for name in ('moisture','water_level'):
  for field in ('unit','timestamp','method','quality','source'):
   s3alias(consumer,prefix+name+r'\.'+field,'rule4.reading_'+field,'timestamp' if field=='timestamp' else 'reading_metadata',entry)
 for root,fields in [('dose',('dose_ml','wait_s','max_cycle_ml','max_daily_ml','max_run_s','flow_ml_per_min','min_response_pct')),('state',('daily_used_ml','cycle_used_ml','irrigating','last_dose_time','last_dose_ml','prev_moisture_vwc_pct','cycle_active'))]:
  s3alias(consumer,prefix+root,'rule4.context_'+root,'dose_configuration' if root=='dose' else 'irrigation_state',entry)
  for field in fields:
   category='timestamp' if field=='last_dose_time' else ('dose_configuration' if root=='dose' else 'irrigation_state')
   s3alias(consumer,prefix+root+r'\.'+field,'rule4.'+root+'_'+field,category,entry)
 simfields={'crop':'applicability_context','stage':'applicability_context','medium':'applicability_context','method':'applicability_context','now':'timestamp','profile_file':'scientific_configuration','max_age_s':'safety_configuration','tank_max_age_s':'safety_configuration','tank_unit':'safety_configuration','low_tank_pct':'safety_configuration','flow_tolerance_pct':'safety_configuration','require_flow_feedback':'safety_configuration','simulation_profiles':'scientific_configuration','environment':'applicability_context'}
 workflowfields={'medium':'applicability_context','moisture_method':'applicability_context','farm':'scope_metadata','plot':'scope_metadata','tank_unit':'safety_configuration','low_tank_pct':'safety_configuration','tank_max_age_s':'safety_configuration','require_flow_feedback':'safety_configuration','simulation':'advisory_context','simulation_confirmed':'advisory_context'}
 pumpfields={k:workflowfields[k] for k in ('medium','moisture_method','tank_unit','require_flow_feedback')}
 for name,cat in (simfields if consumer=='rule4_simulation' else (pumpfields if consumer=='pump_create' else workflowfields)).items():
  feature='s3.'+consumer+('_irrigation_' if consumer=='pump_create' else '_')+name
  s3alias(consumer,prefix+name,feature,cat,entry)
# Dynamic simulation profile IDs are resolved from actual structured keys in
# guard_consumer_evidence; this finite vocabulary is not a wildcard authority.
s3_simulation_profile_fields = ('media','method','unit','start','target','stop','key','source')
rule4_context('s3.sim_profile_entry','scientific_configuration')
for field in s3_simulation_profile_fields:
 key='s3.sim_profile_'+field
 contract(key,None,None,category='scientific_configuration',condition='selected provisional simulation profile only')
 contracts[key]['compatibility_role']='non_measurement'
# Direct simulation profile contracts describe the actual entry boundary, not
# the stricter config-file loader. IDs are actual mapping keys, including
# non-string and empty keys accepted by the direct selector; delimiters never
# define structure.
sim_profile_semantics={
 'entry':('mapping value','selected through unique media/method match; direct consumer assumes entries provide mapping .get','malformed entry may raise; missing or ambiguous match yields insufficient threshold',None,None),
 'media':('mapping field','direct selector compares this value exactly to requested medium','missing or nonmatching media cannot select profile',None,None),
 'method':('mapping field','direct selector compares this value exactly to requested method','missing or nonmatching method cannot select profile',None,None),
 'unit':('unit string','selected threshold must explicitly use %VWC','missing or different unit returns insufficient threshold_unit',None,None),
 'start':('finite nonboolean number','selected threshold requires 0 <= start < target <= stop <= 100','missing or invalid value returns insufficient threshold','%VWC','soil_vwc'),
 'target':('finite nonboolean number','selected threshold requires 0 <= start < target <= stop <= 100','absent target defaults to stop; invalid value returns insufficient threshold','%VWC','soil_vwc'),
 'stop':('finite nonboolean number','selected threshold requires 0 <= start < target <= stop <= 100','missing or invalid value returns insufficient threshold','%VWC','soil_vwc'),
 'key':('declared profile identity','used in the software-only approval detail for the first media/method match','missing field reports None; not an authenticated profile identity',None,None),
 'source':('declared source','used in the software-only approval detail for the first media/method match','missing field reports None; not an authenticated source',None,None),
}
for field,(rep,val,missing,unit,quantity) in sim_profile_semantics.items():
 feature='s3.sim_profile_'+field
 contracts[feature].update(contract_family='rule4_sim_profile_'+field,representation=rep,quantity=quantity,unit=unit,
  applicability='direct software-only simulation profile mapping; field reads occur when relevant selector or result branch is reached',
  validation=val,missing_behavior=missing,
  source_method_profile_time_quality_scope='caller-declared provisional profile; direct consumer does not invoke config loader validation',
  authority_restriction='simulation diagnostic/configuration only; no production threshold approval or physical actuation',
  test='tests/test_f02_b3_2_s3_r6.py::test_simulation_structured_profile_key_and_field_real_boundary')
# Additional actual controller profile settings; use the existing structured
# profile grammar and preserve its Rule2 entries unchanged. Ventilation
# resolves only its own paths; Rule2-only fields are not controller inputs.
for field in ('settings','rule3','min_cooling_delta_c','min_humidity_ratio_delta_gkg','rh_vent_max_outside_warmer_c','max_vent_cooling_below_target_c'):
 feature='s3.vent_profile_'+field
 units={'min_cooling_delta_c':('temperature_difference','°C'),'min_humidity_ratio_delta_gkg':('humidity_ratio_difference','g/kg'),'rh_vent_max_outside_warmer_c':('temperature_difference','°C'),'max_vent_cooling_below_target_c':('temperature_difference','°C')}
 quantity,unit=units.get(field,(None,None))
 contract(feature,quantity,unit,category='scientific_configuration',condition='internal ventilation profile setting')
 contracts[feature].update(compatibility_role='non_measurement',contract_family='vent_profile_'+field,
  representation='mapping' if field in ('settings','rule3') else 'finite nonboolean numeric',
  applicability='internal controller profile data when profile loading and crop eligibility reach effective settings',
  validation='controller reads four effective numeric settings; each must be finite and nonnegative' if field not in ('settings','rule3') else 'controller reads nested settings.rule3 mapping with falsey-container fallback',
  missing_behavior='absent setting uses existing controller default; invalid effective numeric setting blocks' if field not in ('settings','rule3') else 'absent or falsey container uses existing defaults; malformed truthy container blocks evaluation',
  source_method_profile_time_quality_scope='unverified internal profile configuration; not a physical measurement',
  authority_restriction='diagnostic settings only; never independently authorizes a vent movement',
  test='tests/test_f02_b3_2_s3_r6.py::test_vent_profile_settings_actual_boundary')
 segments=['settings'] if field=='settings' else ['settings','rule3'] if field=='rule3' else ['settings','rule3',field]
 dynamic_profile_grammar.append({'segments':segments,'feature':feature,'boundary':'ventilation','execution':'typed evidence unavailable'})
# Controller target lookup has four actual greenhouse/air layout combinations,
# including legacy fallbacks. These are structured segments, never regex on
# a rendered profile key; its stage key follows actual mapping-key semantics.
# The feature vocabulary is shared with Rule2, not its path validity rules.
for env_path in (['environments','greenhouse'], ['greenhouse']):
 for air_path in (['environmental_requirements','air'], ['air']):
  for period in ('day','night'):
   for metric,quantity,unit in (('t','air_temperature','°C'),('rh','relative_humidity','%RH')):
    prefix=['crops','$crop']+env_path+air_path+['$vent_stage',period,metric]
    for indexed in (False,True):
     dynamic_profile_grammar.append({'segments':prefix+(['$index'] if indexed else []),
      'feature':'rule2.profile_air_threshold','boundary':'ventilation','execution':'typed evidence unavailable',
      'contract_family':'vent_profile_air_'+metric+('_bound' if indexed else '_pair'),
      'category':'scientific_configuration','quantity':quantity,'unit':unit,
      'representation':'list element' if indexed else 'two-element list',
      'applicability':'internal controller crop stage and selected daypart target, if that layout is reached',
      'validation':'controller requires finite ordered pair; humidity bounds additionally 0..100',
      'missing_behavior':'missing, malformed or incompatible target blocks movement eligibility',
      'source_method_profile_time_quality_scope':'unverified internal crop profile target; no physical observation',
      'authority_restriction':'configuration only; no physical actuation or verified crop threshold',
      'test':'tests/test_f02_b3_2_s3_r6.py::test_vent_profile_target_layout_boundary'})
# Finite containers actually inspected by the controller's crop eligibility
# and daypart selection. A typed container remains rejected before extraction.
vent_profile_containers={
 'crops':('mapping','crop lookup uses .get on the crops mapping','missing/empty mapping cannot establish a crop; malformed truthy mapping blocks'),
 'crop':('mapping','crop entry must support metadata and greenhouse profile lookups','missing/falsey crop is unavailable; malformed truthy entry blocks'),
 'metadata':('mapping','metadata.enabled is read when present','missing/falsey metadata permits lookup; malformed truthy metadata blocks'),
 'enabled':('optional flag','only literal False disables crop in controller eligibility','missing and non-False values do not disable crop; this is not profile approval'),
 'environments':('mapping','controller looks up greenhouse and falls back to legacy crop.greenhouse only when missing/None','missing/falsey container permits legacy fallback; malformed truthy container blocks'),
 'greenhouse':('mapping','controller requires a greenhouse mapping and can use modern or legacy layout','missing/None modern greenhouse may use legacy fallback; missing or nonmapping resolved greenhouse blocks'),
 'requirements':('mapping','controller tries environmental_requirements.air before legacy greenhouse.air','missing/falsey requirements may use legacy air; malformed truthy container blocks'),
 'air':('mapping','controller requires the requested stage as an air mapping member','missing/nonmapping air or missing stage blocks eligibility'),
 'stage':('mapping','controller requires a mapping for the exact requested stage','missing or nonmapping stage blocks eligibility'),
 'daypart':('mapping','selected day/night entry must contain t and rh pairs','missing/nonmapping selected daypart blocks usable targets'),
}
for field,(rep,val,missing) in vent_profile_containers.items():
 feature='s3.vent_profile_container_'+field
 contract(feature,None,None,category='scientific_configuration',condition='internal ventilation crop profile structure')
 contracts[feature].update(compatibility_role='non_measurement',contract_family='vent_profile_container_'+field,representation=rep,
  applicability='internal controller profile when corresponding crop eligibility or daypart branch is reached',
  validation=val,missing_behavior=missing,source_method_profile_time_quality_scope='unverified internal crop profile structure',
  authority_restriction='configuration context only; never a physical observation or movement authorization',
  test='tests/test_f02_b3_2_s3_r6.py::test_vent_profile_container_actual_boundary')
def vent_profile_container(parts,field):
 dynamic_profile_grammar.append({'segments':parts,'feature':'s3.vent_profile_container_'+field,
  'boundary':'ventilation','execution':'typed evidence unavailable'})
vent_profile_container(['crops'],'crops')
vent_profile_container(['crops','$crop'],'crop')
vent_profile_container(['crops','$crop','metadata'],'metadata')
vent_profile_container(['crops','$crop','metadata','enabled'],'enabled')
vent_profile_container(['crops','$crop','environments'],'environments')
for env_path in (['environments','greenhouse'],['greenhouse']):
 root=['crops','$crop']+env_path
 vent_profile_container(root,'greenhouse')
 vent_profile_container(root+['environmental_requirements'],'requirements')
 for air_path in (['environmental_requirements','air'],['air']):
  air_root=root+air_path
  vent_profile_container(air_root,'air')
  vent_profile_container(air_root+['$vent_stage'],'stage')
  for period in ('day','night'):
   vent_profile_container(air_root+['$vent_stage',period],'daypart')
# The water-source specification is independently shared by the two callers.
for consumer,prefix,entry in [('rule4_simulation','water_source',sim),('irrigation',r'args\[0\]\.water_source',workflow),('pump_create',r'irrigation\.water_source','services.pump_simulation.PumpSimulation.create_operation'),('pump_transition',r'evidence\.water_source','services.pump_simulation.PumpSimulation.transition'),('water_source','water_source','services.water_source.resolve_water_source')]:
 for suffix,cat in [('', 'advisory_context'),('type','advisory_context'),('tank','advisory_context'),('tank.level_pct','advisory_context'),('tank.float_switch','advisory_context'),('network','advisory_context'),('alternative','advisory_context')]:
  name='water_source' if not suffix else 'water_source.'+suffix
  s3alias(consumer,prefix+(r'\.'+re.escape(suffix) if suffix else ''),'s3.water_'+name.replace('.','_'),cat,entry)
 for group,fields in [('tank.level_pct',('value','unit','timestamp','quality','source')),('tank.float_switch',('state','polarity','timestamp','quality','source')),('network',('availability','timestamp','quality','source')),('alternative',('name','availability','timestamp','quality','source'))]:
  for field in fields:
   cat='measurement' if group=='tank.level_pct' and field=='value' else ('timestamp' if field=='timestamp' else ('reading_metadata' if field in ('unit','quality','source') else 'device_declaration'))
   key='rule4.water_level' if cat=='measurement' else 's3.water_'+group.replace('.','_')+'_'+field
   s3alias(consumer,prefix+r'\.'+re.escape(group)+r'\.'+field,key,cat,entry)
# Direct greenhouse endpoint consumes its own context/readings/config roots.
backend='rules.backend_adapter.evaluate_request'
# Exact source-read request metadata and object boundaries. These aliases are
# diagnostic only; descendants are not implied and legacy S3 row accounting
# remains distinct from this independently transcribed source-read supplement.
for path,feature,category,description in (
 ('api_version','s3.backend_api_version','protocol_metadata','mandatory API protocol version'),
 ('mode','s3.backend_mode','applicability_context','mandatory greenhouse monitoring mode'),
 ('request_id','s3.backend_request_id','correlation_metadata','optional request correlation identifier'),
 ('context.environment','s3.backend_environment','applicability_context','required greenhouse environment'),
 ('context.farm','s3.backend_farm','scope_metadata','optional assessment scope declaration'),
 ('context.plot','s3.backend_plot','scope_metadata','optional assessment scope declaration'),
 ('context','s3.backend_context','structural_context','required context object'),
 ('readings','s3.backend_readings','structural_context','required readings object'),
 ('config','s3.backend_config','structural_context','required configuration object'),
 ('context.soil_analysis','s3.backend_soil_analysis','structural_context','optional soil analysis object'),
):
 contract(feature,None,None,category=category,condition=description,source='caller declaration only; not authenticated')
 contracts[feature].update({'consumer':backend,'compatibility_role':'non_measurement',
                            'input_type':'request metadata or structural object',
                            'execution_restriction':'typed B3.1 evidence unavailable; no physical or actuator authority'})
 alias(['greenhouse_request'],r'^args\[0\]\.'+re.escape(path)+'$',feature)
for name,feature in [('soil_moisture','rule4.soil_moisture'),('water_level','rule4.water_level')]:
 for suffix in ('',r'\.value'):
  s3alias('greenhouse_request',r'args\[0\]\.readings\.'+name+suffix,feature,'measurement',backend)
 for field in ('unit','timestamp','method','quality','source'):
  s3alias('greenhouse_request',r'args\[0\]\.readings\.'+name+r'\.'+field,'rule4.reading_'+field,'timestamp' if field=='timestamp' else 'reading_metadata',backend)
for name in ('medium','moisture_method'):
 s3alias('greenhouse_request',r'args\[0\]\.context\.'+name,'s3.backend_'+name,'applicability_context',backend)
s3alias('greenhouse_request',r'args\[0\]\.config\.irrigation','s3.backend_irrigation','advisory_context',backend)
for name in ('tank_unit','low_tank_pct','flow_tolerance_pct','require_flow_feedback'):
 s3alias('greenhouse_request',r'args\[0\]\.config\.irrigation\.'+name,'s3.backend_'+name,'safety_configuration',backend)
s3alias('greenhouse_request',r'args\[0\]\.config\.irrigation\.actual_flow_ml','rule4.actual_flow_ml','measurement',backend)
for root,fields in [('dose',('dose_ml','wait_s','max_cycle_ml','max_daily_ml','max_run_s','flow_ml_per_min','min_response_pct')),('state',('daily_used_ml','cycle_used_ml','irrigating','last_dose_time','last_dose_ml','prev_moisture_vwc_pct'))]:
 s3alias('greenhouse_request',r'args\[0\]\.config\.irrigation\.'+root,'rule4.context_'+root,'dose_configuration' if root=='dose' else 'irrigation_state',backend)
 for field in fields:
  cat='timestamp' if field=='last_dose_time' else ('dose_configuration' if root=='dose' else 'irrigation_state')
  s3alias('greenhouse_request',r'args\[0\]\.config\.irrigation\.'+root+r'\.'+field,'rule4.'+root+'_'+field,cat,backend)
# Pump simulation lifecycle has separate create and transition boundaries.
for name,cat in [('event_id','device_declaration'),('farm','scope_metadata'),('plot','scope_metadata'),('crop','applicability_context'),('stage','applicability_context'),('environment','applicability_context'),('simulation','safety_configuration'),('simulation_confirmed','safety_configuration'),('now','timestamp'),('payload','advisory_context')]:
 s3alias('pump_create',name,'s3.pump_create_'+name,cat,'services.pump_simulation.PumpSimulation.create_operation')
s3alias('pump_create','irrigation','s3.pump_irrigation','advisory_context','services.pump_simulation.PumpSimulation.create_operation')
for name,cat in [('operation_id','device_declaration'),('event_type','device_declaration'),('event_id','device_declaration'),('expected_version','device_declaration'),('now','timestamp'),('farm','scope_metadata'),('plot','scope_metadata'),('simulation','safety_configuration'),('simulation_confirmed','safety_configuration'),('evidence','advisory_context')]:
 s3alias('pump_transition',name,'s3.pump_transition_'+name,cat,'services.pump_simulation.PumpSimulation.transition')
for name,cat in [('delivered_ml','measurement'),('flow_ml_per_min','measurement'),('quality','reading_metadata'),('timestamp','timestamp'),('calibration_provenance','reading_metadata'),('synthetic','advisory_context'),('execution_duration_s','advisory_context'),('reason','advisory_context'),('water_level','advisory_context')]:
 key='rule4.actual_flow_ml' if name=='delivered_ml' else ('rule4.flow' if name=='flow_ml_per_min' else 's3.pump_evidence_'+name)
 s3alias('pump_transition',r'evidence\.'+name,key,cat,'services.pump_simulation.PumpSimulation.transition')
for name in ('value','unit','quality','timestamp','source'):
 key='rule4.water_level' if name=='value' else 'rule4.reading_'+name
 s3alias('pump_transition',r'evidence\.water_level\.'+name,key,'measurement' if name=='value' else ('timestamp' if name=='timestamp' else 'reading_metadata'),'services.pump_simulation.PumpSimulation.transition')
# Ventilation signature and directly read policy/weather/projection fields.
vent='services.vent_controller.evaluate_vent_decision'
ventmeasure={'air_t':'rule3.air_temperature','air_rh':'rule3.air_humidity','outside_t':'rule3.outside_temperature','outside_rh':'rule3.outside_humidity','co2':'rule3.co2','ppfd_series':'rule3.ppfd'}
ventcategories={'crop':'applicability_context','stage':'applicability_context','local_dt':'timestamp','environment':'applicability_context','forecast':'derived_prediction','weather_safety':'advisory_context','reported_state':'device_declaration','policy':'safety_configuration','farm':'scope_metadata','plot':'scope_metadata','window':'scope_metadata','reference_now':'timestamp','rule3_result':'advisory_context','soil_result':'advisory_context','light_conversion_info':'scientific_configuration','ppfd_log':'scientific_configuration','profile_data':'scientific_configuration','profile_file':'scientific_configuration'}
for name,feature in ventmeasure.items():
 s3alias('ventilation',name+(r'(?:\[\d+\]\[1\])?(?:\.value)?' if name=='ppfd_series' else r'(?:\.value)?'),feature,'measurement',vent)
for name,cat in ventcategories.items():s3alias('ventilation',name,'s3.vent_'+name,cat,vent)
for name in ('air_t','air_rh','outside_t','outside_rh','co2'):
 for field in ('unit','timestamp','method','quality','source'):
  s3alias('ventilation',name+r'\.'+field,'rule3.reading_'+field,'timestamp' if field=='timestamp' else 'reading_metadata',vent)
for field in ('unit','timestamp','method','quality','source'):
 s3alias('ventilation',r'ppfd_series\[\d+\]\[1\]\.'+field,'rule3.reading_'+field,'timestamp' if field=='timestamp' else 'reading_metadata',vent)
s3alias('ventilation',r'ppfd_series\[\d+\]\[0\]','rule3.ppfd_sample_time','timestamp',vent)
for field in ('temp_10m','rh_10m'):s3alias('ventilation','forecast\.'+field,'rule3.forecast_'+field,'derived_prediction',vent)
for field,cat in [('provenance','reading_metadata'),('hazard_state','device_declaration'),('quality','reading_metadata'),('timestamp','timestamp'),('scope','scope_metadata'),('scope.farm','scope_metadata'),('scope.plot','scope_metadata'),('wind_speed_m_s','measurement'),('rain_mm','measurement')]:
 s3alias('ventilation',r'weather_safety\.'+re.escape(field),'s3.weather_'+field.replace('.','_'),cat,vent)
contracts['s3.weather_wind_speed_m_s']['quantity']='wind_speed'
contracts['s3.weather_wind_speed_m_s']['unit']='m/s'
contracts['s3.weather_rain_mm']['quantity']='rainfall'
contracts['s3.weather_rain_mm']['unit']='mm'
for row in s3_contract_coverage:
 if row['feature'] in ('s3.weather_wind_speed_m_s','s3.weather_rain_mm'):row['unit']=contracts[row['feature']]['unit']
for field in ('reported_state','reported_quality','last_transition_at','initialization_confirmed','last_command_attempt_at','awaiting_reconciliation','active_command_stale','active_ventilation_reasons','active_command','active_operations','position_trusted','last_confirmed_reported_state','legacy_reconciliation_pending'):
 cat='timestamp' if field.endswith('_at') else ('reading_metadata' if field=='reported_quality' else 'device_declaration')
 s3alias('ventilation',r'reported_state\.'+field,'s3.position_'+field,cat,vent)
for root in ('active_command','active_operations\[\d+\]'):
 for field in ('command_id','event_id','version','status'):
  s3alias('ventilation',r'reported_state\.'+root+r'\.'+field,'s3.position_operation_'+field,'device_declaration',vent)
s3alias('ventilation',r'reported_state\.active_ventilation_reasons\[\d+\]','s3.position_reason','device_declaration',vent)
for field in ('version','acknowledgment_deadline_s','movement_deadline_s','result_deadline_s','min_open_dwell_s','min_closed_dwell_s','min_transition_interval_s','anti_chatter_interval_s','hysteresis_band_c','open_temperature_c','close_temperature_c','states_supported','control_enabled','simulation','simulation_confirmed','status_allowed'):
 s3alias('ventilation',r'policy\.'+field,'s3.vent_policy_'+field,'safety_configuration',vent)
s3alias('ventilation',r'policy\.states_supported\[\d+\]','s3.vent_policy_states_supported','safety_configuration',vent)
for field in ('input_unit','output_unit','conversion','lux_to_ppfd_factor','spectrum_profile','status','calibration_reference','warning','samples_converted'):
 s3alias('ventilation',r'light_conversion_info\.'+field,'rule3.light_info_'+field,'scientific_configuration',vent)
for field in ('rule','status','missing','reasons','references','data_sources','details','details.targets','details.factors','details.forecast'):
 s3alias('ventilation',r'rule3_result\.'+re.escape(field),'s3.vent_rule3_'+field.replace('.','_'),'advisory_context',vent)
for field in ('missing','reasons','references','data_sources'):
 s3alias('ventilation',r'rule3_result\.'+field+r'\[\d+\]','s3.vent_rule3_'+field,'advisory_context',vent)
for field in ('t','rh'):
 s3alias('ventilation',r'rule3_result\.details\.targets\.'+field+r'(?:\[\d+\])?','s3.vent_rule3_target_'+field,'advisory_context',vent)
for field in ('temp','rh'):
 s3alias('ventilation',r'rule3_result\.details\.factors\.'+field,'s3.vent_rule3_factor_'+field,'advisory_context',vent)
for field in ('temp_10m','rh_10m'):
 s3alias('ventilation',r'rule3_result\.details\.forecast\.'+field,'rule3.forecast_'+field,'derived_prediction',vent)
for name in ('now','tank_max_age_s','low_tank_pct'):
 s3alias('water_source',name,'s3.water_arg_'+name,'timestamp' if name=='now' else 'safety_configuration','services.water_source.resolve_water_source')
# The lifecycle shares these exact climate/weather contracts with the
# controller but is independently guarded before replay/fingerprinting.
for row in tuple(s3_contract_coverage):
 if row['consumer']=='ventilation' and any(row['path_pattern'].startswith('^'+root) for root in ('air_t','air_rh','outside_t','outside_rh','weather_safety')):
  s3alias('vent_lifecycle',row['path_pattern'][1:-1],row['feature'],row['category'],'services.vent_simulation.VentSimulation.create_operation')
for name,cat in [('event_id','device_declaration'),('operation_id','device_declaration'),('expected_version','device_declaration'),('farm','scope_metadata'),('plot','scope_metadata'),('window','scope_metadata'),('crop','applicability_context'),('stage','applicability_context'),('environment','applicability_context'),('desired_state','device_declaration'),('manual_override_id','device_declaration'),('simulation','safety_configuration'),('simulation_confirmed','safety_configuration'),('now','timestamp'),('reported_state','device_declaration'),('reported_quality','reading_metadata'),('evidence_timestamp','timestamp'),('provenance','reading_metadata')]:
 s3alias('vent_lifecycle',name,'s3.vent_lifecycle_'+name,cat,
  'services.vent_simulation.VentSimulation.confirm_result' if name in ('reported_state','reported_quality','evidence_timestamp','provenance') else
  ('services.vent_simulation.VentSimulation.start_operation' if name in ('operation_id','expected_version') else 'services.vent_simulation.VentSimulation.create_operation'))
# Explicit additional lifecycle context and synthetic initialization evidence.
for name,cat in [('state','device_declaration'),('quality','reading_metadata'),('initialization_evidence','advisory_context'),('requested_position','device_declaration'),('operator','device_declaration'),('reason','advisory_context'),('duration_s','safety_configuration'),('override_id','device_declaration'),('evidence','advisory_context')]:
 s3alias('vent_lifecycle',name,'s3.vent_lifecycle_'+name,cat,'services.vent_simulation.VentSimulation.lifecycle',unit='s' if name=='duration_s' else None)
contracts['s3.vent_lifecycle_duration_s']['quantity']='duration'
for name,cat in [('provenance','reading_metadata'),('synthetic','advisory_context'),('synthetic_fixture','advisory_context')]:
 s3alias('vent_lifecycle',r'initialization_evidence\.'+name,'s3.vent_initialization_'+name,cat,'services.vent_simulation.VentSimulation.initialize_state')
for name,cat in [('event_id','device_declaration'),('farm','scope_metadata'),('plot','scope_metadata'),('max_daily_ml','safety_configuration'),('max_cycle_ml','safety_configuration'),('max_run_s','safety_configuration'),('nominal_flow_ml_per_min','safety_configuration'),('tolerance_pct','safety_configuration'),('reason','advisory_context'),('now','timestamp')]:
 s3alias('pump_policy',name,'s3.pump_policy_'+name,cat,'services.pump_simulation.PumpSimulation.set_policy')
# Improve audited water-source and synthetic-initialization descriptions without
# pretending that unaudited legacy validation is a universal field schema.
water_details = {
 'value': ('required for continuous tank mode', 'finite numeric 0..100, strictly above the effective low-tank threshold', 'missing/invalid/low level -> unknown or unavailable; no percentage inferred'),
 'unit': ('required for continuous tank mode', "explicit '%' string", 'missing or other unit -> unknown, never converted'),
 'timestamp': ('required for structured positive evidence', 'timezone-aware ISO timestamp or datetime, within configured age and future slack', 'missing/invalid/future -> unknown; stale -> stale'),
 'quality': ('required for structured positive evidence', "explicit 'ok' or 'healthy'", 'missing or unsuitable quality -> faulted'),
 'source': ('optional provenance in the implementation', 'retained as declared provenance, not authenticated', 'missing source does not itself block the existing resolver'),
 'state': ('required for single-float mode', "'open' or 'closed'", 'missing/invalid -> unknown'),
 'polarity': ('required for single-float mode', "'closed_when_sufficient' or 'closed_when_low'", 'missing/invalid -> unknown; never inferred'),
 'availability': ('required for network or alternative mode', 'explicit source-specific availability state', 'unavailable/unknown/faulted or invalid -> no positive availability'),
 'name': ('required for alternative mode', 'nonempty identity in SUPPORTED_ALTERNATIVE_NAMES', 'missing/unsupported -> unknown'),
}
vent_ast=ast.parse(Path('services/vent_simulation.py').read_text())
vent_class=next(n for n in vent_ast.body if isinstance(n,ast.ClassDef) and n.name=='VentSimulation')
vent_names={'initialize_state','create_operation','activate_override','release_override','acknowledge_operation','start_operation','mark_result_pending','confirm_result','fail_operation','cancel_operation','assess_operation_safety'}
vent_args={n.name:{a.arg for a in n.args.posonlyargs+n.args.args+n.args.kwonlyargs if a.arg!='self'} for n in vent_class.body if isinstance(n,ast.FunctionDef) and n.name in vent_names}
policy_units={'max_daily_ml':'mL','max_cycle_ml':'mL','max_run_s':'s','nominal_flow_ml_per_min':'mL/min','tolerance_pct':'%'}
for row in s3_contract_coverage:
 path=row['path_pattern'][1:-1].replace(r'\.', '.')
 if row['consumer']=='vent_lifecycle':
  root=re.match(r'^[a-z_]+',path).group(0)
  entries=['services.vent_simulation.VentSimulation.'+n for n in sorted(vent_args) if root in vent_args[n]]
  if entries:
   row['entry_point']=entries[0];row['actual_entry_points']=entries
 if row['consumer'] not in ('water_source','rule4_simulation','irrigation','pump_create','pump_transition') and (row['feature'].startswith('s3.water_') or row['feature']=='rule4.water_level' and 'water_source' in path):
  field=path.rsplit('.',1)[-1]
  if field in water_details:
   required,validation,missing=water_details[field]
   row['applicability']=required+' when '+path+' is used'
   row['validation']=validation+'; typed B3.1 evidence rejected without extraction'
   row['missing_behavior']=missing
   row['authority_restriction']='source declaration is unverified; neither availability nor typed evidence authorizes physical actuation'
   row['test']='tests/test_f02_b3_2_s3_r2.py::test_water_source_semantics_independent_oracle; tests/test_m3_d_water_source.py'
 if row['consumer']=='pump_policy' and path in policy_units:
  contracts[row['feature']]['unit']=policy_units[path]
# R3 weather validation is now assigned by the consumer-specific family
# functions at row creation, retaining the independently tested behavior.
# R4 water-source container contracts: common resolver branches, not readings.
# Root absence is caller-specific: simulation/workflow/create may select the
# separately supported water_level path; transition requires fresh start evidence.
water_container_contracts = {
 'water_source': ('object selecting tank, network or alternative', 'resolver returns unknown for missing/non-object; callers may instead use documented water_level'),
 'water_source.type': ('literal tank, network or alternative', 'missing or unsupported type returns unknown'),
 'water_source.tank': ('object required when type is tank; exactly one level_pct or float_switch key', 'missing/non-object or both/neither evidence branches return unknown'),
 'water_source.tank.level_pct': ('object required for continuous tank branch; value, unit, timestamp and quality checked by resolver', 'missing/non-object or invalid field returns unknown, stale, faulted or unavailable as applicable'),
 'water_source.tank.float_switch': ('object required for discrete tank branch; state, polarity, timestamp and quality checked by resolver', 'missing/non-object or invalid field returns unknown, stale, faulted or unavailable as applicable'),
 'water_source.network': ('object required when type is network; availability, timestamp and quality checked by resolver', 'missing/non-object or invalid field returns unknown, stale, faulted or unavailable as applicable'),
 'water_source.alternative': ('object required when type is alternative; name, availability, timestamp and quality checked by resolver', 'missing/non-object or invalid field returns unknown, stale, faulted or unavailable as applicable'),
}
water_prefixes={'rule4_simulation':'','irrigation':r'args\[0\].','pump_create':'irrigation.','pump_transition':'evidence.','water_source':''}
for row in s3_contract_coverage:
 consumer=row['consumer']; path=row['path_pattern'][1:-1].replace(r'\.', '.')
 prefix=water_prefixes.get(consumer)
 if consumer in ('water_source','rule4_simulation','irrigation','pump_create','pump_transition') or prefix is None or not path.startswith(prefix): continue
 key=path[len(prefix):]
 if key not in water_container_contracts: continue
 validation,missing=water_container_contracts[key]
 row.update(contract_family='water_source_container',representation='object or discriminator string as specified',
            applicability='conditional structured water source; branch selected by explicit type',
            validation=validation+'; typed B3.1 evidence rejected without extraction',
            missing_behavior=missing,
            authority_restriction='caller declaration, not physical verification or actuation; lifecycle uses server policy',
            test='tests/test_f02_b3_2_s3_r4.py::test_water_container_contracts; tests/test_m3_d_water_source.py')
# Exact generated engineering labels describe implementation order, not training provenance.
tomato=[f'window[{row}].{feature}' for row in range(6) for feature in raw]+[f'{feature}_{stat}' for feature in raw for stat in stats]
cucumber=[f'window[{row}].{feature}' for row in range(6) for feature in raw]+['time_sin','time_cos']+[f'{stat}.{feature}' for stat in ('d1','d3','d5','mean','std','slope') for feature in raw]
assert len(tomato)==120 and len(cucumber)==122
# Bounded S1 disposition is for software-only independent review; no other
# family or physical-authorization status changes.
s1 = {
 'disposition':'READY_FOR_INDEPENDENT_REVIEW',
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
  'coverage':'bounded R5 family ledger and independent path, schema and journey tests; not physical authorization'},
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
       'validator-accepted crop/stage names outside the checked-in profile remain unmapped')
ledger('rules.rule2_comprehensive._extract_weather_temperature','current weather temperature',
       'weather root or accepted nested current dictionary','conditional open-field criterion',
       'existing extractor and weather eligibility','typed input rejected, not physical proof',
       'preplanting early guard and evaluate_crops','tests/test_f02_b3_2_s1_r2.py',
       'complete independent audit of provider-carried context beyond checked source families remains open')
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
# Preserve the original eight representative records as historical R2 probes.
# Current family status is recorded separately in s1_contract_coverage.
for row in s1_ledger:
 row['remaining_gap'] = 'Historical R2 checkpoint; see R5 s1_contract_coverage and journey applicability for current bounded status'
# Initial R3 probes retained and extended below by independently checked families.
s1_family_probes = [
 ('rule1_value','rules.rule1_soil_analysis.analyze_soil','rule1','args[0].measurements.ph','measurement','finite scalar; pH','RANGES finite/range','missing reading','typed rejected','tests/test_f02_b3_2_s1.py'),
 ('rule2_reading','rules.rule2_comprehensive._soil_reading','rule2','soil_result.readings.ph.value','measurement','finite scalar; pH','quality and finite numeric','criterion insufficient','typed rejected','tests/test_f02_b3_2_s1.py'),
 ('rule2_soil_context','rules.rule2_comprehensive.assess_crop','rule2','soil_result.soil_context.growing_medium','structural_context','string; no unit','allowed media gate','optional if missing','non-measurement typed rejected','tests/test_f02_b3_2_s1_r3.py'),
 ('profile_method','rules.rule2_comprehensive._criterion_soil','rule2','args[0].crops.tomato.environments.open_field.measurements.ph.methods[0]','profile_measurement_method','nonempty string','validator methods','criterion missing or validator error','non-measurement typed rejected','tests/test_f02_b3_2_s1_r3.py'),
 ('profile_media','rules.rule2_comprehensive.assess_crop','rule2','args[0].crops.tomato.environments.open_field.allowed_media[0]','profile_applicability','nonempty string','validator and eligibility gate','validator error','non-measurement typed rejected','tests/test_f02_b3_2_s1_r3.py'),
 ('profile_bounds','rules.rule2_comprehensive._criterion_soil','rule2','args[0].crops.tomato.environments.open_field.measurements.ph.min','profile_threshold','finite numeric bound','interpretation-specific validation','criterion insufficient or validator error','not an observation; typed rejected','tests/test_f02_b3_2_s1_r3.py'),
 ('weather_provenance','services.weather_provider.weather_scoring_eligible','rule2','weather.provenance.source','weather_provenance','source string','weather provenance and freshness','unavailable or provisional','non-measurement typed rejected','tests/test_f02_b3_2_s1_r3.py'),
 ('weather_forecast','services.weather_provider._validate_hourly_forecast_entries','rule2','weather.hourly_forecast[0].temperature_2m','external_forecast','finite scalar; °C','unit, horizon and time checks','forecast entry omitted','typed rejected','tests/test_f02_b3_2_s1_r1.py'),
 ('greenhouse_observation','rules.greenhouse_observations.inspect_observation','rule2','environmental_observations.air_temperature.value','measurement','finite scalar; °C','quality/unit/sanity checks','missing or insufficient criterion','typed rejected','tests/test_f02_b3_2_s1.py'),
 ('nutrition','rules.nutrition_assessment.assess_nutrition','nutrition','structured_nutrients.phosphorus.value','structured_nutrient_evidence','structured nutrient value; method dependent','validate_nutrient','ineligible or missing','typed excluded; precedence retained','tests/test_f02_b3_2_s1_r1.py'),
 ('texture','rules.soil_texture.analyze_texture','texture','args[0].particle_size.sand_pct','soil_texture_evidence','finite percentage and provenance','texture fraction contract','classification unavailable','typed excluded','tests/test_f02_b3_2_s1_r1.py'),
]
s1_contract_coverage=[dict(family=f,consumer=fn,boundary_consumer=c,path=p,category=cat,expected_type_unit=t,
 validation=v,missing_behavior=miss,compatibility_disposition=d,executable_test=test)
 for f,fn,c,p,cat,t,v,miss,d,test in s1_family_probes]
# R5 finite family ledger: input families are drawn from the existing consumer
# code, validators and public workflow boundaries, not inferred from aliases.
# The separate R5 test inventory checks this declaration and its mappings.
for row in s1_contract_coverage:
 row.update(required_optional_conditional={
  'rule1_value':'optional in Rule1; four soil fields determine preplanting completeness',
  'rule2_reading':'conditional on profile criterion',
  'rule2_soil_context':'optional; growing medium gates applicability',
  'profile_method':'conditional on validator and criterion',
  'profile_media':'conditional by crop and environment',
  'profile_bounds':'conditional on criterion interpretation',
  'weather_provenance':'conditional for weather eligibility',
  'weather_forecast':'optional advisory forecast',
  'greenhouse_observation':'optional; greenhouse criterion dependent',
  'nutrition':'optional; structured entry takes precedence',
  'texture':'optional; all fractions required to classify',
 }[row['family']], entry_point=row['consumer'], final_disposition='IMPLEMENTED_AND_VERIFIED')
 # Replace historical file references with executable test nodes.
 row['executable_test']={
  'rule1_value':'tests/test_f02_b3_2_s1.py::test_generated_rule1_fields_and_regression_code_ranges',
  'rule2_reading':'tests/test_f02_b3_2_s1.py::test_known_paths_are_anchored_and_raw_distinct',
  'rule2_soil_context':'tests/test_f02_b3_2_s1_r3.py::test_non_measurement_disposition',
  'profile_method':'tests/test_f02_b3_2_s1_r4.py::test_dynamic_grammar_equals_finite_independent_rule2_schema',
  'profile_media':'tests/test_f02_b3_2_s1_r4.py::test_checked_in_leaf_corpus_agrees_with_structured_resolution',
  'profile_bounds':'tests/test_f02_b3_2_s1_r4.py::test_valid_interpretations_and_optional_fields',
  'weather_provenance':'tests/test_f02_b3_2_s1_r3.py::test_non_measurement_disposition',
  'weather_forecast':'tests/test_f02_b3_2_s1_r3.py::test_weather_consumer_field_families_against_actual_wind_contract',
  'greenhouse_observation':'tests/test_f02_b3_2_s1.py::test_rule2_greenhouse_observation_paths',
  'nutrition':'tests/test_f02_b3_2_s1_r1.py::test_structured_rejection_preserves_precedence_with_bare_and_raw',
  'texture':'tests/test_f02_b3_2_s1_r1.py::test_texture_typed_input_does_not_suppress_soil_or_nutrition',
 }[row['family']]

def r5_family(family, consumer, entry, boundary, path, category, type_unit, requirement, validation, missing, decision, test, disposition='IMPLEMENTED_AND_VERIFIED'):
 s1_contract_coverage.append(dict(family=family,consumer=consumer,entry_point=entry,
  boundary_consumer=boundary,path=path,category=category,expected_type_unit=type_unit,
  required_optional_conditional=requirement,validation=validation,missing_behavior=missing,
  compatibility_disposition=decision,executable_test=test,final_disposition=disposition))
R5='tests/test_f02_b3_2_s1_r5.py::'
R1='tests/test_f02_b3_2_s1_r1.py::'
R2='tests/test_f02_b3_2_s1_r2.py::'
R3='tests/test_f02_b3_2_s1_r3.py::'
R4='tests/test_f02_b3_2_s1_r4.py::'
rule1_fn='rules.rule1_soil_analysis.analyze_soil'; rule2='rules.rule2_comprehensive.assess_crop'
pre='services.preplanting_service.evaluate_preplanting'; mon='api.unified_workflow._result'; green='rules.backend_adapter.evaluate_request'
# family, function, entry point, mapping boundary, concrete probe, semantic class,
# field type/unit, conditionality, validator, missing behavior, decision, test.
rows=[
 ('rule1_raw',rule1_fn,rule1_fn,'rule1','args[0].raw_registers.0x0007','legacy_raw_register','numeric raw register; engineering unit unknown','optional; only if corresponding measurement absent','pinned Rule1 raw mapping and range','absent reading missing; invalid numeric raises','typed unavailable; suppress rejected matching fallback',R2+'test_optional_auxiliary_unknown_units_are_isolated','EXPLICIT_UNAVAILABLE_HANDLING_VERIFIED'),
 ('rule1_context',rule1_fn,rule1_fn,'rule1','args[0].timestamp','source_metadata_or_context','ISO timestamp; max age seconds; source/mode/context strings','optional, timestamps default now','Rule1 timestamp, age and NPK mode validation','invalid/future raises; stale quality marked','typed metadata rejected, not authentication',R1+'test_s1_context_and_moisture_metadata_are_field_specific'),
 ('rule1_protocol',rule1_fn,rule1_fn,'rule1','args[0].modbus.baud','legacy_protocol_metadata','caller-declared protocol metadata','optional','Rule1 passes supplied metadata through','legacy defaults; no hardware confirmation','typed metadata rejected',R5+'test_rule1_and_rule2_finite_mappings'),
 ('rule2_reading_metadata',rule2,'components.team_rule2.rule2_comprehensive_v3.rule2_comprehensive_v3.evaluate','rule2','soil_result.readings.ec.unit','reading_metadata','unit/method/quality/source/time/confidence metadata','conditional on reading','_soil_reading and _criterion_soil','missing/invalid or stale unscored','non-measurement rejected, no source authentication',R5+'test_rule1_and_rule2_finite_mappings'),
 ('rule2_auxiliary',rule2,pre,'rule2','soil_result.readings.tds.value','auxiliary_measurement','salinity/TDS sensor unit unknown','optional informational only','Rule1 and Rule2 informational classifiers','missing or invalid stays unavailable','no inferred physical quantity or crop score',R2+'test_optional_auxiliary_unknown_units_are_isolated','EXPLICIT_UNAVAILABLE_HANDLING_VERIFIED'),
 ('rule2_method',rule2,pre,'rule2','measurement_methods.ec','measurement_method_declaration','declared method string','optional; criterion dependent','existing EC and moisture compatibility tables','not comparable insufficient or provisional','method claim is not a measurement',R5+'test_ec_method_declarations_are_never_physical_authority'),
 ('rule2_conversion',rule2,pre,'rule2','soil_result.readings.soil_moisture.conversion_basis','conversion_prerequisite','bulk density and documented conversion claim','conditional for gravimetric method','_bulk_density_kg_m3 and _conversion_documented','without prerequisites non-comparable','typed prerequisite rejected; no physical calibration',R3+'test_documented_gravimetric_requirements_are_existing_engine_policy','EXPLICIT_UNAVAILABLE_HANDLING_VERIFIED'),
 ('rule2_result_metadata',rule2,pre,'rule2','soil_result.npk_interpretation.mode','soil_result_metadata','status, completeness, invalid and NPK mode metadata','optional','Rule1 result/Rule2 classifiers','missing context not invented','typed context rejected',R5+'test_rule1_and_rule2_finite_mappings'),
 ('rule2_selection','rules.rule2_comprehensive.evaluate_crops',pre,'rule2','stage','selection_context','environment/crop/stage/period selector','conditional by profile and environment','existing Rule2 selectors','missing stage/daypart unscored','non-measurement selector',R4+'test_actual_v3_wrapper_rejects_typed_configuration_before_invoke'),
 ('rule2_season_region',rule2,pre,'rule2','context.planting_intent_validation.mismatch_reason','season_region_context','date/intent/month/region and source context','optional advisory context','_season_region_block','missing context stays unknown','non-measurement caller context',R3+'test_non_measurement_disposition'),
 ('profile_metadata',rule2,pre,'rule2','args[0].crops.tomato.metadata.display_name','profile_metadata','crop metadata and identifiers','validator dependent','validate_profiles and evaluate_crops','invalid profile rejected; absent optional fields not inferred','configuration, not measurement',R4+'test_dynamic_grammar_equals_finite_independent_rule2_schema'),
 ('profile_descriptor',rule2,pre,'rule2','args[0].crops.tomato.environments.open_field.measurements.ph.unit','profile_measurement_descriptor','unit/interpretation and descriptive notes','criterion dependent','profile_validator interpretation and criterion','unsupported or absent criterion insufficient','configuration, not observation',R4+'test_dynamic_grammar_equals_finite_independent_rule2_schema'),
 ('profile_measurement_media',rule2,pre,'rule2','args[0].crops.tomato.environments.open_field.measurements.ph.media[0]','profile_measurement_applicability','criterion medium list','conditional by criterion','profile validator and allowed medium checks','absent constraint follows existing criterion','configuration not measurement',R4+'test_dynamic_grammar_equals_finite_independent_rule2_schema'),
 ('profile_provenance',rule2,pre,'rule2','args[0].crops.tomato.environments.open_field.measurements.ph.reference_ids[0]','profile_measurement_provenance','references/status/review metadata','optional or criterion dependent','profile_validator reference check','missing or unknown reference validation warning/error','not physical source verification',R4+'test_dynamic_grammar_equals_finite_independent_rule2_schema'),
 ('profile_anchors',rule2,pre,'rule2','args[0].crops.tomato.environments.open_field.measurements.ph.value','profile_measurement_threshold','numeric anchors, values and tolerance','conditional by interpretation','existing profile validator and criterion','missing required anchors invalid or insufficient','threshold, not sensor data',R4+'test_valid_interpretations_and_optional_fields'),
 ('profile_air',rule2,pre,'rule2','args[0].crops.tomato.environments.greenhouse.environmental_requirements.air.vegetative.day.t[0]','profile_air_threshold','temperature/RH bound pair','conditional greenhouse stage/period','profile validator and air criterion','missing stage or period unscored','threshold is non-measurement',R4+'test_dynamic_grammar_equals_finite_independent_rule2_schema'),
 ('profile_environment',rule2,pre,'rule2','args[0].crops.tomato.environments.greenhouse.environmental_requirements.co2_ppm.min','profile_environmental_threshold','CO2 and DLI numeric thresholds','conditional greenhouse','profile validator and criterion','missing criterion insufficient','threshold is non-measurement',R4+'test_dynamic_grammar_equals_finite_independent_rule2_schema'),
 ('profile_weather_bound',rule2,pre,'rule2','args[0].crops.tomato.environments.open_field.weather.temperature_c.optimal[0]','profile_weather_threshold','temperature bounds °C','conditional open field','profile weather criterion','missing threshold insufficient','threshold is not an observation',R4+'test_dynamic_grammar_equals_finite_independent_rule2_schema'),
 ('profile_weather_metadata',rule2,pre,'rule2','args[0].crops.tomato.environments.open_field.weather.temperature_c.unit','profile_weather_metadata','unit/note/reference context','optional','profile validator and weather criterion','missing source not verified','non-measurement configuration',R4+'test_dynamic_grammar_equals_finite_independent_rule2_schema'),
 ('profile_reference','rules.profile_validator.validate_profiles',pre,'rule2','args[0].schema_version','reference_metadata','schema version and reference metadata','conditional','profile_validator reference checks','missing/incomplete references not verified','caller configuration; no scientific approval',R4+'test_dynamic_reference_id_with_delimiter_is_a_single_structured_key'),
 ('observation_metadata','rules.greenhouse_observations.inspect_observation',pre,'rule2','environmental_observations.air_temperature.unit','reading_metadata','quality and unit metadata','conditional greenhouse observation','inspect_observation unit and quality','invalid/missing observation unscored','non-measurement metadata',R3+'test_non_measurement_disposition'),
 ('observation_context','rules.greenhouse_observations.inspect_observation',pre,'rule2','environmental_observations.stage','structural_context','stage/period selector','conditional greenhouse','existing air criterion','missing context unscored','non-measurement',R5+'test_rule1_and_rule2_finite_mappings'),
 ('weather_current_metadata','services.weather_provider.weather_scoring_eligible',pre,'rule2','weather.unit_verified','weather_current_metadata','source/unit/status/freshness metadata','conditional weather','weather_scoring_eligible','missing, stale or unverified not scored','metadata unverified, not physical authority',R5+'test_rule1_and_rule2_finite_mappings'),
 ('weather_forecast_metadata','services.weather_provider._validate_hourly_forecast_entries',pre,'rule2','weather.hourly_forecast[0].wind_speed_ms_unit','weather_forecast_metadata','forecast time/unit metadata','optional','existing forecast validator','invalid entry excluded','non-measurement',R3+'test_weather_consumer_field_families_against_actual_wind_contract'),
 ('weather_aux','services.weather_provider.weather_subfields_validated',pre,'rule2','weather.wind_speed_ms','external_weather_observation','humidity, precipitation, wind scalar in declared units','optional advisory','weather subfield unit and range validators','invalid values unavailable','unknown physical semantics unavailable',R3+'test_unknown_weather_quantity_does_not_invent_training_semantics','EXPLICIT_UNAVAILABLE_HANDLING_VERIFIED'),
 ('nutrition_metadata','rules.nutrition_assessment.validate_nutrient',pre,'nutrition','structured_nutrients.nitrogen.measurement_basis','nutrient_metadata','unit, method, verification, source, time, basis and sample metadata','conditional by mode','validate_nutrient and _supporting_evidence','incomplete metadata ineligible','non-measurement; typed structured entry unavailable, no fallback',R4+'test_nutrient_and_texture_metadata_are_distinct_from_values'),
 ('texture_provenance','rules.soil_texture.analyze_texture',pre,'texture','args[0].particle_size.provenance','texture_provenance','caller provenance string','optional','analyze_texture','unverified user-supplied if absent','caller claim never verified lab',R4+'test_nutrient_and_texture_metadata_are_distinct_from_values'),
 ('texture_context','rules.soil_texture.analyze_texture',pre,'texture','args[0].soil_type','structural_context','declared soil label/medium strings','optional','texture and medium normalization','unknown/absent never inferred','non-measurement',R5+'test_texture_declared_context_is_not_measurement'),
 ('preplanting_context',pre,pre,'preplanting','args[0].environment','structural_context','environment/crop/stage/farm/plot and season selectors','environment required; others conditional','evaluate_preplanting existing checks','invalid environment rejected; missing optional not inferred','non-measurement',R4+'test_preplanting_capability_schema_has_exact_non_measurement_contracts'),
 ('preplanting_capability','services.greenhouse_structural_context.validate_greenhouse_capability',pre,'preplanting','args[0].greenhouse_capability.roof_coverage_percent','structural_context','declared capability number/string/bool','optional greenhouse only','CAPABILITY_FIELDS and _check','absent not assumed; invalid raises','advisory context only',R4+'test_preplanting_capability_schema_has_exact_non_measurement_contracts'),
 ('preplanting_soil',rule1_fn,pre,'rule1','soil.measurements.ph','measurement','soil core and optional; direct/nested/raw','soil object required, numeric fields optional; four core completeness','Rule1, shared separator, active Rule2, nutrition and texture','core typed rejected; optional unavailable; no fallback','assessed copies and no control/disease invocation',R1+'test_actual_consumer_inputs_are_assessed_copies'),
 ('monitoring_soil',rule1_fn,mon,'rule1','soil.measurements.ph','measurement','same shared soil families','conditional monitoring soil','Rule1 plus nutrition/texture assessed copy','no soil -> awaiting sensor; optional isolated','Rule2 not invoked',R3+'test_six_journeys_use_shared_optional_isolation'),
 ('greenhouse_soil',rule1_fn,green,'greenhouse_request','args[0].context.soil_analysis.measurements.ph','measurement','same shared soil families','optional greenhouse soil, required safety separate','backend optional separator and registered Rule1','absent Rule1 skipped; typed core rejected','Rule3/Rule4 independent; no nutrition/texture invocation',R2+'test_valid_backend_optional_evidence_preserves_other_rule_execution'),
]
for row in rows:r5_family(*row)
# Six authorized workflows; integration tests exercise common separation once
# per entry point and all six actual workflow paths without a Cartesian product.
s1_journey_applicability=[]
for environment in ('open_field','greenhouse'):
 for scenario in ('recommend_crop','plant_selected_crop','monitor_existing_crop'):
  monitoring=scenario=='monitor_existing_crop'
  s1_journey_applicability.append({'environment':environment,'scenario':scenario,
   'entry_point':'api.unified_workflow._result',
   'rule1':'direct monitoring' if monitoring else 'registered via preplanting',
   'rule2':'not applicable in monitoring' if monitoring else 'active v3 via preplanting',
   'nutrition':'assessed optional', 'texture':'assessed optional',
   'control_disease':'independent monitoring applicability' if monitoring else 'not invoked in preplanting',
   'executable_test':'tests/test_f02_b3_2_s1_r3.py::test_six_journeys_use_shared_optional_isolation',
   'disposition':'IMPLEMENTED_AND_VERIFIED'})
s1_boundary_non_applicability=[
 {'boundary':'monitoring','component':'rule2','disposition':'NOT_APPLICABLE_WITH_REASON','reason':'monitoring executes direct Rule1 and not Rule2'},
 {'boundary':'preplanting','component':'control and disease','disposition':'NOT_APPLICABLE_WITH_REASON','reason':'preplanting does not execute irrigation control or disease'},
 {'boundary':'direct greenhouse backend','component':'nutrition and texture','disposition':'NOT_APPLICABLE_WITH_REASON','reason':'adapter strips those inputs and does not call these components'}]
# S2 inventory is transcribed from the actual input validators, two pipelines,
# Rule3 adapter and B3.1 contracts. It is not derived from alias matches. A
# separate test owns the independent expected vocabulary and path probes.
s2_contract_coverage=[]
s2_inventory_limit={
 'Tair':'one BME280 intended indoor; not commissioned',
 'Rhair':'one BME280 intended indoor; not commissioned',
 'CO2air':'MQ135 is not verified CO2; no approved CO2 sensor established',
 'VentLee':'servo command is not confirmed vent position',
 'Ventwind':'servo command is not confirmed vent position',
 'Tout':'one BME280 cannot simultaneously measure outside and inside',
 'Rhout':'one BME280 cannot simultaneously measure outside and inside',
 'Windsp':'no verified wind sensor in inventory',
 'Rain':'no verified rain sensor in inventory',
 'Iglob':'BH1750 lux is not global irradiance; no radiation sensor verified',
}
for name in ('Tair','Rhair','CO2air','VentLee','Ventwind','Tout','Rhout','Windsp','Rain','Iglob'):
 c=contracts[name]
 s2_contract_coverage.append(dict(family='raw_'+name,consumer='preprocessing.data_validator.DataValidator.validate',
  entry_point='models.prediction_pipeline.PredictionPipeline.predict / models.cucumber_prediction_pipeline.CucumberPredictionPipeline.predict',
  path='readings[0..5].'+name,category='raw_climate_measurement' if c['quantity'] else 'unknown_training_semantics',
  required_optional_conditional='required in each reading',type_unit_shape=f"{c['quantity'] or 'unknown semantics'}; {c['unit'] or 'unit not established'}; 6x10 ordered scalar",
  validation_transformation='DataValidator finite bounds/cadence; no imputation; legacy preprocessing',
  source_method='legacy/caller sources unverified; typed B3.1 evidence never model eligible',
  time_location='five-minute cadence ±6 seconds; scope and physical freshness not authenticated',
  training_semantics='not established' if c['quantity'] is None else 'documented feature/unit; physical training provenance not established',
  inventory_availability=s2_inventory_limit[name],missing_incompatible='missing or incompatible feature rejects model input',
  compatibility_decision='typed evidence unavailable, original retained; legacy scalar explicitly unverified',
  executable_test='tests/test_f02_b3_2_s2.py::test_raw_contract_independent_of_matrix',
  final_disposition='EXPLICIT_UNAVAILABLE_HANDLING_VERIFIED'))

def s2row(family,consumer,entry,path,category,requirement,type_unit,validation,source,time,training,inventory,missing,decision,test,disposition='IMPLEMENTED_AND_VERIFIED'):
 s2_contract_coverage.append(dict(family=family,consumer=consumer,entry_point=entry,path=path,category=category,
  required_optional_conditional=requirement,type_unit_shape=type_unit,validation_transformation=validation,
  source_method=source,time_location=time,training_semantics=training,inventory_availability=inventory,
  missing_incompatible=missing,compatibility_decision=decision,executable_test=test,final_disposition=disposition))
S2='tests/test_f02_b3_2_s2.py::'
rows2=[
 ('history','preprocessing.feature_compatibility.assess_climate_window','data_collection.data_buffer.DataBuffer.add_reading / api.app._ingest_reading','six chronological rows + per-source timestamps/profile','history_quality','required','six rows, five minutes ±6s; latest cycle age <=600s','buffer cadence and validator; comparison 120s source skew','claims do not authenticate source','farm/plot scope comparison; timestamp aware; future policy consumer specific','not established','single BME cannot supply both locations','invalid/missing history unavailable','typed original retained; no extraction',S2+'test_climate_window_wrappers_and_time_profile_diagnostics','EXPLICIT_UNAVAILABLE_HANDLING_VERIFIED'),
 ('tomato_engineering','preprocessing.feature_engineering.FeatureEngineering.transform','models.prediction_pipeline.PredictionPipeline.predict','scaled 6x10 -> 60 raw + 60 statistics','derived_model_features','required','120 float CatBoost, GRU 1x6x10','scaler transform; mean/std/min/max/change/rate in feature order','legacy scalar, not physical provenance','six cadenced rows','opaque training provenance not established','fixed artifacts, no additional hardware','shape/nonfinite rejected','typed never becomes scalar',S2+'test_engineered_feature_order_and_scaling_contract'),
 ('tomato_output','models.prediction_pipeline.PredictionPipeline.predict','api.app.run_cycle','Predicted_Tair / Predicted_Tair_CatBoost / Predicted_Rhair','model_output','required on successful forecast','temperature °C; humidity %RH','persistence primary; CatBoost diagnostic; GRU inverse humidity; output bounds','frozen models only','10-minute horizon','no physical validation claim','model only, sensor evidence unresolved','bad/nonfinite output rejects cycle','legacy scalar unverified', 'tests/test_m3_b_real_models.py::test_tomato_climate_real_pipeline_loads_and_predicts'),
 ('cucumber_engineering','models.cucumber_prediction_pipeline.CucumberPredictionPipeline._feature_vector','models.cucumber_prediction_pipeline.CucumberPredictionPipeline.predict','60 flat + two cyclical + d1/d3/d5/mean/std/slope','derived_model_features','required','122 features; 6x10 input','raw window then ordered stats','frozen models only','last aware timestamp and 10-minute horizon','opaque Column_n names do not prove semantics','no extra hardware','wrong shape/cadence rejected','legacy scalar unverified', 'tests/test_f02_b3_2_matrix.py::test_matrix_climate_order_and_engineering_match_actual_contract'),
 ('cucumber_output','models.cucumber_prediction_pipeline.CucumberPredictionPipeline.predict','models.crop_model_router.CropModelRouter.predict','Tair / RHair mean of three deltas','model_output','required on successful forecast','temperature °C; humidity %RH','LightGBM, XGBoost, ExtraTrees; mean delta plus current; finite output bounds','frozen 122-feature artifacts','ten-minute horizon','no physical validation claim','model only; sensor evidence unresolved','bad/nonfinite output rejects','legacy scalar unverified','tests/test_cucumber_prediction_pipeline.py::test_cucumber_real_artifact_load_and_prediction'),
 ('routing','models.crop_model_router.CropModelRouter.predict','api.app.run_cycle','crop-selected model','applicability_context','required','enabled crop identifier','registry loads selected crop only','no crop fallback','scope context not authentication','not a measurement','tomato and cucumber only as configured','unknown crop unavailable','no unrelated-model fallback','tests/test_f02_b3_2_feature_compatibility.py::test_unsupported_crop_model_does_not_block_real_independent_rule4'),
 ('rule3_air','rules.rule3_dynamic.assess_greenhouse','rules.backend_adapter.assess_greenhouse','air_t / air_rh','physical_measurement','required for temperature/humidity factors','Reading °C / %RH','check_reading; profile stage/daypart','BME280 driver-compensated claim unverified','Rule3 max age 600s','no commissioning claim','one intended BME280','missing/wrong unit/stale insufficient','typed unavailable, no physical authority','tests/test_f02_b3_2_consumer_adapters.py::test_backend_rule_wrappers_block_nested_typed_reading_before_registry'),
 ('rule3_outside','rules.rule3_dynamic.assess_greenhouse','rules.backend_adapter.evaluate_request','outside_t / outside_rh','physical_measurement','optional','Reading °C / %RH','check_reading; advisory outside comparison','outside not substitute for indoor','Rule3 max age 1800s','no provenance proof','single BME cannot provide both','missing outside disables associated advice','typed unavailable','tests/test_f02_b3_2_feature_compatibility.py::test_window_scope_cadence_and_same_bme_are_diagnostic_only','EXPLICIT_UNAVAILABLE_HANDLING_VERIFIED'),
 ('rule3_co2','rules.rule3_dynamic.assess_greenhouse','rules.backend_adapter.evaluate_request','co2','physical_measurement','optional','Reading ppm','check_reading and crop limits','MQ135 not verified CO2','Rule3 max age 900s','no physical source verification','no verified CO2 in inventory','missing invalid insufficient','typed unavailable','tests/test_f02_b3_2_feature_compatibility.py::test_quantity_and_unit_are_not_interchangeable','EXPLICIT_UNAVAILABLE_HANDLING_VERIFIED'),
 ('lux_ppfd','rules.light_conversion.convert_lux_series_to_ppfd','rules.backend_adapter.evaluate_request','lux_series / ppfd_series','light_measurement','optional','lux -> estimated µmol/m²/s using explicit spectrum factor','finite nonnegative, unit, profile and quality validation','experimental spectral conversion, not measured PPFD','aware sample times','no verified physical spectral fit','BH1750 lux only','missing/mixed/incompatible rejected or insufficient','not Iglob, typed evidence unavailable','tests/test_f02_b3_2_matrix.py::test_lux_ppfd_irradiance_and_dli_are_distinct_no_authority','EXPLICIT_UNAVAILABLE_HANDLING_VERIFIED'),
 ('dli','rules.rule3_dynamic.compute_dli','rules.backend_adapter.assess_greenhouse','ppfd_series / ppfd_log','derived_light','optional','trapezoid mol/m²/day; minimum 90% coverage','existing max gap, rejected interval and unit checks','calculated evidence, not verified PAR','aware day interval and chronology','no physical claim','no approved PAR sensor','incomplete day gives no final light judgment','typed unavailable','tests/test_f02_b3_1_sensor_math.py::test_full_civil_day_dli_gaps_quality_and_duplicates','EXPLICIT_UNAVAILABLE_HANDLING_VERIFIED'),
 ('vpd','rules.rule3_dynamic._vpd_kpa_air_estimate','rules.rule3_dynamic.assess_greenhouse','air_t + air_rh','derived_air_vpd','conditional on valid air T/RH','kPa air estimate, not leaf VPD','frozen Rule3 formula distinct from FAO reference','requires unverified temperature and humidity','aligned source context required by reference policy','no leaf temperature or target proof','one BME280 intended indoor only','missing input yields no diagnostic','not control authority','tests/test_f02_b3_1_sensor_math.py::test_sm02_reference_vpd_is_not_rule3_formula','EXPLICIT_UNAVAILABLE_HANDLING_VERIFIED'),
 ('rule3_forecast','rules.rule3_dynamic._validate_forecast','rules.backend_adapter.evaluate_request','config.forecast.temp_10m / rh_10m','derived_forecast','optional','model output °C / %RH','finite and Rule3 sanity envelope','legacy model prediction only, not physical observation','ten-minute forecast','model training semantics remain bounded','depends on complete climate history','absent or invalid advisory unavailable','typed unavailable, no actuation',S2+'test_rule3_context_and_forecast_mappings','INCOMPLETE_WITH_REPRODUCTION'),
 ('rule3_context','rules.rule3_dynamic.assess_greenhouse','rules.backend_adapter.assess_greenhouse','crop / stage / local_dt / ppfd_log / profile_file','applicability_context','crop/stage/local time required','strings / aware datetime / configuration','profile, daypart and stage validators','caller-declared configuration, not measurement','local time and scope unverified','not training input','no device inference','unknown crop/stage insufficient or rejected','typed metadata rejected',S2+'test_rule3_context_and_forecast_mappings','INCOMPLETE_WITH_REPRODUCTION'),
 ('rule3_device','rules.rule3_dynamic._build_action','rules.backend_adapter.evaluate_request','config.devices.{vent,fan}.{readable,healthy,state,last_changed_at}','device_context','optional','declared state/bools/time','existing safety interlocks','declaration is not confirmed device position','timezone-aware change time','not a training feature','servo command is not verified position','missing/unhealthy blocks action','typed metadata rejected; no actuation',S2+'test_rule3_context_and_forecast_mappings','INCOMPLETE_WITH_REPRODUCTION'),
 ('rule3_soil','rules.rule3_dynamic.assess_greenhouse','rules.backend_adapter.evaluate_request','soil_result.status','advisory_context','optional','Rule1 Result status','existing Rule1 assessed copy and status','declared result not a physical authorization','Rule1 time policy','not training input','ZTS-3002 unverified','not supplied -> not assessed','typed evidence unavailable','tests/test_light_conversion.py::test_backend_passes_rule1_soil_status_into_rule3'),
 ('workflow','api.unified_workflow._result','api.unified_workflow._result','greenhouse monitor / independent Rule4','workflow_applicability','conditional','greenhouse monitor opt-in','six-sample buffer, route and explicit unavailable','no added ingestion or authentication','per farm/plot buffer','not training provenance','fixed inventory only','missing history -> awaiting; known model unavailable -> explicit unavailable','independent Rule4/disease continue where permitted','tests/test_f02_b3_2_feature_compatibility.py::test_unavailable_climate_does_not_suppress_independent_rule4'),
]
for row in rows2:s2row(*row)
# The six prior S2 checkpoint gaps are closed only for the explicitly audited
# current signature and the supported request representations, not future code.
for row in s2_contract_coverage:
 if row['family'] in ('rule3_outside','rule3_co2','lux_ppfd','rule3_forecast','rule3_context','rule3_device'):
  row['final_disposition']='EXPLICIT_UNAVAILABLE_HANDLING_VERIFIED'
  row['compatibility_decision']='supported positional/keyword paths classified; typed evidence rejected with original identity and no authority'
  row['executable_test']='tests/test_f02_b3_2_s2_r1.py::test_all_rule3_parameters_reject_typed_evidence_before_invoke'
# Independent tests compare these names and semantics with the verified active
# callable and transcribed concrete paths; this generated catalog is not oracle.
s2_rule3_parameters = [
 {'parameter':name,'semantic_category':category,'contract_test':'tests/test_f02_b3_2_s2_r1.py::test_all_rule3_parameters_reject_typed_evidence_before_invoke',
  'path_test':'tests/test_f02_b3_2_s2_r1.py::test_independent_paths_categories_signature_and_supported_representations',
  'disposition':'EXPLICIT_UNAVAILABLE_HANDLING_VERIFIED'}
 for name,category in [('crop','applicability_context'),('stage','applicability_context'),('local_dt','timestamp'),
 ('air_t','measurement'),('air_rh','measurement'),('ppfd_series','measurement'),('co2','measurement'),
 ('soil_result','advisory_context'),('outside_t','measurement'),('forecast','derived_prediction'),
 ('devices','device_declaration'),('now','timestamp'),('outside_rh','measurement'),
 ('ppfd_log','scientific_configuration'),('profile_file','scientific_configuration'),
 ('light_conversion_info','scientific_configuration')]]
s2_journey_applicability=[{'environment':e,'scenario':sc,
 'climate_rule3':'applicable only when greenhouse monitoring explicitly requests climate cycle' if (e,sc)==('greenhouse','monitor_existing_crop') else 'not applicable',
 'reason':'existing workflow routing; preplanting never invokes climate/control and open-field monitoring is weather-context only',
 'executable_test':'tests/test_six_journey_contracts.py',
 'disposition':'IMPLEMENTED_AND_VERIFIED' if (e,sc)==('greenhouse','monitor_existing_crop') else 'NOT_APPLICABLE_WITH_REASON'}
 for e in ('open_field','greenhouse') for sc in ('recommend_crop','plant_selected_crop','monitor_existing_crop')]
m={'schema':'f02-b3-2-feature-contracts/1','status':'PARTIAL_NOT_COMPLETE_NOT_AUTHORITY', 'limitations':['Only explicitly listed aliases are integrated; nested configuration, all rule paths, disease preprocessing and full workflows remain unverified.','Model-derived names document current code order, not proof of opaque training semantics.','No field grants model, device or physical authority.'], 'raw_climate_order':raw,'climate_window':conf['input'], 'tomato_catboost_code_order':tomato,'cucumber_ensemble_code_order':cucumber,'rule1_numeric_fields':[x['feature'] for x in rule1['features']], 's1_soil_and_suitability':s1, 's1_coverage_ledger':s1_ledger, 's1_contract_coverage':s1_contract_coverage, 's2_contract_coverage':s2_contract_coverage, 's2_rule3_parameters':s2_rule3_parameters, 's3_rule4_parameters':s3_rule4_parameters, 's3_contract_coverage':s3_contract_coverage, 's3_simulation_profile_fields':s3_simulation_profile_fields, 's2_journey_applicability':s2_journey_applicability, 's1_journey_applicability':s1_journey_applicability, 's1_boundary_non_applicability':s1_boundary_non_applicability, 'dynamic_profile_grammar':dynamic_profile_grammar, 'family_dispositions':{'soil_and_suitability':'READY_FOR_INDEPENDENT_REVIEW', 'overall':'PARTIAL'}, 'contracts':contracts,'path_aliases':aliases}
output = json.dumps(m, indent=2, ensure_ascii=False) + '\n'
path = Path('config/f02_b3_2_feature_contracts.json')
if sys.argv[1:] == ['--check']:
 if path.read_text(encoding='utf-8') != output:
  raise SystemExit('partial matrix differs from generated output')
elif not sys.argv[1:]:
 path.write_text(output, encoding='utf-8')
else:
 raise SystemExit('usage: generate_f02_b3_2_partial_matrix.py [--check]')
