"""Read-only S3 ledger completeness and accepted-S1/S2 diff audit."""
import collections, json, subprocess
path = 'config/f02_b3_2_feature_contracts.json'
old = json.loads(subprocess.check_output(['git', 'show', '9018e36:./'+path]))
now = json.load(open(path))
for key in ('s1_contract_coverage','s2_contract_coverage','s1_coverage_ledger',
            'dynamic_profile_grammar','s1_soil_and_suitability',
            's1_journey_applicability','s2_journey_applicability','climate_window','raw_climate_order'):
    print(key, 'UNCHANGED' if old.get(key) == now.get(key) else 'CHANGED')
changed = [key for key in old['contracts'] if old['contracts'][key] != now['contracts'][key]]
print('changed preexisting contract keys:', changed)
print('removed aliases:', sum(row not in now['path_aliases'] for row in old['path_aliases']))
rows = now['s3_contract_coverage']
generic = [r for r in rows if r['validation'].startswith('legacy input follows ') or r['missing_behavior'].startswith('existing ')]
print('S3 ledger rows:',len(rows),'generic validation or missing descriptions:',len(generic))
print('by consumer:',dict(collections.Counter(r['consumer'] for r in generic)))
for name,path in [('rule4_simulation','^dose\\.wait_s$'),('ventilation','^weather_safety\\.hazard_state$')]:
    row=next(r for r in rows if r['consumer']==name and r['path_pattern']==path)
    print('example:',name,path,'validation=',row['validation'],'missing=',row['missing_behavior'])
