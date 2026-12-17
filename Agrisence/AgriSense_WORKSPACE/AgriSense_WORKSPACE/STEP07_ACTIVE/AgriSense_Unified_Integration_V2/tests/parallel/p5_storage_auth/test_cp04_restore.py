"""CP04 revocation and restore trust conservation (cases A–E).

Directive 04 §16: a revocation inside the backed-up snapshot is preserved; a
revocation AFTER an older backup cannot silently resurrect access (fail-closed
PENDING activation); missing or contradictory reconciliation evidence is
refused; only a verified bounded-fixture reconciliation demonstrates isolated
behaviour (never an approved production revocation-recovery protocol).

Classification: PROPOSED_BOUNDED_CANDIDATE /
NOT_PRODUCTION_BACKUP_RESTORE_POLICY / NOT_SHARED_API_IMPLEMENTATION.
"""
from __future__ import annotations

import sqlite3

import pytest

from scripts.parallel.p5_storage_auth import cp04_backup as backup
from scripts.parallel.p5_storage_auth import cp04_backup_controls as controls
from scripts.parallel.p5_storage_auth import cp04_interface as iface
from scripts.parallel.p5_storage_auth import cp04_restore as restore


# --------------------------------------------------------------------------- #
# §16 Revocation and restore trust conservation (cases A–E)
# --------------------------------------------------------------------------- #


def test_cp04_revocation_restore_trust_conservation_cases_a_to_e():
    record = controls.control_revocation_restore_trust_conservation()
    assert record['passed'] is True, record['cases']
    assert record['case_count'] == 5
    assert record['no_second_production_authority_ledger'] is True
    assert record['fixture_reconciliation_only_demonstration'] is True

    case_a = record['cases']['case_a_revocation_in_snapshot_preserved']
    assert case_a['passed'] is True
    assert case_a['revoked_row_present'] is True
    assert case_a['activation_state'] == iface.ACTIVATION_VERIFIED_EQUALS_CURRENT
    assert case_a['revoked_user_denied'] is True

    case_b = record['cases']['case_b_revocation_after_backup_not_resurrected']
    assert case_b['passed'] is True
    assert case_b['activation_state'] == iface.ACTIVATION_PENDING
    assert case_b['authority_activated'] is False
    assert case_b['activation_refused_on_attempt'] is True
    assert case_b['restored_digest_equals_current'] is False

    case_c = record['cases']['case_c_missing_reconciliation_evidence_refused']
    assert case_c['passed'] is True
    assert case_c['activation_state'] == iface.ACTIVATION_PENDING
    assert case_c['authority_activated'] is False

    case_d = record['cases']['case_d_contradictory_incomplete_evidence_refused']
    assert case_d['passed'] is True
    assert set(case_d['cases']) == {
        'incomplete', 'contradictory', 'self_declared_not_fixture', 'extra_field'}
    for name, entry in case_d['cases'].items():
        assert entry['refused'] is True, name
        assert entry['activation_state'] == iface.ACTIVATION_REFUSED_EVIDENCE
        assert entry['authority_activated'] is False

    case_e = record['cases']['case_e_verified_bounded_reconciliation']
    assert case_e['passed'] is True
    assert case_e['activation_state'] == iface.ACTIVATION_VERIFIED_EQUALS_CURRENT
    assert case_e['authority_activated'] is True
    assert case_e['stale_denied'] is True
    assert case_e['permitted_principal_allowed'] is True
    assert case_e['revoked_principal_denied'] is True


def test_cp04_activation_states_vocabulary_and_policy():
    assert iface.AUTHORITY_ACTIVATION_POLICY == (
        'fail_closed_pending_authoritative_reconciliation_no_silent_resurrection')
    assert iface.ACTIVATION_PENDING == 'PENDING_AUTHORITATIVE_RECONCILIATION'
    assert iface.ACTIVATION_REFUSED_EVIDENCE == (
        'REFUSED_CONTRADICTORY_OR_INCOMPLETE_EVIDENCE')
    assert iface.RECONCILIATION_REQUIRED_FIELDS == frozenset({
        'record_schema', 'restored_authority_digest', 'current_authority_digest',
        'evidence_source', 'fixture_only', 'outcome'})
    assert iface.RECONCILIATION_ALLOWED_OUTCOMES == (
        'restored_equals_current', 'reconciled_current_authority_applied')
    assert iface.BACKUP_AUTHORITY_RECORD_SCHEMA == (
        'p5-cp04-authority-reconciliation/v1')
    assert iface.FIXTURE_ONLY_AUTHORITY_POLICY == (
        'bounded_fixture_reconciliation_demonstration_no_production_protocol')


