"""CP01-R1: the maintenance capability is an identity, not a shape.

Central reproduced this bypass directly:

    grant = MaintenanceGrant(operation=..., target=..., reason=..., audit_path=...)
    require_operational(..., maintenance=grant)      # accepted, with no switch and no issuance

A capability that a caller can construct is not a capability. The correction keeps exactly one
authority system (the accepted G01 matrix, plus this locally issued offline capability) and makes
issuance an identity that cannot be minted:

* only `offline_maintenance()` issues, with a module-private issuer sentinel and a per-grant nonce
  written into the maintenance ledger;
* the grant must find *its own* issuance row, in *this* process, with its own nonce;
* isolation is re-checked at consumption (switch on, non-production), so a grant cannot outlive the
  environment it was issued in;
* it expires;
* consumption is atomic and single-use, and an abandoned or already-consumed grant cannot be revived.

Every control asserts the same second thing: **no protected mutation happened**.
"""
from __future__ import annotations

import time

import pytest

from services import core_component_registry as core
from services.g01.operational_authority import (GRANT_TTL_S, MaintenanceGrant, OperationalAuthorityError,
                                                offline_maintenance, require_operational)
from tests.g06 import _support as support


def _state(sandbox) -> tuple:
    return (sandbox.registry_path.read_bytes(), len(support.history_rows(sandbox)))


def _forged(sandbox, operation="rule.register", target="rule1/g06_v1") -> MaintenanceGrant:
    """The exact object Central constructed by hand."""
    return MaintenanceGrant(operation=operation, target=target,
                            reason="forged capability", audit_path=sandbox.audit)


# --------------------------------------------------------------------------- #
# a constructed instance is not an issued capability
# --------------------------------------------------------------------------- #
def test_a_directly_constructed_grant_is_unissued_and_changes_nothing(sandbox):
    spec = support.register(sandbox, "g06_v1")
    before = _state(sandbox)
    with pytest.raises(OperationalAuthorityError) as refused:
        core.register("rule1", "g06_v1", spec, maintenance=_forged(sandbox))
    assert refused.value.code == "MAINTENANCE_GRANT_UNISSUED"
    assert _state(sandbox) == before


def test_a_constructed_grant_is_refused_even_with_the_switch_on_and_a_non_production_host(sandbox):
    """The reproduction's exact conditions: switch set, deployment not production, no issuance."""
    spec = support.register(sandbox, "g06_v1")
    before = _state(sandbox)
    with support.maintenance("rule.register", "rule1/g06_v1", enabled=True) as issued:
        assert issued is not None                     # an honest grant exists in this process
        with pytest.raises(OperationalAuthorityError) as refused:
            core.register("rule1", "g06_v1", spec, maintenance=_forged(sandbox))
        assert refused.value.code == "MAINTENANCE_GRANT_UNISSUED"
        # the honest grant was not consumed by the impostor's attempt
        assert issued._used is False
    assert _state(sandbox) == before


def test_a_copy_of_a_genuine_grant_is_not_the_genuine_grant(sandbox):
    spec = support.register(sandbox, "g06_v1")
    with support.maintenance("rule.register", "rule1/g06_v1") as issued:
        copy = MaintenanceGrant(operation=issued.operation, target=issued.target,
                                reason=issued.reason, audit_path=issued.audit_path)
        copy.grant_id, copy.nonce = issued.grant_id, issued.nonce   # the strongest possible forgery
        with pytest.raises(OperationalAuthorityError) as refused:
            core.register("rule1", "g06_v1", spec, maintenance=copy)
        assert refused.value.code == "MAINTENANCE_GRANT_UNISSUED"
        assert support.history_rows(sandbox) == []


# --------------------------------------------------------------------------- #
# isolation and validity are re-checked where the mutation actually happens
# --------------------------------------------------------------------------- #
def test_a_grant_issued_offline_cannot_be_consumed_after_the_switch_is_removed(sandbox):
    spec = support.register(sandbox, "g06_v1")
    import os

    with support.maintenance("rule.register", "rule1/g06_v1") as issued:
        previous = os.environ.pop("AGRISENSE_OFFLINE_MAINTENANCE", None)
        try:
            with pytest.raises(OperationalAuthorityError) as refused:
                core.register("rule1", "g06_v1", spec, maintenance=issued)
            assert refused.value.code == "MAINTENANCE_NOT_ENABLED"
        finally:
            if previous is not None:
                os.environ["AGRISENSE_OFFLINE_MAINTENANCE"] = previous
    assert support.history_rows(sandbox) == []


def test_a_grant_issued_offline_cannot_be_consumed_on_a_production_deployment(sandbox):
    import os

    spec = support.register(sandbox, "g06_v1")
    with support.maintenance("rule.register", "rule1/g06_v1") as issued:
        os.environ["AGRISENSE_DEPLOYMENT"] = "production"
        try:
            with pytest.raises(OperationalAuthorityError) as refused:
                core.register("rule1", "g06_v1", spec, maintenance=issued)
            assert refused.value.code == "MAINTENANCE_REFUSED_ON_PRODUCTION"
        finally:
            os.environ.pop("AGRISENSE_DEPLOYMENT", None)
    assert support.history_rows(sandbox) == []


