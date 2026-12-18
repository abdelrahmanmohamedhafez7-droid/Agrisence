"""GC-S17-R1 — the authority ordering boundary, across the real stores.

Central's finding, restated precisely: F02's ``BEGIN IMMEDIATE`` locks F02's database, and
nothing else. The G01 authority store and the F03 ledger are separate files, and the
operational reader opens them on connections of their own. So a G01 revocation could commit
after the last authority read and before F02's commit and be ignored, and an F03 transition
after the gate was never revalidated at the boundary at all.

What these controls establish, each against the REAL stores:

* the boundary re-reads the LIVE F03 authority, not only the receipt the gate issued;
* the boundary revalidates the G01 GRANT IDENTITY, so a revoked-then-replaced grant with
  identical scope and identical revision values is not silently reused;
* the boundary HOLDS the G01 store's writer exclusion from the last read until the commit,
  so an authority mutation attempted inside that interval is refused rather than ignored;
* a delivery admitted before a revocation keeps an ordering that is evidenced, and the
  revocation that follows it is committed after it;
* none of the refusals produces a durable observation, a cursor advance or a replay
  disclosure, and none of them requires a restart.

Every wait is a test-owned ``threading.Event`` barrier. Nothing here asserts that something
"usually" happens: the paused controls hold the delivery at a named statement and attempt the
mutation from another thread or another process while it is held.
"""
from __future__ import annotations

import sqlite3
import subprocess
import sys
import textwrap
import threading
from pathlib import Path
from urllib.parse import quote

import pytest

import f04_lifecycle_support as L
import g01_operational_support as OP
from f04_test_support import NODE, telemetry_frame
from iot.f02_b23_executor import IngressBytes, SimulationExecutor
from iot.f02_database import DB_NAME
from iot.f02_g01_authorization import seal_from_receipt

BROKER_ENV = "broker"
FARM = "farm-1"
PLOT = "plot-1"
PRINCIPAL = "principal"
CREDENTIAL_ID = "cred-1"
REPO_ROOT = Path(__file__).resolve().parents[1]


# --------------------------------------------------------------------------- #
# The gate's receipt and the frame, built the way the accepted gate builds them
# --------------------------------------------------------------------------- #
def receipt(binding_id, **over):
    value = {
        "node_id": NODE, "principal_ref": PRINCIPAL, "binding_id": binding_id,
        "credential_id": CREDENTIAL_ID, "credential_version": 1,
        "binding_revision": 1, "authority_revision": 1,
        "farm": FARM, "plot": PLOT, "verifier_attestation_id": "att-0001",
        "admission": {"boot_id": "b1", "session_id": "s1"},
    }
    value.update(over)
    return value


def seal(raw, binding_id, **over):
    return seal_from_receipt(receipt(binding_id, **over), environment=BROKER_ENV, raw=raw,
                             resource_kind="telemetry")


def frame(**over):
    options = {"sequence": 0, "event_id": "e-0", "channel": "temperature", "unit": "°C",
               "environment": BROKER_ENV}
    options.update(over)
    return telemetry_frame(**options)


def principal():
    from iot.f02_sessions import SyntheticPrincipal

    return SyntheticPrincipal(BROKER_ENV, PRINCIPAL, 1)


def counts(root):
    """Durable counts, read-only, leaving no sidecar behind."""
    uri = "file:" + quote(str(root / DB_NAME), safe="/") + "?mode=ro&immutable=1"
    connection = sqlite3.connect(uri, uri=True)
    try:
        observations = connection.execute(
            "SELECT COUNT(*) FROM iot_observation").fetchone()[0]
        attempts = connection.execute(
            "SELECT COUNT(*) FROM iot_ingest_attempt").fetchone()[0]
        cursors = connection.execute(
            "SELECT COUNT(*) FROM iot_stream_cursor").fetchone()[0]
    finally:
        connection.close()
    return {"observations": observations, "attempts": attempts, "cursors": cursors}


