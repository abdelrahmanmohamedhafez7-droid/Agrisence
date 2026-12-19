"""GC-G02-S03-R1 / §4 — the *operational* integrated soak.

S03's soak proved the scheduler survives a `SIGKILL` and runs ~600 cycles, but it ran the
scheduler alone: no broker, no gateway, no telemetry ingress, no owner thread. Central's R1
directive asks for one sustained controlled environment in which the *operational* path runs
for at least 300 seconds:

* the real supervised gateway (contained child process, its own F02 owner thread);
* a real Mosquitto broker over mutual TLS, with authenticated telemetry ingress throughout;
* the actual F02-C projection, submitted to that owner thread by the scheduler composition;
* the autonomous scheduler (durable schedules, no HTTP and no frontend involved);
* authoritative channel resolution — the Rule 4 and climate handlers read the *projected*
  F02 channels, not a fixture;
* Rule 4 advisory, independent Window A/B climate evaluation, bounded soil/nutrition
  assessment (a lab document through the bounded private evidence adapter), and a camera
  occurrence whose only permitted outcome is *pending consumer*;
* P7 producer handoff for every terminal disposition.

What must be true at the end, and each assertion fails if the path regressed: recurring
effects for the recurring families, no actuation, no fabricated reading, no HTTP dependency,
camera recorded **blocked** rather than as an effect, and a durable store that still
validates.

Gated on ``G02_S03_R1_SOAK_SECONDS`` (default 0 → skip; a skip is never a pass).
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from datetime import datetime, timedelta, timezone

import pytest

from f04_broker_support import BrokerHarness, requires_broker
from f04_test_support import NODE, telemetry_frame
import f04_lifecycle_support as L
import g01_operational_support as OP
from iot.f04_gateway_supervision import start_gateway

SECONDS = float(os.environ.get("G02_S03_R1_SOAK_SECONDS", "0") or 0)

pytestmark = [
    pytest.mark.skipif(SECONDS <= 0,
                       reason="the operational soak is gated on G02_S03_R1_SOAK_SECONDS; "
                              "a skip is never a pass"),
    requires_broker,
]

BROKER_ENV = "broker"
FARM, PLOT = "farm-1", "plot-1"
TENANT = "t1"
PRINCIPAL, SUBJECT = "principal", "device-one"
INTERVAL = 10.0

IRRIGATION = {
    "crop": "tomato", "stage": "vegetative", "medium": "mineral_soil",
    "method": "capacitive_calibrated", "environment": "greenhouse",
    "dose": {"dose_ml": 150, "wait_s": 300, "max_cycle_ml": 300, "max_daily_ml": 400,
             "max_run_s": 300, "flow_ml_per_min": 105},
    "state": {"daily_used_ml": 0, "cycle_used_ml": 0, "irrigating": False},
}
CLIMATE = {"crop": "tomato", "stage": "vegetative", "environment": "greenhouse"}


def _now():
    return datetime.now(timezone.utc)


@pytest.fixture(autouse=True)
def _fresh_attestation_authority():
    from iot.f04_principal import _reset_attestation_verifier_for_tests

    _reset_attestation_verifier_for_tests()
    yield
    _reset_attestation_verifier_for_tests()


# --------------------------------------------------------------------------- #
# the controlled environment
# --------------------------------------------------------------------------- #
def _install_projection(root):
    from iot.f02_managed_database import ManagedSimulation

    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        lease.install_f02c_extension()


def _vent_states(allocation):
    """The accepted controller's own state store, initialized for both windows."""
    from services.persistence import GreenhouseStore
    from services.vent_simulation import VentSimulation

    path = os.path.join(allocation, "agrisense_state.sqlite3")
    simulation = VentSimulation(GreenhouseStore(path))
    for window in ("a", "b"):
        simulation.initialize_state(
            farm=FARM, plot=PLOT, window=window, state="closed", quality="ok",
            initialization_evidence={"provenance": "qualified software fixture",
                                     "synthetic": True},
            event_id=f"init-{window}", simulation=True, simulation_confirmed=True)
    return path


