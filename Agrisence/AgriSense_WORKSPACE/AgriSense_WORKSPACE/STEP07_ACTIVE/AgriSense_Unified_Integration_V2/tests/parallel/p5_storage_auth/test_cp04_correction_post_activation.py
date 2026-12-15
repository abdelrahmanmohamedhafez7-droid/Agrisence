"""Open security regression: current revocation after restored activation.

This intentionally failing test documents the correction gate blocker. It must
not be marked xfail or counted as a successful refusal.
"""
from scripts.parallel.p5_storage_auth import cp02_authorization as az
from scripts.parallel.p5_storage_auth import cp02_fixture_db as fx
from scripts.parallel.p5_storage_auth import cp02_interface as it
from scripts.parallel.p5_storage_auth import cp02_revocation as rev
from scripts.parallel.p5_storage_auth import cp04_backup as backup
from scripts.parallel.p5_storage_auth import cp04_restore as restore
from scripts.parallel.p5_storage_auth.cp02_principal import FixturePrincipalProvider


def test_current_revocation_after_equal_current_activation_is_enforced():
    fixture = fx.create_fixture()
    bk = restored = None
    try:
        bk = backup.backup_snapshot(fixture['db_path'], snapshot_at_utc='2026-12-14T00:00:00Z')
        restored = restore.restore_backup(bk['backup_root'], current_authority_path=fixture['db_path'])
        rev.revoke_membership_on_connection(fixture['db_path'], 'm-bob')
        claims = it.RequestClaims(tenant_id='p5-ta', farm_id='f1', plot_id='p1',
                                  crop_session_id='c1', record_id='rec-1')
        def read(path):
            conn = fx.open_connection(path)
            try:
                return az.op_detail(conn, provider=FixturePrincipalProvider(),
                                    context_ref=fx.CTX_BOB, claims=claims, now_tick=50,
                                    correlation_id='post-activation-revocation')
            finally:
                conn.close()
        current = read(fixture['db_path'])
        assert current.allowed is False
        assert current.decision.reason_class == it.DENY_MEMBERSHIP_REVOKED
        result = read(restored['restored_db_path'])
        assert result.allowed is False, (result.allowed, result.decision.reason_class, result.value)
        assert result.value is None
    finally:
        if restored is not None:
            backup.dispose_root(restored['restored_root'])
        if bk is not None:
            backup.dispose_root(bk['backup_root'])
        fx.dispose_fixture_root(fixture['root'])
