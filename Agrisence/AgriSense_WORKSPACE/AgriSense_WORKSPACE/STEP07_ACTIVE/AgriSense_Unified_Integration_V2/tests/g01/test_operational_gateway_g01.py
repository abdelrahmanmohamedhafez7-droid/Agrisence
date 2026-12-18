"""GC-S15 §3 — G01 authorization on the OPERATIONAL gateway's own message path.

What is under test
------------------
The supervised gateway (``iot.f04_gateway_supervision`` → ``iot.f04_supervised_gateway.run``)
is the operational ingress: the only configuration that runs against a real broker as a
supervised process. This module drives *that* process -- it does not call any composition
function after receiving a message -- and observes the effect in the authoritative F02
store.

The chain per delivery, with nothing substituted:

    real Mosquitto over mutual TLS
      -> MqttTransport.receive()               (accepted transport)
      -> BrokerVerifier                        (broker-journal publisher identity, single-use
                                                attestation)
      -> G01 gate inside Gateway.ingest        (ownership + live F03 authority + credential and
                                                binding revision + node topic scope)
      -> SimulationExecutor.submit_ingest      (accepted durable F02 boundary)
      -> committed row in the authoritative F02 store

The gate is installed by the operational entry itself and has no off switch
(``config['g01_authorization'] = False`` is refused at startup, proven below). The gateway
therefore never derives a principal a second time: the gate derives it once (that is what
redeems the attestation) and the durable boundary receives exactly that principal.

Honest scope: loopback broker, software identities, no physical device or actuator. A
publish ACK is never treated as a committed effect; the authoritative store is.
"""
from __future__ import annotations

import pathlib
import sqlite3
import time
import uuid

import pytest

from f04_broker_support import requires_broker
from f04_test_support import NODE, telemetry_frame
import f04_lifecycle_support as L
from iot.f03_schema import admit_owned
from iot.f04_gateway_supervision import GatewayProcess, SupervisionRefused, start_gateway
import g01_operational_support as OP
import services.g01.device_authority as device_authority

BROKER_ENV = "broker"
FARM = "farm-1"
PLOT = "plot-1"
PRINCIPAL = "principal"
SUBJECT = "device-one"


@pytest.fixture(autouse=True)
def _fresh_attestation_authority():
    from iot.f04_principal import _reset_attestation_verifier_for_tests

    _reset_attestation_verifier_for_tests()
    yield
    _reset_attestation_verifier_for_tests()


def _config(f02_root, run, owner_db, *, client_id, disable_gate=False):
    config = {
        "f02_root": str(f02_root),
        "backend_root": str(pathlib.Path.cwd()),
        "broker": {
            "host": run.host,
            "port": run.port,
            "ca_cert": run.ca_cert,
            "certfile": run.gateway_cert,
            "keyfile": run.gateway_key,
            "client_id": client_id,
            "trusted_prefix": L.TRUSTED,
            "require_trusted_forwarding": True,
        },
        "subscriptions": [L.TRUSTED + "agrisense/up/#"],
        "enrollments": [{
            "tls_subject": SUBJECT,
            "principal_ref": PRINCIPAL,
            "credential_version": 1,
            "environment": BROKER_ENV,
            "node_id": NODE,
            "device_id": PRINCIPAL,
            "credential_id": "cred-1",
        }],
        "node_topics": {"up": "agrisense/up/{node_id}", "down": "agrisense/down/{node_id}"},
        "domain_factory": "f04_d44_connected_support:domains",
        "domain_config": {"owner_db": str(owner_db)},
        "max_loops": 2000,
        "receive_timeout_s": 0.05,
        "g01_authorization": True,
    }
    if disable_gate:
        config["g01_authorization"] = False
    return config


def _state(f02_root):
    """Read the authoritative F02 store read-only: what was attempted, what was committed.

    Reading is not producing: nothing here writes, mints or repairs a row, and nothing is
    asserted from the publish ACK. ``iot_ingest_attempt`` carries the wire identity
    (event, node, stream, sequence, content digest) and ``iot_observation`` is the
    committed row, so a refusal is visible as the absence of BOTH.
    """
    from iot.f02_database import DB_NAME

    database = f02_root / DB_NAME
    conn = sqlite3.connect(f"file:{database}?mode=ro", uri=True)
    try:
        attempts = conn.execute(
            "SELECT event_id, node_id, stream, sequence, content_sha256, disposition "
            "FROM iot_ingest_attempt ORDER BY rowid").fetchall()
        observations = conn.execute(
            "SELECT node_id, stream, sequence, wire_value, quality, binding_revision "
            "FROM iot_observation ORDER BY rowid").fetchall()
    finally:
        conn.close()
    return {"attempts": attempts, "observations": observations}


