"""CP02B-R2A tests: fixture semantics, catalogue-wide HTTP exercise and the 19 negative controls.

These tests qualify the *synthetic mock adapter* only. They make no backend, device or production
claim and they do not assert R2/CP02B completion.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'conformance'))
sys.path.insert(0, str(ROOT / 'mock'))

import audit_cp02b_r2a  # noqa: E402
import catalog_runner_cp02b_r2a  # noqa: E402
import validate_cp02b_r2a  # noqa: E402

CONTROL_IDS = [record[0] for record in validate_cp02b_r2a.CONTROLS]


@pytest.fixture(scope='session')
def audit_report():
    return audit_cp02b_r2a.audit(root=ROOT, source='worktree')


@pytest.fixture(scope='session')
def catalog_report():
    return catalog_runner_cp02b_r2a.run(ROOT)


@pytest.fixture(scope='session')
def controls_report():
    return validate_cp02b_r2a.run()


def test_fixture_semantics_consistent(audit_report):
    assert audit_report['verdict'] == 'CONSISTENT', audit_report['findings']
    assert audit_report['fixture_count'] == 263
    assert audit_report['schema_valid_count'] == 263
    assert audit_report['semantically_consistent_count'] == 263
    assert audit_report['inconsistent_fixture_count'] == 0
    assert audit_report['defect_count'] == 0
    assert audit_report['contract_count'] == 27
    assert audit_report['cross_fixture_conflicts'] == []


def test_fixture_catalog_complete(audit_report):
    contracts = {record['contract_id'] for record in audit_report['fixtures']}
    assert len(contracts) == 27


def test_http_catalog_qualified(catalog_report):
    assert catalog_report['verdict'] == 'CATALOG_HTTP_QUALIFIED'
    assert catalog_report['active_catalog_count'] == 263
    assert catalog_report['baseline_catalog_count'] == 263
    assert catalog_report['contracts_in_catalog'] == 27
    assert catalog_report['http_attempted_count'] == 263
    assert catalog_report['http_not_executed_count'] == 0
    assert catalog_report['http_failed_count'] == 0
    assert catalog_report['http_expected_outcome_pass_count'] \
        + catalog_report['http_replay_only_count'] == 263
    assert catalog_report['schema_validated_response_count'] == 263
    assert catalog_report['observed_fixture_count'] == 9
    assert catalog_report['observed_replay_pass_count'] == 9
    assert catalog_report['server_exit_code'] == 0
    assert catalog_report['server_port_released'] is True


def test_every_entry_has_a_disposition(catalog_report):
    for record in catalog_report['results']:
        assert record['verdict'] in ('PASS', 'REPLAY_ONLY', 'FAIL', 'NOT_EXECUTED')
        assert record['actual_status'] is not None
        if record['verdict'] == 'REPLAY_ONLY':
            assert 'positive fixture' in record['reason']
        if record['verdict'] == 'PASS':
            assert record['response_schema_result'] == 'PASS'
            assert record['semantic_result'] == 'PASS'


def test_variant_coverage(catalog_report):
    variants = catalog_report['variants']
    assert sum(variants.values()) == 263
    assert variants['success'] == 54 and variants['pending'] >= 1
    assert variants['failure'] > 0 and variants['unavailable'] > 0


@pytest.mark.parametrize('control_id', CONTROL_IDS)
def test_negative_control(controls_report, control_id):
    record = next(item for item in controls_report['controls']
                  if item['control_id'] == control_id)
    assert record['result'] == 'PASS', json.dumps(record, indent=2)[:1200]


def test_control_count(controls_report):
    assert controls_report['control_count'] == 19
    assert controls_report['control_pass_count'] == 19
    assert controls_report['control_fail_count'] == 0


def test_protocol_error_schema_is_separate():
    schema = json.loads((ROOT / 'mock/protocol-error-schema.json').read_text(encoding='utf-8'))
    assert schema['$id'] == 'urn:agrisense:p2:mock:protocol-error:1.0.0'
    assert schema['properties']['mock_protocol']['properties']['classification']['const'] \
        == 'MOCK_PROTOCOL_ONLY'
    codes = set(schema['properties']['error']['properties']['code']['enum'])
    assert len(codes) == 12
    assert schema['properties']['provenance']['properties']['live_fallback_used']['const'] is False
    contract_codes = set()
    index = json.loads((ROOT / 'contracts/proposed/contract-index.json').read_text(encoding='utf-8'))
    for contract in index['contracts']:
        contract_codes.update(contract['failure_codes'])
        contract_codes.update(contract.get('unavailable_codes') or [])
    assert not (codes & contract_codes), 'protocol codes must never be reused as contract codes'


def test_observed_fixtures_untouched():
    import validate_cp02b_r1b as r1b
    immutable = r1b.check_current_immutability(r1b.Context(ROOT))
    assert immutable['current_fixtures'] == 9
    assert immutable['openapi_sha256'] == \
        '8c86923bf41a9c2d5d220ca948dafe1fb1dc46c963aa5a8faeda5089df431cf8'
    assert immutable['production_eligible_routes'] == 0
