"""Regenerate/check the explicitly partial diagnostic matrix, not authority."""
import os
import sys
import json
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
 for consumer in consumers: aliases.append({'consumer':consumer,'pattern':pattern,'feature':feature})
for f in soil:
 alias(['rule1','rule2'],rf'(?:^|\.){f}(?:\.value)?$',None) # filled below
 aliases[-2]['feature']='rule1.'+f;aliases[-1]['feature']='rule2.'+f
for n in ('nitrogen','phosphorus','potassium'):
 alias(['rule1'],rf'(?:^|\.){n}(?:\.value)?$','rule1.reported_'+n);alias(['rule2'],rf'(?:^|\.){n}(?:\.value)?$','rule2.'+n)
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
m={'schema':'f02-b3-2-feature-contracts/1','status':'PARTIAL_NOT_COMPLETE_NOT_AUTHORITY', 'limitations':['Only explicitly listed aliases are integrated; nested configuration, all rule paths, disease preprocessing and full workflows remain unverified.','Model-derived names document current code order, not proof of opaque training semantics.','No field grants model, device or physical authority.'], 'raw_climate_order':raw,'climate_window':conf['input'], 'tomato_catboost_code_order':tomato,'cucumber_ensemble_code_order':cucumber,'rule1_numeric_fields':[x['feature'] for x in rule1['features']], 'contracts':contracts,'path_aliases':aliases}
output = json.dumps(m, indent=2, ensure_ascii=False) + '\n'
path = Path('config/f02_b3_2_feature_contracts.json')
if sys.argv[1:] == ['--check']:
 if path.read_text(encoding='utf-8') != output:
  raise SystemExit('partial matrix differs from generated output')
elif not sys.argv[1:]:
 path.write_text(output, encoding='utf-8')
else:
 raise SystemExit('usage: generate_f02_b3_2_partial_matrix.py [--check]')