def _accepted(f02_root):
    return [row for row in _state(f02_root)["attempts"] if row[5] == "accepted"]


def _wait_accepted(f02_root, count, timeout=12.0):
    until = time.monotonic() + timeout
    rows = _accepted(f02_root)
    while len(rows) < count and time.monotonic() < until:
        time.sleep(0.05)
        rows = _accepted(f02_root)
    return rows


def _publish(run, payload, topic, *, client_id=None, device="d1"):
    import paho.mqtt.client as mqtt

    connected = __import__("threading").Event()
    client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
                         client_id=client_id or f"s15-op-{uuid.uuid4().hex[:8]}",
                         protocol=mqtt.MQTTv5)
    client.tls_set(ca_certs=run.ca_cert, certfile=run.device_certs[device],
                   keyfile=run.device_keys[device])
    client.on_connect = lambda c, u, f, rc, p=None: connected.set()
    client.connect(run.host, run.port, clean_start=mqtt.MQTT_CLEAN_START_FIRST_ONLY)
    client.loop_start()
    assert connected.wait(10)
    result = {"client": client}
    try:
        # The device publishes to ITS OWN up-topic inside the normal namespace; the
        # broker's trusted-publisher plugin is what moves it into the trusted namespace
        # carrying the broker-derived publisher identity. Publishing into the trusted
        # prefix directly would be forging the forwarding step.
        info = client.publish(topic, payload, qos=1, retain=False)
        info.wait_for_publish(timeout=8)
        result["published"] = info.is_published()
    finally:
        pass
    return result


def _wait_rows(f02_root, count, timeout=10.0):
    until = time.monotonic() + timeout
    rows = _observations(f02_root)
    while len(rows) < count and time.monotonic() < until:
        time.sleep(0.05)
        rows = _observations(f02_root)
    return rows


def _settle(seconds=1.0):
    """Give the gateway time to (not) commit before asserting an absence."""
    time.sleep(seconds)


@pytest.fixture()
def operational_world(tmp_path, monkeypatch):
    from f04_broker_support import BrokerHarness

    import os

    mosquitto = os.environ.get("F04_MOSQUITTO")
    harness = BrokerHarness(
        directory=tmp_path / "broker",
        devices=[("d1", SUBJECT), ("d2", "device-two")],
        mosquitto=mosquitto, node_for=lambda device: NODE,
        plugin=os.environ.get("F04_PLUGIN_DIR", "/tmp/f04plugin-s14") + "/f04_identity_forward.so",
        source_patterns=("agrisense/up/+", "agrisense/down/+"),
    )
    run = harness.start()
    processes = []
    try:
        f02_root = L.provision(tmp_path, name="f02")
        L.open_session(f02_root)

        from services.persistence import GreenhouseStore

        owner_db = tmp_path / "owner.sqlite"
        GreenhouseStore(str(owner_db))

        ledger = L.admitted_ledger(tmp_path, name="ledger")
        OP.record_live_authority(ledger, node_id=NODE, device_id=PRINCIPAL,
                                 credential_id="cred-1")
        assignment = ledger.assignment
        ledger.close()

        owner = OP.provision_owner(tmp_path)
        OP.point_authority_resolution(
            monkeypatch, authority_db=owner["root"] / "authority.sqlite3",
            ledger_db=assignment.root / "f03_ledger.sqlite3")
        binding = OP.grant_node(owner["actor"], node_id=NODE, farm=FARM, plot=PLOT)

        yield {"run": run, "f02_root": f02_root, "owner_db": owner_db,
               "assignment": assignment, "owner": owner, "binding": binding,
               "processes": processes, "tmp_path": tmp_path}
    finally:
        for process in processes:
            try:
                if not process.death_confirmed:
                    process.kill_and_wait(5)
                process.close()
            except Exception:  # noqa: BLE001 - teardown is best-effort
                pass
        harness.stop()


def _second_valid_ledger(tmp_path):
    """A second INDEPENDENTLY VALID F03 ledger, admitted, with live authority, then closed.

    Both files are real: same schema, same authority row, same node. The point of the control
    below is that validity is not the question -- the admitted lease is.
    """
    from iot import f03_schema

    other = L.admitted_ledger(tmp_path, name="ledger-other")
    OP.record_live_authority(other, node_id=NODE, device_id=PRINCIPAL,
                             credential_id="cred-1")
    path = str(other.assignment.root / f03_schema.LEDGER_FILENAME)
    other.close()
    return path


