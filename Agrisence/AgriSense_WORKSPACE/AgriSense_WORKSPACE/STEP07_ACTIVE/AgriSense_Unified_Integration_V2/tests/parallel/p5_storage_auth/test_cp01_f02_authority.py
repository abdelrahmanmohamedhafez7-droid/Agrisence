"""CP01 executable controls — F02 managed synthetic principal/session authority.

These tests exercise the ALREADY ACCEPTED F02 primitives
(``ManagedSimulation`` + ``Registry`` + ``Sessions``) in disposable synthetic
``/tmp`` sandboxes. This is SYNTHETIC BOUNDED AUTHORITY VERIFICATION, not real
authenticated-user readiness and not a production identity store.
"""
from __future__ import annotations

import pytest

from scripts.parallel.p5_storage_auth import cp01_f02_authority as authority


def test_cp01_f02_positive_trusted_context_reaches_primitive():
    record = authority.run_positive()
    assert record['boot']['node_id'] == 'p5-node'
    assert record['boot']['new_session'] == 'p5-session-1'
    assert record['authority']['node_id'] == 'p5-node'
    assert record['authority']['session_id'] == 'p5-session-1'
    assert record['authority']['credential_version'] == 1
    assert record['authority']['binding_revision'] == 1
    assert record['audit_actor'] == 'synthetic-principal:p5-principal'


@pytest.mark.parametrize('case', authority.DENIAL_CASE_NAMES)
def test_cp01_f02_denial_refused_without_mutation(case):
    record = authority.run_denial(case)
    assert record['case'] == case
    assert record['refused'] is True, f'{case} was not refused: {record}'
    assert record['state_unchanged'] is True, f'{case} mutated logical state: {record}'


def test_cp01_f02_denial_all_cases_collected():
    records = authority.run_denials()
    assert {r['case'] for r in records} == set(authority.DENIAL_CASE_NAMES)
    assert all(r['refused'] for r in records)
    assert all(r['state_unchanged'] for r in records)


def test_cp01_f02_bounded_revocation_invalidates_and_survives_restart():
    record = authority.run_revocation_bounded()
    assert record['session_state_after_revocation'] == 'revoked'
    assert record['invalidation_audit_rows'] == 1
    assert record['refused_authorize_before_restart'] is True
    assert record['refused_reconnect_after_restart'] is True
    assert record['refused_authorize_after_restart'] is True
