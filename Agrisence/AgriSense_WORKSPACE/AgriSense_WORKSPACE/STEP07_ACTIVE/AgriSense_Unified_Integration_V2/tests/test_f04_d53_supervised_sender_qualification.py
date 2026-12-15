"""Directive 53 supervised MQTT sender qualification: Sections 5, 6, 7 & 8.

Completes and maps the qualified tracked sender implementation against:
  - Section 5: shared Paho 2.1.0 MID lifetime budget, partial MID reuse,
    exhaustion, last usable ID, concurrent late PUBACK + concurrent SUBACK,
    and all 5 explicit durable delivery states (DEFINITELY_NOT_INVOKED,
    DEFINITELY_REFUSED_BEFORE_SEND, POSSIBLY_SENT, ACKNOWLEDGED,
    UNKNOWN_AFTER_INTERRUPTION) with zero automatic resend.
  - Section 6: live reconnect behavior, broker-reported session continuity and
    session-loss fail-closed behavior, client instance identity, complete old
    callback retirement, close waking active PUBACK/SUBACK waiters, confirmed
    old-process exclusion, and inherited-handle fork refusal.
  - Section 7: closing controls for SUP01-SUP15, H01-H10, SHT01-SHT12,
    W01-W10, and Q01-Q12 (including causal bypass / handoff / wire mutations).
  - Section 8: 6-repetition original lost-PUBACK scenario and real-broker
    causal wire-level DUP=False discriminator.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
import json
import os
import queue
import signal
import socket
import sqlite3
import threading
import time

import pytest

from f04_broker_support import BrokerClock
from f04_test_support import NODE, record_f03_authority
import f04_lifecycle_support as L
from iot import f03_outbox, f03_schema, f04_sender_fence
from iot.f02_b1_preflight import SnapshotRejected
from iot.f02_b23_executor import SimulationExecutor
from iot.f04_device_mqtt import DeviceMqttReceiver
from iot.f04_device_protection import SimulationProtectionLoop
from iot.f04_domain_reconciliation import domains_for, pump_domain
from iot.f04_gateway import (
    DELIVERY_STATES,
    DELIVERY_STATE_ACKNOWLEDGED,
    DELIVERY_STATE_DEFINITELY_NOT_INVOKED,
    DELIVERY_STATE_DEFINITELY_REFUSED_BEFORE_SEND,
    DELIVERY_STATE_POSSIBLY_SENT,
    DELIVERY_STATE_UNKNOWN_AFTER_INTERRUPTION,
    classify_durable_delivery_state,
)
from iot.f04_gateway_supervision import GatewayProcess, SupervisionRefused, start_gateway
from iot.f04_main_node import DurablePumpReceiver, MainNodeSimulator
from iot.f04_mqtt_adapter import (
    BrokerConfig,
    MqttPrePublishRefused,
    MqttTransport,
    MqttTransportRefused,
    MqttTransportUnavailable,
)
from iot.f04_mqtt_lifecycle import LifecycleStopped, MqttNetworkOwner
from iot.f04_transport import OutboundFrame, TransportError, TransportUnavailable
from scripts.f04_broker.broker_harness import BrokerHarness
from test_f04_d41_owner_rendezvous import FakeClient, make_transport, spawn
from test_f04_mqtt_adapter import _verifier
from test_f04_normal_receiver_reconcile import _normal_run
from test_f04_pump_connected import _fresh_tank
from test_f04_pump_lifecycle import _iso, _prepare, _pump_service, _submission


# --------------------------------------------------------------------------- #
# Section 5: Explicit 5-State Durable Delivery Classification & No Auto-Resend
# --------------------------------------------------------------------------- #
def test_sec5_all_five_durable_delivery_states_and_zero_auto_resend(
        tmp_path, f04_plugin_path, monkeypatch):
    """Prove all 5 required durable delivery states on real broker-connected paths."""
    assert len(DELIVERY_STATES) == 5
    harness = BrokerHarness(
        directory=tmp_path / 'broker',
        devices=[('d1', 'device-one')],
        node_for=lambda _d: NODE,
        plugin=f04_plugin_path,
        source_patterns=('agrisense/up/+', 'agrisense/down/+'),
        device_trusted_downlinks=True,
    )
    run = harness.start()
    clock_box = [datetime(2026, 12, 11, 12, 0, 0, tzinfo=timezone.utc)]
    clock = lambda: clock_box[0]
    transport = None
    ledger = None
    try:
        ledger = L.admitted_ledger(tmp_path, name='sec5-ledger')
        record_f03_authority(ledger, device_id='dev-1')
        root = L.provision(tmp_path, name='sec5-f02')
        L.open_session(root)
        verifier = L.verifier_for(run, clock, device_id='dev-1', credential_id='cred-1')
        transport = L.transport(run, clock, verifier, client_id='sec5-gateway')
        transport.connect()

        def _make_gw(executor, case_name):
            pump = _pump_service(tmp_path, name=f'{case_name}-owner.sqlite')
            domains = domains_for(pump_domain(
                service=pump, farm='farm-1', plot='plot-1', water_source=_fresh_tank))
            gw = L.integrated_gateway(
                executor=executor, environment=L.BROKER_ENV, transport=transport,
                clock=clock, ledger_conn=ledger, enforce_preflight=False,
                domain_domains=domains,
            )
            return gw, pump

        with SimulationExecutor(root, environment=L.BROKER_ENV, capacity=8) as executor:
            # 1. DEFINITELY_NOT_INVOKED: outbox pre-dispatch refusal (expired before dispatch)
            gw1, pump1 = _make_gw(executor, 'case1')
            auth1 = _prepare(ledger, pump1, 'sec5-not-invoked', now=_iso(clock()))
            cmd1 = gw1.issue_command(submission=_submission(
                auth1, request_id='sec5-not-invoked',
                expires_at=_iso(clock() + timedelta(seconds=30)))).command
            claim1 = f03_outbox.claim_specific(
                ledger, cmd1.command_id, 1, owner_token='w1', now_utc=_iso(clock()))
            clock_box[0] = clock_box[0] + timedelta(seconds=60)
            v1 = gw1.dispatch_claimed(claim1, owner_token='w1')
            assert v1['delivery_state'] == DELIVERY_STATE_DEFINITELY_NOT_INVOKED
            assert v1['wire'] == 'refused'
            assert classify_durable_delivery_state(ledger, cmd1.command_id, 1) == (
                DELIVERY_STATE_DEFINITELY_NOT_INVOKED)

            # 2. DEFINITELY_REFUSED_BEFORE_SEND: shared MID budget exhausted before publish()
            gw2, pump2 = _make_gw(executor, 'case2')
            auth2 = _prepare(ledger, pump2, 'sec5-refused-pre-send', now=_iso(clock()))
            cmd2 = gw2.issue_command(submission=_submission(
                auth2, request_id='sec5-refused-pre-send',
                expires_at=_iso(clock() + timedelta(hours=1)))).command
            claim2 = f03_outbox.claim_specific(
                ledger, cmd2.command_id, 1, owner_token='w2', now_utc=_iso(clock()))
            saved_issuances = transport._mid_issuances
            publish_calls = []
            real_publish = transport._client.publish
            def spy_publish(*a, **kw):
                publish_calls.append((a, kw))
                return real_publish(*a, **kw)
            transport._mid_issuances = 65535
            try:
                with monkeypatch.context() as mp:
                    mp.setattr(transport._client, 'publish', spy_publish)
                    v2 = gw2.dispatch_claimed(claim2, owner_token='w2')
            finally:
                transport._mid_issuances = saved_issuances
            assert publish_calls == []
            assert v2['delivery_state'] == DELIVERY_STATE_DEFINITELY_REFUSED_BEFORE_SEND
            assert v2['wire'] == 'refused'
            assert classify_durable_delivery_state(ledger, cmd2.command_id, 1) == (
                DELIVERY_STATE_DEFINITELY_REFUSED_BEFORE_SEND)

            # 3. ACKNOWLEDGED: genuine broker PUBACK + durable F03 SENT
            gw3, pump3 = _make_gw(executor, 'case3')
            auth3 = _prepare(ledger, pump3, 'sec5-ack', now=_iso(clock()))
            cmd3 = gw3.issue_command(submission=_submission(
                auth3, request_id='sec5-ack',
                expires_at=_iso(clock() + timedelta(hours=1)))).command
            claim3 = f03_outbox.claim_specific(
                ledger, cmd3.command_id, 1, owner_token='w3', now_utc=_iso(clock()))
            v3 = gw3.dispatch_claimed(claim3, owner_token='w3')
            assert v3['delivery_state'] == DELIVERY_STATE_ACKNOWLEDGED
            assert v3['wire'] == 'transmitted'
            assert classify_durable_delivery_state(ledger, cmd3.command_id, 1) == (
                DELIVERY_STATE_ACKNOWLEDGED)

            # 4. POSSIBLY_SENT: publish invoked, broker PUBACK missing/timed out; ZERO auto-resend
            gw4, pump4 = _make_gw(executor, 'case4')
            auth4 = _prepare(ledger, pump4, 'sec5-possibly-sent', now=_iso(clock()))
            cmd4 = gw4.issue_command(submission=_submission(
                auth4, request_id='sec5-possibly-sent',
                expires_at=_iso(clock() + timedelta(hours=1)))).command
            claim4 = f03_outbox.claim_specific(
                ledger, cmd4.command_id, 1, owner_token='w4', now_utc=_iso(clock()))
            orig_dispatch = MqttTransport.dispatch
            def drop_puback_timeout(inst, frame, **kw):
                saved_cb = inst._client.on_publish
                inst._client.on_publish = lambda *a, **k: None
                try:
                    return orig_dispatch(inst, frame, timeout_s=0.05, **kw)
                finally:
                    inst._client.on_publish = saved_cb
            with monkeypatch.context() as mp:
                mp.setattr(MqttTransport, 'dispatch', drop_puback_timeout)
                v4 = gw4.dispatch_claimed(claim4, owner_token='w4')
            assert v4['delivery_state'] == DELIVERY_STATE_POSSIBLY_SENT
            assert v4['wire'] == 'possibly_sent' and v4['retry_eligible'] is False
            assert v4['transport_entered'] is True and v4['transport_reported_dispatched'] is False
            assert classify_durable_delivery_state(ledger, cmd4.command_id, 1) == (
                DELIVERY_STATE_POSSIBLY_SENT)
            # Zero automatic resend: re-dispatching the same claim refuses without invoking transport
            retry4 = gw4.dispatch_claimed(claim4, owner_token='w4')
            assert retry4['delivery_state'] == DELIVERY_STATE_DEFINITELY_NOT_INVOKED
            assert retry4['wire'] == 'refused' and retry4['reason'] == 'ATTEMPT_ALREADY_RESERVED'

            # 5. UNKNOWN_AFTER_INTERRUPTION: PUBACK arrived, local SENT persistence interrupted
            gw5, pump5 = _make_gw(executor, 'case5')
            auth5 = _prepare(ledger, pump5, 'sec5-unknown-interrupt', now=_iso(clock()))
            cmd5 = gw5.issue_command(submission=_submission(
                auth5, request_id='sec5-unknown-interrupt',
                expires_at=_iso(clock() + timedelta(hours=1)))).command
            claim5 = f03_outbox.claim_specific(
                ledger, cmd5.command_id, 1, owner_token='w5', now_utc=_iso(clock()))
            orig_record = f03_outbox._record_decision
            def fail_sent_record(*args, **kwargs):
                if args[1] == cmd5.command_id and args[4] == 'DISPATCH':
                    raise RuntimeError('injected local SENT persistence crash')
                return orig_record(*args, **kwargs)
            with monkeypatch.context() as mp:
                mp.setattr(f03_outbox, '_record_decision', fail_sent_record)
                v5 = gw5.dispatch_claimed(claim5, owner_token='w5')
            assert v5['delivery_state'] == DELIVERY_STATE_UNKNOWN_AFTER_INTERRUPTION
            assert v5['wire'] == 'possibly_sent' and v5['retry_eligible'] is False
            assert v5['transport_entered'] is True and v5['transport_reported_dispatched'] is True
            assert classify_durable_delivery_state(
                ledger, cmd5.command_id, 1, interrupted_owner=True) == (
                DELIVERY_STATE_UNKNOWN_AFTER_INTERRUPTION)
            # Zero automatic resend on interrupted row
            retry5 = gw5.dispatch_claimed(claim5, owner_token='w5')
            assert retry5['delivery_state'] == DELIVERY_STATE_DEFINITELY_NOT_INVOKED
            assert retry5['reason'] == 'ATTEMPT_ALREADY_RESERVED'
    finally:
        if transport is not None:
            transport.close()
        if ledger is not None:
            ledger.close()
        harness.stop()


# --------------------------------------------------------------------------- #
# Section 5 & W06/W07/W08/W09: Partial MID Reuse, Late PUBACK + Concurrent SUBACK
# --------------------------------------------------------------------------- #
def test_sec5_w06_w07_w08_partial_mid_reuse_and_concurrent_late_puback_suback():
    """Prove partial MID retirement, reused/colliding MID fail-closed, and late PUBACK/SUBACK isolation."""
    t, client, owner = make_transport([53, 54])
    t._ack_retired.update(range(1, 51))
    frame = OutboundFrame(raw_payload=b'd53-mid', topic='f04/diagnostic/mid', delivery_kind='telemetry')
    try:
        # Fresh unretired MID 51 succeeds even with partial retirement 1..50.
        invoked_51 = threading.Event()
        def pub_51(*a, **kw):
            invoked_51.set()
            return SimpleNamespace(rc=0, mid=51)
        client.publish = pub_51
        th51, out51 = spawn(lambda: t.dispatch(frame, timeout_s=3))
        assert invoked_51.wait(2)
        owner.call(lambda: t._on_publish(client, None, 51, SimpleNamespace(value=0)))
        th51.join(3)
        r51 = out51.get(timeout=1)
        assert r51[0] == 'ok' and r51[1].transport_reference == '51'

        # Partial MID reuse of already-retired MID 17 fails closed as indeterminate.
        client.publish = lambda *a, **kw: SimpleNamespace(rc=0, mid=17)
        with pytest.raises(MqttTransportUnavailable, match='ambiguous reused publication MID'):
            t.dispatch(frame, timeout_s=1)
        assert 17 in t._ack_retired

        # Collision with currently-active in-flight publication MID 52 invalidates BOTH.
        entered_52 = threading.Event()
        def pub_52(*a, **kw):
            entered_52.set()
            return SimpleNamespace(rc=0, mid=52)
        client.publish = pub_52
        first52, out_first52 = spawn(lambda: t.dispatch(frame, timeout_s=5))
        assert entered_52.wait(2)
        # Wait until MID 52 waiter is installed.
        deadline = time.monotonic() + 2
        while 52 not in t._ack_events and time.monotonic() < deadline:
            time.sleep(0.01)
        assert 52 in t._ack_events
        with pytest.raises(MqttTransportUnavailable, match='ambiguous reused publication MID'):
            t.dispatch(frame, timeout_s=1)
        first52.join(3)
        res_first52 = out_first52.get(timeout=1)
        assert res_first52[0] == 'error' and isinstance(res_first52[1], MqttTransportUnavailable)
        assert 'ambiguous reused publication MID' in str(res_first52[1])
        assert 52 in t._ack_retired

        # Concurrent late PUBACK for retired MID 17 while SUBSCRIBE MID 53 is active: zero cross-talk.
        sub_th, sub_out = spawn(lambda: t.subscribe('f04/diagnostic/sub53', timeout_s=3))
        assert client.submits.get(timeout=2) == ('f04/diagnostic/sub53', 53)
        owner.call(lambda: t._on_publish(client, None, 17, SimpleNamespace(value=0)))
        assert sub_th.is_alive()
        owner.call(lambda: t._on_subscribe(client, None, 53, [1]))
        sub_th.join(3)
        sub_res = sub_out.get(timeout=1)
        assert sub_res[0] == 'ok' and sub_res[1]['mid'] == 53 and sub_res[1]['granted_qos'] == 1

        # Failed subscribe returning (rc=4, mid=54) charges shared budget AND retires MID 54.
        before_budget = t.mid_issuances
        client.subscribe = lambda topic, qos: (4, 54)
        with pytest.raises(MqttTransportRefused, match='subscribe failed'):
            t.subscribe('f04/diagnostic/fail54', timeout_s=1)
        assert t.mid_issuances == before_budget + 1
        assert 54 in t._suback_retired

        # W09: waiter tables completely clean, retired sets retained.
        assert not t._ack_events and not t._ack_results and not t._ack_errors
        assert not t._suback_waiters
    finally:
        t.close()


# --------------------------------------------------------------------------- #
# Section 6 & W04: Live Reconnect Session Continuity & Session Loss Fail-Closed
# --------------------------------------------------------------------------- #
def test_sec6_w04_live_reconnect_session_continuity_and_session_loss_fail_closed(broker_world):
    """Prove live reconnect preserves client identity & MID budget, and session loss fails closed."""
    run = broker_world['run']
    clock = BrokerClock()
    transport = MqttTransport(
        config=BrokerConfig(
            host='127.0.0.1', port=run.port, ca_cert=run.ca_cert,
            certfile=run.gateway_cert, keyfile=run.gateway_key,
            client_id='d53-live-reconnect-session',
            clean_start=False, session_expiry_s=3600, diagnostic_only=True,
        ),
        verifier=_verifier(clock), clock=clock,
    )
    try:
        info = transport.connect()
        original_instance_id = transport.client_instance_id
        assert info['client_instance_id'] == original_instance_id
        assert transport.connect_count == 1
        assert transport.session_continuity_lost is False
        sub1 = transport.subscribe('agrisense/up/d53-recon-1', timeout_s=8)
        assert sub1['mid'] == 1 and transport.mid_issuances == 1

        # Force real TCP drop on live broker connection and verify automatic live reconnect.
        sock = transport._client.socket()
        assert sock is not None
        sock.shutdown(socket.SHUT_RDWR)
        deadline = time.monotonic() + 10.0
        while transport.connect_count < 2 and time.monotonic() < deadline:
            time.sleep(0.05)
        assert transport.connect_count >= 2
        assert transport.session_present is True
        assert transport.session_continuity_lost is False
        assert transport.client_instance_id == original_instance_id
        # Shared MID budget NEVER resets on reconnect.
        assert transport.mid_issuances == 1
        sub2 = transport.subscribe('agrisense/up/d53-recon-2', timeout_s=8)
        assert sub2['mid'] == 2 and transport.mid_issuances == 2

        # Now prove broker-dropped session (session_present=False on reconnect) fails closed
        # any pending pre-loss PUBACK waiter and retires its MID.
        ev = threading.Event()
        with transport._publish_ack_lock:
            transport._ack_events[77] = ev
        transport._network_owner.call(
            lambda: transport._on_connect(
                transport._client, None,
                SimpleNamespace(session_present=False),
                SimpleNamespace(value=0), None,
            )
        )
        assert transport.session_continuity_lost is True
        assert ev.is_set()
        with transport._publish_ack_lock:
            assert 77 in transport._ack_retired
            assert 'did not resume session' in transport._ack_errors.pop(77, '')
            transport._ack_events.pop(77, None)
        # Late PUBACK for retired MID 77 must be ignored.
        transport._on_publish(transport._client, None, 77, SimpleNamespace(value=0))
        assert 77 not in transport._ack_results
    finally:
        transport.close()
    assert transport.callbacks_retired is True


# --------------------------------------------------------------------------- #
# Section 6 & SHT07/SHT08/W07: Close Wakes Waiters & Complete Callback Retirement
# --------------------------------------------------------------------------- #
def test_sec6_sht07_sht08_old_callback_retirement_and_close_wakes_puback_waiter(broker_world):
    """Prove close() wakes pending PUBACK & SUBACK waiters, retires MIDs, and detaches all callbacks."""
    t, client, owner = make_transport([89])
    pub_entered = threading.Event()
    def pub_88(*a, **kw):
        pub_entered.set()
        return SimpleNamespace(rc=0, mid=88)
    client.publish = pub_88
    frame = OutboundFrame(raw_payload=b'close-wake', topic='f04/diagnostic/close', delivery_kind='telemetry')
    pub_th, pub_out = spawn(lambda: t.dispatch(frame, timeout_s=10))
    sub_th, sub_out = spawn(lambda: t.subscribe('f04/diagnostic/sub89', timeout_s=10))
    try:
        assert pub_entered.wait(2)
        assert client.submits.get(timeout=2) == ('f04/diagnostic/sub89', 89)
        deadline = time.monotonic() + 2
        while (88 not in t._ack_events or 89 not in t._suback_waiters) and time.monotonic() < deadline:
            time.sleep(0.01)
        start = time.monotonic()
        t.close()
        elapsed = time.monotonic() - start
        pub_th.join(3)
        sub_th.join(3)
        assert elapsed < 3.0 and not pub_th.is_alive() and not sub_th.is_alive()
        pr = pub_out.get(timeout=1)
        sr = sub_out.get(timeout=1)
        assert pr[0] == 'error' and isinstance(pr[1], MqttTransportUnavailable)
        assert 'closed before PUBACK' in str(pr[1])
        assert sr[0] == 'error' and isinstance(sr[1], MqttTransportUnavailable)
        assert 88 in t._ack_retired and 89 in t._suback_retired
        assert not t._ack_events and not t._ack_results and not t._ack_errors
        assert not t._suback_waiters
        assert t.callbacks_retired is True
        # All 5 callbacks detached on client and ignored if directly invoked post-close.
        for attr in ('on_connect', 'on_disconnect', 'on_message', 'on_publish', 'on_subscribe'):
            assert getattr(client, attr, None) is None
        prev_connects = t.connect_count
        t._on_connect(client, None, SimpleNamespace(session_present=True), SimpleNamespace(value=0))
        t._on_disconnect(client, None)
        t._on_message(client, None, SimpleNamespace(topic='f04/diagnostic/x', payload=b'x', qos=1, retain=False))
        t._on_publish(client, None, 88, SimpleNamespace(value=0))
        t._on_subscribe(client, None, 89, [1])
        assert t.connect_count == prev_connects
        assert len(t._queue) == 0 and 88 not in t._ack_results
    finally:
        pub_th.join(3)
        sub_th.join(3)

    # Also verify stale foreign-client callbacks are ignored on a live connected transport.
    run = broker_world['run']
    clock = BrokerClock()
    live = MqttTransport(
        config=BrokerConfig(
            host='127.0.0.1', port=run.port, ca_cert=run.ca_cert,
            certfile=run.gateway_cert, keyfile=run.gateway_key,
            client_id='d53-stale-callback-guard', diagnostic_only=True,
        ),
        verifier=_verifier(clock), clock=clock,
    )
    try:
        live.connect()
        foreign = object()
        c_before = live.connect_count
        live._on_connect(foreign, None, SimpleNamespace(session_present=False), SimpleNamespace(value=0))
        live._on_disconnect(foreign, None)
        live._on_message(foreign, None, SimpleNamespace(topic='f04/diagnostic/x', payload=b'x', qos=1, retain=False))
        live._on_publish(foreign, None, 99, SimpleNamespace(value=0))
        live._on_subscribe(foreign, None, 99, [1])
        assert live._connected is True and live.connect_count == c_before and len(live._queue) == 0
    finally:
        live.close()
    assert live.callbacks_retired is True


# --------------------------------------------------------------------------- #
# SUP12: Positive Uncontained-Fork Discriminator vs Seccomp Containment
# --------------------------------------------------------------------------- #
def test_sup12_uncontained_fork_retains_flock_while_seccomp_prevents_descendants(tmp_path):
    """Causally prove why seccomp no-descendant containment is required for F03 flock exclusion."""
    ledger = L.admitted_ledger(tmp_path, name='sup12-ledger')
    assignment = ledger.assignment
    ledger.close()

    r_fd, w_fd = os.pipe()
    child_pid = os.fork()
    if child_pid == 0:
        os.close(r_fd)
        holder = f03_schema.admit_owned(assignment)
        grandchild_pid = os.fork()
        if grandchild_pid == 0:
            # Grandchild inherits F03 flock fd and stays alive after parent dies.
            os.close(w_fd)
            time.sleep(30)
            os._exit(0)
        os.write(w_fd, f'{grandchild_pid}\n'.encode('ascii'))
        os.close(w_fd)
        # Direct parent dies abnormally WITHOUT releasing lock (grandchild holds fd!).
        os._exit(99)
    os.close(w_fd)
    grandchild_pid = None
    try:
        data = b''
        while not data.endswith(b'\n'):
            chunk = os.read(r_fd, 64)
            if not chunk:
                break
            data += chunk
        os.close(r_fd)
        grandchild_pid = int(data.decode('ascii').strip())
        _, status = os.waitpid(child_pid, 0)
        assert os.WIFEXITED(status) and os.WEXITSTATUS(status) == 99
        # Direct child is DEAD, yet uncontained grandchild still holds the F03 flock!
        with pytest.raises(SnapshotRejected, match='ownership already held'):
            f03_schema.admit_owned(assignment)
    finally:
        if grandchild_pid is not None:
            try:
                os.kill(grandchild_pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                try:
                    os.kill(grandchild_pid, 0)
                    time.sleep(0.02)
                except ProcessLookupError:
                    break
    # Once grandchild dies, flock releases, while ACTIVE still blocks ordinary admission.
    with pytest.raises(f03_schema.OwnershipRecordError, match='ACTIVE|active|previous holder'):
        f03_schema.admit_owned(assignment)

    # Contrast with contained GatewayProcess: seccomp prevents fork/exec/clone3 so no
    # descendant can ever inherit the flock fd.
    ledger2 = L.admitted_ledger(tmp_path, name='sup12-contained')
    assignment2 = ledger2.assignment
    ledger2.close()
    evidence = tmp_path / 'sup12-evidence'
    release = tmp_path / 'sup12-release'
    proc = GatewayProcess(
        assignment=assignment2,
        factory='f04_d43_supervised_fixture:run',
        config={'evidence': str(evidence), 'release': str(release)},
    )
    try:
        assert proc.wait_admitted(10)
        until = time.monotonic() + 10
        while not evidence.exists() and proc.process.poll() is None and time.monotonic() < until:
            time.sleep(0.01)
        assert json.loads(evidence.read_text()) == {'fork': 1, 'exec': 1, 'clone3': 38}
        release.touch()
        assert proc.wait_death(10) == 0 and proc.death_confirmed
    finally:
        if not proc.death_confirmed:
            proc.kill_and_wait(5)
        proc.close()


# --------------------------------------------------------------------------- #
# SUP13: Readiness Ordering & Invalid Supervised Config Refusal
# --------------------------------------------------------------------------- #
def test_sup13_readiness_ordering_and_invalid_supervised_configs_refused(tmp_path):
    """Prove invalid supervised gateway configurations fail closed before broker readiness."""
    ledger = L.admitted_ledger(tmp_path, name='sup13-ledger')
    assignment = ledger.assignment
    ledger.close()
    root = L.provision(tmp_path, name='sup13-f02')
    L.open_session(root)

    base = {
        'f02_root': str(root),
        'backend_root': str(Path.cwd()),
        'broker': {
            'host': '127.0.0.1', 'port': 1883, 'ca_cert': '/unused',
            'certfile': '/unused', 'keyfile': '/unused', 'client_id': 'sup13-gw',
            'trusted_prefix': L.TRUSTED, 'require_trusted_forwarding': True,
        },
        'subscriptions': [L.TRUSTED + 'agrisense/up/#'],
        'enrollments': [{'tls_subject': 'device-one', 'principal_ref': 'principal',
                         'credential_version': 1, 'environment': 'broker',
                         'node_id': NODE, 'device_id': 'dev-1', 'credential_id': 'cred-1'}],
        'node_topics': {'up': 'agrisense/up/{node_id}', 'down': 'agrisense/down/{node_id}'},
        'domain_factory': 'f04_d44_connected_support:domains',
        'domain_config': {'owner_db': str(tmp_path / 'owner.sqlite')},
    }
    bad_variants = [
        {**base, 'broker': {**base['broker'], 'diagnostic_only': True}},
        {**base, 'broker': {**base['broker'], 'require_trusted_forwarding': False}},
        {**base, 'subscriptions': ['agrisense/up/#']},  # outside trusted prefix
        {**base, 'enrollments': []},
    ]
    for variant in bad_variants:
        proc = start_gateway(assignment=assignment, config=variant)
        try:
            assert not proc.wait_for('BROKER_SUBSCRIPTIONS_READY', 10)
            rc = proc.wait_death(10)
            assert rc is not None and rc != 0 and proc.death_confirmed
            assert 'BROKER_SUBSCRIPTIONS_READY' not in proc.observations
        finally:
            if not proc.death_confirmed:
                proc.kill_and_wait(5)
            proc.close()

    # Short readiness timeout on a slow/waiting child must NOT infer death or permit close().
    evidence = tmp_path / 'sup13-ev'
    release = tmp_path / 'sup13-rel'
    slow = GatewayProcess(
        assignment=assignment,
        factory='f04_d43_supervised_fixture:run',
        config={'evidence': str(evidence), 'release': str(release)},
    )
    try:
        assert slow.wait_admitted(10)
        assert not slow.wait_for('BROKER_SUBSCRIPTIONS_READY', 0.05)
        assert not slow.death_confirmed
        with pytest.raises(SupervisionRefused):
            slow.close()
        release.touch()
        assert slow.wait_death(10) == 0 and slow.death_confirmed
    finally:
        if not slow.death_confirmed:
            slow.kill_and_wait(5)
        slow.close()


# --------------------------------------------------------------------------- #
# SUP15: Causal Sender-Fence Bypass Mutation Discriminator on Real Broker
# --------------------------------------------------------------------------- #
def test_sup15_causal_sender_fence_bypass_mutation_allows_rival_broker_publish(
        tmp_path, f04_plugin_path, monkeypatch):
    """Causally prove f04_sender_fence is what blocks a same-process rival MqttTransport."""
    harness = BrokerHarness(
        directory=tmp_path / 'broker',
        devices=[('d1', 'device-one')],
        node_for=lambda _d: NODE,
        plugin=f04_plugin_path,
        source_patterns=('agrisense/up/+', 'agrisense/down/+'),
        device_trusted_downlinks=True,
    )
    run = harness.start()
    clock = lambda: datetime(2026, 12, 11, 12, 0, 0, tzinfo=timezone.utc)
    transport = None
    ledger = None
    original_auth = f04_sender_fence.authorize
    observed = {'fenced': False, 'bypassed': False}
    try:
        ledger = L.admitted_ledger(tmp_path, name='sup15-ledger')
        record_f03_authority(ledger, device_id='dev-1')
        root = L.provision(tmp_path, name='sup15-f02')
        L.open_session(root)
        verifier = L.verifier_for(run, clock, device_id='dev-1', credential_id='cred-1')
        transport = L.transport(run, clock, verifier, client_id='d53-primary-sup15')
        transport.connect()
        pump = _pump_service(tmp_path, name='sup15-owner.sqlite')
        domains = domains_for(pump_domain(
            service=pump, farm='farm-1', plot='plot-1', water_source=_fresh_tank))

        def probe(t, adapter, frame):
            holder = original_auth(t, adapter, frame)
            if not observed['fenced']:
                rival = MqttTransport(
                    config=replace(t._config, client_id='d53-rival-sup15'),
                    verifier=t._verifier, clock=t._clock,
                )
                try:
                    rival.connect()
                    # Normal path: sender fence blocks rival transport completely.
                    with pytest.raises(TransportUnavailable):
                        rival.dispatch(frame, _sender_adapter=adapter)
                    assert rival.sent == ()
                    observed['fenced'] = True
                    # Test-only causal bypass mutation: disable f04_sender_fence.authorize
                    # and verify rival actually publishes to the real Mosquitto broker.
                    with monkeypatch.context() as mp:
                        mp.setattr(f04_sender_fence, 'authorize', lambda *a, **kw: holder)
                        res = rival.dispatch(frame, _sender_adapter=adapter)
                        assert res.outcome == 'dispatched'
                        observed['bypassed'] = True
                finally:
                    rival.close()
            return holder

        with SimulationExecutor(root, environment=L.BROKER_ENV, capacity=8) as executor:
            gw = L.integrated_gateway(
                executor=executor, environment=L.BROKER_ENV, transport=transport,
                clock=clock, ledger_conn=ledger, enforce_preflight=False,
                domain_domains=domains,
            )
            auth = _prepare(ledger, pump, 'sup15-run', now=_iso(clock()))
            cmd = gw.issue_command(submission=_submission(
                auth, request_id='sup15-run',
                expires_at=_iso(clock() + timedelta(hours=1)))).command
            claim = f03_outbox.claim_specific(
                ledger, cmd.command_id, 1, owner_token='w-sup15', now_utc=_iso(clock()))
            with monkeypatch.context() as mp:
                mp.setattr(f04_sender_fence, 'authorize', probe)
                verdict = gw.dispatch_claimed(claim, owner_token='w-sup15')
                assert verdict['wire'] == 'transmitted'
        assert observed == {'fenced': True, 'bypassed': True}
        broker_log = Path(run.log_path).read_text()
        assert 'Received PUBLISH from d53-rival-sup15' in broker_log
        assert 'Received PUBLISH from d53-primary-sup15' in broker_log
    finally:
        if transport is not None:
            transport.close()
        if ledger is not None:
            ledger.close()
        harness.stop()


# --------------------------------------------------------------------------- #
# H03, H05, H06, H08, H10: Real-Broker STOP Handoff Controls & Causal Mutation
# --------------------------------------------------------------------------- #
def test_h03_real_broker_stop_handoff_lease_ordering(tmp_path, f04_plugin_path):
    """H03: coordinator lease held across publish() and released before PUBACK wait."""
    _normal_run(tmp_path, f04_plugin_path, qualified=True, ordering_probe=True, measurement=True)


def test_h05_real_broker_stop_clock_regression_refused_before_publish(tmp_path, f04_plugin_path):
    """H05: clock regression at STOP handoff refuses before publish()."""
    _normal_run(tmp_path, f04_plugin_path, qualified=True, regress=True)


@pytest.mark.parametrize('variant', ['revoke', 'stale'])
def test_h06_real_broker_stop_authority_change_refused_before_publish(
        tmp_path, f04_plugin_path, variant):
    """H06: revoked or stale authority at STOP handoff refuses before publish()."""
    _normal_run(tmp_path, f04_plugin_path, qualified=True, **{variant: True})


def test_h08_h10_concurrent_dispatch_serialization_and_causal_expiry_mutation(
        tmp_path, monkeypatch):
    """H08 overlapping dispatch serialization and H10 causal expiry-refresh mutation."""
    # H08: overlapping concurrent dispatch on the same Gateway is rejected by _active_outbox_adapter.
    ledger = L.admitted_ledger(tmp_path, name='h08-ledger')
    try:
        record_f03_authority(ledger, device_id='dev-1')
        root = L.provision(tmp_path, name='h08-f02')
        L.open_session(root)
        clock = BrokerClock()
        pump = _pump_service(tmp_path, name='h08-owner.sqlite')
        domains = domains_for(pump_domain(
            service=pump, farm='farm-1', plot='plot-1', water_source=_fresh_tank))
        from iot.f04_transport import UnavailableTransport
        with SimulationExecutor(root, environment=L.BROKER_ENV, capacity=8) as executor:
            gw = L.integrated_gateway(
                executor=executor, environment=L.BROKER_ENV, transport=UnavailableTransport(),
                clock=clock, ledger_conn=ledger, enforce_preflight=False,
                domain_domains=domains,
            )
            auth = _prepare(ledger, pump, 'h08-run', now=clock.now_utc)
            cmd = gw.issue_command(submission=_submission(
                auth, request_id='h08-run',
                expires_at='2026-12-06T01:00:00Z')).command
            claim = f03_outbox.claim_specific(
                ledger, cmd.command_id, 1, owner_token='w-h08', now_utc=clock.now_utc)
            gw._active_outbox_adapter = object()
            try:
                v_overlap = gw.dispatch_claimed(claim, owner_token='w-h08')
                assert v_overlap['outcome'] == 'possibly_sent'
                assert v_overlap['transport_entered'] is False
                assert v_overlap['retry_eligible'] is False
            finally:
                gw._active_outbox_adapter = None
    finally:
        ledger.close()

    # H10: causal mutation removing expiry refresh at publish allows an expired queued command to publish.
    clock = BrokerClock()
    client = FakeClient()
    owner = MqttNetworkOwner(client)
    published = []
    def fake_publish(*args, **kwargs):
        published.append(kwargs['properties'].MessageExpiryInterval)
        return SimpleNamespace(rc=0, mid=1)
    client.publish = fake_publish
    t = MqttTransport(
        config=BrokerConfig(ca_cert='/unused'),
        verifier=_verifier(clock), clock=clock,
    )
    t._client = client
    t._network_owner = owner
    owner.start()
    try:
        frame = OutboundFrame.for_command(
            raw_payload=b'h10-expiry', topic='agrisense/down/n',
            expires_at_utc='2026-12-06T00:00:02Z', now_utc=clock.now_utc,
        )
        blocked = threading.Event()
        release = threading.Event()
        blocker, _ = spawn(lambda: owner.call(lambda: (blocked.set(), release.wait(3))))
        assert blocked.wait(2)
        with monkeypatch.context() as mp:
            mp.setattr(f04_sender_fence, 'authorize', lambda *a, **kw: None)
            sender, res = spawn(lambda: t.dispatch(frame, timeout_s=0.1))
            time.sleep(0.05)
            clock.advance(5)
            release.set()
            sender.join(3)
            blocker.join(3)
            r = res.get(timeout=1)
            assert r[0] == 'error' and isinstance(r[1], MqttPrePublishRefused)
            assert published == []
        # Causal mutation: freeze transport._now_iso at pre-queue time (skipping expiry refresh) ->
        # the expired command reaches client.publish() with stale expiry=2!
        stale_now = '2026-12-06T00:00:00Z'
        with monkeypatch.context() as mp:
            mp.setattr(f04_sender_fence, 'authorize', lambda *a, **kw: None)
            mp.setattr(t, '_now_iso', lambda: stale_now)
            sender2, res2 = spawn(lambda: t.dispatch(frame, timeout_s=1))
            deadline = time.monotonic() + 2
            while not published and time.monotonic() < deadline:
                time.sleep(0.01)
            owner.call(lambda: t._on_publish(client, None, 1, SimpleNamespace(value=0)))
            sender2.join(3)
            r2 = res2.get(timeout=1)
            assert r2[0] == 'ok' and published == [2]
    finally:
        t.close()


# --------------------------------------------------------------------------- #
# SHT09 & SHT10: Lifetime Interlock Refusal & Inherited Fork Handle Refusal
# --------------------------------------------------------------------------- #
def test_sht09_sht10_lifetime_interlock_and_inherited_transport_fork_refusal(
        broker_world, tmp_path):
    """Prove F03 lifetime interlock blocks premature holder.close() and fork refuses inherited sender."""
    run = broker_world['run']
    clock = BrokerClock()
    holder = L.admitted_ledger(tmp_path, name='sht09-ledger')
    transport = MqttTransport(
        config=BrokerConfig(
            host='127.0.0.1', port=run.port, ca_cert=run.ca_cert,
            certfile=run.gateway_cert, keyfile=run.gateway_key,
            client_id='d53-sht09-interlock',
        ),
        verifier=_verifier(clock), clock=clock,
    )
    try:
        transport.connect()
        key = f04_sender_fence._key(holder)
        holder.bind_lifetime_consumer(transport)
        with f04_sender_fence._guard:
            f04_sender_fence._bindings[key] = (holder, transport, os.getpid())

        # SHT09: while transport is bound, holder.close() MUST refuse and leave F03 ACTIVE.
        with pytest.raises(f03_schema.OwnershipRecordError, match='close effecting transport'):
            holder.close()
        assert not holder._closed
        record = json.loads((holder.assignment.root / 'f03-ownership.json').read_text())
        assert record['state'] == 'active'

        # SHT10: in a forked child, inherited transport CANNOT release parent sender ownership.
        r_fd, w_fd = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(r_fd)
            ok = False
            try:
                f04_sender_fence.release_after_closed(transport)
            except TransportUnavailable as exc:
                ok = 'inherited transport' in str(exc)
            os.write(w_fd, b'OK' if ok else b'FAIL')
            os.close(w_fd)
            os._exit(0)
        os.close(w_fd)
        verdict = os.read(r_fd, 16)
        os.close(r_fd)
        os.waitpid(pid, 0)
        assert verdict == b'OK'
        assert f04_sender_fence.is_bound(transport)
    finally:
        transport.close()
        assert not f04_sender_fence.is_bound(transport)
        holder.close()


# --------------------------------------------------------------------------- #
# Section 8 & Q03 / Q10: 6 Original Scenario Repetitions + Causal Wire Mutation
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize('iteration', range(6))
def test_q03_original_lost_puback_scenario_six_repetitions(tmp_path, f04_plugin_path, iteration):
    """Exact 6 repetitions of unmodified original connected lost-PUBACK scenario (140 mL, DUP=true)."""
    _normal_run(tmp_path, f04_plugin_path, qualified=True, measurement=True, lost_puback_stop=True)


def test_q10_causal_wire_mutation_detects_missing_dup_flag(tmp_path, f04_plugin_path, capsys):
    """Real-broker causal wire discriminator: clearing Paho in-flight wait state emits 0x32 (DUP=False)."""
    import paho.mqtt.client as mqtt

    def force_d38_early_state(client):
        with client._out_message_mutex:
            assert len(client._out_messages) == 1
            msg = next(iter(client._out_messages.values()))
            assert msg.state == mqtt.mqtt_ms_wait_for_puback and not msg.dup
            # Reproduce exact D38 pre-fix in-flight state before reconnect (test-only mutation).
            msg.state = mqtt.mqtt_ms_publish

    with pytest.raises(AssertionError):
        _normal_run(
            tmp_path, f04_plugin_path,
            qualified=True, measurement=True,
            lost_puback_stop=True,
            qos_fault_mode='d40_external_late',
            qos_before_reconnect=force_d38_early_state,
        )
    out = capsys.readouterr().out
    wire = json.loads(
        next(ln for ln in out.splitlines() if ln.startswith('D38_QOS_WIRE ')).split(' ', 1)[1]
    )
    assert len(wire) == 2
    assert wire[0]['header'] == 0x32 and wire[0]['dup'] is False
    assert wire[1]['header'] == 0x32 and wire[1]['dup'] is False
    assert wire[0]['mid'] == wire[1]['mid']
    assert all(p['matches_application_payload'] for p in wire)