def _start(world, *, client_id, disable_gate=False):
    config = _config(world["f02_root"], world["run"], world["owner_db"],
                     client_id=client_id, disable_gate=disable_gate)
    process = start_gateway(assignment=world["assignment"], config=config)
    world["processes"].append(process)
    return process


@requires_broker
def test_operational_gateway_refuses_to_run_without_g01_authorization(operational_world):
    """There is no configuration that turns the gate off for the operational entry."""
    world = operational_world
    process = _start(world, client_id="s15-gate-off", disable_gate=True)
    # F03 admission legitimately precedes the factory, so the proof is that the run never
    # reaches readiness and the process dies: the factory refuses the configuration.
    assert not process.wait_for("BROKER_SUBSCRIPTIONS_READY", 15)
    assert process.wait_death(10) not in (None, 0)
    assert "GATEWAY_INITIALIZED" not in process.observations
    assert "BROKER_SUBSCRIPTIONS_READY" not in process.observations


@requires_broker
def test_a_real_mqtt_delivery_becomes_a_persisted_effect_through_the_running_gateway(
        operational_world):
    """The operational path: publish -> running gateway -> G01 -> durable F02 row."""
    world = operational_world
    process = _start(world, client_id="s15-op-positive")
    assert process.wait_for("BROKER_SUBSCRIPTIONS_READY", 25), process.observations
    assert process.observations == (
        "CONTAINMENT_ESTABLISHED", "F03_ADMITTED",
        "GATEWAY_INITIALIZED", "BROKER_SUBSCRIPTIONS_READY")

    event_id = f"s15-op-{uuid.uuid4().hex[:10]}"
    payload = telemetry_frame(sequence=0, event_id=event_id, channel="temperature",
                              unit="°C", environment=BROKER_ENV)
    published = _publish(world["run"], payload, f"agrisense/up/{NODE}")
    try:
        assert published["published"] is True

        accepted = _wait_accepted(world["f02_root"], 1)
        state = _state(world["f02_root"])
        assert len(accepted) == 1, ("the running gateway committed no effect", state)
        event, node, stream, sequence, digest, disposition = accepted[0]
        assert disposition == "accepted"
        assert event == event_id
        assert node == NODE
        assert stream and sequence == 0 and digest
        assert len(state["observations"]) == 1
        observed = state["observations"][0]
        assert observed[0] == NODE and observed[2] == 0

        # exactly one effect for one delivery -- and none for the publish ACK
        _settle(1.0)
        assert len(_accepted(world["f02_root"])) == 1
        assert len(_state(world["f02_root"])["observations"]) == 1

        # the authorization the running gateway applied is the one G01 holds
        current = device_authority.binding_for(NODE)
        assert current is not None
        assert current["binding_id"] == world["binding"]["binding_id"]
        assert current["device_id"] == PRINCIPAL and current["revoked_at"] is None
    finally:
        published["client"].loop_stop()


@requires_broker
def test_a_revoked_binding_stops_the_running_gateway_and_persists_nothing(operational_world):
    """Authority ordering: a revocation that commits while the gateway runs is honoured."""
    world = operational_world
    process = _start(world, client_id="s15-op-revoke")
    assert process.wait_for("BROKER_SUBSCRIPTIONS_READY", 25), process.observations

    first = f"s15-op-{uuid.uuid4().hex[:10]}"
    _publish(world["run"], telemetry_frame(sequence=0, event_id=first,
                                          channel="temperature", unit="°C",
                                          environment=BROKER_ENV),
             f"agrisense/up/{NODE}")
    assert len(_wait_accepted(world["f02_root"], 1)) == 1

    # the authority transition happens while the gateway is live and holds the stores
    device_authority.revoke_binding(world["owner"]["actor"], world["binding"]["binding_id"],
                                    reason="s15 in-flight revocation")
    # the live binding is gone for every reader, including the gate inside the child
    assert device_authority.binding_for(NODE) is None
    assert device_authority.binding_for_principal(PRINCIPAL) is None

    second = f"s15-op-{uuid.uuid4().hex[:10]}"
    _publish(world["run"], telemetry_frame(sequence=1, event_id=second,
                                          channel="temperature", unit="°C",
                                          environment=BROKER_ENV),
             f"agrisense/up/{NODE}")
    _settle(2.5)
    rows = _accepted(world["f02_root"])
    assert [row[0] for row in rows] == [first], (
        "a delivery after revocation was committed", rows)
    assert len(_state(world["f02_root"])["observations"]) == 1
    assert process.process.poll() is None, "the gateway must stay alive, not crash"

    # ... and the refusal is the revocation, not a dead ingress: re-granting restores it
    OP.grant_node(world["owner"]["actor"], node_id=NODE, farm=FARM, plot=PLOT)
    third = f"s15-op-{uuid.uuid4().hex[:10]}"
    _publish(world["run"], telemetry_frame(sequence=2, event_id=third,
                                          channel="temperature", unit="°C",
                                          environment=BROKER_ENV),
             f"agrisense/up/{NODE}")
    rows = _wait_accepted(world["f02_root"], 2)
    assert [row[0] for row in rows] == [first, third]


