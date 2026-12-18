"""GC-S17 CP01 — the sealed G01 authorization one operational delivery carries.

Why this module exists
----------------------
S16 added a gate-side precheck. Central's review named the defect precisely: a precheck
is a *check-to-use* window. Between the moment the gate authorizes a delivery and the
moment F02 commits the protected effect, G01 authority can move, and the F02 write
transaction re-reads only F02's own authority. A separate "`authorize_scope`" read would
move the same window rather than close it.

So the trusted G01 authorization travels *with* the delivery, as a sealed, typed,
server-owned value, and is compared **inside the F02 ingress transaction** against the
authority, channel scope and heartbeat scope F02 itself just loaded. If the two
authorities disagree — including about farm/plot — the frame is refused before replay
disclosure and before any protected mutation, even though each authority considers its
own data valid.

What "sealed" means here, stated honestly
-----------------------------------------
The value is frozen and slots-only, it can only be built by :func:`seal_from_receipt`, and
its constructor refuses any instance not stamped with this module's private sentinel. That
prevents accidental construction and makes tampering visible in a diff. It does **not**
pretend to be a cryptographic capability: an in-process caller with `object.__setattr__`
can forge anything. What cannot be forged is the *comparison*: every field the value
carries is checked against a row F02 itself just read, inside F02's own transaction. A
forged value therefore either matches the authority (in which case it states the truth)
or is refused. The one field that is not re-derived from F02 rows is the G01 ownership
scope, whose only authority is G01; that is why the durable G01 re-read
(:func:`require_durable_g01_agreement`) happens at the same point in the transaction.

Correspondence rules
--------------------
Only same-named, same-domain identities are compared. G01's ``authority_revision`` is a
grant revision; F02's ``credential_version`` is a credential-row version; F02's
``binding_revision`` is the node binding revision. They are compared with their own
counterpart and never substituted for one another.

Fields F02 owns and G01 does not (the tenant mapping) are **not** invented on the G01
side: they are recorded as ``F02_OWNED`` in the returned report, and the report says so
rather than claiming a match that was never checked. For heartbeats F02 deliberately
invents no farm/plot (``_heartbeat_scope`` returns nulls), so the resource fields are
reported ``NOT_APPLICABLE(kind=heartbeat)``; a telemetry authorization can never authorize
a heartbeat frame or the reverse, because the sealed value carries the kind it was issued
for.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

MAX_SAFE = 9_007_199_254_740_991

#: Private construction sentinel. Only :func:`seal_from_receipt` holds it.
_SEAL = object()

RESOURCE_KINDS = ("telemetry", "heartbeat")


class AuthorizationRefused(RuntimeError):
    """A sealed G01 authorization could not be built, or did not correspond.

    ``field`` names the disagreeing identity so evidence can be attributable without
    enumerating the authority chain.
    """

    def __init__(self, field: str, detail: str):
        super().__init__(f"{field}: {detail}")
        self.field = field
        self.detail = detail


def _text(value, name: str, *, limit: int = 256) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise AuthorizationRefused(name, f"required authority field {name!r} is missing")
    return value


def _counter(value, name: str) -> int:
    if type(value) is not int or not 1 <= value <= MAX_SAFE:
        raise AuthorizationRefused(name, f"required counter {name!r} is missing")
    return value


@dataclass(frozen=True, slots=True)
class G01DeviceAuthorization:
    """One G01-authorized device operation, bound to the exact bytes it authorized."""

    environment: str
    node_id: str
    principal_ref: str
    #: GC-S17-R1: the G01 grant this operation was authorized under. Scope and revisions
    #: alone cannot distinguish a revoked grant from a replacement granted with the same
    #: values, so the identity is sealed with the authorization and compared durably.
    binding_id: str
    credential_id: str
    credential_version: int
    binding_revision: int
    authority_revision: int
    boot_id: str
    session_id: str
    farm: str | None
    plot: str | None
    resource_kind: str
    frame_sha256: str
    attestation_id: str
    seal: object = None

    def __post_init__(self):
        if self.seal is not _SEAL:
            raise AuthorizationRefused(
                "seal", "a G01 authorization can only be issued by the G01 gate")
        for name in ("environment", "node_id", "principal_ref", "binding_id",
                     "credential_id", "boot_id", "session_id", "attestation_id"):
            _text(getattr(self, name), name)
        for name in ("credential_version", "binding_revision", "authority_revision"):
            _counter(getattr(self, name), name)
        if self.resource_kind not in RESOURCE_KINDS:
            raise AuthorizationRefused("resource_kind", "unknown accepted frame kind")
        digest = self.frame_sha256
        if not isinstance(digest, str) or len(digest) != 64 or any(
                c not in "0123456789abcdef" for c in digest):
            raise AuthorizationRefused("frame_sha256", "frame binding digest malformed")
        for name in ("farm", "plot"):
            value = getattr(self, name)
            if value is not None and (not isinstance(value, str) or not value):
                raise AuthorizationRefused(name, f"{name} must be absent or non-empty")

    def as_report(self) -> dict:
        """The authorization as evidence: no secrets, no enumeration of the chain."""
        return {
            "node_id": self.node_id, "principal_ref": self.principal_ref,
            "binding_id": self.binding_id,
            "credential_id": self.credential_id,
            "credential_version": self.credential_version,
            "binding_revision": self.binding_revision,
            "authority_revision": self.authority_revision,
            "boot_id": self.boot_id, "session_id": self.session_id,
            "farm": self.farm, "plot": self.plot,
            "resource_kind": self.resource_kind,
            "frame_sha256": self.frame_sha256,
            "attestation_id": self.attestation_id,
        }


def _scope_text(value) -> str | None:
    if value is None:
        return None
    return str(value).strip().lower() or None


def seal_from_receipt(receipt: dict, *, environment: str, raw: bytes,
                      resource_kind: str) -> G01DeviceAuthorization:
    """Build the sealed authorization from the gate's own admission receipt.

    Every field comes from the receipt the gate produced after it authorized the delivery,
    or from the delivered bytes. Nothing is read from the frame's payload labels, and a
    field the gate did not produce is refused rather than defaulted: a missing required
    authority must never become a successful match.
    """
    if not isinstance(receipt, dict):
        raise AuthorizationRefused("receipt", "a G01 admission receipt is required")
    if not isinstance(raw, bytes) or not raw:
        raise AuthorizationRefused("raw", "the exact delivered bytes are required")
    admission = receipt.get("admission") or {}
    if not isinstance(admission, dict):
        raise AuthorizationRefused("admission", "the admission projection is malformed")
    if resource_kind not in RESOURCE_KINDS:
        raise AuthorizationRefused("resource_kind", "only ingress kinds carry authority")
    if not isinstance(environment, str) or not environment:
        raise AuthorizationRefused("environment", "the ingress environment is required")
    farm = receipt.get("farm")
    plot = receipt.get("plot")
    if farm is not None and not isinstance(farm, str):
        raise AuthorizationRefused("farm", "authorized farm is malformed")
    if plot is not None and not isinstance(plot, str):
        raise AuthorizationRefused("plot", "authorized plot is malformed")
    if resource_kind == "telemetry":
        # A telemetry delivery must be authorized for a concrete place. F02 resolves the
        # channel's farm/plot from its own grant; if G01 authorized none, there is nothing
        # to correspond with and the delivery is refused rather than compared against a
        # blank.
        if _scope_text(farm) is None or _scope_text(plot) is None:
            raise AuthorizationRefused(
                "resource_scope",
                "a telemetry delivery requires an authorized farm and plot")
    return G01DeviceAuthorization(
        environment=environment,
        node_id=_text(receipt.get("node_id"), "node_id"),
        principal_ref=_text(receipt.get("principal_ref"), "principal_ref"),
        binding_id=_text(receipt.get("binding_id"), "binding_id"),
        credential_id=_text(receipt.get("credential_id"), "credential_id"),
        credential_version=_counter(receipt.get("credential_version"), "credential_version"),
        binding_revision=_counter(receipt.get("binding_revision"), "binding_revision"),
        authority_revision=_counter(receipt.get("authority_revision"), "authority_revision"),
        boot_id=_text(admission.get("boot_id"), "boot_id"),
        session_id=_text(admission.get("session_id"), "session_id"),
        farm=_scope_text(farm),
        plot=_scope_text(plot),
        resource_kind=resource_kind,
        frame_sha256=hashlib.sha256(raw).hexdigest(),
        attestation_id=_text(receipt.get("verifier_attestation_id"), "attestation_id"),
        seal=_SEAL,
    )


def require_correspondence(authorization, *, environment: str, raw: bytes, message,
                           authority: dict, scope: dict, principal) -> dict:
    """Require the sealed G01 authorization to be what F02 just resolved.

    Called inside the F02 ingress transaction, after ``_load_authority`` and after
    ``_channel_scope``/``_heartbeat_scope``, before replay disclosure and before
    ``_persist_event``. Raises :class:`AuthorizationRefused` naming the first disagreeing
    field; the caller converts it into F02's own ``not_authorized`` refusal, so the
    established rejection and audit semantics are preserved.
    """
    if type(authorization) is not G01DeviceAuthorization:
        raise AuthorizationRefused(
            "authorization", "an operational ingress delivery must carry a sealed G01 "
                             "authorization")
    report = {"correspondence": "MATCHED", "fields": [], "tenant": "F02_OWNED"}

    def _same(field: str, left, right):
        if left != right:
            raise AuthorizationRefused(
                field, f"G01 authorized {left!r} while F02 resolved {right!r}")
        report["fields"].append(field)

    # 1. The authorization belongs to this environment, these bytes and this frame kind.
    _same("environment", authorization.environment, environment)
    if authorization.resource_kind != message.kind:
        raise AuthorizationRefused(
            "resource_kind",
            f"the authorization was issued for {authorization.resource_kind!r} but the "
            f"frame is {message.kind!r}")
    digest = hashlib.sha256(raw).hexdigest()
    _same("frame_sha256", authorization.frame_sha256, digest)

    # 2. Identity, re-read by F02 in this transaction.
    _same("node_id", authorization.node_id, message.node_id)
    _same("principal_ref", authorization.principal_ref, principal.principal_ref)
    _same("credential_version", authorization.credential_version,
          authority["credential_version"])
    _same("binding_revision", authorization.binding_revision,
          authority["binding_revision"])
    _same("session_id", authorization.session_id, message.session_id)
    _same("boot_id", authorization.boot_id, message.boot_id)

    # 3. Resource scope: G01's ownership grant against F02's own channel resolution.
    if message.kind == "telemetry":
        _same("farm", _scope_text(authorization.farm), _scope_text(scope["farm_key"]))
        _same("plot", _scope_text(authorization.plot), _scope_text(scope["plot_key"]))
        report["resource"] = "MATCHED"
    else:
        # F02 deliberately invents no farm/plot for a heartbeat: the node grant is the
        # authority. The fields are therefore not compared -- and not claimed as equal.
        if scope.get("farm_key") is not None or scope.get("plot_key") is not None:
            raise AuthorizationRefused(
                "resource_scope",
                "the heartbeat scope carries a farm/plot F02 does not own")
        report["resource"] = "NOT_APPLICABLE(kind=heartbeat)"

    # 4. The tenant mapping is F02's alone. It is reported, never manufactured by G01.
    if not isinstance(authority.get("tenant_id"), str) or not authority["tenant_id"]:
        raise AuthorizationRefused("tenant_id", "F02 resolved no authoritative tenant")
    if _scope_text(scope.get("tenant_id")) not in (None, _scope_text(authority["tenant_id"])):
        raise AuthorizationRefused(
            "tenant_id", "the resolved resource tenant is not the node's tenant")
    report["tenant_id"] = authority["tenant_id"]
    return report


def require_durable_g01_agreement(authorization, *, binding_reader) -> dict:
    """Re-read G01's own binding row at the mutation boundary and require agreement.

    This is the ordering boundary: it runs inside F02's write transaction, after F02 has
    acquired its write lock. A G01 revocation that committed **before** this point is
    observed and refuses the mutation; one that commits **after** it is ordered after the
    operation, which is the permitted direction. The read is the accepted read-only
    ``g01-device-binding-for`` operation, not a new one.

    ``binding_reader`` is server-owned: the operational entry supplies
    ``services.g01.device_authority.binding_for``. An unexpected read failure is a refusal,
    never a pass.
    """
    try:
        binding = binding_reader(authorization.node_id)
    except Exception as exc:                      # noqa: BLE001 - fail closed
        raise AuthorizationRefused(
            "g01_binding",
            f"the G01 ownership binding could not be re-read: {type(exc).__name__}") from exc
    if not isinstance(binding, dict):
        raise AuthorizationRefused(
            "g01_binding", "no live G01 ownership binding for the authorized node")
    if binding.get("revoked_at"):
        raise AuthorizationRefused("g01_binding", "the G01 ownership binding is revoked")
    for field, expected in (("binding_id", authorization.binding_id),
                            ("node_id", authorization.node_id),
                            ("binding_revision", authorization.binding_revision),
                            ("authority_revision", authorization.authority_revision),
                            ("device_id", authorization.principal_ref),
                            ("credential_id", authorization.credential_id)):
        if binding.get(field) != expected:
            raise AuthorizationRefused(
                field,
                f"the durable G01 binding says {binding.get(field)!r} while the "
                f"authorization says {expected!r}")
    if _scope_text(binding.get("farm")) != _scope_text(authorization.farm) or \
            _scope_text(binding.get("plot")) != _scope_text(authorization.plot):
        raise AuthorizationRefused(
            "resource_scope", "the durable G01 binding no longer covers this resource")
    return {"g01_binding": "MATCHED", "binding_id": binding.get("binding_id"),
            "authority_revision": binding.get("authority_revision")}


def require_live_authority_agreement(authorization, *, live_reader) -> dict:
    """Re-read the LIVE F03 authority at the mutation boundary and require agreement.

    GC-S17-R1. The gate authorized a delivery against the F03 authority it read *then*; the
    sealed value therefore carries that authority's boot, session, credential, binding
    revision and authority revision. Revalidating only the G01 ownership row leaves the F03
    half of the authority unverified at the point of mutation: an F03 transition committed
    after the gate would be ignored.

    ``live_reader`` is server-owned: the operational entry supplies the accepted
    ``services.g01.device_authority.live_authority``, which reads the ledger's own
    revision-ordered ``current_authority`` row and refuses when it is absent. A read
    failure is a refusal, never a pass.
    """
    try:
        live = live_reader(authorization.node_id)
    except Exception as exc:                      # noqa: BLE001 - fail closed
        raise AuthorizationRefused(
            "f03_authority",
            "the live F03 authority could not be re-read: "
            f"{type(exc).__name__}") from exc
    if not isinstance(live, dict) or not live:
        raise AuthorizationRefused(
            "f03_authority", "the live F03 authority is absent for the authorized node")
    for field, expected in (("node_id", authorization.node_id),
                            ("device_id", authorization.principal_ref),
                            ("credential_id", authorization.credential_id),
                            ("binding_revision", authorization.binding_revision),
                            ("authority_revision", authorization.authority_revision),
                            ("boot_id", authorization.boot_id),
                            ("session_id", authorization.session_id)):
        if live.get(field) != expected:
            raise AuthorizationRefused(
                field,
                f"the live F03 authority says {live.get(field)!r} while the "
                f"authorization says {expected!r}")
    return {"f03_authority": "MATCHED",
            "f03_authority_revision": int(live["authority_revision"]),
            "f03_binding_revision": int(live["binding_revision"]),
            "f03_effective_at_utc": live.get("effective_at_utc")}