# --------------------------------------------------------------------------- #
# Two real stores: the F02 ingress store, and the G01 authority + F03 ledger
# --------------------------------------------------------------------------- #
@pytest.fixture()
def world(tmp_path):
    root = L.provision(tmp_path, name="f02-g01-ordering")
    L.open_session(root)
    return {"root": root, "tmp_path": tmp_path}


@pytest.fixture()
def stores(tmp_path, monkeypatch):
    ledger = L.admitted_ledger(tmp_path, name="ledger-r1")
    OP.record_live_authority(ledger, node_id=NODE, device_id=PRINCIPAL,
                             credential_id=CREDENTIAL_ID)
    assignment = ledger.assignment
    ledger.close()
    owner = OP.provision_owner(tmp_path)
    OP.point_authority_resolution(
        monkeypatch, authority_db=owner["root"] / "authority.sqlite3",
        ledger_db=assignment.root / "f03_ledger.sqlite3")
    binding = OP.grant_node(owner["actor"], node_id=NODE, farm=FARM, plot=PLOT)
    return {"owner": owner, "binding": binding, "assignment": assignment}


def deliver(root, raw, *, authorization, live_reader=None, guard=None):
    """One operational delivery over the real stores, returning the outcome."""
    import services.g01.device_authority as device_authority

    with SimulationExecutor(root, environment=BROKER_ENV, capacity=4,
                            require_g01_authorization=True,
                            g01_binding_reader=device_authority.binding_for,
                            g01_live_authority_reader=live_reader or device_authority.live_authority,
                            g01_ordering_guard=guard or device_authority.binding_ordering_guard
                            ) as executor:
        return executor.submit_ingest(IngressBytes(raw), principal=principal(),
                                      authorization=authorization).result(timeout=60)


def _live_row():
    import services.g01.device_authority as device_authority

    return device_authority.live_authority(NODE)


# --------------------------------------------------------------------------- #
# 1. F03-only revocation after the gate authorized the delivery
# --------------------------------------------------------------------------- #
def test_a_f03_revocation_after_gate_authorization_refuses_the_delivery(world, stores):
    """G01 and F02 are untouched; only the live F03 authority moved. Refused."""
    from iot import f03_schema
    from iot.f03_connected import revoke_current_authority

    raw = frame()
    authorization = seal(raw, stores["binding"]["binding_id"])
    before = counts(world["root"])

    with f03_schema.admit_owned(stores["assignment"]) as handle:
        assert revoke_current_authority(handle.conn, NODE,
                                        now_utc="2026-12-18T21:00:00.000Z") == 1

    outcome = deliver(world["root"], raw, authorization=authorization)
    assert outcome.disposition == "rejected", outcome.reason
    assert outcome.reason == "not_authorized"
    assert "f03_authority" in outcome.refusal_detail or "no current authority" in outcome.refusal_detail
    assert counts(world["root"]) == before


