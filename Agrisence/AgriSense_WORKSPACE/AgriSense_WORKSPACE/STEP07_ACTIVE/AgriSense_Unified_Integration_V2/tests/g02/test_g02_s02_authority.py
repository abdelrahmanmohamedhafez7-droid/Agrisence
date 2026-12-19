"""GC-G02 S02 / CP03 — operational authorization, fail-closed, at the effect boundary.

Central's S01 finding was a real fail-open path: the standalone entry built
``Worker(config, store=store)`` with no operational binding or scope readers, and scoped
jobs were then permitted. These controls exercise the *composed* authority — a real G01
authority store in the allocation, a real session, real memberships and real device
bindings — and never a stub that only proves the test reader was called.

Every control asserts the absence of a protected effect, not just the presence of a
refusal code: a refusal that still wrote the advisory would be worthless.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone

import pytest

from services.g02 import handlers
from services.g02.authz import AUTHORITY_DB, OperationalAuthority, authorize
from services.g02.runtime import Worker, WorkerConfig
from services.g02.store import SchedulerStore
from tests.g02 import _support

NOW = datetime(2026, 5, 1, 12, 0, tzinfo=timezone.utc)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

#: GC-G02 S03 / CP04: no caller reading. The values arrive through the reader seam.
IRRIGATION = {
    "crop": "tomato", "stage": "fruiting", "medium": "soil", "method": "drip",
    "dose": {"target_mm": 4.0}, "state": {},
}


@pytest.fixture()
def allocation(tmp_path):
    root = tmp_path / "allocation"
    root.mkdir(mode=0o700)
    return str(root)


@pytest.fixture()
def store(allocation):
    instance = SchedulerStore(allocation, environment="broker")
    instance.install(now=NOW)
    return instance


def _worker(store, **kwargs):
    # GC-G02 S03 / CP04: readings arrive through the accepted reader seam, never the payload
    kwargs.setdefault("sensor_reader", _support.sensor_reader(now=NOW))
    return Worker(WorkerConfig(root=store.root, environment="broker", worker_id="auth-worker"),
                  store=store, clock=lambda: NOW,
                  authority=_support.operational_authority(store.root), **kwargs)


def _no_effect(store) -> bool:
    return all(store.receipt_for(key) is None for key in
               ("irr-1", "cam-1", "cam-dev", "mon-1"))


# --------------------------------------------------------------------------- #
# the composition itself
# --------------------------------------------------------------------------- #
def test_a_missing_authority_store_refuses_protected_work_instead_of_allowing_it(store):
    """No readers used to mean "allowed". Now it means "refused", with the reason."""
    store.enqueue(job_family="soil.irrigation.advisory", payload=IRRIGATION,
                  idempotency_key="irr-1", subject="usr-x", authz_session="ses-x",
                  farm="f1", plot="p1", now=NOW)
    summary = _worker(store).run_once()
    assert summary["completed"] == 0 and summary["blocked"] == 1
    job = store.jobs()[0]
    assert job["state"] == "blocked"
    assert job["outcome_code"] == "AUTHORITY_CONFIGURATION_MISSING"
    assert _no_effect(store)
    assert _worker(store).authority_status()["configured"] is False


def test_the_same_job_runs_once_the_allocation_has_accepted_authority(store):
    auth = _support.provision_authority(store.root)
    store.enqueue(job_family="soil.irrigation.advisory", payload=IRRIGATION,
                  idempotency_key="irr-1", **auth["grant"], farm="f1", plot="p1", now=NOW)
    summary = _worker(store).run_once()
    assert summary["completed"] == 1, summary
    receipt = store.receipt_for("irr-1")
    assert receipt["effect_kind"] == "rule4_advisory"
    detail = receipt["detail"]
    assert detail["authorization"]["permission"] == "irrigation:read"
    assert detail["authorization"]["dimensions"] == {
        "configuration": "present", "grant": "recorded", "session": "valid",
        "membership": "held", "scope": "authorized"}
    assert detail["authorization"]["identity"]["digest"]


def test_a_job_without_a_recorded_grant_never_acquires_one_at_execution(store):
    _support.provision_authority(store.root)
    store.enqueue(job_family="soil.irrigation.advisory", payload=IRRIGATION,
                  idempotency_key="irr-1", farm="f1", plot="p1", now=NOW)
    _worker(store).run_once()
    job = store.jobs()[0]
    assert job["outcome_code"] == "AUTHORITY_NOT_RECORDED"
    assert _no_effect(store)


def test_an_unconfigured_worker_is_refused_even_with_a_well_formed_grant(store):
    auth = _support.provision_authority(store.root)
    decision = authorize({"job_family": "soil.irrigation.advisory", "farm": "f1",
                          "plot": "p1", "mode": "advisory", **auth["grant"]})
    assert decision.allowed is False
    assert decision.code == "AUTHORITY_CONFIGURATION_MISSING"


# --------------------------------------------------------------------------- #
# scope: a payload label is a claim, never authority
# --------------------------------------------------------------------------- #
def test_a_spoofed_payload_scope_is_refused_not_honoured(store):
    auth = _support.provision_authority(store.root)
    payload = dict(IRRIGATION, farm="farm-b", plot="plot-9")
    store.enqueue(job_family="soil.irrigation.advisory", payload=payload,
                  idempotency_key="irr-1", **auth["grant"], farm="f1", plot="p1", now=NOW)
    _worker(store).run_once()
    job = store.jobs()[0]
    assert job["outcome_code"] == "PAYLOAD_SCOPE_CONFLICT"
    assert _no_effect(store)


def test_a_cross_tenant_job_is_refused_by_membership_not_by_label(store):
    owner = _support.provision_authority(store.root)
    outsider = _support.add_operator(owner, farm="farm-b")
    store.enqueue(job_family="soil.irrigation.advisory", payload=IRRIGATION,
                  idempotency_key="irr-1", **outsider["grant"], farm="farm-a",
                  plot="plot-1", now=NOW)
    _worker(store).run_once()
    job = store.jobs()[0]
    assert job["state"] == "blocked"
    assert job["outcome_code"] in ("MEMBERSHIP_NOT_HELD", "AUTHORITY_DENIED")
    assert _no_effect(store)


# --------------------------------------------------------------------------- #
# revocation: after claim, and after authorization before the effect
# --------------------------------------------------------------------------- #
def test_a_session_revoked_after_the_claim_is_refused_at_execution(store):
    auth = _support.provision_authority(store.root)
    claim = store.enqueue(job_family="soil.irrigation.advisory", payload=IRRIGATION,
                          idempotency_key="irr-1", **auth["grant"], farm="f1",
                          plot="p1", now=NOW)
    assert claim["state"] == "created"
    auth["authority"].revoke_session(auth["actor"], auth["session"])
    _worker(store).run_once()
    job = store.jobs()[0]
    assert job["outcome_code"] == "REVOKED_BEFORE_EXECUTION"
    assert _no_effect(store)


def test_a_revocation_between_authorization_and_the_effect_stops_the_effect(store, monkeypatch):
    """The check-to-use window is closed at the boundary, not only at the start."""
    auth = _support.provision_authority(store.root)
    store.enqueue(job_family="soil.irrigation.advisory", payload=IRRIGATION,
                  idempotency_key="irr-1", **auth["grant"], farm="f1", plot="p1", now=NOW)
    from services.g02.store import iso

    def revokes_then_effect(job, context):
        assert context.authorization.allowed is True          # authorized at the start
        auth["authority"].revoke_session(auth["actor"], auth["session"])
        handlers._effect_gate(context)()                       # boundary re-derives
        return handlers.HandlerOutcome(                        # never reached
            "effect", "SHOULD_NOT_HAPPEN", effect_kind="rule4_advisory",
            detail_json={"at": iso(context.now)})

    monkeypatch.setitem(handlers.HANDLERS, "soil.irrigation.advisory",
                        revokes_then_effect)
    summary = _worker(store).run_once()
    assert summary["blocked"] == 1 and summary["completed"] == 0
    assert store.jobs()[0]["outcome_code"] == "REVOKED_BEFORE_EXECUTION"
    assert _no_effect(store)


def test_a_grant_replaced_by_a_weaker_role_is_refused(store):
    auth = _support.provision_authority(store.root)
    store.enqueue(job_family="camera.capture.request", payload={"scope": {}},
                  idempotency_key="cam-1", **auth["grant"], farm="f1", plot="p1", now=NOW)
    membership = [row for row in auth["authority"].membership_rows()
                  if row["user_id"] == auth["subject"]][0]
    auth["authority"].change_membership_role(auth["actor"], membership["membership_id"],
                                            role="OPERATOR")
    _worker(store).run_once()
    job = store.jobs()[0]
    assert job["outcome_code"] in ("AUTHORITY_DENIED", "MEMBERSHIP_NOT_HELD")
    assert store.receipt_for("cam-1") is None


# --------------------------------------------------------------------------- #
# device binding: a claim proven against live state, and re-proven later
# --------------------------------------------------------------------------- #
def test_a_device_claim_is_checked_against_the_live_binding_record(store):
    auth = _support.provision_authority(store.root)
    store.enqueue(job_family="camera.capture.request",
                  payload={"node_id": "node-unbound", "scope": {}},
                  idempotency_key="cam-dev", **auth["grant"], farm="f1", plot="p1", now=NOW)
    _worker(store).run_once()
    assert store.jobs()[0]["outcome_code"] == "DEVICE_NOT_BOUND"
    assert store.receipt_for("cam-dev") is None


def test_a_live_binding_that_disappears_before_the_effect_blocks_the_effect(store, monkeypatch):
    auth = _support.provision_authority(store.root)
    state = {"bound": True}
    binding_reader = lambda node: {"farm": "f1", "plot": "p1"} if state["bound"] else None  # noqa: E731
    store.enqueue(job_family="camera.capture.request",
                  payload={"node_id": "node-1", "scope": {}},
                  idempotency_key="cam-dev", **auth["grant"], farm="f1", plot="p1", now=NOW)

    def unbinds_then_effect(job, context):
        state["bound"] = False
        handlers._effect_gate(context)()
        return handlers.HandlerOutcome("effect", "SHOULD_NOT_HAPPEN")

    monkeypatch.setitem(handlers.HANDLERS, "camera.capture.request", unbinds_then_effect)
    worker = Worker(WorkerConfig(root=store.root, environment="broker",
                                 worker_id="auth-worker"), store=store, clock=lambda: NOW,
                    binding_reader=binding_reader,
                    authority=_support.operational_authority(store.root,
                                                             binding_reader=binding_reader))
    worker.run_once()
    assert store.jobs()[0]["outcome_code"] == "DEVICE_NOT_BOUND"
    assert store.receipt_for("cam-dev") is None


def test_authorized_work_after_a_refusal_is_unaffected(store):
    auth = _support.provision_authority(store.root)
    store.enqueue(job_family="soil.irrigation.advisory", payload=IRRIGATION,
                  idempotency_key="irr-1", farm="f1", plot="p1", now=NOW)   # no grant
    store.enqueue(job_family="soil.irrigation.advisory", payload=IRRIGATION,
                  idempotency_key="irr-2", **auth["grant"], farm="f1", plot="p1", now=NOW)
    summary = _worker(store).run_once()
    assert summary["blocked"] == 1 and summary["completed"] == 1


# --------------------------------------------------------------------------- #
# the standalone entry composes the same authority (Central's named fail-open)
# --------------------------------------------------------------------------- #
def _cli(argv, allocation):
    return subprocess.run([sys.executable, "-B", "-m", "services.g02", "--root", allocation,
                           "--environment", "broker", *argv], cwd=ROOT, capture_output=True,
                          text=True, timeout=180,
                          env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
                               "PYTHONPATH": os.pathsep.join(
                                   [ROOT, os.environ.get("PYTHONPATH", "")])})


def test_the_cli_refuses_protected_jobs_when_no_authority_is_configured(allocation):
    installed = _cli(["--install"], allocation)
    assert installed.returncode == 0, installed.stderr
    status = json.loads(_cli(["--status"], allocation).stdout)["G02_STATUS"]
    assert status["authority"]["configured"] is False
    assert not os.path.exists(os.path.join(allocation, AUTHORITY_DB))

    store = SchedulerStore(allocation, environment="broker")
    store.enqueue(job_family="soil.irrigation.advisory", payload=IRRIGATION,
                  idempotency_key="irr-1", subject="usr-x", authz_session="ses-x",
                  farm="f1", plot="p1", now=NOW)
    cycle = json.loads(_cli(["--once", "--worker-id", "cli-auth"], allocation).stdout)
    assert cycle["G02_CYCLE"]["blocked"] == 1 and cycle["G02_CYCLE"]["completed"] == 0
    assert store.jobs()[0]["outcome_code"] == "AUTHORITY_CONFIGURATION_MISSING"


def test_the_cli_status_reports_the_composed_authority(allocation):
    _support.provision_authority(allocation)
    _cli(["--install"], allocation)
    status = json.loads(_cli(["--status"], allocation).stdout)["G02_STATUS"]
    assert status["authority"]["configured"] is True
    assert status["authority"]["authority_db"].endswith(AUTHORITY_DB)
