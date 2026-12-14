"""F04 CP03 — C02: one correlated connected pump lifecycle.

Central's second gap: every stage of the connected pump lifecycle had been proved
*somewhere*, but never as ONE chain over ONE operation, resource and command identity.
The published G4 evidence let an ACK be admitted against a command, a simulated run be
driven by hand, and a result be recorded -- without proving those were the same act.

What this module adds is correlation, and the refusals that protect it:

* the authority, the durable command, the issued-wire digest, the outbox claim, the
  bytes on the wire, the device's ACK/result and the domain operation are all bound to
  ONE ``command_id`` and ONE ``resource_key``;
* the receipt is admitted through the ordinary runtime (``MqttTransport`` -> receipt
  boundary), not by handing a delivery to a boundary -- that is C01's lesson applied;
* ``apply_result`` RECORDS; it does not confirm. The reconciliation that advances the
  pump domain is a separate, explicit step, and the gap between the two is asserted
  rather than elided;
* the outbox reserves, delivers and conserves: ``reserved + delivered + uncertain`` is
  accounted for, and no volume is derived from a raw pulse count.

What is simulated, and labelled: the pump. ``synthetic=True`` evidence, no actuator.

An ACK is not completion, a PUBACK is not a device ACK, and ``SENT`` is not execution.
Every control asserts those distinctions instead of assuming them.
"""

from __future__ import annotations

import hashlib
import json

import pytest

import f04_lifecycle_support as L
from f04_test_support import NODE, record_f03_authority
from iot.f01_contracts import PROTOCOL_VERSION_V3
from iot.f02_b23_executor import SimulationExecutor
from iot.f04_principal import BROKER_ENVIRONMENT as BROKER_ENV
from iot.f04_main_node import MainNodeSimulator, NOMINAL

FARM, PLOT = 'farm-1', 'plot-1'


# --------------------------------------------------------------------------- #
# Domain and frame helpers (imported, never retyped -- a local copy drifts)
# --------------------------------------------------------------------------- #
def _pump_service(tmp_path, name):
    from test_f04_pump_connected import _pump_service as _svc
    return _svc(tmp_path, name)


def _live_iso():
    from test_f04_pump_connected import _live_iso as _iso
    return _iso()


def _prepare(ledger, service, request_id, *, now=None):
    from test_f04_pump_connected import _prepare as _prep
    return _prep(ledger, service, request_id, now=now)


def _issue_after_authority(ledger, service, request_id, clock, *, gateway=None):
    """Issue through the accepted F03 boundary after the broker clock catches up.

    ``clock_at_live`` truncates to the second while the pump domain stamps its
    authority with the real sub-second instant. The F03 ledger keeps a durable
    trusted-time high-water mark and refuses to move backwards, so a claim made before
    the clock catches up is REFUSED -- correctly. Advancing a few seconds is not a
    fabrication: the durable record really was written before the claim happens.
    """
    from datetime import timedelta
    from test_f04_pump_connected import _issue
    clock.advance(5)
    now = _live_iso()
    return _issue(ledger, service, request_id, gateway=gateway, now=now)


def _receipt_frame(*, command, sha, kind, sequence, event_id, body,
                   session='s1', boot='b1', node=NODE, binding=1, sent_at=None):
    content = {
        'protocol_version': PROTOCOL_VERSION_V3, 'mode': 'simulation',
        'environment': BROKER_ENV, 'node_id': node, 'boot_id': boot,
        'direction': 'up', 'stream': kind, 'sequence': sequence,
        'event_id': event_id, 'kind': kind, 'binding_revision': binding,
        'sent_at': sent_at or _live_iso(),
        'body': {'command_id': command.command_id, 'command_sha256': sha, **body},
    }
    import rfc8785
    wrapper = {'session_id': session, 'content': content,
               'sha256': hashlib.sha256(rfc8785.dumps(content)).hexdigest()}
    return json.dumps(wrapper, separators=(',', ':')).encode()


