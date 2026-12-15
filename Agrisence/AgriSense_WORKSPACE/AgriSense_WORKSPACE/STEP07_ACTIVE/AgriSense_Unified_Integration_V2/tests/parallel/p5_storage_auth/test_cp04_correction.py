"""Directive 05: behavioral restored-authority controls on disposable subjects."""
import sqlite3
import pytest
from scripts.parallel.p5_storage_auth import cp02_authorization as az, cp02_fixture_db as fx, cp02_interface as it, cp02_revocation as rev
from scripts.parallel.p5_storage_auth import cp04_backup as backup, cp04_restore as restore, cp04_interface as iface, cp04_restore_gate as gate
from scripts.parallel.p5_storage_auth.cp02_principal import FixturePrincipalProvider

PROVIDER = FixturePrincipalProvider()
CLAIMS = it.RequestClaims(tenant_id='p5-ta', farm_id='f1', plot_id='p1', crop_session_id='c1', record_id='rec-1')

@pytest.fixture
def subjects():
    fixture = fx.create_fixture()
    bk = backup.backup_snapshot(fixture['db_path'], snapshot_at_utc='2026-12-14T00:00:00Z')
    rev.revoke_membership_on_connection(fixture['db_path'], 'm-bob')
    copies = []
    def do_restore(**kw):
        result = restore.restore_backup(bk['backup_root'], expected_manifest_sha256=bk['manifest_sha256'], current_authority_path=fixture['db_path'], **kw)
        copies.append(result['restored_root'])
        return result
    try:
        yield fixture, bk, do_restore
    finally:
        for root in copies: backup.dispose_root(root)
        backup.dispose_root(bk['backup_root'])
        fx.dispose_fixture_root(fixture['root'])

def operation(conn, name='detail', principal=fx.CTX_BOB, claims=CLAIMS):
    kw = dict(provider=PROVIDER, context_ref=principal, claims=claims, now_tick=50, correlation_id='correction-'+name)
    if name == 'update': kw['new_value'] = 'changed'
    return getattr(az, 'op_'+name)(conn, **kw)

@pytest.mark.parametrize('name', ['list','detail','download','export','nested_lookup','history','paginate','update','delete'])
def test_pending_gate_all_entrypoints_audit_and_conservation(subjects, name):
    fixture, bk, make = subjects
    r = make()
    conn = fx.open_connection(r['restored_db_path'])
    try:
        before = fx.domain_digest(conn)
        count = fx.audit_count(conn)
        result = operation(conn, name)
        assert result.allowed is False and result.value is None
        assert result.decision.reason_class == it.DENY_RESTORED_AUTHORITY_NOT_ACTIVATED
        assert fx.domain_digest(conn) == before
        assert fx.audit_count(conn) == count + 1
        audit = conn.execute('SELECT outcome,reason_class FROM c02_auth_audit ORDER BY audit_seq DESC LIMIT 1').fetchone()
        assert tuple(audit) == ('denied', it.DENY_RESTORED_AUTHORITY_NOT_ACTIVATED)
    finally: conn.close()
    conn = fx.open_connection(r['restored_db_path'])
    try:
        assert operation(conn).decision.reason_class == it.DENY_RESTORED_AUTHORITY_NOT_ACTIVATED
        assert conn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    finally: conn.close()

def test_divergent_self_declaration_remains_quarantined(subjects):
    fixture, bk, make = subjects
    r = make()
    record = dict(record_schema=iface.BACKUP_AUTHORITY_RECORD_SCHEMA,
                  restored_authority_digest=r['activation']['restored_authority_digest'],
                  current_authority_digest=r['activation']['current_authority_digest'],
                  evidence_source='fixture', fixture_only=True, outcome='reconciled_current_authority_applied')
    r2 = make(reconciliation_record=record)
    assert r2['activation']['activation_state'] == iface.ACTIVATION_PENDING
    assert r2['authority_activated'] is False
    conn = fx.open_connection(r2['restored_db_path'])
    try:
        assert operation(conn).decision.reason_class == it.DENY_RESTORED_AUTHORITY_NOT_ACTIVATED
        with pytest.raises(iface.AuthorityActivationError):
            restore.activate_restored_authority(conn, manifest=r2['manifest'], current_authority_path=fixture['db_path'], reconciliation_record=record)
        assert operation(conn).allowed is False
    finally: conn.close()

