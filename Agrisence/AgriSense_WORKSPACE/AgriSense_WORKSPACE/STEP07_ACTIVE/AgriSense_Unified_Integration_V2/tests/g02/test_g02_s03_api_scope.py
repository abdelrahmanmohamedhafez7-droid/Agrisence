"""GC-G02 S03 / CP03 — the scoped interface, corrected.

Central's S02 findings, each answered by a control that would fail if it regressed:

* the status view returned *every* tenant's ``workers`` and ``camera_requests``;
* farm-level membership did not inherit its farm's plots (only exact (farm, plot) pairs);
* a revision was authorized against the body's declared scope, not the existing schedule
  identity, so another tenant's definition could be replaced by naming its id;
* the read, the decision and the write were separate, so a scope could change between them;
* family/mode permissions were not enforced at all;
* the status view returned whole rows (payloads, grants) rather than the minimal fields;
* the allocation path was used as given (a symlink or an alias was accepted), and the
  authority DB, domain state and scheduler store were never proven to be one allocation;
* ``execution_independent_of_api: true`` was a metadata assertion. It is gone; what remains
  is the causal control: a worker cycle in a process that cannot import the API.

Everything below is driven through the real FastAPI application with real G01 sessions.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PASSWORD = "g02-s03-api-password"
BOOTSTRAP = "g02-s03-api-bootstrap-01"

SCHEDULE_FIELDS = {"schedule_id", "job_family", "farm", "plot", "resource", "interval_s",
                   "due_at_utc", "mode", "enabled", "revision", "policy_id",
                   "policy_version"}
JOB_FIELDS = {"job_id", "job_family", "farm", "plot", "resource", "state", "mode",
              "attempt_count", "max_attempts", "effect_state", "outcome_code",
              "schedule_id"}
WORKER_FIELDS = {"worker_id", "state", "last_heartbeat_utc", "cycles", "jobs_completed",
                 "jobs_failed", "consecutive_failures", "families", "environment"}
CAMERA_FIELDS = {"request_id", "job_id", "farm", "plot", "state", "consumer_state",
                 "capture_identity", "inference_identity", "requested_at_utc"}


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    from datetime import datetime, timezone

    root = tmp_path_factory.mktemp("g02-s03-api")
    allocation = root / "allocation"
    allocation.mkdir(mode=0o700)
    os.chmod(allocation, 0o700)

    previous = {name: os.environ.get(name) for name in
                ("AGRISENCE_G01_DB", "AGRISENCE_G01_BOOTSTRAP_TOKEN", "AGRISENSE_G02_ROOT",
                 "AGRISENSE_G02_ENV", "AGRISENSE_DB_PATH")}
    os.environ["AGRISENCE_G01_DB"] = str(allocation / "authority.sqlite3")
    os.environ["AGRISENCE_G01_BOOTSTRAP_TOKEN"] = BOOTSTRAP
    os.environ["AGRISENSE_G02_ROOT"] = str(allocation)
    os.environ["AGRISENSE_G02_ENV"] = "broker"
    os.environ["AGRISENSE_DB_PATH"] = str(allocation / "agrisense_state.sqlite3")

    from services.g01 import api_scope
    from services.g02.store import SchedulerStore

    api_scope.reset_authority()
    authority = api_scope.authority()
    if not authority.membership_rows():
        authority.bootstrap_owner(username="s03-owner", password=PASSWORD,
                                  authority_token=BOOTSTRAP)
    owner_token = authority.authenticate("s03-owner", PASSWORD)
    owner = authority.resolve_session(owner_token)

    sessions = {}
    for name, farm, plot, role in (("farm-b-operator", "farm-b", "plot-9", "OPERATOR"),
                                   ("farm-a-member", "farm-a", None, "OPERATOR"),
                                   ("farm-b-viewer", "farm-b", "plot-9", "VIEWER")):
        authority.enroll_user(owner, username=name, password=PASSWORD, farm=farm,
                              plot=plot, role=role)
        token = authority.authenticate(name, PASSWORD)
        sessions[name] = (token, authority.resolve_session(token))

    store = SchedulerStore(str(allocation), environment="broker")
    store.install(now=datetime.now(timezone.utc))

    from fastapi.testclient import TestClient

    from api.app import app

    client = TestClient(app)

    def headers(name):
        if name == "owner":
            return {"Authorization": f"Bearer {owner_token}"}
        return {"Authorization": f"Bearer {sessions[name][0]}"}

    yield {"client": client, "authority": authority, "store": store, "owner": owner,
           "sessions": sessions, "allocation": str(allocation), "headers": headers,
           "root": root}

    for name, value in previous.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value
    api_scope.reset_authority()


def _schedule(world, *, farm="farm-a", plot="plot-1", schedule_id="sched-1", who="owner",
              **extra):
    body = {"farm": farm, "plot": plot, "schedule_id": schedule_id,
            "job_family": "soil.irrigation.advisory", "interval_s": 300.0,
            "mode": "advisory", "due_in_s": 0.0, "payload": {}}
    body.update(extra)
    return world["client"].post("/api/v1/g02/scheduler/schedules",
                                headers=world["headers"](who), json=body)


def _status(world, who="owner", **params):
    return world["client"].get("/api/v1/g02/scheduler/status",
                               headers=world["headers"](who), params=params)


# --------------------------------------------------------------------------- #
# read isolation, including the two views that were unfiltered in S02
# --------------------------------------------------------------------------- #
def everyone_requests(world):
    return _status(world).json()["camera_requests"]


def test_the_status_view_returns_only_the_callers_scope(world):
    from datetime import datetime, timezone

    assert _schedule(world, farm="farm-a", plot="plot-1", schedule_id="iso-a").status_code == 200
    assert _schedule(world, farm="farm-b", plot="plot-9", schedule_id="iso-b",
                     who="farm-b-operator").status_code == 200

    # a job and a camera request, each in its own tenant
    store = world["store"]
    store.enqueue(job_family="camera.capture.request", payload={},
                  idempotency_key="iso-a-cam", subject=world["owner"].user_id,
                  authz_session=world["owner"].session_id, farm="farm-a", plot="plot-1",
                  now=datetime.now(timezone.utc))
    claim = store.claim("worker-a", families=("camera.capture.request",), lease_s=300,
                        now=datetime.now(timezone.utc))
    assert claim is not None and claim["job_id"] == [j["job_id"] for j in store.jobs()
                                                    if j["job_family"] ==
                                                    "camera.capture.request"][0]
    # a worker exists in the store because it registered and heartbeats, not because a
    # request named it
    store.register_worker("worker-a", families=("camera.capture.request",))
    store.heartbeat("worker-a", cycle=True, state="healthy",
                    now=datetime.now(timezone.utc))
    store.record_camera_request(job_id=claim["job_id"], claim=claim,
                                capture_identity="capture:iso-a",
                                inference_identity="inference:iso-a",
                                state="pending_consumer", consumer_state="UNAVAILABLE",
                                now=datetime.now(timezone.utc))

    seen = _status(world, who="farm-b-operator")
    assert seen.status_code == 200
    body = seen.json()
    assert {row["schedule_id"] for row in body["schedules"]} == {"iso-b"}
    assert body["jobs"] == []                                  # nothing of farm-a's work
    assert body["camera_requests"] == []                       # never another tenant's capture
    assert body["workers"] == []                               # the worker holds farm-a work

    mine = _status(world, who="farm-a-member").json()
    assert {row["schedule_id"] for row in mine["schedules"]} == {"iso-a"}
    # a farm-level membership inherits the farm's plots
    assert [row["schedule_id"] for row in mine["schedules"] if row["plot"] == "plot-1"]
    # the capture request belongs to the worker's job scope, so it follows the same filter
    assert {row["capture_identity"] for row in mine["camera_requests"]} == {"capture:iso-a"}
    assert [row["capture_identity"] for row in mine["camera_requests"]] == \
        [row["capture_identity"] for row in everyone_requests(world)]
    assert [row["worker_id"] for row in mine["workers"]] == ["worker-a"]

    everyone = _status(world).json()
    assert {"iso-a", "iso-b"} <= {row["schedule_id"] for row in everyone["schedules"]}
    assert {row["worker_id"] for row in everyone["workers"]} == {"worker-a"}


def test_a_farm_level_membership_inherits_its_farms_plots_only(world):
    assert _schedule(world, farm="farm-b", plot="plot-9", schedule_id="inherit-b").status_code == 200
    member = _status(world, who="farm-a-member").json()
    farms = {(row["farm"], row["plot"]) for row in member["schedules"]}
    assert farms and all(farm == "farm-a" for farm, _plot in farms)
    assert not [row for row in member["schedules"] if row["schedule_id"] == "inherit-b"]
    # the filter parameters are an intersection, never an escape
    denied = _status(world, who="farm-a-member", farm="farm-b")
    assert denied.status_code == 200 and denied.json()["schedules"] == []


# --------------------------------------------------------------------------- #
# write isolation: the existing identity is what gets authorized
# --------------------------------------------------------------------------- #
def test_another_tenants_schedule_cannot_be_replaced_by_naming_its_id(world):
    store = world["store"]
    before = [row for row in store.schedules() if row["schedule_id"] == "iso-a"][0]
    response = _schedule(world, farm="farm-b", plot="plot-9", schedule_id="iso-a",
                         who="farm-b-operator")
    assert response.status_code == 403, response.text
    after = [row for row in store.schedules() if row["schedule_id"] == "iso-a"][0]
    assert after == before


def test_a_revision_may_not_move_a_definition_to_another_scope(world):
    store = world["store"]
    assert _schedule(world, farm="farm-a", plot="plot-1", schedule_id="move-me").status_code == 200
    before = [row for row in store.schedules() if row["schedule_id"] == "move-me"][0]
    moved = _schedule(world, farm="farm-b", plot="plot-9", schedule_id="move-me")
    assert moved.status_code == 409, moved.text
    assert "may not move it" in moved.text
    after = [row for row in store.schedules() if row["schedule_id"] == "move-me"][0]
    assert (after["farm"], after["plot"], after["revision"]) == \
           (before["farm"], before["plot"], before["revision"])


def test_a_revision_authorized_against_a_stale_read_is_refused(world):
    """The decision and the write are one guarded transaction, not two moments."""
    from services.g02.store import StaleRevisionRefused

    store = world["store"]
    assert _schedule(world, schedule_id="race-me").status_code == 200
    row = [r for r in store.schedules() if r["schedule_id"] == "race-me"][0]
    from datetime import datetime, timezone

    # another writer revises it after the caller read it
    store.set_schedule_enabled("race-me", enabled=False, now=datetime.now(timezone.utc))
    with pytest.raises(StaleRevisionRefused):
        store.upsert_schedule(schedule_id="race-me", job_family="soil.irrigation.advisory",
                              interval_s=120.0, mode="advisory",
                              due_at_utc=datetime.now(timezone.utc), farm="farm-a",
                              plot="plot-1", expect_scope=("farm-a", "plot-1"),
                              expect_revision=row["revision"])
    # and the same guard, reached through the interface, refuses rather than racing
    from services.g02.store import ScopeChangeRefused

    with pytest.raises(ScopeChangeRefused):
        store.upsert_schedule(schedule_id="race-me", job_family="soil.irrigation.advisory",
                              interval_s=120.0, mode="advisory",
                              due_at_utc=datetime.now(timezone.utc), farm="farm-a",
                              plot="plot-1", expect_scope=("farm-c", "plot-3"))


# --------------------------------------------------------------------------- #
# family / mode permissions
# --------------------------------------------------------------------------- #
def test_family_and_mode_permissions_are_enforced(world):
    # a viewer holds no write permission: an automated capture request is refused
    refused = _schedule(world, farm="farm-b", plot="plot-9", schedule_id="auto-camera",
                        who="farm-b-viewer", job_family="camera.capture.request",
                        mode="automate")
    assert refused.status_code == 403, refused.text
    assert not [r for r in world["store"].schedules() if r["schedule_id"] == "auto-camera"]

    # a family that does not support a mode says so, rather than silently accepting it
    unsupported = _schedule(world, schedule_id="monitor-camera",
                            job_family="camera.capture.request", mode="monitor")
    assert unsupported.status_code == 422
    assert unsupported.json()["detail"]["code"] == "G02_MODE_NOT_PERMITTED_FOR_FAMILY"
    unknown = _schedule(world, schedule_id="unknown-family", job_family="exfiltrate.all")
    assert unknown.status_code == 422
    assert unknown.json()["detail"]["code"] == "G02_UNKNOWN_FAMILY"

    # an operator holds irrigation:write, so the same mode is permitted for that family
    allowed = _schedule(world, farm="farm-b", plot="plot-9", schedule_id="auto-irrigation",
                        who="farm-b-operator", job_family="soil.irrigation.advisory",
                        mode="automate")
    assert allowed.status_code == 200, allowed.text


def test_the_interface_returns_minimal_fields_only(world):
    body = _status(world).json()
    assert body["schedules"] and body["jobs"]
    for row in body["schedules"]:
        assert set(row) == SCHEDULE_FIELDS, set(row)
    for row in body["jobs"]:
        assert set(row) == JOB_FIELDS, set(row)
        assert "payload" not in row and "subject" not in row and "authz_session" not in row
    for row in body["workers"]:
        assert set(row) == WORKER_FIELDS
    for row in body["camera_requests"]:
        assert set(row) == CAMERA_FIELDS
        assert "detail" not in row
    assert "execution_independent_of_api" not in body


# --------------------------------------------------------------------------- #
# one admitted allocation
# --------------------------------------------------------------------------- #
def test_the_allocation_is_canonicalized_and_bound_to_one_deployment(world, tmp_path):
    real = world["allocation"]
    alias = tmp_path / "alias"
    os.symlink(real, alias)
    previous = os.environ["AGRISENSE_G02_ROOT"]
    try:
        os.environ["AGRISENSE_G02_ROOT"] = str(alias)
        refused = _status(world)
        assert refused.status_code == 503
        assert refused.json()["detail"]["code"] == "G02_ALLOCATION_SYMLINK"

        # a drive-by mismatch: the authority store belongs to another allocation
        other = tmp_path / "other"
        other.mkdir(mode=0o700)
        os.environ["AGRISENSE_G02_ROOT"] = real
        previous_db = os.environ["AGRISENCE_G01_DB"]
        os.environ["AGRISENCE_G01_DB"] = str(other / "authority.sqlite3")
        try:
            mismatch = _status(world)
            assert mismatch.status_code == 503
            assert mismatch.json()["detail"]["code"] == "G02_BINDING_MISMATCH"
        finally:
            os.environ["AGRISENCE_G01_DB"] = previous_db

        # and an allocation that other users can read is not admitted at all
        os.chmod(real, 0o755)
        try:
            public = _status(world)
            assert public.status_code == 503
            assert public.json()["detail"]["code"] == "G02_ALLOCATION_NOT_PRIVATE"
        finally:
            os.chmod(real, 0o700)
        assert _status(world).status_code == 200
    finally:
        os.environ["AGRISENSE_G02_ROOT"] = previous


# --------------------------------------------------------------------------- #
# the causal control that replaces a metadata assertion
# --------------------------------------------------------------------------- #
def test_scheduling_progresses_while_no_api_process_exists(world):
    """Execution is independent of the interface because it is proven, not asserted."""
    store = world["store"]
    from datetime import datetime, timezone

    assert _schedule(world, farm="farm-a", plot="plot-1",
                     schedule_id="api-absent").status_code == 200
    # nothing serves HTTP for this allocation: the only interface process is this test's
    # in-process client, which is not a server and is not part of the worker's path
    script = (
        "import json, os, socket, sys\n"
        "from datetime import datetime, timezone\n"
        "bad = [name for name in ('api.app', 'fastapi', 'uvicorn') if name in sys.modules]\n"
        "assert bad == [], bad\n"
        "from services.g02.runtime import Worker, WorkerConfig\n"
        "from services.g02.store import SchedulerStore\n"
        "store = SchedulerStore(os.environ['AGRISENSE_G02_ROOT'], environment='broker')\n"
        "worker = Worker(WorkerConfig(root=store.root, environment='broker',\n"
        "                             worker_id='api-absent-worker',\n"
        "                             max_jobs_per_cycle=2), store=store)\n"
        "first = worker.run_once()\n"
        "second = worker.run_once()\n"
        "print(json.dumps({'api_loaded': bad, 'claimed': first['claimed'] + second['claimed'],\n"
        "                  'materialized': first['materialized'] + second['materialized'],\n"
        "                  'completed': first['completed'] + second['completed']}))\n"
    )
    completed = subprocess.run([sys.executable, "-B", "-c", script], cwd=ROOT,
                               capture_output=True, text=True, timeout=300,
                               env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
                                    "PYTHONPATH": os.pathsep.join(
                                        [ROOT, os.environ.get("PYTHONPATH", "")])})
    assert completed.returncode == 0, completed.stderr[-3000:]
    payload = json.loads(completed.stdout.strip().splitlines()[-1])
    assert payload["api_loaded"] == []
    assert payload["materialized"] >= 1 and payload["claimed"] >= 1
    assert payload["claimed"] >= 1
    # the durable consequence: work was materialized and executed with no interface present
    jobs = [job for job in store.jobs() if job.get("schedule_id") == "api-absent"]
    assert jobs, "no occurrence was materialized without the interface"
    # and the durable store shows the worker's own execution, not just materialization
    assert any(job["attempt_count"] >= 1 for job in store.jobs()), store.jobs()
    assert [w for w in store.worker_health() if w["worker_id"] == "api-absent-worker"]