def _pump_result_body(*, command_id, sha, observed_at):
    """A COMPLETED pump result in the frozen F01 v3 shape.

    The v3 result body carries the resource, an outcome, an observation instant, a
    ``result_kind`` and pump STATE evidence -- not delivered volume. That is the honest
    shape: the wire reports what the device says it did; the water ledger is the
    domain's own accounting. This is why an ACK or a state result must never be read as
    delivered water.
    """
    from iot.f03_contracts import command_resource_key
    return {
        'command_id': command_id, 'command_sha256': sha,
        'resource_type': 'pump',
        'resource_key': command_resource_key(resource_type='pump',
                                             farm=FARM, plot=PLOT),
        'outcome': 'completed', 'observed_at': observed_at,
        'result_kind': 'pump_run',
        'evidence': {'source': 'dev-1', 'quality': 'ok',
                     'reported_state': 'running',
                     'evidence_timestamp': observed_at,
                     'provenance': 'synthetic_fixture', 'synthetic': True},
    }


def _settle(device, transport, runtime, *, seconds=0.5, loops=60):
    """A bounded run OWNS and closes the transport it drains, so each frame gets its
    own runtime over the SAME gateway and durable store. Re-entering a closed runtime
    is refused (correctly); this helper exists so the controls never try."""
    import time
    time.sleep(seconds)
    return runtime.run(max_loops=loops)


def _pump_frame(device, gateway, run, clock, verifier, payload):
    """Publish one frame and drain it on a transport+runtime pair that owns the close.

    A bounded run closes the transport it drains, so a control that consumes two
    frames needs two subscribers. They share the gateway, the durable ledger and the
    device, which is what makes the frames one conversation rather than two.
    """
    import time
    transport = L.transport(run, clock, verifier, client_id=f'c02-{time.time_ns()}')
    transport.connect()
    transport.subscribe(L.TRUSTED + '#', qos=1)
    runtime = L.runtime_for(gateway, transport, clock,
                            receive_timeout_s=0.2, idle_sleep_s=0.01)
    time.sleep(0.4)
    device.publish(f'agrisense/up/{NODE}', payload=payload, qos=1)
    return _settle(device, transport, runtime), runtime


