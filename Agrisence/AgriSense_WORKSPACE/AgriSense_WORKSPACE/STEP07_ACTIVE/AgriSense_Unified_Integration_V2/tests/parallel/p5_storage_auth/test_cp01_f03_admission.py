"""CP01 executable controls — F03 caller-authority admission + command ledger.

These tests exercise the ALREADY ACCEPTED F03 boundary (``admit`` +
``ledger.submit`` + ``schema.provision``) on isolated fixtures. ``admit`` is
explicitly not authentication; ``FixtureAuthorization`` is explicitly not real
pump/ventilation authority. Results are synthetic bounded verification only.
"""
from __future__ import annotations

import pytest

from scripts.parallel.p5_storage_auth import cp01_f03_admission as admission

DENIAL_CASE_NAMES = (
    'credential_shaped_token',
    'credential_shaped_password',
    'unresolved_raw_tenant',
    'malformed_scope_dict',
    'missing_authorization',
    'wrong_authorization_type',
    'unresolved_claim_field',
    'cross_scope_resource',
)


def test_cp01_f03_positive_resolved_scope_and_fixture_reaches_ledger():
    record = admission.run_positive()
    assert record['outcome'] == 'recorded'
    assert record['disposition'] == 'AUTHORIZED'
    assert record['authorization_provenance'] == 'fixture'
    assert record['outbox_intents'] == 1
    assert record['ledger_rows'] == 1
    assert record['admitted_scope'] == ['simulation', 'sim', 'p5-tenant', 'p5-farm', 'p5-plot']
    assert record['resource_key'] == 'v1:["p5-farm","p5-plot"]'


def test_cp01_f03_denial_all_cases_refused_without_ledger_mutation():
    records = admission.run_denials()
    assert {r['case'] for r in records} == set(DENIAL_CASE_NAMES)
    for record in records:
        assert record['refused'] is True, f'{record["case"]} not refused: {record}'
        assert record['state_unchanged'] is True, (
            f'{record["case"]} mutated ledger state: {record}')


@pytest.mark.parametrize('case', DENIAL_CASE_NAMES)
def test_cp01_f03_denial_individual_case(case):
    records = {r['case']: r for r in admission.run_denials()}
    record = records[case]
    assert record['refused'] is True
    assert record['state_unchanged'] is True
