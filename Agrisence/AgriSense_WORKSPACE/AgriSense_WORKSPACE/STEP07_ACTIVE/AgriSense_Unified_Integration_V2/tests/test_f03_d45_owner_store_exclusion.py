"""Actual separate owner-store mutation while F03's cooperating flock is held."""
import json
import subprocess
import sys
from iot.f03_schema import ownership_lock
from test_f04_owner_stop_admission import world


def test_f03_flock_does_not_exclude_separate_owner_writer(world):
    pump, ledger, _, now, path, operation = world
    assignment=ledger.assignment
    ledger.close()
    script='''
import json,sys
from datetime import datetime
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation
path,op_id,version,when=sys.argv[1:]
service=PumpSimulation(GreenhouseStore(path))
value=service.transition(op_id,event_type="fail",event_id="d45-independent-writer",
    expected_version=int(version),farm="farm-1",plot="plot-1",
    now=datetime.fromisoformat(when),simulation=True,simulation_confirmed=True,
    evidence={"reason":"independent protective fault"})
print(json.dumps({"status":value["status"],"version":value["version"]}))
'''
    with ownership_lock(assignment.root):
        result=subprocess.run([sys.executable,'-B','-c',script,str(path),operation['operation_id'],
            str(operation['version']),now.isoformat()],capture_output=True,text=True,timeout=20)
        assert result.returncode==0, result.stderr
        observed=json.loads(result.stdout)
        assert observed['status']=='failed' and observed['version']>operation['version']
        assert pump.get(operation['operation_id'],now=now)['status']=='failed'


def _recovery_stores(tmp_path, assignment, owner_path):
    import sqlite3
    from iot.f02_database import DB_NAME
    from iot.f03_owned_recovery import RecoveryStores, _identity, _owner_schema_digest
    import f04_lifecycle_support as L
    f02_root=L.provision(tmp_path,name='d46-f02'); L.open_session(f02_root)
    conn=sqlite3.connect(owner_path.as_uri()+'?mode=ro',uri=True)
    try: digest=_owner_schema_digest(conn)
    finally: conn.close()
    return RecoveryStores(assignment=assignment,f02_root=f02_root,
        f02_identity=_identity(f02_root/DB_NAME),owner_path=owner_path,
        owner_identity=_identity(owner_path),owner_schema_sha256=digest)


