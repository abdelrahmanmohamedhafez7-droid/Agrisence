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
import contextlib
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


def read_connection(path: str, *, operation_id: str, opener=None, **kwargs):
    """Open an authoritative read through the ONE managed admission boundary.

    GC-S14 §4: ``live_authority``, ``binding_for`` and ``binding_for_principal`` used a
    bare ``sqlite3.connect``, so a default consumer could read the authority while a
    maintenance interval was in progress -- the optional managed connection in the A6
    campaign did not prove anything about the *default* path. The default path now goes
    through the existing managed opener, which holds the cross-process admission lock for
    the whole connection lifetime and is released only after the connection closes.

    This adds no storage or lock authority: the opener and the admission are the ones
    accepted in GC-S13. Nothing else about the queries changes.
    """
    from services.g01.sqlite_open_reconciliation import ManagedSqliteOpener

    ledger = opener or ManagedSqliteOpener(campaign_id=f"g01-device-authority:{operation_id}")
    return ledger.managed_connection(path, operation_id=operation_id,
                                     commit_on_success=False, **kwargs)


# --------------------------------------------------------------------------- #
# The existing authority (read-only)
# --------------------------------------------------------------------------- #
def live_authority(node_id: str, *, db_path: str | None = None,
                   opener=None) -> dict:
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
        with read_connection(path, operation_id="g01-device-live-authority",
                             opener=opener) as connection:
            connection.row_factory = sqlite3.Row
            authority = current_authority(connection, node_id)
    except ConnectedAuthorityRefused as exc:
        raise DeviceAuthorityRefused(str(exc)) from exc
    except sqlite3.Error as exc:
        raise DeviceAuthorityRefused(f"device authority ledger unavailable: {exc}") from exc
    return authority.as_mapping() | {"effective_at_utc": authority.effective_at_utc}


# --------------------------------------------------------------------------- #
# Human-side ownership (G01 authority, existing membership rules)
# --------------------------------------------------------------------------- #
def binding_for(node_id: str, *, db_path: str | None = None,
                connection: sqlite3.Connection | None = None,
                opener=None) -> dict | None:
    """The live ownership grant for an existing device node, if any.

    ``connection`` lets the *actual* consumer run on an observed, managed connection
    instead of opening its own (GC-S12 §7). The query is unchanged either way, so the
    caller cannot get a different answer by supplying one.
    """
    from services.g01.api_scope import authority

    if connection is not None:
        connection.row_factory = sqlite3.Row
        row = connection.execute(
            "SELECT * FROM g01_device_bindings WHERE node_id = ? AND revoked_at IS NULL",
            (node_id,)).fetchone()
        return dict(row) if row is not None else None
    authority_obj = authority()
    path = db_path or authority_obj.db_path
    with read_connection(path, operation_id="g01-device-binding-for",
                         opener=opener) as connection:
        connection.row_factory = sqlite3.Row
        row = connection.execute(
            "SELECT * FROM g01_device_bindings WHERE node_id = ? AND revoked_at IS NULL",
            (node_id,)).fetchone()
    return dict(row) if row is not None else None


def binding_for_principal(device_id: str, *, db_path: str | None = None,
                          opener=None) -> dict | None:
    """The live ownership grant for a device principal (transport identity)."""
    from services.g01.api_scope import authority

    path = db_path or authority().db_path
    with read_connection(path, operation_id="g01-device-binding-principal",
                         opener=opener) as connection:
        connection.row_factory = sqlite3.Row
        row = connection.execute(
            "SELECT * FROM g01_device_bindings WHERE device_id = ? AND revoked_at IS NULL",
            (device_id,)).fetchone()
    return dict(row) if row is not None else None


