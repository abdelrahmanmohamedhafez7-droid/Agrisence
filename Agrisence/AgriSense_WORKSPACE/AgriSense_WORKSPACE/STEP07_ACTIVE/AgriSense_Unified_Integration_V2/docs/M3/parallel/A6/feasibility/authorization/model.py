"""ISOLATED_AUTHORIZATION_FEASIBILITY — NOT production authentication.

Source-compatible principal-to-resource model derived from the accepted F02
identity architecture:

  deployment (mode,environment) -> tenant -> plot (tenant,farm,plot)
  node -> tenant, credential_ref/principal_ref, binding_revision, grants
  sessions bind a device principal to credential/binding revision

A6 PROPOSED additions (shadow tables, never production):
  a6_g01_principal_scope : human/service principal membership + role + scope
  a6_g01_device_ownership: node ownership binding to tenant/farm/plot

Security properties under test:
  * server-trusted principal identity is a parameter of the decision boundary;
  * client-supplied tenant/farm/plot/node/resource identifiers are *claims*
    checked against authoritative stored state — they never grant authority;
  * every decision re-reads authoritative state (no cached permission);
  * denial is explicit, data is not returned, and state is not modified.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

ALLOW = "ALLOW"
DENY_UNAUTHENTICATED = "DENY_UNAUTHENTICATED"
DENY_MEMBERSHIP = "DENY_MEMBERSHIP"
DENY_ROLE = "DENY_ROLE"
DENY_SCOPE_SUBSTITUTION = "DENY_SCOPE_SUBSTITUTION"
DENY_CROSS_TENANT = "DENY_CROSS_TENANT"
DENY_DEVICE_OWNERSHIP = "DENY_DEVICE_OWNERSHIP"
DENY_DEVICE_REVOKED = "DENY_DEVICE_REVOKED"
DENY_RESOURCE_STATE = "DENY_RESOURCE_STATE"
DENY_INVALID_RELATIONSHIP = "DENY_INVALID_RELATIONSHIP"

ROLE_PERMISSIONS = {
    "owner": frozenset({"read", "write", "admin"}),
    "operator": frozenset({"read", "write"}),
    "viewer": frozenset({"read"}),
}


@dataclass(frozen=True)
class Principal:
    """Server-trusted authenticated identity, established outside this model."""
    principal_ref: str
    kind: str  # "human" | "service"
    authenticated: bool = True


@dataclass(frozen=True)
class ResourceClaim:
    """Client-supplied identifiers. Claims only; never authority."""
    tenant_id: str
    farm_key: str
    plot_key: str


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str
    detail: str = ""


def _deployment_active(conn, mode, env):
    return conn.execute(
        "SELECT 1 FROM iot_deployment WHERE mode=? AND environment=? AND status='active'", (mode, env)
    ).fetchone() is not None


def _tenant_active(conn, mode, env, tenant):
    return conn.execute(
        "SELECT 1 FROM iot_tenant WHERE mode=? AND environment=? AND tenant_id=? AND status='active'",
        (mode, env, tenant),
    ).fetchone() is not None


def _plot_tenant(conn, mode, env, tenant, farm, plot):
    return conn.execute(
        "SELECT 1 FROM iot_plot WHERE mode=? AND environment=? AND tenant_id=? AND farm_key=? AND plot_key=? "
        "AND status='active'", (mode, env, tenant, farm, plot)
    ).fetchone() is not None


def _membership(conn, mode, env, principal_ref, tenant, farm, plot):
    return conn.execute(
        "SELECT role,status FROM a6_g01_principal_scope WHERE mode=? AND environment=? AND principal_ref=? "
        "AND tenant_id=? AND farm_key=? AND plot_key=?",
        (mode, env, principal_ref, tenant, farm, plot),
    ).fetchone()


def authorize_resource(conn: sqlite3.Connection, principal: Principal | None,
                       claim: ResourceClaim, action: str, *, mode="simulation",
                       environment="a6lab") -> Decision:
    """Re-evaluate authoritative state for every decision (no cached grants)."""
    if principal is None or not principal.authenticated:
        return Decision(False, DENY_UNAUTHENTICATED, "no server-trusted authenticated principal")
    if action not in {"read", "write", "admin"}:
        return Decision(False, DENY_INVALID_RELATIONSHIP, f"unknown action {action!r}")
    if not _deployment_active(conn, mode, environment):
        return Decision(False, DENY_RESOURCE_STATE, "deployment inactive or absent")
    if not _tenant_active(conn, mode, environment, claim.tenant_id):
        return Decision(False, DENY_CROSS_TENANT, "claimed tenant is not active")
    if not _plot_tenant(conn, mode, environment, claim.tenant_id, claim.farm_key, claim.plot_key):
        # A farm/plot that exists under another tenant is a substitution attempt.
        elsewhere = conn.execute(
            "SELECT tenant_id FROM iot_plot WHERE mode=? AND environment=? AND farm_key=? AND plot_key=?",
            (mode, environment, claim.farm_key, claim.plot_key),
        ).fetchone()
        if elsewhere and elsewhere[0] != claim.tenant_id:
            return Decision(False, DENY_SCOPE_SUBSTITUTION,
                            f"plot belongs to tenant {elsewhere[0]!r}, not claimed {claim.tenant_id!r}")
        return Decision(False, DENY_RESOURCE_STATE, "plot is not active in the claimed tenant")
    membership = _membership(conn, mode, environment, principal.principal_ref,
                              claim.tenant_id, claim.farm_key, claim.plot_key)
    if membership is None:
        # Distinguish a principal with some membership in this tenant from one
        # with no relationship at all; both are denials.
        any_membership = conn.execute(
            "SELECT 1 FROM a6_g01_principal_scope WHERE mode=? AND environment=? AND principal_ref=? "
            "AND tenant_id=?", (mode, environment, principal.principal_ref, claim.tenant_id)
        ).fetchone()
        if any_membership:
            return Decision(False, DENY_SCOPE_SUBSTITUTION,
                            "principal membership does not cover the claimed farm/plot")
        return Decision(False, DENY_MEMBERSHIP, "no membership for claimed tenant/scope")
    role, status = membership
    if status != "active":
        return Decision(False, DENY_MEMBERSHIP, "membership is revoked")
    if action not in ROLE_PERMISSIONS.get(role, frozenset()):
        return Decision(False, DENY_ROLE, f"role {role!r} lacks {action!r}")
    return Decision(True, ALLOW, f"{principal.kind} {principal.principal_ref} {action} {claim.tenant_id}/{claim.farm_key}/{claim.plot_key}")


# R03-A finite supported-operation allowlist. Each entry derives the exact
# source-defined resource type and required grant kind; arbitrary operation
# strings never become authority.
SUPPORTED_DEVICE_OPERATIONS = {
    "pump_resource": {"resource_type": "pump", "grant_kind": "pump_resource"},
    "window_resource_a": {"resource_type": "window", "grant_kind": "window_resource", "window": "a"},
    "window_resource_b": {"resource_type": "window", "grant_kind": "window_resource", "window": "b"},
}

DENY_UNSUPPORTED_OPERATION = "DENY_UNSUPPORTED_OPERATION"
DENY_RESOURCE_BINDING = "DENY_RESOURCE_BINDING"
DENY_GRANT = "DENY_GRANT"


def canonical_resource_key(resource_type: str, farm: str, plot: str, window: str | None = None) -> str:
    """Exact source convention: pump v1:[farm,plot]; window vent_v1:[farm,plot,"a"|"b"]."""
    import json
    if not isinstance(farm, str) or not farm or not isinstance(plot, str) or not plot:
        raise ValueError("explicit nonempty farm/plot required")
    if resource_type == "pump":
        if window is not None:
            raise ValueError("pump cannot name a window")
        return "v1:" + json.dumps([farm, plot], ensure_ascii=False, separators=(",", ":"))
    if resource_type == "window":
        if window not in ("a", "b"):
            raise ValueError("window must be explicit 'a' or 'b'; windowless default is forbidden")
        return "vent_v1:" + json.dumps([farm, plot, window], ensure_ascii=False, separators=(",", ":"))
    raise ValueError(f"unsupported resource type {resource_type!r}")


def operation_policy(operation: str) -> dict | None:
    return SUPPORTED_DEVICE_OPERATIONS.get(operation)


def authorize_device_operation(conn: sqlite3.Connection, principal: Principal | None,
                              *, claimed_node: str, claimed_tenant: str, claimed_farm: str,
                              claimed_plot: str, operation: str, mode="simulation",
                              environment="a6lab") -> Decision:
    """Isolated human/service management authorization for a device resource.

    This is NOT device credential/session authentication. It authorizes a
    server-trusted human/service principal's management operation against
    authoritative device ownership and F02 binding/grant state.
    """
    policy = operation_policy(operation)
    if policy is None:
        return Decision(False, DENY_UNSUPPORTED_OPERATION,
                        f"operation {operation!r} is not in the supported allowlist")
    resource_type = policy["resource_type"]
    required_kind = policy["grant_kind"]
    window = policy.get("window")
    try:
        expected_key = canonical_resource_key(resource_type, claimed_farm, claimed_plot, window)
    except ValueError as exc:
        return Decision(False, DENY_INVALID_RELATIONSHIP, str(exc))
    base = authorize_resource(
        conn, principal, ResourceClaim(claimed_tenant, claimed_farm, claimed_plot),
        "write", mode=mode, environment=environment,
    )
    if not base.allowed:
        return base
    node = conn.execute(
        "SELECT n.tenant_id,n.lifecycle,t.status FROM iot_node n JOIN iot_tenant t "
        "ON (n.mode,n.environment,n.tenant_id)=(t.mode,t.environment,t.tenant_id) "
        "WHERE n.mode=? AND n.environment=? AND n.node_id=?",
        (mode, environment, claimed_node),
    ).fetchone()
    if node is None:
        return Decision(False, DENY_INVALID_RELATIONSHIP, "claimed node does not exist")
    node_tenant, lifecycle, tenant_status = node
    if tenant_status != "active":
        return Decision(False, DENY_RESOURCE_STATE, "node tenant inactive")
    if node_tenant != claimed_tenant:
        return Decision(False, DENY_CROSS_TENANT, "node belongs to a different tenant")
    if lifecycle != "active":
        return Decision(False, DENY_DEVICE_REVOKED, f"node lifecycle is {lifecycle!r}")
    ownership = conn.execute(
        "SELECT tenant_id,farm_key,plot_key,status FROM a6_g01_device_ownership "
        "WHERE mode=? AND environment=? AND node_id=? AND tenant_id=?",
        (mode, environment, claimed_node, claimed_tenant),
    ).fetchone()
    if ownership is None:
        other = conn.execute(
            "SELECT tenant_id FROM a6_g01_device_ownership WHERE mode=? AND environment=? AND node_id=?",
            (mode, environment, claimed_node),
        ).fetchone()
        if other is not None:
            return Decision(False, DENY_CROSS_TENANT, "ownership row belongs to a different tenant")
        return Decision(False, DENY_DEVICE_OWNERSHIP, "node has no ownership binding")
    if ownership[3] != "active":
        return Decision(False, DENY_DEVICE_REVOKED, "device ownership binding is revoked")
    if ownership[:3] != (claimed_tenant, claimed_farm, claimed_plot):
        return Decision(False, DENY_DEVICE_OWNERSHIP,
                        f"device bound to {ownership[0]}/{ownership[1]}/{ownership[2]}")
    binding = conn.execute(
        "SELECT binding_revision,status FROM iot_binding_revision WHERE mode=? AND environment=? "
        "AND node_id=? AND status='active'", (mode, environment, claimed_node)
    ).fetchone()
    if binding is None:
        return Decision(False, DENY_RESOURCE_STATE, "no active binding revision")
    revision = binding[0]
    # Exact enabled resource binding, exact resource identity and type.
    resource = conn.execute(
        "SELECT tenant_id,farm_key,plot_key,window_id,status FROM iot_resource_binding "
        "WHERE mode=? AND environment=? AND node_id=? AND binding_revision=? "
        "AND resource_type=? AND resource_key=?",
        (mode, environment, claimed_node, revision, resource_type, expected_key),
    ).fetchone()
    if resource is None:
        return Decision(False, DENY_RESOURCE_BINDING,
                        f"no exact {resource_type} binding for {expected_key!r} at revision {revision}")
    if resource[4] != "enabled":
        return Decision(False, DENY_RESOURCE_BINDING, "exact resource binding is disabled")
    if resource[:3] != (claimed_tenant, claimed_farm, claimed_plot):
        return Decision(False, DENY_DEVICE_OWNERSHIP, "resource binding belongs to another scope")
    if resource[3] != (window if resource_type == "window" else "-"):
        return Decision(False, DENY_RESOURCE_BINDING, "resource binding window identity mismatch")
    # Exact grant: resource type + exact resource key + required grant kind.
    grant = conn.execute(
        "SELECT status FROM iot_resource_grant WHERE mode=? AND environment=? AND node_id=? "
        "AND binding_revision=? AND resource_type=? AND resource_key=? AND grant_kind=?",
        (mode, environment, claimed_node, revision, resource_type, expected_key, required_kind),
    ).fetchone()
    if grant is None:
        return Decision(False, DENY_GRANT,
                        f"no exact {required_kind} grant for {expected_key!r} at revision {revision}")
    if grant[0] != "active":
        return Decision(False, DENY_GRANT, "exact resource grant is revoked")
    return Decision(True, ALLOW,
                    f"{principal.kind} {principal.principal_ref} authorized for "
                    f"{operation} {resource_type} {expected_key} rev={revision} {required_kind}")


def read_scoped_observations(conn: sqlite3.Connection, principal: Principal | None,
                             claim: ResourceClaim, *, mode="simulation", environment="a6lab"):
    """Protected read: data is returned only after authorization succeeds."""
    decision = authorize_resource(conn, principal, claim, "read", mode=mode, environment=environment)
    if not decision.allowed:
        return decision, []
    rows = conn.execute(
        "SELECT node_id,channel_id,measurement_type,wire_value,wire_unit,observed_at_utc "
        "FROM iot_observation WHERE mode=? AND environment=? AND tenant_id=? AND farm_key=? AND plot_key=? "
        "ORDER BY node_id,channel_id,observed_at_utc", (mode, environment, claim.tenant_id,
                                                        claim.farm_key, claim.plot_key)
    ).fetchall()
    return decision, [tuple(r) for r in rows]


def write_scoped_marker(conn: sqlite3.Connection, principal: Principal | None,
                        claim: ResourceClaim, marker: str, *, mode="simulation",
                        environment="a6lab"):
    """Protected write into a synthetic probe-only table; no auth => no mutation."""
    decision = authorize_resource(conn, principal, claim, "write", mode=mode, environment=environment)
    if not decision.allowed:
        return decision, False
    conn.execute(
        "CREATE TABLE IF NOT EXISTS a6_probe_write_marker("
        "tenant_id TEXT, farm_key TEXT, plot_key TEXT, marker TEXT, created_at TEXT)"
    )
    conn.execute(
        "INSERT INTO a6_probe_write_marker VALUES(?,?,?,?,datetime('now'))",
        (claim.tenant_id, claim.farm_key, claim.plot_key, marker),
    )
    return decision, True


def seed_principal_scope(conn, principal_ref, tenant, farm, plot, role, status="active"):
    conn.execute(
        "INSERT INTO a6_g01_principal_scope(mode,environment,principal_ref,tenant_id,farm_key,plot_key,"
        "role,status,created_at_utc) VALUES('simulation','a6lab',?,?,?,?,?,?,'2026-01-02T00:00:00Z')",
        (principal_ref, tenant, farm, plot, role, status),
    )


def seed_device_ownership(conn, node_id, tenant, farm, plot, status="active"):
    conn.execute(
        "INSERT INTO a6_g01_device_ownership(mode,environment,node_id,tenant_id,farm_key,plot_key,status,"
        "enrolled_at_utc) VALUES('simulation','a6lab',?,?,?,?,?,'2026-01-02T00:00:00Z')",
        (node_id, tenant, farm, plot, status),
    )


def seed_resource_grant(conn, node_id, revision, resource_type, resource_key, grant_kind, status="active"):
    conn.execute(
        "INSERT INTO iot_resource_grant VALUES('simulation','a6lab',?,?,?,?,?,?)",
        (node_id, revision, resource_type, resource_key, grant_kind, status),
    )


def seed_resource_binding(conn, node_id, revision, tenant, farm, plot,
                          resource_type, resource_key, window_id, status="enabled"):
    conn.execute(
        "INSERT INTO iot_resource_binding VALUES('simulation','a6lab',?,?,?,?,?,?,?,?,?)",
        (node_id, revision, tenant, farm, plot, resource_type, resource_key, window_id, status),
    )
