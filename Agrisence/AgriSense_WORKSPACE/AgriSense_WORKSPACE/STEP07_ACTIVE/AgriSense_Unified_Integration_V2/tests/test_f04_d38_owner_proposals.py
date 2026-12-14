"""Read-only qualification of narrow owner proposals; no owner production edits."""
from datetime import timedelta
import pytest
import f04_lifecycle_support as lifecycle
from services.pump_simulation import _parse_time, PumpSimulationError
from test_f04_pump_lifecycle import _domain_now, _pump_service, _prepare


def _summary_prototype(owner, operation_id, now):
    # Test-only sketch: exactly the existing get path through lazy reconciliation,
    # omitting only the response's unused event-history list.
    now=owner._now(now)
    with owner.store._lock, owner.store._connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        record=owner._row(conn,operation_id)
        if record is None:
            raise PumpSimulationError(f'unknown operation {operation_id!r}')
        return owner._dict(owner._reconcile_one(conn,record,now))


def test_summary_prototype_matches_public_get_and_lazy_timeout(tmp_path):
    owner=_pump_service(tmp_path)
    ledger=lifecycle.admitted_ledger(tmp_path)
    try:
        auth=_prepare(ledger,owner,'d38-summary')
        op=auth['operation_id']; now=_domain_now()
        for moment in (now,now+timedelta(seconds=301)):
            candidate=_summary_prototype(owner,op,moment)
            actual=owner.get(op,now=moment)
            events=actual.pop('events')
            assert candidate==actual
            if moment != now:
                assert actual['status']=='failed'
                assert len([e for e in events if e['event_id'].startswith('timeout:')])==1
                assert _summary_prototype(owner,op,moment)==actual
                assert len([e for e in owner.get(op,now=moment)['events']
                            if e['event_id'].startswith('timeout:')])==1
    finally:
        ledger.close()


def test_proposed_last_stop_preserves_lexical_timestamp_and_rowid_order_for_valid_rows(tmp_path):
    owner=_pump_service(tmp_path)
    ledger=lifecycle.admitted_ledger(tmp_path)
    try:
        auth=_prepare(ledger,owner,'d38-last-stop'); op=auth['operation_id']
        with owner.store._lock, owner.store._connect() as conn:
            conn.execute('CREATE INDEX d38_test_stop_lookup ON '
                         'pump_simulation_events(operation_id,event_type,timestamp_utc)')
            for i,(kind,ts) in enumerate([('stop','2026-12-04T00:00:02Z'),
                    ('stop','2026-12-04T00:00:10+00:00'),('stop','2026-12-04T00:00:10+00:00'),
                    ('acknowledge','2026-12-04T00:00:11Z')]):
                conn.execute('INSERT INTO pump_simulation_events '
                    '(event_id,operation_id,resource_key,event_type,expected_version,timestamp_utc,outcome,cycle_number,payload) '
                    'VALUES(?,?,?,?,?,?,?,?,?)',
                    (f'test-{i}',op,auth['resource_key'],kind,1,ts,'observed',1,'{}'))
            original=owner._events(conn,op)
            valid=[(_parse_time(e['timestamp_utc'],'stop'),e['event_id'])
                   for e in original if e['event_type']=='stop']
            query=('SELECT timestamp_utc,event_id FROM pump_simulation_events '
                   "WHERE operation_id=? AND event_type='stop' "
                   'ORDER BY timestamp_utc DESC,rowid DESC LIMIT 1')
            chosen=conn.execute(query,(op,)).fetchone()
            assert (_parse_time(chosen['timestamp_utc'],'stop'),chosen['event_id'])==valid[-1]
            assert chosen['event_id']=='test-2'
            plan=conn.execute('EXPLAIN QUERY PLAN '+query,(op,)).fetchall()
            assert any('d38_test_stop_lookup' in row[3] for row in plan)
            assert not any('TEMP B-TREE' in row[3] for row in plan)
    finally:
        ledger.close()


def test_naive_last_stop_is_not_equivalent_when_an_older_stop_timestamp_is_invalid(tmp_path):
    owner=_pump_service(tmp_path)
    ledger=lifecycle.admitted_ledger(tmp_path)
    try:
        auth=_prepare(ledger,owner,'d38-invalid-stop'); op=auth['operation_id']
        with owner.store._lock, owner.store._connect() as conn:
            for i,ts in enumerate(('0000-invalid','2026-12-04T00:00:10Z')):
                conn.execute('INSERT INTO pump_simulation_events '
                    '(event_id,operation_id,resource_key,event_type,expected_version,timestamp_utc,outcome,cycle_number,payload) '
                    "VALUES(?,?,?,'stop',1,?,'observed',1,'{}')",
                    (f'invalid-test-{i}',op,auth['resource_key'],ts))
            with pytest.raises(PumpSimulationError,match='ISO-8601'):
                [_parse_time(e['timestamp_utc'],'stop') for e in owner._events(conn,op)
                 if e['event_type']=='stop']
            naive=conn.execute("SELECT timestamp_utc FROM pump_simulation_events WHERE operation_id=? "
                "AND event_type='stop' ORDER BY timestamp_utc DESC,rowid DESC LIMIT 1",(op,)).fetchone()
            assert _parse_time(naive[0],'stop')  # naive optimization wrongly accepts
    finally:
        ledger.close()


