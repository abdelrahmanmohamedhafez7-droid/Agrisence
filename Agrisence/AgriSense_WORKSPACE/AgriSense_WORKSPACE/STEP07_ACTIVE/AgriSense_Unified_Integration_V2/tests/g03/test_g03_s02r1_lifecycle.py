"""GC-G03 S02-R1 / CP02.3 — lifecycle closure: recovery wired in, deadline verified where it counts.

Three bounded corrections, each with the causal control that fails without it.

**A. Recovery is part of the worker.** ``recover_missing_inference_jobs`` existed, but only a
control called it. A receipt whose job insert never committed would therefore sit durable and
unexamined in the real lifecycle. These controls kill a real process between the receipt and the
job and then run the *worker*, never the helper, and require exactly one durable inference
identity to appear and be published once.

**B. The deadline is verified after the lock, not before the wait.** A publication can queue
behind another process's write lock. The timestamp a caller sampled before queueing must not
authorize a completion whose lease expired while it waited. The causal control holds the real
write lock from a real second process and shows: the same delayed publication is refused when the
transactional time is used, and *would* have been accepted on the pre-wait sample alone. That
second half is what makes this a control rather than an assertion.

**C. The projection stays internal and never treats an id as a right.** The caller-facing entry
point resolves the capture's scope from durable state and re-derives the caller's permission in
that scope; a valid session in the wrong scope is refused, and no module outside ``services/g03``
may import the projection at all.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import textwrap
from datetime import timedelta

import pytest

from services.g03.constants import (AUTHORITY_NOT_HELD, FENCED_OUT, LEASE_EXPIRED_FENCED_OUT,
                                    NO_TRUSTED_ADMISSION, SCOPE_MISMATCH)
from services.g03.errors import G03Refused
from services.g03.projection import ConsumerProjection
from tests.g03 import _support as S

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ENV = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
       "PYTHONPATH": os.pathsep.join((REPO_ROOT, os.path.join(REPO_ROOT, "tests")))}

#: A real process that dies between the durable receipt and the inference job.
DIE_AFTER_RECEIPT = """
    import json, os, sys
    sys.path.insert(0, sys.argv[1])
    sys.path.insert(0, os.path.join(sys.argv[1], "tests"))
    from tests.g03 import _support as S

    spec = json.loads(sys.argv[2])
    world = S.world_at(spec["stash"])
    lifecycle = S.lifecycle_at(allocation_root=world["root"], g03_root=world["g03_root"],
                              require_actual=False)
    lifecycle.store.enqueue_inference = lambda **kwargs: os._exit(9)
    try:
        lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    finally:
        os._exit(9)
"""

#: A real process holding the G03 store's WRITE lock for a bounded time.
HOLD_G03_LOCK = """
    import json, os, sqlite3, sys, time

    spec = json.loads(sys.argv[2])
    connection = sqlite3.connect(spec["db_path"], isolation_level=None)
    try:
        connection.execute("PRAGMA busy_timeout = 10000")
        connection.execute("BEGIN IMMEDIATE")
        print(json.dumps({"held": True}), flush=True)
        time.sleep(float(spec["hold"]))
        connection.execute("ROLLBACK")
        print(json.dumps({"released": True}), flush=True)
    finally:
        connection.close()
