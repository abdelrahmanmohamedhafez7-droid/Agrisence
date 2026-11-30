"""S3-R4 partial audit: independent only for explicitly checked families."""
from collections import Counter
import json
from pathlib import Path
import runpy
import sys

m = json.loads(Path('config/f02_b3_2_feature_contracts.json').read_text())
rows = m['s3_contract_coverage']
generic = [r for r in rows if r['validation'].startswith('legacy input follows ') or r['missing_behavior'].startswith('existing ')]
print('S3_ROWS=', len(rows))
print('S3_GENERIC_SUPPORTED_CONTRACT_ROWS=', len(generic))
for consumer in sorted(set(r['consumer'] for r in rows)):
    print(consumer, 'total=', sum(r['consumer'] == consumer for r in rows), 'generic=', sum(r['consumer'] == consumer for r in generic))
# The oracle has explicitly transcribed expected roots and categories from the
# service and callers. This checks only those container bindings and aliases.
sys.path.insert(0, str(Path('tests').resolve()))
ns = runpy.run_path('tests/test_f02_b3_2_s3_r4.py')
ns['check_container_bindings'](m)
print('INDEPENDENT_WATER_CONTAINER_BINDINGS=35/35')
print('UNMAPPED_SUPPORTED_FAMILIES=NOT_FULLY_AUDITED')
print('AMBIGUOUS_SUPPORTED_MAPPINGS=NOT_FULLY_AUDITED')
print('A zero generic count alone would not prove coverage.')
