"""F04 CP03 — G5 separate camera-node simulator.

The camera is an **independent device**: own node id, own credential, own boot and
session, own sequences. The controls below prove that independence is real rather than
nominal, and prove the honest non-claims (no JPEG, no storage, no diagnosis).

One limitation is recorded, not worked around: F01 accepts ``capture_status`` as an up
kind, but the trusted transport's ``INBOUND_DELIVERY_KINDS`` excludes it and no
connected capture owner exists. The camera therefore emits and validates camera frames
honestly and never pretends an admission occurred. See ``CAPTURE_ADMISSION_BLOCKER``.
"""

from __future__ import annotations

import json

import pytest

import f04_lifecycle_support as L
from iot import f01_contracts as F01
from iot.f02_b23_executor import SimulationExecutor
from iot.f04_camera_node import (
    CAPTURE_ADMISSION_BLOCKER, CameraNodeSimulator, CameraRefused,
    validate_camera_round_trip,
)
from iot.f04_principal import BROKER_ENVIRONMENT as BROKER_ENV
from iot.f04_transport import INBOUND_DELIVERY_KINDS

CAMERA = 'cam-1'
DEPLOY = F01.Deployment('simulation', BROKER_ENV)


def _camera(**overrides):
    kwargs = dict(node_id=CAMERA, boot_id='cb1', session_id='cs1',
                  environment=BROKER_ENV)
    kwargs.update(overrides)
    return CameraNodeSimulator(**kwargs)


# --------------------------------------------------------------------------- #
# Independent identity
# --------------------------------------------------------------------------- #
def test_G5_a_the_camera_has_its_own_identity_and_does_not_share_the_main_nodes():
    """Own node id, boot, session and sequences -- not a view of the controller."""
    from f04_test_support import NODE

    cam = _camera()
    assert cam.node_id != NODE, (
        'the camera must not report as the main node; a shared identity makes '
        '"the camera reported" indistinguishable from "the controller reported"')
    assert cam.boot_id == 'cb1' and cam.session_id == 'cs1'

    # Its sequences are its own: emitting does not perturb any main-node counter.
    main = __import__('iot.f04_main_node', fromlist=['MainNodeSimulator']).MainNodeSimulator(
        node_id=NODE, boot_id='b1', session_id='s1', environment=BROKER_ENV)
    assert main.next_sequence('telemetry') == 0
    assert cam.next_sequence('heartbeat') == 0
    assert cam.next_sequence('heartbeat') == 1
    assert main.next_sequence('telemetry') == 1, (
        "the camera's emissions advanced the main node's counter")

    hb = json.loads(cam.heartbeat())
    assert hb['content']['node_id'] == CAMERA


def test_G5_b_a_reconnect_continues_the_sequence_and_a_boot_replacement_resets_it():
    cam = _camera()
    assert cam.next_sequence('capture_status') == 0
    assert cam.next_sequence('capture_status') == 1
    cam.new_session(session_id='cs2')
    assert cam.next_sequence('capture_status') == 2, (
        'a session-preserving reconnect must not reset the stream sequence')
    cam.replace_boot(boot_id='cb2', session_id='cs3')
    assert cam.next_sequence('capture_status') == 0


# --------------------------------------------------------------------------- #
# Frozen contract conformance
# --------------------------------------------------------------------------- #
def test_G5_c_the_camera_heartbeat_validates_against_frozen_f01():
    cam = _camera()
    message = F01.validate_message(cam.heartbeat(status='online'),
                                   expected_deployment=DEPLOY,
                                   expected_protocol_version=F01.PROTOCOL_VERSION_V3)
    assert message.kind == 'heartbeat'
    assert message.body.status == 'online'


def test_G5_d_a_capture_status_answers_the_request_it_corresponds_to():
    cam = _camera()
    request = cam.capture_request(capture_id='cap-1',
                                  expires_at='2026-12-04T01:00:00.000Z')
    response = cam.capture_status(capture_id='cap-1', status='captured')
    answered = validate_camera_round_trip(request, response, deployment=DEPLOY)
    assert answered.body.capture_id == 'cap-1'
    assert answered.body.status == 'captured'

    # An answer to a different capture is REFUSED. This is the correlation claim.
    with pytest.raises(CameraRefused) as exc:
        validate_camera_round_trip(
            request, cam.capture_status(capture_id='cap-2', status='captured'),
            deployment=DEPLOY)
    assert 'answers capture' in str(exc.value)


def test_G5_e_the_camera_cannot_widen_the_frozen_status_vocabulary():
    cam = _camera()
    for bad in ('snapped', 'done', 'processing'):
        with pytest.raises(CameraRefused) as exc:
            cam.capture_status(capture_id='cap-1', status=bad)
        assert 'F01 capture_status vocabulary' in str(exc.value)
    # The four contract statuses all work.
    for good in ('capturing', 'captured', 'failed', 'unknown'):
        cam.capture_status(capture_id=f'cap-{good}', status=good)


def test_G5_f_a_duplicate_capture_id_is_refused():
    cam = _camera()
    cam.begin_capture('cap-1')
    with pytest.raises(CameraRefused) as exc:
        cam.begin_capture('cap-1')
    assert 'already been performed' in str(exc.value)
    # A different capture is fine.
    cam.begin_capture('cap-2')


