"""Exact STOP inbox lookup controls; not bounded-recovery qualification."""
import sqlite3
import threading
from types import SimpleNamespace

import pytest

from iot.f04_domain_reconciliation import DomainReconciliationCoordinator, DomainReconciliationRefused


@pytest.fixture
def subject(tmp_path):
    ledger = sqlite3.connect(':memory:')
    ledger.execute('CREATE TABLE f03_operation_inbox(receipt_id TEXT PRIMARY KEY, kind TEXT, '
                   'command_id TEXT, command_sha256 TEXT, payload_json TEXT, '
                   'received_at_utc TEXT, applied INTEGER)')
    path = tmp_path / 'owner.sqlite'
    with sqlite3.connect(path) as conn:
        conn.execute('CREATE TABLE pump_stop_receipt_provenance(command_id TEXT PRIMARY KEY, '
                     'receipt_id TEXT, authorization_id TEXT, evidence_json TEXT, evidence_sha256 TEXT)')
        conn.execute('CREATE TABLE pump_stop_authorizations(authorization_id TEXT PRIMARY KEY, state TEXT)')
        conn.execute("INSERT INTO pump_stop_authorizations VALUES ('auth','possibly_sent')")
    class Store:
        _lock = threading.RLock()
        def _connect(self):
            conn = sqlite3.connect(path)
            conn.row_factory = sqlite3.Row
            return conn
    worker = DomainReconciliationCoordinator(ledger_conn=ledger, domains={}, clock=lambda: None)
    worker._domain_for = lambda command: {'service': SimpleNamespace(store=Store())}
    command = SimpleNamespace(command_id='stop')
    def add(receipt_id, kind='result', payload='{}', applied=1, command_id='stop'):
        ledger.execute('INSERT INTO f03_operation_inbox VALUES(?,?,?,?,?,?,?)',
                       (receipt_id, kind, command_id, 'a'*64, payload, '2026-01-01T00:00:00Z', applied))
    def proof(receipt_id):
        with sqlite3.connect(path) as conn:
            conn.execute("INSERT INTO pump_stop_receipt_provenance VALUES('stop',?,'auth','{}','invalid')", (receipt_id,))
    yield worker, command, add, proof, ledger
    ledger.close()


def test_exact_provenance_candidate_is_not_first_and_other_classes_are_excluded(subject):
    worker, command, add, proof, ledger = subject
    add('a-measurement', payload='{"evidence_kind":"operation_evidence"}')
    add('b-historical', applied=0)
    add('z-authoritative')
    proof('z-authoritative')
    queries = []
    ledger.set_trace_callback(queries.append)
    # Bad owner evidence is deliberately rejected only AFTER the correct unique
    # candidate is found; this is not a qualified authenticated STOP fixture.
    with pytest.raises(DomainReconciliationRefused, match='stop_provenance_integrity'):
        worker._observe_authenticated_stop(command, None)
    assert any("WHERE receipt_id='z-authoritative'" in q for q in queries)
    plan = ledger.execute('EXPLAIN QUERY PLAN SELECT receipt_id FROM f03_operation_inbox WHERE receipt_id=?',
                          ('z-authoritative',)).fetchall()
    assert any('INDEX' in row[3] for row in plan), plan


def test_later_competing_applied_state_result_is_refused(subject):
    worker, command, add, proof, _ = subject
    add('a-measurement', payload='{"evidence_kind":"operation_evidence"}')
    add('b-authoritative')
    add('z-conflict', payload='{"outcome":"failed"}')
    proof('b-authoritative')
    with pytest.raises(DomainReconciliationRefused, match='stop_result_missing_or_conflicting'):
        worker._observe_authenticated_stop(command, None)


@pytest.mark.parametrize('identity', ['absent', 'foreign'])
def test_provenance_must_name_the_unique_same_command_result(subject, identity):
    worker, command, add, proof, _ = subject
    add('unique')
    if identity == 'foreign':
        add('foreign', command_id='another-command')
    proof(identity)
    with pytest.raises(DomainReconciliationRefused, match='stop_provenance_correspondence'):
        worker._observe_authenticated_stop(command, None)


def test_missing_provenance_never_promotes_a_unique_result(subject):
    worker, command, add, _, _ = subject
    add('unique')
    result = worker._observe_authenticated_stop(command, None)
    assert result['axis'] == 'stop_observation_unqualified'
    assert result['domain_advanced'] is False
