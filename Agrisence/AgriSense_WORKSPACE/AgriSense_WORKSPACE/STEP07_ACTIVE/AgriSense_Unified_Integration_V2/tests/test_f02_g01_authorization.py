"""GC-S17 CP01/CP02 — the G01 authorization, enforced inside F02's own transaction.

What changed and why
--------------------
S16 compared the frame with the gate receipt and with a *separate* read of F02's session
authority before submission. Central named two defects in that: an unexpected authority-read
failure fell through to an unconstrained write, and a check that happens before the
transaction is a check-to-use window regardless of how carefully it is written.

Now the trusted G01 authorization is a sealed value bound to the exact delivered bytes and
carried into ``SimulationExecutor.submit_ingest``. Inside F02's ``BEGIN IMMEDIATE``
transaction, after ``_load_authority`` and after ``_channel_scope``/``_heartbeat_scope`` and
before replay disclosure or any persistence, it is compared with what F02 itself resolved,
and the durable G01 binding is re-read at that same point. A disagreement is F02's own
``not_authorized`` refusal: the transaction rolls back, no attempt row is written, no
receipt exists.

The controls below are deterministic: the only waiting is on ``threading.Event`` barriers
owned by the test, never on elapsed time. The paused-delivery controls use a test-owned
reader wrapper, which is the instrument at the exact statement where the ordering decision
is made.

Honest scope: no broker and no device is involved here; the operational path over a real
broker is covered by ``tests/g01/test_authority_correspondence.py``. The reader used for
most controls is a test-owned callable standing in for
``services.g01.device_authority.binding_for``; the paused and revocation controls use the
**real** G01 authority store and the real ``binding_for``.
"""
from __future__ import annotations

import sqlite3
import threading
from urllib.parse import quote

import pytest

import f04_lifecycle_support as L
import g01_operational_support as OP
from f04_test_support import NODE, telemetry_frame
from iot.f02_b23_executor import IngressBytes, SimulationExecutor
from iot.f02_database import DB_NAME, ProvisioningError
from iot.f02_g01_authorization import (
    AuthorizationRefused,
    G01DeviceAuthorization,
    seal_from_receipt,
)

BROKER_ENV = "broker"
FARM = "farm-1"
PLOT = "plot-1"
PRINCIPAL = "principal"
CREDENTIAL_ID = "cred-1"


# --------------------------------------------------------------------------- #
# The gate's receipt, built by the control that is playing the gate
# --------------------------------------------------------------------------- #
def receipt(**over):
    """A G01 admission receipt with the shape the real gate returns."""
    value = {
        "node_id": NODE, "principal_ref": PRINCIPAL, "binding_id": "dbind-test",
        "credential_id": CREDENTIAL_ID,
        "credential_version": 1, "binding_revision": 1, "authority_revision": 1,
        "farm": FARM, "plot": PLOT, "verifier_attestation_id": "att-0001",
        "admission": {"boot_id": "b1", "session_id": "s1"},
    }
    value.update(over)
    return value


def seal(raw, *, kind="telemetry", **over):
    return seal_from_receipt(receipt(**over), environment=BROKER_ENV, raw=raw,
                             resource_kind=kind)


def frame(**over):
    options = {"sequence": 0, "event_id": "e-0", "channel": "temperature",
               "unit": "°C", "environment": BROKER_ENV}
    options.update(over)
    return telemetry_frame(**options)


# --------------------------------------------------------------------------- #
# A test-owned G01 binding reader with the same contract as the real one
# --------------------------------------------------------------------------- #
def binding_row(**over):
    value = {"binding_id": "dbind-test", "node_id": NODE, "farm": FARM, "plot": PLOT,
             "device_id": PRINCIPAL, "credential_id": CREDENTIAL_ID,
             "binding_revision": 1, "authority_revision": 1, "revoked_at": None}
    value.update(over)
    return value


_DEFAULT = object()


