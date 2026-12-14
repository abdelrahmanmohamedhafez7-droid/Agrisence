"""D48: real domain connection refusal for managed F02, not recovery authority."""
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest
from iot.f02_database import DB_NAME, RECORD, _fingerprint, _readonly, _readonly_f02
from iot.f03_owned_recovery import RecoveryExclusion
from services.persistence import GreenhouseStore, PersistenceError
from test_f03_d45_owner_store_exclusion import _recovery_stores
from test_f04_owner_stop_admission import world


def test_managed_identity_is_not_a_filename_or_removable_record(world, tmp_path):
    _, ledger, _, _, owner_path, _ = world
    assignment = ledger.assignment; ledger.close()
    stores = _recovery_stores(tmp_path, assignment, owner_path)
    database = stores.f02_root / DB_NAME
    # This unrelated path still resolves to the actual managed SQLite file.
    alias = tmp_path / 'not-an-f02-name.sqlite'
    alias.symlink_to(database)
    record = stores.f02_root / RECORD
    saved = stores.f02_root / '.record-saved-for-test'
    record.rename(saved)
    try:
        with pytest.raises(PersistenceError, match='managed F02 database requires'):
            GreenhouseStore(alias)
        with pytest.raises(PersistenceError, match='managed F02 database requires'):
            GreenhouseStore(database)
    finally:
        saved.rename(record)


def test_record_binds_inode_when_f02_schema_is_partially_damaged(world, tmp_path):
    _, ledger, _, _, owner_path, _ = world
    assignment = ledger.assignment; ledger.close()
    stores = _recovery_stores(tmp_path, assignment, owner_path)
    database = stores.f02_root / DB_NAME
    # Fault injection on an isolated store: remove the specifically detected
    # schema objects. The original provisioning record still pins its inode.
    conn = sqlite3.connect(database)
    try:
        conn.execute('PRAGMA foreign_keys=OFF')
        for name in ('iot_schema_meta', 'iot_deployment', 'iot_ingest_attempt', 'iot_registry_audit'):
            conn.execute('DROP TABLE '+name)
        conn.commit()
    finally:
        conn.close()
    with pytest.raises(PersistenceError, match='managed F02 database requires'):
        GreenhouseStore(database)


def test_unrelated_domain_store_remains_writable_during_recovery_exclusion(world, tmp_path):
    _, ledger, _, _, owner_path, _ = world
    assignment = ledger.assignment; ledger.close()
    stores = _recovery_stores(tmp_path, assignment, owner_path)
    independent = GreenhouseStore(tmp_path / 'unrelated.sqlite')
    with RecoveryExclusion(stores):
        count = independent.add_light_samples('lux', [{'timestamp':datetime.now(timezone.utc).isoformat(),
                                                        'value':4, 'unit':'lux'}])
    assert count == 1


def test_real_wal_checkpoint_and_fingerprint_survive_refused_domain_writer(world, tmp_path):
    _, ledger, _, _, owner_path, _ = world
    assignment = ledger.assignment; ledger.close()
    stores = _recovery_stores(tmp_path, assignment, owner_path)
    database = stores.f02_root / DB_NAME
    # Real managed API commits while active; abrupt process exit leaves its
    # actual WAL and active runtime marker, not a fabricated WAL copy.
    child = '''\nimport os,sys\nfrom iot.f02_managed_database import ManagedSimulation\nfrom iot.f02_registry import Registry, SyntheticAdministrator\nlease = ManagedSimulation(sys.argv[1], environment="broker").__enter__()\nRegistry(lease, administrator=SyntheticAdministrator()).create_tenant("d48-wal-tenant")\nprint("committed", flush=True)\nos._exit(0)\n'''
    result = subprocess.run([sys.executable, '-B', '-c', child, str(stores.f02_root)],
                            capture_output=True, text=True, timeout=15)
    assert result.returncode == 0 and result.stdout.strip() == 'committed', result.stderr
    wal = Path(str(database) + '-wal')
    assert wal.exists() and wal.stat().st_size > 32
    attempt = '''\nimport sys\nfrom services.persistence import GreenhouseStore\nGreenhouseStore(sys.argv[1])\n'''
    def digest(conn):
        return hashlib.sha256(('\n'.join(conn.iterdump())).encode()).hexdigest()
    with RecoveryExclusion(stores) as review:
        before = digest(review.f02)
        assert review.f02.execute("SELECT count(*) FROM iot_tenant WHERE tenant_id='d48-wal-tenant'").fetchone() == (1,)
        review.f02.execute('ROLLBACK')
        checkpoint = review.f02.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()
        assert checkpoint and checkpoint[0] == 0 and checkpoint[1] == checkpoint[2]
        # Last connection closes itself before the existing no-sidecars oracle.
        review.f02.close()
        observed = _readonly_f02(database, assignment.environment)
        first = _fingerprint(database)
        assert first['sha256'] == observed
        denied = subprocess.run([sys.executable, '-B', '-c', attempt, str(database)],
                                capture_output=True, text=True, timeout=15)
        assert denied.returncode != 0
        assert 'PersistenceError: managed F02 database requires the typed ownership lease' in denied.stderr
        second = _fingerprint(database)
        assert first == second
        snapshot = _readonly(database)
        try:
            assert digest(snapshot) == before
        finally:
            snapshot.close()
        assert _fingerprint(database) == first
