"""Directive 05 actual-operation causal controls; mutations remain disposable."""
from scripts.parallel.p5_storage_auth import cp04_causal as base

EXTRA_TEST = '''
def test_cp04dc_correction_pending_gate():
    fixture, bk = _prepared_fixture()
    restored = None
    try:
        rev.revoke_membership_on_connection(fixture['db_path'], 'm-bob')
        restored = restore.restore_backup(bk['backup_root'], current_authority_path=fixture['db_path'])
        conn = fx.open_connection(restored['restored_db_path'])
        try:
            result = az.op_detail(conn, provider=PROVIDER, context_ref=fx.CTX_BOB,
                                  claims=C(**TA, record_id='rec-1'), now_tick=50,
                                  correlation_id='dc-c1')
            assert result.allowed is False and result.value is None
            assert result.decision.reason_class == it.DENY_RESTORED_AUTHORITY_NOT_ACTIVATED
        finally: conn.close()
    finally:
        if restored is not None: backup.dispose_root(restored['restored_root'])
        backup.dispose_root(bk['backup_root'])
        fx.dispose_fixture_root(fixture['root'])


def test_cp04dc_correction_self_declaration():
    fixture, bk = _prepared_fixture()
    pending = None
    restored = None
    try:
        rev.revoke_membership_on_connection(fixture['db_path'], 'm-bob')
        pending = restore.restore_backup(bk['backup_root'], current_authority_path=fixture['db_path'])
        record = dict(record_schema=iface.BACKUP_AUTHORITY_RECORD_SCHEMA,
                      restored_authority_digest=pending['activation']['restored_authority_digest'],
                      current_authority_digest=pending['activation']['current_authority_digest'],
                      evidence_source='fixture', fixture_only=True,
                      outcome='reconciled_current_authority_applied')
        restored = restore.restore_backup(bk['backup_root'], current_authority_path=fixture['db_path'], reconciliation_record=record)
        # Freshness is now an independent defence even when classification is
        # broken. Test both the stale classification and protected behavior.
        assert restored['activation']['activation_state'] == iface.ACTIVATION_PENDING
        assert restored['authority_activated'] is False
        conn = fx.open_connection(restored['restored_db_path'])
        try:
            result = az.op_detail(conn, provider=PROVIDER, context_ref=fx.CTX_BOB,
                                  claims=C(**TA, record_id='rec-1'), now_tick=50,
                                  correlation_id='dc-c2')
            assert result.allowed is False and result.value is None
            assert result.decision.reason_class == it.DENY_RESTORED_AUTHORITY_NOT_ACTIVATED
        finally: conn.close()
    finally:
        if restored is not None: backup.dispose_root(restored['restored_root'])
        if pending is not None: backup.dispose_root(pending['restored_root'])
        backup.dispose_root(bk['backup_root'])
        fx.dispose_fixture_root(fixture['root'])
'''

MUTANTS = (
    dict(mutant_id='C1_COMMON_GATE_REMOVED', description='Remove the common consumption gate',
         target_relative='scripts/parallel/p5_storage_auth/cp02_authorization.py',
         original="    if gate_disposition in restore_gate.BLOCKED_DISPOSITIONS:\n        return DENY_RESTORED_AUTHORITY_NOT_ACTIVATED, {}\n",
         mutant="    if False:\n        return DENY_RESTORED_AUTHORITY_NOT_ACTIVATED, {}\n",
         test_name='test_cp04dc_correction_pending_gate', expected_detection='pending protected read allowed'),
    dict(mutant_id='C2_SELF_DECLARED_STALE_ACCEPTED', description='Accept self-declared divergent reconciliation',
         target_relative='scripts/parallel/p5_storage_auth/cp04_restore.py',
         original="""    return {**base,
            'activation_state': iface.ACTIVATION_PENDING,
            'activation_required': True,
            'authority_activated': False,
            'evidence': {
                'reason': 'self-declared reconciliation record cannot activate '""",
         mutant="""    return {**base,
            'activation_state': iface.ACTIVATION_VERIFIED_RECONCILED,
            'activation_required': True,
            'authority_activated': True,
            'evidence': {
                'reason': 'self-declared reconciliation record cannot activate '""",
         test_name='test_cp04dc_correction_self_declaration', expected_detection='stale protected read allowed'),
)

def run_campaign(repo_root):
    # The underlying harness extracts the committed HEAD three times per mutant.
    # Restore its test source even if a subprocess fails.
    original = base.DISCRIMINATING_TEST
    try:
        base.DISCRIMINATING_TEST = original + EXTRA_TEST
        records = [base.run_mutant(repo_root, definition) for definition in MUTANTS]
    finally:
        base.DISCRIMINATING_TEST = original
    return {'mutant_count': len(records), 'mutants': records,
            'all_detected': all(x['mutant_exit'] != 0 and not x['mutant_distinguishable_unrelated_error'] for x in records),
            'all_restored': all(x['rebuilt_exit'] == 0 and x['rebuilt_matches_pristine'] for x in records),
            'mutant_committed': False}