class Reader:
    """A controllable stand-in for ``binding_for`` with an optional barrier.

    ``Reader()`` returns a well-formed binding row; ``Reader(None)`` returns *no* row,
    which is the missing-authority case. The two must not be confused, so the default is
    a private sentinel rather than ``None``.
    """

    def __init__(self, row=_DEFAULT):
        self.row = binding_row() if row is _DEFAULT else row
        self.entered = threading.Event()
        self.release = threading.Event()
        self.pause = False
        self.calls = 0

    def __call__(self, node_id):
        self.calls += 1
        if self.pause:
            self.entered.set()
            # Deterministic barrier: the control decides when the read may proceed.
            assert self.release.wait(20), "the paused delivery was never released"
        return self.row


def counts(root):
    """Durable counts, read-only: what was attempted and what was committed.

    ``immutable=1`` on purpose: a plain read-only connection to a WAL database leaves a
    ``-shm`` sidecar behind, and the next managed admission (correctly) refuses a store
    with a sidecar. The reader must not perturb the store it is reading.
    """
    uri = "file:" + quote(str(root / DB_NAME), safe="/") + "?mode=ro&immutable=1"
    conn = sqlite3.connect(uri, uri=True)
    try:
        observations = conn.execute("SELECT COUNT(*) FROM iot_observation").fetchone()[0]
        attempts = conn.execute("SELECT COUNT(*) FROM iot_ingest_attempt").fetchone()[0]
    finally:
        conn.close()
    return {"observations": observations, "attempts": attempts}


@pytest.fixture()
def world(tmp_path):
    root = L.provision(tmp_path, name="f02-g01-correspondence")
    L.open_session(root)
    return {"root": root, "tmp_path": tmp_path}


@pytest.fixture()
def g01(tmp_path, monkeypatch):
    """A real G01 authority store with one live ownership grant over NODE."""
    ledger = L.admitted_ledger(tmp_path, name="ledger-g01")
    OP.record_live_authority(ledger, node_id=NODE, device_id=PRINCIPAL,
                             credential_id=CREDENTIAL_ID)
    assignment = ledger.assignment
    ledger.close()
    owner = OP.provision_owner(tmp_path)
    OP.point_authority_resolution(monkeypatch, authority_db=owner["root"] / "authority.sqlite3",
                                  ledger_db=assignment.root / "f03_ledger.sqlite3")
    binding = OP.grant_node(owner["actor"], node_id=NODE, farm=FARM, plot=PLOT)
    return {"owner": owner, "binding": binding, "assignment": assignment}


def live(**over):
    """The live F03 authority row this boundary revalidates."""
    value = {"node_id": NODE, "device_id": PRINCIPAL, "credential_id": CREDENTIAL_ID,
             "binding_revision": 1, "authority_revision": 1, "boot_id": "b1",
             "session_id": "s1", "effective_at_utc": "2026-12-18T00:00:00.000Z"}
    value.update(over)
    return value


class Live:
    """A controllable stand-in for ``live_authority`` with the same contract."""

    def __init__(self, value=_DEFAULT):
        self.value = live() if value is _DEFAULT else value
        self.calls = 0

    def __call__(self, node_id):
        self.calls += 1
        return self.value


class Guard:
    """A test-owned stand-in for the authority ordering guard.

    The real guard is exercised by ``tests/test_f02_g01_ordering.py``; here the controls are
    about correspondence, so this one holds nothing and simply has to be present.
    """

    def __init__(self):
        self.entries = 0

    def __call__(self):
        import contextlib

        @contextlib.contextmanager
        def _held():
            self.entries += 1
            yield None

        return _held()


def run_ingest(root, raw, *, authorization, reader, live_reader=None, guard=None,
               capacity=4):
    """Submit one frame to an OPERATIONAL executor and return the outcome."""
    with SimulationExecutor(root, environment=BROKER_ENV, capacity=capacity,
                            require_g01_authorization=True,
                            g01_binding_reader=reader,
                            g01_live_authority_reader=live_reader or Live(),
                            g01_ordering_guard=guard or Guard()) as executor:
        return executor.submit_ingest(
            IngressBytes(raw), principal=_principal(),
            authorization=authorization).result(timeout=30)


def _principal():
    from iot.f02_sessions import SyntheticPrincipal

    return SyntheticPrincipal(BROKER_ENV, PRINCIPAL, 1)


