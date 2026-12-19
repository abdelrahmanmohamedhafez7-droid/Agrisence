"""CP01 (a): operational authority on the accepted registries.

The finding was that ``agrisense/model_lifecycle.py`` and ``services/core_component_registry.py``
exposed in-process mutators with no principal at all, so every guarantee rested on the HTTP
boundary. The correction Central accepted is the *closed* one: an actor admitted by the accepted G01
authority for ``assets:write``, or an explicitly isolated offline maintenance grant, or a refusal.
There is no optional parameter whose absence grants access.

These controls lead with the refusal, because a fail-open control cannot be detected by watching it
succeed.
"""
from __future__ import annotations

import json

import pytest

from services import core_component_registry as core
from services.g01.operational_authority import (MaintenanceGrant, OperationalAuthorityError,
                                                require_operational)
from tests.g06 import _support as support


def _snapshot(sandbox):
    return (sandbox.registry_path.read_bytes(), len(support.history_rows(sandbox)),
            len(support.audit_rows(sandbox)))


# --------------------------------------------------------------------------- #
# refusal: nothing moves without authority
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("operation,target,call", [
    ("rule.register", "rule1/g06_v1",
     lambda sandbox, spec: core.register("rule1", "g06_v1", spec)),
    ("rule.activate", "rule1/team_v1_2_4", lambda sandbox, spec: core.activate("rule1", "team_v1_2_4")),
    ("rule.rollback", "rule2/rule2_comprehensive_v2", lambda sandbox, spec: core.rollback("rule2")),
    ("rule.remove", "rule1/g06_v1", lambda sandbox, spec: core.remove("rule1", "g06_v1")),
])
def test_a_mutator_with_no_authority_argument_refuses_and_changes_nothing(
        sandbox, operation, target, call):
    """The historical failure mode was a mutator that simply worked when called bare."""
    spec = support.register(sandbox, "g06_v1")
    before = _snapshot(sandbox)
    with pytest.raises(OperationalAuthorityError) as refused:
        call(sandbox, spec)
    assert refused.value.code == "AUTHORITY_REQUIRED"
    assert refused.value.detail.startswith(f"{operation} on {target}")
    assert _snapshot(sandbox) == before


def test_the_refusal_code_names_the_operation_and_the_target_it_protected(sandbox):
    with pytest.raises(OperationalAuthorityError) as refused:
        require_operational(operation="rule.activate", target="rule1/g06_v1", actor=None)
    assert refused.value.code == "AUTHORITY_REQUIRED"
    assert "rule1/g06_v1" in refused.value.detail
    # the message must not hint that some other argument grants access
    assert "grant" in refused.value.detail


def test_an_actor_that_is_not_a_verified_session_is_refused(sandbox):
    """A string is not a principal. Only G01's own resolver can turn a credential into one."""
    spec = support.register(sandbox, "g06_v1")
    before = _snapshot(sandbox)
    with pytest.raises(OperationalAuthorityError) as refused:
        core.register("rule1", "g06_v1", spec, actor="a-name-i-typed-myself")
    assert refused.value.code in {"AUTHORITY_NOT_HELD", "AUTHORITY_UNAVAILABLE"}
    assert _snapshot(sandbox) == before


def test_a_forged_grant_object_is_not_a_grant(sandbox):
    """A capability that can be constructed by a caller is not a capability."""
    spec = support.register(sandbox, "g06_v1")
    forged = {"mode": "offline-maintenance", "grant_id": "mnt-forged", "operation": "rule.register",
              "target": "rule1/g06_v1"}
    with pytest.raises(OperationalAuthorityError) as refused:
        core.register("rule1", "g06_v1", spec, maintenance=forged)
    assert refused.value.code == "MAINTENANCE_GRANT_INVALID"
    assert support.history_rows(sandbox) == []


# --------------------------------------------------------------------------- #
# the isolated offline capability, and its own boundaries
# --------------------------------------------------------------------------- #
def test_offline_maintenance_requires_the_switch_to_be_set_deliberately():
    with pytest.raises(OperationalAuthorityError) as refused:
        with support.maintenance("rule.register", "rule1/x", enabled=False):
            pass
    assert refused.value.code == "MAINTENANCE_NOT_ENABLED"