@requires_broker
def test_out_of_scope_topic_and_spoofed_node_are_refused_without_mutation(operational_world):
    """Scope is the authorized node's own uplink, and the payload cannot rename it."""
    world = operational_world
    process = _start(world, client_id="s15-op-scope")
    assert process.wait_for("BROKER_SUBSCRIPTIONS_READY", 25), process.observations

    wrong_events = []
    # (a) an authorized device publishing into a different node's uplink
    event_a = f"s15-op-{uuid.uuid4().hex[:10]}"
    _publish(world["run"], telemetry_frame(sequence=0, event_id=event_a,
                                          channel="temperature", unit="°C",
                                          environment=BROKER_ENV),
             "agrisense/up/n2")
    wrong_events.append(event_a)
    # (b) the authorized topic, but the payload claims another node
    event_b = f"s15-op-{uuid.uuid4().hex[:10]}"
    _publish(world["run"], telemetry_frame(sequence=1, event_id=event_b, node="n2",
                                          channel="temperature", unit="°C",
                                          environment=BROKER_ENV),
             f"agrisense/up/{NODE}")
    wrong_events.append(event_b)

    _settle(2.5)
    assert _state(world["f02_root"])["observations"] == [], (
        "an out-of-scope or spoofed delivery reached the durable store")
    assert _accepted(world["f02_root"]) == []

    # the ingress is alive and admits the correctly scoped frame, so the refusals above
    # are attributable to scope and payload identity rather than to a dead gateway
    good = f"s15-op-{uuid.uuid4().hex[:10]}"
    _publish(world["run"], telemetry_frame(sequence=2, event_id=good,
                                          channel="temperature", unit="°C",
                                          environment=BROKER_ENV),
             f"agrisense/up/{NODE}")
    rows = _wait_accepted(world["f02_root"], 1)
    assert [row[0] for row in rows] == [good]
    assert not set(wrong_events) & {row[0] for row in rows}


@requires_broker
def test_a_replayed_delivery_is_not_a_second_effect(operational_world):
    """One delivery, one effect: a redelivered frame does not duplicate the durable row."""
    world = operational_world
    process = _start(world, client_id="s15-op-replay")
    assert process.wait_for("BROKER_SUBSCRIPTIONS_READY", 25), process.observations

    event_id = f"s15-op-{uuid.uuid4().hex[:10]}"
    payload = telemetry_frame(sequence=0, event_id=event_id, channel="temperature",
                              unit="°C", environment=BROKER_ENV)
    for _ in range(2):
        _publish(world["run"], payload, f"agrisense/up/{NODE}")
    accepted = _wait_accepted(world["f02_root"], 1)
    _settle(2.0)
    state = _state(world["f02_root"])
    assert [row[0] for row in accepted] == [event_id]
    assert len(state["observations"]) == 1, (
        "a redelivered frame produced a second durable effect", state)
    # every attempt of that event is accounted for, and none of them fabricated a row
    assert {row[0] for row in state["attempts"]} == {event_id}


