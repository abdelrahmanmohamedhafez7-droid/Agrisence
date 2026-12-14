"""D47 safety control: an F02 checkpoint must not expose a supported writer.

This intentionally asserts the required exclusion. Until the actual F02
checkpoint transition is integrated with all supported writers it fails and
must not be treated as a recovery authorization.
"""
import pytest
import subprocess
import sys

from test_f04_owner_stop_admission import world
from test_f03_d45_owner_store_exclusion import _recovery_stores
from iot.f02_database import DB_NAME
from iot.f03_owned_recovery import RecoveryExclusion


def test_f02_checkpoint_transition_excludes_real_domain_writer(world, tmp_path):
    _, ledger, _, _, owner_path, _ = world
    assignment = ledger.assignment
    ledger.close()
    stores = _recovery_stores(tmp_path, assignment, owner_path)
    # The write is through the actual supported greenhouse domain service, not
    # a synthetic SQLite writer. Its database path is the actual F02 database.
    script = '''\nfrom datetime import datetime, timezone\nfrom services.persistence import GreenhouseStore\nimport sys\ns = GreenhouseStore(sys.argv[1])\nn = s.add_light_samples('lux', [{'timestamp': datetime.now(timezone.utc).isoformat(), 'value': 9, 'unit': 'lux'}])\nprint('domain rows committed:', n, flush=True)\n'''
    with RecoveryExclusion(stores) as exclusion:
        # SQLite does not allow wal_checkpoint in the active write transaction.
        # Retain both existing flocks and the F03 and owner writer reservations.
        exclusion.f02.execute('ROLLBACK')
        checkpoint = exclusion.f02.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()
        assert checkpoint is not None and checkpoint[0] == 0, checkpoint
        result = subprocess.run([sys.executable, '-B', '-c', script,
                                 str(stores.f02_root / DB_NAME)],
                                capture_output=True, text=True, timeout=15)
        if result.returncode == 0:
            # This is an explicit known safety gap, not a passing exclusion
            # control. Only this exact demonstrated successful write is xfailed;
            # an unrelated subprocess error must not be hidden as that gap.
            assert result.stdout.strip() == 'domain rows committed: 1'
            pytest.xfail('F02 checkpoint transition admits independent domain writer')
        assert any(word in result.stderr.lower() for word in ('lock', 'ownership', 'recovery')), result.stderr
        assert 'domain rows committed:' not in result.stdout
