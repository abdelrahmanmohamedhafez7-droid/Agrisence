"""GC-S16 §2 — one delivery, one authorized operation, in every authority.

What Central found in S15
------------------------
``test_operational_gateway_g01`` advanced F03 to binding revision 2, re-granted G01 at
revision 2, then published a frame that still carried ``binding_revision=1`` and read the
resulting admission as "recovery". Nothing was wrong with either authority in isolation:

* F02 compared the frame with the session *it* had pinned, which was opened at revision 1;
* G01 compared its ownership grant with the F03 live authority, both of which were at 2.

The wire claim was never compared with either. So the delivery was admitted while naming a
revision no authority had authorized, and the two counters agreed only by never meeting.
"Revision 2 == revision 2" was never the claim; the claim was that the *frame* is at the
revision the *gate* authorized, and it was not.

What is enforced now
-------------------
``services.g01.connected_ingress.require_authoritative_correspondence`` compares, before the
consumer boundary and therefore before any protected mutation:

    wire node / boot / session / binding revision
      vs. the G01 admission receipt (which is derived from the F03 live authority)
      vs. F02's own transactional authority (``session_authority``, read through the
          accepted ``SimulationExecutor.authorize_session``, which reads and commits
          nothing)

Only same-named, same-domain identities are compared. G01's ``authority_revision`` is a
grant revision, F02's ``credential_version`` is a credential-row version, and F02's
``binding_revision`` is the node binding revision: they are compared only with their own
counterpart, never used as a proxy for one another.

Honest scope of this module
---------------------------
The first group drives the comparison function directly (a unit control: it proves the
decision, not the wiring). The second group drives the *operational* gateway process over
the real broker, which is where the wiring and the pre-mutation ordering are observable.
The scope half of §3 is reported as ``NOT_COMPARED`` here, with the reason: F02 resolves a
channel's farm/plot only inside its ingest transaction and exposes no pre-commit
projection, so the gate cannot compare the two scopes before the effect. That limitation is
asserted explicitly rather than papered over with an equality that was never checked.
"""
from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest

from f04_broker_support import requires_broker
from f04_test_support import NODE
#: The operational world is S15's own accepted fixture, reused rather than re-derived:
#: a second copy is a second chance for the two gates to drift apart.
from test_operational_gateway_g01 import operational_world  # noqa: F401
import f04_lifecycle_support as L
from services.g01.connected_ingress import (
    ConnectedIngressRefused,
    require_authoritative_correspondence,
)

BROKER_ENV = "broker"
FARM = "farm-1"
PLOT = "plot-1"
PRINCIPAL = "principal"


@pytest.fixture(autouse=True)
def _fresh_attestation_authority():
    from iot.f04_principal import _reset_attestation_verifier_for_tests

    _reset_attestation_verifier_for_tests()
    yield
    _reset_attestation_verifier_for_tests()


# --------------------------------------------------------------------------- #
# Unit: the comparison itself
# --------------------------------------------------------------------------- #
def _receipt(**over):
    """A receipt with the shape the gate actually returns (fields used here only)."""
    receipt = {
        "node_id": NODE,
        "device_id": PRINCIPAL,
        "principal_ref": PRINCIPAL,
        "credential_version": 2,
        "authority_revision": 4,
        "binding_revision": 2,
        "farm": FARM,
        "plot": PLOT,
        "admission": {"boot_id": "b2", "session_id": "s2"},
    }
    receipt.update(over)
    return receipt


def _frame(**over):
    claim = {"node_id": NODE, "boot_id": "b2", "session_id": "s2",
             "binding_revision": 2}
    claim.update(over)
    return SimpleNamespace(**claim)


def _f02(**over):
    """F02's own authority snapshot: same field names as ``SessionAuthority``."""
    authority = {"node_id": NODE, "boot_id": "b2", "session_id": "s2",
                 "credential_version": 2, "binding_revision": 2}
    authority.update(over)
    return SimpleNamespace(**authority)


def _refusal(receipt, frame, **kwargs):
    with pytest.raises(ConnectedIngressRefused) as caught:
        require_authoritative_correspondence(receipt, frame, **kwargs)
    return caught.value


def test_a_matched_delivery_corresponds_in_every_authority():
    compared = require_authoritative_correspondence(
        _receipt(), _frame(), f02_authority=_f02())
    assert "binding_revision" in compared["fields"]
    assert {"boot_id", "session_id"} <= set(compared["fields"])
    assert {"f02.node_id", "f02.binding_revision", "f02.boot_id",
            "f02.session_id", "f02.credential_version"} <= set(compared["fields"])
    assert compared["scope"] == "NOT_COMPARED"


def test_the_s15_mismatched_revision_is_refused():
    """The exact S15 composition: F03/G01 at revision 2, the frame at revision 1."""
    refusal = _refusal(_receipt(), _frame(binding_revision=1))
    assert refusal.stage == "correspondence"
    assert refusal.reason.startswith("binding_revision")


