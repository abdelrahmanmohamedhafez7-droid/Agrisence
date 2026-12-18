"""G01 device authority binding — ownership bound to the *existing* device authority.

This module is the smallest real bridge between human-side G01 ownership and the
device authority that already exists in this backend:

* **liveness, credential, session and binding revision** come from
  ``iot.f03_connected.current_authority`` — the durable ledger row that says what a
  node currently holds. Absence, revocation and supersession are refusals, and the
  decision is re-read on every request, so a revocation that commits before an
  operation is observed by that operation.
* **ownership** (which farm/plot a node belongs to) is a G01 record granted by a
  human Owner through the existing membership authority. It is ownership
  metadata about an existing device identity — *not* a second device registry and
  *not* a second credential issuer.

Nothing here mints a credential. Nothing here turns a shared secret into a device
principal. The trusted internal adapter boundary stays a separate authority, and
the alternate G01 device issuer stays unreachable from the application.
"""
from __future__ import annotations

import os
import sqlite3

DEVICE_AUTHORITY_DB_ENV = "AGRISENCE_DEVICE_AUTHORITY_DB"


class DeviceAuthorityRefused(RuntimeError):
    """A device identity could not be established from the existing authority."""


def _db_path(explicit: str | None = None) -> str | None:
    return explicit or os.environ.get(DEVICE_AUTHORITY_DB_ENV) or None


def _connect(path: str) -> sqlite3.Connection:
    connection = sqlite3.connect(path, isolation_level=None)
    connection.row_factory = sqlite3.Row
    return connection


# --------------------------------------------------------------------------- #
# The existing authority (read-only)
# --------------------------------------------------------------------------- #
def live_authority(node_id: str, *, db_path: str | None = None) -> dict:
    """The current F03 authority for a node, or refuse.

    ``CurrentAuthority`` is the accepted authority record: it is durable, it is
    revision ordered, and ``current_authority()`` refuses when the live row is
    absent because the authority was revoked, superseded or never established.
    """
    path = _db_path(db_path)
    if not path or not os.path.exists(path):
        raise DeviceAuthorityRefused(
            "no configured device authority ledger; device admission is closed")
    if not node_id or not isinstance(node_id, str):
        raise DeviceAuthorityRefused("a node identifier is required")
    from iot.f03_connected import ConnectedAuthorityRefused, current_authority
    try:
        with _connect(path) as connection:
            authority = current_authority(connection, node_id)
    except ConnectedAuthorityRefused as exc:
        raise DeviceAuthorityRefused(str(exc)) from exc
    except sqlite3.Error as exc:
        raise DeviceAuthorityRefused(f"device authority ledger unavailable: {exc}") from exc
    return authority.as_mapping() | {"effective_at_utc": authority.effective_at_utc}


# --------------------------------------------------------------------------- #
# Human-side ownership (G01 authority, existing membership rules)
# --------------------------------------------------------------------------- #
def binding_for(node_id: str, *, db_path: str | None = None) -> dict | None:
    """The live ownership grant for an existing device node, if any."""
    from services.g01.api_scope import authority

    authority_obj = authority()
    path = db_path or authority_obj.db_path
    with sqlite3.connect(path) as connection:
        connection.row_factory = sqlite3.Row
        row = connection.execute(
            "SELECT * FROM g01_device_bindings WHERE node_id = ? AND revoked_at IS NULL",
            (node_id,)).fetchone()
    return dict(row) if row is not None else None