# --------------------------------------------------------------------------- #
# CP01 — correspondence inside the transaction
# --------------------------------------------------------------------------- #
def test_a_corresponding_delivery_is_admitted_and_reports_its_correspondence(world):
    raw = frame()
    reader = Reader()
    outcome = run_ingest(world["root"], raw, authorization=seal(raw), reader=reader)
    assert outcome.disposition == "accepted", outcome.reason
    report = outcome.correspondence
    assert report["correspondence"] == "MATCHED"
    assert report["resource"] == "MATCHED"
    assert report["g01_binding"] == "MATCHED"
    assert {"node_id", "principal_ref", "credential_version", "binding_revision",
            "session_id", "boot_id", "farm", "plot"} <= set(report["fields"])
    assert counts(world["root"]) == {"observations": 1, "attempts": 1}


def test_the_operational_executor_refuses_a_delivery_without_an_authorization(world):
    with SimulationExecutor(world["root"], environment=BROKER_ENV,
                            require_g01_authorization=True,
                            g01_binding_reader=Reader(), g01_live_authority_reader=Live(),
                            g01_ordering_guard=Guard()) as executor:
        with pytest.raises(ProvisioningError, match="sealed G01 authorization"):
            executor.submit_ingest(IngressBytes(frame()), principal=_principal())
    assert counts(world["root"]) == {"observations": 0, "attempts": 0}


def test_an_operational_executor_cannot_be_opened_without_a_reader(world):
    with pytest.raises(ProvisioningError, match="G01 binding reader"):
        SimulationExecutor(world["root"], environment=BROKER_ENV,
                           require_g01_authorization=True)


def test_an_operational_executor_cannot_be_opened_without_the_live_reader(world):
    """GC-S17-R1: the live F03 revalidation is not optional either."""
    with pytest.raises(ProvisioningError, match="live F03 authority reader"):
        SimulationExecutor(world["root"], environment=BROKER_ENV,
                           require_g01_authorization=True,
                           g01_binding_reader=Reader())


def test_an_operational_executor_cannot_be_opened_without_the_ordering_guard(world):
    with pytest.raises(ProvisioningError, match="authority ordering guard"):
        SimulationExecutor(world["root"], environment=BROKER_ENV,
                           require_g01_authorization=True,
                           g01_binding_reader=Reader(), g01_live_authority_reader=Live())


def test_an_authorization_sealed_for_other_bytes_is_refused(world):
    authorized = frame(sequence=0, event_id="e-authorized")
    other = frame(sequence=1, event_id="e-other")
    outcome = run_ingest(world["root"], other, authorization=seal(authorized),
                         reader=Reader())
    assert outcome.disposition == "rejected"
    assert outcome.reason == "not_authorized"
    assert "frame_sha256" in outcome.refusal_detail
    assert counts(world["root"]) == {"observations": 0, "attempts": 0}


def test_a_binding_revision_mismatch_is_refused_in_the_transaction(world):
    raw = frame()
    outcome = run_ingest(world["root"], raw,
                         authorization=seal(raw, binding_revision=2), reader=Reader())
    assert outcome.disposition == "rejected"
    assert outcome.reason == "not_authorized"
    assert "binding_revision" in outcome.refusal_detail
    assert counts(world["root"]) == {"observations": 0, "attempts": 0}


def test_a_contradictory_resource_scope_is_refused_before_any_protected_effect(world):
    """Each authority is internally valid; only their disagreement is refused.

    G01 authorized farm-2/plot-1, F02's own channel grant is still farm-1/plot-1 at the
    same node and revision. Neither is stale, and previously nothing compared them.
    """
    raw = frame()
    outcome = run_ingest(world["root"], raw,
                         authorization=seal(raw, farm="farm-2"), reader=Reader())
    assert outcome.disposition == "rejected"
    assert outcome.reason == "not_authorized"
    assert "farm" in outcome.refusal_detail
    assert counts(world["root"]) == {"observations": 0, "attempts": 0}

    # the same frame with the scope the channel grant actually has IS admitted, so the
    # refusal above is the contradiction and not a dead ingress
    good = run_ingest(world["root"], frame(sequence=1, event_id="e-after"),
                      authorization=seal(frame(sequence=1, event_id="e-after")),
                      reader=Reader())
    assert good.disposition == "accepted"
    assert counts(world["root"])["observations"] == 1


