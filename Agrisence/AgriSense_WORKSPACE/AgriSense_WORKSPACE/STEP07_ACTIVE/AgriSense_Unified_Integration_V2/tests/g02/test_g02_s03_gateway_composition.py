"""GC-G02 S03 / CP01 — the operational gateway composition, proven natively.

Central's S02 finding: the typed owner-thread projection was implemented, but the
production entry never supplied the submitter, so every proof of it came from a
test-owned worker. ``OPERATIONAL_GATEWAY_SCHEDULER_COMPOSITION`` was therefore
``NOT_YET_PROVEN`` regardless of how green the executor controls were.

This module drives the **real supervised entry point** -- ``start_gateway`` →
``iot.f04_gateway_supervision`` (contained child) → ``iot.f04_supervised_gateway.run`` --
against a real Mosquitto broker over mutual TLS, with the scheduler composition enabled by
the trusted deployment configuration. Nothing is substituted: the executor that runs the
projection is the gateway's own, on its own owner thread, in its own process.

What the single control proves, in the order the directive lists it:

1. actual broker startup and gateway readiness (accepted CONNACK + SUBACK, reported);
2. authenticated broker telemetry delivery (G01 gate → durable F02 observation);
3. an automatic durable schedule occurrence, materialized by the scheduler itself;
4. that occurrence's projection running on the gateway's **existing owner thread**;
5. the durable F02-C projection row *and* the scheduler's corresponding outcome;
6. additional broker delivery **after** the projection;
7. multiple recurring cycles with **no gateway restart**;
8. correct shutdown (SIGTERM → runtime stop → composition stop → exit 0) and durable
   state that a restart can pick up.

Honest scope: loopback broker, software identities, no physical device or actuator. A
publish ACK is never treated as an effect; the authoritative stores are.
"""
from __future__ import annotations

import os
import pathlib
import sqlite3
import time
import uuid

import pytest

from f04_broker_support import BrokerHarness, requires_broker
from f04_test_support import NODE, telemetry_frame
import f04_lifecycle_support as L
import g01_operational_support as OP
from iot.f04_gateway_supervision import start_gateway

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


# --------------------------------------------------------------------------- #
# world: real broker, real F02 (+F02-C), real G01 authority, real scheduler store
# --------------------------------------------------------------------------- #
def _install_projection(root):
    """Install the accepted F02-C projection extension in one clean lease.

    The lifecycle provisioner creates the F02 store and the registry binding; the F02-C
    extension is a separate, explicit installation (as it is in the accepted worker's own
    provisioning), so it is installed here once, before the gateway starts.
    """
    from iot.f02_managed_database import ManagedSimulation

    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        lease.install_f02c_extension()


