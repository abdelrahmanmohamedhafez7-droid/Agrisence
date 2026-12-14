"""Actual F04 adapter/outbox consumer remains fail-closed for pump stop."""
from types import SimpleNamespace

import pytest

from iot import f03_outbox
from iot.f04_gateway import _OutboxTransportAdapter
from test_f04_owner_stop_admission import world
from test_f04_owner_stop_binding import _submit_wire


@pytest.mark.parametrize('owner_intent', [False, True])
def test_direct_outbox_stop_cannot_reach_transport(world, owner_intent):
    pump, ledger, stop, now, _, _ = world
    # Valid F03-issued stop; optional owner admission/binding/intention still
    # does not independently solve the owner-to-device publication race.
    pump.authorize_stop(ledger=ledger, submission=stop, now=now)
    command = _submit_wire(ledger, stop, now)
    pump.bind_stop_command(ledger=ledger, submission=stop, command_id=command.command_id, now=now)
    claim = f03_outbox.claim_specific(ledger, command.command_id, 1, owner_token='fence-owner',
                                      now_utc=now.isoformat().replace('+00:00', 'Z'))
    if owner_intent:
        pump.record_stop_publication_intent(ledger=ledger, submission=stop, command_id=command.command_id,
            attempt_no=1, owner_token=claim.owner_token, now=now)
    class RecordingTransport:
        def __init__(self):
            self.sent = []
        def dispatch(self, frame):
            self.sent.append(frame)
            return SimpleNamespace(outcome='dispatched', reason='')
    transport = RecordingTransport()
    adapter = _OutboxTransportAdapter(transport=transport, conn=ledger, command_id=command.command_id,
        attempt_no=claim.attempt_no, topic_for='agrisense/down/n', gateway=None)
    when = now.isoformat().replace('+00:00', 'Z')
    with pytest.raises(f03_outbox.DispatchInterrupted, match='owner-to-device fence'):
        f03_outbox.dispatch(ledger, claim, adapter, now_utc=when)
    assert transport.sent == []
    row = ledger.execute('SELECT state,reserved_at_utc,sent_at_utc FROM f03_command_outbox '
                         'WHERE command_id=? AND attempt_no=?', (command.command_id, 1)).fetchone()
    assert row[0] == 'CLAIMED' and row[1] is not None and row[2] is None
    second = f03_outbox.dispatch(ledger, claim, adapter, now_utc=when)
    assert second.reason == 'ATTEMPT_ALREADY_RESERVED'
    assert transport.sent == []


def test_legacy_f03_simulation_sink_is_not_an_owner_publication_fence(world):
    """F03's legacy in-process sink remains separate and is not an MQTT proof."""
    pump, ledger, stop, now, _, _ = world
    command = _submit_wire(ledger, stop, now)
    claim = f03_outbox.claim_specific(ledger, command.command_id, 1, owner_token='legacy-sink',
                                      now_utc=now.isoformat().replace('+00:00', 'Z'))
    sink = f03_outbox.SimulationDispatchAdapter()
    outcome = f03_outbox.dispatch(ledger, claim, sink, now_utc=now.isoformat().replace('+00:00', 'Z'))
    assert outcome.outcome == 'dispatched' and len(sink.sent) == 1
    with pump.store._connect() as conn:
        assert conn.execute('SELECT count(*) FROM pump_stop_authorizations').fetchone()[0] == 0
    # This fixture sink is an in-process ledger test, not a device, transport or
    # publication; it shows why its semantics must not be mistaken for F04 authority.


def test_direct_outbox_with_real_gateway_and_forged_context_cannot_publish(world):
    from test_f04_owner_gateway_submission import gateway
    pump, ledger, stop, now, _, _ = world
    gw, transport = gateway(ledger, pump, now)
    command = gw.issue_command(submission=stop).command
    when = now.isoformat().replace('+00:00', 'Z')
    claim = f03_outbox.claim_specific(ledger, command.command_id, 1,
                                      owner_token='worker', now_utc=when)
    pump.record_stop_publication_intent(ledger=ledger, submission=stop,
        command_id=command.command_id, attempt_no=1, owner_token='worker', now=now)
    adapter = _OutboxTransportAdapter(transport=transport, conn=ledger,
        command_id=command.command_id, attempt_no=1,
        topic_for=gw._down_topic_for(command), gateway=gw,
        stop_context=(pump,stop,'worker'))
    with pytest.raises(f03_outbox.DispatchInterrupted):
        f03_outbox.dispatch(ledger, claim, adapter, now_utc=when)
    assert not transport.sent
    with pump.store._connect() as conn:
        assert conn.execute('SELECT count(*) FROM pump_stop_publication_admissions').fetchone()[0]==0
        assert conn.execute('SELECT count(*) FROM pump_stop_publication_consumptions').fetchone()[0]==0