def test_an_issued_grant_expires(sandbox):
    spec = support.register(sandbox, "g06_v1")
    with support.maintenance("rule.register", "rule1/g06_v1") as issued:
        assert issued.expires_epoch > time.time()
        issued.expires_epoch = time.time() - 1        # the bound is real, not decorative
        with pytest.raises(OperationalAuthorityError) as refused:
            core.register("rule1", "g06_v1", spec, maintenance=issued)
        assert refused.value.code == "MAINTENANCE_GRANT_EXPIRED"
    assert GRANT_TTL_S > 0
    assert support.history_rows(sandbox) == []


def test_consumption_is_single_use_and_atomic(sandbox):
    spec = support.register(sandbox, "g06_v1")
    with support.maintenance("rule.register", "rule1/g06_v1") as issued:
        core.register("rule1", "g06_v1", spec, maintenance=issued)
        assert len(support.history_rows(sandbox)) == 1
        with pytest.raises(OperationalAuthorityError) as refused:
            core.activate("rule1", "g06_v1", maintenance=issued)
        assert refused.value.code == "MAINTENANCE_GRANT_REUSED"
    assert len(support.history_rows(sandbox)) == 1     # the second attempt changed nothing
    events = [row.get("event") for row in support.audit_rows(sandbox)]
    assert events.count("issued") == 1
    assert events.count("consumed") == 1


def test_an_abandoned_grant_cannot_be_revived(sandbox):
    spec = support.register(sandbox, "g06_v1")
    holder = {}
    with support.maintenance("rule.register", "rule1/g06_v1") as issued:
        holder["grant"] = issued                       # opened and closed without being used
    assert [row.get("event") for row in support.audit_rows(sandbox)] == ["issued", "abandoned"]
    with pytest.raises(OperationalAuthorityError) as refused:
        core.register("rule1", "g06_v1", spec, maintenance=holder["grant"])
    assert refused.value.code == "MAINTENANCE_GRANT_ABANDONED"
    assert support.history_rows(sandbox) == []


def test_a_grant_is_bound_to_one_operation_and_one_target(sandbox):
    support.register(sandbox, "g06_v1")
    support.register(sandbox, "g06_v2")
    with support.maintenance("rule.register", "rule1/g06_v1") as issued:
        with pytest.raises(OperationalAuthorityError) as retargeted:
            core.register("rule1", "g06_v2", support.register(sandbox, "g06_v2"),
                          maintenance=issued)
        assert retargeted.value.code == "MAINTENANCE_GRANT_MISMATCH"
        with pytest.raises(OperationalAuthorityError) as wrong_operation:
            core.activate("rule1", "team_v1_2_4", maintenance=issued)
        assert wrong_operation.value.code == "MAINTENANCE_GRANT_MISMATCH"
    assert support.history_rows(sandbox) == []


# --------------------------------------------------------------------------- #
# failed issuance grants nothing and leaves nothing behind
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("kwargs,code", [
    ({"enabled": False}, "MAINTENANCE_NOT_ENABLED"),
    ({"deployment": "production"}, "MAINTENANCE_REFUSED_ON_PRODUCTION"),
    ({"reason": "short"}, "MAINTENANCE_REASON_REQUIRED"),
])
def test_a_failed_issuance_produces_no_grant_no_audit_row_and_no_mutation(sandbox, kwargs, code):
    spec = support.register(sandbox, "g06_v1")
    before = _state(sandbox)
    with pytest.raises(OperationalAuthorityError) as refused:
        with support.maintenance("rule.register", "rule1/g06_v1", **kwargs):
            pytest.fail("a refused issuance must not yield a grant")
    assert refused.value.code == code
    assert support.audit_rows(sandbox) == []
    assert _state(sandbox) == before
    # and the object that would have carried the capability never came into being
    assert spec.is_file()


def test_the_ledger_records_the_issuance_and_the_consumption_of_a_real_grant(sandbox):
    support.authorized_register(sandbox, "g06_v1")
    rows = support.audit_rows(sandbox)
    assert [row["event"] for row in rows] == ["issued", "consumed"]
    assert rows[0]["reason"] == "g06 control: offline activation"
    assert rows[0]["grant_id"] == rows[1]["grant_id"]
    assert rows[1]["operation"] == "rule.register"
    assert rows[1]["target"] == "rule1/g06_v1"
    assert len({row["nonce"] for row in rows}) == 1


def test_the_operator_path_still_needs_no_capability_at_all(sandbox):
    """The correction must not turn the actor path into a capability path (or vice versa)."""
    from api.app import app
    from tests.g01_test_support import authenticated_client, token

    authenticated_client(app)
    spec = support.register(sandbox, "g06_v1")
    core.register("rule1", "g06_v1", spec, actor=token())
    row = support.history_rows(sandbox)[0]
    assert row["authority_mode"] == "operator-authority"
    assert row["authority_grant"] is None
    assert support.audit_rows(sandbox) == []          # the offline ledger is not involved