def test_a_durable_binding_at_another_revision_is_refused(world):
    raw = frame()
    outcome = run_ingest(world["root"], raw, authorization=seal(raw),
                         reader=Reader(binding_row(authority_revision=9)))
    assert outcome.disposition == "rejected"
    assert outcome.reason == "not_authorized"
    assert "authority_revision" in outcome.refusal_detail
    assert counts(world["root"]) == {"observations": 0, "attempts": 0}


def test_a_missing_durable_binding_is_refused(world):
    raw = frame()
    outcome = run_ingest(world["root"], raw, authorization=seal(raw), reader=Reader(None))
    assert outcome.disposition == "rejected"
    assert outcome.reason == "not_authorized"
    assert "g01_binding" in outcome.refusal_detail
    assert counts(world["root"]) == {"observations": 0, "attempts": 0}


def test_an_authority_read_failure_fails_closed(world):
    """The S16 hole, closed: an unexpected failure is a refusal, never a pass."""
    class Broken:
        def __call__(self, node_id):
            raise RuntimeError("authority store unavailable")

    raw = frame()
    outcome = run_ingest(world["root"], raw, authorization=seal(raw), reader=Broken())
    assert outcome.disposition == "rejected"
    assert outcome.reason == "not_authorized"
    assert "g01_binding" in outcome.refusal_detail
    assert counts(world["root"]) == {"observations": 0, "attempts": 0}


def test_a_telemetry_authorization_cannot_authorize_a_heartbeat(world):
    raw = frame(kind="heartbeat")
    outcome = run_ingest(world["root"], raw,
                         authorization=seal(raw, kind="telemetry"), reader=Reader())
    assert outcome.disposition == "rejected"
    assert outcome.reason == "not_authorized"
    assert "resource_kind" in outcome.refusal_detail
    assert counts(world["root"]) == {"observations": 0, "attempts": 0}


def test_a_heartbeat_is_admitted_and_reports_scope_not_applicable(world):
    raw = frame(kind="heartbeat", sequence=0, event_id="h-0")
    outcome = run_ingest(world["root"], raw, authorization=seal(raw, kind="heartbeat"),
                         reader=Reader())
    assert outcome.disposition == "accepted", outcome.reason
    assert outcome.correspondence["resource"] == "NOT_APPLICABLE(kind=heartbeat)"
    assert outcome.correspondence["tenant"] == "F02_OWNED"


def test_a_telemetry_authorization_without_an_authorized_plot_is_refused_at_seal():
    raw = frame()
    with pytest.raises(AuthorizationRefused, match="resource_scope"):
        seal_from_receipt(receipt(plot=None), environment=BROKER_ENV, raw=raw,
                          resource_kind="telemetry")


def test_a_sealed_authorization_cannot_be_constructed_directly():
    with pytest.raises(AuthorizationRefused, match="seal"):
        G01DeviceAuthorization(
            environment=BROKER_ENV, node_id=NODE, principal_ref=PRINCIPAL,
            binding_id="dbind-test",
            credential_id=CREDENTIAL_ID, credential_version=1, binding_revision=1,
            authority_revision=1, boot_id="b1", session_id="s1", farm=FARM, plot=PLOT,
            resource_kind="telemetry", frame_sha256="0" * 64, attestation_id="att")


def test_replay_cannot_produce_a_second_protected_effect(world):
    raw = frame()
    first = run_ingest(world["root"], raw, authorization=seal(raw), reader=Reader())
    assert first.disposition == "accepted"
    second = run_ingest(world["root"], raw, authorization=seal(raw), reader=Reader())
    assert second.disposition == "duplicate"
    assert second.receipt == first.receipt
    assert counts(world["root"]) == {"observations": 1, "attempts": 2}