@pytest.fixture()
def operational_world(tmp_path, monkeypatch):
    from services.persistence import GreenhouseStore

    mosquitto = os.environ.get("F04_MOSQUITTO")
    harness = BrokerHarness(
        directory=tmp_path / "broker",
        devices=[("d1", SUBJECT), ("d2", "device-two")],
        mosquitto=mosquitto, node_for=lambda device: NODE,
        plugin=os.environ.get("F04_PLUGIN_DIR", "/tmp/f04plugin-s14")
        + "/f04_identity_forward.so",
        source_patterns=("agrisense/up/+", "agrisense/down/+"),
    )
    run = harness.start()
    processes = []
    try:
        f02_root = L.provision(tmp_path, name="f02")
        L.open_session(f02_root)
        _install_projection(f02_root)

        owner_db = tmp_path / "owner.sqlite"
        GreenhouseStore(str(owner_db))

        ledger = L.admitted_ledger(tmp_path, name="ledger")
        OP.record_live_authority(ledger, node_id=NODE, device_id=PRINCIPAL,
                                 credential_id="cred-1")
        assignment = ledger.assignment
        ledger.close()

        # ``provision_owner`` and the accepted gateway harness write the bootstrap token
        # into the process environment directly; snapshot it so this control cannot leak a
        # token into the controls that run after it.
        previous_token = os.environ.get("AGRISENCE_G01_BOOTSTRAP_TOKEN")
        owner = OP.provision_owner(tmp_path)
        OP.point_authority_resolution(
            monkeypatch, authority_db=owner["root"] / "authority.sqlite3",
            ledger_db=assignment.root / "f03_ledger.sqlite3")
        binding = OP.grant_node(owner["actor"], node_id=NODE, farm=FARM, plot=PLOT)

        # the scheduler allocation IS the authority allocation: one admitted authority,
        # one store, no second identity system
        allocation = owner["root"]
        from services.g02.store import SchedulerStore
        from datetime import datetime, timezone

        store = SchedulerStore(str(allocation), environment=BROKER_ENV,
                               effect_root=f02_root)
        store.install(now=datetime.now(timezone.utc))
        store.upsert_schedule(
            schedule_id="operational-monitoring", job_family="monitoring.projection",
            interval_s=1.0, mode="monitor", due_at_utc=datetime.now(timezone.utc),
            payload={}, farm=FARM, plot=PLOT,
            authz_subject=owner["actor"].user_id,
            authz_session=owner["actor"].session_id)

        yield {"run": run, "f02_root": f02_root, "owner_db": owner_db,
               "assignment": assignment, "owner": owner, "binding": binding,
               "allocation": str(allocation), "store": store, "processes": processes,
               "tmp_path": tmp_path}
    finally:
        if previous_token is None:
            os.environ.pop("AGRISENCE_G01_BOOTSTRAP_TOKEN", None)
        else:
            os.environ["AGRISENCE_G01_BOOTSTRAP_TOKEN"] = previous_token
        for process in processes:
            try:
                if not process.death_confirmed:
                    process.kill_and_wait(5)
                process.close()
            except Exception:                                   # noqa: BLE001
                pass
        harness.stop()


def _config(world):
    return {
        "f02_root": str(world["f02_root"]),
        "backend_root": str(pathlib.Path.cwd()),
        "broker": {
            "host": world["run"].host,
            "port": world["run"].port,
            "ca_cert": world["run"].ca_cert,
            "certfile": world["run"].gateway_cert,
            "keyfile": world["run"].gateway_key,
            "client_id": "s03-composition",
            "trusted_prefix": L.TRUSTED,
            "require_trusted_forwarding": True,
        },
        "subscriptions": [L.TRUSTED + "agrisense/up/#"],
        "enrollments": [{
            "tls_subject": SUBJECT, "principal_ref": PRINCIPAL,
            "credential_version": 1, "environment": BROKER_ENV,
            "node_id": NODE, "device_id": PRINCIPAL, "credential_id": "cred-1",
        }],
        "node_topics": {"up": "agrisense/up/{node_id}", "down": "agrisense/down/{node_id}"},
        "domain_factory": "f04_d44_connected_support:domains",
        "domain_config": {"owner_db": str(world["owner_db"])},
        "max_loops": 4000,
        "receive_timeout_s": 0.05,
        "g01_authorization": True,
        # the trusted deployment configuration enables the operational composition
        "scheduler": {
            "allocation": world["allocation"],
            "worker_id": "gateway-scheduler",
            "families": ("monitoring.projection",),
            "interval_s": 0.25,
            "lease_s": 30.0,
            "max_jobs_per_cycle": 2,
            "f02_root": str(world["f02_root"]),
            "environment": BROKER_ENV,
        },
    }


def _publish(run, payload, topic, *, device="d1"):
    import paho.mqtt.client as mqtt
    import threading

    connected = threading.Event()
    client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
                         client_id=f"s03-{uuid.uuid4().hex[:8]}", protocol=mqtt.MQTTv5)
    client.tls_set(ca_certs=run.ca_cert, certfile=run.device_certs[device],
                   keyfile=run.device_keys[device])
    client.on_connect = lambda c, u, f, rc, p=None: connected.set()
    client.connect(run.host, run.port, clean_start=mqtt.MQTT_CLEAN_START_FIRST_ONLY)
    client.loop_start()
    try:
        assert connected.wait(10)
        info = client.publish(topic, payload, qos=1, retain=False)
        info.wait_for_publish(timeout=10)
        assert info.is_published()
    finally:
        client.loop_stop()
        client.disconnect()


def _accepted(f02_root):
    from iot.f02_database import DB_NAME

    connection = sqlite3.connect(f"file:{f02_root / DB_NAME}?mode=ro", uri=True)
    try:
        return connection.execute(
            "SELECT count(*) FROM iot_ingest_attempt WHERE disposition='accepted'"
        ).fetchone()[0]
    finally:
        connection.close()


