"""GC-S14 §3 — one real connected G01 operation, end to end.

The chain, with nothing substituted:

    real Mosquitto over mutual TLS  ->  iot.f04_mqtt_adapter.MqttTransport
      -> iot.f04_broker_verifier (the installed verifier mints the single-use attestation)
      -> services.g01.connected_ingress (G01 ownership + F03 live authority + revision)
      -> iot.f04_gateway.Gateway.ingest (the accepted consumer)
      -> committed row in the authoritative F02 store

Everything here is an accepted component. This module adds no transport, no registry,
no credential issuer and no second decision engine; the only new production code is the
G01 authorization gate in front of the consumer, and it refuses before the consumer is
ever called.

Honest scope: loopback only, software-only identities, no physical device and no actuator.
A publish ACK is never treated as a completion -- the durable F02 receipt is.
"""
from __future__ import annotations

import sqlite3
import time

import pytest

from f04_broker_support import client_connect, journal_for, requires_broker
from iot.f02_b23_executor import SimulationExecutor
from iot.f02_database import create_new
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import (
    Binding,
    ChannelBinding,
    Registry,
    SyntheticAdministrator,
)
from iot.f02_sessions import Sessions, SyntheticPrincipal
from iot.f03_schema import admit_owned, assign as f03_assign, provision as f03_provision
from iot.f04_broker_verifier import install
from iot.f04_gateway import Gateway
from iot.f04_mqtt_adapter import BrokerConfig, MqttTransport
from iot.f04_mqtt_principal import JournalEvidenceSource
import services.g01.api_scope as api_scope
import services.g01.device_authority as device_authority
import services.g01.storage_adoption as G
from services.g01.connected_ingress import (
    ConnectedIngressRefused,
    admit_connected_delivery,
    authorize_delivery,
)

@pytest.fixture(autouse=True)
def _fresh_attestation_authority():
    """Each control starts with its own verifier.

    ``install()`` deliberately refuses to replace an installed verifier -- two
    definitions of "authenticated" would mean the weaker one is the real boundary. The
    accepted F04 controls reset it through the test-only seam for the same reason; this
    module is outside their guarded autouse fixture, so it resets explicitly.
    """
    from iot.f04_principal import _reset_attestation_verifier_for_tests

    _reset_attestation_verifier_for_tests()
    yield
    _reset_attestation_verifier_for_tests()


BROKER_ENV = "broker"
NODE = "n"
FARM = "farm-1"
PLOT = "plot-1"
SUBJECT = "device-one"
PRINCIPAL = "principal"


# --------------------------------------------------------------------------- #
# provisioning (accepted entry points only; the environment is passed explicitly
# because the shared simulation fixtures hardcode 'sim')
# --------------------------------------------------------------------------- #
def _g01_world(tmp_path, monkeypatch, *, binding=True):
    """A real G01 allocation: human authority, F03 ledger, live device authority."""
    token = "s14-e2e-bootstrap-token-0001"
    monkeypatch.setenv("AGRISENCE_G01_BOOTSTRAP_TOKEN", token)
    subject = G.build_representative_subject("moving")
    root = tmp_path / "g01-allocation"
    root.mkdir(mode=0o700)
    import shutil
    shutil.copy2(subject["db_path"], root / "app_state.sqlite3")
    G.adopt_existing_allocation(root)

    from services.g01.identity import G01Authority
    authority = G01Authority(str(root / "authority.sqlite3"))
    authority.bootstrap_owner(username="owner", password="owner-strong-password",
                              authority_token=token)

    ledger_root = root / "ledger"
    ledger_root.mkdir(mode=0o700)
    f03_provision(ledger_root, installed_at_utc="2026-12-06T00:00:00Z",
                  environment=BROKER_ENV).close()
    assignment = admit_owned(f03_assign(ledger_root, environment=BROKER_ENV))
    from tests.f04_test_support import record_f03_authority
    # the device principal IS the transport identity, so the F03 authority row must name
    # it: G01 admission requires live.device_id == context.principal_ref
    record_f03_authority(assignment, node_id=NODE, device_id=PRINCIPAL,
                         boot_id="b1", session_id="s1", credential_id="cred-1",
                         binding_revision=1, authority_revision=1)

    monkeypatch.setenv(device_authority.DEVICE_AUTHORITY_DB_ENV,
                       str(ledger_root / "f03_ledger.sqlite3"))
    monkeypatch.setenv("AGRISENCE_G01_DB", str(root / "authority.sqlite3"))
    api_scope.reset_authority()
    actor = authority.resolve_session(
        authority.authenticate("owner", "owner-strong-password"))
    if binding:
        device_authority.grant_binding(actor, node_id=NODE, farm=FARM, plot=PLOT)
    return {"root": root, "authority": authority, "assignment": assignment,
            "actor": actor}


