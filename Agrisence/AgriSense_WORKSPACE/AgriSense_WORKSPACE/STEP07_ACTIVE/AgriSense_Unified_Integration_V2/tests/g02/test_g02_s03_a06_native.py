"""GC-G02 S03 / CP06 — A06 reclassification, and the native A06 suite as its own suite.

S02 qualified A06 through a campaign that opens the scheduler store. That is necessary and
not sufficient: a campaign can only observe the opens it drives, so an operation the product
opens *somewhere else* is invisible to it. Two such operations existed — the vent-store read
(``g02-scheduler-vent-read``, opening the F02 store) and the authority-binding read
(``g02-authority-binding-read``, opening the G01 authority store) — and both were bare string
literals that no census could have found.

CP06 therefore classifies every operation id explicitly, in three machine-checked classes:

* ``scheduler_store_reconciled`` — ``G02_PLAN``, 13 operations, exercised and reconciled by
  the native campaign;
* ``owner_store_delegated`` — ``G02_DELEGATED_PLAN``, 2 operations that open F02's and G01's
  stores. They are named, opened through the accepted owner opener, and *not* counted in this
  component's population, because the lane that owns a store reconciles its opens;
* everything else — a census failure.

The controls below are the ones that would fail if any of that slipped back.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

from services.g01 import a6_integration as A6
from services.g02 import store as g02_store

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(ROOT, "scripts", "g01", "g02_s03_a06_native.py")

#: The population S02 declared and Central accepted. Reclassification is additive: nothing
#: may be dropped from it, and every addition must be named here.
S02_POPULATION = (
    "g02-scheduler-install", "g02-scheduler-schedule", "g02-scheduler-enqueue",
    "g02-scheduler-claim", "g02-scheduler-complete", "g02-scheduler-heartbeat",
    "g02-scheduler-reconcile", "g02-scheduler-camera", "g02-scheduler-read",
    "g02-scheduler-materialize", "g02-scheduler-effect-probe",
)
S03_ADDITIONS = ("g02-scheduler-effect-guard", "g02-scheduler-handoff")


def test_the_native_suite_reconciles_and_classifies(tmp_path):
    allocation = tmp_path / "allocation"
    allocation.mkdir(mode=0o700)
    os.chmod(allocation, 0o700)
    report = tmp_path / "a06_s03_native.json"
    completed = subprocess.run(
        [sys.executable, "-B", SCRIPT, str(allocation), str(report)],
        capture_output=True, text=True, timeout=300,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
             "PYTHONPATH": os.pathsep.join(
                 (os.getcwd(), os.path.join(os.getcwd(), "tests")))},
    )
    assert completed.returncode == 0, (completed.stdout[-3000:], completed.stderr[-3000:])
    summary = json.loads(report.read_text(encoding="utf-8"))
    assert summary["verdict_ok"] is True
    reconciliation = summary["reconciliation"]
    assert reconciliation["verdict_ok"] is True
    facts = reconciliation["facts"]
    assert facts["expected_operations"] == facts["observed_operations"] == 13
    assert facts["observations"] == facts["roots"] == 17
    assert facts["failures"] == 0
    assert "handoff" in reconciliation["stages"]
    assert "effect-guard" in reconciliation["stages"]
    classification = summary["classification"]
    assert classification["ok"] is True
    assert classification["class_counts"] == {"scheduler_store_reconciled": 13,
                                             "owner_store_delegated": 2}
    assert classification["undeclared"] == []


def test_the_census_names_every_operation_and_finds_no_undeclared_id():
    census = A6.g02_operation_census()
    assert census["ok"] is True
    assert census["undeclared"] == []
    assert census["declared_but_unused"] == []
    assert census["delegated_but_unused"] == []
    # the constants and the plan are the same set, both ways
    assert set(g02_store.OPERATIONS) == set(A6.G02_PLAN)
    assert set(A6.G02_DELEGATED_PLAN) & set(g02_store.OPERATIONS) == set()
    # every declared operation names a real call site, in a file that exists
    for operation, sites in census["used"].items():
        assert sites, operation
        for site in sites:
            module, line = site.rsplit(":", 1)
            assert os.path.isfile(os.path.join(ROOT, "services", "g02", module)), site
            assert int(line) > 0


def test_an_undeclared_operation_id_is_a_census_failure():
    rogue = {"rogue.py": 'x = ledger.managed_connection(path,\n'
                         '    operation_id="g02-scheduler-rogue", isolation_level=None)\n'}
    census = A6.g02_operation_census(sources=rogue)
    assert census["undeclared"] == ["g02-scheduler-rogue"]
    assert census["ok"] is False
    # and a declared operation that stopped being used is a failure too
    unused = A6.g02_operation_census(sources={"empty.py": "pass\n"})
    assert unused["ok"] is False
    assert set(unused["declared_but_unused"]) == set(A6.G02_PLAN)


def test_the_delegated_reads_open_other_lanes_stores_through_the_owner_opener():
    assert g02_store.DELEGATED_OPERATIONS == {
        g02_store.OP_VENT_READ: "F02", g02_store.OP_BINDING_READ: "G01"}
    assert set(A6.G02_DELEGATED_PLAN) == set(g02_store.DELEGATED_OPERATIONS)
    for operation, (_role, owner) in A6.G02_DELEGATED_PLAN.items():
        assert g02_store.DELEGATED_OPERATIONS[operation] == owner
    for relative in ("services/g02/sensors.py", "services/g02/authz.py"):
        source = open(os.path.join(ROOT, relative), encoding="utf-8").read()
        assert "managed_connection(" in source     # the accepted owner opener
        assert "OP_VENT_READ" in source or "OP_BINDING_READ" in source


def test_the_reclassification_is_additive_over_the_accepted_s02_population():
    declared = set(A6.G02_PLAN)
    assert set(S02_POPULATION) <= declared
    assert set(S03_ADDITIONS) <= declared
    assert declared - set(S02_POPULATION) == set(S03_ADDITIONS)


def test_the_g02_populations_stay_disjoint_from_the_accepted_g01_ones():
    accepted = set(A6.PLAN) | set(A6.DEVICE_READ_PLAN) | set(A6.ORDERING_GUARD_PLAN)
    assert set(A6.G02_PLAN) & accepted == set()
    assert set(A6.G02_DELEGATED_PLAN) & accepted == set()


# --------------------------------------------------------------------------- #
# The enumeration question CP03 left open, decided here and proven here.
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="module")
def api(tmp_path_factory):
    from datetime import datetime, timezone

    root = tmp_path_factory.mktemp("g02-s03-a06-api")
    allocation = root / "allocation"
    allocation.mkdir(mode=0o700)
    os.chmod(allocation, 0o700)
    password = "g02-s03-a06-password"
    bootstrap = "g02-s03-a06-bootstrap-01"
    previous = {name: os.environ.get(name) for name in
                ("AGRISENCE_G01_DB", "AGRISENCE_G01_BOOTSTRAP_TOKEN", "AGRISENSE_G02_ROOT",
                 "AGRISENSE_G02_ENV", "AGRISENSE_DB_PATH")}
    os.environ["AGRISENCE_G01_DB"] = str(allocation / "authority.sqlite3")
    os.environ["AGRISENCE_G01_BOOTSTRAP_TOKEN"] = bootstrap
    os.environ["AGRISENSE_G02_ROOT"] = str(allocation)
    os.environ["AGRISENSE_G02_ENV"] = "broker"
    os.environ["AGRISENSE_DB_PATH"] = str(allocation / "agrisense_state.sqlite3")

    from services.g01 import api_scope
    from services.g02.store import SchedulerStore

    api_scope.reset_authority()
    authority = api_scope.authority()
    if not authority.membership_rows():
        authority.bootstrap_owner(username="a06-owner", password=password,
                                  authority_token=bootstrap)
    owner_token = authority.authenticate("a06-owner", password)
    owner = authority.resolve_session(owner_token)
    authority.enroll_user(owner, username="farm-b-operator", password=password,
                          farm="farm-b", plot="plot-9", role="OPERATOR")
    other_token = authority.authenticate("farm-b-operator", password)

    store = SchedulerStore(str(allocation), environment="broker")
    store.install(now=datetime.now(timezone.utc))

    from fastapi.testclient import TestClient

    from api.app import app

    client = TestClient(app)
    world = {"client": client, "store": store, "owner": owner,
             "owner_headers": {"Authorization": f"Bearer {owner_token}"},
             "other_headers": {"Authorization": f"Bearer {other_token}"}}
    yield world
    for name, value in previous.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value
    api_scope.reset_authority()


def test_a_foreign_schedule_is_indistinguishable_from_an_unknown_one(api):
    """CWE-639: the route must not answer "this id exists, but not for you"."""
    # the owner defines a schedule in *its* scope; the other tenant may not learn it exists
    created = api["client"].post(
        "/api/v1/g02/scheduler/schedules", headers=api["owner_headers"],
        json={"farm": "farm-a", "plot": "plot-1", "schedule_id": "foreign-1",
              "job_family": "soil.irrigation.advisory", "interval_s": 300.0,
              "mode": "advisory", "due_in_s": 0.0, "payload": {}})
    assert created.status_code == 200, created.text

    foreign = api["client"].post(
        "/api/v1/g02/scheduler/schedules/foreign-1/enabled",
        headers=api["other_headers"], json={"enabled": False})
    unknown = api["client"].post(
        "/api/v1/g02/scheduler/schedules/never-existed/enabled",
        headers=api["other_headers"], json={"enabled": False})
    assert foreign.status_code == unknown.status_code == 404, (foreign.text, unknown.text)
    assert foreign.json() == unknown.json() == {"detail": {"code": "G02_UNKNOWN_SCHEDULE"}}
    # the schedule was not touched by the refused call
    row = [item for item in api["store"].schedules() if item["schedule_id"] == "foreign-1"][0]
    assert row["enabled"] in (1, True)


def test_a_member_can_still_disable_its_own_schedule(api):
    """The non-enumerability fix must not break the legitimate path for a scoped member."""
    created = api["client"].post(
        "/api/v1/g02/scheduler/schedules", headers=api["owner_headers"],
        json={"farm": "farm-b", "plot": "plot-9", "schedule_id": "mine-1",
              "job_family": "soil.irrigation.advisory", "interval_s": 300.0,
              "mode": "advisory", "due_in_s": 0.0, "payload": {}})
    assert created.status_code == 200, created.text
    disabled = api["client"].post(
        "/api/v1/g02/scheduler/schedules/mine-1/enabled",
        headers=api["other_headers"], json={"enabled": False})
    assert disabled.status_code == 200, disabled.text
    assert disabled.json()["enabled"] is False