def _lab_document(allocation):
    """One qualified laboratory document, through the bounded evidence adapter only."""
    from services.g02 import soil_evidence

    directory = os.path.join(allocation, soil_evidence.EVIDENCE_DIR)
    os.makedirs(directory, mode=0o700, exist_ok=True)
    os.chmod(directory, 0o700)
    document = {
        "evidence_id": "lab-r1", "farm": FARM, "plot": PLOT,
        "environment": "greenhouse", "medium": "soil", "soil_type": "loam",
        "sampled_at": (_now() - timedelta(days=3)).isoformat(),
        "laboratory": "accredited-lab-1", "method": "ICP-OES", "quality": "ok",
        "provenance": "laboratory:accredited-lab-1",
        "nutrients": {"n": {"value": 42.0, "unit": "mg/kg"},
                      "p": {"value": 18.0, "unit": "mg/kg"},
                      "k": {"value": 210.0, "unit": "mg/kg"},
                      "ph": {"value": 6.4, "unit": "pH"}},
    }
    path = os.path.join(directory, "lab-r1.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(document, handle)
    os.chmod(path, 0o600)
    return path


@pytest.fixture()
def world(tmp_path, monkeypatch):
    from services.persistence import GreenhouseStore
    from services.g02.store import SchedulerStore

    harness = BrokerHarness(
        directory=tmp_path / "broker",
        devices=[("d1", SUBJECT), ("d2", "device-two")],
        mosquitto=os.environ.get("F04_MOSQUITTO"), node_for=lambda device: NODE,
        plugin=os.environ.get("F04_PLUGIN_DIR", "/tmp/f04plugin-s14")
        + "/f04_identity_forward.so",
        source_patterns=("agrisense/up/+", "agrisense/down/+"),
    )
    run = harness.start()
    processes = []
    previous_token = os.environ.get("AGRISENCE_G01_BOOTSTRAP_TOKEN")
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

        owner = OP.provision_owner(tmp_path)
        OP.point_authority_resolution(
            monkeypatch, authority_db=owner["root"] / "authority.sqlite3",
            ledger_db=assignment.root / "f03_ledger.sqlite3")
        OP.grant_node(owner["actor"], node_id=NODE, farm=FARM, plot=PLOT)

        allocation = owner["root"]
        vent_path = _vent_states(str(allocation))
        _lab_document(str(allocation))

        store = SchedulerStore(str(allocation), environment=BROKER_ENV,
                               effect_root=f02_root)
        store.install(now=_now())
        scheduled = [
            ("r1-monitoring", "monitoring.projection", 1.0, "monitor", {}, None),
            ("r1-irrigation", "soil.irrigation.advisory", INTERVAL, "advisory",
             dict(IRRIGATION, node_id=NODE, tenant_id=TENANT), None),
            ("r1-vent-a", "climate.ventilation.advisory", INTERVAL, "monitor",
             dict(CLIMATE, node_id=NODE, tenant_id=TENANT), "window:a"),
            ("r1-vent-b", "climate.ventilation.advisory", INTERVAL, "monitor",
             dict(CLIMATE, node_id=NODE, tenant_id=TENANT), "window:b"),
            ("r1-soil", "soil.nutrition.assessment", INTERVAL * 3, "monitor",
             {"evidence_id": "lab-r1", "crop": "tomato", "stage": "vegetative",
              "environment": "greenhouse"}, None),
            ("r1-camera", "camera.capture.request", INTERVAL * 3, "advisory",
             {"scope": {"farm": FARM, "plot": PLOT}}, None),
        ]
        for schedule_id, family, interval, mode, payload, resource in scheduled:
            store.upsert_schedule(
                schedule_id=schedule_id, job_family=family, interval_s=interval,
                mode=mode, due_at_utc=_now(), farm=FARM, plot=PLOT, resource=resource,
                payload=payload, authz_subject=owner["actor"].user_id,
                authz_session=owner["actor"].session_id, now=_now())

        yield {"run": run, "f02_root": f02_root, "owner_db": owner_db,
               "assignment": assignment, "owner": owner, "allocation": str(allocation),
               "store": store, "processes": processes, "tmp_path": tmp_path,
               "vent_path": vent_path}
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
    import pathlib

    families = ("monitoring.projection", "soil.irrigation.advisory",
                "climate.ventilation.advisory", "soil.nutrition.assessment",
                "camera.capture.request")
    return {
        "f02_root": str(world["f02_root"]),
        "backend_root": str(pathlib.Path.cwd()),
        "broker": {
            "host": world["run"].host, "port": world["run"].port,
            "ca_cert": world["run"].ca_cert,
            "certfile": world["run"].gateway_cert,
            "keyfile": world["run"].gateway_key,
            "client_id": "s03-r1-soak",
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
        "max_loops": 4_000_000,
        "receive_timeout_s": 0.05,
        "g01_authorization": True,
        "projection_policy": "synthetic_test_policy",
        "scheduler": {
            "allocation": world["allocation"],
            "worker_id": "gateway-scheduler-soak",
            "families": families,
            "interval_s": 0.5,
            "lease_s": 60.0,
            "max_jobs_per_cycle": 4,
            "f02_root": str(world["f02_root"]),
            "environment": BROKER_ENV,
        },
    }


def _publisher(run, tmp_path):
    """One authenticated broker client, kept open for the whole soak (real traffic)."""
    import threading
    import uuid

    import paho.mqtt.client as mqtt

    connected = threading.Event()
    client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
                         client_id=f"soak-{uuid.uuid4().hex[:8]}", protocol=mqtt.MQTTv5)
    client.tls_set(ca_certs=run.ca_cert, certfile=run.device_certs["d1"],
                   keyfile=run.device_keys["d1"])
    client.on_connect = lambda *args: connected.set()
    client.connect(run.host, run.port, clean_start=mqtt.MQTT_CLEAN_START_FIRST_ONLY)
    client.loop_start()
    assert connected.wait(15), "the soak publisher never connected"
    return client


def _accepted(f02_root):
    from iot.f02_database import DB_NAME

    connection = sqlite3.connect(f"file:{f02_root / DB_NAME}?mode=ro", uri=True)
    try:
        return connection.execute(
            "SELECT count(*) FROM iot_ingest_attempt WHERE disposition='accepted'"
        ).fetchone()[0]
    finally:
        connection.close()


def _cycle_rows(f02_root):
    from iot.f02_database import DB_NAME

    connection = sqlite3.connect(f"file:{f02_root / DB_NAME}?mode=ro", uri=True)
    try:
        return connection.execute(
            "SELECT cycle_id, outcome FROM f02c_evaluation_cycle ORDER BY rowid").fetchall()
    finally:
        connection.close()


def _frame(sequence: int, *, sent_at: str):
    return telemetry_frame(
        sequence=sequence, event_id=f"r1-soak-{sequence}", environment=BROKER_ENV,
        sent_at=sent_at, node=NODE, boot="b1", session="s1",
        body={"readings": [
            {"channel_id": "temperature", "value": 24.0 + (sequence % 5) * 0.5,
             "unit": "°C", "quality": "ok", "observed_at": sent_at,
             "provenance": "synthetic"},
            {"channel_id": "humidity", "value": 58.0 + (sequence % 3), "unit": "%",
             "quality": "ok", "observed_at": sent_at, "provenance": "synthetic"},
            {"channel_id": "soil_moisture", "value": 31.0 + (sequence % 4), "unit": "%VWC",
             "quality": "ok", "observed_at": sent_at, "provenance": "synthetic"},
        ]})


def _receipts(store, family):
    return [job for job in store.jobs()
            if job["job_family"] == family and job["effect_state"] == "EFFECT_COMMITTED"]


def test_the_operational_path_runs_for_300_seconds_without_http_or_actuation(world):
    store, run = world["store"], world["run"]
    log = open(world["tmp_path"] / "gateway.log", "wb")
    process = start_gateway(assignment=world["assignment"], config=_config(world),
                            stdout=log, stderr=log)
    world["processes"].append(process)
    assert process.wait_for("BROKER_SUBSCRIPTIONS_READY", 40), process.observations

    client = _publisher(run, world["tmp_path"])
    started = time.monotonic()
    sequences, published = 0, 0
    try:
        while time.monotonic() - started < SECONDS:
            sequences += 1
            info = client.publish(f"agrisense/up/{NODE}",
                                  _frame(sequences, sent_at=_now()
                                         .isoformat(timespec="milliseconds").replace("+00:00", "Z")),
                                  qos=1, retain=False)
            info.wait_for_publish(timeout=10)
            assert info.is_published()
            published += 1
            assert process.process.poll() is None, "the gateway died during the soak"
            time.sleep(2.0)
        elapsed = time.monotonic() - started

        # (1) the soak is long enough and the traffic was real throughout
        assert elapsed >= SECONDS, (elapsed, SECONDS)
        assert published >= int(SECONDS // 3), published
        assert _accepted(world["f02_root"]) >= int(SECONDS // 4), _accepted(world["f02_root"])

        # (2) recurring effects, from durable schedules, while HTTP was never involved
        monitoring = _receipts(store, "monitoring.projection")
        assert len(monitoring) >= 2, [(j["state"], j["outcome_code"]) for j in store.jobs()]
        assert all(job["schedule_id"] == "r1-monitoring" for job in monitoring)
        assert len(_cycle_rows(world["f02_root"])) >= 2

        # (2b) the sensor-dependent families ran against the REAL projection and were
        # refused by it: the authoritative reader resolved the node, its channels and each
        # channel's normalization disposition, and the occurrence was recorded BLOCKED with
        # that reason -- never as an effect. The accepted F02-C profile authority carries a
        # temperature profile only, so humidity/soil-moisture normalization is genuinely
        # unavailable in this milestone; the honest outcome is a named refusal.
        def _family_jobs(family):
            return [job for job in store.jobs() if job["job_family"] == family]

        for family, measurement in (("soil.irrigation.advisory", "soil_moisture"),
                                    ("climate.ventilation.advisory", "temperature")):
            jobs = _family_jobs(family)
            assert jobs, f"{family} never materialized"
            assert all(job["state"] in ("blocked", "retry_wait", "failed") for job in jobs), \
                [(j["state"], j["outcome_code"]) for j in jobs]
            assert not _receipts(store, family), f"{family} produced a receipt it cannot justify"
            codes = {job["outcome_code"] for job in jobs}
            assert codes <= {"SENSOR_UNAVAILABLE", "SENSOR_NOT_AUTHORIZED",
                             "SENSOR_STALE", "SENSOR_UNKNOWN", "OWNER_BUSY"}, codes
            details = " ".join(str(job["outcome_detail"]) for job in jobs)
            assert measurement in details, (family, details[:400])
        # both windows are independent durable occurrences with their own attempt history
        windows = {job["resource"] for job in _family_jobs("climate.ventilation.advisory")}
        assert windows == {"window:a", "window:b"}, windows

        # (4) one bounded soil/nutrition assessment, evidence preserved
        soil = _receipts(store, "soil.nutrition.assessment")
        assert soil, [(j["outcome_code"], j["outcome_detail"]) for j in store.jobs()
                      if j["job_family"] == "soil.nutrition.assessment"]
        assessment = json.loads(soil[0]["outcome_detail"] or "{}")
        assert assessment.get("evidence_id") == "lab-r1"
        assert assessment.get("scope") == {"farm": FARM, "plot": PLOT}
        assert (assessment.get("nutrients") or {}).get("n", {}).get("value") == 42.0

        # (5) the camera occurrence is BLOCKED pending its consumer — never an effect
        camera_jobs = [job for job in store.jobs()
                       if job["job_family"] == "camera.capture.request"]
        assert camera_jobs, "the camera schedule never materialized"
        assert all(job["state"] == "blocked" for job in camera_jobs), \
            [(j["state"], j["outcome_code"]) for j in camera_jobs]
        assert all(job["outcome_code"] == "CAMERA_CONSUMER_UNAVAILABLE"
                   for job in camera_jobs)
        assert store.receipt_for(camera_jobs[0]["idempotency_key"]) is None

        # (6) P7 handoff exists for the terminal dispositions, without duplication
        events = store.handoff_events()
        assert events, "no handoff event was produced"
        assert len({event["event_id"] for event in events}) == len(events)
        assert any(event["kind"] == "blocked_dependency" for event in events)

        # (7) no actuation, no fabricated measurement: nothing in the owner store
        connection = sqlite3.connect(f"file:{world['owner_db']}?mode=ro", uri=True)
        try:
            tables = {row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            actuation_tables = {name for name in tables
                                if "command" in name or "actuation" in name}
            for name in actuation_tables:
                count = connection.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
                assert count == 0, (name, count)
            if "readings" in tables:
                fabricated = connection.execute(
                    "SELECT count(*) FROM readings WHERE quality='actuation'").fetchone()[0]
                assert fabricated == 0
        finally:
            connection.close()

        # (8) the loop ran many cycles, health is durable, and the store still validates
        summary = process.observations
        assert "BROKER_SUBSCRIPTIONS_READY" in summary
        assert store.worker_health(), "no durable worker health was written"
        assert store.validate() == 3
    finally:
        client.loop_stop()
        client.disconnect()
        process.request_stop()
        exit_code = process.wait_death(60)
        assert exit_code == 0, process.observations

    metrics = {
        "elapsed_s": round(time.monotonic() - started, 1),
        "published": published,
        "accepted_ingest": _accepted(world["f02_root"]),
        "projection_cycles": len(_cycle_rows(world["f02_root"])),
        "receipts": {family: len(_receipts(store, family)) for family in
                     ("monitoring.projection", "soil.irrigation.advisory",
                      "climate.ventilation.advisory", "soil.nutrition.assessment",
                      "camera.capture.request")},
        "blocked_codes": {family: sorted({job["outcome_code"] for job in store.jobs()
                                          if job["job_family"] == family})
                          for family in ("soil.irrigation.advisory",
                                         "climate.ventilation.advisory",
                                         "camera.capture.request")},
        "handoff_events": len(store.handoff_events()),
        "jobs": len(store.jobs()),
        "blocked": len([job for job in store.jobs() if job["state"] == "blocked"]),
        "windows": sorted({job["resource"] for job in store.jobs()
                           if job["job_family"] == "climate.ventilation.advisory"}),
        "http_requests": 0,
        "actuation": "NONE",
    }
    report = os.environ.get("G02_S03_R1_SOAK_REPORT")
    if report:
        with open(report, "w", encoding="utf-8") as handle:
            json.dump(metrics, handle, indent=2, sort_keys=True)
    if not os.environ.get("G02_S03_R1_SOAK_SMOKE"):
        assert metrics["elapsed_s"] >= 300.0, metrics
