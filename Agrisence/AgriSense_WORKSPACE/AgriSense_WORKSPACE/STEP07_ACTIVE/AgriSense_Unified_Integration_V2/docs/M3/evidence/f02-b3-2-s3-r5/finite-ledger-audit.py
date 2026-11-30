"""R5 finite progress/completion audit: strict by default, not a text oracle.

Independent exhaustive checks presently cover only the explicitly documented
pump-policy and historical water-container examples. Other families remain
unestablished even where older descriptions are non-generic.
"""
import argparse
import collections
import json
import runpy
import sys
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument('--report', action='store_true', help='print incomplete inventory without treating incompleteness as process failure')
args = parser.parse_args()
m=json.loads(Path('config/f02_b3_2_feature_contracts.json').read_text())
rows=m['s3_contract_coverage']
generic=[r for r in rows if r['validation'].startswith('legacy input follows ') or r['missing_behavior'].startswith('existing ')]
unassigned=[r for r in rows if not r.get('contract_family')]
sys.path.insert(0,str(Path('tests').resolve()))
runpy.run_path('tests/test_f02_b3_2_s3_r4.py')['check_container_bindings'](m)
r5=runpy.run_path('tests/test_f02_b3_2_s3_r5.py')
r5['check_policy_contract_oracle'](m)
r5['check_water_source_contract_oracle'](m)
r5['check_simulation_contract_oracle'](m)
r5['check_greenhouse_contract_oracle'](m)
print('S3_ROWS=',len(rows));print('S3_GENERIC_SUPPORTED_CONTRACT_ROWS=',len(generic));print('ROWS_WITHOUT_EXPLICIT_FAMILY=',len(unassigned))
print('INDEPENDENTLY_CHECKED_FAMILIES=direct_greenhouse_simulation_water_source_pump_policy_plus_water_container_paths')
print('S3_UNMAPPED_SUPPORTED_FAMILIES=UNESTABLISHED');print('S3_AMBIGUOUS_SUPPORTED_MAPPINGS=UNESTABLISHED')
for consumer in sorted({r['consumer'] for r in rows}):
    subset=[r for r in rows if r['consumer']==consumer]
    print(f"{consumer} total={len(subset)} generic={sum(r in generic for r in subset)} unassigned={sum(r in unassigned for r in subset)}")
    for r in subset:
        if r in generic or r in unassigned:
            print('  UNRESOLVED', r['path_pattern'], 'generic' if r in generic else 'prior-description-no-independent-family')
print('STRICT_COMPLETION=FAIL; unestablished whole-consumer oracle')
if not args.report: raise SystemExit(1)
