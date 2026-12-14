"""Live-process protection checks inspect SQLite directly, not snapshot ticks."""
from datetime import datetime, timedelta, timezone
from threading import Event
import time

import pytest

from iot.f04_device_protection import SimulationProtectionLoop
from iot.f04_main_node import DurablePumpReceiver, MainNodeSimulator, PumpReceiverRefused
from services.pump_simulation import resource_key
from test_f04_device_pump_receiver import command


@pytest.fixture
def setup(tmp_path):
    node=MainNodeSimulator('node-1','boot-1','session-1',binding_revision=2)
    key=resource_key('farm-1','plot-1'); path=tmp_path/'pump.sqlite'
    receiver=DurablePumpReceiver(path=path,node=node,resource_key=key,create=True)
    return node,key,path,receiver


def read(receiver):
    with receiver._connect() as conn:
        state=conn.execute('SELECT state,deadline FROM device_pump').fetchone()
        op=conn.execute('SELECT state,ended_at FROM device_operations').fetchone()
        return dict(state),dict(op)


def start_run(node,key,r):
    now=datetime.now(timezone.utc)
    node.receive_pump_command(r,command(now,key,duration=1),now=now)
    return now


def test_deadline_fires_without_traffic_snapshot_or_broker(setup):
    node,key,path,r=setup
    started=start_run(node,key,r)
    # No broker or MQTT client exists during this control.
    with SimulationProtectionLoop(receiver=r,node=node,interval_s=.02) as loop:
        until=time.monotonic()+4
        while time.monotonic()<until:
            state,op=read(r)
            if state['state']=='failed': break
            time.sleep(.02)
        assert loop.is_alive and loop.failure is None
        assert state['state']==op['state']=='failed'
        ended=datetime.fromisoformat(op['ended_at'].replace('Z','+00:00'))
        deadline=datetime.fromisoformat(state['deadline'].replace('Z','+00:00'))
        assert deadline <= ended <= datetime.now(timezone.utc)
        time.sleep(.08)
        assert read(r)[1]['ended_at']==op['ended_at']


def test_interruption_and_restart_after_deadline_preserve_actual_recovery_time(setup):
    node,key,path,r=setup
    start_run(node,key,r)
    loop=SimulationProtectionLoop(receiver=r,node=node,interval_s=.03).start()
    loop.close()
    time.sleep(1.1)
    assert read(r)[0]['state']=='running'  # stopped process cannot provide safety
    before=datetime.now(timezone.utc)
    reopened=DurablePumpReceiver(path=path,node=node,resource_key=key)
    with SimulationProtectionLoop(receiver=reopened,node=node,interval_s=.03):
        state,op=read(reopened)
        assert state['state']=='failed'
        ended=datetime.fromisoformat(op['ended_at'].replace('Z','+00:00'))
        assert before <= ended <= datetime.now(timezone.utc)


def test_clock_regression_terminates_loop_and_is_visible(setup):
    node,key,path,r=setup
    now=start_run(node,key,r)
    clock={'now':now}
    loop=SimulationProtectionLoop(receiver=r,node=node,interval_s=.02,clock=lambda:clock['now']).start()
    try:
        clock['now']=now-timedelta(seconds=1)
        until=time.monotonic()+2
        while loop.is_alive and time.monotonic()<until: time.sleep(.01)
        assert isinstance(loop.failure,PumpReceiverRefused)
        assert not loop.is_alive
        assert read(r)[0]['state']=='running'  # no invented terminal instant
    finally:
        loop.close()


def test_clock_regression_on_restart_is_refused(setup):
    node,key,path,r=setup
    now=start_run(node,key,r)
    loop=SimulationProtectionLoop(receiver=r,node=node,clock=lambda:now-timedelta(seconds=1))
    with pytest.raises(PumpReceiverRefused,match='clock regressed'):
        loop.start()
    assert loop.failure is not None and not loop.is_alive