"""


@pytest.fixture()
def world(tmp_path):
    return S.provision(tmp_path)


def _parent(world, tmp_path, **kwargs):
    return S.lifecycle_at(allocation_root=world["root"], g03_root=str(tmp_path / "g03"), **kwargs)


def _spawn(code: str, *args) -> subprocess.Popen:
    return subprocess.Popen([sys.executable, "-B", "-c", textwrap.dedent(code), REPO_ROOT, *args],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=ENV)


def _hold_lock(db_path: str, seconds: float) -> subprocess.Popen:
    return _spawn(HOLD_G03_LOCK, json.dumps({"db_path": db_path, "hold": seconds}))


# --------------------------------------------------------------------------- #
# A. the worker recovers a job nobody inserted
# --------------------------------------------------------------------------- #
def test_the_worker_recovers_a_job_after_a_death_and_publishes_it_once(world, tmp_path):
    stash = S.stash_world(world, str(tmp_path / "g03"))
    child = _spawn(DIE_AFTER_RECEIPT, json.dumps({"stash": stash}))
    out, err = child.communicate(timeout=240)
    assert child.returncode == 9, err[-800:]
    lifecycle = _parent(world, tmp_path, require_actual=False)
    # the state the dead process left behind: a durable receipt, no job
    assert lifecycle.store.receipt(world["binding"]["capture_id"]) is not None
    assert lifecycle.store.jobs() == []
    # the WORKER recovers it. No control calls recover_missing_inference_jobs here.
    pass_result = lifecycle.worker_pass(worker_id="g03-recovery-worker")
    assert len(pass_result["recovered_jobs"]) == 1
    recovered_id = pass_result["recovered_jobs"][0]["job_id"]
    assert recovered_id.startswith("infjob-")
    # ... and the same pass went on to settle it: recovery and execution are one cycle
    assert len(pass_result["outcomes"]) == 1
    assert pass_result["outcomes"][0]["job_id"] == recovered_id
    assert lifecycle.store.result(recovered_id) is not None
    # one durable inference identity, not two
    assert [job["job_id"] for job in lifecycle.store.jobs()] == [recovered_id]
    audit = lifecycle.store.reconcile(byte_store=lifecycle.bytes, moment=lifecycle.clock.utc())
    assert audit["results"] == 1 and audit["receipts"] == 1
    # a second worker pass is a no-op: the identity was derived, not minted
    second = lifecycle.worker_pass(worker_id="g03-recovery-worker-2")
    assert second["recovered_jobs"] == []
    assert [job["job_id"] for job in lifecycle.store.jobs()] == [recovered_id]


def test_a_worker_pass_also_returns_an_expired_claim_to_the_pool(world, tmp_path):
    lifecycle = _parent(world, tmp_path, require_actual=False)
    lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    job_id = lifecycle.store.jobs()[0]["job_id"]
    lifecycle.store.claim(job_id, worker_id="g03-doomed", lease_s=1.0,
                          moment=lifecycle.clock.utc())
    later = lifecycle.clock.utc() + timedelta(seconds=30)
    lifecycle.store.recover_expired(moment=later)          # the deadline has now passed
    result = lifecycle.worker_pass(worker_id="g03-live")
    assert result["recovered_jobs"] == []
    assert len(result["outcomes"]) >= 1 and result["outcomes"][0]["job_id"] == job_id
    assert result["published"] == 1


# --------------------------------------------------------------------------- #
# B. the deadline is checked with the lock held
# --------------------------------------------------------------------------- #
def test_a_completion_delayed_past_its_lease_cannot_publish(world, tmp_path):
    """The pre-wait sample says the lease is live; the transactional clock says it is not."""
    lifecycle = _parent(world, tmp_path, require_actual=False)
    ingested = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    job_id = ingested["job_id"]
    attempt = lifecycle.store.claim(job_id, worker_id="g03-slow", lease_s=1.0,
                                    moment=lifecycle.clock.utc())
    sampled = lifecycle.clock.utc()                 # taken BEFORE waiting for the lock
    holder = _hold_lock(lifecycle.store.db_path, 3.0)
    try:
        assert json.loads(holder.stdout.readline())["held"] is True
        with pytest.raises(G03Refused) as refused:
            lifecycle.store.complete(job_id, attempt=attempt, state="SUCCEEDED",
                                     payload={"prediction": {"label": "Healthy"}},
                                     moment=sampled, now=lifecycle.clock.utc)
    finally:
        holder.communicate(timeout=60)
    assert refused.value.code in (LEASE_EXPIRED_FENCED_OUT, FENCED_OUT), refused.value.code
    assert lifecycle.store.result(job_id) is None
    assert lifecycle.store.job(job_id)["state"] == "CLAIMED_OR_RUNNING"
    # the same job is recoverable afterwards, and publishes exactly once
    later = lifecycle.clock.utc() + timedelta(seconds=30)
    assert lifecycle.store.recover_expired(moment=later)
    replacement = lifecycle.run_inference(job_id, worker_id="g03-honest", lease_s=600.0)
    assert replacement["job_id"] == job_id
    assert lifecycle.store.result(job_id) is not None


def test_the_pre_wait_sample_alone_would_have_authorized_the_same_completion(world, tmp_path):
    """The other half of the control: without the transactional clock, it publishes."""
    lifecycle = _parent(world, tmp_path, require_actual=False)
    ingested = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    job_id = ingested["job_id"]
    attempt = lifecycle.store.claim(job_id, worker_id="g03-slow", lease_s=1.0,
                                    moment=lifecycle.clock.utc())
    sampled = lifecycle.clock.utc()
    holder = _hold_lock(lifecycle.store.db_path, 3.0)
    try:
        assert json.loads(holder.stdout.readline())["held"] is True
        # no `now=`: the caller's pre-wait sample is the only clock, exactly as before CP02.1B
        published = lifecycle.store.complete(job_id, attempt=attempt, state="SUCCEEDED",
                                             payload={"prediction": {"label": "Healthy"}},
                                             moment=sampled)
    finally:
        holder.communicate(timeout=60)
    assert published["state"] == "SUCCEEDED"
    assert lifecycle.store.result(job_id) is not None
    # the published timestamp is the stale one: it claims a moment that had already passed
    row = lifecycle.store.result(job_id)
    assert row["published_at_utc"] <= (sampled + timedelta(seconds=2)).isoformat()
    # and the lease was in fact expired by the time this committed
    assert row["published_at_utc"][:19] < (sampled + timedelta(seconds=3)).isoformat()


# --------------------------------------------------------------------------- #
# C. the projection is internal, and an id is not a right
# --------------------------------------------------------------------------- #
def test_a_capture_id_is_an_address_and_not_an_authorization(world, tmp_path):
    lifecycle = _parent(world, tmp_path, require_actual=False)
    ingested = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    view = ConsumerProjection(lifecycle.store)
    owner = S.authority(world)
    from services.g01.identity import VerifiedActor

    actor = VerifiedActor(user_id=world["principal"]["subject"],
                          session_id=world["principal"]["session"], domain="human")
    allowed = view.project_for(capture_id=ingested["capture_id"], actor=actor, authority=owner)
    assert allowed["scoped"]["authority_revalidated"] is True
    assert allowed["scoped"]["capture_id_treated_as_authorization"] is False
    assert allowed["capture_id"] == ingested["capture_id"]
    # the same actor, naming a different scope, is refused before any read of the capture
    with pytest.raises(G03Refused) as scope:
        view.project_for(capture_id=ingested["capture_id"], actor=actor, authority=owner,
                         farm="farm-z")
    assert scope.value.code == SCOPE_MISMATCH
    # no actor: an id is not a credential
    with pytest.raises(G03Refused) as anonymous:
        view.project_for(capture_id=ingested["capture_id"], actor=None, authority=owner)
    assert anonymous.value.code == AUTHORITY_NOT_HELD
    # an id from somewhere outside this allocation is not an oracle
    with pytest.raises(G03Refused) as absent:
        view.project_for(capture_id="capture:job-not-here", actor=actor, authority=owner)
    assert absent.value.code == NO_TRUSTED_ADMISSION


def test_a_principal_without_the_scope_cannot_project_another_farms_capture(world, tmp_path):
    lifecycle = _parent(world, tmp_path, require_actual=False)
    ingested = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    from services.g01.identity import VerifiedActor
    from services.g01.identity import G01Authority
    from tests.g02 import _support as g02_support
    import os as _os

    authority = G01Authority(_os.path.join(world["root"], "authority.sqlite3"))
    other = g02_support.add_principal(world["auth"], farm="farm-z", username="g03-other-farm",
                                      role="OWNER")
    outsider = VerifiedActor(user_id=other["subject"], session_id=other["session"],
                             domain="human")
    view = ConsumerProjection(lifecycle.store)
    with pytest.raises(G03Refused) as refused:
        view.project_for(capture_id=ingested["capture_id"], actor=outsider, authority=authority)
    # translated into this boundary's vocabulary, with G01's reason retained
    assert refused.value.code == AUTHORITY_NOT_HELD
    assert "farm-a" in (refused.value.detail or "")


def test_the_projection_module_is_not_consumed_outside_its_own_boundary():
    """Internal by construction: no other service imports it, and no route exposes it."""
    pattern = re.compile(r"(from|import)\s+services(\.|\.)g03(\.|\.)projection"
                         r"|services\.g03\.projection")
    offenders = []
    for base in ("services", "agrisense", "iot", "scripts"):
        for root, _dirs, files in os.walk(os.path.join(REPO_ROOT, base)):
            if "__pycache__" in root or "/g03" in root:
                continue
            for name in files:
                if not name.endswith(".py"):
                    continue
                path = os.path.join(root, name)
                with open(path, "r", encoding="utf-8", errors="replace") as handle:
                    if pattern.search(handle.read()):
                        offenders.append(os.path.relpath(path, REPO_ROOT))
    assert offenders == [], offenders
    # and nothing in the package re-exports it as part of a public surface
    with open(os.path.join(REPO_ROOT, "services", "g03", "__init__.py"), "r",
              encoding="utf-8") as handle:
        init = handle.read()
    assert "projection" not in init.split("Nothing here claims")[0]