# --------------------------------------------------------------------------- #
# 2. F03 supersession committed while the delivery is paused at the boundary
# --------------------------------------------------------------------------- #
def test_f03_supersession_during_a_paused_delivery_is_refused_then_recovers(
        world, stores):
    """The pause is inside the boundary read; the supersession commits inside it.

    A sequential before/after test could not show this: the delivery is already past the
    signature check, past F02's own authority load, and inside the write transaction when
    F03 moves. Only a live re-read at that point observes it.
    """
    from iot import f03_schema
    from iot.f03_connected import revoke_current_authority

    raw = frame(sequence=0, event_id="e-superseded")
    authorization = seal(raw, stores["binding"]["binding_id"])
    paused = {"entered": threading.Event(), "release": threading.Event()}

    def pausing_live_reader(node_id):
        """Pause BEFORE reading, so the supersession lands inside the window."""
        paused["entered"].set()
        assert paused["release"].wait(20), "the paused delivery was never released"
        return _live_row()

    result = {}

    def run():
        result["outcome"] = deliver(world["root"], raw, authorization=authorization,
                                    live_reader=pausing_live_reader)

    thread = threading.Thread(target=run, name="paused-delivery")
    thread.start()
    assert paused["entered"].wait(20), "the delivery never reached the boundary"

    with f03_schema.admit_owned(stores["assignment"]) as handle:
        assert revoke_current_authority(handle.conn, NODE,
                                        now_utc="2026-12-18T21:05:00.000Z") == 1
    paused["release"].set()
    thread.join(60)
    assert not thread.is_alive()

    outcome = result["outcome"]
    assert outcome.disposition == "rejected", outcome.reason
    assert "f03_authority" in outcome.refusal_detail
    assert counts(world["root"]) == {"observations": 0, "attempts": 0, "cursors": 2}

    # recovery, in the same process, without a restart: the authority is re-established
    # at a new epoch and the operation succeeds against it
    state = restore_authority(world, stores)
    recovered = frame(sequence=1, event_id="e-recovered", **state["frame"])
    again = deliver(world["root"], recovered,
                    authorization=seal(recovered, state["binding_id"], **state["seal"]))
    assert again.disposition == "accepted", again.reason
    assert again.correspondence["f03_authority"] == "MATCHED"
    assert counts(world["root"])["observations"] == 1


# --------------------------------------------------------------------------- #
# 3. G01-only revocation attempted inside the interval after the final read
# --------------------------------------------------------------------------- #
def test_a_g01_revocation_inside_the_interval_cannot_commit(world, stores):
    """The last read has already happened; the revocation may not land before the commit.

    The delivery is held at the final F03 read, which is the last authority read before the
    commit. The Owner's revocation is then attempted from another thread. Because the
    boundary holds the G01 store's writer exclusion, that attempt cannot commit: it is
    refused. After the release the delivery commits, and the revocation is then ordered
    after it -- exactly the ordering the accepted store mechanisms can enforce.
    """
    import services.g01.device_authority as device_authority

    raw = frame(sequence=0, event_id="e-interval")
    authorization = seal(raw, stores["binding"]["binding_id"])
    paused = {"read_done": threading.Event(), "release": threading.Event()}

    def pausing_live_reader(node_id):
        value = _live_row()                      # the REAL final authority read
        paused["read_done"].set()
        assert paused["release"].wait(20), "the paused delivery was never released"
        return value

    result = {}

    def run():
        result["outcome"] = deliver(world["root"], raw, authorization=authorization,
                                    live_reader=pausing_live_reader)

    thread = threading.Thread(target=run, name="paused-delivery")
    thread.start()
    assert paused["read_done"].wait(20), "the delivery never reached the final read"

    attempted = {}
    attempt_done = threading.Event()

    def revoke():
        try:
            device_authority.revoke_binding(
                stores["owner"]["actor"], stores["binding"]["binding_id"],
                reason="gc-s17-r1 inside the protected interval")
        except Exception as exc:                  # noqa: BLE001 - the refusal is the point
            attempted["error"] = f"{type(exc).__name__}: {exc}"
        else:
            attempted["error"] = None
        attempt_done.set()

    revoker = threading.Thread(target=revoke, name="inside-interval-revocation")
    revoker.start()
    assert attempt_done.wait(20), "the in-interval revocation neither committed nor failed"
    revoker.join(20)

    # the transition could NOT commit inside the interval, and the delivery is still held
    assert attempted["error"] is not None, (
        "a G01 revocation committed inside the protected interval")
    assert thread.is_alive(), "the delivery left the boundary before the check"
    assert device_authority.binding_for(NODE)["binding_id"] == \
        stores["binding"]["binding_id"], "the grant was revoked inside the interval"

    paused["release"].set()
    thread.join(60)
    assert not thread.is_alive()
    outcome = result["outcome"]
    assert outcome.disposition == "accepted", outcome.reason
    assert counts(world["root"])["observations"] == 1

    # the ordered-after direction: now the same revocation succeeds, after the admission
    after = device_authority.revoke_binding(
        stores["owner"]["actor"], stores["binding"]["binding_id"],
        reason="gc-s17-r1 after the admitted delivery")
    assert after.get("revoked") is True
    assert device_authority.binding_for(NODE) is None