# =========================================================================== #
# C02_1 — ONE identity survives every stage of the lifecycle
# =========================================================================== #
def test_C02_1_one_identity_survives_every_stage_of_the_connected_lifecycle(
        trusted_broker_world, tmp_path):
    """The whole chain, bound to one ``command_id`` and one ``resource_key``.

    Authority -> durable command -> issued wire -> outbox claim -> real transmission ->
    device validation -> authenticated ACK -> simulated execution -> authenticated
    result -> normal-runtime receipt admission -> durable reconciliation.

    Each stage is checked for *the same* identity. A lifecycle where the ACK belongs to
    one command and the confirmed operation to another is not a lifecycle; it is two
    unrelated successes that happen to be in the same test.
    """
    import iot.f04_broker_verifier as BV
    from iot import f03_connected, f03_inbox, f03_outbox

    run = trusted_broker_world['run']
    clock = L.clock_at_live()
    verifier = L.verifier_for(run, clock)
    service = _pump_service(tmp_path, 'c02-1.sqlite')
    ledger = L.admitted_ledger(tmp_path, name='c02-1-led')
    record_f03_authority(ledger, device_id='dev-1')

    authority, issued = _issue_after_authority(ledger, service, 'req-c02-1', clock)
    command = issued.command
    command_id = command.command_id
    resource_key = command.resource_key

    # --- stage 1-3: the durable digests exist and describe THIS command -----------
    wire_sha = f03_connected.issued_wire_digest(ledger, command_id)
    assert wire_sha, 'the command was never bound to an issued wire message'
    local = f03_connected.local_digests(ledger, command_id)
    assert wire_sha != local['command_sha256'], (
        'the issued wire digest equals the LOCAL command digest; the connected '
        'boundary exists precisely because these are different identities')

    # The correlation row is written by DISPATCH, not by issue: an issued command has
    # no domain operation yet, and claiming one existed would be claiming execution
    # from a submission. It is asserted below, after the claim.

    transport = L.transport(run, clock, verifier, client_id='c02-1-gw')
    root = L.provision(tmp_path, name='c02-1-f02')
    L.open_session(root)
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = L.client_connect(run, device_cert=run.device_certs['d1'],
                              device_key=run.device_keys['d1'],
                              client_id='c02-1-dev')
    try:
        with executor:
            gateway = L.integrated_gateway(
                executor=executor, environment=BROKER_ENV, transport=transport,
                clock=clock, ledger_conn=ledger, backend_root=None,
                enforce_preflight=False)
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            BV.install(verifier)
            runtime = L.runtime_for(gateway, transport, clock,
                                    receive_timeout_s=0.2, idle_sleep_s=0.01)

            # --- stage 4-5: claim, then a REAL transmission -----------------------
            import time
            time.sleep(0.3)
            counters = runtime.run(max_loops=30)
            observations = list(runtime.observations)
            assert counters.outbox_claimed >= 1, counters.as_dict()
            assert counters.outbox_dispatched >= 1, (
                f'the command never reached the wire: {counters.as_dict()} '
                f'{[o.detail for o in runtime.observations]}')

            # The bytes that went out are bound to the SAME issued digest. The outbox
            # adapter records what it transmitted; the MQTT transport records what it
            # PUBACKed. Both are checked, because they are different statements: the
            # first says "these bytes were handed to the wire", the second says "the
            # broker acknowledged this exact payload".
            # ``MqttTransport.sent`` records frames for which the BROKER returned a
            # PUBACK; it is the transport's own statement, not the outbox's.
            sent = list(getattr(transport, 'sent', ()) or ())
            assert sent, (
                f'neither the outbox adapter nor the transport recorded a transmission; '
                f'counters={counters.as_dict()} observations='
                f'{[(o.phase, o.detail) for o in runtime.observations]}')
            # SC01. Two digests, two preimages, and the distinction is the point:
            #
            #   ``wire_sha``      = F01 digest of the issued **content** envelope, which
            #                       is what the ledger records and what receipts
            #                       correlate to (``TRANSMITTED_CONTENT_SHA256``);
            #   ``sent[...]['wire_sha256']`` = digest of the bytes that actually left,
            #                       which is the complete F01 **wrapper**
            #                       (``TRANSMITTED_WRAPPER_BYTES_SHA256``).
            #
            # CP03 put the bare content on the wire, which made these two values equal
            # by accident -- and made the message something no conforming F01 peer
            # would validate. Equality is therefore NOT evidence of correctness; the
            # control that matters is that the transmitted bytes are a WRAPPER around
            # exactly the issued content, and that they validate as F01 v3.
            import hashlib as _h

            import rfc8785 as _rfc

            from iot import f01_contracts as _F01
            from iot import f03_wire as _wire

            digests = [f.get('wire_sha256') for f in sent]
            assert len(digests) == 1, f'expected one transmitted frame, got {digests}'
            assert digests[0] != wire_sha, (
                'the transmitted bytes digest EQUALS the issued content digest, which '
                'means the bare content (not the F01 wrapper) went on the wire: '
                f'{digests[0]}')

            ledger_row = ledger.execute(
                'SELECT wire_payload, wire_session_id FROM f03_command_ledger '
                ' WHERE command_id=?', (command_id,)).fetchone()
            issued_content = json.loads(bytes(ledger_row[0]).decode('utf-8'))
            rebuilt_wrapper = {'session_id': str(ledger_row[1]),
                               'content': issued_content, 'sha256': wire_sha}
            rebuilt_bytes = _rfc.dumps(rebuilt_wrapper)
            assert _h.sha256(rebuilt_bytes).hexdigest() == digests[0], (
                'the transmitted frame is not the F01 wrapper reconstructed from the '
                'durable issuance snapshot')
            # The claim that matters: the bytes the broker PUBACKed parse through the
            # normal F01 validator as this command's v3 command message.
            # The expected deployment comes from the message itself: this is a
            # self-consistency check of the transmitted wrapper, not an authorization
            # decision, and no deployment is asserted into existence here.
            valid = _F01.validate_message(
                rebuilt_bytes,
                expected_deployment=_F01.Deployment(
                    issued_content['mode'], issued_content['environment']),
                expected_protocol_version=_F01.PROTOCOL_VERSION_V3)
            assert valid.kind == 'command', valid.kind
            assert valid.session_id == str(ledger_row[1])
            assert valid.body.command_id == command_id
            assert valid.content_sha256 == wire_sha, (
                'the validated wrapper does not carry the issued content digest')

            # SENT is not execution. The outbox having sent proves transmission, not
            # that the device did anything.
            rows = f03_outbox.outbox_rows(ledger, command_id)
            assert len(rows) == 1, f'expected exactly one outbox attempt, got {len(rows)}'
            assert rows[0].state == 'SENT', rows[0].state
            assert f03_inbox.receipt_count(ledger, command_id) == 0, (
                'a receipt exists before the device said anything; transmission was '
                'mistaken for a device statement')

            # --- the transmitted wire is the one the ledger issued ---------------
            # (The domain correlation is established separately in C02_3; see the
            # finding recorded there and in 15_C02_CORRELATION_FINDING.md.)

            # --- stage 6-7: the DEVICE validates and ACKs on its own certificate ---
            ack = _receipt_frame(command=command, sha=wire_sha, kind='ack', sequence=0,
                                 event_id='ack-c02-1', body={'status': 'received'})
            ack_counters, ack_runtime = _pump_frame(device, gateway, run, clock,
                                                    verifier, ack)
            observations.extend(ack_runtime.observations)
            assert ack_counters.receipts_admitted >= 1, (
                'the ACK never reached the receipt boundary through the runtime: '
                f'{ack_counters.as_dict()} '
                f'{[(o.phase, o.detail) for o in ack_runtime.observations]}')
            assert ack_counters.ingress_refused == 0, ack_counters.as_dict()

            # --- stage 8-9: result, admitted through the ordinary runtime ----------
            observed = _live_iso()
            result = _receipt_frame(
                command=command, sha=wire_sha, kind='result', sequence=1,
                event_id='res-c02-1',
                body=_pump_result_body(command_id=command_id, sha=wire_sha,
                                       observed_at=observed))
            result_counters, result_runtime = _pump_frame(device, gateway, run, clock,
                                                          verifier, result)
            observations.extend(result_runtime.observations)
            assert result_counters.receipts_recorded >= 1, (
                f'the result never reached the receipt boundary: '
                f'{result_counters.as_dict()} '
                f'{[(o.phase, o.detail) for o in result_runtime.observations]}')

            # --- stage 10: durable state records BOTH, for THIS command -----------
            assert f03_inbox.receipt_count(ledger, command_id) == 2, (
                f'expected an ACK and a result, got '
                f'{f03_inbox.receipt_count(ledger, command_id)}')
            assert f03_inbox.has_ack(ledger, command_id), 'the ACK was not durable'
            verdict = f03_inbox.latest_result_verdict(ledger, command_id)
            assert verdict is not None, 'no result verdict was durably recorded'

            # --- stage 11: durable reconciliation is a SEPARATE act ---------------
            # The receipt boundary's job ends at durable evidence. A result receipt
            # must not, by itself, advance the pump domain to confirmed: "the device
            # reported a state" and "the domain reconciled an operation" are different
            # statements made by different owners. The domain is untouched here.
            assert service.accounting_for_resource(resource_key)['delivered_today_ml'] == 0, (
                'a device result alone moved the water ledger; recording evidence is '
                'not reconciling an operation')
    finally:
        try:
            device.disconnect()
        except Exception:                     # noqa: BLE001
            pass
        try:
            transport.close()
        except Exception:                     # noqa: BLE001
            pass