def test_recovery_exclusion_blocks_real_owner_writer_then_releases(world,tmp_path):
    import select
    from iot.f03_owned_recovery import RecoveryExclusion
    pump, ledger, _, now, path, operation = world
    assignment=ledger.assignment;ledger.close()
    stores=_recovery_stores(tmp_path,assignment,path)
    script='''
import json,sys
from datetime import datetime
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation
path,op_id,version,when=sys.argv[1:]
service=PumpSimulation(GreenhouseStore(path))
print("READY",flush=True)
sys.stdin.readline()
value=service.transition(op_id,event_type="fail",event_id="d46-protective-writer",
    expected_version=int(version),farm="farm-1",plot="plot-1",now=datetime.fromisoformat(when),
    simulation=True,simulation_confirmed=True,evidence={"reason":"protective fault"})
print(json.dumps({"status":value["status"],"version":value["version"]}),flush=True)
'''
    child=subprocess.Popen([sys.executable,'-B','-c',script,str(path),operation['operation_id'],
        str(operation['version']),now.isoformat()],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
        assert select.select([child.stdout],[],[],10)[0] and child.stdout.readline().strip()=='READY'
        with RecoveryExclusion(stores,timeout_s=.5) as recovery:
            assert recovery.owner.in_transaction and recovery.f03.in_transaction and recovery.f02.in_transaction
            import sqlite3
            import pytest
            with pytest.raises(sqlite3.OperationalError,match='readonly'):
                recovery.owner.execute('CREATE TABLE disallowed_mutation(x)')
            child.stdin.write('go\n');child.stdin.flush()
            assert not select.select([child.stdout],[],[],.5)[0]
            assert child.poll() is None
        output,error=child.communicate(timeout=15)
        assert child.returncode==0, error
        assert json.loads(output)['status']=='failed'
        assert pump.get(operation['operation_id'],now=now)['status']=='failed'
    finally:
        if child.poll() is None:
            child.kill();child.wait(timeout=5)


def test_recovery_lock_failure_releases_both_flocks(world,tmp_path):
    import sqlite3
    import pytest
    from iot.f03_owned_recovery import RecoveryExclusion
    from iot.f02_b1_preflight import sandbox_startup_lock
    _,ledger,_,_,path,_=world;assignment=ledger.assignment;ledger.close()
    stores=_recovery_stores(tmp_path,assignment,path)
    busy=sqlite3.connect(path,isolation_level=None);busy.execute('BEGIN IMMEDIATE')
    try:
        with pytest.raises(sqlite3.OperationalError,match='locked'):
            with RecoveryExclusion(stores,timeout_s=.1): pass
        with ownership_lock(assignment.root):
            with sandbox_startup_lock(stores.f02_root,blocking=False): pass
    finally:
        busy.rollback();busy.close()


def test_state_token_changes_after_protective_owner_mutation(world,tmp_path):
    from iot.f03_owned_recovery import RecoveryExclusion
    pump,ledger,_,now,path,operation=world;assignment=ledger.assignment;ledger.close()
    stores=_recovery_stores(tmp_path,assignment,path)
    with RecoveryExclusion(stores) as review:
        first=review.state_token()
    with RecoveryExclusion(stores) as review:
        assert review.state_token()==first
    pump.transition(operation['operation_id'],event_type='fail',event_id='d46-stale-review',
        expected_version=operation['version'],farm='farm-1',plot='plot-1',now=now,
        simulation=True,simulation_confirmed=True,evidence={'reason':'protective'})
    with RecoveryExclusion(stores) as review:
        assert review.state_token()!=first


def test_aliased_or_wrong_owner_store_is_refused(world,tmp_path):
    from dataclasses import replace
    import pytest
    from iot.f03_owned_recovery import RecoveryExclusion, RecoveryRefused
    from iot.f03_schema import LEDGER_FILENAME
    _,ledger,_,_,path,_=world; assignment=ledger.assignment;ledger.close()
    stores=_recovery_stores(tmp_path,assignment,path)
    alias=replace(stores,owner_path=assignment.root/LEDGER_FILENAME,owner_identity=assignment.identity)
    with pytest.raises(RecoveryRefused,match='aliased'):
        with RecoveryExclusion(alias): pass
    wrong=replace(stores,owner_identity='0:0')
    with pytest.raises(RecoveryRefused,match='identity mismatch'):
        with RecoveryExclusion(wrong): pass
    with ownership_lock(assignment.root): pass


def test_recovery_reserves_each_f03_and_f02_actual_database(world,tmp_path):
    import sqlite3
    from iot.f03_owned_recovery import RecoveryExclusion
    from iot.f03_schema import LEDGER_FILENAME
    from iot.f02_database import DB_NAME
    _,ledger,_,_,path,_=world; assignment=ledger.assignment; ledger.close()
    stores=_recovery_stores(tmp_path,assignment,path)
    script='''
import sqlite3,sys
c=sqlite3.connect(sys.argv[1],timeout=.1,isolation_level=None)
try:
    c.execute('BEGIN IMMEDIATE')
except sqlite3.OperationalError as e:
    print(str(e)); sys.exit(3)
else:
    c.rollback(); print('acquired')
finally: c.close()
'''
    for database in (assignment.root/LEDGER_FILENAME,stores.f02_root/DB_NAME):
        with RecoveryExclusion(stores):
            blocked=subprocess.run([sys.executable,'-B','-c',script,str(database)],
                                   capture_output=True,text=True,timeout=5)
            assert blocked.returncode==3 and 'locked' in blocked.stdout, blocked.stderr
        free=subprocess.run([sys.executable,'-B','-c',script,str(database)],
                            capture_output=True,text=True,timeout=5)
        assert free.returncode==0 and 'acquired' in free.stdout, free.stderr


def test_recovery_does_not_create_missing_store(world,tmp_path):
    from dataclasses import replace
    import pytest
    from iot.f03_owned_recovery import RecoveryExclusion
    from iot.f02_b1_preflight import SnapshotRejected
    _,ledger,_,_,path,_=world; assignment=ledger.assignment; ledger.close()
    stores=_recovery_stores(tmp_path,assignment,path)
    missing=path.parent/'missing-owner.sqlite3'
    with pytest.raises(SnapshotRejected,match='missing or inaccessible'):
        with RecoveryExclusion(replace(stores,owner_path=missing)): pass
    assert not missing.exists()