@contextlib.contextmanager
def binding_ordering_guard(*, timeout_s: float = 5.0, db_path: str | None = None):
    """Hold the G01 authority store's WRITER exclusion across a protected admission.

    GC-S17-R1. The mutation boundary re-reads G01 and F03 authority inside F02's write
    transaction, but F02's ``BEGIN IMMEDIATE`` locks only F02's database: the G01 store and
    the F03 ledger are separate files, so a revocation could commit between the last
    authority read and F02's commit and be silently ignored. A second unprotected read
    cannot fix that.

    This guard closes the interval with the store's OWN mechanism rather than a new one: it
    takes the allocation admission the accepted code already uses for every authoritative
    operation, and then ``BEGIN IMMEDIATE`` on the G01 authority database, which is exactly
    the lock every G01 mutation (``protected_operation``) must also take. While it is held,
    no G01 write can commit in any process. A revocation therefore either committed before
    the guard (and the reads performed inside it observe it) or must wait for the guard and
    is ordered after the committed delivery -- never ignored in the interval.

    A guard that cannot be acquired within ``timeout_s`` is a refusal, not a bypass: the
    caller may not proceed to mutate on the strength of a read whose exclusion it does not
    hold. No row is written and the transaction is rolled back on exit.
    """
    from services.g01.api_scope import authority
    from services.g01.storage_adoption import admission

    path = db_path or authority().db_path
    with admission(path, operation_id="g01-admission-ordering"):
        connection = sqlite3.connect(path, timeout=timeout_s, isolation_level=None)
        try:
            connection.execute(f"PRAGMA busy_timeout = {int(timeout_s * 1000)}")
            try:
                connection.execute("BEGIN IMMEDIATE")
            except sqlite3.OperationalError as exc:
                raise DeviceAuthorityRefused(
                    "the G01 authority store could not be held for the admission boundary: "
                    f"{exc}") from exc
            yield connection
        finally:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            connection.close()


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
    # authorization first: an idempotent re-grant must not be a path around the
    # permission check (GC-S09 §2)
    authority().require(actor, "device:manage", farm="*")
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
# Admission
# --------------------------------------------------------------------------- #
def admit_authenticated_principal(context, *, declared_farm: str | None = None,
                                  declared_plot: str | None = None,
                                  opener=None, delivery=None) -> dict:
    """Admit a device principal established by an *authenticated transport*.

    A caller-supplied identifier never reaches this function: the principal comes
    from ``AuthenticatedPrincipalContext``, which only a transport may construct,
    and only a broker-authenticated channel reports
    ``is_network_authenticated() is True``. The simulated transport explicitly
    reports ``False``, so simulated identity can never be presented as device
    authentication.
    """
    if context is None:
        raise DeviceAuthorityRefused(
            "no transport principal presented; a device operation requires an "
            "authenticated transport")
    if not context.is_network_authenticated():
        raise DeviceAuthorityRefused(
            f"transport assertion source {context.assertion_source!r} is not a "
            "network-authenticated channel; simulated identity is not device authority")
    # GC-S10 §2: a string on the context is not a mechanism (Central, exactly). The
    # accepted F04 boundary is re-entered here, so admission requires (a) a verifier
    # installed in this process, (b) a one-time attestation that verifier issued for
    # THIS context, unredeemed, unexpired and bound to this principal and
    # environment. A hand-built context reports network-authenticated yet carries no
    # attestation, and is refused rather than trusted.
    from iot.f04_principal import BROKER_ENVIRONMENT, PrincipalRefused, derive_f02_principal
    from iot.f04_transport import TransportError, TransportRefused
    # GC-S15 §3: on the trusted-forward path the verifier's attestation names the exact
    # application bytes and topic it authorized, so the consumer MUST present the delivery
    # it is about to act on. Threading it through here is what makes that binding
    # checkable; omitting it is refused by the verifier rather than silently skipped.
    try:
        derived = derive_f02_principal(context, environment=BROKER_ENVIRONMENT,
                                       delivery=delivery)
    except (PrincipalRefused, TransportRefused, TransportError, ValueError) as exc:
        raise DeviceAuthorityRefused(
            f"the transport principal is not verifier-attested: {exc}") from exc
    attestation = context.provenance.get("broker_attestation_id")
    if derived.principal.principal_ref != context.principal_ref:
        raise DeviceAuthorityRefused(
            "the derived principal is not the presented principal")
    binding = binding_for_principal(context.principal_ref, opener=opener)
    if binding is None:
        raise DeviceAuthorityRefused(
            f"principal {context.principal_ref!r} has no live G01 ownership binding")
    live = live_authority(binding["node_id"], opener=opener)
    if live["device_id"] != context.principal_ref:
        raise DeviceAuthorityRefused(
            "the transport principal is not the device the live authority holds")
    if live["credential_id"] != binding["credential_id"]:
        raise DeviceAuthorityRefused(
            "the live credential differs from the credential the ownership binding "
            "was granted against")
    if int(live["binding_revision"]) != int(binding["binding_revision"]):
        raise DeviceAuthorityRefused(
            "the node binding was superseded by a newer F03 binding revision")
    farm, plot = binding["farm"], binding["plot"]
    for label, declared, authoritative in (("farm", declared_farm, farm),
                                           ("plot", declared_plot, plot)):
        if declared is not None and (declared or "").strip().lower() != (authoritative or ""):
            raise DeviceAuthorityRefused(
                f"declared {label} does not match the authoritative device binding")
    enrollment = getattr(derived, "verified_enrollment", None)
    return {"node_id": binding["node_id"], "farm": farm, "plot": plot,
            # GC-S17-R1: the GRANT IDENTITY travels with the receipt. A revoked grant that
            # is replaced by a new one with identical scope and identical revision values is
            # otherwise indistinguishable from the grant that was authorized, which is
            # exactly the substitution the mutation boundary must be able to refuse.
            "binding_id": binding["binding_id"],
            "device_id": live["device_id"], "credential_id": live["credential_id"],
            # GC-S16 §2: the live F03 boot/session are reported so the ingress can require
            # the delivered frame to claim the SAME session and boot it authorized. They
            # are the F03-owned identities, not a copy of anything on the wire.
            "boot_id": live.get("boot_id"), "session_id": live.get("session_id"),
            "binding_revision": int(live["binding_revision"]),
            "authority_revision": int(live["authority_revision"]),
            "principal_ref": context.principal_ref,
            "assertion_source": context.assertion_source,
            "verifier_attestation_id": attestation,
            "credential_version": derived.principal.credential_version,
            # GC-S14 §3: the attestation is SINGLE USE, so the principal this boundary
            # already derived is reported rather than derived again downstream. A second
            # derivation of the same context is a replay and is refused (correctly), so
            # the integrated consumer must receive this exact principal.
            "derived_principal": derived.principal,
            # the derivation RESULT (evidence-shaped) for a caller that already has the
            # delivery -- the gateway reports it as transport/principal evidence
            "derived": derived,
            "verified_enrollment": {
                "tls_subject": getattr(enrollment, "tls_subject", None),
                "node_id": getattr(enrollment, "node_id", None),
                "device_id": getattr(enrollment, "device_id", None),
                "credential_version": getattr(enrollment, "credential_version", None),
                "environment": getattr(enrollment, "environment", None),
            } if enrollment is not None else None,
            "domain": "device"}
