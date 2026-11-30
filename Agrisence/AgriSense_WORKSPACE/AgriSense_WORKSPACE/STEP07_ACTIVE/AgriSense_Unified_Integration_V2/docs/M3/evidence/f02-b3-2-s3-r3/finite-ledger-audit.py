"""Read-only audit; exact target expectations transcribed from consumers.

Not a claim of complete consumer coverage: generic rows are printed explicitly.
"""
import collections,json,re
from pathlib import Path
m=json.loads(Path('config/f02_b3_2_feature_contracts.json').read_text())
rows=m['s3_contract_coverage']
generic=[r for r in rows if r['validation'].startswith('legacy input follows ') or r['missing_behavior'].startswith('existing ')]
print('rows=',len(rows),'generic=',len(generic))
print('generic_by_consumer=',dict(collections.Counter(r['consumer'] for r in generic)))
checks=[('rule4_simulation','dose.wait_s','rule4.dose_wait_s','dose_configuration','required finite non-negative number in seconds','missing or invalid wait rejects the simulation decision'),('ventilation','weather_safety.hazard_state','s3.weather_hazard_state','device_declaration','explicit clear, adverse or unknown hazard state; only clear is eligible','missing, invalid, adverse or unknown blocks weather eligibility')]
for consumer,path,feature,category,validation,missing in checks:
    matches=[r for r in rows if r['consumer']==consumer and re.fullmatch(r['path_pattern'],path)]
    assert len(matches)==1
    row=matches[0]
    assert (row['feature'],row['category'],row['validation'],row['missing_behavior'])==(feature,category,validation,missing)
    print('verified example:',consumer,path,feature,category)
print('Partial-only; passing text checks do not prove runtime eligibility or completeness.')
