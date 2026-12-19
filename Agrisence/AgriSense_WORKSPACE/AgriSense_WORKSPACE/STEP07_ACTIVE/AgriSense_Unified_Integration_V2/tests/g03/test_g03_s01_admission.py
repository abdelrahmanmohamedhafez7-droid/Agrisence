"""GC-G03-S01 / CP01 — admission: the G02 durable request and live authority decide.

Every control here changes exactly one thing and asserts the *reason*, not merely that something
failed. The positive control is the same capture with nothing changed, so a refusal can never be
the test's own fixture error.
"""
from __future__ import annotations

import copy
import json
from datetime import timedelta

import pytest

from services.g03 import admission as admission_module
from services.g03.constants import (
    AUTHORITY_NOT_HELD,
    AUTHORITY_REVOKED,
    BINDING_FIELDS_INCOMPLETE,
    BINDING_MISMATCH,
    CAPTURE_EXPIRED,
    REQUEST_NOT_FOUND,
    REQUEST_NOT_PENDING,
    SCOPE_MISMATCH,
)
from services.g03.errors import G03Refused
from tests.g03 import _support as S


@pytest.fixture()
def world(tmp_path):
    return S.provision(tmp_path)


def _admit(world, *, binding=None, clock=None, capture_id=None):
    clock = clock or admission_module.TrustedClock()
    return admission_module.admit(
        __import__("services.g03.g02_source", fromlist=["G02RequestSource"]).G02RequestSource(
            world["root"]),
        request_id=None if capture_id else world["request"]["request_id"],
        capture_id=capture_id, binding=binding if binding is not None else world["binding"],
        clock=clock, authority=S.authority(world))


def test_the_durable_request_admits_its_own_binding(world):
    admitted = _admit(world)
    assert admitted.capture_id == world["binding"]["capture_id"]
    assert admitted.job_id == world["job"]["job_id"]
    assert admitted.scope == {"farm": "farm-a", "plot": "plot-1", "resource": None}
    assert admitted.binding_digest == admission_module.binding_digest(world["binding"])
    assert admitted.expires_at > admission_module.TrustedClock().utc()


@pytest.mark.parametrize("field", ["capture_id", "resource_scope", "job_id", "lease_id",
                                   "expires_at"])
def test_each_of_the_five_binding_fields_must_correspond(world, field):
    tampered = copy.deepcopy(world["binding"])
    if field == "resource_scope":
        tampered[field] = {"farm": "farm-b", "plot": "plot-1", "resource": None}
    elif field == "expires_at":
        tampered[field] = "2030-01-01T00:00:00Z"
    else:
        tampered[field] = str(tampered[field]) + "-tampered"
    with pytest.raises(G03Refused) as refused:
        _admit(world, binding=tampered)
    assert refused.value.code in (BINDING_MISMATCH, CAPTURE_EXPIRED), refused.value.code


def test_a_binding_that_omits_a_field_is_refused_before_anything_runs(world):
    partial = {key: value for key, value in world["binding"].items() if key != "lease_id"}
    with pytest.raises(G03Refused) as refused:
        _admit(world, binding=partial)
    assert refused.value.code == BINDING_FIELDS_INCOMPLETE


def test_an_unknown_capture_is_refused(world):
    with pytest.raises(G03Refused) as refused:
        _admit(world, capture_id="capture:job-does-not-exist")
    assert refused.value.code == REQUEST_NOT_FOUND


def test_a_request_that_is_no_longer_pending_is_refused(world):
    import sqlite3

    from services.g02.schema import STORE_FILENAME

    connection = sqlite3.connect(f"{world['root']}/{STORE_FILENAME}")
    try:
        connection.execute("UPDATE g02_camera_request SET state='consumed' WHERE request_id=?",
                           (world["request"]["request_id"],))
        connection.commit()
    finally:
        connection.close()
    with pytest.raises(G03Refused) as refused:
        _admit(world)
    assert refused.value.code == REQUEST_NOT_PENDING


def test_an_expired_capture_is_refused_on_the_trusted_clock(world):
    expiry = admission_module._parse_utc(world["binding"]["expires_at"])
    late = admission_module.MutableClock(expiry + timedelta(seconds=1))
    with pytest.raises(G03Refused) as refused:
        _admit(world, clock=late)
    assert refused.value.code == CAPTURE_EXPIRED
    # one second earlier the same admission is allowed: the clock is the only difference
    early = admission_module.MutableClock(expiry - timedelta(seconds=1))
    assert _admit(world, clock=early).capture_id == world["binding"]["capture_id"]


def test_a_revoked_principal_cannot_be_admitted(world):
    S.revoke(world)
    with pytest.raises(G03Refused) as refused:
        _admit(world)
    assert refused.value.code in (AUTHORITY_REVOKED, AUTHORITY_NOT_HELD), refused.value.code


def test_the_binding_scope_must_be_the_scope_of_the_durable_job(world):
    """A binding whose scope drifts from the job is a scope mismatch, not an admission."""
    import sqlite3

    from services.g02.schema import STORE_FILENAME

    connection = sqlite3.connect(f"{world['root']}/{STORE_FILENAME}")
    try:
        connection.execute("UPDATE g02_job SET scope_plot='plot-9' WHERE job_id=?",
                           (world["job"]["job_id"],))
        connection.commit()
    finally:
        connection.close()
    with pytest.raises(G03Refused) as refused:
        _admit(world)
    assert refused.value.code == SCOPE_MISMATCH


def test_no_admitted_capture_is_ever_written_by_a_refusal(world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path)
    tampered = copy.deepcopy(world["binding"])
    tampered["lease_id"] = "lease:forged:999"
    with pytest.raises(G03Refused):
        lifecycle.ingest(binding=tampered, raw_bytes=S.jpeg_bytes())
    assert lifecycle.store.capture(world["binding"]["capture_id"]) is None
    assert lifecycle.reconcile()["objects_present"] == 0


def test_the_admission_report_carries_no_session_or_lease_credential(world):
    admitted = _admit(world)
    described = json.dumps(admitted.describe())
    assert world["principal"]["session"] not in described
    assert world["claim"]["lease_token"] not in described
    assert "session" not in admitted.describe()
