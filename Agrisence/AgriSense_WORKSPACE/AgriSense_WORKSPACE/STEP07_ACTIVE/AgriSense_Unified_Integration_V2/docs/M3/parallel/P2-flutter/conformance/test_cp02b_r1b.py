"""CP02B-R1B conformance tests: one positive run and thirteen isolated semantic negatives.

Each negative copies the package to a temporary directory, introduces exactly one semantic defect, re-derives the
transfer inventory and the artifact manifest so the hash-level items stay consistent, and asserts that exactly one
verification item fails. `r1a_invariants` has no negative here: it re-runs the R1A validator, whose own suite
(`test_cp02b_r1a.py`) already carries its negatives.

Run with `PYTHONDONTWRITEBYTECODE=1 pytest -p no:cacheprovider conformance/test_cp02b_r1b.py`.
"""
import importlib.util
import json
import shutil
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location('r1b_validator', Path(__file__).with_name('validate_cp02b_r1b.py'))
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)

FIXTURE = 'fixtures/proposed/G02-PUMP-INTENT-V1__success__happy_path.json'


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write_json(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def package_files(root):
    return {p.relative_to(root).as_posix() for p in root.rglob('*')
            if p.is_file() and '__pycache__' not in p.parts and not p.name.endswith('.pyc')}


def copy_package(tmp_path):
    root = tmp_path / 'P2-flutter'
    shutil.copytree(v.ROOT, root, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    return root


def refresh_manifest(root):
    """Make the artifact manifest describe every file of the package (all but itself)."""
    files = package_files(root) - {v.ARTIFACT_MANIFEST}
    artifacts = []
    for rel in sorted(files):
        data = (root / rel).read_bytes()
        artifacts.append({'path': rel, 'bytes': len(data), 'sha256': v.sha256_bytes(data),
                          'git_blob': v.git_blob(data)})
    path = root / v.ARTIFACT_MANIFEST
    manifest = load(path)
    manifest['artifacts'] = artifacts
    manifest['artifact_count'] = len(artifacts)
    manifest['total_bytes_excluding_manifest'] = sum(a['bytes'] for a in artifacts)
    write_json(path, manifest)


def repackage(root):
    """Re-derive the entry-to-package transfer inventory and then the artifact manifest."""
    baseline = v.entry_baseline()
    files = package_files(root)
    entries = []
    for rel in sorted((set(baseline) | files) - set(v.INVENTORY_EXCLUDED)):
        if rel in files and rel not in baseline:
            operation, data = 'added', (root / rel).read_bytes()
        elif rel in baseline and rel not in files:
            operation, data = 'deleted', v.git_blobs([baseline[rel]])[baseline[rel]]
        else:
            data = (root / rel).read_bytes()
            if v.git_blob(data) == baseline[rel]:
                continue
            operation = 'modified'
        entries.append({'path': rel, 'operation': operation, 'bytes': len(data),
                        'sha256': v.sha256_bytes(data), 'git_blob': v.git_blob(data)})
    path = root / v.TRANSFER_INVENTORY
    inventory = load(path)
    inventory['entries'] = entries
    inventory['file_count'] = len(entries)
    inventory['counts'] = {name: sum(e['operation'] == name for e in entries)
                           for name in ('added', 'modified', 'deleted')}
    write_json(path, inventory)
    refresh_manifest(root)


def reseal_fixture(root, rel, fixture):
    """Write an edited proposed fixture with a recomputed integrity hash and update its fixture-manifest entry."""
    path = root / rel
    without = {key: value for key, value in fixture.items() if key != 'integrity'}
    fixture['integrity']['sha256'] = v.sha256_bytes(v.canonical(without))
    write_json(path, fixture)
    manifest_path = root / 'fixtures/proposed/fixture-manifest.json'
    manifest = load(manifest_path)
    entry = next(e for e in manifest['fixtures'] if e['path'] == rel)
    data = path.read_bytes()
    entry['bytes'] = len(data)
    entry['sha256'] = v.sha256_bytes(data)
    entry['integrity_sha256'] = fixture['integrity']['sha256']
    write_json(manifest_path, manifest)


# ---------------------------------------------------------------------------
# Negative mutations: each introduces exactly one semantic defect
# ---------------------------------------------------------------------------

def mutate_schema_flag(root):
    path = root / 'schemas/proposed/G02-PUMP-INTENT-V1/success.json'
    schema = load(path)
    schema['x-production-approved'] = True
    write_json(path, schema)


def mutate_contract_method(root):
    path = root / 'contracts/proposed/contract-index.json'
    index = load(path)
    contract = index['contracts'][0]
    contract['method'] = 'GET' if contract['method'] != 'GET' else 'POST'
    write_json(path, index)


def mutate_safety_constant(root):
    path = root / 'schemas/proposed/G02-VENT-INTENT-V1/success.json'
    schema = load(path)
    window = schema['properties']['data']['properties']['window']['properties']
    window['client_direct_actuation_permitted'] = {'type': 'boolean'}
    write_json(path, schema)


def mutate_fixture_marker(root):
    fixture = load(root / FIXTURE)
    fixture['synthetic_provenance']['note'] += ' OBSERVED_RUNTIME_RESPONSE'
    reseal_fixture(root, FIXTURE, fixture)


def mutate_fixture_body(root):
    fixture = load(root / FIXTURE)
    fixture['response']['body']['data'] = 'NOT_AN_OBJECT'
    reseal_fixture(root, FIXTURE, fixture)


def mutate_field_type(root):
    matrix_path = root / 'contracts/SCREEN_FIELD_BINDING_MATRIX.json'
    matrix = load(matrix_path)
    binding = next(b for b in matrix['bindings']
                   if b['source_kind'] == 'FUTURE_PROPOSED' and b['proposed_type'] == 'string')
    binding['proposed_type'] = 'integer'
    write_json(matrix_path, matrix)
    requirements_path = root / 'contracts/proposed/FIELD_REQUIREMENTS.json'
    requirements = load(requirements_path)
    record = next(r for r in requirements['fields']
                  if r['screen_id'] == binding['screen_id'] and r['mapping_key'] == binding['mapping_key'])
    record['proposed_type'] = 'integer'
    write_json(requirements_path, requirements)


def mutate_resolution_outcome(root):
    path = root / 'evidence/cp02b-r1b/field-resolution-report.json'
    report = load(path)
    field = next(f for f in report['fields'] if f['outcome'] == 'D')
    field['outcome'] = 'B'
    field['outcome_label'] = report['outcomes']['B']['label']
    write_json(path, report)


def mutate_matrix_runtime_flag(root):
    path = root / 'contracts/SCREEN_FIELD_BINDING_MATRIX.json'
    matrix = load(path)
    matrix['r1b']['runtime_verified'] = True
    write_json(path, matrix)


def mutate_current_schema(root):
    entry = load(root / 'schemas/current/schema-manifest.json')['schemas'][0]
    path = root / 'schemas/current' / entry['path']
    schema = load(path)
    schema['x-r1b-negative-control'] = True
    write_json(path, schema)


def mutate_status_next_action(root):
    path = root / 'STATUS.json'
    status = load(path)
    status['next_action'] = 'NONE'
    write_json(path, status)


def mutate_manifest_total(root):
    path = root / v.ARTIFACT_MANIFEST
    manifest = load(path)
    manifest['total_bytes_excluding_manifest'] += 1
    write_json(path, manifest)


def mutate_transfer_operation(root):
    repackage(root)
    path = root / v.TRANSFER_INVENTORY
    inventory = load(path)
    entry = next(e for e in inventory['entries'] if e['operation'] == 'added')
    entry['operation'] = 'modified'
    write_json(path, inventory)
    refresh_manifest(root)


def mutate_entry_identity(root):
    path = root / 'evidence/cp02b-r1b/entry-integrity-record.json'
    record = load(path)
    record['expected_entry_tree'] = '0' * 40
    write_json(path, record)


# (item, defect, mutation, expected message fragment, re-derive inventory and manifest after the mutation)
NEGATIVES = [
    ('schema_package', 'proposed schema flagged as production approved', mutate_schema_flag,
     'proposed schema flag', True),
    ('contract_index', 'contract method differs from the screen contract', mutate_contract_method,
     'differs from the screen contract', True),
    ('safety_boundaries', 'vent intent no longer pins client_direct_actuation_permitted to false',
     mutate_safety_constant, 'client_direct_actuation_permitted must be False', True),
    ('segregation', 'proposed fixture carries an observed-runtime marker', mutate_fixture_marker,
     'observed-runtime marker', True),
    ('fixtures', 'proposed fixture body violates its response schema', mutate_fixture_body,
     'fixture response body invalid', True),
    ('field_ownership', 'proposed field type disagrees with its schema', mutate_field_type,
     'proposed field type differs from the schema', True),
    ('unresolved_resolution', 'mutation-only field reclassified as a listed read', mutate_resolution_outcome,
     'outcome B requires a listed GET operation', True),
    ('matrix_metadata', 'matrix claims runtime verification of the proposed package', mutate_matrix_runtime_flag,
     'runtime verification claimed', True),
    ('current_immutability', 'current schema changed', mutate_current_schema, 'current schema changed', True),
    ('docs_sync', 'status next action is stale', mutate_status_next_action, 'status next action is stale', True),
    ('artifact_manifest', 'artifact manifest total is wrong', mutate_manifest_total,
     'artifact manifest total bytes mismatch', False),
    ('transfer_inventory', 'transfer inventory records a wrong operation', mutate_transfer_operation,
     'transfer inventory hash mismatch', False),
    ('entry_integrity', 'entry record names a wrong entry tree', mutate_entry_identity,
     'entry identity changed', True),
]


def test_positive_package():
    result = v.validate()
    failed = {name: item['error'] for name, item in result['items'].items() if not item['ok']}
    assert result['ok'], failed
    assert result['verification_items'] == 14
    measured = {name: item['measured'] for name, item in result['items'].items()}
    assert measured['schema_package']['schema_count'] == 128
    assert measured['fixtures']['fixtures'] == 263
    assert measured['field_ownership'] == {'fields': 61, 'resolved_in_r1b': 18}
    assert measured['unresolved_resolution']['outcomes'] == {'A': 4, 'B': 9, 'C': 1, 'D': 11, 'E': 4, 'F': 7}
    assert measured['r1a_invariants']['counts'] == v.EXPECTED_COUNTS
    assert measured['current_immutability']['production_eligible_routes'] == 0


def test_negative_matrix():
    assert len(NEGATIVES) == 13
    assert len(v.CHECKS) == 14
    assert {negative[0] for negative in NEGATIVES} == {name for name, _ in v.CHECKS} - {'r1a_invariants'}


@pytest.mark.parametrize('item,defect,mutate,message,repackage_after', NEGATIVES, ids=[n[0] for n in NEGATIVES])
def test_isolated_semantic_negative(item, defect, mutate, message, repackage_after, tmp_path):
    root = copy_package(tmp_path)
    mutate(root)
    if repackage_after:
        repackage(root)
    result = v.validate(root)
    failed = {name: entry['error'] for name, entry in result['items'].items() if not entry['ok']}
    assert set(failed) == {item}, f'{defect}: expected only {item} to fail, got {failed}'
    assert message in failed[item]
