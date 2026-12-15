"""D50/D51 authoritative review boundary, factory-to-store attestation & trust controls."""
import sqlite3
import subprocess

import pytest

from iot.f03_owned_recovery import (
    RecoveryExclusion,
    RecoveryRefused,
    SupervisedRecoveryBinding,
    _identity,
    _owner_schema_digest,
    _review_database,
    _validated_ed25519_public_key,
    validate_instantiated_domain_bindings,
)
from iot.f04_domain_reconciliation import domains_for, pump_domain
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation
from test_f03_d45_owner_store_exclusion import _recovery_stores
from test_f04_owner_stop_admission import world
from test_f04_pump_connected import _fresh_tank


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
    dev_path = tmp_path / 'device.sqlite'
    dev_path.write_bytes(b'placeholder')
    config = {'f02_root': str(stores.f02_root), 'domain_config': {'owner_db': str(owner_path)},
              'domain_factory': 'configured:factory'}
    ext = {
        'device_stores': [{
            'node_id': 'n',
            'path': str(dev_path),
            'resource_key': 'v1:["farm-1","plot-1"]',
            'required': True,
        }],
        'broker_persistence': 'ephemeral_unconfirmed',
    }
    binding = SupervisedRecoveryBinding(assignment=assignment, gateway_config=config,
                                        review_public_key=_test_public_key(),
                                        external_artifacts=ext)
    config['f02_root'] = '/requester/cannot/replace/the/configured/store'
    ext['device_stores'][0]['path'] = '/requester/cannot/replace/device/store'
    assert binding._stores == stores
    assert binding._external_artifacts['device_stores'][0]['path'] == str(dev_path.resolve())
    assert binding._external_artifacts['device_stores'][0]['expected_identity'] == _identity(dev_path)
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


def test_validate_instantiated_domain_bindings_positive_and_negative_controls(tmp_path):
    owner_path = tmp_path / 'owner.sqlite'
    other_path = tmp_path / 'other.sqlite'
    store = GreenhouseStore(str(owner_path))
    other_store = GreenhouseStore(str(other_path))
    pump = PumpSimulation(store)
    other_pump = PumpSimulation(other_store)
    owner_ident = _identity(owner_path)
    with store._connect() as c:
        schema_sha = _owner_schema_digest(c)

    domains = domains_for(pump_domain(service=pump, farm='farm-1', plot='plot-1', water_source=_fresh_tank))
    attested = validate_instantiated_domain_bindings(
        domains=domains,
        expected_owner_db=owner_path,
        expected_owner_identity=owner_ident,
        expected_owner_schema_sha256=schema_sha,
    )
    assert len(attested) == 1
    entry = attested[0]
    assert entry['kind'] == 'pump' and entry['supported'] is True
    assert entry['farm'] == 'farm-1' and entry['plot'] == 'plot-1'
    assert entry['owner_db'] == str(owner_path.resolve())
    assert entry['owner_identity'] == owner_ident
    assert entry['owner_schema_sha256'] == schema_sha
    assert entry['timezone'] == 'UTC'

    # Direct wrong actual owner store refused
    wrong_domains = domains_for(pump_domain(service=other_pump, farm='farm-1', plot='plot-1', water_source=_fresh_tank))
    with pytest.raises(RecoveryRefused, match='does not match configured|identity does not match'):
        validate_instantiated_domain_bindings(
            domains=wrong_domains,
            expected_owner_db=owner_path,
            expected_owner_identity=owner_ident,
            expected_owner_schema_sha256=schema_sha,
        )

    # Spoofed store.db_path whose live _connect() opens a foreign SQLite file refused
    class SpoofedStore(GreenhouseStore):
        def __init__(self, claimed_path, real_path):
            self._real_path = real_path
            super().__init__(str(real_path))
            self.db_path = claimed_path

        def _connect(self):
            saved = self.db_path
            try:
                self.db_path = self._real_path
                return super()._connect()
            finally:
                self.db_path = saved

    spoofed = SpoofedStore(owner_path, other_path)
    spoofed_domains = domains_for(
        pump_domain(service=PumpSimulation(spoofed), farm='farm-1', plot='plot-1', water_source=_fresh_tank)
    )
    with pytest.raises(RecoveryRefused, match='opened unrelated database'):
        validate_instantiated_domain_bindings(
            domains=spoofed_domains,
            expected_owner_db=owner_path,
            expected_owner_identity=owner_ident,
            expected_owner_schema_sha256=schema_sha,
        )

    # Unsupported non-pump domain adapter refused (fail closed)
    mixed = dict(domains)
    mixed['camera'] = object()
    with pytest.raises(RecoveryRefused, match='unsupported domain'):
        validate_instantiated_domain_bindings(
            domains=mixed,
            expected_owner_db=owner_path,
            expected_owner_identity=owner_ident,
            expected_owner_schema_sha256=schema_sha,
        )

    # Contradictory timezone refused
    class BadTzStore(GreenhouseStore):
        trusted_tz = object()

    bad_tz_store = BadTzStore(str(owner_path))
    bad_tz_domains = domains_for(
        pump_domain(service=PumpSimulation(bad_tz_store), farm='farm-1', plot='plot-1', water_source=_fresh_tank)
    )
    with pytest.raises(RecoveryRefused, match='timezone'):
        validate_instantiated_domain_bindings(
            domains=bad_tz_domains,
            expected_owner_db=owner_path,
            expected_owner_identity=owner_ident,
            expected_owner_schema_sha256=schema_sha,
        )


