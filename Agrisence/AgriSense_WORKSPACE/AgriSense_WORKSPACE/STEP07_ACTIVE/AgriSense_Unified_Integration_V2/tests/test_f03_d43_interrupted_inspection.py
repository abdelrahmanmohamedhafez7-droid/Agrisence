"""Supported offline F03 inspection; no recovery or owner authorization."""
from dataclasses import replace
import hashlib
import json
import select
import sys

import pytest
from iot import f03_schema
from iot.f03_owned_recovery_inspection import inspect_interrupted, RecoveryInspectionRefused
from test_f04_owner_stop_admission import world
from test_f04_stop_final_admission import prepare, reserve
from test_f04_d42_disposable_review import _CHILD
from f04_d42_supervisor_testbed import DisposableChild


def test_live_owner_and_clean_record_are_refused_without_mutation(world):
    _, ledger, _, _, _, _ = world
    assignment = ledger.assignment
    with pytest.raises(Exception, match='already held|ownership'):
        inspect_interrupted(assignment)
    ledger.close()
    with pytest.raises(RecoveryInspectionRefused, match='not marked interrupted'):
        inspect_interrupted(assignment)
    with f03_schema.admit_owned(assignment): pass


def test_populated_unclean_review_preserves_reserved_state_and_refuses_takeover(world):
    _, ledger, _, now, _, command, claim, _, transport = prepare(world)
    reserve(ledger, claim, now)
    assignment = ledger.assignment; ledger.close()
    supervisor = DisposableChild([sys.executable, '-B', '-c', _CHILD,
                                  str(assignment.root), assignment.environment])
    try:
        assert select.select([supervisor.process.stdout], [], [], 15)[0]
        assert supervisor.process.stdout.readline().strip() == b'ACTIVE'
        with pytest.raises(Exception, match='already held|ownership'):
            inspect_interrupted(assignment)
        assert supervisor.terminate_and_confirm(5) < 0
        names = [f03_schema.OWNERSHIP_RECORD, f03_schema.LEDGER_FILENAME,
                 f03_schema.LEDGER_FILENAME + '-wal', f03_schema.LEDGER_FILENAME + '-shm']
        def hashes():
            return {n: hashlib.sha256((assignment.root/n).read_bytes()).hexdigest()
                    if (assignment.root/n).exists() else None for n in names}
        before = hashes()
        result = inspect_interrupted(assignment)
        packet = json.loads(result.canonical_packet)
        assert hashlib.sha256(result.canonical_packet).hexdigest() == result.sha256
        assert result == inspect_interrupted(assignment) and hashes() == before
        assert packet['record_state'] == 'active' and packet['authorized_to_recover'] is False
        assert packet['sender_quiescence'] == packet['owner_provenance'] == packet['cross_store_accounting'] == 'UNREVIEWED'
        assert any(row[0] == command.command_id and row[2] == 'CLAIMED' and row[3] and row[4] is None
                   for row in packet['reserved_attempts'])
        with pytest.raises(RecoveryInspectionRefused, match='identity mismatch'):
            inspect_interrupted(replace(assignment, identity='0:0'))
        with pytest.raises(RecoveryInspectionRefused, match='environment mismatch'):
            inspect_interrupted(replace(assignment, environment='other'))
        with pytest.raises(f03_schema.OwnershipRecordError, match='ACTIVE|active|previous holder'):
            f03_schema.admit_owned(assignment)
        assert not transport.sent and hashes() == before
    finally: supervisor.close()


def test_changed_source_on_final_recheck_refuses_without_updating_record(world, monkeypatch):
    import iot.f03_owned_recovery_inspection as inspection
    _, ledger, _, _, _, _ = world
    assignment=ledger.assignment; ledger.close()
    child=DisposableChild([sys.executable, '-B', '-c', _CHILD, str(assignment.root), assignment.environment])
    try:
        assert select.select([child.process.stdout], [], [], 15)[0]
        assert child.process.stdout.readline().strip() == b'ACTIVE'
        assert child.terminate_and_confirm(5) < 0
        record=assignment.root / f03_schema.OWNERSHIP_RECORD
        before=hashlib.sha256(record.read_bytes()).hexdigest()
        real=inspection._read_source; reads=[]
        def mutate_recheck(dirfd, name, **kwargs):
            value=real(dirfd,name,**kwargs)
            if name == f03_schema.LEDGER_FILENAME:
                reads.append(True)
                if len(reads)==2:
                    meta,data=value
                    meta=dict(meta); meta['sha256']='0'*64
                    return meta,data
            return value
        monkeypatch.setattr(inspection,'_read_source',mutate_recheck)
        with pytest.raises(RecoveryInspectionRefused, match='source changed'):
            inspect_interrupted(assignment)
        assert len(reads)==2 and hashlib.sha256(record.read_bytes()).hexdigest()==before
        with pytest.raises(f03_schema.OwnershipRecordError, match='ACTIVE|active|previous holder'):
            f03_schema.admit_owned(assignment)
    finally: child.close()
