"""S3-R4 independent, bounded water-source container contract checks.

The expectations below are transcribed from resolve_water_source and its
callers, independently of the generator. They are not a complete S3 oracle.
"""
import copy
import re
from datetime import datetime, timezone

import pytest
from preprocessing.feature_compatibility import _consumer_feature, _feature_matrix
from services.water_source import resolve_water_source

PREFIXES = {
    'water_source': 'water_source',
    'rule4_simulation': 'water_source',
    'irrigation': 'args[0].water_source',
    'pump_create': 'irrigation.water_source',
    'pump_transition': 'evidence.water_source',
}
CONTAINERS = ('', '.type', '.tank', '.tank.level_pct', '.tank.float_switch', '.network', '.alternative')


def check_container_bindings(matrix):
    rows = matrix['s3_contract_coverage']
    for consumer, prefix in PREFIXES.items():
        for suffix in CONTAINERS:
            path = prefix + suffix
            matches = [r for r in rows if r['consumer'] == consumer and re.fullmatch(r['path_pattern'], path)]
            assert len(matches) == 1, (consumer, path, len(matches))
            row = matches[0]
            expected = 's3.water_water_source' + suffix.replace('.', '_')
            assert row['feature'] == expected
            assert row['category'] == 'advisory_context'
            assert row.get('contract_family') == 'water_source_container'
            assert matrix['contracts'][expected]['category'] == 'advisory_context'
            aliases = [a for a in matrix['path_aliases'] if consumer == a['consumer'] and re.fullmatch(a['pattern'], path)]
            assert len(aliases) == 1 and aliases[0]['feature'] == expected, (consumer, path, aliases)
    return True


def test_water_container_contracts():
    matrix = _feature_matrix()
    assert check_container_bindings(matrix)
    for consumer, prefix in PREFIXES.items():
        assert _consumer_feature(consumer, prefix + '.unrelated') == consumer + '.unmapped_input'


@pytest.mark.parametrize('mutation', ['row_removed', 'family', 'category', 'feature', 'alias_removed', 'alias_ambiguous'])
def test_water_container_oracle_detects_mutations(mutation):
    matrix = copy.deepcopy(_feature_matrix())
    rows = matrix['s3_contract_coverage']
    row = next(r for r in rows if r['consumer'] == 'water_source' and r['path_pattern'] == '^water_source$')
    if mutation == 'row_removed': rows.remove(row)
    elif mutation == 'family': row['contract_family'] = 'measurement'
    elif mutation == 'category': row['category'] = 'measurement'
    elif mutation == 'feature': row['feature'] = 's3.water_water_source_type'
    else:
        a = next(a for a in matrix['path_aliases'] if 'water_source' == a['consumer'] and a['pattern'] == '^water_source$')
        if mutation == 'alias_removed': matrix['path_aliases'].remove(a)
        else: matrix['path_aliases'].append(copy.deepcopy(a))
    with pytest.raises(AssertionError): check_container_bindings(matrix)


@pytest.mark.parametrize('spec', [None, {}, {'type':'invalid'}, {'type':'tank'}, {'type':'network'},
    {'type':'alternative'}, {'type':'tank','tank':{}},
    {'type':'tank','tank':{'level_pct':{},'float_switch':{}}}])
def test_actual_water_container_missing_and_ambiguous_fail_closed(spec):
    result = resolve_water_source(spec, now=datetime(2025, 1, 1, tzinfo=timezone.utc))
    assert result['ok'] is False and result['status'] == 'unknown'
