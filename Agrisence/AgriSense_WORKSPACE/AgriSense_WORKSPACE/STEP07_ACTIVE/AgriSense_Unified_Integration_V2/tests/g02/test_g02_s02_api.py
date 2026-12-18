"""GC-G02 S02 / CP06 — the scoped, versioned scheduler interface.

Driven through the real FastAPI application with a real login and a real authority store:
no injected principals. What is proven here is *scope*, not just authentication — a
member of one farm never sees or edits another farm's schedules, a revoked session stops
working, and a schedule can only ever be bound to the caller's own grant.

The interface is also proven not to be a prerequisite: the last control runs a worker
cycle in a fresh process that never imports the API.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PASSWORD = "g02-api-owner-password"
BOOTSTRAP = "g02-api-bootstrap-token-01"


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    root = tmp_path_factory.mktemp("g02-api")
    allocation = root / "allocation"
    allocation.mkdir(mode=0o700)

    previous = {name: os.environ.get(name) for name in
                ("AGRISENCE_G01_DB", "AGRISENCE_G01_BOOTSTRAP_TOKEN", "AGRISENSE_G02_ROOT",
                 "AGRISENSE_DB_PATH")}
    os.environ["AGRISENCE_G01_DB"] = str(allocation / "authority.sqlite3")
    os.environ["AGRISENCE_G01_BOOTSTRAP_TOKEN"] = BOOTSTRAP
    os.environ["AGRISENSE_G02_ROOT"] = str(allocation)
    os.environ["AGRISENSE_DB_PATH"] = str(allocation / "agrisense_state.sqlite3")

    from services.g01 import api_scope
    from services.g02.store import SchedulerStore

    api_scope.reset_authority()
    authority = api_scope.authority()
    if not authority.membership_rows():
        authority.bootstrap_owner(username="api-owner", password=PASSWORD,
                                  authority_token=BOOTSTRAP)
    owner_token = authority.authenticate("api-owner", PASSWORD)
    owner = authority.resolve_session(owner_token)
    # a second, farm-scoped principal and its own real session
    authority.enroll_user(owner, username="api-operator", password=PASSWORD,
                          farm="farm-b", plot="plot-9", role="OPERATOR")
    operator_token = authority.authenticate("api-operator", PASSWORD)
    operator = authority.resolve_session(operator_token)

    store = SchedulerStore(str(allocation), environment="broker")
    store.install(now=datetime.now(timezone.utc))

    from fastapi.testclient import TestClient
    from api.app import app

    client = TestClient(app)
    yield {"client": client, "authority": authority, "store": store,
           "allocation": str(allocation), "owner": owner, "operator": operator,
           "owner_token": owner_token, "operator_token": operator_token,
           "owner_headers": {"Authorization": f"Bearer {owner_token}"},
           "operator_headers": {"Authorization": f"Bearer {operator_token}"}}

    for name, value in previous.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value
    api_scope.reset_authority()


def _schedule(world, *, farm="farm-a", plot="plot-1", schedule_id="sched-1",
              headers=None, **extra):
    body = {"farm": farm, "plot": plot, "schedule_id": schedule_id,
            "job_family": "soil.irrigation.advisory", "interval_s": 300.0,
            "mode": "advisory", "due_in_s": 0.0, "payload": {}}
    body.update(extra)
    return world["client"].post("/api/v1/g02/scheduler/schedules",
                                headers=headers or world["owner_headers"], json=body)


def test_the_interface_requires_a_verified_session(world):
    assert world["client"].get("/api/v1/g02/scheduler/status").status_code in (401, 403)
    assert _schedule(world, headers={"Authorization": "Bearer not-a-session"}
                     ).status_code in (401, 403)


def test_a_schedule_is_bound_to_the_authenticated_callers_grant(world):
    response = _schedule(world)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["contract"] == "g02-scheduler-http/1"
    assert body["grant_subject"] == world["owner"].user_id
    row = [r for r in world["store"].schedules() if r["schedule_id"] == "sched-1"][0]
    assert row["farm"] == "farm-a" and row["enabled"] is True
    # the recorded grant is the *session* of the caller, not a body field
    job = world["store"].materialize_due(now=datetime.now(timezone.utc))
    assert job["materialized"]
    materialized = world["store"].job(job["materialized"][0]["job_id"])
    assert materialized["subject"] == world["owner"].user_id


def test_status_is_scope_filtered_not_merely_authenticated(world):
    _schedule(world, farm="farm-a", plot="plot-1", schedule_id="owner-only")
    _schedule(world, farm="farm-b", plot="plot-9", schedule_id="operator-own",
              headers=world["operator_headers"])
    seen_by_operator = world["client"].get("/api/v1/g02/scheduler/status",
                                          headers=world["operator_headers"])
    assert seen_by_operator.status_code == 200
    ids = {row["schedule_id"] for row in seen_by_operator.json()["schedules"]}
    assert "operator-own" in ids
    assert "owner-only" not in ids          # cross-tenant invisibility

    seen_by_owner = world["client"].get("/api/v1/g02/scheduler/status",
                                       headers=world["owner_headers"]).json()
    owner_ids = {row["schedule_id"] for row in seen_by_owner["schedules"]}
    assert {"owner-only", "operator-own"} <= owner_ids   # global owner sees both


def test_a_farm_scoped_principal_cannot_create_work_in_another_farm(world):
    response = _schedule(world, farm="farm-a", plot="plot-1", schedule_id="cross-tenant",
                         headers=world["operator_headers"])
    assert response.status_code == 403, response.text
    assert world["store"].schedules()
    assert not [r for r in world["store"].schedules()
                if r["schedule_id"] == "cross-tenant"]


def test_disabling_a_schedule_stops_materialization_without_deleting_accepted_work(world):
    _schedule(world, schedule_id="toggle", farm="farm-a", plot="plot-1")
    world["store"].materialize_due(now=datetime.now(timezone.utc))
    disabled = world["client"].post("/api/v1/g02/scheduler/schedules/toggle/enabled",
                                    headers=world["owner_headers"], json={"enabled": False})
    assert disabled.status_code == 200, disabled.text
    before = [job for job in world["store"].jobs()
              if (job.get("schedule_id") or "") == "toggle"]
    assert before                                        # accepted work still exists
    world["store"].materialize_due(now=datetime.now(timezone.utc))
    after = [job for job in world["store"].jobs()
             if (job.get("schedule_id") or "") == "toggle"]
    assert len(after) == len(before)                     # nothing new materialized
    enabled = world["client"].post("/api/v1/g02/scheduler/schedules/toggle/enabled",
                                   headers=world["owner_headers"], json={"enabled": True})
    assert enabled.status_code == 200
    assert world["client"].post("/api/v1/g02/scheduler/schedules/nope/enabled",
                                headers=world["owner_headers"],
                                json={"enabled": True}).status_code == 404


def test_a_revoked_session_cannot_use_the_interface(world):
    token = world["authority"].authenticate("api-owner", PASSWORD)
    actor = world["authority"].resolve_session(token)
    headers = {"Authorization": f"Bearer {token}"}
    assert world["client"].get("/api/v1/g02/scheduler/status",
                               headers=headers).status_code == 200
    world["authority"].revoke_session(actor, actor.session_id)
    assert world["client"].get("/api/v1/g02/scheduler/status",
                               headers=headers).status_code in (401, 403)


def test_the_interface_is_not_a_prerequisite_for_execution(world):
    """A worker cycle runs in a process that never imports the API or FastAPI."""
    store = world["store"]
    store.set_schedule_enabled("toggle", enabled=True)
    # a definition that is due right now, so the cycle has something to materialize
    _schedule(world, schedule_id="api-free", farm="farm-a", plot="plot-1")
    script = (
        "import json, os, sys\n"
        "from datetime import datetime, timezone\n"
        "from services.g02.runtime import Worker, WorkerConfig\n"
        "from services.g02.store import SchedulerStore\n"
        "bad = [name for name in ('api.app', 'api.unified_workflow', 'fastapi')\n"
        "       if name in sys.modules]\n"
        "assert bad == [], bad\n"
        "store = SchedulerStore(os.environ['AGRISENSE_G02_ROOT'], environment='broker')\n"
        "worker = Worker(WorkerConfig(root=store.root, environment='broker',\n"
        "                             worker_id='api-free-worker',\n"
        "                             max_jobs_per_cycle=1), store=store)\n"
        "summary = worker.run_once()\n"
        "print(json.dumps({'claimed': summary['claimed'],\n"
        "                  'materialized': summary['materialized'],\n"
        "                  'api_loaded': bad}))\n"
    )
    completed = subprocess.run([sys.executable, "-B", "-c", script], cwd=ROOT,
                               capture_output=True, text=True, timeout=300,
                               env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
                                    "AGRISENSE_G02_ROOT": world["allocation"],
                                    "PYTHONPATH": os.pathsep.join(
                                        [ROOT, os.environ.get("PYTHONPATH", "")])})
    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout.strip().splitlines()[-1])
    assert payload["api_loaded"] == []
    assert payload["materialized"] >= 1 and payload["claimed"] >= 1

    # and the grant used is the one recorded by the API, not something the worker chose
    jobs = [job for job in store.jobs() if job["subject"] == world["owner"].user_id]
    assert jobs