def grant_binding(actor, *, node_id: str, farm: str, plot: str | None,
                  authority_revision: int | None = None) -> dict:
    """An Owner binds an existing device identity to a farm/plot scope.

    The binding records the F03 ``binding_revision`` it was granted against, so a
    later re-binding or supersession invalidates it instead of silently widening
    what the node may reach.
    """
    import secrets

    from services.g01.api_scope import authority

    live = live_authority(node_id)
    if authority_revision is not None and int(authority_revision) != int(live["authority_revision"]):
        raise DeviceAuthorityRefused(
            "the requested authority_revision is not the node's current authority")
    existing = binding_for(node_id)
    if existing is not None:
        same = (existing["farm"] == (farm or "").strip().lower()
                and (existing["plot"] or None) == ((plot or "").strip().lower() or None))
        if same and int(existing["binding_revision"]) == int(live["binding_revision"]):
            # idempotent re-grant of the identical ownership record
            return {"binding_id": existing["binding_id"], "node_id": node_id,
                    "farm": existing["farm"], "plot": existing["plot"],
                    "binding_revision": int(existing["binding_revision"]),
                    "authority_revision": int(existing["authority_revision"]),
                    "already": True}
        raise DeviceAuthorityRefused(
            "a different live binding already exists for this node; revoke it first")
    binding_id = "dbind-" + secrets.token_hex(8)
    with authority().protected_operation(actor, "device:manage", farm="*") as (connection, actor):
        connection.execute(
            "INSERT INTO g01_device_bindings (binding_id, node_id, farm, plot, "
            "device_id, credential_id, binding_revision, authority_revision, "
            "granted_at, granted_by) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (binding_id, node_id, (farm or "").strip().lower(),
             (plot or "").strip().lower() or None, live["device_id"],
             live["credential_id"], int(live["binding_revision"]),
             int(live["authority_revision"]), authority()._now(), actor.user_id))
        authority()._append_audit(connection, actor=actor, action="device.bind",
                                  target=binding_id, outcome="allowed",
                                  detail=f"{node_id}->{farm}/{plot}")
    return {"binding_id": binding_id, "node_id": node_id, "farm": farm, "plot": plot,
            "binding_revision": int(live["binding_revision"]),
            "authority_revision": int(live["authority_revision"])}


def revoke_binding(actor, binding_id: str, *, reason: str = "revoked") -> dict:
    from services.g01.api_scope import authority

    with authority().protected_operation(actor, "device:manage", farm="*") as (connection, actor):
        row = connection.execute(
            "SELECT binding_id, revoked_at FROM g01_device_bindings WHERE binding_id = ?",
            (binding_id,)).fetchone()
        if row is None:
            raise DeviceAuthorityRefused(f"unknown device binding {binding_id!r}")
        if row["revoked_at"] is not None:
            return {"binding_id": binding_id, "revoked": True, "already": True}
        connection.execute(
            "UPDATE g01_device_bindings SET revoked_at = ?, revoke_reason = ? "
            "WHERE binding_id = ?", (authority()._now(), reason, binding_id))
        authority()._append_audit(connection, actor=actor, action="device.unbind",
                                  target=binding_id, outcome="allowed", detail=reason)
    return {"binding_id": binding_id, "revoked": True, "already": False}


# --------------------------------------------------------------------------- #
# Admission for actual ingestion
# --------------------------------------------------------------------------- #
def admit_device_node(node_id: str, *, declared_farm: str | None = None,
                      declared_plot: str | None = None) -> dict:
    """Resolve a live, bound device identity to its authoritative scope.

    Every refusal happens before the caller touches any buffer, so a refused
    request mutates nothing.
    """
    live = live_authority(node_id)
    binding = binding_for(node_id)
    if binding is None:
        raise DeviceAuthorityRefused(
            f"node {node_id!r} has no live G01 ownership binding")
    if int(binding["binding_revision"]) != int(live["binding_revision"]):
        raise DeviceAuthorityRefused(
            "the node binding was superseded by a newer F03 binding revision; "
            "re-grant ownership before ingesting")
    farm, plot = binding["farm"], binding["plot"]
    for label, declared, authoritative in (("farm", declared_farm, farm),
                                           ("plot", declared_plot, plot)):
        if declared is None:
            continue
        if (declared or "").strip().lower() != (authoritative or ""):
            raise DeviceAuthorityRefused(
                f"declared {label} does not match the authoritative device binding")
    return {"node_id": node_id, "farm": farm, "plot": plot,
            "device_id": live["device_id"], "credential_id": live["credential_id"],
            "binding_revision": int(live["binding_revision"]),
            "authority_revision": int(live["authority_revision"]),
            "domain": "device"}
