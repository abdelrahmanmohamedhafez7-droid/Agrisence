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