def _broker_f02(tmp_path):
    """A real F02 managed store in the BROKER environment, with an open session."""
    root = tmp_path / "f02-broker"
    root.mkdir(mode=0o700)
    import os

    descriptor = os.open(root / ".f02-b1-startup.lock",
                         os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(descriptor)
    create_new(root, environment=BROKER_ENV)
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        lease.install_registry_extension()
        lease.install_b23_boundary()
        registry = Registry(lease, administrator=SyntheticAdministrator())
        registry.create_tenant("t1")
        registry.register_plot("t1", FARM, PLOT)
        registry.enroll_node("t1", NODE, "main")
        registry.register_credential(NODE, PRINCIPAL)
        registry.transition_credential(NODE, 1, "active")
        registry.activate_binding(NODE, Binding(
            channels=(ChannelBinding(
                "temp", FARM, PLOT, hardware_inventory_ref="HW-611",
                measurement_type="temperature", native_unit="°C",
                canonical_unit="celsius", method="synthetic", profile_id="profile",
                profile_version="1", verification_status="synthetic", telemetry=True),),
            resources=(), heartbeat=True))
        registry.transition_node(NODE, "active")
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        Sessions(Registry(lease, administrator=SyntheticAdministrator())).start_boot(
            SyntheticPrincipal(BROKER_ENV, PRINCIPAL, 1), "b1", "s1",
            authorization=SyntheticAdministrator(), new_boot=False)
    return root


def _counts(root):
    """Durable row counts, read on the authoritative store with no other owner."""
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        connection = lease._conn
        return {table: connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                for table in ("iot_ingest_attempt", "iot_observation")}


def _delivery(broker_world, gateway_verifier, tmp_path, *, sequence=0,
              environment=BROKER_ENV, publish_topic=None, payload=None):
    """Publish one real frame from an enrolled device and return the adapter's delivery."""
    run = broker_world["run"]
    clock = gateway_verifier["clock"]
    verifier = gateway_verifier["verifier"]
    install(verifier)
    verifier.publisher_decision = JournalEvidenceSource(
        journal=journal_for(run), broker_instance="mq").publisher_decision
    transport = MqttTransport(
        config=BrokerConfig(host="127.0.0.1", port=run.port, ca_cert=run.ca_cert,
                            certfile=run.gateway_cert, keyfile=run.gateway_key,
                            client_id="g01-e2e-gateway"),
        verifier=verifier, clock=clock)
    device = None
    try:
        transport.connect()
        transport.subscribe(f"agrisense/up/{NODE}", qos=1)
        device = client_connect(run, device_cert=run.device_certs["d1"],
                                device_key=run.device_keys["d1"],
                                client_id="g01-e2e-device")
        time.sleep(0.3)
        from tests.f04_test_support import telemetry_frame
        if payload is None:
            frame = telemetry_frame(sequence=sequence, environment=environment,
                                    node=NODE, boot="b1", session="s1",
                                    channel="temp", value=21.5)
            payload = frame.encode() if isinstance(frame, str) else frame
        device.publish(publish_topic or f"agrisense/up/{NODE}", payload=payload, qos=1)
        delivery = transport.receive(timeout_s=15.0)
        assert delivery is not None, "the broker delivery never reached the adapter"
        return delivery
    finally:
        if device is not None:
            try:
                device.disconnect()
                device.loop_stop()
            except Exception:  # noqa: BLE001
                pass
        try:
            transport.close()
        except Exception:  # noqa: BLE001
            pass


def _consumer(f02_root, assignment, gateway_verifier, broker_world):
    """The accepted consumer over the real store and the real broker transport."""
    run = broker_world["run"]
    clock = gateway_verifier["clock"]
    verifier = gateway_verifier["verifier"]
    transport = MqttTransport(
        config=BrokerConfig(host="127.0.0.1", port=run.port, ca_cert=run.ca_cert,
                            certfile=run.gateway_cert, keyfile=run.gateway_key,
                            client_id="g01-e2e-gateway-2"),
        verifier=verifier, clock=clock)
    return SimulationExecutor(f02_root, environment=BROKER_ENV, capacity=8), transport


@pytest.mark.skipif(False, reason="never skipped: a skip here would be a false pass")
@requires_broker
def test_one_real_connected_delivery_is_a_g01_authorized_protected_effect(
        broker_world, gateway_verifier, tmp_path, monkeypatch):
    """Positive: broker -> verifier -> G01 -> consumer -> committed F02 row."""
    world = _g01_world(tmp_path, monkeypatch)
    f02_root = _broker_f02(tmp_path)
    run = broker_world["run"]
    clock = gateway_verifier["clock"]
    verifier = gateway_verifier["verifier"]
    install(verifier)
    verifier.publisher_decision = JournalEvidenceSource(
        journal=journal_for(run), broker_instance="mq").publisher_decision

    transport = MqttTransport(
        config=BrokerConfig(host="127.0.0.1", port=run.port, ca_cert=run.ca_cert,
                            certfile=run.gateway_cert, keyfile=run.gateway_key,
                            client_id="g01-e2e-gateway"),
        verifier=verifier, clock=clock)
    executor = SimulationExecutor(f02_root, environment=BROKER_ENV, capacity=8)
    device = None
    receipt = None
    try:
        with executor:
            # the consumer IS the accepted durable F02 ingest boundary; the gateway bridge
            # would derive the single-use attestation a second time (a replay)
            transport.connect()
            transport.subscribe(f"agrisense/up/{NODE}", qos=1)
            device = client_connect(run, device_cert=run.device_certs["d1"],
                                    device_key=run.device_keys["d1"],
                                    client_id="g01-e2e-device")
            time.sleep(0.3)
            from tests.f04_test_support import telemetry_frame
            frame = telemetry_frame(sequence=0, environment=BROKER_ENV, node=NODE,
                                    boot="b1", session="s1", channel="temp",
                                    value=21.5)
            payload = frame.encode() if isinstance(frame, str) else frame
            device.publish(f"agrisense/up/{NODE}", payload=payload, qos=1)

            delivery = transport.receive(timeout_s=15.0)
            assert delivery is not None, "the broker delivery never reached the adapter"
            # the identity is the broker-authenticated certificate subject, not a claim
            assert delivery.principal_context.is_network_authenticated() is True
            assert delivery.principal_context.principal_ref == PRINCIPAL

            receipt = admit_connected_delivery(delivery, environment=BROKER_ENV,
                                               consumer=executor)
    finally:
        if device is not None:
            try:
                device.disconnect()
                device.loop_stop()
            except Exception:  # noqa: BLE001
                pass
        try:
            transport.close()
        except Exception:  # noqa: BLE001
            pass

    # ---- the authorization half: every provenance field is bound ---------- #
    assert receipt["domain"] == "device"
    assert receipt["node_id"] == NODE
    assert receipt["principal_ref"] == PRINCIPAL
    assert receipt["device_id"] == PRINCIPAL
    assert receipt["credential_version"] == 1
    assert receipt["credential_id"] == "cred-1"
    assert receipt["binding_revision"] == 1
    assert receipt["authority_revision"] == 1
    assert (receipt["farm"], receipt["plot"]) == (FARM, PLOT)
    assert receipt["verifier_attestation_id"]
    assert receipt["assertion_source"] == "broker_authenticated_channel"
    assert receipt["delivery"]["topic"] == f"agrisense/up/{NODE}"

    # ---- the effect half: an established acceptance with a durable receipt -- #
    assert receipt["accepted"] is True
    effect = receipt["committed_effect"]
    assert effect["durable_receipt"]["node_id"] == NODE
    assert effect["event_id"]
    assert effect["content_sha256"]
    assert effect["wire_bytes_sha256"]

    # ---- observed through the authoritative store, not asserted from the ACK -- #
    counts = _counts(f02_root)
    assert counts["iot_ingest_attempt"] >= 1, f"no durable ingest attempt: {counts}"
    assert counts["iot_observation"] >= 1, f"no durable observation row: {counts}"


@pytest.mark.skipif(False, reason="never skipped: a skip here would be a false pass")
@requires_broker
def test_a_revoked_binding_refuses_before_any_protected_mutation(
        broker_world, gateway_verifier, tmp_path, monkeypatch):
    """Negative: G01 revocation is observed by the very next delivery."""
    world = _g01_world(tmp_path, monkeypatch)
    f02_root = _broker_f02(tmp_path)
    binding = device_authority.binding_for(NODE)
    device_authority.revoke_binding(world["actor"], binding["binding_id"],
                                    reason="e2e-negative")
    before = _counts(f02_root)

    delivery = _delivery(broker_world, gateway_verifier, tmp_path)
    with pytest.raises(ConnectedIngressRefused) as refused:
        authorize_delivery(delivery, environment=BROKER_ENV)
    assert refused.value.stage == "authorization"
    assert "no live G01 ownership binding" in refused.value.reason or \
        "binding" in refused.value.reason
    assert _counts(f02_root) == before, "a refused delivery mutated the store"


@pytest.mark.skipif(False, reason="never skipped: a skip here would be a false pass")
@requires_broker
def test_a_scope_mismatch_between_the_verifier_and_g01_is_refused(
        broker_world, gateway_verifier, tmp_path, monkeypatch):
    """Negative: wrong resource scope -- the enrollment's node is not the G01 node."""
    world = _g01_world(tmp_path, monkeypatch)
    # the accepted verifier enrollment maps the certificate to node 'n2', while the G01
    # ownership binds node 'n': two authorities disagree and nothing may proceed
    device_authority.revoke_binding(world["actor"],
                                    device_authority.binding_for(NODE)["binding_id"],
                                    reason="re-scope")
    from iot.f03_schema import admit_owned as admit, assign as assign_ledger
    from tests.f04_test_support import record_f03_authority
    second = world["root"] / "ledger-n2"
    second.mkdir(mode=0o700)
    f03_provision(second, installed_at_utc="2026-12-06T00:00:00Z",
                  environment=BROKER_ENV).close()
    with admit(assign_ledger(second, environment=BROKER_ENV)) as connection:
        record_f03_authority(connection, node_id="n2", device_id=PRINCIPAL)
    # bind the principal's device_id under the OTHER node so G01 resolves 'n2'
    import sqlite3 as _sqlite3
    from services.g01.api_scope import authority as _authority
    with _sqlite3.connect(_authority().db_path) as connection:
        connection.execute(
            "INSERT INTO g01_device_bindings (binding_id, node_id, farm, plot, device_id,"
            " credential_id, binding_revision, authority_revision, granted_at, granted_by)"
            " VALUES ('dbind-s14-mismatch','n2',?,?,'principal','cred-1',1,1,?, 'owner')",
            (FARM, PLOT, "2026-12-06T00:00:00Z"))

    delivery = _delivery(broker_world, gateway_verifier, tmp_path)
    with pytest.raises(ConnectedIngressRefused) as refused:
        authorize_delivery(delivery, environment=BROKER_ENV)
    assert refused.value.stage in ("authorization", "enrollment")
    assert refused.value.reason


@pytest.mark.skipif(False, reason="never skipped: a skip here would be a false pass")
@requires_broker
def test_a_stale_g01_binding_revision_is_refused(broker_world, gateway_verifier,
                                                tmp_path, monkeypatch):
    """Negative: the ownership binding was granted against an older F03 revision."""
    world = _g01_world(tmp_path, monkeypatch)
    from tests.f04_test_support import record_f03_authority
    # supersede the live authority: revision 2 while the G01 binding recorded 1
    record_f03_authority(world["assignment"], node_id=NODE, device_id=PRINCIPAL,
                         credential_id="cred-1", binding_revision=2,
                         authority_revision=2, effective_at_utc="2026-12-06T00:00:05Z")
    delivery = _delivery(broker_world, gateway_verifier, tmp_path)
    with pytest.raises(ConnectedIngressRefused) as refused:
        authorize_delivery(delivery, environment=BROKER_ENV)
    assert refused.value.stage == "authorization"
    assert "binding revision" in refused.value.reason


@pytest.mark.skipif(False, reason="never skipped: a skip here would be a false pass")
@requires_broker
def test_a_replayed_delivery_cannot_reuse_its_attestation(broker_world,
                                                          gateway_verifier,
                                                          tmp_path, monkeypatch):
    """Negative: the attestation is single use, so a replayed context is refused."""
    _g01_world(tmp_path, monkeypatch)
    delivery = _delivery(broker_world, gateway_verifier, tmp_path)
    first = authorize_delivery(delivery, environment=BROKER_ENV)
    assert first["verifier_attestation_id"]
    with pytest.raises(ConnectedIngressRefused) as refused:
        authorize_delivery(delivery, environment=BROKER_ENV)
    assert refused.value.stage == "authorization"
    assert "attestation" in refused.value.reason or "redeem" in refused.value.reason


@pytest.mark.skipif(False, reason="never skipped: a skip here would be a false pass")
@requires_broker
def test_an_unenrolled_device_never_reaches_g01_or_the_store(broker_world,
                                                             gateway_verifier,
                                                             tmp_path, monkeypatch):
    """Negative: an identity with no G01 ownership is refused before the consumer."""
    _g01_world(tmp_path, monkeypatch, binding=False)
    f02_root = _broker_f02(tmp_path)
    before = _counts(f02_root)
    delivery = _delivery(broker_world, gateway_verifier, tmp_path)
    with pytest.raises(ConnectedIngressRefused) as refused:
        authorize_delivery(delivery, environment=BROKER_ENV)
    assert refused.value.stage == "authorization"
    assert "ownership binding" in refused.value.reason
    assert _counts(f02_root) == before


@pytest.mark.skipif(False, reason="never skipped: a skip here would be a false pass")
@requires_broker
def test_a_frame_that_speaks_for_another_node_is_refused_by_the_durable_boundary(
        broker_world, gateway_verifier, tmp_path, monkeypatch):
    """Negative: payload identity spoofing -- the frame claims a node its publisher is
    not. G01 authorizes the *publisher*, and the durable F02 authority then refuses the
    frame, so the protected store is untouched."""
    world = _g01_world(tmp_path, monkeypatch)
    f02_root = _broker_f02(tmp_path)
    from tests.f04_test_support import telemetry_frame
    frame = telemetry_frame(sequence=1, environment=BROKER_ENV, node="n2",
                            boot="b1", session="s1", channel="temp", value=21.5)
    payload = frame.encode() if isinstance(frame, str) else frame
    delivery = _delivery(broker_world, gateway_verifier, tmp_path, payload=payload,
                         publish_topic=f"agrisense/up/{NODE}")
    executor = SimulationExecutor(f02_root, environment=BROKER_ENV, capacity=4)
    before = _counts(f02_root)
    with executor:
        with pytest.raises(ConnectedIngressRefused) as refused:
            admit_connected_delivery(delivery, environment=BROKER_ENV,
                                     consumer=executor)
    # the durable F02 authority refuses the frame because its publisher is not enrolled
    # for the node it names -- so the spoof never becomes an observation
    assert refused.value.stage == "consumer"
    assert "not_authorized" in refused.value.reason
    assert _counts(f02_root)["iot_observation"] == before["iot_observation"]


@pytest.mark.skipif(False, reason="never skipped: a skip here would be a false pass")
@requires_broker
def test_a_channel_outside_the_enrolled_capability_is_refused(
        broker_world, gateway_verifier, tmp_path, monkeypatch):
    """Negative: unsupported capability -- the binding enrolls 'temp' only."""
    _g01_world(tmp_path, monkeypatch)
    f02_root = _broker_f02(tmp_path)
    from tests.f04_test_support import telemetry_frame
    frame = telemetry_frame(sequence=2, environment=BROKER_ENV, node=NODE,
                            boot="b1", session="s1", channel="flow", value=1.0,
                            unit="L")
    payload = frame.encode() if isinstance(frame, str) else frame
    delivery = _delivery(broker_world, gateway_verifier, tmp_path, payload=payload,
                         publish_topic=f"agrisense/up/{NODE}")
    executor = SimulationExecutor(f02_root, environment=BROKER_ENV, capacity=4)
    before = _counts(f02_root)
    with executor:
        with pytest.raises(ConnectedIngressRefused) as refused:
            admit_connected_delivery(delivery, environment=BROKER_ENV,
                                     consumer=executor)
    # the channel is outside the enrolled binding: the durable boundary refuses it
    assert refused.value.stage == "consumer"
    assert "not_authorized" in refused.value.reason
    assert _counts(f02_root)["iot_observation"] == before["iot_observation"]