def test_a_frame_ahead_of_the_authorized_revision_is_refused():
    refusal = _refusal(_receipt(), _frame(binding_revision=3))
    assert refusal.stage == "correspondence"
    assert refusal.reason.startswith("binding_revision")


def test_a_frame_for_another_node_is_refused():
    refusal = _refusal(_receipt(), _frame(node_id="node-two"))
    assert refusal.stage == "correspondence"
    assert refusal.reason.startswith("node_id")


def test_a_frame_from_a_superseded_session_is_refused():
    """Same identity, stale session: the claim is not the authority's session."""
    refusal = _refusal(_receipt(), _frame(session_id="s1"))
    assert refusal.stage == "correspondence"
    assert refusal.reason.startswith("session_id")


def test_a_frame_from_a_superseded_boot_is_refused():
    refusal = _refusal(_receipt(), _frame(boot_id="b1"))
    assert refusal.stage == "correspondence"
    assert refusal.reason.startswith("boot_id")


def test_f02_authority_at_another_revision_is_refused():
    """The gate and the frame can agree and still not be what F02 will honour."""
    refusal = _refusal(_receipt(), _frame(), f02_authority=_f02(binding_revision=1))
    assert refusal.stage == "correspondence"
    assert refusal.reason.startswith("binding_revision")


def test_f02_authority_under_another_session_is_refused():
    refusal = _refusal(_receipt(), _frame(), f02_authority=_f02(session_id="s9"))
    assert refusal.stage == "correspondence"
    assert refusal.reason.startswith("session_id")


def test_f02_authority_under_another_credential_version_is_refused():
    refusal = _refusal(_receipt(), _frame(), f02_authority=_f02(credential_version=1))
    assert refusal.stage == "correspondence"
    assert refusal.reason.startswith("credential_version")


def test_a_contradictory_resource_scope_is_refused_when_f02_reports_one():
    refusal = _refusal(_receipt(), _frame(),
                       f02_authority=_f02(), f02_scope=("t1", "farm-2", "plot-1"))
    assert refusal.stage == "correspondence"
    assert refusal.reason.startswith("resource_scope")


def test_a_matched_resource_scope_is_reported_as_matched():
    compared = require_authoritative_correspondence(
        _receipt(), _frame(), f02_authority=_f02(),
        f02_scope=("t1", "FARM-1", "Plot-1"))
    assert compared["scope"] == "MATCHED"
    assert (compared["farm"], compared["plot"]) == (FARM, PLOT)


def test_the_scope_comparison_is_declared_unavailable_rather_than_assumed():
    """§3 limitation, asserted instead of hidden.

    F02 resolves a channel's tenant/farm/plot inside its ingest write transaction only
    (``f02_ingest._channel_scope``), and the accepted executor exposes no read-only
    projection of it. A caller that cannot obtain F02's resolution gets ``NOT_COMPARED``
    -- an explicit, inspectable statement that the two scopes were not compared, which is
    not the same thing as a pass.
    """
    compared = require_authoritative_correspondence(
        _receipt(), _frame(), f02_authority=_f02())
    assert compared["scope"] == "NOT_COMPARED"
    assert "farm" not in compared and "plot" not in compared


# --------------------------------------------------------------------------- #
# Operational: the running gateway process
# --------------------------------------------------------------------------- #
def _operational(world, client_id):
    """Start the supervised gateway and wait for its subscription."""
    import test_operational_gateway_g01 as OPW

    process = OPW._start(world, client_id=client_id)
    assert process.wait_for("BROKER_SUBSCRIPTIONS_READY", 25), process.observations
    return OPW, process


def _regrant_at_the_live_revision(world):
    """Re-grant G01 ownership at whatever revision F03 currently holds."""
    import services.g01.device_authority as device_authority
    import g01_operational_support as OP

    device_authority.revoke_binding(world["owner"]["actor"],
                                    world["binding"]["binding_id"],
                                    reason="s16 superseded by the live revision")
    return OP.grant_node(world["owner"]["actor"], node_id=NODE, farm=FARM, plot=PLOT)


