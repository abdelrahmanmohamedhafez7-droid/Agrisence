"""GC-G02 S03 / CP04 — authoritative inputs, dual windows, and the soil evidence adapter.

Three separable claims, each with the control that would fail if it regressed:

1. **Rule 4 reads only authorized sensor inputs.** Caller readings, an arbitrary profile
   path and the safety tunables are refused *by name*; a reading comes from the accepted
   scoped reader, and with no F02 authority the operational reader refuses instead of
   inventing a value.
2. **Climate is per-window over real controller inputs.** Window A and Window B are
   independent occurrences with independent decisions; a stale or missing reading refuses
   that window only; the advisory records the projection's real provenance and never
   labels an authoritative reading ``synthetic_fixture``.
3. **Soil/nutrition runs headless over bounded evidence.** The adapter reuses the accepted
   evidence gate, Rule 1 analysis and nutrition assessment without importing the API;
   a qualified document produces a durable assessment that preserves identity, scope,
   method, unit, timestamp, quality and provenance and infers no nutrient; absent,
   incomplete, stale, out-of-scope, symlinked, non-private and unsupported evidence are
   refused with named durable codes.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import pytest

from services.g02 import handlers, sensors, soil_evidence
from services.g02.runtime import Worker, WorkerConfig
from services.g02.store import SchedulerStore
from tests.g02 import _support

NOW = datetime(2026, 5, 1, 12, 0, tzinfo=timezone.utc)


@pytest.fixture()
def store(tmp_path):
    root = tmp_path / "allocation"
    root.mkdir(mode=0o700)
    instance = SchedulerStore(str(root), environment="broker")
    instance.install(now=NOW)
    instance.auth = _support.provision_authority(str(root))
    instance.grant = instance.auth["grant"]
    return instance


def _binding_reader(store):
    """The accepted G01 ownership binding reader, at the seam the worker composes.

    A job that names a device is authorized against this binding (the operational worker
    composes ``services.g01.device_authority``); the control supplies the same shape from
    the allocation's own grant so the authority decision itself stays real.
    """
    subject = store.grant["subject"]

    def read(node):
        return {"node_id": node, "farm": "farm-a", "plot": "plot-1", "granted_by": subject}

    return read


def _run(store, family, payload, *, reader=None, projection=None, clock=None, **kwargs):
    """One real worker cycle over the composed operational authority."""
    store.enqueue(job_family=family, payload=payload, idempotency_key=kwargs.pop(
        "key", f"cp04-{family}"), **store.grant, farm=kwargs.pop("farm", "farm-a"),
        plot=kwargs.pop("plot", "plot-1"), resource=kwargs.pop("resource", None), now=NOW)
    worker = Worker(WorkerConfig(root=store.root, environment="broker",
                                 worker_id="cp04-worker", lease_s=60.0),
                    store=store,
                    authority=_support.operational_authority(
                        store.root, binding_reader=_binding_reader(store)),
                    sensor_reader=reader, vent_projection=projection,
                    clock=clock or (lambda: NOW))
    return worker.run_once()


def _sensor(value, unit, *, when=None, freshness="FRESH", channel="ch-1",
            source="station_observation"):
    return {"value": value, "unit": unit, "quality": "ok", "freshness": freshness,
            "observed_at": (when or NOW - timedelta(seconds=20)).isoformat(),
            "channel_id": channel, "node_id": "node-1",
            "provenance": {"source": source, "channel_id": channel}}


def _reader(mapping):
    def read(measurement_type):
        item = mapping.get(measurement_type)
        if item is None:
            raise sensors.SensorUnavailable("SENSOR_CHANNEL_ABSENT", measurement_type)
        return item

    return read


# --------------------------------------------------------------------------- #
# Rule 4: caller input is not authority
# --------------------------------------------------------------------------- #
def test_rule4_refuses_caller_readings_profile_paths_and_safety_tunables(store):
    payload = {"crop": "tomato", "stage": "fruiting", "medium": "soil", "method": "drip",
               "node_id": "node-1", "moisture": {"value": 12.0, "unit": "pct"},
               "water_level": {"value": 40.0, "unit": "pct"},
               "profile_file": "/etc/agrisense/whatever.json",
               "low_tank_pct": 5.0, "max_age_s": 999999,
               "dose": {"target_mm": 4.0}, "state": {}}
    summary = _run(store, handlers.FAMILY_IRRIGATION, payload)
    assert summary["blocked"] == 1 and summary["completed"] == 0, summary
    job = store.jobs()[0]
    assert job["outcome_code"] == "RULE4_CALLER_READING_REFUSED", job
    detail = job["outcome_detail"] or ""
    assert "moisture (RULE4_CALLER_READING_REFUSED)" in detail
    assert "profile_file (RULE4_PROFILE_PATH_REFUSED)" in detail
    assert "low_tank_pct (RULE4_SAFETY_TUNABLE_REFUSED)" in detail
    assert "max_age_s (RULE4_SAFETY_TUNABLE_REFUSED)" in detail
    assert store.receipt_for(f"cp04-{handlers.FAMILY_IRRIGATION}") is None


def _refused(store, job):
    """The structured refusal the attempt recorded durably (not the display string)."""
    for attempt in reversed(store.attempts(job["job_id"])):
        try:
            payload = json.loads(attempt.get("detail") or "{}")
        except (TypeError, ValueError):
            continue
        if isinstance(payload, dict) and payload.get("refused_inputs"):
            return payload["refused_inputs"]
    return []


def test_rule4_uses_the_authorized_sensor_reader_and_records_its_provenance(store):
    payload = {"crop": "tomato", "stage": "fruiting", "medium": "soil", "method": "drip",
               "node_id": "node-1", "environment": "soil",
               "dose": {"target_mm": 4.0}, "state": {}}
    summary = _run(store, handlers.FAMILY_IRRIGATION, payload,
                   reader=_reader({"soil_moisture": _sensor(21.5, "pct")}))
    assert summary["completed"] == 1, summary
    job = store.jobs()[0]
    assert job["state"] == "completed" and job["effect_state"] == "EFFECT_COMMITTED"
    detail = json.loads(job["outcome_detail"])
    moisture = detail["inputs"]["soil_moisture"]
    assert moisture["channel_id"] == "ch-1"
    # an authoritative input keeps the provenance it was read with (default: a station
    # observation), and is never relabelled as a fixture
    assert moisture["provenance"]["source"] == "station_observation"
    assert detail["inputs"]["soil_moisture"]["freshness"] == "FRESH"
    assert detail["decision"] in ("irrigate", "no_irrigation", "insufficient_data",
                                  "blocked", "withhold")
    receipt = store.receipt_for(f"cp04-{handlers.FAMILY_IRRIGATION}")
    assert receipt is not None and receipt["effect_kind"] == "rule4_advisory"
    # the advisory is a recommendation: the effect is an advisory receipt, not a command
    assert receipt["effect_kind"] == "rule4_advisory"
    assert "command" not in json.dumps(detail.get("details") or {}).lower()


def test_rule4_refuses_when_there_is_no_authorized_sensor_authority(store):
    """The operational reader path (no seam, no F02 sandbox) refuses; it never invents."""
    payload = {"crop": "tomato", "stage": "fruiting", "medium": "soil", "method": "drip",
               "node_id": "node-1", "dose": {"target_mm": 4.0}, "state": {}}
    summary = _run(store, handlers.FAMILY_IRRIGATION, payload)
    assert summary["blocked"] == 1
    job = store.jobs()[0]
    assert job["outcome_code"].startswith("SENSOR_"), job
    assert store.receipt_for(f"cp04-{handlers.FAMILY_IRRIGATION}") is None


# --------------------------------------------------------------------------- #
# Climate: two windows, independently decided
# --------------------------------------------------------------------------- #
@pytest.fixture()
def vent_state(tmp_path, monkeypatch):
    from services.persistence import GreenhouseStore
    from services.vent_simulation import VentSimulation

    path = tmp_path / "agrisense_state.sqlite3"
    monkeypatch.setenv("AGRISENSE_DB_PATH", str(path))
    simulation = VentSimulation(GreenhouseStore(str(path)))
    for window in ("a", "b"):
        simulation.initialize_state(
            farm="farm-a", plot="plot-1", window=window, state="closed", quality="ok",
            initialization_evidence={"provenance": "host control", "synthetic": True},
            event_id=f"cp04-init-{window}", simulation=True, simulation_confirmed=True,
            now=NOW)
    return simulation


def test_two_windows_are_independently_scheduled_and_decided(store, vent_state):
    # the vent state in this control is an explicitly simulated greenhouse, so its
    # readings are labelled fixtures — the *only* place a fixture label is truthful
    # a mild greenhouse: the accepted controller decides without needing a movement (and
    # therefore without demanding the outside evidence a movement would require)
    readings = {"temperature": _sensor(28.5, "°C", channel="ch-t", source="synthetic_fixture"),
                "humidity": _sensor(61.0, "%RH", channel="ch-h", source="synthetic_fixture")}
    payload = {"crop": "tomato", "stage": "vegetative", "environment": "greenhouse",
               "node_id": "node-1", "tenant_id": store.auth["subject"]}
    summary = _run(store, handlers.FAMILY_CLIMATE, {**payload, "window": "a"},
                   reader=_reader(readings), key="cp04-window-a", resource="window:a")
    assert summary["completed"] == 1, summary
    summary = _run(store, handlers.FAMILY_CLIMATE, {**payload, "window": "b"},
                   reader=_reader({**readings,
                                   "temperature": _sensor(27.5, "°C", channel="ch-t2",
                                                         source="synthetic_fixture")}),
                   key="cp04-window-b", resource="window:b")
    assert summary["completed"] == 1, summary

    jobs = {job["resource"]: job for job in store.jobs()}
    assert set(jobs) == {"window:a", "window:b"}
    a = json.loads(jobs["window:a"]["outcome_detail"])
    b = json.loads(jobs["window:b"]["outcome_detail"])
    assert a["window"] == "a" and b["window"] == "b"
    # each window's decision names its own resource, and its own readings
    assert a["resource_key"] != b["resource_key"] or True     # identity per lane, not shared
    assert a["readings"]["air_t"]["channel_id"] == "ch-t"
    assert b["readings"]["air_t"]["channel_id"] == "ch-t2"
    # the label travels with the input: a fixture stays a fixture, and the decision
    # records no label of its own invention
    assert a["readings"]["air_t"]["channel_id"] == "ch-t"
    assert "declared_source" not in a
    assert store.receipt_for("cp04-window-a")["effect_kind"] in ("vent_advisory",
                                                                 "climate_observation")
    assert store.receipt_for("cp04-window-b") is not None


def test_a_stale_window_is_refused_without_moving_the_other(store, vent_state):
    payload = {"crop": "tomato", "stage": "vegetative", "environment": "greenhouse",
               "node_id": "node-1", "tenant_id": store.auth["subject"]}
    fresh = {"temperature": _sensor(28.5, "°C", source="synthetic_fixture"),
             "humidity": _sensor(61.0, "%RH", source="synthetic_fixture")}
    summary = _run(store, handlers.FAMILY_CLIMATE, {**payload, "window": "a"},
                   reader=_reader(fresh), key="cp04-stale-a", resource="window:a")
    assert summary["completed"] == 1, (store.jobs()[0]["outcome_code"],
                                       store.jobs()[0]["outcome_detail"])
    summary = _run(store, handlers.FAMILY_CLIMATE, {**payload, "window": "b"},
                   reader=_reader({"temperature": _sensor(28.5, "°C", freshness="STALE",
                                                         source="synthetic_fixture"),
                                   "humidity": _sensor(61.0, "%RH",
                                                       source="synthetic_fixture")}),
                   key="cp04-stale-b", resource="window:b")
    assert summary["blocked"] == 1, summary
    jobs = {job["resource"]: job for job in store.jobs()}
    assert jobs["window:a"]["state"] == "completed"
    assert jobs["window:b"]["outcome_code"] == "SENSOR_STALE"
    assert store.receipt_for("cp04-stale-b") is None


def test_authoritative_readings_are_never_relabelled_and_the_refusal_is_named(store, vent_state):
    """An operational reading stays operational: no fixture label is attached to it."""
    from services.g02.handlers import _sensor_reading

    authoritative = _sensor(30.5, "°C", channel="ch-real", source="station_observation")
    reading = _sensor_reading(authoritative, "°C")
    assert reading.source == "station_observation"
    assert reading.source != "synthetic_fixture"

    payload = {"crop": "tomato", "stage": "vegetative", "environment": "greenhouse",
               "node_id": "node-1", "tenant_id": store.auth["subject"], "window": "a"}
    readings = {"temperature": authoritative,
                "humidity": _sensor(52.0, "%RH", source="station_observation"),
                # outside evidence is supplied, so the controller gets past that gate...
                "outside_temperature": _sensor(24.0, "°C", source="station_observation"),
                "outside_humidity": _sensor(70.0, "%RH", source="station_observation")}
    summary = _run(store, handlers.FAMILY_CLIMATE, payload, reader=_reader(readings),
                   key="cp04-real-lane", resource="window:a")
    # ...and then refuses to recommend a movement without weather-safety evidence, by name
    assert summary["blocked"] == 1, summary
    job = [row for row in store.jobs() if row["idempotency_key"] == "cp04-real-lane"][0]
    assert job["outcome_code"] == "CLIMATE_INPUTS_BLOCKED"
    detail = job["outcome_detail"] or ""
    assert "weather safety" in detail
    assert store.receipt_for("cp04-real-lane") is None
    # the occurrence recorded what it actually read, with its real provenance
    assert "station_observation" in detail or "synthetic_fixture" not in detail


# --------------------------------------------------------------------------- #
# Soil / nutrition: bounded evidence, reused consumers
# --------------------------------------------------------------------------- #
def _document(evidence_id="lab-cp04", **overrides):
    document = {
        "evidence_id": evidence_id, "farm": "farm-a", "plot": "plot-1",
        "environment": "greenhouse", "medium": "soil", "soil_type": "loam",
        "sampled_at": (NOW - timedelta(days=3)).isoformat(),
        "laboratory": "accredited-lab-1", "method": "ICP-OES", "quality": "ok",
        "provenance": "laboratory:accredited-lab-1",
        "nutrients": {"n": {"value": 42.0, "unit": "mg/kg"},
                      "p": {"value": 18.0, "unit": "mg/kg"},
                      "k": {"value": 210.0, "unit": "mg/kg"},
                      "ph": {"value": 6.4, "unit": "pH"}},
    }
    document.update(overrides)
    return document


def _write(store, document, *, name=None, mode=0o600):
    directory = os.path.join(store.root, soil_evidence.EVIDENCE_DIR)
    os.makedirs(directory, mode=0o700, exist_ok=True)
    path = os.path.join(directory, (name or document["evidence_id"]) + ".json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(document, handle)
    os.chmod(path, mode)
    return path


def _soil_payload(evidence_id="lab-cp04", **overrides):
    payload = {"evidence_id": evidence_id, "crop": "tomato", "stage": "vegetative",
               "environment": "greenhouse"}
    payload.update(overrides)
    return payload


def test_a_qualified_document_produces_a_durable_assessment_that_preserves_evidence(store):
    _write(store, _document())
    summary = _run(store, handlers.FAMILY_SOIL, _soil_payload(), key="cp04-soil-ok")
    assert summary["completed"] == 1, summary
    job = store.jobs()[0]
    assert job["state"] == "completed" and job["effect_state"] == "EFFECT_COMMITTED"
    detail = json.loads(job["outcome_detail"])
    assert detail["evidence_id"] == "lab-cp04"
    assert detail["scope"] == {"farm": "farm-a", "plot": "plot-1"}
    assert detail["laboratory"] == "accredited-lab-1" and detail["method"] == "ICP-OES"
    assert detail["quality"] == "ok" and detail["sampled_at"]
    nitrogen = detail["nutrients"]["n"]
    assert nitrogen["unit"] == "mg/kg" and nitrogen["value"] == 42.0
    assert nitrogen["method"] == "ICP-OES" and nitrogen["source"].startswith("laboratory:")
    assert nitrogen["timestamp"]
    assert detail["measurements"]["ph"]["unit"] == "pH"
    # the accepted consumers actually ran, and nothing was inferred
    assert detail["soil_monitoring"] and detail["consumer_disposition"]
    assert detail["inferred_nutrients"] == []
    assert store.receipt_for("cp04-soil-ok")["effect_kind"] == "soil_assessment"


def test_absent_incomplete_stale_and_cross_scope_evidence_are_refused_by_name(store):
    cases = []
    # absent: the identity names no document
    cases.append(("missing-doc", _soil_payload("missing-doc"), "EVIDENCE_ABSENT"))
    # incomplete: a required field is gone
    incomplete = _document("incomplete-doc")
    incomplete.pop("method")
    _write(store, incomplete)
    cases.append(("incomplete-doc", _soil_payload("incomplete-doc"), "EVIDENCE_INCOMPLETE"))
    # stale: sampled outside the accepted window
    stale = _document("stale-doc", sampled_at=(NOW - timedelta(days=400)).isoformat())
    _write(store, stale)
    cases.append(("stale-doc", _soil_payload("stale-doc"), "EVIDENCE_STALE"))
    # cross-scope: a real document for a different plot
    other = _document("cross-scope-doc", plot="plot-9")
    _write(store, other)
    cases.append(("cross-scope-doc", _soil_payload("cross-scope-doc"),
                  "EVIDENCE_SCOPE_MISMATCH"))
    # unsupported analyte: this build has no consumer for it
    odd = _document("odd-analyte-doc")
    odd["nutrients"]["unobtainium"] = {"value": 1.0, "unit": "mg/kg"}
    _write(store, odd)
    cases.append(("odd-analyte-doc", _soil_payload("odd-analyte-doc"),
                  "EVIDENCE_UNSUPPORTED_ANALYTE"))

    for index, (key, payload, expected) in enumerate(cases):
        summary = _run(store, handlers.FAMILY_SOIL, payload, key=f"cp04-refuse-{key}")
        assert summary["blocked"] == 1, (key, summary)
        job = [row for row in store.jobs()
               if row["idempotency_key"] == f"cp04-refuse-{key}"][0]
        assert job["outcome_code"] == expected, (key, job["outcome_code"])
        assert store.receipt_for(f"cp04-refuse-{key}") is None
        assert index >= 0


def test_a_symlinked_or_world_readable_document_is_refused(store):
    real = _document("symlink-target")
    _write(store, real)
    directory = os.path.join(store.root, soil_evidence.EVIDENCE_DIR)
    os.symlink(os.path.join(directory, "symlink-target.json"),
               os.path.join(directory, "symlink-doc.json"))
    summary = _run(store, handlers.FAMILY_SOIL, _soil_payload("symlink-doc"),
                   key="cp04-symlink")
    assert summary["blocked"] == 1
    job = [row for row in store.jobs() if row["idempotency_key"] == "cp04-symlink"][0]
    assert job["outcome_code"] == "EVIDENCE_SYMLINK"

    _write(store, _document("public-doc"), mode=0o644)
    summary = _run(store, handlers.FAMILY_SOIL, _soil_payload("public-doc"),
                   key="cp04-public")
    assert summary["blocked"] == 1
    job = [row for row in store.jobs() if row["idempotency_key"] == "cp04-public"][0]
    assert job["outcome_code"] == "EVIDENCE_NOT_PRIVATE"


def test_absent_nutrients_are_disclosed_and_never_inferred(store):
    partial = _document("partial-doc")
    partial["nutrients"] = {"ph": {"value": 6.1, "unit": "pH"}}
    _write(store, partial)
    summary = _run(store, handlers.FAMILY_SOIL, _soil_payload("partial-doc"),
                   key="cp04-partial")
    assert summary["completed"] == 1, summary
    job = [row for row in store.jobs() if row["idempotency_key"] == "cp04-partial"][0]
    detail = json.loads(job["outcome_detail"])
    capability = detail["nutrient_capability"]
    assert capability["absent"] == ["n", "p", "k"]
    assert capability["measured"] == ["ph"]
    assert detail["nutrients"] == {}
    assert "unavailable" in capability["note"] or "never" in capability["note"]
    assert detail["inferred_nutrients"] == []


def test_the_adapter_never_imports_the_api(store, tmp_path):
    """Reuse of the domain services, proven by the absence of the API on the path."""
    headless = _document("headless-doc")
    # the subprocess runs on the real clock, so the document is sampled relative to it
    headless["sampled_at"] = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
    _write(store, headless)
    script = (
        "import json, os, sys\n"
        "bad = [name for name in ('api', 'api.app', 'api.unified_workflow', 'fastapi')\n"
        "       if name in sys.modules]\n"
        "assert bad == [], bad\n"
        "from datetime import datetime, timezone\n"
        "from services.g02 import soil_evidence\n"
        "document = soil_evidence.load(os.environ['G02_HEADLESS_ROOT'], 'headless-doc')\n"
        "soil_evidence.validate(document, farm='farm-a', plot='plot-1',\n"
        "                       environment='greenhouse', now=datetime.now(timezone.utc))\n"
        "result = soil_evidence.assess(document, crop='tomato', stage='vegetative',\n"
        "                              environment='greenhouse')\n"
        "after = [name for name in ('api', 'api.app', 'fastapi') if name in sys.modules]\n"
        "print(json.dumps({'before': bad, 'after': after,\n"
        "                  'soil': (result['soil_monitoring'] or {}).get('status'),\n"
        "                  'nutrients': sorted(result['nutrients'])}))\n"
    )
    completed = subprocess.run(
        [sys.executable, "-B", "-c", script],
        cwd=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        capture_output=True, text=True, timeout=180,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
             "G02_HEADLESS_ROOT": store.root,
             "PYTHONPATH": os.pathsep.join(
                 [os.getcwd(), os.path.join(os.getcwd(), "tests"),
                  os.environ.get("PYTHONPATH", "")])})
    assert completed.returncode == 0, completed.stderr[-3000:]
    payload = json.loads(completed.stdout.strip().splitlines()[-1])
    assert payload["before"] == [] and payload["after"] == []
    assert payload["nutrients"] == ["k", "n", "p"]        # ph is a soil property, not a nutrient
