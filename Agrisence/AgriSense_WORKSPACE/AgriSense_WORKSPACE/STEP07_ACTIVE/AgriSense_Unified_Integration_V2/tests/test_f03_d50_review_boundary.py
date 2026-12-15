"""D50 conservative review is not an admission or a caller-owned trust key."""
import sqlite3
import subprocess

import pytest

from iot.f03_owned_recovery import (RecoveryExclusion, RecoveryRefused,
    SupervisedRecoveryBinding, _review_database, _validated_ed25519_public_key)
from test_f03_d45_owner_store_exclusion import _recovery_stores
from test_f04_owner_stop_admission import world


def _test_public_key():
    private = subprocess.run(['openssl', 'genpkey', '-algorithm', 'ED25519'],
                             check=True, capture_output=True).stdout
    return subprocess.run(['openssl', 'pkey', '-pubout'], input=private,
                          check=True, capture_output=True).stdout


def test_stores_object_is_not_a_review_authority(world, tmp_path):
    _, ledger, _, _, owner_path, _ = world
    assignment = ledger.assignment
    ledger.close()
    stores = _recovery_stores(tmp_path, assignment, owner_path)
    with RecoveryExclusion(stores) as held:
        with pytest.raises(RecoveryRefused, match='bound held'):
            held.review_coupled(stores)


def test_launch_binding_requires_actual_supervised_termination(world, tmp_path):
    _, ledger, _, _, owner_path, _ = world
    assignment = ledger.assignment
    ledger.close()
    stores = _recovery_stores(tmp_path, assignment, owner_path)
    config = {'f02_root': str(stores.f02_root), 'domain_config': {'owner_db': str(owner_path)},
              'domain_factory': 'configured:factory'}
    binding = SupervisedRecoveryBinding(assignment=assignment, gateway_config=config,
                                        review_public_key=_test_public_key())
    config['f02_root'] = '/requester/cannot/replace/the/configured/store'
    assert binding._stores == stores
    with pytest.raises(RecoveryRefused, match='not confirmed terminated'):
        binding.exclusion()


@pytest.mark.parametrize('invalid', [b'', b'not a key', b'-----BEGIN PUBLIC KEY-----\nAAAA\n-----END PUBLIC KEY-----\n'])
def test_invalid_review_key_refused(invalid):
    with pytest.raises(RecoveryRefused, match='configured recovery public key'):
        _validated_ed25519_public_key(invalid)


def test_canonical_database_review_reads_bytes_without_mutation():
    conn = sqlite3.connect(':memory:', isolation_level=None)
    try:
        conn.execute('CREATE TABLE sample (id INTEGER PRIMARY KEY, payload BLOB)')
        conn.execute('INSERT INTO sample VALUES (?,?)', (1, b'\x00\xff'))
        conn.execute('BEGIN IMMEDIATE')
        conn.execute('PRAGMA query_only=ON')
        before = list(conn.iterdump())
        first = _review_database(conn)
        assert first == _review_database(conn)
        assert first[0]['rows'] == [[1, {'sqlite_blob_base64': 'AP8='}]]
        assert before == list(conn.iterdump())
        with pytest.raises(sqlite3.OperationalError, match='readonly'):
            conn.execute('UPDATE sample SET id=2')
    finally:
        conn.close()