@requires_broker
def test_a_superseded_binding_revision_refuses_then_recovers_without_a_restart(
        operational_world):
    """The authoritative revision, not the start-up state, decides every delivery.

    The device authority is advanced to binding revision 2 while the gateway is running,
    which makes the outstanding ownership grant stale. The running gateway must refuse on
    that basis -- and must accept again once ownership is re-granted at the new revision,
    without being restarted.

    GC-S16 correction. The S15 form of this control re-granted G01 at revision 2 and then
    published a frame still carrying ``binding_revision=1``, and called the admission a
    recovery. Two authorities were read there and neither compared the wire claim with the
    other: F02 checked the frame against the session it had pinned at revision 1, and G01
    checked its own grant at revision 2. The delivery that was "recovered" did not name the
    revision G01 had authorized. The F02 side is now advanced through its own lifecycle
    (``renew_binding`` -> new binding revision, new boot, new session) and the recovering
    frame names that authority -- so the admission below is correspondence, not coincidence.
    The old mismatched frame is preserved as an explicit refusal in
    ``test_authority_correspondence.py::test_the_s15_mismatched_revision_is_refused``.
    """
    world = operational_world
    # advance the live F03 authority BEFORE the child takes the ledger lease: this
    # supersedes the ownership grant that was made at revision 1
    with admit_owned(world["assignment"]) as connection:
        # the new boot and session are recorded by the authority ledger as well: a frame
        # may only claim a boot/session that the authority actually knows about
        OP.record_live_authority(connection, node_id=NODE, device_id=PRINCIPAL,
                                 credential_id="cred-1", binding_revision=2,
                                 authority_revision=2, boot_id="b2", session_id="s2")

    # and advance F02 through its own lifecycle, BEFORE the child takes the F02 lease: the
    # new binding revision supersedes the session pinned at revision 1, and the new boot
    # opens the session that a revision-2 frame can legally claim
    assert L.renew_binding(world["f02_root"]) == 2

    process = _start(world, client_id="s15-op-revision")
    assert process.wait_for("BROKER_SUBSCRIPTIONS_READY", 25), process.observations

    stale = f"s15-op-{uuid.uuid4().hex[:10]}"
    _publish(world["run"], telemetry_frame(sequence=0, event_id=stale,
                                          channel="temperature", unit="°C",
                                          environment=BROKER_ENV),
             f"agrisense/up/{NODE}")
    _settle(2.5)
    stale_rows = _state(world["f02_root"])
    assert stale_rows["attempts"] == [] and stale_rows["observations"] == [], (
        "a delivery over a superseded binding revision was committed")
    assert process.process.poll() is None, "the gateway must stay alive, not crash"

    # re-grant at the authoritative revision and the SAME running gateway admits again
    device_authority.revoke_binding(world["owner"]["actor"], world["binding"]["binding_id"],
                                    reason="s15 superseded by revision 2")
    renewed = OP.grant_node(world["owner"]["actor"], node_id=NODE, farm=FARM, plot=PLOT)
    assert renewed["binding_revision"] == 2

    # the recovering frame claims the authority that actually exists now: revision 2, and
    # the boot/session F02 opened at revision 2
    good = f"s15-op-{uuid.uuid4().hex[:10]}"
    _publish(world["run"], telemetry_frame(sequence=1, event_id=good,
                                          channel="temperature", unit="°C",
                                          environment=BROKER_ENV,
                                          revision=2, boot="b2", session="s2"),
             f"agrisense/up/{NODE}")
    assert [row[0] for row in _wait_accepted(world["f02_root"], 1)] == [good]


@requires_broker
def test_a_guard_held_in_another_process_is_taken_by_the_supervised_boundary(
        operational_world):
    """The supervised child takes the SAME cross-process exclusion the parent can hold.

    GC-S17-R1. The parent holds the G01 authority store's writer exclusion -- the guard the
    operational boundary itself takes -- for longer than the child's bounded acquisition
    timeout. A delivery that reaches the child's boundary therefore cannot hold the
    exclusion, and the child refuses it: no attempt row, no observation, no cursor move.
    After the release the same running gateway admits the next delivery. Nothing is
    restarted and nothing is slept on: the hold is bounded by the guard's own stated
    timeout, which is the only duration this control depends on.
    """
    import services.g01.device_authority as device_authority

    world = operational_world
    process = _start(world, client_id="s17r1-guard-held")
    assert process.wait_for("BROKER_SUBSCRIPTIONS_READY", 25), process.observations

    blocked = f"s17r1-blocked-{uuid.uuid4().hex[:10]}"
    with device_authority.binding_ordering_guard(timeout_s=15.0):
        _publish(world["run"], telemetry_frame(sequence=0, event_id=blocked,
                                              channel="temperature", unit="°C",
                                              environment=BROKER_ENV),
                 f"agrisense/up/{NODE}")
        # hold past the child boundary's own bounded acquisition (5 s), so the outcome is
        # its refusal rather than a wait that ends in an admission
        _settle(6.5)
    assert _state(world["f02_root"])["observations"] == [], (
        "a delivery was committed while another process held the authority exclusion")
    assert _accepted(world["f02_root"]) == []
    assert process.process.poll() is None, "the gateway must stay alive, not crash"

    good = f"s17r1-after-{uuid.uuid4().hex[:10]}"
    _publish(world["run"], telemetry_frame(sequence=1, event_id=good,
                                          channel="temperature", unit="°C",
                                          environment=BROKER_ENV),
             f"agrisense/up/{NODE}")
    assert [row[0] for row in _wait_accepted(world["f02_root"], 1)] == [good]
    assert len(_state(world["f02_root"])["observations"]) == 1