def test_cp04_classify_activation_never_mutates_and_fails_closed():
    restored = {'family': 'cp02_candidate_fixture', 'authority_digest': 'a' * 64,
                'tables': {'c02_membership': {'status_counts': {'active': 1}}}}
    current = {'family': 'cp02_candidate_fixture', 'authority_digest': 'b' * 64,
               'tables': {'c02_membership': {'status_counts': {'active': 2}}}}
    # No current authority supplied and no evidence -> PENDING, not activated.
    pending = restore.classify_activation(restored)
    assert pending['activation_state'] == iface.ACTIVATION_PENDING
    assert pending['authority_activated'] is False
    # Divergent current authority with no evidence -> PENDING.
    pending2 = restore.classify_activation(restored, current=current)
    assert pending2['activation_state'] == iface.ACTIVATION_PENDING
    assert pending2['authority_activated'] is False
    # Evidence claiming restored_equals_current while digests differ -> refused.
    bad = {
        'record_schema': iface.BACKUP_AUTHORITY_RECORD_SCHEMA,
        'restored_authority_digest': restored['authority_digest'],
        'current_authority_digest': current['authority_digest'],
        'evidence_source': 'fixture',
        'fixture_only': True,
        'outcome': 'restored_equals_current',
    }
    refused = restore.classify_activation(restored, current=current, reconciliation=bad)
    assert refused['activation_state'] == iface.ACTIVATION_REFUSED_EVIDENCE
    assert refused['authority_activated'] is False
    # Non-fixture (self-declared production) evidence is never accepted.
    prod = dict(bad)
    prod['outcome'] = 'reconciled_current_authority_applied'
    prod['fixture_only'] = False
    refused_prod = restore.classify_activation(
        restored, current=current, reconciliation=prod)
    assert refused_prod['activation_state'] == iface.ACTIVATION_REFUSED_EVIDENCE
    assert refused_prod['authority_activated'] is False


def test_cp04_activate_restored_authority_refuses_without_evidence():
    subject = controls.subj.build_subject('cp02_candidate_fixture')
    bk = None
    restored = None
    try:
        controls._migrate_in_place(subject['db_path'])
        bk = backup.backup_snapshot(
            subject['db_path'], snapshot_at_utc='2026-12-14T00:00:00Z')
        restored = restore.restore_backup(
            bk['backup_root'], expected_manifest_sha256=bk['manifest_sha256'])
        conn = sqlite3.connect(str(restored['restored_db_path']))
        try:
            # No current authority path and no reconciliation evidence: the
            # restored CP02 authority is PENDING and activation is refused.
            with pytest.raises(iface.AuthorityActivationError):
                restore.activate_restored_authority(conn, manifest=restored['manifest'])
        finally:
            conn.close()
    finally:
        if restored is not None:
            backup.dispose_root(restored['restored_root'])
        if bk is not None:
            backup.dispose_root(bk['backup_root'])
        controls.subj.dispose_subject(subject)


def test_cp04_restored_manifest_authority_mismatch_refused():
    subject = controls.subj.build_subject('cp02_candidate_fixture')
    bk = None
    restored = None
    try:
        controls._migrate_in_place(subject['db_path'])
        bk = backup.backup_snapshot(
            subject['db_path'], snapshot_at_utc='2026-12-14T00:00:00Z')
        restored = restore.restore_backup(
            bk['backup_root'], expected_manifest_sha256=bk['manifest_sha256'])
        manifest = dict(restored['manifest'])
        manifest['authority_state'] = dict(manifest['authority_state'])
        manifest['authority_state']['authority_digest'] = 'f' * 64
        conn = sqlite3.connect(str(restored['restored_db_path']))
        try:
            with pytest.raises(iface.AuthorityActivationError):
                restore.activate_restored_authority(conn, manifest=manifest)
        finally:
            conn.close()
    finally:
        if restored is not None:
            backup.dispose_root(restored['restored_root'])
        if bk is not None:
            backup.dispose_root(bk['backup_root'])
        controls.subj.dispose_subject(subject)