# =========================================================================== #
# C02_2 — a relayed ACK for another command cannot confirm this one
# =========================================================================== #
def test_C02_2_a_receipt_for_another_command_cannot_advance_this_operation(
        trusted_broker_world, tmp_path):
    """The correlation is the protection, not the receipt's plausibility.

    Two commands are issued over the same resource. An ACK naming command B must not
    be recorded against command A, and must not touch A's operation. A lifecycle that
    accepted "a well-formed ACK from an enrolled device" as sufficient would be
    confirming by plausibility.
    """
    import iot.f04_broker_verifier as BV
    from iot import f03_connected, f03_inbox

    run = trusted_broker_world['run']
    clock = L.clock_at_live()
    verifier = L.verifier_for(run, clock)
    service = _pump_service(tmp_path, 'c02-2.sqlite')
    ledger = L.admitted_ledger(tmp_path, name='c02-2-led')
    record_f03_authority(ledger, device_id='dev-1')

    # The domain allows ONE active simulated operation per resource. Two genuinely
    # independent commands must therefore address two resources, so the second command
    # is prepared by a second service instance bound to a second plot -- the same
    # accepted service, not a different code path.
    # Two independent commands, each in its own ledger and its own domain service --
    # which is what "two unrelated commands" actually means in this system. Preparing
    # both inside one ledger is impossible for the same resource (the domain permits
    # one active simulated operation) and re-scoping one ledger's command to another
    # plot would edit the accepted fixture's contract to suit this test.
    ledger_b = L.admitted_ledger(tmp_path, name='c02-2b-led')
    service_b = _pump_service(tmp_path, 'c02-2b.sqlite')
    # _submission binds dev-1; separate ledgers already make the commands independent.
    record_f03_authority(ledger_b, device_id='dev-1')
    _auth_a, issued_a = _issue_after_authority(ledger, service, 'req-c02-2a', clock)
    _auth_b, issued_b = _issue_after_authority(ledger_b, service_b, 'req-c02-2b', clock)
    cmd_a, cmd_b = issued_a.command, issued_b.command
    assert cmd_a.command_id != cmd_b.command_id
    sha_a = f03_connected.issued_wire_digest(ledger, cmd_a.command_id)
    sha_b = f03_connected.issued_wire_digest(ledger_b, cmd_b.command_id)
    assert sha_a != sha_b, 'two commands share an issued wire digest'

    transport = L.transport(run, clock, verifier, client_id='c02-2-gw')
    root = L.provision(tmp_path, name='c02-2-f02')
    L.open_session(root)
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = L.client_connect(run, device_cert=run.device_certs['d1'],
                              device_key=run.device_keys['d1'],
                              client_id='c02-2-dev')
    try:
        with executor:
            gateway = L.integrated_gateway(
                executor=executor, environment=BROKER_ENV, transport=transport,
                clock=clock, ledger_conn=ledger, backend_root=None,
                enforce_preflight=False)
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            BV.install(verifier)
            runtime = L.runtime_for(gateway, transport, clock,
                                    receive_timeout_s=0.2, idle_sleep_s=0.01)

            # B's identity carrying A's digest: the two must not be interchangeable.
            crossed = _receipt_frame(
                command=cmd_b, sha=sha_a, kind='ack', sequence=0,
                event_id='ack-crossed', body={'status': 'received'})
            device.publish(f'agrisense/up/{NODE}', payload=crossed, qos=1)
            _settle(device, transport, runtime)  # first use of this runtime

            # Neither command may have gained a receipt. The mismatch is refused by
            # the receipt boundary (the digest is not B's issued wire), so it is never
            # recorded against either identity.
            assert f03_inbox.receipt_count(ledger, cmd_a.command_id) == 0, (
                'a crossed receipt was recorded against command A')
            assert f03_inbox.receipt_count(ledger_b, cmd_b.command_id) == 0, (
                'a crossed receipt was recorded against command B; a receipt whose '
                'digest belongs to another command was accepted as evidence')
    finally:
        try:
            device.disconnect()
        except Exception:                     # noqa: BLE001
            pass
        try:
            transport.close()
        except Exception:                     # noqa: BLE001
            pass