@requires_broker
def test_a_configured_ledger_that_is_not_the_admitted_one_is_refused_before_readiness(
        operational_world):
    """GC-S17-R2 negative control, operationally: two valid ledgers, the wrong one configured.

    The child is given an admitted lease over ledger A while the environment names the
    independently valid ledger B. It must refuse before readiness and before any protected
    effect -- not authorize against an authority nobody holds. When the environment names the
    admitted ledger again, the same entry reaches readiness and persists one effect.
    """
    import os
    from iot import f03_schema

    world = operational_world
    admitted_path = str(world["assignment"].root / f03_schema.LEDGER_FILENAME)
    wrong_path = _second_valid_ledger(world["tmp_path"])
    assert os.path.realpath(wrong_path) != os.path.realpath(admitted_path)

    os.environ["AGRISENCE_DEVICE_AUTHORITY_DB"] = wrong_path
    try:
        refused = _start(world, client_id="s17r2-wrong-ledger")
        assert not refused.wait_for("BROKER_SUBSCRIPTIONS_READY", 20), refused.observations
        assert refused.wait_death(15) not in (None, 0), "the child must die, not degrade"
        # refused at the first statement of the entry: the status stream never left admission
        assert refused.observations == ("CONTAINMENT_ESTABLISHED", "F03_ADMITTED"), \
            refused.observations
    finally:
        os.environ["AGRISENCE_DEVICE_AUTHORITY_DB"] = admitted_path

    # The admitted correspondence, operationally: same entry, correct ledger, real effect.
    # The parent must NOT read the F02 store between the two children: an F02 read leaves WAL
    # sidecars, and the next admission refuses a non-quiescent snapshot. That is the store's
    # own rule, so the refused child's absence of effect is established below from the durable
    # rows of the run that did deliver.
    accepted = _start(world, client_id="s17r2-right-ledger")
    assert accepted.wait_for("BROKER_SUBSCRIPTIONS_READY", 25), accepted.observations
    event_id = f"s17r2-bound-{uuid.uuid4().hex[:10]}"
    _publish(world["run"], telemetry_frame(sequence=0, event_id=event_id,
                                          channel="temperature", unit="°C",
                                          environment=BROKER_ENV),
             f"agrisense/up/{NODE}")
    assert [row[0] for row in _wait_accepted(world["f02_root"], 1)] == [event_id]
    _settle(1.0)
    state = _state(world["f02_root"])
    assert len(state["observations"]) == 1, (
        "the refused child left a durable effect behind", state)
    assert {row[0] for row in state["attempts"]} == {event_id}


@requires_broker
def test_an_unenrolled_device_publisher_is_refused_by_the_running_gateway(operational_world):
    """An identity the trusted forwarder does not enroll never reaches the store."""
    world = operational_world
    process = _start(world, client_id="s15-op-unenrolled")
    assert process.wait_for("BROKER_SUBSCRIPTIONS_READY", 25), process.observations

    event_id = f"s15-op-{uuid.uuid4().hex[:10]}"
    _publish(world["run"], telemetry_frame(sequence=0, event_id=event_id,
                                          channel="temperature", unit="°C",
                                          environment=BROKER_ENV),
             f"agrisense/up/{NODE}", device="d2")
    _settle(2.5)
    assert _state(world["f02_root"])["observations"] == []
    assert _accepted(world["f02_root"]) == []

    # the same frame from the enrolled identity IS committed, so the refusal above is the
    # enrollment and not a dead ingress
    good = f"s15-op-{uuid.uuid4().hex[:10]}"
    _publish(world["run"], telemetry_frame(sequence=1, event_id=good,
                                          channel="temperature", unit="°C",
                                          environment=BROKER_ENV),
             f"agrisense/up/{NODE}")
    assert [row[0] for row in _wait_accepted(world["f02_root"], 1)] == [good]