@requires_broker
def test_the_s15_mismatched_revision_is_refused_by_the_running_gateway(
        operational_world):
    """S15's admitted "recovered" delivery is now refused, before any effect.

    The world is S15's own: F02 pinned at revision 1, F03 and the G01 grant advanced to
    revision 2, and the frame that S15 published carrying revision 1. S15 committed it.
    """
    import test_operational_gateway_g01 as OPW
    from f04_test_support import telemetry_frame
    from iot.f03_schema import admit_owned
    import g01_operational_support as OP

    world = operational_world
    with admit_owned(world["assignment"]) as connection:
        OP.record_live_authority(connection, node_id=NODE, device_id=PRINCIPAL,
                                 credential_id="cred-1", binding_revision=2,
                                 authority_revision=2)
    renewed = _regrant_at_the_live_revision(world)
    assert renewed["binding_revision"] == 2

    OPW, process = _operational(world, "s16-correspondence-mismatch")

    event_id = f"s16-corr-{uuid.uuid4().hex[:10]}"
    OPW._publish(world["run"], telemetry_frame(sequence=0, event_id=event_id,
                                              channel="temperature", unit="°C",
                                              environment=BROKER_ENV, revision=1),
                 f"agrisense/up/{NODE}")
    OPW._settle(2.5)

    # nothing was attempted and nothing was committed
    assert OPW._state(world["f02_root"])["attempts"] == []
    assert OPW._state(world["f02_root"])["observations"] == []
    assert process.process.poll() is None, "the gateway must stay alive, not crash"

    # and the same process refuses a revision-2 frame too: it matches the gate's revision
    # but claims the boot/session F03 does not hold (F03 is still at b1/s1 in this world),
    # and F02 holds no session at revision 2 either. The check is correspondence, not a
    # wire-revision filter.
    OPW._publish(world["run"], telemetry_frame(sequence=1, event_id=event_id + "-2",
                                              channel="temperature", unit="°C",
                                              environment=BROKER_ENV, revision=2,
                                              boot="b2", session="s2"),
                 f"agrisense/up/{NODE}")
    OPW._settle(2.5)
    assert OPW._state(world["f02_root"])["observations"] == []


@requires_broker
def test_a_real_renewal_is_admitted_and_a_stale_frame_is_not(operational_world):
    """The positive half: a delivery that names the authority that actually exists.

    F02 is advanced through its own lifecycle (new binding revision, new boot, new
    session), F03 records that boot and session at the same revision and the G01 grant is
    advanced to it, so the frame names an authority that actually exists. That delivery is admitted. The S15
    frame -- revision 1, the superseded session -- is refused by the same running process.
    """
    import test_operational_gateway_g01 as OPW
    from f04_test_support import telemetry_frame
    from iot.f03_schema import admit_owned
    import g01_operational_support as OP

    world = operational_world
    with admit_owned(world["assignment"]) as connection:
        OP.record_live_authority(connection, node_id=NODE, device_id=PRINCIPAL,
                                 credential_id="cred-1", binding_revision=2,
                                 authority_revision=2, boot_id="b2", session_id="s2")
    assert L.renew_binding(world["f02_root"]) == 2
    renewed = _regrant_at_the_live_revision(world)
    assert renewed["binding_revision"] == 2

    OPW, process = _operational(world, "s16-correspondence-renewal")

    stale = f"s16-corr-{uuid.uuid4().hex[:10]}"
    OPW._publish(world["run"], telemetry_frame(sequence=0, event_id=stale,
                                              channel="temperature", unit="°C",
                                              environment=BROKER_ENV, revision=1),
                 f"agrisense/up/{NODE}")
    OPW._settle(2.5)
    assert OPW._state(world["f02_root"])["observations"] == []

    good = f"s16-corr-{uuid.uuid4().hex[:10]}"
    OPW._publish(world["run"], telemetry_frame(sequence=1, event_id=good,
                                              channel="temperature", unit="°C",
                                              environment=BROKER_ENV, revision=2,
                                              boot="b2", session="s2"),
                 f"agrisense/up/{NODE}")
    accepted = OPW._wait_accepted(world["f02_root"], 1)
    assert [row[0] for row in accepted] == [good]

    # the committed effect is stamped with the revision the gate authorized, read from
    # the authoritative store rather than from the publish acknowledgement
    committed = OPW._state(world["f02_root"])["observations"]
    assert len(committed) == 1, committed
    assert committed[0][5] == 2, committed
    assert process.process.poll() is None


@requires_broker
def test_a_superseded_session_claim_is_refused_with_no_protected_effect(
        operational_world):
    """Same identity, stale session: the credential is valid and the node is right.

    ``session_override`` makes the frame claim the superseded session while every other
    claim is current. G01 authorizes the identity; the correspondence requirement refuses
    because F02 holds no authority for that session under the current revision.
    """
    import test_operational_gateway_g01 as OPW
    from f04_test_support import telemetry_frame
    from iot.f03_schema import admit_owned
    import g01_operational_support as OP

    world = operational_world
    with admit_owned(world["assignment"]) as connection:
        OP.record_live_authority(connection, node_id=NODE, device_id=PRINCIPAL,
                                 credential_id="cred-1", binding_revision=2,
                                 authority_revision=2)
    assert L.renew_binding(world["f02_root"]) == 2
    _regrant_at_the_live_revision(world)

    OPW, process = _operational(world, "s16-correspondence-session")

    event_id = f"s16-corr-{uuid.uuid4().hex[:10]}"
    OPW._publish(world["run"], telemetry_frame(sequence=0, event_id=event_id,
                                              channel="temperature", unit="°C",
                                              environment=BROKER_ENV, revision=2,
                                              boot="b2", session_override="s1"),
                 f"agrisense/up/{NODE}")
    OPW._settle(2.5)
    assert OPW._state(world["f02_root"])["attempts"] == []
    assert OPW._state(world["f02_root"])["observations"] == []
    assert process.process.poll() is None