def test_test_only_invalid_timestamp_index_keeps_naive_last_stop_fail_closed(tmp_path):
    """Proposal feasibility only: both invalid detection and ordering are needed."""
    owner=_pump_service(tmp_path)
    ledger=lifecycle.admitted_ledger(tmp_path)
    def valid_timestamp(value):
        try:
            _parse_time(value,'stop')
        except PumpSimulationError:
            return 0
        return 1
    try:
        auth=_prepare(ledger,owner,'d38-indexed-invalid'); op=auth['operation_id']
        with owner.store._lock, owner.store._connect() as conn:
            conn.create_function('d38_test_stop_valid',1,valid_timestamp,deterministic=True)
            conn.execute('CREATE INDEX d38_test_stop_validity ON '
                'pump_simulation_events(operation_id,event_type,d38_test_stop_valid(timestamp_utc))')
            conn.execute('CREATE INDEX d38_test_stop_order ON '
                'pump_simulation_events(operation_id,event_type,timestamp_utc)')
            def insert(i,ts):
                conn.execute('INSERT INTO pump_simulation_events '
                    '(event_id,operation_id,resource_key,event_type,expected_version,timestamp_utc,outcome,cycle_number,payload) '
                    "VALUES(?,?,?,'stop',1,?,'observed',1,'{}')",(f'validity-{i}',op,auth['resource_key'],ts))
            for i in range(2000):
                insert(i,'2026-12-04T00:00:%02dZ' % (i%60))
            invalid=("SELECT event_id FROM pump_simulation_events INDEXED BY d38_test_stop_validity "
                "WHERE operation_id=? AND event_type='stop' AND d38_test_stop_valid(timestamp_utc)=0 LIMIT 1")
            assert conn.execute(invalid,(op,)).fetchone() is None
            insert('bad','0000-invalid')
            with pytest.raises(PumpSimulationError):
                [_parse_time(e['timestamp_utc'],'stop') for e in owner._events(conn,op)
                 if e['event_type']=='stop']
            assert conn.execute(invalid,(op,)).fetchone()[0]=='validity-bad'
            plan=conn.execute('EXPLAIN QUERY PLAN '+invalid,(op,)).fetchall()
            assert any('d38_test_stop_validity' in row[3] and 'operation_id=?' in row[3] for row in plan)
            assert not any('TEMP B-TREE' in row[3] for row in plan)
    finally:
        ledger.close()


@pytest.mark.parametrize('elapsed', [0, 301])
def test_summary_and_public_get_match_on_independent_owner_copies(tmp_path,elapsed):
    import sqlite3
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation
    owner=_pump_service(tmp_path)
    ledger=lifecycle.admitted_ledger(tmp_path)
    try:
        auth=_prepare(ledger,owner,'d38-summary-copies'); op=auth['operation_id']
        paths=[tmp_path/'candidate.sqlite',tmp_path/'public.sqlite']
        with owner.store._connect() as source:
            for path in paths:
                with sqlite3.connect(path) as target:
                    source.backup(target)
        candidate_owner=PumpSimulation(GreenhouseStore(paths[0]))
        public_owner=PumpSimulation(GreenhouseStore(paths[1]))
        now=_domain_now()+timedelta(seconds=elapsed)
        candidate=_summary_prototype(candidate_owner,op,now)
        public=public_owner.get(op,now=now); public.pop('events')
        assert candidate==public
        def durable(owner):
            with owner.store._connect() as c:
                operation=tuple(c.execute('SELECT status,version,payload FROM pump_simulation_operations '
                                          'WHERE operation_id=?',(op,)).fetchone())
                events=[tuple(r) for r in c.execute('SELECT event_id,event_type,outcome,payload '
                            'FROM pump_simulation_events WHERE operation_id=? ORDER BY rowid',(op,))]
                return operation,events
        assert durable(candidate_owner)==durable(public_owner)
        if elapsed:
            assert candidate['status']=='failed'
    finally:
        ledger.close()
