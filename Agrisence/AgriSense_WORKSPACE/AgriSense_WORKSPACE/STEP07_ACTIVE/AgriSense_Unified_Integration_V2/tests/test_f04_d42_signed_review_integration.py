"""TEST signatures bind real disposable review bytes, never grant takeover."""
import hashlib
import os
import select
import sys
import pytest
from iot import f03_schema
from test_f04_owner_stop_admission import world
from test_f04_stop_final_admission import prepare, reserve
from test_f04_d42_disposable_review import _CHILD
from test_f04_d42_test_authorization import fresh_test_keypair
from f04_d42_review_testbed import review_disposable_assignment
from f04_d42_supervisor_testbed import DisposableChild
from f04_d42_test_authorization import (TestAuthorizationRefused as Refused,
    create_test_token, verify_and_consume_test_token)


def test_signed_real_disposable_packet_does_not_authorize_takeover(world, tmp_path):
    _, ledger, _, now, _, command, claim, _, _ = prepare(world)
    reserve(ledger, claim, now)
    assignment = ledger.assignment; ledger.close()
    supervisor = DisposableChild([sys.executable, '-B', '-c', _CHILD,
                                  str(assignment.root), assignment.environment])
    try:
        assert select.select([supervisor.process.stdout], [], [], 15)[0]
        assert supervisor.process.stdout.readline().strip() == b'ACTIVE'
        assert supervisor.terminate_and_confirm(5) < 0
        packet, encoded, digest = review_disposable_assignment(assignment, test_parent=tmp_path)
        assert any(row[0] == command.command_id for row in packet['reserved_attempts'])
        assert digest == hashlib.sha256(encoded).hexdigest()
        private, public = fresh_test_keypair()
        token = create_test_token(private_key=private, public_key=public, packet_bytes=encoded,
                                  nonce=os.urandom(16).hex(), issued=100, expires=200)
        del private
        record = assignment.root / f03_schema.OWNERSHIP_RECORD
        before = hashlib.sha256(record.read_bytes()).hexdigest()
        args = dict(token=token, public_key=public, packet_bytes=encoded,
                    replay_db=tmp_path / 'test-replay.sqlite', now=150)
        assert verify_and_consume_test_token(**args)['recovery_authority'] is False
        with pytest.raises(Refused, match='already consumed'):
            verify_and_consume_test_token(**args)
        assert hashlib.sha256(record.read_bytes()).hexdigest() == before
        with pytest.raises(f03_schema.OwnershipRecordError, match='ACTIVE|active|previous holder'):
            f03_schema.admit_owned(assignment)
    finally:
        supervisor.close()
