"""D52 standalone coupled F02/F03 recovery guard & admission tests (isolated clean-source)."""
from pathlib import Path
import hashlib
import json
import os
import pytest

from iot import f02_database, f03_schema
from iot.f02_b1_preflight import _file_identity
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Registry, SyntheticAdministrator
from iot.f03_owned_recovery import RecoveryRefused, execute_coupled_recovery
from test_f03_d45_owner_store_exclusion import _recovery_stores
from test_f04_owner_stop_admission import world


def _canon(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')


def _sha(obj) -> str:
    return hashlib.sha256(_canon(obj)).hexdigest()


def _install_synthetic_coupled_completion(f03_root: Path, f02_root: Path, owner_path: Path,
                                          *, auth_id: str = '1' * 64, phase_journal: str = 'complete',
                                          phase_f03_guard: str = 'baseline_published',
                                          phase_f02_guard: str = 'baseline_published'):
    """Construct a coupled F02/F03 recovered pair for standalone admission-guard controls."""
    f03_path = f03_root / f03_schema.LEDGER_FILENAME
    f02_path = f02_root / f02_database.DB_NAME
    f03_st = f03_path.lstat()
    f02_st = f02_path.lstat()
    owner_st = owner_path.lstat()
    f03_id = [f03_st.st_dev, f03_st.st_ino]
    f02_id = [f02_st.st_dev, f02_st.st_ino]

    f03_rec = json.loads((f03_root / f03_schema.OWNERSHIP_RECORD).read_bytes())
    f02_rec = f02_database._record_read(f02_root / f02_database.RECORD)
    f02_fp = f02_database._fingerprint(f02_path)
    f03_fp = f03_rec['fingerprint']
    f02_gen = (f02_rec.get('managed_runtime') or {}).get('generation', 1)

    baseline = {
        'format': 'f04-coupled-recovery-baseline/1',
        'f03_root': str(f03_root),
        'f03_identity': f03_id,
        'f03_fingerprint': f03_fp,
        'f02_root': str(f02_root),
        'f02_identity': f02_id,
        'f02_published_fingerprint': f02_fp,
        'f02_recovered_generation': f02_gen,
        'owner_path': str(owner_path),
        'owner_identity': [owner_st.st_dev, owner_st.st_ino],
        'owner_schema_sha256': 'a' * 64,
    }
    baseline_sha = _sha(baseline)
    entry_body = {
        'action': 'recover_ownership_only',
        'authorization_id': auth_id,
        'authority_sha256': '2' * 64,
        'review_sha256': '3' * 64,
        'state_sha256': '4' * 64,
        'baseline_sha256': baseline_sha,
        'intent_sha256': '6' * 64,
        'previous_sha256': '0' * 64,
    }
    entry_sha = _sha(entry_body)
    entry = dict(entry_body, entry_sha256=entry_sha)

    recovered_at = f02_database._now()
    hist = [{
        'authorization_id': auth_id,
        'entry_sha256': entry_sha,
        'baseline_sha256': baseline_sha,
        'recovered_generation': f02_gen,
        'recovered_at_utc': recovered_at,
    }]

    f02_rec['published_fingerprint'] = f02_fp
    f02_rec['managed_runtime'] = {
        'state': 'recovered',
        'generation': f02_gen,
        'recovered_at_utc': recovered_at,
        'recovery_entry_sha256': entry_sha,
        'recovery_authorization_id': auth_id,
    }
    f02_rec['coupled_recovery'] = {
        'format': 'f02-coupled-recovery-binding/1',
        'f03_root': str(f03_root),
        'f03_identity': f03_id,
        'journal_tail_sha256': entry_sha,
        'latest_authorization_id': auth_id,
        'baseline_sha256': baseline_sha,
        'history': hist,
    }
    f02_database._record_write(f02_root, f02_database.RECORD, f02_rec)

    f03_coupled = {
        'format': 'f03-coupled-recovery-binding/1',
        'f02_root': str(f02_root),
        'f02_identity': f02_id,
        'journal_tail_sha256': entry_sha,
        'latest_authorization_id': auth_id,
        'baseline_sha256': baseline_sha,
        'history': hist,
    }
    f03_schema._write_ownership_record(
        f03_root,
        fingerprint=f03_fp,
        interrupted=True,
        state='recovered',
        recovery_journal_tail=entry_sha,
        coupled_recovery=f03_coupled,
    )

    guard_base = {
        'authorization_id': auth_id,
        'authority_sha256': '2' * 64,
        'review_sha256': '3' * 64,
        'state_sha256': '4' * 64,
        'intent_sha256': '6' * 64,
        'baseline_sha256': baseline_sha,
        'entry_sha256': entry_sha,
        'f03_root': str(f03_root),
        'f03_identity': f03_id,
        'f02_root': str(f02_root),
        'f02_identity': f02_id,
        'baseline': baseline,
    }
    f03_schema._write_private_json_file(
        f03_root, f03_schema.RECOVERY_GUARD,
        dict(guard_base, format='f03-coupled-recovery-guard/1', phase=phase_f03_guard),
    )
    f03_schema._write_private_json_file(
        f02_root, f02_database.RECOVERY_GUARD,
        dict(guard_base, format='f02-coupled-recovery-guard/1', phase=phase_f02_guard),
    )
    f03_schema._write_private_json_file(
        f03_root, f03_schema.RECOVERY_JOURNAL,
        {
            'format': 'f03-reviewed-recovery-journal/1',
            'phase': phase_journal,
            'entries': [entry],
        },
    )
    return entry_sha, baseline_sha, f02_gen


def test_execute_coupled_recovery_rejects_untrusted_inputs():
    with pytest.raises(RecoveryRefused, match='SupervisedRecoveryBinding'):
        execute_coupled_recovery({'detached_verified': True}, {})
    with pytest.raises(RecoveryRefused, match='SupervisedRecoveryBinding'):
        execute_coupled_recovery(None, None)


def test_coupled_recovered_state_admits_both_orders_and_preserves_audit_history(world, tmp_path):
    _, ledger, _, _, owner_path, _ = world
    assignment = ledger.assignment
    ledger.close()
    stores = _recovery_stores(tmp_path, assignment, owner_path)
    entry_sha, baseline_sha, rec_gen = _install_synthetic_coupled_completion(
        assignment.root, stores.f02_root, owner_path,
    )

    # Order 1: F03 opens first, then F02 opens via ManagedSimulation, mutates, closes cleanly.
    with f03_schema.admit_owned(assignment) as f03_conn:
        with ManagedSimulation(stores.f02_root, environment=assignment.environment) as lease:
            Registry(lease, administrator=SyntheticAdministrator()).create_tenant('post-recovery-t1')
        assert tuple(f03_conn.execute('SELECT 1').fetchone()) == (1,)

    # Verify ordinary close preserved historical recovery bindings on BOTH F02 and F03!
    f02_rec = f02_database._record_read(stores.f02_root / f02_database.RECORD)
    assert f02_rec['managed_runtime']['state'] == 'clean'
    assert f02_rec['managed_runtime']['generation'] == rec_gen + 1
    assert f02_rec['coupled_recovery']['journal_tail_sha256'] == entry_sha
    assert f02_rec['coupled_recovery']['baseline_sha256'] == baseline_sha
    assert len(f02_rec['coupled_recovery']['history']) == 1

    f03_rec = json.loads((assignment.root / f03_schema.OWNERSHIP_RECORD).read_bytes())
    assert f03_rec['state'] == 'released'
    assert f03_rec['recovery_journal_tail'] == entry_sha
    assert f03_rec['coupled_recovery']['journal_tail_sha256'] == entry_sha
    assert f03_rec['coupled_recovery']['baseline_sha256'] == baseline_sha

    # Order 2: F02 opens first, then F03 opens cleanly.
    with ManagedSimulation(stores.f02_root, environment=assignment.environment) as lease:
        with f03_schema.admit_owned(assignment):
            Registry(lease, administrator=SyntheticAdministrator()).create_tenant('post-recovery-t2')

    f02_rec2 = f02_database._record_read(stores.f02_root / f02_database.RECORD)
    assert f02_rec2['managed_runtime']['generation'] == rec_gen + 2
    assert f02_rec2['coupled_recovery']['journal_tail_sha256'] == entry_sha


@pytest.mark.parametrize('tamper', [
    'incomplete_journal',
    'missing_journal',
    'incomplete_f02_guard',
    'incomplete_f03_guard',
    'missing_f02_guard',
    'missing_f03_guard',
    'symlink_f02_guard',
    'public_f03_guard',
    'contradictory_f02_baseline',
    'contradictory_f03_baseline',
    'missing_f02_coupled_field',
    'missing_f03_coupled_field',
])
def test_coupled_recovery_guard_refuses_incomplete_missing_or_contradictory_bindings(world, tmp_path, tamper):
    _, ledger, _, _, owner_path, _ = world
    assignment = ledger.assignment
    ledger.close()
    stores = _recovery_stores(tmp_path, assignment, owner_path)
    _install_synthetic_coupled_completion(assignment.root, stores.f02_root, owner_path)

    f03_guard = assignment.root / f03_schema.RECOVERY_GUARD
    f02_guard = stores.f02_root / f02_database.RECOVERY_GUARD
    journal = assignment.root / f03_schema.RECOVERY_JOURNAL

    if tamper == 'incomplete_journal':
        j = json.loads(journal.read_bytes())
        j['phase'] = 'intent'
        f03_schema._write_private_json_file(assignment.root, f03_schema.RECOVERY_JOURNAL, j)
    elif tamper == 'missing_journal':
        journal.unlink()
    elif tamper == 'incomplete_f02_guard':
        g = json.loads(f02_guard.read_bytes())
        g['phase'] = 'in_progress'
        f03_schema._write_private_json_file(stores.f02_root, f02_database.RECOVERY_GUARD, g)
    elif tamper == 'incomplete_f03_guard':
        g = json.loads(f03_guard.read_bytes())
        g['phase'] = 'in_progress'
        f03_schema._write_private_json_file(assignment.root, f03_schema.RECOVERY_GUARD, g)
    elif tamper == 'missing_f02_guard':
        f02_guard.unlink()
    elif tamper == 'missing_f03_guard':
        f03_guard.unlink()
    elif tamper == 'symlink_f02_guard':
        raw = f02_guard.read_bytes()
        target = tmp_path / 'sym-guard.json'
        target.write_bytes(raw)
        target.chmod(0o600)
        f02_guard.unlink()
        f02_guard.symlink_to(target)
    elif tamper == 'public_f03_guard':
        f03_guard.chmod(0o644)
    elif tamper == 'contradictory_f02_baseline':
        rec = f02_database._record_read(stores.f02_root / f02_database.RECORD)
        rec['published_fingerprint']['sha256'] = 'f' * 64
        f02_database._record_write(stores.f02_root, f02_database.RECORD, rec)
    elif tamper == 'contradictory_f03_baseline':
        rec = json.loads((assignment.root / f03_schema.OWNERSHIP_RECORD).read_bytes())
        rec['fingerprint'] = 'f' * 64
        (assignment.root / f03_schema.OWNERSHIP_RECORD).write_text(json.dumps(rec))
    elif tamper == 'missing_f02_coupled_field':
        rec = f02_database._record_read(stores.f02_root / f02_database.RECORD)
        rec.pop('coupled_recovery', None)
        f02_database._record_write(stores.f02_root, f02_database.RECORD, rec)
    elif tamper == 'missing_f03_coupled_field':
        rec = json.loads((assignment.root / f03_schema.OWNERSHIP_RECORD).read_bytes())
        rec.pop('coupled_recovery', None)
        (assignment.root / f03_schema.OWNERSHIP_RECORD).write_text(json.dumps(rec))

    # BOTH ordinary F02 admission AND ordinary F03 admission MUST refuse!
    with pytest.raises(f02_database.ProvisioningError):
        f02_database.reopen(stores.f02_root, environment=assignment.environment)
    with pytest.raises(f02_database.ProvisioningError):
        with ManagedSimulation(stores.f02_root, environment=assignment.environment):
            pass
    with pytest.raises(f03_schema.OwnershipRecordError):
        f03_schema.admit_owned(assignment)
