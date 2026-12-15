"""Early containment controls only; not real gateway or D43 qualification."""
import json
import os
from pathlib import Path
import time
import pytest
from iot import f03_schema
from iot.f02_b1_preflight import SnapshotRejected
from iot.f04_gateway_supervision import GatewayProcess, SupervisionRefused
from test_f04_owner_stop_admission import world


def test_containment_and_f03_ownership_live_and_clean_exit(world, tmp_path):
    _, ledger, _, _, _, _ = world
    assignment = ledger.assignment
    ledger.close()
    evidence = tmp_path/'evidence'; release = tmp_path/'release'
    p = GatewayProcess(assignment=assignment, factory='f04_d43_supervised_fixture:run',
                       config={'evidence':str(evidence), 'release':str(release)})
    try:
        assert p.wait_admitted(10)
        until = time.monotonic()+10
        while not evidence.exists() and p.process.poll() is None and time.monotonic()<until:
            time.sleep(.01)
        assert json.loads(evidence.read_text()) == {'fork': 1, 'exec': 1, 'clone3': 38}
        with pytest.raises(SnapshotRejected, match="ownership already held"): f03_schema.admit_owned(assignment)
        assert p.wait_death(.01) is None
        with pytest.raises(SupervisionRefused): p.close()
        release.touch()
        assert p.wait_death(10) == 0
        with f03_schema.admit_owned(assignment): pass
    finally:
        if not p.death_confirmed: p.kill_and_wait(5)
        p.close()


def test_confirmed_kill_does_not_authorize_active_assignment(world, tmp_path):
    _, ledger, _, _, _, _ = world
    assignment = ledger.assignment
    ledger.close()
    evidence = tmp_path/'evidence'; release = tmp_path/'release'
    p = GatewayProcess(assignment=assignment, factory='f04_d43_supervised_fixture:run',
                       config={'evidence':str(evidence), 'release':str(release)})
    try:
        assert p.wait_admitted(10)
        assert p.kill_and_wait(5) < 0 and p.death_confirmed
        with pytest.raises(f03_schema.OwnershipRecordError, match='ACTIVE|active|previous holder'):
            f03_schema.admit_owned(assignment)
    finally:
        if not p.death_confirmed: p.kill_and_wait(5)
        p.close()