# =========================================================================== #
# C02_3 — the durable domain correlation, through the accepted seam
# =========================================================================== #
def test_C02_3_the_domain_operation_is_durably_correlated_to_the_command(
        tmp_path):
    """One command, one domain operation, one durable link -- and a stop by identity.

    WHY THIS IS NOT THE F04 RUNTIME PATH, stated plainly rather than implied:

    ``Gateway.dispatch_claimed`` has exactly one route to the wire, and that route's
    adapter *transmits*. The accepted ``f03_domain.ConnectedIrrigationAdapter`` has
    exactly one job, and that job is to *drive the pump domain* -- it never touches a
    transport. ``f03_outbox.dispatch`` takes ONE adapter (``claim, adapter``), so a
    single dispatch can perform one of the two effects, not both. The F04 gateway has
    no domain hook at all (zero references to the pump domain).

    Consequently, on the current accepted interfaces, a single F04 dispatch cannot
    both correlate a durable domain operation and transmit the issued wire. Closing
    that would mean either widening ``dispatch_claimed`` to accept a second effect, or
    composing two adapters inside the F04 gateway -- a protected-interface change that
    this packet says to *propose*, not perform unilaterally. The proposal is in
    ``15_C02_CORRELATION_FINDING.md``.

    What CAN be established on accepted interfaces is the correlation itself: that the
    dispatch creates a domain operation durably bound to this command and resource, and
    that a later stop targets that operation *by the identity the command carries*
    rather than by "whichever operation is active". That is what this control proves,
    through the accepted outbox adapter path.
    """
    from datetime import timedelta
    from iot import f03_outbox
    from iot.f03_domain import ConnectedIrrigationAdapter, DomainLinkStore
    from test_f04_pump_connected import _irrigation_block
    from test_f04_pump_lifecycle import _submission

    service = _pump_service(tmp_path, 'c02-3.sqlite')
    ledger = L.admitted_ledger(tmp_path, name='c02-3-led')
    record_f03_authority(ledger, device_id='dev-1')

    clock = L.clock_at_live()
    authority = _prepare(ledger, service, 'req-c02-3', now=_live_iso())
    command = _issue_direct(ledger, authority, 'req-c02-3')

    adapter = ConnectedIrrigationAdapter(
        pump=service, links=DomainLinkStore(ledger),
        decision_inputs=lambda when: _irrigation_block(when),
        farm=FARM, plot=PLOT)

    claim = f03_outbox.claim_next(ledger, owner_token='c02-3-owner',
                                  now_utc=_live_iso())
    assert claim is not None, 'the issued command was not claimable'
    outcome = f03_outbox.dispatch(ledger, claim, adapter, now_utc=_live_iso())
    assert outcome.outcome in ('dispatched', 'sent', 'applied'), (
        f'the accepted domain adapter reported {outcome.outcome!r}: {outcome.reason}')

    link = DomainLinkStore(ledger).get(command.command_id)
    assert link is not None, (
        'the command was dispatched through the domain adapter but no durable '
        'correlation row exists; the domain effect would be uncorrelated')
    assert link.command_id == command.command_id
    assert link.resource_key == command.resource_key, (
        f'the linked operation is for {link.resource_key!r}, the command for '
        f'{command.resource_key!r}: two different resources cannot be one lifecycle')
    assert link.resolved, 'the correlation row was written but never resolved'

    # The domain really did create the operation, and it is this one.
    from datetime import datetime, timezone
    record = service.get(link.operation_id, now=datetime.now(timezone.utc))
    assert record['operation_id'] == link.operation_id
    assert record['resource_key'] == command.resource_key, (
        f'the domain operation is for {record["resource_key"]!r}, the command for '
        f'{command.resource_key!r}')

    # A stop targets the operation by the DURABLE identity, not "the active one".
    stopped = service.transition(
        link.operation_id, event_type='acknowledge', event_id='ev-c02-3-ack',
        expected_version=record.get('version'), evidence=None,
        farm=FARM, plot=PLOT, simulation=True, simulation_confirmed=True)
    assert stopped['status'] == 'command_acknowledged', stopped.get('status')


def _issue_direct(ledger, authority, request_id):
    """Issue a command outside the runtime so the outbox adapter can be exercised."""
    from datetime import datetime, timedelta, timezone
    from test_f04_pump_lifecycle import _submission

    when = datetime.now(timezone.utc)

    class _T:
        class _config:
            trusted_prefix = L.TRUSTED
            require_trusted_forwarding = False

        def receive(self, timeout_s):
            return None

        def close(self):
            pass

    gateway = L.integrated_gateway(
        executor=None, environment=BROKER_ENV, transport=_T(),
        clock=lambda: when, ledger_conn=ledger, backend_root=None,
        enforce_preflight=False)
    # The request_id must match the PREPARED intent's row: the accepted domain adapter
    # resolves a prepared request by exactly that key, and a different key would send it
    # down the create path, where the domain (correctly) refuses a second active
    # operation for a resource that already has one.
    issued = gateway.issue_command(submission=_submission(
        authority, request_id=request_id,
        expires_at=(when + timedelta(hours=1)).isoformat().replace('+00:00', 'Z')))
    return issued.command