def test_the_legacy_non_operational_ingest_path_is_unchanged(tmp_path):
    """Bounded simulation consumers keep their contract: no G01 authorization is involved.

    The legacy executor runs in the ``sim`` environment and refuses to open over a store
    provisioned for another one, so this control provisions its own: the point is that the
    *unchanged* consumer path still works, without a reader and without a sealed
    authorization.
    """
    from f04_test_support import ENVIRONMENT, ingress_executor
    from iot.f02_sessions import SyntheticPrincipal

    root = L.provision(tmp_path, name="f02-legacy", environment=ENVIRONMENT)
    L.open_session(root, environment=ENVIRONMENT)
    raw = frame(environment=ENVIRONMENT)
    with ingress_executor(root) as executor:
        outcome = executor.submit_ingest(
            IngressBytes(raw),
            principal=SyntheticPrincipal(ENVIRONMENT, PRINCIPAL, 1)).result(timeout=30)
    assert outcome.disposition == "accepted", outcome.reason
    assert outcome.correspondence is None
    assert counts(root)["observations"] == 1


# --------------------------------------------------------------------------- #
# CP02 — ordering at the mutation boundary, with real barriers
# --------------------------------------------------------------------------- #
def test_a_g01_revocation_committed_while_the_delivery_is_paused_refuses_it(world, g01):
    """The linearization rule, direction 1, with the REAL G01 store.

    The delivery is paused inside F02's write transaction, at the statement that re-reads
    the G01 binding. The Owner revokes the binding while it is paused. The read that then
    runs observes the revocation, and the delivery produces no protected effect.
    """
    import services.g01.device_authority as device_authority

    raw = frame()
    authorization = seal(raw, binding_id=g01["binding"]["binding_id"])
    real = device_authority.binding_for
    paused = {"entered": threading.Event(), "release": threading.Event()}

    def pausing_reader(node_id):
        paused["entered"].set()
        assert paused["release"].wait(20), "the paused delivery was never released"
        return real(node_id)

    result = {}

    def deliver():
        result["outcome"] = run_ingest(world["root"], raw, authorization=authorization,
                                       reader=pausing_reader)

    thread = threading.Thread(target=deliver, name="paused-delivery")
    thread.start()
    assert paused["entered"].wait(20), "the delivery never reached the boundary"

    device_authority.revoke_binding(g01["owner"]["actor"], g01["binding"]["binding_id"],
                                    reason="gc-s17 in-flight revocation")
    paused["release"].set()
    thread.join(30)
    assert not thread.is_alive(), "the paused delivery never completed"

    outcome = result["outcome"]
    assert outcome.disposition == "rejected", outcome.reason
    assert outcome.reason == "not_authorized"
    assert "g01_binding" in outcome.refusal_detail
    assert counts(world["root"]) == {"observations": 0, "attempts": 0}


def test_a_revocation_after_an_admitted_delivery_is_ordered_after_it(world, g01):
    """Direction 2: the operation committed first, so the revocation applies afterwards."""
    import services.g01.device_authority as device_authority

    first = frame(sequence=0, event_id="e-before")
    admitted = run_ingest(world["root"], first,
                          authorization=seal(first, binding_id=g01["binding"]["binding_id"]),
                          reader=device_authority.binding_for)
    assert admitted.disposition == "accepted"

    device_authority.revoke_binding(g01["owner"]["actor"], g01["binding"]["binding_id"],
                                    reason="gc-s17 post-admission revocation")

    second = frame(sequence=1, event_id="e-after")
    refused = run_ingest(world["root"], second,
                         authorization=seal(second, binding_id=g01["binding"]["binding_id"]),
                         reader=device_authority.binding_for)
    assert refused.disposition == "rejected"
    assert refused.reason == "not_authorized"
    assert "g01_binding" in refused.refusal_detail
    assert counts(world["root"])["observations"] == 1


def test_the_real_g01_reader_contract_is_the_one_the_boundary_uses(g01):
    """The keys the boundary reads are the keys the accepted G01 reader returns."""
    import services.g01.device_authority as device_authority

    row = device_authority.binding_for(NODE)
    assert isinstance(row, dict)
    for key in ("binding_id", "node_id", "farm", "plot", "device_id", "credential_id",
                "binding_revision", "authority_revision"):
        assert key in row, key