def test_missing_or_ambiguous_marker_fail_closed(subjects):
    _, _, make = subjects
    r = make()
    conn = fx.open_connection(r['restored_db_path'])
    try:
        for value in (0, 123, 0x50350201):
            conn.execute(f'PRAGMA application_id={value}')
            assert operation(conn).decision.reason_class == it.DENY_RESTORED_AUTHORITY_NOT_ACTIVATED
    finally: conn.close()

def test_caller_cannot_supply_activation_claim(subjects):
    _, _, make = subjects
    r = make()
    conn = fx.open_connection(r['restored_db_path'])
    try:
        claims = dict(tenant_id='p5-ta', farm_id='f1', plot_id='p1', crop_session_id='c1', record_id='rec-1', authority_activated=True)
        result = operation(conn, claims=claims)
        assert not result.allowed
        assert result.decision.reason_class in (it.DENY_MALFORMED_REQUEST, it.DENY_REQUEST_AUTHORITY_FIELD)
    finally: conn.close()

def test_equal_current_positive_and_revocation(subjects):
    fixture, _, _ = subjects
    bk = backup.backup_snapshot(fixture['db_path'], snapshot_at_utc='2026-12-14T00:00:00Z')
    r = None
    try:
        r = restore.restore_backup(bk['backup_root'], current_authority_path=fixture['db_path'])
        assert r['activation']['activation_state'] == iface.ACTIVATION_VERIFIED_EQUALS_CURRENT
        conn = fx.open_connection(r['restored_db_path'])
        try:
            assert operation(conn, principal=fx.CTX_CAROL).allowed
            assert operation(conn).decision.reason_class == it.DENY_MEMBERSHIP_REVOKED
            with pytest.raises(iface.AuthorityActivationError):
                restore.activate_restored_authority(conn, current_authority_path=r['restored_db_path'])
            assert operation(conn, principal=fx.CTX_CAROL).decision.reason_class == it.DENY_RESTORED_AUTHORITY_NOT_ACTIVATED
        finally: conn.close()
    finally:
        if r: backup.dispose_root(r['restored_root'])
        backup.dispose_root(bk['backup_root'])

def test_fresh_fixture_unaffected(subjects):
    fixture, _, _ = subjects
    conn = fx.open_connection(fixture['db_path'])
    try:
        assert operation(conn, principal=fx.CTX_CAROL).allowed
        assert operation(conn).decision.reason_class == it.DENY_MEMBERSHIP_REVOKED
    finally: conn.close()

def test_restored_non_cp02_is_structural_not_authority():
    from scripts.parallel.p5_storage_auth import cp03_subjects as subj
    from iot.f02_managed_database import ManagedSimulation
    from iot.f02_b1_preflight import SnapshotRejected
    from iot.f03_connected import current_authority, ConnectedAuthorityRefused
    for family in ('f02_iot', 'f03_command_ledger'):
        subject = subj.build_subject(family)
        bk = None
        r = None
        try:
            bk = backup.backup_snapshot(subject['db_path'], snapshot_at_utc='2026-12-14T00:00:00Z')
            r = restore.restore_backup(bk['backup_root'])
            assert r['activation']['activation_state'] == iface.ACTIVATION_NOT_APPLICABLE
            assert r['activation']['not_authorization_for_current_use'] is True
            assert r['activation_marker']['state'] == 'structural_only'
            if family == 'f02_iot':
                with pytest.raises(SnapshotRejected, match='cannot open sandbox lock safely'):
                    with ManagedSimulation(r['restored_root'], environment='sim'):
                        pass
            else:
                conn = sqlite3.connect(str(r['restored_db_path']))
                try:
                    with pytest.raises(ConnectedAuthorityRefused):
                        current_authority(conn, 'p5-node')
                    assert conn.execute('SELECT COUNT(*) FROM f03_command_ledger').fetchone()[0] == 2
                finally: conn.close()
        finally:
            if r: backup.dispose_root(r['restored_root'])
            if bk: backup.dispose_root(bk['backup_root'])
            subj.dispose_subject(subject)