# --------------------------------------------------------------------------- #
# 4. The same interval across two actual processes
# --------------------------------------------------------------------------- #
REVOKER = """
import json, sys
import services.g01.api_scope as api_scope
import services.g01.device_authority as G
from services.g01.identity import G01Authority
api_scope.reset_authority()
authority = G01Authority(sys.argv[1])
try:
    actor = authority.resolve_session(
        authority.authenticate("owner", "owner-strong-password"))
    G.revoke_binding(actor, sys.argv[2], reason="gc-s17-r1 cross-process interval")
except Exception as exc:
    print(json.dumps({"revoked": False, "cause": type(exc).__name__ + ": " + str(exc)}))
else:
    print(json.dumps({"revoked": True}))
"""


def test_the_same_interval_is_enforced_across_two_processes(world, stores, monkeypatch):
    """A separate process, the real stores, the same held boundary."""
    import services.g01.device_authority as device_authority

    raw = frame(sequence=0, event_id="e-cross-process")
    authorization = seal(raw, stores["binding"]["binding_id"])
    paused = {"read_done": threading.Event(), "release": threading.Event()}

    def pausing_live_reader(node_id):
        value = _live_row()
        paused["read_done"].set()
        assert paused["release"].wait(30), "the paused delivery was never released"
        return value

    result = {}

    def run():
        result["outcome"] = deliver(world["root"], raw, authorization=authorization,
                                    live_reader=pausing_live_reader)

    thread = threading.Thread(target=run, name="paused-delivery")
    thread.start()
    assert paused["read_done"].wait(30)

    environment = dict(__import__("os").environ)
    environment["PYTHONPATH"] = str(REPO_ROOT)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    authority_db = str(stores["owner"]["root"] / "authority.sqlite3")
    revoker = subprocess.run(
        [sys.executable, "-B", "-c", textwrap.dedent(REVOKER),
         authority_db, stores["binding"]["binding_id"]],
        cwd=str(REPO_ROOT), env=environment, capture_output=True, text=True, timeout=120)
    assert revoker.returncode == 0, revoker.stderr[-800:]
    import json

    verdict = json.loads(revoker.stdout.strip().splitlines()[-1])
    assert verdict["revoked"] is False, (
        "a separate process revoked the grant inside the protected interval")
    # and the refusal is the exclusion, not an authorization problem: the same credentials
    # revoke successfully once the interval is closed (below), and here the cause names the
    # lock the guard holds.
    assert "locked" in verdict["cause"], verdict["cause"]
    assert device_authority.binding_for(NODE)["binding_id"] == stores["binding"]["binding_id"]

    paused["release"].set()
    thread.join(60)
    assert not thread.is_alive()
    assert result["outcome"].disposition == "accepted", result["outcome"].reason

    # and a separate process CAN revoke once the interval has closed
    completed = subprocess.run(
        [sys.executable, "-B", "-c", textwrap.dedent(REVOKER),
         authority_db, stores["binding"]["binding_id"]],
        cwd=str(REPO_ROOT), env=environment, capture_output=True, text=True, timeout=120)
    assert completed.returncode == 0, completed.stderr[-800:]
    assert json.loads(completed.stdout.strip().splitlines()[-1])["revoked"] is True
    assert device_authority.binding_for(NODE) is None


