"""CP02 authorization + membership core controls (bounded synthetic fixture).

Classification: PROPOSED_BOUNDED_CANDIDATE / NOT_PRODUCTION_AUTHENTICATION /
NOT_SHARED_API_IMPLEMENTATION.

Each parametrized case runs one control from ``cp02_cases`` against a fresh
disposable SQLite fixture. A denial must:
  * return the exact expected internal reason class (and corresponding
    non-disclosing public view);
  * leave the protected-domain digest unchanged;
  * record exactly one immutable audit row.
An allow case must return the expected reason class and record exactly one
audit row. These are bounded synthetic controls mapped to restored P5-T01..T07
(and auxiliary checks), never a full P5 control PASS.
"""
from __future__ import annotations

import pytest

from scripts.parallel.p5_storage_auth import cp02_cases as cases
from scripts.parallel.p5_storage_auth import cp02_interface as it


@pytest.mark.parametrize('name', cases.ALL_CASE_NAMES)
def test_cp02_case_matches_expected_reason_and_audits(name):
    record = cases.run_case_full(name)
    assert record['case'] == name
    assert record['reason_class'] == record['expected_reason'], (
        f"{name}: got {record['reason_class']} expected {record['expected_reason']}")
    assert record['audit_rows_added'] == 1, f"{name}: decision must append exactly one audit row"
    assert record['audit_row'] is not None
    assert record['audit_matches_decision'] is True, (
        f"{name}: persisted audit must be the truthful final decision "
        f"(outcome={record['audit_row']['outcome']}, "
        f"reason={record['audit_row']['reason_class']})")
    # The public view is non-disclosing and never leaks the internal reason.
    assert set(record['public_view']).issubset({'allowed', 'error', 'value'})
    if record['expected_reason'] != it.ALLOW:
        assert record['allowed'] is False
        assert record['public_view']['error'] in (
            it.PUBLIC_UNAUTHENTICATED, it.PUBLIC_FORBIDDEN, it.PUBLIC_INVALID_REQUEST)
        assert 'reason_class' not in record['public_view']
        assert record['domain_unchanged'] is True, f'{name}: refusal mutated protected state'
        if 'value' in record['public_view']:
            assert record['public_view']['value'] is None
    else:
        assert record['allowed'] is True
        assert record['public_view']['allowed'] is True


def test_cp02_all_cases_collected_and_unique():
    assert len(cases.ALL_CASE_NAMES) == len(set(cases.ALL_CASE_NAMES))
    assert len(cases.ALLOW_CASES) > 0
    assert len(cases.DENIAL_CASES) > 0
    # Every denial case declares a non-ALLOW expected reason.
    for name in cases.DENIAL_CASES:
        assert cases.CASES[name]['expected_reason'] != it.ALLOW


def test_cp02_cases_are_grouped_by_restored_controls():
    prefixes = {name.split('_', 1)[0] for name in cases.ALL_CASE_NAMES}
    assert {'t01', 't02', 't03', 't04', 't05', 't06', 't07', 'aux'}.issubset(prefixes)


@pytest.mark.parametrize('name', cases.ALLOW_CASES)
def test_cp02_allow_case_positive_control(name):
    """Independent positive control per exercised permission/boundary."""
    record = cases.run_case_full(name)
    assert record['allowed'] is True
    assert record['reason_class'] == it.ALLOW
    if record['op'] in ('list', 'export', 'paginate', 'history'):
        assert record['value_summary'] is not None
