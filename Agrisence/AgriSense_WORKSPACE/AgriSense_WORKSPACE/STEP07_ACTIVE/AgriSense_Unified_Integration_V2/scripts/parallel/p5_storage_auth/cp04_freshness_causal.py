"""Bounded causal mutants for the actual freshness and SQLite writer guard."""
from scripts.parallel.p5_storage_auth import cp04_causal as base

EXTRA = '''
def test_cp04dc_freshness_required():
    fixture, bk = _prepared_fixture()
    restored = None
    try:
        restored = restore.restore_backup(bk['backup_root'], current_authority_path=fixture['db_path'])
        rev.revoke_membership_on_connection(fixture['db_path'], 'm-bob')
        conn=fx.open_connection(restored['restored_db_path'])
        try:
            result=az.op_detail(conn,provider=PROVIDER,context_ref=fx.CTX_BOB,claims=C(**TA,record_id='rec-1'),now_tick=50,correlation_id='fresh-causal')
            assert not result.allowed and result.value is None
            assert result.decision.reason_class == it.DENY_RESTORED_AUTHORITY_NOT_ACTIVATED
        finally: conn.close()
    finally:
        if restored: backup.dispose_root(restored['restored_root'])
        backup.dispose_root(bk['backup_root']); fx.dispose_fixture_root(fixture['root'])

def test_cp04dc_freshness_guard_writer_exclusion():
    fixture, bk = _prepared_fixture()
    restored = None
    try:
        restored=restore.restore_backup(bk['backup_root'],current_authority_path=fixture['db_path'])
        conn=fx.open_connection(restored['restored_db_path'])
        def hook():
            writer=sqlite3.connect(str(fixture['db_path']),isolation_level=None,timeout=0)
            try:
                with pytest.raises(sqlite3.OperationalError,match='locked'):
                    writer.execute('BEGIN IMMEDIATE')
            finally: writer.close()
        try:
            result=az.op_detail(conn,provider=PROVIDER,context_ref=fx.CTX_BOB,claims=C(**TA,record_id='rec-1'),now_tick=50,correlation_id='guard-causal',in_finalize_hook=hook)
            assert result.allowed
        finally: conn.close()
    finally:
        if restored: backup.dispose_root(restored['restored_root'])
        backup.dispose_root(bk['backup_root']); fx.dispose_fixture_root(fixture['root'])
'''
MUTANTS = (
    dict(mutant_id='F1_FRESHNESS_COMPARISON_REMOVED', description='Use activation marker without checking current authority',
         target_relative='scripts/parallel/p5_storage_auth/cp04_restore_gate.py',
         original="        return bool(guard and guard[0] is conn and _identity(guard[2][0]) == guard[2]\n                    and _authority_snapshot(conn) == guard[1])\n",
         mutant="        return bool(guard and guard[0] is conn)\n",
         test_name='test_cp04dc_freshness_required', expected_detection='stale authority incorrectly allows read'),
    dict(mutant_id='F2_WRITER_EXCLUSION_REMOVED', description='Replace source IMMEDIATE writer reservation by an ordinary WAL read transaction',
         target_relative='scripts/parallel/p5_storage_auth/cp04_restore_gate.py',
         original="                    source_conn.execute('BEGIN IMMEDIATE')\n",
         mutant="                    source_conn.execute('BEGIN')\n",
         test_name='test_cp04dc_freshness_guard_writer_exclusion', expected_detection='concurrent source writer admitted during protected read'),
)

def run_campaign(repo_root):
    original=base.DISCRIMINATING_TEST
    try:
        base.DISCRIMINATING_TEST=original+EXTRA
        records=[base.run_mutant(repo_root, m) for m in MUTANTS]
    finally: base.DISCRIMINATING_TEST=original
    return {'mutant_count':len(records),'mutants':records,
            'all_detected':all(x['mutant_exit'] != 0 and not x['mutant_distinguishable_unrelated_error'] for x in records),
            'all_restored':all(x['rebuilt_exit']==0 and x['rebuilt_matches_pristine'] for x in records),
            'mutant_committed':False}