def restore_authority(world, stores, *, binding_revision=2, authority_revision=2,
                      boot="b2", session="s2"):
    """Re-establish the whole authority at a new epoch, the way recovery actually works.

    F03 records a NEW authority epoch (the accepted ledger refuses to reuse a revision),
    F02 is advanced through its own lifecycle, and G01 re-grants against the live
    revisions. Only then can a delivery name authority that exists.
    """
    from iot import f03_schema
    import services.g01.device_authority as device_authority

    with f03_schema.admit_owned(stores["assignment"]) as handle:
        OP.record_live_authority(handle, node_id=NODE, device_id=PRINCIPAL,
                                 credential_id=CREDENTIAL_ID,
                                 binding_revision=binding_revision,
                                 authority_revision=authority_revision,
                                 boot_id=boot, session_id=session)
    if L.renew_binding(world["root"], boot=boot, session=session) != binding_revision:
        raise AssertionError("the F02 lifecycle did not reach the expected revision")
    if device_authority.binding_for(NODE) is not None:
        device_authority.revoke_binding(
            stores["owner"]["actor"], stores["binding"]["binding_id"],
            reason="gc-s17-r1 stale epoch")
    renewed = OP.grant_node(stores["owner"]["actor"], node_id=NODE, farm=FARM, plot=PLOT)
    assert renewed["binding_revision"] == binding_revision
    assert renewed["authority_revision"] == authority_revision
    return {
        "binding_id": renewed["binding_id"],
        "seal": {"binding_revision": binding_revision,
                 "authority_revision": authority_revision,
                 "admission": {"boot_id": boot, "session_id": session}},
        "frame": {"revision": binding_revision, "boot": boot, "session": session},
    }


# --------------------------------------------------------------------------- #
# 5. F02's own session transition, at its existing transactional boundary
# --------------------------------------------------------------------------- #
def test_a_f02_session_transition_is_ordered_by_f02s_own_transaction(world, stores):
    """The F02 half: a superseded session claim is refused inside F02's transaction.

    Nothing is re-implemented here. F02 is advanced through its own lifecycle, the rest of
    the authority is moved to the same epoch, and a delivery that still claims the old
    session is refused before any mutation -- while the delivery that claims the live one is
    admitted, in the same process, without a restart.
    """
    from iot import f03_schema
    import services.g01.device_authority as device_authority

    raw = frame(sequence=0, event_id="e-before-renewal")
    assert deliver(world["root"], raw,
                   authorization=seal(raw, stores["binding"]["binding_id"])
                   ).disposition == "accepted"

    assert L.renew_binding(world["root"]) == 2
    with f03_schema.admit_owned(stores["assignment"]) as handle:
        OP.record_live_authority(handle, node_id=NODE, device_id=PRINCIPAL,
                                 credential_id=CREDENTIAL_ID, binding_revision=2,
                                 authority_revision=2, boot_id="b2", session_id="s2")
    device_authority.revoke_binding(stores["owner"]["actor"],
                                    stores["binding"]["binding_id"],
                                    reason="gc-s17-r1 renewal re-grant")
    renewed = OP.grant_node(stores["owner"]["actor"], node_id=NODE, farm=FARM, plot=PLOT)
    assert renewed["binding_revision"] == 2

    # a frame that still claims the superseded session is refused at F02's own boundary:
    # the sealed authorization names the live session, the frame names the old one
    stale = frame(sequence=1, event_id="e-stale-session")
    refused = deliver(world["root"], stale,
                      authorization=seal(stale, renewed["binding_id"],
                                         binding_revision=2, authority_revision=2,
                                         admission={"boot_id": "b2", "session_id": "s2"}))
    assert refused.disposition == "rejected", refused.reason
    assert refused.reason == "not_authorized"
    # F02's own authority load refuses a claim on a session the node no longer holds, which
    # is stricter than the correspondence check that would follow it: the frame never gets
    # far enough to be compared. Either refusal is F02's established `not_authorized`.
    assert "authority" in refused.refusal_detail or "session" in refused.refusal_detail
    assert refused.correspondence is None
    assert counts(world["root"])["observations"] == 1

    recovered = frame(sequence=2, event_id="e-renewed", revision=2, boot="b2", session="s2")
    admitted = deliver(world["root"], recovered,
                       authorization=seal(recovered, renewed["binding_id"],
                                          binding_revision=2, authority_revision=2,
                                          admission={"boot_id": "b2", "session_id": "s2"}))
    assert admitted.disposition == "accepted", admitted.reason
    assert counts(world["root"])["observations"] == 2