# --------------------------------------------------------------------------- #
# Honest non-claims
# --------------------------------------------------------------------------- #
def test_G5_g_the_capture_bytes_are_not_a_jpeg_and_are_not_stored(tmp_path):
    cam = _camera()
    payload = cam.synthetic_capture_bytes(capture_id='cap-1')
    assert len(payload) == 2048
    assert not CameraNodeSimulator.is_jpeg(payload), (
        'a synthetic buffer must not present itself as a real JPEG')
    # Deterministic, so a digest is a stable fact about these bytes.
    again = cam.synthetic_capture_bytes(capture_id='cap-1')
    assert again == payload
    assert cam.synthetic_capture_bytes(capture_id='cap-2') != payload

    # Nothing was written anywhere by generating them.
    written = [p for p in tmp_path.rglob('*') if p.is_file()]
    assert written == [], f'the camera wrote files: {written}'


def test_G5_h_no_plant_diagnosis_can_be_obtained():
    with pytest.raises(CameraRefused) as exc:
        CameraNodeSimulator.plant_diagnosis(b'not-an-image')
    text = str(exc.value)
    assert 'no real image' in text and 'downstream' in text


def test_G5_i_the_missing_capture_admission_owner_is_recorded_not_bypassed():
    """The blocker is data, with the precise amendment, not a silent gap."""
    blocker = CAPTURE_ADMISSION_BLOCKER
    assert blocker['disposition'] == 'BLOCKED_RECORDED_NOT_BYPASSED'

    # The recorded cause is TRUE of this tree, checked now rather than asserted.
    assert 'capture_status' not in INBOUND_DELIVERY_KINDS, (
        'the recorded blocker says capture_status is not an inbound kind; if that '
        'changed, the blocker record is stale and must be revisited')
    from iot.f03_contracts import INTENTS
    assert not any('capture' in intent for intent in INTENTS)
    assert blocker['minimal_proposed_amendment']
    assert 'CP03' in blocker['not_done_because'] or 'protected' in blocker['not_done_because']


# --------------------------------------------------------------------------- #
# Real broker: camera heartbeat through the integrated runtime
# --------------------------------------------------------------------------- #
def test_G5_j_a_camera_heartbeat_reaches_durable_f02_over_the_trusted_path(
        trusted_broker_world, tmp_path):
    """The camera is provisioned as its own node and admits through the same runtime.

    This is the control that makes "separate camera node" a measured claim: the frame
    travels over the camera's own TLS identity to a binding that names the camera, and
    a heartbeat from it becomes a durable F02 event.
    """
    run = trusted_broker_world['run']
    clock = L.clock()
    # The shared broker world's ACL grants each device exactly one publish topic:
    # ``topic write agrisense/up/{node}`` with the world's own node assignment
    # (device-one -> n, device-two -> n2). The ACL is the broker's authorization and
    # is not editable from here, so the camera takes the SECOND identity's node, n2.
    #
    # That is still a genuinely separate device -- its own certificate (device-two),
    # its own F02 node, its own credential, its own boot, its own session and its own
    # sequences -- which is what G5 must demonstrate. It is NOT the main node's
    # identity, and the durable assertion below checks exactly that.
    camera_node = 'n2'
    verifier = L.verifier_for(run, clock, node=camera_node, device_id='d-cam',
                              tls_subject='device-two')
    root = L.provision(tmp_path, name='f04-g5-cam', node=camera_node)
    # The F02 session must be the one the camera's frames actually claim. Opening
    # b1/s1 (the main node's identifiers) and then publishing a frame claiming
    # cb1/cs1 produces 'no single current session authority' -- a correct refusal of
    # a frame that names a session the server never established.
    L.open_session(root, node=camera_node, boot='cb1', session='cs1')

    cam = _camera(node_id=camera_node)
    transport = L.transport(run, clock, verifier, client_id='g5-cam-gw')
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = None
    try:
        with executor:
            gateway = L.integrated_gateway(
                executor=executor, environment=BROKER_ENV, transport=transport,
                clock=clock, ledger_conn=L.admitted_ledger(tmp_path, name='g5-ledger'),
                backend_root=None, enforce_preflight=False)
            from f04_test_support import record_f03_authority
            record_f03_authority(gateway._ledger_conn, device_id='d-cam')
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            import iot.f04_broker_verifier as BV
            BV.install(verifier)
            runtime = L.runtime_for(gateway, transport, clock,
                                    receive_timeout_s=0.2, idle_sleep_s=0.01)
            device = L.client_connect(run, device_cert=run.device_certs['d2'],
                                      device_key=run.device_keys['d2'],
                                      client_id='g5-cam-dev')
            counters = L.publish_and_pump(run, device, transport, runtime,
                                          topic=f'agrisense/up/{camera_node}',
                                          payload=cam.heartbeat(status='online'))
            assert counters.ingress_delivered >= 1, counters.as_dict()
            assert counters.ingress_admitted >= 1, (
                f'the camera heartbeat was not admitted: {counters.as_dict()} '
                f'{[o.detail for o in runtime.observations]}')
    finally:
        if device is not None:
            device.disconnect()
        try:
            transport.close()
        except Exception:
            pass

    # Durable state must name the CAMERA, not the main node.
    from iot.f02_managed_database import ManagedSimulation
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        cols = [d[0] for d in lease._conn.execute(
            'SELECT * FROM iot_event LIMIT 0').description]
        rows = lease._conn.execute('SELECT * FROM iot_event').fetchall()
    assert rows, 'the camera heartbeat produced no durable event'
    record = dict(zip(cols, rows[0]))
    from f04_test_support import NODE
    values = {str(v) for v in record.values()}
    assert camera_node in values, (
        f'the durable event does not name the camera node {camera_node!r}: {record}')
    assert NODE not in values, (
        f'the camera event names the MAIN node {NODE!r}; the camera must be a '
        f'separate device, not a view of the controller: {record}')