def test_offline_maintenance_is_refused_on_a_production_deployment():
    with pytest.raises(OperationalAuthorityError) as refused:
        with support.maintenance("rule.register", "rule1/x", deployment="production"):
            pass
    assert refused.value.code == "MAINTENANCE_REFUSED_ON_PRODUCTION"


def test_offline_maintenance_must_declare_why_it_exists():
    with pytest.raises(OperationalAuthorityError) as refused:
        with support.maintenance("rule.register", "rule1/x", reason="x"):
            pass
    assert refused.value.code == "MAINTENANCE_REASON_REQUIRED"


def test_a_grant_is_single_use_and_bound_to_one_operation_and_target(sandbox):
    with support.maintenance("rule.register", "rule1/g06_v1") as grant:
        reused = grant
        with pytest.raises(OperationalAuthorityError) as wrong_target:
            grant.validate(operation="rule.register", target="rule1/other")
        assert wrong_target.value.code == "MAINTENANCE_GRANT_MISMATCH"
        grant.validate(operation="rule.register", target="rule1/g06_v1")
        with pytest.raises(OperationalAuthorityError) as second_use:
            grant.validate(operation="rule.register", target="rule1/g06_v1")
        assert second_use.value.code == "MAINTENANCE_GRANT_REUSED"
    assert isinstance(reused, MaintenanceGrant)
    assert support.audit_rows(sandbox)[0]["reason"] == "g06 control: offline activation"


def test_an_authorized_isolated_activation_records_the_authority_it_used(sandbox):
    """The grant is not a bypass: it is a *declared* mode, and the history row says which one."""
    support.authorized_register(sandbox, "g06_v1")
    assert core.selected("rule1")[0] == "team_v1_2_4"        # registered, not active
    support.authorized_activate(sandbox, "g06_v1")
    assert core.selected("rule1")[0] == "g06_v1"

    rows = support.history_rows(sandbox)
    assert [row["operation"] for row in rows] == ["register", "activate"]
    for row in rows:
        assert row["authority_mode"] == "offline-maintenance"
        assert row["authority_grant"].startswith("mnt-")
        assert row["authority_principal"] is None            # a grant has no principal
        assert row["backup"]
    assert len({row["authority_grant"] for row in rows}) == 2  # one grant per mutation
    audit = support.audit_rows(sandbox)
    assert {row["grant_id"] for row in audit} == {row["authority_grant"] for row in rows}
    assert all(row["operation"] in {"rule.register", "rule.activate"} for row in audit)


def test_the_whole_activation_history_is_conserved_and_replayable(sandbox):
    """Every operation leaves one row, and the row's backup really is the prior registry."""
    support.authorized_register(sandbox, "g06_v1")
    support.authorized_activate(sandbox, "g06_v1")
    support.authorized_rollback(sandbox)

    rows = support.history_rows(sandbox)
    assert [row["operation"] for row in rows] == ["register", "activate", "rollback"]
    active_chain = []
    for row in rows:
        backup = sandbox.root / row["backup"]
        assert backup.is_file(), row
        state = json.loads(backup.read_text(encoding="utf-8"))
        assert state["active"]["rule1"] in state["components"]["rule1"]
        active_chain.append(state["active"]["rule1"])
    # register -> prior state, activate -> still the builtin, rollback -> the plugin it replaced
    assert active_chain == ["team_v1_2_4", "team_v1_2_4", "g06_v1"]
    assert core.selected("rule1")[0] == "team_v1_2_4"
    assert core.status()["previous_active"]["rule1"] == "g06_v1"
    assert len({"register", "activate", "rollback"} & {row["operation"] for row in rows}) == 3


def test_an_operational_actor_is_accepted_by_the_same_gate_as_the_grant(sandbox):
    """The actor path is the accepted G01 authority, exercised with a real session."""
    from api.app import app
    from tests.g01_test_support import authenticated_client, token

    authenticated_client(app)                # a real login against a private authority allocation
    spec = support.register(sandbox, "g06_v1")
    core.register("rule1", "g06_v1", spec, actor=token())
    core.activate("rule1", "g06_v1", actor=token())
    rows = support.history_rows(sandbox)
    assert [row["authority_mode"] for row in rows] == ["operator-authority"] * 2
    assert rows[0]["authority_principal"].startswith("usr-")
    assert rows[0]["authority_grant"] is None
    # the same authorization system as the grant path: G01's matrix, not a second one
    assert rows[0]["operation"] == "register" and core.selected("rule1")[0] == "g06_v1"