# --------------------------------------------------------------------------- #
# 6. A revoked grant replaced by an identical one is not silently reused
# --------------------------------------------------------------------------- #
def test_a_replaced_identical_grant_is_not_accepted_by_grant_identity(world, stores):
    """Same node, same farm, same plot, same revisions -- a different grant."""
    import services.g01.device_authority as device_authority

    old = stores["binding"]["binding_id"]
    raw = frame(sequence=0, event_id="e-stale-grant")
    stale_authorization = seal(raw, old)

    device_authority.revoke_binding(stores["owner"]["actor"], old,
                                    reason="gc-s17-r1 replaced by an identical grant")
    replacement = OP.grant_node(stores["owner"]["actor"], node_id=NODE, farm=FARM, plot=PLOT)
    assert replacement["binding_id"] != old
    assert replacement["farm"] == FARM and replacement["plot"] == PLOT
    assert replacement["binding_revision"] == stores["binding"]["binding_revision"]
    assert replacement["authority_revision"] == stores["binding"]["authority_revision"]

    before = counts(world["root"])
    refused = deliver(world["root"], raw, authorization=stale_authorization)
    assert refused.disposition == "rejected", refused.reason
    assert "binding_id" in refused.refusal_detail
    assert counts(world["root"]) == before

    # the replacement grant is a real grant: a delivery sealed from it is admitted
    fresh = frame(sequence=0, event_id="e-fresh-grant")
    admitted = deliver(world["root"], fresh,
                       authorization=seal(fresh, replacement["binding_id"]))
    assert admitted.disposition == "accepted", admitted.reason
    assert admitted.correspondence["g01_binding"] == "MATCHED"
    assert admitted.correspondence["f03_authority"] == "MATCHED"
    assert admitted.correspondence["authority_ordering"] == "HELD_ACROSS_COMMIT"


# --------------------------------------------------------------------------- #
# 8. No unauthorized durable effect, cursor advance or replay disclosure
# --------------------------------------------------------------------------- #
def test_a_refused_interval_leaves_no_durable_trace_and_no_replay_disclosure(
        world, stores):
    from iot import f03_schema
    from iot.f03_connected import revoke_current_authority

    raw = frame(sequence=0, event_id="e-traced")
    authorization = seal(raw, stores["binding"]["binding_id"])
    before = counts(world["root"])

    with f03_schema.admit_owned(stores["assignment"]) as handle:
        revoke_current_authority(handle.conn, NODE, now_utc="2026-12-18T21:20:00.000Z")
    refused = deliver(world["root"], raw, authorization=authorization)
    assert refused.disposition == "rejected"
    assert refused.receipt is None and refused.attempt_id == ""
    assert refused.correspondence is None
    assert counts(world["root"]) == before, (
        "a refused delivery left a durable attempt, observation or cursor advance")

    # the same frame cannot be disclosed as a replay either: nothing was recorded for it
    state = restore_authority(world, stores)
    authorized = frame(sequence=0, event_id="e-traced", **state["frame"])
    fresh = seal(authorized, state["binding_id"], **state["seal"])
    first = deliver(world["root"], authorized, authorization=fresh)
    assert first.disposition == "accepted", first.reason
    second = deliver(world["root"], authorized, authorization=fresh)
    assert second.disposition == "duplicate"
    assert second.receipt == first.receipt
    assert counts(world["root"])["observations"] == 1