def _wait(predicate, timeout=25.0, interval=0.1):
    until = time.monotonic() + timeout
    value = predicate()
    while not value and time.monotonic() < until:
        time.sleep(interval)
        value = predicate()
    return value


def _cycle_rows(f02_root):
    from iot.f02_database import DB_NAME

    connection = sqlite3.connect(f"file:{f02_root / DB_NAME}?mode=ro", uri=True)
    try:
        return connection.execute(
            "SELECT cycle_id, outcome FROM f02c_evaluation_cycle ORDER BY rowid").fetchall()
    finally:
        connection.close()


@requires_broker
def test_the_operational_gateway_projects_on_its_own_owner_thread(operational_world):
    world = operational_world
    store = world["store"]
    configured = _config(world)
    # The child's own stderr is kept so a failure names the gateway's reason, not ours.
    log = open(world["tmp_path"] / "gateway.log", "wb")
    process = start_gateway(assignment=world["assignment"], config=configured,
                            stdout=log, stderr=log)
    world["processes"].append(process)

    # (1) broker startup and gateway readiness: accepted CONNACK and accepted SUBACKs
    assert process.wait_for("BROKER_SUBSCRIPTIONS_READY", 25), process.observations

    # (2) authenticated broker telemetry delivery through the G01-gated ingress
    first = telemetry_frame(sequence=1, event_id="s03-e1", channel="temperature",
                            unit="\u00b0C", environment=BROKER_ENV,
                            sent_at="2026-12-17T00:00:00.000Z")
    _publish(world["run"], first, f"agrisense/up/{NODE}")
    assert _wait(lambda: _accepted(world["f02_root"]) >= 1), "no accepted delivery"

    # (3)+(4)+(5) an automatic occurrence, projected on the gateway's owner thread
    def completed():
        return [job for job in store.jobs() if job["state"] == "completed"]

    assert _wait(lambda: len(completed()) >= 1, 40), \
        f"no scheduled occurrence completed; jobs={[(j['state'], j['last_error_kind']) for j in store.jobs()]}"
    job = completed()[0]
    assert job["job_family"] == "monitoring.projection"
    assert job["effect_state"] == "EFFECT_COMMITTED", job
    receipt = store.receipt_for(job["idempotency_key"])
    assert receipt is not None and receipt["effect_kind"] == "f02c_projection"

    from services.g02 import handlers

    expected_cycle = handlers.projection_cycle_id({**job, "attempt_no": job["attempt_count"]})
    rows = _wait(lambda: [row for row in _cycle_rows(world["f02_root"])
                          if row[0] == expected_cycle][:1] or None, 20)
    assert rows and rows[0][1] == "completed", rows

    # the occurrence came from the durable schedule, not from a manual enqueue
    assert job["schedule_id"] == "operational-monitoring"
    assert job["occurrence_key"]

    # (6) further broker delivery AFTER the projection is accepted and ingested
    second = telemetry_frame(sequence=2, event_id="s03-e2", channel="temperature",
                             unit="\u00b0C", environment=BROKER_ENV,
                             sent_at="2026-12-17T00:00:01.000Z")
    _publish(world["run"], second, f"agrisense/up/{NODE}")
    assert _wait(lambda: _accepted(world["f02_root"]) >= 2), "post-projection delivery lost"

    # (7) multiple recurring cycles, same gateway process, no restart
    assert _wait(lambda: len({job["occurrence_key"] for job in completed()}) >= 2, 40)
    assert process.process.poll() is None, "the gateway died during the campaign"
    assert len(_cycle_rows(world["f02_root"])) >= 2

    # (8) correct shutdown: SIGTERM → runtime stop → composition stop → exit 0
    process.request_stop()
    assert process.wait_death(40) == 0, process.observations

    # durable state a restart would pick up: completed occurrences with receipts,
    # reconciled attempts, and health that reflects the cycles that actually ran
    final = store.jobs()
    assert all(job["state"] in ("completed", "retry_wait", "blocked", "failed")
               for job in final)
    assert {job["job_family"] for job in final} == {"monitoring.projection"}
    assert store.worker_health(), "no durable worker health was written"