def test_external_artifacts_manifest_rejects_malformed_declarations(world, tmp_path):
    _, ledger, _, _, owner_path, _ = world
    assignment = ledger.assignment
    ledger.close()
    stores = _recovery_stores(tmp_path, assignment, owner_path)
    config = {'f02_root': str(stores.f02_root), 'domain_config': {'owner_db': str(owner_path)},
              'domain_factory': 'configured:factory'}
    key = _test_public_key()
    a = tmp_path / 'a.sqlite'
    b = tmp_path / 'b.sqlite'
    a.write_bytes(b'a')
    b.write_bytes(b'b')

    with pytest.raises(RecoveryRefused, match='unknown external_artifacts'):
        SupervisedRecoveryBinding(assignment=assignment, gateway_config=config,
                                  review_public_key=key, external_artifacts={'bogus': 1})
    with pytest.raises(RecoveryRefused, match='must be a list'):
        SupervisedRecoveryBinding(assignment=assignment, gateway_config=config,
                                  review_public_key=key,
                                  external_artifacts={'device_stores': {'n': str(a)}})
    with pytest.raises(RecoveryRefused, match='absolute path|missing|regular file'):
        SupervisedRecoveryBinding(assignment=assignment, gateway_config=config,
                                  review_public_key=key,
                                  external_artifacts={'device_stores': [
                                      {'node_id': 'n', 'path': 'relative/device.sqlite', 'resource_key': 'v1:["farm-1","plot-1"]'}
                                  ]})
    with pytest.raises(RecoveryRefused, match='duplicate device_store'):
        SupervisedRecoveryBinding(assignment=assignment, gateway_config=config,
                                  review_public_key=key,
                                  external_artifacts={'device_stores': [
                                      {'node_id': 'n', 'path': str(a), 'resource_key': 'v1:["farm-1","plot-1"]'},
                                      {'node_id': 'n', 'path': str(b), 'resource_key': 'v1:["farm-1","plot-1"]'},
                                  ]})
    with pytest.raises(RecoveryRefused, match='unsupported broker_persistence'):
        SupervisedRecoveryBinding(assignment=assignment, gateway_config=config,
                                  review_public_key=key,
                                  external_artifacts={'device_stores': [], 'broker_persistence': 'magic_assume_acked'})
