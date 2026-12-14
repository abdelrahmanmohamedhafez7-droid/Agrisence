"""Independent D42 test-only populated interrupted assignment review."""
import json
import os
import select
import signal
import subprocess
import sys
import time
from dataclasses import replace

import pytest
from iot import f03_schema
from test_f04_owner_stop_admission import world
from test_f04_stop_final_admission import prepare, reserve
from f04_d42_review_testbed import review_disposable_assignment
from f04_d42_supervisor_testbed import DisposableChild


_CHILD = r'''
import sys
from iot import f03_schema
assignment=f03_schema.assign(sys.argv[1], environment=sys.argv[2])
holder=f03_schema.admit_owned(assignment)
print('ACTIVE', flush=True)
# Deliberately blocked supervised test process; not a Paho publication.
sys.stdin.buffer.read(1)
'''


def test_populated_possible_send_survives_supervised_child_death_and_review(world, tmp_path):
    pump, ledger, stop, now, op, cmd, claim, gateway, transport = prepare(world)
    reserve(ledger, claim, now)
    assignment = ledger.assignment
    before = ledger.execute('SELECT state,reserved_at_utc,sent_at_utc FROM f03_command_outbox WHERE command_id=?',
                            (cmd.command_id,)).fetchone()
    assert before[0] == 'CLAIMED' and before[1] and before[2] is None
    ledger.close()
    supervisor = DisposableChild([sys.executable, '-B', '-c', _CHILD, str(assignment.root), assignment.environment])
    child = supervisor.process
    try:
        ready, _, _ = select.select([child.stdout], [], [], 15)
        assert ready, 'child did not acquire ownership in time'
        assert child.stdout.readline().strip() == b'ACTIVE'
        with pytest.raises(Exception, match='already held|ownership'):
            f03_schema.admit_owned(assignment)
        with pytest.raises(Exception, match='already held|ownership'):
            review_disposable_assignment(assignment, test_parent=tmp_path)
        assert supervisor.wait_until_dead(.02) is None
        assert not supervisor.confirmed_dead and child.poll() is None
        started = time.monotonic()
        assert supervisor.terminate_and_confirm(timeout=5) == -signal.SIGKILL
        assert supervisor.confirmed_dead
        elapsed = time.monotonic()-started
        assert elapsed < 5
        print('D42_SUPERVISION', json.dumps({'death_confirmed_wait_status': child.returncode,
              'pidfd_used': True, 'elapsed_seconds': elapsed, 'fault': 'blocked_pipe_read_not_paho',
              'descendants_tested': False}, sort_keys=True))
        packet, canonical, digest = review_disposable_assignment(assignment, test_parent=tmp_path)
        assert packet['record_state'] == 'active' and packet['counts']['f03_command_ledger'] >= 2
        assert any(row[0] == cmd.command_id and row[2] == 'CLAIMED' and row[3] and row[4] is None
                   for row in packet['reserved_attempts'])
        assert packet['owner_provenance'] == packet['cross_store_accounting'] == 'UNREVIEWED'
        assert packet['resume_authority'] is False and len(digest) == 64
        assert json.loads(canonical) == packet
        assert review_disposable_assignment(assignment, test_parent=tmp_path)[2] == digest
        with pytest.raises(ValueError, match='environment mismatch'):
            review_disposable_assignment(replace(assignment, environment='wrong-test-environment'), test_parent=tmp_path)
        with pytest.raises(f03_schema.OwnershipRecordError, match='ACTIVE|active|previous holder'):
            f03_schema.admit_owned(assignment)
        # Baseline and F03 marker remain untouched: reviewing grants no authority.
        assert json.loads((assignment.root / f03_schema.OWNERSHIP_RECORD).read_bytes())['state'] == 'active'
        with pytest.raises(ValueError, match='identity changed'):
            review_disposable_assignment(replace(assignment, identity='0:0'), test_parent=tmp_path)
        assert not transport.sent
    finally:
        supervisor.close()


def test_review_refuses_clean_assignment_without_changing_baseline(world, tmp_path):
    _, ledger, _, _, _, _ = world
    assignment = ledger.assignment
    ledger.close()
    with pytest.raises(ValueError, match='not an interrupted assignment'):
        review_disposable_assignment(assignment, test_parent=tmp_path)
    # A clean assignment is still admitted through the existing supported interface.
    with f03_schema.admit_owned(assignment): pass


def test_live_same_process_f03_owner_excludes_second_admission_and_review(world, tmp_path):
    _, holder, _, _, _, _ = world
    with pytest.raises(Exception, match='already held|ownership'):
        f03_schema.admit_owned(holder.assignment)
    with pytest.raises(Exception, match='already held|ownership'):
        review_disposable_assignment(holder.assignment, test_parent=tmp_path)
    f03_schema.require_live_owned_handle(holder, consumer='d42-test')


_FORKING_CHILD = r'''
import os, sys
from iot import f03_schema
assignment=f03_schema.assign(sys.argv[1], environment=sys.argv[2])
holder=f03_schema.admit_owned(assignment)
pid=os.fork()
if pid == 0:
    sys.stdin.buffer.read(1)
    os._exit(0)
print(pid, flush=True)
os._exit(0)
'''


def test_inherited_flock_remains_held_after_direct_parent_death(world):
    """A real forked descendant retains the F03 lock; no process-tree claim."""
    _, ledger, _, _, _, _ = world
    assignment = ledger.assignment; ledger.close()
    supervisor = DisposableChild([sys.executable, '-B', '-c', _FORKING_CHILD,
                                  str(assignment.root), assignment.environment])
    descendant_fd = None
    try:
        ready, _, _ = select.select([supervisor.process.stdout], [], [], 15)
        assert ready
        descendant_pid = int(supervisor.process.stdout.readline())
        # The forked child blocks on the still-open stdin pipe; pidfd binds its
        # live identity before the direct parent is observed exiting.
        descendant_fd = os.pidfd_open(descendant_pid, 0)
        assert supervisor.wait_until_dead(5) == 0
        assert supervisor.confirmed_dead
        with pytest.raises(Exception, match='already held|ownership'):
            with f03_schema.ownership_lock(assignment.root):
                pass
        signal.pidfd_send_signal(descendant_fd, signal.SIGKILL)
        ready, _, _ = select.select([descendant_fd], [], [], 5)
        assert ready, 'forked lock holder termination was not observed'
        with f03_schema.ownership_lock(assignment.root): pass
        with pytest.raises(f03_schema.OwnershipRecordError, match='ACTIVE|active|previous holder'):
            f03_schema.admit_owned(assignment)
        print('D42_INHERITED_FLOCK', json.dumps({'direct_child_dead': True,
            'descendant_pidfd_terminated': True, 'lock_survived_parent': True,
            'interrupted_admission_refused': True}, sort_keys=True))
    finally:
        if descendant_fd is not None:
            if not select.select([descendant_fd], [], [], 0)[0]:
                signal.pidfd_send_signal(descendant_fd, signal.SIGKILL)
                assert select.select([descendant_fd], [], [], 5)[0]
            os.close(descendant_fd)
        supervisor.close()
